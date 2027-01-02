import assert from "node:assert/strict";
import {chromium} from "playwright";

const origin = "http://127.0.0.1:4173";
const date = "2018-04-10";
const roadPath = "/data/road_flood_exposure.geojson";
const feature = (type, coordinates, properties = {}) => ({
  type: "Feature", geometry: {type, coordinates}, properties,
});
const collection = (features, meta = {}) => ({
  type: "FeatureCollection", features,
  _meta: {as_of: date, scan_status: "ok", feature_count: features.length, ...meta},
});
const road = (positive, stamp) => {
  const exposure = positive ? "flooded" : "clear";
  return collection([
    feature("LineString", [[121,14.5],[121.01,14.51]], {ref:"SLEX", road_name:"SLEX", exposure}),
    feature("LineString", [[121.03,14.5],[121.04,14.51]], {ref:"NLEX", road_name:"NLEX", exposure:"unknown"}),
  ], {as_of:stamp, observed_not_forecast:true, expressway_summary:{
    SLEX:{clear:Number(!positive), flooded:Number(positive), near:0, unknown:0},
    NLEX:{clear:0, flooded:0, near:0, unknown:1},
  }});
};
const assets = new Map([
  ["/data/flood_latest.geojson", collection([feature("Polygon",
    [[[121,14.5],[121.02,14.5],[121.02,14.52],[121,14.5]]])])],
  ["/data/current_risk.geojson", collection([feature("Point", [121,14.5],
    {rain_mm_24h:0, rain_mm_72h:2, context_flag:"none"})], {as_of:"2018-04-11T00:00:00Z"})],
]);
// One transparent PNG pixel, served entirely by the browser route handler.
const tile = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAAC0lEQVR4nGNgAAIAAAUAAXpeqz8AAAAASUVORK5CYII=", "base64");
const browser = await chromium.launch({args:["--use-gl=angle", "--use-angle=swiftshader"]});
try {
  for (const mode of ["matched", "positive", "missing", "mismatched"]) {
    const context = await browser.newContext({serviceWorkers: "block"});
    try {
      // Hold one historical asset so the missing-road case finishes Carina last.
      let releaseCarina;
      const carinaGate = new Promise(resolve => { releaseCarina = resolve; });
      await context.route("**/*", route => {
        const url = new URL(route.request().url());
        if (mode === "missing" && url.origin === origin && url.pathname === "/data/flood_carina_2024.geojson") {
          return carinaGate.then(() => route.continue());
        }
        if (/^https:\/\/[abc]\.tile\.openstreetmap\.org\/\d+\/\d+\/\d+\.png$/.test(url.href)) {
          return route.fulfill({contentType:"image/png", body:tile, headers:{"access-control-allow-origin":"*"}});
        }
        if (url.origin === origin && url.pathname === "/data/flood_latest_meta.json") {
          if (mode === "missing") return route.fulfill({status:404});
          return route.fulfill({json:{scan_status: mode === "mismatched" ? "no_usable_pass" : "ok", as_of:date}});
        }
        if (url.origin !== origin) return route.abort();
        if (url.pathname === roadPath && mode === "missing") return route.fulfill({status: 404});
        if (url.pathname === roadPath) {
          return route.fulfill({json: road(mode === "positive", mode === "mismatched" ? "2018-04-09" : date)});
        }
        const body = assets.get(url.pathname);
        return body ? route.fulfill({json: body}) : route.continue();
      });
      const page = await context.newPage();
      page.setDefaultTimeout(15000);
      async function callout(id, unavailable, stamp) {
        const line = page.locator(id);
        await line.filter({hasText: "MMDA Flood Control and PAGASA"}).waitFor();
        const text = await line.innerText();
        assert.match(text, /not an all-clear, forecast or routing instruction/);
        if (unavailable) {
          assert.match(text, /exposure is unavailable/);
          assert.doesNotMatch(text, /No classified expressway/);
        } else {
          const prefix = mode === "positive" ? "1 monitored expressway segment" : "No classified expressway segments";
          assert.ok(text.includes(prefix + " intersected observed water on the " + stamp + " pass"));
          assert.match(text, /unknown for 1/);
        }
      }
      await page.goto(origin);
      const homeDate = mode === "mismatched" ? "2018-04-09" : date;
      await callout("#home-expressway-line", mode === "missing", homeDate);
      const clock = await page.locator("#home-expressway-asof").textContent();
      if (mode === "missing") assert.equal(clock, "");
      else assert.ok(clock.includes(homeDate));
      await page.getByRole("link", {name: /Open the rainfall \+ expressway context tab/i}).click();
      const historical = page.locator("#panel-carina .fw-freshness");
      await historical.getByText(/This map shows a 2024 historical demonstration/).waitFor();
      const historicalText = await historical.innerText();
      if (mode === "matched") {
        await page.waitForFunction(() => window.__fwReady && window.__fwMap === window.__fwCarinaMap
          && window.__fwCarinaMap?.getLayer("flood-fill"));
      }
      await page.locator("#view-now").click();
      const current = page.locator("#panel-now .fw-freshness");
      await current.getByText(/Most recent observed pass, lagged/).waitFor();
      assert.match(await current.innerText(), /GPM IMERG accumulation as of 2018-04-11 08:00 PHT/);
      if (mode === "missing" || mode === "mismatched") {
        assert.match(await current.innerText(), /No recent observed extent is available/);
      } else {
        assert.ok((await current.innerText()).includes("Latest Sentinel-1 SAR acquisition over the area: " + date));
      }
      if (mode === "missing") {
        await page.waitForFunction(() => window.__fwNowReady && window.__fwMap?.getLayer("now-flood-fill"));
        releaseCarina();
      }
      await page.locator("#view-carina").click();
      if (mode === "missing") {
        await page.waitForFunction(() => window.__fwCarinaMap?.getLayer("flood-fill"));
        assert.equal(await page.evaluate(() => !!window.__fwMap?.getLayer("now-flood-fill")), true);
      }
      assert.equal(await historical.innerText(), historicalText);
      await page.locator("#view-now").click();
      await callout("#now-expressway-line", mode === "missing" || mode === "mismatched", date);
      const matched = mode === "matched" || mode === "positive";
      assert.equal(await page.locator("#now-asof-roads").innerText(), matched ? date : "observation unavailable");
      assert.equal(await page.locator("#now-asof-sar").innerText(), date);
      assert.equal(await page.locator("#now-expressway-grid > div").count(), matched ? 2 : 0);
      const toggle = page.locator("#now-toggle-roads");
      assert.equal(await toggle.isEnabled(), matched);
      assert.equal(await toggle.isChecked(), matched);
      assert.ok(await page.locator("#now-toggle-flood").isChecked());
      assert.ok(await page.locator("#now-toggle-rain").isEnabled());
      await page.waitForFunction(() => window.__fwNowReady && window.__fwMap?.getLayer("now-flood-fill"));
      assert.equal(await page.evaluate(() => !!window.__fwMap.getLayer("now-roads-line")), matched);
      if (matched) {
        await toggle.uncheck();
        assert.equal(await page.evaluate(() => window.__fwMap.getLayoutProperty("now-roads-line","visibility")), "none");
      }
      if (mode === "matched") {
        // Reopen the same dated fixture in a browser without WebGL contexts.
        await page.addInitScript(() => {
          const getContext = HTMLCanvasElement.prototype.getContext;
          HTMLCanvasElement.prototype.getContext = function (type, ...options) {
            if (["webgl", "webgl2", "experimental-webgl"].includes(type)) return null;
            return getContext.call(this, type, ...options);
          };
        });
        await page.reload();
        await page.locator("#view-now").click();
        await page.locator("#now-map").getByText("Could not display the interactive map.", {exact:true}).waitFor();
        await callout("#now-expressway-line", false, date);
        assert.equal(await page.locator("#now-asof-roads").innerText(), date);
        const cards = page.locator("#now-expressway-grid > div");
        assert.equal(await cards.count(), 2);
        await cards.filter({hasText:"SLEX"}).waitFor();
        await cards.filter({hasText:"NLEX"}).waitFor();
        assert.doesNotMatch(await page.locator("#panel-now").innerText(), /Could not load the Expressway watch data/i);
      }
      console.log("Passed generated home and corridor:", mode);
    } finally { await context.close(); }
  }
} finally { await browser.close(); }
