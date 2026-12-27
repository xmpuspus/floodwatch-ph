const corridors: [string, string[]][] = [
  ["Skyway Stage 3", ["skyway stage 3", "skyway stage iii", "metro manila skyway stage 3"]],
  ["Skyway", ["skyway", "metro manila skyway", "smc skyway"]],
  ["SLEX", ["slex", "south luzon expressway"]],
  ["NLEX", ["nlex", "north luzon expressway"]],
  ["SCTEX", ["sctex", "subic–clark–tarlac", "subic-clark-tarlac"]],
  ["TPLEX", ["tplex", "tarlac–pangasinan–la union", "tarlac-pangasinan-la union"]],
  ["CAVITEX", ["cavitex", "manila–cavite expressway", "manila-cavite expressway", "coastal road"]],
  ["NAIAX", ["naiax", "naia expressway"]],
  ["CALAX", ["calax", "cavite–laguna expressway", "cavite-laguna expressway"]],
  ["C5", ["c-5", "c5 road", "circumferential road 5", "carlos p. garcia"]],
  ["EDSA", ["edsa", "epifanio de los santos"]],
  ["Commonwealth Ave", ["commonwealth avenue", "commonwealth ave"]],
];
const classes = ["flooded", "near", "clear", "unknown"] as const;
type Counts = Record<typeof classes[number], number>;

// Mirror the ordered name/ref matching used by pipeline/road_exposure.py.
const guidance = " Sentinel-1 observations have a roughly 6-day revisit and about 24 hours of product latency. Conditions can change between passes. This is not an all-clear, forecast or routing instruction. For live road conditions, consult MMDA Flood Control and PAGASA.";

export function roadEvidence(roads: any, pass?: {date: unknown, usable: boolean}) {
  const m = roads?._meta;
  const date = m?.as_of;
  const rows = m?.expressway_summary;
  if (roads?.type !== "FeatureCollection" || !Array.isArray(roads.features) ||
      m?.feature_count !== roads.features.length || m.scan_status !== "ok" ||
      m.observed_not_forecast !== true || typeof date !== "string" ||
      !/^\d{4}-\d{2}-\d{2}$/.test(date) || !Number.isFinite(Date.parse(date)) ||
      new Date(date).toISOString().slice(0, 10) !== date ||
      (pass && (!pass.usable || date !== pass.date)) ||
      !rows || typeof rows !== "object" || Array.isArray(rows)) return null;

  const counts = new Map<string, Counts>();
  for (const feature of roads.features) {
    const p = feature?.properties;
    if (typeof p?.ref !== "string" || typeof p.road_name !== "string") return null;
    const name = (p.ref + " " + p.road_name).toLowerCase();
    const match = corridors.find(([, aliases]) => aliases.some(alias => name.includes(alias)));
    if (!match) continue;
    const exposure = classes.find(value => value === p.exposure);
    if (!exposure) return null;
    const row = counts.get(match[0]) ?? {flooded: 0, near: 0, clear: 0, unknown: 0};
    row[exposure]++;
    counts.set(match[0], row);
  }
  if (counts.size !== Object.keys(rows).length) return null;
  let classified = 0, flooded = 0, unknown = 0;
  for (const [key, row] of counts) {
    if (!classes.every(c => rows[key]?.[c] === row[c])) return null;
    flooded += row.flooded;
    classified += row.clear + row.near + row.flooded;
    unknown += row.unknown;
  }
  if (!classified) return null;
  const line = flooded
    ? `${flooded} monitored expressway segment${flooded === 1 ? "" : "s"} intersected observed water on the ${date} pass.`
    : `No classified expressway segments intersected observed water on the ${date} pass.`;
  return {rows, date, line: line + (unknown ? ` Exposure was unknown for ${unknown} additional segment(s).` : "") + guidance};
}
export const roadUnavailable = "Expressway exposure is unavailable for this observation." + guidance;
