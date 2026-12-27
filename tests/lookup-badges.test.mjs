// Run after the locked site build: node --test tests/lookup-badges.test.mjs
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const dist = new URL("../site/dist/", import.meta.url);
const html = await readFile(new URL("lookup/index.html", dist), "utf8");
const bundle = html.match(/src="\/([^"]*AreaLookup[^"]*\.js)"/)[1];
const point = score => ({
  type: "Feature", geometry: { type: "Point", coordinates: [121.103, 14.638] },
  properties: { score },
});
const region = observed_events => ({
  type: "Feature", properties: { province: "Fixture", observed_events },
  geometry: { type: "Polygon", coordinates: [[[120,14],[122,14],[122,15],[120,15],[120,14]]] },
});

async function selectPlace(t, feeds) {
  const elements = new Map();
  function element(id) {
    if (!elements.has(id)) {
      const classes = new Set();
      const el = new EventTarget();
      el.classList = { add: v => classes.add(v), remove: v => classes.delete(v), contains: v => classes.has(v) };
      el.setAttribute = () => {};
      el.scrollIntoView = () => {};
      elements.set(id, el);
    }
    return elements.get(id);
  }
  globalThis.document = { getElementById: element };
  t.after(() => { delete globalThis.document; });
  t.mock.method(globalThis, "fetch", async url => {
    const data = feeds[url.split("/").pop()];
    return { ok: Boolean(data), json: async () => data };
  });
  await import(new URL(bundle + "?" + encodeURIComponent(t.name), dist));
  const input = element("al-q");
  input.value = "Provident Village";
  input.dispatchEvent(new Event("input"));
  input.dispatchEvent(Object.assign(new Event("keydown"), { key: "Enter" }));
  await new Promise(resolve => setImmediate(resolve));
  return element("al-layers").innerHTML;
}

// Exercise the generated lookup handlers with DOM events and local fixture responses.
for (const [model, history, modelLabel, historyLabel] of [
  [[point(.492)], [region(0)], "sample below threshold", "zero events recorded in matched province"],
  [[point(.6)], [region(2)], "sample meets threshold", "events recorded in matched province"],
  [[], [], "no nearby model sample", "outside province reference area"],
  [null, null, "model result unavailable", "province count unavailable"],
]) {
  test(modelLabel, async t => {
    const layers = await selectPlace(t, {
      "recurrence_prone.geojson": model && { features: model },
      "hazard_gap.geojson": history && { features: history },
    });
    const summaries = [...layers.matchAll(/<summary\b[^>]*>([\s\S]*?)<\/summary>/g)]
      .map(match => match[1].replace(/<[^>]+>/g, ""));
    assert.equal(summaries.length, 5);
    for (const [index, expected] of [modelLabel, historyLabel].entries()) {
      const badge = summaries[index].split(/[●◐○·]/).at(-1).split("as of ")[0].trim();
      assert.equal(badge, expected);
      assert.doesNotMatch(summaries[index], /\bnearby\b(?! model sample)|no overlap on this dated layer/);
    }
    assert.match(summaries[2], /layer unavailable/);
    assert.doesNotMatch(summaries[2], /rainfall/i);
    assert.match(summaries[3], /rainfall data unavailable/);
  });
}

for (const [name, totals, expected] of [
  ["measured zero", { rain_mm_24h: 0, rain_mm_72h: 0 }, "0 mm/24h, 0 mm/72h"],
  ["missing short window", { rain_mm_72h: 12 }, "24h unavailable, 12 mm/72h"],
  ["null long window", { rain_mm_24h: 5, rain_mm_72h: null }, "5 mm/24h, 72h unavailable"],
  ["invalid totals", { rain_mm_24h: "", rain_mm_72h: -1 }, "Rainfall totals unavailable"],
]) {
  test(name, async t => {
    const sample = point(.8);
    sample.properties = { ...totals, context_flag: "none" };
    const layers = await selectPlace(t, {
      "current_risk.geojson": {
        _meta: { as_of: "2026-12-24T03:30:00Z", scan_status: "ok" },
        features: [sample],
      },
    });
    const row = layers.split("<details").find(section => section.includes("Rainfall context"));
    const [summary, detail] = row.split("</summary>");
    const badge = name === "invalid totals" ? "rainfall data unavailable" : "nearby rainfall sample";
    assert.ok(summary.includes(">" + badge + "</span>"), summary);
    assert.ok(detail.includes(expected), expected);
    if (name !== "measured zero") assert.doesNotMatch(layers, /0 mm\/(24|72)h/);
  });
}

for (const [name, short, flag, expectedBand] of [
  ["stale red", null, "red", null],
  ["unknown band", 31, "purple", null],
  ["malformed band", 31, ["yellow"], null],
  ["absent band", 31, undefined, null],
  ["yellow band", 31, "yellow", "yellow"],
  ["orange band", 61, "orange", "orange"],
  ["red band", 121, "red", "red"],
  ["none band", 4, "none", "none"],
]) {
  test(name, async t => {
    const sample = point(.8);
    sample.properties = { rain_mm_24h: short, rain_mm_72h: 150, context_flag: flag };
    const layers = await selectPlace(t, {
      "current_risk.geojson": {
        _meta: { as_of: "2026-12-24T03:30:00Z", scan_status: "ok" },
        features: [sample],
      },
    });
    const row = layers.split("<details").find(section => section.includes("Rainfall context"));
    const [summary, detail] = row.split("</summary>");
    const badge = expectedBand && expectedBand !== "none" ? "nearby rainfall sample (elevated band)" : "nearby rainfall sample";
    assert.ok(summary.includes(">" + badge + "</span>"), summary);
    assert.ok(detail.includes(short === null ? "24h unavailable" : short + " mm/24h"));
    assert.ok(detail.includes("150 mm/72h"));
    if (expectedBand) assert.ok(detail.includes('context band "' + expectedBand + '"'));
    else assert.doesNotMatch(detail, /context band/);
  });
}

test("no nearby rainfall sample", async t => {
  const distant = point(.8);
  distant.geometry.coordinates = [122, 15];
  const layers = await selectPlace(t, {
    "current_risk.geojson": {
      _meta: { as_of: "2026-12-24T03:30:00Z", scan_status: "ok" },
      features: [distant],
    },
  });
  const row = layers.split("<details").find(section => section.includes("Rainfall context"));
  const [summary, detail] = row.split("</summary>");
  assert.match(summary, />no nearby rainfall sample<\/span>/);
  assert.match(summary, /2026-12-24 11:30 PHT/);
  assert.match(detail, /No nearby rainfall sample point for this place/);
  assert.match(detail, /not a forecast/);
  assert.doesNotMatch(detail, /mm\//);
});

test("withheld rainfall window", async t => {
  const sample = point(.8);
  sample.properties = { rain_mm_24h: 40, rain_mm_72h: 75, context_flag: "yellow" };
  const layers = await selectPlace(t, {
    "current_risk.geojson": {
      _meta: { as_of: "2026-12-24T03:30:00Z", scan_status: "withheld" },
      features: [sample],
    },
  });
  const rows = layers.split("<details").slice(1);
  const [summary, detail] = rows[3].split("</summary>");
  assert.match(summary, />rainfall window unavailable</);
  assert.match(summary, /as of 2026-12-24 11:30 PHT/);
  assert.match(detail, /not available for the most recent window \(withheld\)/);
  assert.doesNotMatch(rows[3], /mm\/|context band/);
  const expected = ["model result unavailable", "province count unavailable", "layer unavailable", "layer unavailable"];
  for (const [i, row] of [rows[0], rows[1], rows[2], rows[4]].entries()) {
    assert.ok(row.split("</summary>")[0].includes(">" + expected[i] + "</span>"));
  }
});

for (const [name, asOf, age] of [
  ["recent rainfall", "2026-12-26T23:30:00Z", "30 min before lookup"],
  ["older rainfall", "2026-12-25T03:30:00Z", "44 h before lookup"],
  ["invalid rainfall date", "2026-02-30T03:30:00Z", null],
  ["missing rainfall date", null, null],
  ["future rainfall date", "2026-12-28T00:00:00Z", null],
]) {
  test(name, async t => {
    t.mock.method(Date, "now", () => Date.parse("2026-12-27T00:00:00Z"));
    const sample = point(.8);
    sample.properties = { rain_mm_24h: 0, rain_mm_72h: 1, context_flag: "none" };
    const layers = await selectPlace(t, {
      "current_risk.geojson": {
        _meta: { as_of: asOf, generated_at: "2026-12-26T21:54:09Z", scan_status: "ok" },
        features: [sample],
      },
      "flood_latest.geojson": { _meta: { as_of: "2026-12-24", scan_status: "ok" }, features: [] },
    });
    const rows = layers.split("<details").slice(1);
    assert.match(rows[3], /Satellite rainfall estimate/);
    assert.match(rows[3], /0 mm\/24h, 1 mm\/72h/);
    if (age) assert.ok(rows[3].includes(age));
    else {
      assert.match(rows[3], /sample time unavailable/);
      assert.doesNotMatch(rows[3], /before lookup|as of/);
    }
    assert.doesNotMatch(rows[2], /before lookup/);
  });
}
