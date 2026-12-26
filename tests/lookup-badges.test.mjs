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

// Exercise the generated lookup handlers with DOM events and local fixture responses.
for (const [model, history, modelLabel, historyLabel] of [
  [[point(.492)], [region(0)], "sample below threshold", "zero events recorded in matched province"],
  [[point(.6)], [region(2)], "sample meets threshold", "events recorded in matched province"],
  [[], [], "no nearby model sample", "outside province reference area"],
  [null, null, "model result unavailable", "province count unavailable"],
]) {
  test(modelLabel, async t => {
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
      const features = { "recurrence_prone.geojson": model, "hazard_gap.geojson": history }[url.split("/").pop()];
      return { ok: Boolean(features), json: async () => ({features}) };
    });
    await import(new URL(bundle + "?" + encodeURIComponent(modelLabel), dist));
    const input = element("al-q");
    input.value = "Provident Village";
    input.dispatchEvent(new Event("input"));
    input.dispatchEvent(Object.assign(new Event("keydown"), { key: "Enter" }));
    await new Promise(resolve => setImmediate(resolve));
    const summaries = [...element("al-layers").innerHTML.matchAll(/<summary\b[^>]*>([\s\S]*?)<\/summary>/g)]
      .map(match => match[1].replace(/<[^>]+>/g, ""));
    assert.equal(summaries.length, 5);
    for (const [index, expected] of [modelLabel, historyLabel].entries()) {
      const badge = summaries[index].split(/[●◐○·]/).at(-1).split("as of ")[0].trim();
      assert.equal(badge, expected);
      assert.doesNotMatch(summaries[index], /\bnearby\b(?! model sample)|no overlap on this dated layer/);
    }
    assert.match(summaries[2], /layer unavailable/);
  });
}
