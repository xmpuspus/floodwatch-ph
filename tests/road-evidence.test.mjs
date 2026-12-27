import assert from "node:assert/strict";
import test from "node:test";
import {roadEvidence, roadUnavailable} from "../site/src/lib/roadEvidence.ts";

function roads(exposures) {
  const counts = {clear: 0, flooded: 0, near: 0, unknown: 0};
  const features = exposures.map(exposure => {
    counts[exposure]++;
    return {properties: {ref: "E2", road_name: "South Luzon Expressway", exposure}};
  });
  return {type: "FeatureCollection", features, _meta: {
    as_of: "2026-12-24", scan_status: "ok", observed_not_forecast: true,
    feature_count: features.length, expressway_summary: {SLEX: counts}
  }};
}

function checkGuidance(text) {
  for (const term of ["Sentinel-1 observations", "6-day revisit", "24 hours", "not an all-clear",
    "forecast", "routing instruction", "MMDA Flood Control", "PAGASA"]) assert.ok(text.includes(term), term);
}

for (const [states, expected] of [
  [["clear"], /No classified expressway segments/],
  [["flooded"], /1 monitored expressway segment intersected/],
  [["clear", "unknown"], /unknown for 1/],
]) {
  test(states.join(" and "), () => {
    const result = roadEvidence(roads(states));
    assert.match(result.line, expected);
    assert.match(result.line, /2026-12-24/);
    checkGuidance(result.line);
  });
}

test("unavailable, mismatched and contradictory evidence", () => {
  const invalid = roads(["clear"]);
  invalid._meta.expressway_summary.SLEX.clear = 2;
  for (const value of [null, {}, invalid, roads([]), roads(["unknown"])]) {
    assert.equal(roadEvidence(value), null);
  }
  assert.equal(roadEvidence(roads(["clear"]), {date: "2026-12-23", usable: true}), null);
  checkGuidance(roadUnavailable);
});

test("road overlay registration follows the reconciled observation", async () => {
  const {readFile} = await import("node:fs/promises");
  const {runInNewContext} = await import("node:vm");
  const {stripTypeScriptTypes} = await import("node:module");
  const source = await readFile(new URL("../site/src/components/CorridorWatch.astro", import.meta.url), "utf8");
  const setup = source.slice(source.indexOf("    const evidence = roadEvidence"), source.indexOf("    const roadClock ="));
  const layers = source.split("// ---- ROADS in the middle ----")[1].split("// ---- OBSERVED FLOOD")[0];
  for (const [data, date, visible] of [
    [null, "2026-12-24", false], [roads(["unknown"]), "2026-12-24", false],
    [roads(["flooded"]), "2026-12-23", false], [roads(["clear"]), "2026-12-24", true],
    [roads(["flooded", "unknown"]), "2026-12-24", true],
  ]) {
    const sources = [], ids = [], events = [], disabled = [];
    runInNewContext(stripTypeScriptTypes(setup + layers), {
      roads: data, roadEvidence, sarAsOf: date, sarStatus: "ok", flood: {features: [{}]},
      disableToggle: (...args) => disabled.push(args),
      map: {addSource: (id, spec) => sources.push([id, spec.data]), addLayer: layer => ids.push(layer.id),
        on: event => events.push(event)},
    });
    assert.deepEqual(disabled, visible ? [] : [["now-toggle-roads", "cw-roads-disabled"]]);
    assert.deepEqual(sources, visible ? [["now-roads", data]] : []);
    assert.deepEqual(ids, visible ? ["now-roads-line"] : []);
    assert.deepEqual(events, visible ? ["click", "mouseenter", "mouseleave"] : []);
  }
});
