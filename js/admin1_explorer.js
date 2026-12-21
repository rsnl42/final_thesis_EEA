/*
 * admin1_explorer.js  -  regional (admin-1) map + time series for your dashboard.
 * Framework-agnostic ES module; needs d3 v7 (global `d3`, or pass opts.d3).
 *
 *   import { mountAdmin1Explorer } from "./admin1_explorer.js";
 *   const api = await mountAdmin1Explorer(document.getElementById("conn-map"), {
 *     baseUrl: "/data/dashboard/",          // folder written by build_dashboard_data.py
 *     country: "KEN",                       // optional start country
 *     metric: "download_p50",               // optional start metric
 *     onSelect: (r) => myDashboard.filterTo(r.iso3, r.shapeId),   // hook other panels in here
 *     // for deep links / shared state, spread createExplorerLink(state).options here (see dashboard_state.js)
 *   });
 *   // api.setCountry("GHA"); api.setMetric("download_p50", "layer:literacy"); api.select(shapeId); api.destroy();
 *
 * In React/Vue: call mountAdmin1Explorer inside an effect/onMounted on a ref'd <div>, call api.destroy() on cleanup.
 * Access control is your dashboard's job: serve the bundle folder from behind the same login as the page.
 *
 * Pick a second metric for a bivariate map (e.g. need x connectivity). Darker = higher value.
 * Hatched = few tests (unreliable). Grey = no usable data / not matched with confidence.
 */
const PAL = ["#eff3ff", "#bdd7e7", "#6baed6", "#3182bd", "#08519c"];
// 3x3 bivariate, index = yClass*3 + xClass (x: left->right, y: bottom->top)
const BI = ["#e8e8e8", "#ace4e4", "#5ac8c8", "#dfb0d6", "#a5add3", "#5698b9", "#be64ac", "#8c62aa", "#3b4994"];
const GREY = "#d9d9d9";
const SINCE_LABEL = { "3m": "3 months ago", "6m": "6 months ago", "12m": "a year ago" };
const CHG_COL = { improved: "#1D9E75", worsened: "#D85A30", neutral: "#5F5E5A" };
const MAX_MARKS = 8;
const CACHE_V = "20261221i";
const CSS = `
.a1x{font:14px/1.4 system-ui,sans-serif;color:#1f2933}
.a1x-controls{display:flex;flex-direction:column;gap:.5rem;margin-bottom:.75rem}
.a1x-control-row{display:flex;flex-wrap:wrap;gap:.75rem;align-items:end}
.a1x-controls label{display:flex;flex-direction:column;font-size:12px;color:#52606d}
.a1x-controls select,.a1x-controls input{font:inherit;padding:.35rem .5rem;border:1px solid #cbd5e1;border-radius:6px;background:#fff}
.a1x-month-field{min-width:200px}.a1x-month-value{display:flex;align-items:center;gap:.45rem}.a1x-month-value input{min-width:100px;flex:1}
.a1x-period{white-space:nowrap;font-variant-numeric:tabular-nums}
.a1x-body{display:flex;flex-wrap:wrap;gap:1rem}
.a1x-map{flex:2 1 360px;min-width:300px;position:relative}.a1x-side{flex:1 1 240px;min-width:220px}
.a1x-map-note{margin:0 0 .45rem;font-size:11px;color:#52606d}
.a1x-map-zoom{position:absolute;z-index:2;top:2.5rem;right:.5rem;display:flex;flex-direction:column;gap:3px}
.a1x-map-zoom button{width:30px;height:30px;border:1px solid #94a3b8;border-radius:5px;background:#fff;color:#1f2933;font:bold 18px/1 system-ui,sans-serif;box-shadow:0 1px 3px #0002;cursor:pointer}
.a1x-map-zoom button:hover{background:#e2e8f0}
.a1x-map > svg{display:block;width:100%;height:auto;max-width:560px;max-height:min(65vh,480px);margin:0 auto;background:#f8fafc;border-radius:8px;border:1px solid #475569}
.a1x-map path{stroke:#475569;stroke-width:.8;cursor:pointer;transition:stroke .15s,filter .15s}
.a1x-map path.r{fill-opacity:.88}
.a1x-map path:hover{stroke:#0f172a;stroke-width:1.5;filter:brightness(0.93)}
.a1x-map path.sel{stroke:#0284c7;stroke-width:2.5;filter:drop-shadow(0 2px 4px rgba(0,0,0,0.25))}
.a1x-schools circle{cursor:pointer;stroke:#fff;stroke-width:1;opacity:.88;transition:opacity .18s ease}
.a1x-schools circle:hover{stroke:#0f172a;stroke-width:2;opacity:1}
.a1x-schools.has-selection circle.is-dimmed{opacity:.16;stroke-opacity:.25}
.a1x-schools.has-selection circle.is-dimmed:hover{opacity:.95;stroke-opacity:1;stroke:#0f172a}
.a1x-schools circle.is-selected{opacity:1;stroke:#0f172a}
.a1x-schools circle.a1x-school-halo{pointer-events:none;fill:none;stroke:#0284c7;opacity:.9}
.a1x-schools circle.a1x-school-halo-bg{pointer-events:none;fill:none;stroke:#fff;opacity:.95}
.a1x-school-detail{margin-top:.6rem;padding:.65rem .85rem;border:1px solid #cbd5e1;border-radius:8px;background:#f8fafc;font-size:12px;display:flex;justify-content:space-between;align-items:flex-start;gap:.75rem}
.a1x-school-detail-title-row{display:flex;align-items:center;flex-wrap:wrap;gap:.45rem}
.a1x-school-detail-title{font-weight:700;color:#0f172a;font-size:13px}
.a1x-spark-btn{display:inline-flex;align-items:center;padding:1px 3px;margin:0;border:none;border-radius:4px;background:transparent;cursor:pointer;line-height:1;transition:opacity .15s,background .15s}
.a1x-spark-btn:hover{opacity:.8;background:rgba(15,23,42,.06)}
.a1x-spark-btn:focus-visible{outline:2px solid #2563eb;outline-offset:1px}
.a1x-school-detail-meta{color:#475569;margin-top:2px}
.a1x-school-detail-metrics{display:flex;flex-wrap:wrap;gap:.5rem;margin-top:.45rem}
.a1x-school-detail-pill{background:#fff;border:1px solid #cbd5e1;border-radius:5px;padding:2px 7px;font-size:11px;color:#1e293b}
.a1x-low-sample{display:inline-block;margin-left:4px;padding:0 5px;border-radius:4px;background:#fef3c7;border:1px solid #f59e0b;color:#92400e;font-size:10px;font-weight:700;vertical-align:middle}
.a1x-school-search{display:flex;align-items:center;gap:.35rem}
.a1x-school-search-field{margin-left:auto}
.a1x-school-search input{min-width:220px}
.a1x-school-search button{font:inherit;font-size:12px;padding:.35rem .65rem;border:1px solid #0284c7;border-radius:6px;background:#0284c7;color:#fff;cursor:pointer}
.a1x-school-search button:hover{background:#0369a1}
.a1x-school-search-msg{font-size:11.5px;color:#b45309;text-align:right;margin-top:-.2rem;min-height:0}
.a1x-school-search-msg:empty{display:none}
.a1x-school-detail-close{border:none;background:transparent;color:#64748b;cursor:pointer;font-size:16px;line-height:1;padding:0 4px}
.a1x-school-detail-close:hover{color:#0f172a}
.a1x-modal-backdrop{position:fixed;inset:0;z-index:60;background:rgba(15,23,42,.5);backdrop-filter:blur(2px);display:flex;align-items:center;justify-content:center;padding:16px}
.a1x-modal-card{background:#fff;border-radius:16px;box-shadow:0 25px 50px -12px rgba(0,0,0,.25);border:1px solid #e2e8f0;max-width:576px;width:100%;padding:20px;font:14px/1.4 system-ui,sans-serif;color:#0f172a}
.a1x-modal-head{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;margin-bottom:12px}
.a1x-modal-eyebrow{font-size:11px;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;text-transform:uppercase;letter-spacing:.04em;color:#1d4ed8;font-weight:700}
.a1x-modal-title{font-size:16px;font-weight:700;color:#0f172a;margin:2px 0 0}
.a1x-modal-actions{display:flex;align-items:center;gap:6px}
.a1x-modal-btn{padding:4px 10px;border-radius:8px;border:1px solid #cbd5e1;background:#f8fafc;color:#334155;font-size:12px;font-weight:700;cursor:pointer}
.a1x-modal-btn:hover{background:#e2e8f0}
.a1x-modal-legend{display:flex;flex-wrap:wrap;align-items:center;gap:8px 16px;font-size:12px;color:#334155;margin-top:10px;padding:8px 12px;border-radius:8px;background:#f8fafc;border:1px solid #e2e8f0}
.a1x-modal-source{font-size:11px;color:#64748b;margin-top:8px;font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
.a1x-api-alert{margin:.5rem 0;padding:.65rem .85rem;border:1px solid #f59e0b;border-left:4px solid #d97706;border-radius:8px;background:#fffbeb;color:#92400e;font-size:12.5px;line-height:1.4}
.a1x-api-alert strong{display:block;color:#78350f;margin-bottom:2px}
.a1x-legend{display:flex;gap:2px;align-items:center;margin:.5rem 0;font-size:12px}
.a1x-legend i{display:inline-block;width:26px;height:10px}
.a1x-bi{display:grid;grid-template-columns:repeat(3,18px);gap:1px;margin:.5rem 0}.a1x-bi i{width:18px;height:18px}
.a1x-school-legend{margin-top:.75rem;padding-top:.65rem;border-top:1px solid #d8dfe8;font-size:12px}
.a1x-school-gradient{height:10px;border-radius:4px;margin:.4rem 0}
.a1x-panel h3{margin:.2rem 0}.a1x-muted{color:#52606d;font-size:12px}.a1x-warn{color:#8a4b00;font-size:12px}
.a1x-foot{margin-top:.75rem;font-size:11px;color:#52606d}
`;

export async function mountAdmin1Explorer(el, opts = {}) {
  const d3 = opts.d3 || globalThis.d3;
  if (!d3) throw new Error("d3 v7 is required (load it globally or pass opts.d3)");
  const base = (opts.baseUrl || "./").replace(/\/?$/, "/");
  const getJson = opts.fetchJson || ((u) => fetch(u).then((r) => { if (!r.ok) throw new Error(`${u}: HTTP ${r.status}`); return r.json(); }));
  const doc = el.ownerDocument;
  if (!doc.getElementById("a1x-css")) {
    const s = doc.createElement("style"); s.id = "a1x-css"; s.textContent = CSS; doc.head.appendChild(s);
  }

  const manifest = await getJson(base + "manifest.json");
  const includeSynthetic = opts.includeSynthetic === true;
  const visibleMetrics = manifest.metrics.filter((m) => includeSynthetic || !String(m.id).startsWith("layer:giga_"));
  const M = Object.fromEntries(visibleMetrics.map((m) => [m.id, m]));
  const cache = {};
  const schoolBase = (opts.schoolDataUrl || "./").replace(/\/?$/, "/");
  const syntheticBase = (opts.syntheticDataUrl || opts.baseUrl || "./").replace(/\/?$/, "/");
  const gigaApiKey = (opts.gigaApiKey || "").trim();
  const schoolCache = {};
  const schoolHistoryCache = {};
  const validSchoolModes = ["off", "schools", "gigamaps", "synthetic"];
  const initialSchoolMode = validSchoolModes.includes(opts.schoolMode) ? opts.schoolMode : "off";
  const st = { country: manifest.countries.some((c) => c.iso3 === opts.country) ? opts.country : manifest.countries[0]?.iso3,
               m1: M[opts.metric] ? opts.metric : visibleMetrics[0]?.id,
               m2: M[opts.metric2] && opts.metric2 !== opts.metric ? opts.metric2 : null, t: 0, sel: null, data: null,
               since: ["3m", "6m", "12m"].includes(opts.since) ? opts.since : null, showAll: false,
               schoolMode: initialSchoolMode, schoolMetric: "fixed_avg_d_mbps", schools: null, schoolMeta: null,
               schoolError: null, selectedSchool: null, schoolSearchMsg: "", schoolHistory: null };
  let renderedCountry = null;
  let pendingPeriod = opts.period || null;
  let mapZoom = null;
  let mapSvg = null;
  let mapProjection = null;
  let mapDims = { W: 560, H: 440 };
  let currentZoomK = 1;

  const applySchoolZoomScale = (layer, k) => {
    const scale = Math.max(1, k || 1);
    const schoolsLayer = layer.select("g.a1x-schools");
    if (schoolsLayer.empty()) return;
    const hasSel = schoolsLayer.classed("has-selection");
    schoolsLayer.selectAll("circle.a1x-school-dot")
      .attr("r", (row) => (row === st.selectedSchool ? 6.5 : (hasSel ? 2.5 : 3.2)) / scale)
      .style("stroke-width", (row) => (row === st.selectedSchool ? 2.2 : (hasSel ? 0.7 : 1)) / scale);
    schoolsLayer.selectAll("circle.a1x-school-halo-bg")
      .attr("r", 11.5 / scale)
      .style("stroke-width", 4.5 / scale);
    schoolsLayer.selectAll("circle.a1x-school-halo")
      .attr("r", 11.5 / scale)
      .style("stroke-width", 2.2 / scale);
  };

  const root = d3.select(el).html("").classed("a1x", true);
  const controls = root.append("div").attr("class", "a1x-controls");
  const primaryControls = controls.append("div").attr("class", "a1x-control-row");
  const secondaryControls = controls.append("div").attr("class", "a1x-control-row");
  const body = root.append("div").attr("class", "a1x-body");
  const mapBox = body.append("div").attr("class", "a1x-map");
  const mapNote = mapBox.append("p").attr("class", "a1x-map-note");
  const side = body.append("div").attr("class", "a1x-side");
  const panel = side.append("div").attr("class", "a1x-panel");
  const legendBox = side.append("div").attr("class", "a1x-lg");
  const changeBox = side.append("div").attr("class", "a1x-cl a1x-muted");
  const foot = side.append("div").attr("class", "a1x-foot");

  const field = (row, label, node) => { const l = row.append("label"); l.append("span").text(label); return l.append(node); };
  const selCountry = field(primaryControls, "Country", "select");
  selCountry.selectAll("option").data(manifest.countries).join("option")
    .attr("value", (c) => c.iso3).text((c) => c.name);
  const syncMapNote = () => {
    const msg = st.schoolMode === "schools"
      ? "Map fill and test counts are M-Lab regional measurements. School dots show OpenStreetMap school locations with Ookla area-level (~600 m tile) speed proxies, not direct school measurements. Zoom with the wheel or controls; drag to pan."
      : st.schoolMode === "gigamaps"
        ? "Map fill and test counts are M-Lab regional measurements. Live GigaMaps school layer requires a GigaMaps API key. Zoom with the wheel or controls; drag to pan."
        : st.schoolMode === "synthetic"
          ? "Map fill and test counts are M-Lab regional measurements. School dots shown are SYNTHETIC placeholder records (not real schools). Zoom with the wheel or controls; drag to pan."
          : "Map fill and test counts are M-Lab regional measurements. Zoom with the wheel or controls; drag to pan.";
    mapNote.text(msg);
  };
  const metricOptions = (sel, withNone) => {
    if (withNone) sel.append("option").attr("value", "").text("None (single map)");
    const kinds = d3.group(visibleMetrics, (m) => m.kind || "other");
    for (const [k, ms] of kinds) sel.append("optgroup").attr("label", k)
      .selectAll("option").data(ms).join("option").attr("value", (m) => m.id).text((m) => m.label);
  };
  const selM1 = field(primaryControls, "Show", "select"); metricOptions(selM1, false);
  const selM2 = field(primaryControls, "Compare with", "select"); metricOptions(selM2, true);
  const selSchools = field(primaryControls, "School points", "select");
  selSchools.selectAll("option").data([
    { value: "off", label: "Off" },
    { value: "schools", label: "OSM schools + Ookla proxy" },
    { value: "gigamaps", label: "GigaMaps API (live)" },
    { value: "synthetic", label: "Synthetic data (for demo/preview only)" },
  ]).join("option").attr("value", (d) => d.value).text((d) => d.label);
  const proxySchoolMetrics = [
    { id: "fixed_avg_d_mbps", label: "Fixed download (Mbps, area proxy)", unit: " Mbps" },
    { id: "mobile_avg_d_mbps", label: "Mobile download (Mbps, area proxy)", unit: " Mbps" },
    { id: "fixed_avg_lat_ms", label: "Fixed latency (ms, area proxy)", unit: " ms" },
    { id: "mobile_avg_lat_ms", label: "Mobile latency (ms, area proxy)", unit: " ms" },
    { id: "ookla_matched", label: "Ookla tile coverage", unit: "" },
  ];
  const legacySchoolMetrics = [
    { id: "download_median_30d_mbps", label: "30-day download (Mbps)", unit: " Mbps" },
    { id: "latency_median_30d_ms", label: "30-day latency (ms)", unit: " ms" },
    { id: "uptime_mean_30d_pct", label: "30-day uptime (%)", unit: "%" },
    { id: "connectivity_status", label: "Connectivity status", unit: "" },
  ];
  const activeSchoolMetrics = () => st.schoolMeta?.source === "osm_ookla_proxy" ? proxySchoolMetrics : legacySchoolMetrics;
  const selSchoolMetric = field(primaryControls, "Dot color ⓘ", "select");
  d3.select(selSchoolMetric.node().parentNode)
    .attr("title", "Colors each OpenStreetMap school dot by the ~600 m Ookla Open Data tile around it: Fixed/Mobile download (High ≥20 Mbps, Moderate 5–<20 Mbps, Low <5 Mbps), latency (ms), or Ookla tile match.");
  selSchoolMetric.selectAll("option").data(proxySchoolMetrics).join("option")
    .attr("value", (d) => d.id).text((d) => d.label);
  if (typeof window.createVizExportButton === "function") {
    primaryControls.node().appendChild(
      window.createVizExportButton(el, {
        title: "Subnational Connectivity & School Explorer",
        tooltip: "Download current map & panel view as PNG",
      })
    );
  }

  const monthField = secondaryControls.append("label").attr("class", "a1x-month-field");
  monthField.append("span").text("Month");
  const monthValue = monthField.append("div").attr("class", "a1x-month-value");
  const slider = monthValue.append("input").attr("type", "range").attr("min", 0).attr("value", 0);
  const tLabel = monthValue.append("span").attr("class", "a1x-muted a1x-period");
  const selSince = field(secondaryControls, "Highlight changes", "select");
  const schoolListId = `a1x-school-list-${Math.random().toString(36).slice(2, 8)}`;
  const searchField = secondaryControls.append("label").attr("class", "a1x-school-search-field");
  searchField.append("span").text("Locate school");
  const searchWrap = searchField.append("div").attr("class", "a1x-school-search");
  const schoolSearchInput = searchWrap.append("input")
    .attr("type", "search")
    .attr("list", schoolListId)
    .attr("placeholder", "School name…");
  const schoolSearchBtn = searchWrap.append("button").attr("type", "button").text("Find");
  const schoolDatalist = searchWrap.append("datalist").attr("id", schoolListId);
  const schoolSearchMsg = controls.append("div").attr("class", "a1x-school-search-msg");

  foot.html(
    `<div>${manifest.caveats.map((c) => `<div>• ${c}</div>`).join("")}</div>` +
    `<div style="margin-top:.4rem">${manifest.attribution.join(" ")} Built ${manifest.built.slice(0, 10)}.</div>`);

  const val = (sh, id, i) => { const a = sh.metrics[id]; return !a ? null : a.length === 1 ? a[0] : (a[i] ?? null); };
  const low = (sh, id, i) => { const s = M[id]?.source; return !!(s && sh.low[s] && sh.low[s][i]); };
  const fmt = (id, v) => v == null ? "no data" : `${v.toFixed(M[id]?.decimals ?? 1)} ${M[id]?.unit || ""}`.trim();
  const valuesAtPeriod = (id) => Object.values(st.data.series.shapes)
    .map((shape) => val(shape, id, st.t))
    .filter(Number.isFinite);

  const changeRecs = () => (st.since && st.data.changes ? (st.data.changes.since[st.since] || []) : []).filter((r) => r.metric === st.m1);
  const per = (p) => (p[0] === p[1] ? p[0] : `${p[0]} to ${p[1]}`);
  function sentence(r) {   // every number comes from the record; nothing is invented here
    const m = M[r.metric] || { label: r.metric };
    if (r.type === "new") return `${m.label}: usable data appeared (${per(r.toPeriods)}); there was none in ${per(r.fromPeriods)}.`;
    if (r.type === "missing") return `${m.label}: ` + (r.reason === "too_few_tests"
      ? `too few tests to report in ${per(r.toPeriods)}.` : `no data in ${per(r.toPeriods)}; there was in ${per(r.fromPeriods)}.`);
    return `${m.label} ${r.direction === "down" ? "fell" : "rose"} from ${fmt(r.metric, r.from)} to ${fmt(r.metric, r.to)} ` +
      `(average of ${per(r.toPeriods)} vs ${per(r.fromPeriods)}). Before the change its monthly values typically stayed ` +
      `between ${fmt(r.metric, r.usual[0])} and ${fmt(r.metric, r.usual[1])}. It is a measured change, not an explanation.`;
  }
  const glyph = (r) => (r.type === "new" ? "+" : r.type === "missing" ? "–" : r.direction === "up" ? "↑" : "↓");

  const schoolMetricValue = (row, metric) => {
    const value = row[metric];
    return value == null || value === "" || !Number.isFinite(Number(value)) ? null : Number(value);
  };
  const LOW_SAMPLE_DEVICES = 3;
  const LOW_SAMPLE_TESTS = 5;
  const sampleInfo = (row, kind) => {
    const tests = schoolMetricValue(row, `${kind}_tests`);
    const devices = schoolMetricValue(row, `${kind}_devices`);
    if (tests == null && devices == null) return null;
    const lowSample = (devices != null && devices < LOW_SAMPLE_DEVICES) || (tests != null && tests < LOW_SAMPLE_TESTS);
    return { tests, devices, lowSample };
  };
  const sampleText = (info) => {
    if (!info) return "";
    const d = info.devices != null ? `${info.devices} ${info.devices === 1 ? "device" : "devices"}` : "? devices";
    const t = info.tests != null ? `${info.tests} ${info.tests === 1 ? "test" : "tests"}` : "? tests";
    return `${d} / ${t}`;
  };
  const historyFor = (iso3, meta) => {
    const file = meta?.history_file;
    if (!file) return Promise.resolve(null);
    return (schoolHistoryCache[iso3] ||= getJson(`${schoolBase}${file}?v=${CACHE_V}`).catch(() => null));
  };
  const schoolsFor = (iso3, mode = "schools") => {
    const cacheKey = `${mode}:${iso3}`;
    if (mode === "gigamaps") {
      if (!gigaApiKey) {
        return Promise.reject(new Error("GigaMaps API key not entered. Configure GIGA_API_KEY to load live school connectivity data."));
      }
      return (schoolCache[cacheKey] ||= fetch(`https://api.giga.school/v1/schools?country_code=${iso3}&connectivity=true`, {
        headers: { Authorization: gigaApiKey },
      }).then((r) => {
        if (!r.ok) throw new Error(`GigaMaps API HTTP ${r.status}`);
        return r.json();
      }).then((payload) => {
        const rows = Array.isArray(payload) ? payload : (payload?.rows || payload?.schools || payload?.data || []);
        return { rows, synthetic: false, source: "gigamaps_live", asOf: payload?.asOf || "live", nTotal: rows.length, nShown: rows.length };
      }));
    }
    const dir = mode === "synthetic" ? syntheticBase : schoolBase;
    return (schoolCache[cacheKey] ||= getJson(`${dir}${iso3}_schools.json?v=${CACHE_V}`)
      .then((payload) => {
        const rows = Array.isArray(payload) ? payload : payload?.rows;
        if (!Array.isArray(rows)) throw new Error("unexpected school data format");
        const synthetic = mode === "synthetic" || (Array.isArray(payload)
          ? rows.some((row) => row.synthetic === true || row.synthetic === "True" || row.synthetic === 1)
          : payload.synthetic === true);
        return {
          rows,
          synthetic,
          source: Array.isArray(payload) ? null : (payload.source || null),
          asOf: Array.isArray(payload) ? null : (payload.asOf || null),
          nTotal: Array.isArray(payload) ? rows.length : (payload.n_total ?? rows.length),
          nShown: Array.isArray(payload) ? rows.length : (payload.n_shown ?? rows.length),
          history_file: Array.isArray(payload) ? null : (payload.history_file || null),
          history_quarters: Array.isArray(payload) ? [] : (payload.history_quarters || []),
        };
      }));
  };

  function renderSchoolLayer(svg, projection, geo, W, H) {
    svg.selectAll("g.a1x-schools").remove();
    mapBox.selectAll("div.a1x-school-detail").remove();
    mapBox.selectAll("div.a1x-api-alert").remove();
    const metricsList = activeSchoolMetrics();
    if (!metricsList.some((m) => m.id === st.schoolMetric)) {
      st.schoolMetric = metricsList[0].id;
    }
    selSchoolMetric.selectAll("option").data(metricsList).join("option")
      .attr("value", (d) => d.id).text((d) => d.label);
    selSchoolMetric.property("value", st.schoolMetric);

    const metric = metricsList.find((m) => m.id === st.schoolMetric) || metricsList[0];
    const hasSchoolLayer = st.schoolMode !== "off";
    d3.select(selSchoolMetric.node().parentNode).style("display", hasSchoolLayer ? null : "none");
    searchField.style("display", hasSchoolLayer ? null : "none");
    schoolSearchMsg.text(st.schoolSearchMsg || "");
    if (!hasSchoolLayer) return;
    if (st.schoolMode === "gigamaps" && st.schoolError) {
      mapBox.insert("div", "svg").attr("class", "a1x-api-alert")
        .html(`<strong>GigaMaps API key not configured</strong>${st.schoolError}`);
      const schoolLegend = legendBox.append("div").attr("class", "a1x-school-legend");
      schoolLegend.append("div").attr("class", "a1x-api-alert")
        .html(`<strong>GigaMaps API (live)</strong>${st.schoolError}`);
      return;
    }
    const synthetic = st.schoolMode === "synthetic" || (st.schoolMeta?.synthetic ?? false);
    const isProxy = st.schoolMeta?.source === "osm_ookla_proxy";

    const featureById = new Map(geo.features.map((feature) => [feature.properties.shapeID, feature]));
    const rows = (st.schools || []).filter((school) => {
      const lon = Number(school.longitude), lat = Number(school.latitude);
      const feature = featureById.get(school.admin1_id);
      return Number.isFinite(lon) && Number.isFinite(lat) && lon !== 0 && lat !== 0 && feature;
    });
    const isDownloadMetric = ["fixed_avg_d_mbps", "mobile_avg_d_mbps", "download_median_30d_mbps"].includes(metric.id);
    const isLatencyMetric = ["fixed_avg_lat_ms", "mobile_avg_lat_ms", "latency_median_30d_ms"].includes(metric.id);
    const values = rows.map((row) => schoolMetricValue(row, metric.id)).filter((value) => value != null);
    const [min, max] = values.length ? d3.extent(values) : [0, 1];
    const color = d3.scaleSequential()
      .domain(min === max ? [min - 1, max + 1] : [min, max])
      .interpolator(isLatencyMetric ? d3.interpolateYlOrRd : d3.interpolateYlGnBu);
    const schoolColors = { connected: "#00c781", notConnected: "#ff5a4f", high: "#00c781",
      moderate: "#eac800", low: "#f45140", unknown: "#2196f3" };
    const connectivityStatus = (row) => {
      const status = String(row.connectivity_govt ?? "").trim().toLowerCase();
      if (["yes", "connected", "true", "1"].includes(status)) return "connected";
      if (["no", "not connected", "false", "0"].includes(status)) return "notConnected";
      return "unknown";
    };
    const speedBand = (value) => value == null ? "unknown" : value >= 20 ? "high" : value >= 5 ? "moderate" : "low";
    const colorFor = (row) => {
      if (metric.id === "connectivity_status") return schoolColors[connectivityStatus(row)];
      if (metric.id === "ookla_matched") return row.ookla_matched ? schoolColors.connected : schoolColors.unknown;
      const value = schoolMetricValue(row, metric.id);
      if (value == null) return schoolColors.unknown;
      if (isDownloadMetric) return schoolColors[speedBand(value)];
      return color(value);
    };
    const formatMetricValue = (row) => {
      if (metric.id === "connectivity_status") {
        const s = connectivityStatus(row);
        return s === "connected" ? "Connected" : s === "notConnected" ? "Not connected" : "Unknown";
      }
      if (metric.id === "ookla_matched") {
        return row.ookla_matched ? "Matched (~600m tile)" : null;
      }
      const v = schoolMetricValue(row, metric.id);
      return v == null ? null : `${v.toFixed(1)}${metric.unit}`;
    };

    const hasSelection = Boolean(st.selectedSchool && rows.includes(st.selectedSchool));
    const marks = svg.append("g").attr("class", hasSelection ? "a1x-schools has-selection" : "a1x-schools");
    const dots = marks.selectAll("circle.a1x-school-dot").data(rows).join("circle")
      .attr("class", (row) => {
        if (!hasSelection) return "a1x-school-dot";
        return row === st.selectedSchool ? "a1x-school-dot is-selected" : "a1x-school-dot is-dimmed";
      })
      .attr("cx", (row) => projection([Number(row.longitude), Number(row.latitude)])[0])
      .attr("cy", (row) => projection([Number(row.longitude), Number(row.latitude)])[1])
      .attr("fill", colorFor)
      .on("click", (event, row) => {
        event.stopPropagation();
        st.selectedSchool = row;
        st.schoolSearchMsg = "";
        if (isProxy && row.quadkey && !st.schoolHistory && st.schoolMeta?.history_file) {
          const reqCountry = st.country;
          historyFor(reqCountry, st.schoolMeta).then((h) => {
            if (st.country === reqCountry) { st.schoolHistory = h; renderMap(); }
          });
        }
        api.select(row.admin1_id);
      });
    dots.append("title").text((row) => {
        const prefix = synthetic ? "SYNTHETIC DEMO" : isProxy ? "OSM + OOKLA PROXY" : "GIGA SCHOOL DATA";
        const formatted = formatMetricValue(row);
        const kind = metric.id.startsWith("mobile_") ? "mobile" : metric.id.startsWith("fixed_") ? "fixed" : null;
        const sInfo = isProxy && kind ? sampleInfo(row, kind) : null;
        const sTag = sInfo ? ` · ${sampleText(sInfo)}${sInfo.lowSample ? " ⚠ low sample" : ""}` : "";
        return formatted != null
          ? `${prefix} · ${row.school_name} · ${row.admin1_boundary} · ${metric.label}: ${formatted}${sTag}`
          : `${prefix} · ${row.school_name} · ${row.admin1_boundary}`;
      });
    if (hasSelection) {
      const selPt = projection([Number(st.selectedSchool.longitude), Number(st.selectedSchool.latitude)]);
      if (selPt && Number.isFinite(selPt[0]) && Number.isFinite(selPt[1])) {
        marks.append("circle").attr("class", "a1x-school-halo-bg").attr("cx", selPt[0]).attr("cy", selPt[1]);
        marks.append("circle").attr("class", "a1x-school-halo").attr("cx", selPt[0]).attr("cy", selPt[1]);
      }
      dots.filter((row) => row === st.selectedSchool).raise();
    }
    applySchoolZoomScale(svg, currentZoomK);

    if (st.selectedSchool && rows.includes(st.selectedSchool)) {
      const row = st.selectedSchool;
      const hist = (isProxy && row.quadkey && st.schoolHistory?.tiles) ? st.schoolHistory.tiles[row.quadkey] : null;
      const quarters = st.schoolHistory?.quarters || [];
      const fixedVals = hist?.f ? hist.f.map((x) => (x && x[0] != null ? x[0] : null)) : [];
      const mobileVals = hist?.m ? hist.m.map((x) => (x && x[0] != null ? x[0] : null)) : [];
      const fixedCount = fixedVals.filter((v) => v != null).length;
      const mobileCount = mobileVals.filter((v) => v != null).length;
      const hasTrendLine = quarters.length >= 2 && (fixedCount >= 2 || mobileCount >= 2);
      const hasAnyHist = fixedCount > 0 || mobileCount > 0;
      const detailBox = mapBox.append("div").attr("class", "a1x-school-detail");
      const info = detailBox.append("div").style("flex", "1");
      const titleRow = info.append("div").attr("class", "a1x-school-detail-title-row");
      titleRow.append("div").attr("class", "a1x-school-detail-title").text(row.school_name || "Unnamed school");
      if (hasTrendLine) {
        const preferMobile = metric.id.startsWith("mobile_") && mobileCount >= 2;
        const sparkVals = preferMobile || fixedCount < 2 ? mobileVals : fixedVals;
        const sparkColor = preferMobile || fixedCount < 2 ? "#d97706" : "#2563eb";
        const sparkBtn = titleRow.append("button")
          .attr("type", "button")
          .attr("class", "a1x-spark-btn")
          .attr("title", `Click for quarterly Ookla tile trend (${quarters[0]}–${quarters[quarters.length - 1]})`)
          .attr("aria-label", `Open quarterly Ookla trend for ${row.school_name || "this school"}`)
          .on("click", (e) => {
            e.stopPropagation();
            openSchoolTrendModal(row, hist, quarters, st.schoolMeta?.asOf || "");
          });
        sparkBtn.html(miniSparkSvg(sparkVals, sparkColor));
      }
      info.append("div").attr("class", "a1x-school-detail-meta")
        .text(`${row.admin1_boundary || "Unknown region"} · ${isProxy ? "OSM + Ookla ~600 m tile proxy" : synthetic ? "Synthetic data (for demo/preview only)" : "Giga school data"}`);
      const pills = info.append("div").attr("class", "a1x-school-detail-metrics");
      let hasAnyMetric = false;
      for (const m of metricsList) {
        if (m.id === "ookla_matched" || m.id === "connectivity_status") continue;
        const mv = schoolMetricValue(row, m.id);
        if (mv != null) {
          hasAnyMetric = true;
          const pill = pills.append("span").attr("class", "a1x-school-detail-pill");
          pill.append("span").text(`${m.label}: ${mv.toFixed(1)}${m.unit}`);
          if (isProxy && (m.id === "fixed_avg_d_mbps" || m.id === "mobile_avg_d_mbps")) {
            const sInfo = sampleInfo(row, m.id.startsWith("fixed_") ? "fixed" : "mobile");
            if (sInfo) {
              pill.append("span").style("color", "#475569").text(` (${sampleText(sInfo)})`);
              if (sInfo.lowSample) {
                pill.append("span").attr("class", "a1x-low-sample")
                  .attr("title", `Low sample: fewer than ${LOW_SAMPLE_DEVICES} devices or ${LOW_SAMPLE_TESTS} tests in this ~600 m tile`)
                  .text("Low sample");
              }
            }
          }
        }
      }
      if (!hasAnyMetric) {
        const asOfLabel = st.schoolMeta?.asOf || "";
        let msg;
        if (isProxy) {
          if (hasAnyHist) {
            msg = `No ${asOfLabel || "current-quarter"} tile reading — earlier quarters available${hasTrendLine ? " (click trend line)" : ""}.`;
          } else if (!st.schoolHistory && row.quadkey && st.schoolMeta?.history_file) {
            msg = `No ${asOfLabel || "current-quarter"} tile reading — checking quarterly history…`;
          } else {
            msg = `No Ookla ~600 m tile recorded${asOfLabel ? ` (${asOfLabel})` : ""}.`;
          }
        } else {
          msg = "No school-level speed metrics recorded.";
        }
        pills.append("span").attr("class", "a1x-muted").text(msg);
      }
      detailBox.append("button").attr("type", "button").attr("class", "a1x-school-detail-close")
        .attr("aria-label", "Close school details").text("×")
        .on("click", () => { st.selectedSchool = null; renderMap(); });
    }

    const schoolLegend = legendBox.append("div").attr("class", "a1x-school-legend");
    const legendTitle = metric.id === "download_median_30d_mbps" ? "Average Download Speed" : metric.label;
    const legendHeading = synthetic ? "Synthetic school demo" : isProxy ? "OSM schools + Ookla proxy" : "Giga school data";
    schoolLegend.append("strong").text(`${legendHeading} · ${legendTitle}`);
    if (metric.id === "connectivity_status" || metric.id === "ookla_matched") {
      const legendRow = schoolLegend.append("div").attr("class", "a1x-legend");
      const items = metric.id === "ookla_matched"
        ? [["Matched (~600m tile)", schoolColors.connected], ["No Ookla tile", schoolColors.unknown]]
        : [["Connected", schoolColors.connected], ["Not connected", schoolColors.notConnected], ["Unknown", schoolColors.unknown]];
      for (const [label, fill] of items) {
        const item = legendRow.append("span").style("display", "inline-flex").style("align-items", "center").style("gap", "3px");
        item.append("i").style("background", fill).style("width", "9px").style("height", "9px").style("border-radius", "50%");
        item.append("span").text(label);
      }
    } else if (isDownloadMetric) {
      const legendRow = schoolLegend.append("div").attr("class", "a1x-legend");
      for (const [label, fill] of [
        ["High", schoolColors.high], ["Moderate", schoolColors.moderate],
        ["Low", schoolColors.low], ["Unknown / no tile", schoolColors.unknown],
      ]) {
        const item = legendRow.append("span").style("display", "inline-flex").style("align-items", "center").style("gap", "3px");
        item.append("i").style("background", fill).style("width", "9px").style("height", "9px").style("border-radius", "50%");
        item.append("span").text(label);
      }
      schoolLegend.append("div").attr("class", "a1x-muted")
        .text(isProxy
          ? `Ookla ${st.schoolMeta?.asOf || ""} tile median (~600 m) · Unified benchmark 20 Mbps (High ≥20; Moderate 5–<20; Low <5).`
          : "30-day median · Unified benchmark 20 Mbps (High ≥20; Moderate 5–<20; Low <5).");
    } else {
      schoolLegend.append("div").attr("class", "a1x-school-gradient")
        .style("background", `linear-gradient(to right, ${color(min)}, ${color(max)})`);
      schoolLegend.append("div").attr("class", "a1x-muted")
        .text(values.length
          ? `${min.toFixed(1)}${metric.unit} to ${max.toFixed(1)}${metric.unit} · ${rows.length.toLocaleString()} schools on map` +
            (st.schoolMeta?.asOf ? ` · ${isProxy ? "Ookla" : "measurements"} ${st.schoolMeta.asOf}` : "")
          : "No schools with usable values on map.");
    }
    if (isProxy && st.schoolMeta?.nTotal != null) {
      const shown = st.schoolMeta.nShown ?? rows.length;
      const total = st.schoolMeta.nTotal;
      schoolLegend.append("div").attr("class", "a1x-muted")
        .text(shown < total
          ? `Showing ${shown.toLocaleString()} of ${total.toLocaleString()} OpenStreetMap schools (Ookla-matched prioritized).`
          : `${total.toLocaleString()} OpenStreetMap schools in country.`);
    }
    schoolLegend.append("div").attr("class", "a1x-warn")
      .text(synthetic
        ? "Synthetic placeholder values, not observed school data; separate from the M-Lab regional fill."
        : isProxy
          ? "Area-level proxy: speeds reflect Speedtest users in the ~600 m Ookla tile around each OpenStreetMap school, not direct school measurements."
          : "Metered schools are a non-random subset; regional quality estimates describe measured schools only.");
    if (st.schoolError) {
      schoolLegend.append("div").attr("class", "a1x-warn").text(`Could not load school data: ${st.schoolError}`);
    }
  }

  function rewindGeo(geo) {
    if (!geo || !geo.features) return;
    for (const f of geo.features) {
      if (!f.geometry) continue;
      if (d3.geoArea(f) > 2 * Math.PI) {
        if (f.geometry.type === "Polygon") {
          f.geometry.coordinates.forEach(r => r.reverse());
        } else if (f.geometry.type === "MultiPolygon") {
          f.geometry.coordinates.forEach(poly => poly.forEach(r => r.reverse()));
        }
      }
    }
  }

  async function load(iso3) {
    if (!cache[iso3]) {
      const [geo, series, changes] = await Promise.all([getJson(`${base}${iso3}.geojson`), getJson(`${base}${iso3}.series.json`),
        getJson(`${base}${iso3}.changes.json`).catch(() => null)]);   // changes file is optional
      rewindGeo(geo);
      cache[iso3] = { geo, series, changes };
    }
    st.data = cache[iso3];
  }

  function colourFn() {
    const sh = st.data.series.shapes;
    const v1 = valuesAtPeriod(st.m1);
    if (!st.m2) {
      const q = d3.scaleQuantile().domain(v1.length ? v1 : [0, 1]).range(PAL);
      const [min, max] = v1.length ? d3.extent(v1) : [null, null];
      if (min !== null && min === max) {
        return {
          fn: (s, i) => val(s, st.m1, i) == null ? GREY : PAL[2],
          q,
          constant: min,
        };
      }
      return { fn: (s, i) => { const v = val(s, st.m1, i); return v == null ? GREY : q(v); }, q };
    }
    const terc = (v) => { const a = v.slice().sort(d3.ascending); return [d3.quantile(a, 1 / 3), d3.quantile(a, 2 / 3)]; };
    const t1 = terc(v1), t2 = terc(valuesAtPeriod(st.m2));
    const cls = (v, t) => (v < t[0] ? 0 : v < t[1] ? 1 : 2);
    return { fn: (s, i) => {
      const a = val(s, st.m1, i), b = val(s, st.m2, i);
      return a == null || b == null ? GREY : BI[cls(b, t2) * 3 + cls(a, t1)];
    }, bi: true, sh };
  }

  function legend(c) {
    const box = legendBox.html("");
    if (c.bi) {
      box.append("div").attr("class", "a1x-muted")
        .text(`→ ${M[st.m1].label} (low to high)    ↑ ${M[st.m2].label} (low to high)`);
      const g = box.append("div").attr("class", "a1x-bi");
      for (let y = 2; y >= 0; y--) for (let x = 0; x < 3; x++) g.append("i").style("background", BI[y * 3 + x]);
    } else {
      const row = box.append("div").attr("class", "a1x-legend");
      const values = valuesAtPeriod(st.m1);
      if (!values.length) {
        row.append("span").text("No usable regional measurements for this period.");
        return;
      }
      if (c.constant !== undefined) {
        row.append("i").style("background", PAL[2]);
        row.append("span").text(`All measured regions: ${fmt(st.m1, c.constant)}`);
        return;
      }
      const [lo, hi] = d3.extent(values);
      const bounds = [lo, ...c.q.quantiles(), hi];
      PAL.forEach((color, i) => {
        const item = row.append("span").style("display", "inline-flex").style("align-items", "center").style("gap", "3px");
        item.append("i").style("background", color);
        item.append("span").text(`${fmt(st.m1, bounds[i])}–${fmt(st.m1, bounds[i + 1])}`);
      });
    }
  }

  function spark(vals, nat, i, ov = null, w = 260, h = 88, opts = {}) {
    const pts = vals.concat(nat || [], ov ? ov.usual : []).filter((v) => v != null);
    if (vals.length < 2 || !pts.length) return `<div class="a1x-muted">Single value (no time series)</div>`;
    const labels = Array.isArray(opts.labels) ? opts.labels : [];
    const ml = 36, mr = 10, mt = 8, mb = labels.length ? 18 : 8;
    const x = d3.scaleLinear().domain([0, vals.length - 1]).range([ml, w - mr]);
    let [yLo, yHi] = d3.extent(pts);
    if (yLo === yHi) {
      const pad = Math.max(1, Math.abs(yLo) * 0.2);
      yLo = yLo >= 0 ? Math.max(0, yLo - pad) : yLo - pad;
      yHi = yHi + pad;
    }
    const y = d3.scaleLinear().domain([yLo, yHi]).nice(3).range([h - mb, mt]);
    const yTicks = y.ticks(3);
    const fmtTick = (v) => {
      if (Math.abs(v) >= 100) return Math.round(v).toString();
      if (Math.abs(v) >= 10) return Number.isInteger(v) ? v.toString() : v.toFixed(1);
      return Number.isInteger(v) ? v.toString() : v.toFixed(1);
    };
    const gridAndYTicks = yTicks.map((tv) => {
      const py = y(tv).toFixed(1);
      return `<line x1="${ml}" x2="${w - mr}" y1="${py}" y2="${py}" stroke="#e2e8f0" stroke-width="0.75"/>` +
        `<line x1="${ml - 3}" x2="${ml}" y1="${py}" y2="${py}" stroke="#94a3b8" stroke-width="1"/>` +
        `<text x="${ml - 5}" y="${py}" dy="0.32em" text-anchor="end" font-size="9" fill="#64748b">${fmtTick(tv)}</text>`;
    }).join("");
    const axes = `<line x1="${ml}" x2="${ml}" y1="${mt}" y2="${h - mb}" stroke="#94a3b8" stroke-width="1"/>` +
      `<line x1="${ml}" x2="${w - mr}" y1="${h - mb}" y2="${h - mb}" stroke="#94a3b8" stroke-width="1"/>`;
    let xTicks = "";
    if (labels.length === vals.length) {
      const idxs = vals.length >= 5 && w >= 210
        ? [[0, "start"], [Math.floor((vals.length - 1) / 2), "middle"], [vals.length - 1, "end"]]
        : [[0, "start"], [vals.length - 1, "end"]];
      xTicks = idxs.map(([k, anchor]) => {
        const px = x(k).toFixed(1);
        const lbl = labels[k] ?? "";
        return `<line x1="${px}" x2="${px}" y1="${h - mb}" y2="${h - mb + 3}" stroke="#94a3b8" stroke-width="1"/>` +
          `<text x="${px}" y="${h - 3}" text-anchor="${anchor}" font-size="9" fill="#64748b">${lbl}</text>`;
      }).join("");
    }
    const line = d3.line().defined((v) => v != null).x((v, k) => x(k)).y((v) => y(v));
    const dots = opts.showDots
      ? vals.map((v, k) => v != null && k !== i ? `<circle cx="${x(k)}" cy="${y(v)}" r="2" fill="#08519c"/>` : "").join("")
      : "";
    const cur = vals[i] != null ? `<circle cx="${x(i)}" cy="${y(vals[i])}" r="3" fill="#08519c" stroke="#fff" stroke-width="1"/>` : "";
    const band = ov ? `<rect x="${ml}" width="${Math.max(0, w - ml - mr)}" y="${y(ov.usual[1])}" height="${Math.max(1, y(ov.usual[0]) - y(ov.usual[1]))}" fill="#9aa5b1" opacity=".2"/>` +
      `<line x1="${ml}" x2="${w - mr}" y1="${y(ov.from)}" y2="${y(ov.from)}" stroke="#9aa5b1" stroke-dasharray="4 3"/>` : "";
    return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" role="img" aria-label="trend" style="display:block;overflow:visible">${gridAndYTicks}${band}${axes}${xTicks}` +
      (nat ? `<path d="${line(nat) || ""}" fill="none" stroke="#9aa5b1" stroke-dasharray="3 3"/>` : "") +
      `<path d="${line(vals) || ""}" fill="none" stroke="#08519c" stroke-width="2"/>${dots}${cur}</svg>`;
  }

  function miniSparkSvg(vals, strokeColor = "#2563eb") {
    const pts = vals.map((v, i) => (v != null && Number.isFinite(v) ? { i, v } : null)).filter(Boolean);
    if (pts.length < 2) return "";
    const w = 56, h = 18, pad = 2;
    const minV = Math.min(...pts.map((p) => p.v));
    const maxV = Math.max(...pts.map((p) => p.v));
    const spanV = maxV - minV || 1;
    const spanI = Math.max(1, pts[pts.length - 1].i - pts[0].i);
    const coords = pts.map((p) => {
      const x = pad + ((p.i - pts[0].i) / spanI) * (w - 2 * pad);
      const y = h - pad - ((p.v - minV) / spanV) * (h - 2 * pad);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    });
    const last = coords[coords.length - 1].split(",");
    return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" style="display:inline-block;vertical-align:middle;flex-shrink:0" aria-hidden="true">` +
      `<polyline fill="none" stroke="${strokeColor}" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" points="${coords.join(" ")}" />` +
      `<circle cx="${last[0]}" cy="${last[1]}" r="2.2" fill="${strokeColor}" /></svg>`;
  }

  function openSchoolTrendModal(row, hist, quarters, asOf) {
    const existing = doc.getElementById("a1x-school-trend-modal");
    if (existing) existing.remove();
    const seriesList = [
      { key: "f", label: "Fixed download (Mbps)", color: "#2563eb", dash: "" },
      { key: "m", label: "Mobile download (Mbps)", color: "#d97706", dash: "4 2" },
    ].map((s) => {
      const raw = hist?.[s.key] || [];
      const vals = raw.map((x) => (x && x[0] != null ? Number(x[0]) : null));
      const pts = raw.map((x, idx) => (x && x[0] != null
        ? { idx, q: quarters[idx], v: Number(x[0]), lat: x[1], tests: x[2], devices: x[3] }
        : null)).filter(Boolean);
      return { ...s, vals, pts };
    }).filter((s) => s.pts.length > 0);
    if (!seriesList.length || !quarters.length) return;

    const allVals = seriesList.flatMap((s) => s.pts.map((p) => p.v));
    const minV = Math.min(...allVals);
    const maxV = Math.max(...allVals);
    const padV = (maxV - minV) * 0.12 || 2;
    const yMin = Math.max(0, minV - padV);
    const yMax = maxV + padV;
    const yMid = (yMin + yMax) / 2;
    const W = 480, H = 195, L = 44, R = 16, T = 16, B = 28;
    const toX = (idx) => L + (quarters.length > 1 ? (idx / (quarters.length - 1)) * (W - L - R) : (W - L - R) / 2);
    const toY = (v) => H - B - ((v - yMin) / ((yMax - yMin) || 1)) * (H - T - B);

    const linesSvg = seriesList.map((s) => {
      const coords = s.pts.map((p) => `${toX(p.idx).toFixed(1)},${toY(p.v).toFixed(1)}`).join(" ");
      const dots = s.pts.map((p) => {
        const meta = [];
        if (p.devices != null) meta.push(`${p.devices} dev`);
        if (p.tests != null) meta.push(`${p.tests} tests`);
        const suffix = meta.length ? ` (${meta.join(", ")})` : "";
        return `<circle cx="${toX(p.idx).toFixed(1)}" cy="${toY(p.v).toFixed(1)}" r="3.4" fill="${s.color}" stroke="#fff" stroke-width="1">` +
          `<title>${s.label} · ${p.q}: ${p.v.toFixed(1)} Mbps${suffix}</title></circle>`;
      }).join("");
      return (s.pts.length >= 2
        ? `<polyline fill="none" stroke="${s.color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"${s.dash ? ` stroke-dasharray="${s.dash}"` : ""} points="${coords}" />`
        : "") + dots;
    }).join("");

    const xLabels = quarters.map((q, idx) => (idx === 0 || idx === quarters.length - 1 || idx % Math.max(1, Math.floor(quarters.length / 5)) === 0)
      ? `<text x="${toX(idx).toFixed(1)}" y="${H - 8}" text-anchor="middle" font-size="10" fill="#64748b">${q}</text>`
      : "").join("");

    const swatch = (color, dash) => `<svg width="22" height="10" viewBox="0 0 22 10" style="display:inline-block;flex-shrink:0" aria-hidden="true">` +
      `<line x1="1" y1="5" x2="21" y2="5" stroke="${color}" stroke-width="2.4" stroke-linecap="round"${dash ? ` stroke-dasharray="${dash}"` : ""} />` +
      `<circle cx="11" cy="5" r="2.6" fill="${color}" /></svg>`;

    const legendItems = seriesList.map((s) => {
      const first = s.pts[0];
      const last = s.pts[s.pts.length - 1];
      const rangeText = first.idx !== last.idx
        ? `${first.q}: ${first.v.toFixed(1)} → ${last.q}: ${last.v.toFixed(1)} Mbps`
        : `${last.q}: ${last.v.toFixed(1)} Mbps`;
      return `<span style="display:inline-flex;align-items:center;gap:6px;font-weight:600;color:#1e293b">${swatch(s.color, s.dash)} ${s.label} <span style="font-weight:400;color:#475569">(${rangeText})</span></span>`;
    }).join("");

    const schoolName = row.school_name || "Unnamed school";
    const safeEsc = (str) => String(str).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
    const modal = doc.createElement("div");
    modal.id = "a1x-school-trend-modal";
    modal.className = "a1x-modal-backdrop";
    modal.innerHTML = `
      <div id="a1x-school-trend-export-card" class="a1x-modal-card" role="dialog" aria-modal="true" aria-label="School quarterly trend">
        <div class="a1x-modal-head">
          <div>
            <div class="a1x-modal-eyebrow">${safeEsc(row.admin1_boundary || st.country)} · Ookla ~600 m Tile Trend</div>
            <h3 class="a1x-modal-title">${safeEsc(schoolName)}</h3>
          </div>
          <div class="a1x-modal-actions no-export">
            ${typeof window.exportDashboardViz === "function" ? `<button type="button" class="a1x-modal-btn" data-export="1" title="Download chart as PNG">⬇️</button>` : ""}
            <button type="button" class="a1x-modal-btn" data-close="1" aria-label="Close">✕</button>
          </div>
        </div>
        <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;max-height:210px;background:#f8fafc;border-radius:12px;border:1px solid #e2e8f0;display:block">
          <line x1="${L}" y1="${T}" x2="${W - R}" y2="${T}" stroke="#e2e8f0" stroke-width="1" stroke-dasharray="3 3" />
          <line x1="${L}" y1="${toY(yMid).toFixed(1)}" x2="${W - R}" y2="${toY(yMid).toFixed(1)}" stroke="#e2e8f0" stroke-width="1" stroke-dasharray="3 3" />
          <line x1="${L}" y1="${T}" x2="${L}" y2="${H - B}" stroke="#cbd5e1" stroke-width="1" />
          <line x1="${L}" y1="${H - B}" x2="${W - R}" y2="${H - B}" stroke="#cbd5e1" stroke-width="1" />
          <text x="${L - 6}" y="${T + 8}" text-anchor="end" font-size="10" fill="#64748b">${yMax.toFixed(1)}</text>
          <text x="${L - 6}" y="${(toY(yMid) + 3).toFixed(1)}" text-anchor="end" font-size="10" fill="#94a3b8">${yMid.toFixed(1)}</text>
          <text x="${L - 6}" y="${H - B}" text-anchor="end" font-size="10" fill="#64748b">${yMin.toFixed(1)}</text>
          ${linesSvg}
          ${xLabels}
        </svg>
        <div class="a1x-modal-legend">
          <span style="font-size:11px;font-weight:700;color:#64748b;text-transform:uppercase;letter-spacing:.04em">Legend:</span>
          ${legendItems}
        </div>
        <div class="a1x-modal-source">Source: Speedtest by Ookla Open Data (CC BY-NC-SA 4.0) · ~600 m tile proxy · ${safeEsc(quarters[0])}–${safeEsc(quarters[quarters.length - 1])}${asOf ? ` (map snapshot: ${safeEsc(asOf)})` : ""}</div>
      </div>`;
    const close = () => {
      modal.remove();
      doc.removeEventListener("keydown", onKey);
    };
    const onKey = (e) => { if (e.key === "Escape") close(); };
    modal.addEventListener("click", (e) => { if (e.target === modal) close(); });
    modal.querySelector("[data-close]")?.addEventListener("click", close);
    modal.querySelector("[data-export]")?.addEventListener("click", (e) => {
      window.exportDashboardViz?.("a1x-school-trend-export-card", {
        title: `${schoolName} — Ookla Tile Quarterly Trend`,
        button: e.currentTarget,
      });
    });
    doc.addEventListener("keydown", onKey);
    doc.body.appendChild(modal);
  }

  function changeLegend(recs) {
    const box = changeBox.html("");
    if (!st.since) return;
    if (!recs.length) { box.text(`No changes beyond usual variation for this measure, compared with ${SINCE_LABEL[st.since]}.`); return; }
    box.text(`Arrows show the direction of change; green is better, orange is worse. Marked only where the change is beyond a ` +
      `region's usual variation (compared with ${SINCE_LABEL[st.since]}). `);
    if (recs.length > MAX_MARKS) box.append("button").text(st.showAll ? `Show strongest ${MAX_MARKS}` : `Show all ${recs.length}`)
      .on("click", () => { st.showAll = !st.showAll; renderMap(); });
  }

  function renderPanel() {
    const { series } = st.data, sh = series.shapes[st.sel];
    if (!sh) { panel.html(`<div class="a1x-muted">Select a region on the map.</div>`); return; }
    let html = `<h3>${sh.name}</h3>`;
    for (const id of [st.m1, st.m2].filter(Boolean)) {
      const metricValue = val(sh, id, st.t);
      const n = sh.n[M[id]?.source]?.[st.t];
      const warn = metricValue == null
        ? `<div class="a1x-muted">No M-Lab measurement reported for this region and month.</div>`
        : low(sh, id, st.t) ? `<div class="a1x-warn">Few tests (${n ?? "?"}): treat with caution.</div>`
          : n != null ? `<div class="a1x-muted">Based on ${n} M-Lab tests</div>` : "";
      const rec = id === st.m1 ? changeRecs().find((r) => r.shapeId === st.sel) : null;
      html += `<div style="margin:.5rem 0"><b>${M[id].label}</b><br>${fmt(id, metricValue)}${warn}` +
        `<div class="a1x-muted">Monthly regional trend${series.national[id] ? "; dashed line is the country-level figure" : ""}.</div>` +
        `${spark(sh.metrics[id] || [], series.national[id], st.t, rec && rec.type === "shift" ? rec : null, 260, 88, { labels: series.periods })}` +
        (rec && rec.type === "shift" ? `<div class="a1x-muted">Grey band: usual range before the change</div>` : "") +
        (rec ? `<div style="margin-top:.4rem">${sentence(rec)}</div>` : "") + `</div>`;
    }
    if (sh.match === null) html += `<div class="a1x-warn">No speed data matched to this region.</div>`;
    else if (!["exact", "normalised", "override"].includes(sh.match))
      html += `<div class="a1x-warn">Region name matched approximately.</div>`;
    panel.html(html);
  }

  function renderMap() {
    const { geo, series } = st.data, c = colourFn();
    tLabel.text(series.periods[st.t] || "");
    const W = 560, H = 440;
    const svg = mapBox.selectAll("svg").data([0]).join("svg")
      .attr("viewBox", `0 0 ${W} ${H}`)
      .attr("width", W)
      .attr("height", H)
      .attr("role", "img").attr("aria-label", "Regional map");
    svg.selectAll("defs").data([0]).join("defs")
      .html(`<pattern id="a1x-hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">` +
        `<line x1="0" y1="0" x2="0" y2="6" stroke="#333" stroke-width="1.5" opacity=".45"/></pattern>`);
    const mapLayer = svg.selectAll("g.a1x-map-layer").data([0]).join("g").attr("class", "a1x-map-layer");
    const zoom = d3.zoom().scaleExtent([1, 10]).on("zoom", (event) => {
      currentZoomK = event.transform.k;
      const layer = svg.select("g.a1x-map-layer");
      layer.attr("transform", event.transform);
      applySchoolZoomScale(layer, currentZoomK);
    });
    svg.call(zoom).on("dblclick.zoom", null);
    if (renderedCountry !== st.country) {
      currentZoomK = 1;
      svg.call(zoom.transform, d3.zoomIdentity);
      renderedCountry = st.country;
    } else if (svg.node()) {
      currentZoomK = d3.zoomTransform(svg.node()).k || 1;
    }
    const zoomControls = mapBox.selectAll("div.a1x-map-zoom").data([0]).join("div").attr("class", "a1x-map-zoom");
    zoomControls.selectAll("button").data([
      { label: "Zoom in", text: "+" },
      { label: "Zoom out", text: "−" },
      { label: "Reset map zoom", text: "↺" },
    ]).join("button")
      .attr("type", "button")
      .attr("aria-label", (d) => d.label)
      .attr("title", (d) => d.label)
      .text((d) => d.text)
      .on("click", (event, d) => {
        event.stopPropagation();
        if (d.label === "Reset map zoom") svg.transition().duration(180).call(zoom.transform, d3.zoomIdentity);
        else svg.transition().duration(180).call(zoom.scaleBy, d.label === "Zoom in" ? 1.5 : 1 / 1.5);
      });
    const fitGeo = st.country === "MUS"
      ? {
          type: "FeatureCollection",
          features: geo.features.filter((f) => !["Rodrigues", "St. Brandon", "Agaléga"].includes(f.properties?.shapeName)),
        }
      : geo;
    const projection = d3.geoMercator().fitExtent([[14, 14], [W - 14, H - 14]], fitGeo.features?.length ? fitGeo : geo);
    mapZoom = zoom;
    mapSvg = svg;
    mapProjection = projection;
    mapDims = { W, H };
    const path = d3.geoPath(projection);
    const sid = (f) => f.properties.shapeID;
    mapLayer.selectAll("path.r").data(geo.features).join("path").attr("class", (f) => "r" + (sid(f) === st.sel ? " sel" : ""))
      .attr("d", path).attr("fill", (f) => c.fn(series.shapes[sid(f)], st.t))
      .on("click", (e, f) => { st.selectedSchool = null; api.select(sid(f)); })
      .append("title").text((f) => {
        const s = series.shapes[sid(f)];
        const sName = s?.name || f.properties?.shapeName || sid(f);
        return `${sName}: ${fmt(st.m1, val(s, st.m1, st.t))}${st.m2 ? " | " + fmt(st.m2, val(s, st.m2, st.t)) : ""}`;
      });
    mapLayer.selectAll("path.h").data(geo.features.filter((f) =>
      val(series.shapes[sid(f)], st.m1, st.t) != null && low(series.shapes[sid(f)], st.m1, st.t)))
      .join("path").attr("class", "h").attr("d", path).attr("fill", "url(#a1x-hatch)").style("pointer-events", "none");
    const recs = changeRecs(), shown = st.showAll ? recs : recs.slice(0, MAX_MARKS);
    const feat = Object.fromEntries(geo.features.map((f) => [sid(f), f]));
    const marks = mapLayer.selectAll("g.a1x-chg").data(shown.filter((r) => feat[r.shapeId]))
      .join("g").attr("class", "a1x-chg").style("cursor", "pointer").on("click", (e, r) => api.select(r.shapeId))
      .attr("transform", (r) => { const [x, y] = path.centroid(feat[r.shapeId]); return `translate(${x},${y})`; });
    marks.append("circle").attr("r", 11).attr("fill", (r) => CHG_COL[r.effect || "neutral"]).attr("stroke", "#fff").attr("stroke-width", 1.5);
    marks.append("text").attr("text-anchor", "middle").attr("dy", "0.35em").attr("fill", "#fff").attr("font-size", 13).text(glyph);
    marks.append("title").text((r) => `${series.shapes[r.shapeId]?.name || r.shapeId}: ${sentence(r)}`);
    legend(c);
    renderSchoolLayer(mapLayer, projection, geo, W, H);
    changeLegend(recs); renderPanel();
    opts.onChange?.({ country: st.country, metric: st.m1, metric2: st.m2, period: series.periods[st.t] ?? null, region: st.sel,
      since: st.since });
  }

  async function refresh(resetSel, selId = null) {
    await load(st.country);
    st.schools = null;
    st.schoolMeta = null;
    st.schoolError = null;
    st.schoolHistory = null;
    st.schoolSearchMsg = "";
    if (st.schoolMode !== "off") {
      try {
        st.schoolMeta = await schoolsFor(st.country, st.schoolMode);
        st.schools = st.schoolMeta.rows;
        const labels = [...new Set((st.schools || [])
          .filter((r) => r.school_name)
          .map((r) => r.admin1_boundary ? `${r.school_name} (${r.admin1_boundary})` : r.school_name))].sort();
        schoolDatalist.selectAll("option").data(labels).join("option").attr("value", (d) => d);
      }
      catch (error) { st.schoolError = error.message; }
    }
    const n = st.data.series.periods.length;
    if (pendingPeriod) { const k = st.data.series.periods.indexOf(pendingPeriod); if (k >= 0) st.t = k; pendingPeriod = null; }
    else if (st.t === 0 && n > 0) { st.t = n - 1; }
    st.t = Math.min(st.t, Math.max(0, n - 1));
    if (resetSel) st.sel = selId && st.data.series.shapes[selId] ? selId : null;
    slider.attr("max", Math.max(0, n - 1)).property("value", st.t).style("display", n > 1 ? null : "none");
    const keys = Object.keys(st.data.changes?.since || {});
    if (st.since && !keys.includes(st.since)) st.since = null;
    selSince.selectAll("option").data([null, ...keys]).join("option").attr("value", (d) => d || "")
      .text((d) => (d ? `vs ${SINCE_LABEL[d] || d}` : "Off"));
    d3.select(selSince.node().parentNode).style("display", keys.length ? null : "none");
    selSince.property("value", st.since || "");
    selCountry.property("value", st.country); selM1.property("value", st.m1); selM2.property("value", st.m2 || "");
    selSchools.property("value", st.schoolMode); selSchoolMetric.property("value", st.schoolMetric);
    syncMapNote();
    renderMap();
  }

  const api = {
    state: st, manifest,
    setCountry: (c, region = null) => { st.country = c; st.selectedSchool = null; return refresh(true, region); },
    setMetric: (a, b = null) => {
      st.m1 = M[a] ? a : st.m1;
      st.m2 = (b && M[b] && b !== st.m1) ? b : null;
      return refresh(false);
    },
    setSince: (k) => { st.since = k || null; st.showAll = false; selSince.property("value", st.since || ""); renderMap(); },
    setPeriod: (i) => { st.t = i; slider.property("value", i); renderMap(); },
    setPeriodLabel: (label) => { const k = st.data.series.periods.indexOf(label); if (k >= 0 && k !== st.t) api.setPeriod(k); },
    setSchoolMode: async (mode = "off") => {
      st.schoolMode = validSchoolModes.includes(mode) ? mode : "off";
      if (st.schoolMode === "off") st.selectedSchool = null;
      selSchools.property("value", st.schoolMode);
      await refresh(false);
    },
    select: (id, { silent = false } = {}) => { st.sel = id; renderMap(); if (!silent) opts.onSelect?.({ iso3: st.country,
      shapeId: id, name: st.data.series.shapes[id]?.name }); },
    destroy: () => { root.html("").classed("a1x", false); },
  };
  selCountry.on("change", (e) => api.setCountry(e.target.value));
  selM1.on("change", (e) => api.setMetric(e.target.value, st.m2));
  selM2.on("change", (e) => api.setMetric(st.m1, e.target.value));
  selSince.on("change", (e) => api.setSince(e.target.value));
  selSchools.on("change", async (e) => {
    st.schoolMode = validSchoolModes.includes(e.target.value) ? e.target.value : "off";
    st.selectedSchool = null;
    await refresh(false);
  });
  selSchoolMetric.on("change", (e) => { st.schoolMetric = e.target.value; renderMap(); });
  slider.on("input", (e) => api.setPeriod(+e.target.value));
  const zoomToSchool = (row) => {
    if (!mapSvg || !mapZoom || !mapProjection || !row) return;
    const pt = mapProjection([Number(row.longitude), Number(row.latitude)]);
    if (!pt || !Number.isFinite(pt[0]) || !Number.isFinite(pt[1])) return;
    const k = 5;
    const tx = mapDims.W / 2 - pt[0] * k;
    const ty = mapDims.H / 2 - pt[1] * k;
    mapSvg.transition().duration(350).call(mapZoom.transform, d3.zoomIdentity.translate(tx, ty).scale(k));
  };
  const schoolLabel = (r) => r.admin1_boundary ? `${r.school_name} (${r.admin1_boundary})` : (r.school_name || "");
  const findSchool = async () => {
    const raw = (schoolSearchInput.property("value") || "").trim();
    const q = raw.toLowerCase();
    if (!q) {
      st.schoolSearchMsg = "";
      schoolSearchMsg.text("");
      return;
    }
    const list = st.schools || [];
    const match = list.find((r) => schoolLabel(r).toLowerCase() === q)
      || list.find((r) => String(r.school_name || "").toLowerCase() === q)
      || list.find((r) => schoolLabel(r).toLowerCase().includes(q));
    if (!match) {
      st.selectedSchool = null;
      st.schoolSearchMsg = `No school matching "${raw}" in ${st.country}.`;
      renderMap();
      return;
    }
    st.selectedSchool = match;
    st.schoolSearchMsg = "";
    if (st.schoolMeta?.history_file && match.quadkey && !st.schoolHistory) {
      st.schoolHistory = await historyFor(st.country, st.schoolMeta);
    }
    api.select(match.admin1_id);
    zoomToSchool(match);
  };
  schoolSearchBtn.on("click", findSchool);
  schoolSearchInput.on("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); findSchool(); } });
  schoolSearchInput.on("change", () => { if (schoolSearchInput.property("value")) findSchool(); });
  await refresh(true, opts.region);
  return api;
}
