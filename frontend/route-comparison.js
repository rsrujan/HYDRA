// Adapt the experimental response so the existing two-route analysis panels still work.
function comparisonData(raw, options) {
  const invalid = () => { throw new Error("Incomplete route comparison. Please retry."); };
  if (raw?.experimental !== true || raw.layer !== options.layer || raw.factor !== options.factor ||
      typeof raw.same_as_risk_aware !== "boolean" || !Number.isInteger(raw.report_count) ||
      raw.report_count < 0 || !Array.isArray(raw.snap_metres) || raw.snap_metres.length !== 2 ||
      !raw.snap_metres.every(Number.isFinite)) invalid();
  function read(name) {
    const r = raw.routes?.[name];
    if (!Array.isArray(r?.coordinates) || r.coordinates.length < 2 ||
        !r.coordinates.every(p => Number.isFinite(p?.latitude) && Number.isFinite(p?.longitude) &&
          Math.abs(p.latitude) <= 90 && Math.abs(p.longitude) <= 180) ||
        !Number.isInteger(r.edge_count) || r.edge_count < 1 ||
        !Number.isFinite(r.length_m) || r.length_m <= 0 ||
        !Number.isFinite(r.combined_cost) || r.combined_cost < 0 ||
        ![r.average_proximity, r.average_report_score].every(n => Number.isFinite(n) && n >= 0 && n <= 1.000001)) invalid();
    return {...r, distance:r.length_m, nodes:r.edge_count + 1, average_risk:r.average_report_score};
  }
  return {...raw, shortest_route:read("shortest"), risk_aware_route:read("risk_aware"),
    environmental_route:read("environmental"), active_reports:raw.report_count};
}

function renderComparison(data) {
  const a = data.shortest_route, b = data.risk_aware_route, c = data.environmental_route;
  for (const id of ["third-card","third-row"]) $(id).hidden = !c;
  if (!c) return;
  const layer = {water:"Water", wetland:"Wetland", stream:"Stream"}[data.layer];
  const shared = JSON.stringify(a.coordinates) === JSON.stringify(b.coordinates);
  $("summary").textContent = shared && data.same_as_risk_aware ? "All three paths overlap" : "Three routes compared";
  $("third-match").textContent = data.same_as_risk_aware ? "Shares the risk-aware path." : "Different path from risk-aware.";
  const delta = c.distance - b.distance;
  $("third-distance").textContent = formatKm(c.distance);
  $("third-delta").textContent = (delta >= 0 ? "+" : "") + delta.toFixed(2) + " m vs risk-aware";
  $("third-risk").textContent = formatRisk(c.average_risk);
  $("third-bar").style.width = Math.min(c.average_risk * 100, 100) + "%";
  for (const [id, route] of [["short-distance", a], ["safe-distance", b], ["third-distance", c]]) {
    const card = $(id).parentElement;
    const detail = document.createElement("div");
    detail.className = "route-detail";
    detail.textContent = layer + " proximity " + route.average_proximity.toFixed(5) +
      " · Cost " + route.combined_cost.toFixed(2);
    card.appendChild(detail);
  }
  $("compare-status").textContent = layer + " sensitivity " + data.factor + " / 10 · Comparison ready";
}

function changeComparison() {
  invalidateRoutes();
  const enabled = $("compare-env").checked;
  $("env-legend").hidden = $("compare-settings").hidden = !enabled;
  $("compare-value").textContent = $("compare-factor").value + " / 10";
  if (enabled) $("compare-status").textContent = "Select Calculate Routes to compare.";
}
function resetComparison() {
  $("compare-env").checked = false;
  $("compare-layer").value = "water";
  $("compare-factor").value = "0";
  $("toggle-environmental").checked = true;
  changeComparison();
}
$("compare-env").addEventListener("change", changeComparison);
$("compare-layer").addEventListener("change", changeComparison);
$("compare-factor").addEventListener("input", changeComparison);
$("toggle-environmental").addEventListener("change", updateRouteVisibility);
