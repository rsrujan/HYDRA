const API_BASE = ""; // Same-origin: FastAPI serves this frontend and the API.
const DEFAULT_START = [17.4483, 78.3915];
const DEFAULT_DESTINATION = [17.455, 78.4];

const map = L.map("map", { zoomControl: false }).setView([17.4515, 78.3955], 15);
L.control.zoom({ position: "bottomright" }).addTo(map);
// Local vector roads keep the demo functional without external map services.
map.setMinZoom(13);
map.setMaxZoom(19);
map.createPane("roads").style.zIndex = 300;
fetch("/roads.json").then(r => r.json()).then(groups => {
  groups.forEach((segments, i) => L.polyline(segments, {
    pane:"roads", interactive:false, color:i ? "#496780" : "#243c56",
    weight:i ? 4 : 2, opacity:0.95
  }).addTo(map));
}).catch(() => notify("Road layer unavailable. Reload the dashboard."));
new ResizeObserver(() =>  { map.invalidateSize(); if (lastRoutes) map.fitBounds(routeBounds().pad(.15), {animate:false}); }).observe(document.getElementById("map"));

const routeLayer = L.layerGroup().addTo(map);
const hazardLayer = L.layerGroup().addTo(map);
const pointLayer = L.layerGroup().addTo(map);
let environmentalPolyline = null, shortestPolyline = null, safePolyline = null, pickMode = null, lastRoutes = null;
let startPoint = [...DEFAULT_START], destinationPoint = [...DEFAULT_DESTINATION];
let toastTimer;

const $ = (id) => document.getElementById(id);
function notify(message) {
  const toast = $("toast");
  toast.textContent = message;
  toast.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove("show"), 3200);
}
function parseCoordinate(value, label) {
  const parts = value.split(",").map(v => v.trim() ? Number(v.trim()) : NaN);
  if (parts.length !== 2 || !parts.every(Number.isFinite) ||
      parts[0] < -90 || parts[0] > 90 || parts[1] < -180 || parts[1] > 180) {
    throw new Error(`${label}: enter latitude, longitude (example: 17.4483, 78.3915).`);
  }
  return parts;
}
function syncInputs() {
  $("start-input").value = startPoint.map(v => Number(v.toFixed(6))).join(", ");
  $("destination-input").value = destinationPoint.map(v => Number(v.toFixed(6))).join(", ");
  drawJourneyPoints();
}
function drawJourneyPoints() {
  pointLayer.clearLayers();
  L.marker(startPoint, { icon: L.divIcon({ className: "", html: '<div class="start-marker"></div>', iconSize: [13,13], iconAnchor: [6,6] }) })
    .bindTooltip("START").addTo(pointLayer);
  L.marker(destinationPoint, { icon: L.divIcon({ className: "", html: '<div class="end-marker"></div>', iconSize: [13,13], iconAnchor: [6,6] }) })
    .bindTooltip("DESTINATION").addTo(pointLayer);
}
function setPickMode(mode) {
  pickMode = mode;
  $("pick-start").classList.toggle("active", mode === "start");
  $("pick-destination").classList.toggle("active", mode === "destination");
  $("map-hint").textContent = mode ? `CLICK THE MAP TO SET ${mode.toUpperCase()}` : "SELECT A PICK BUTTON, THEN CLICK THE MAP TO SET A POINT";
}
map.on("click", event => {
  if (!pickMode) return;
  const point = [event.latlng.lat, event.latlng.lng];
  if (pickMode === "hazard") {
    $("lat").value = point[0].toFixed(6);
    $("lng").value = point[1].toFixed(6);
    openReport();
    return;
  }
  invalidateRoutes();
  if (pickMode === "start") startPoint = point;
  else destinationPoint = point;
  syncInputs();
  setPickMode(null);
  notify(`${pickModeLabel(point)} point updated.`);
});
function pickModeLabel(point) { return point === startPoint ? "Start" : "Journey"; }

$("pick-start").addEventListener("click", () => (setPickMode("start"), $("map").scrollIntoView({block:"center"})));
$("pick-destination").addEventListener("click", () => (setPickMode("destination"), $("map").scrollIntoView({block:"center"})));
$("start-input").addEventListener("change", () => {
  try { startPoint = parseCoordinate($("start-input").value, "Start"); drawJourneyPoints(); }
  catch (e) { notify(e.message); syncInputs(); }
});
$("destination-input").addEventListener("change", () => {
  try { destinationPoint = parseCoordinate($("destination-input").value, "Destination"); drawJourneyPoints(); }
  catch (e) { notify(e.message); syncInputs(); }
});

function formatKm(metres) { return `${(metres / 1000).toFixed(2)} km`; }
function formatRisk(value) { return value.toFixed(3); }
function routeBounds() {
  return L.featureGroup([shortestPolyline, safePolyline, environmentalPolyline].filter(Boolean)).getBounds();
}
function drawRoutes(data) {
  routeLayer.clearLayers();
  shortestPolyline = L.polyline(data.shortest_route.coordinates.map(p => [p.latitude, p.longitude]), {
    color: "#4e9dff", weight: 5, opacity: .9, lineCap: "round", lineJoin: "round"
  }).addTo(routeLayer).bindTooltip("Shortest route");
  safePolyline = L.polyline(data.risk_aware_route.coordinates.map(p => [p.latitude, p.longitude]), {
    color: "#63ffb0", weight: 5, opacity: .95, lineCap: "round", lineJoin: "round", dashArray: "10 7"
  }).addTo(routeLayer).bindTooltip("Risk-aware route");
  environmentalPolyline = data.environmental_route ? L.polyline(
    data.environmental_route.coordinates.map(p => [p.latitude, p.longitude]),
    {color:"#c59aff", weight:8, dashArray:"1 16", lineCap:"round", className:"third-path"}
  ).bindTooltip("Environmental · experimental") : null;
  updateRouteVisibility();
  const bounds = routeBounds();
  if (bounds.isValid()) map.fitBounds(bounds.pad(.15));
}
function updateRouteVisibility() {
  routeLayer.clearLayers();
  if (shortestPolyline && $("toggle-shortest").checked) routeLayer.addLayer(shortestPolyline);
  if (safePolyline && $("toggle-safe").checked) routeLayer.addLayer(safePolyline);
  if (environmentalPolyline && $("toggle-environmental").checked) routeLayer.addLayer(environmentalPolyline);
}
function renderResults(data) {
  const a = data.shortest_route, b = data.risk_aware_route;
  const same = JSON.stringify(a.coordinates) === JSON.stringify(b.coordinates);
  $("summary").textContent = same ? "Same route" : "Different routes";
  renderComparison(data);
  $("snap").textContent = `Distance to route nodes · Start ${data.snap_metres[0]} m · End ${data.snap_metres[1]} m. These gaps are excluded. ${data.active_reports ? data.active_reports + (data.active_reports === 1 ? " active report." : " active reports.") : "No active reports. Flood conditions unknown."}`;
  const reduction = a.average_risk > 0 ? (1 - b.average_risk / a.average_risk) * 100 : 0;
  const extra = b.distance - a.distance;
  $("short-distance").textContent = formatKm(a.distance);
  $("safe-distance").textContent = formatKm(b.distance);
  $("short-nodes").textContent = `${a.nodes} road-network nodes`;
  $("safe-nodes").textContent = `${b.nodes} road-network nodes`;
  $("short-risk").textContent = formatRisk(a.average_risk);
  $("safe-risk").textContent = formatRisk(b.average_risk);
  $("short-bar").style.width = `${Math.max(0, Math.min(100, a.average_risk * 100))}%`;
  $("safe-bar").style.width = `${Math.max(0, Math.min(100, b.average_risk * 100))}%`;
  $("risk-reduction").textContent = !a.average_risk && b.average_risk ? "N/A" : `${(a.average_risk ? -reduction : 0).toFixed(1)}%`;
  $("distance-delta").textContent = `${extra >= 0 ? "+" : ""}${Math.round(extra)} m · ${(extra / a.distance * 100).toFixed(1)}%`;
  $("result-placeholder").classList.add("hidden");
  $("results").classList.remove("hidden");
}
function invalidateRoutes() {
  $("results").querySelectorAll(".route-detail").forEach(el => el.remove());
  $("compare-status").textContent = "";
  lastRoutes = environmentalPolyline = shortestPolyline = safePolyline = null;
  document.dispatchEvent(new Event("journeychange"));
  routeLayer.clearLayers();
  $("results").classList.add("hidden");
  $("result-placeholder").classList.remove("hidden");
}
for (const id of ["start-input","destination-input"]) $(id).addEventListener("input", invalidateRoutes);
async function calculateRoutes() {
  invalidateRoutes();
  setPickMode(null);
  const experimental = $("compare-env").checked;
  const controls = ["compare-env","compare-layer","compare-factor","start-input","destination-input","pick-start","pick-destination","clear-btn","refresh-hazards"];
  controls.forEach(id => $(id).disabled = true);
  const button = $("calculate-btn");
  $("open-report").disabled = true;
  button.disabled = true;
  button.querySelector("span").textContent = "ANALYSING ROUTES…";
  try {
    startPoint = parseCoordinate($("start-input").value, "Start");
    destinationPoint = parseCoordinate($("destination-input").value, "Destination");
    const options = experimental ? {layer:$("compare-layer").value, factor:$("compare-factor").valueAsNumber} : {};
    const response = await fetch(API_BASE + (experimental ? "/routes/environmental" : "/routes"), {
      signal: AbortSignal.timeout(20000), method: "POST", headers: { "Content-Type": "application/json", "Accept": "application/json" },
      body: JSON.stringify({
        ...options, start_latitude: startPoint[0], start_longitude: startPoint[1],
        destination_latitude: destinationPoint[0], destination_longitude: destinationPoint[1]
      })
    });
    const raw = await response.json();
    if (!response.ok) throw new Error(typeof raw.detail === "string" ? raw.detail : `Route request failed (${response.status}).`);
    const data = experimental ? comparisonData(raw, options) : raw;
    if (!data.shortest_route?.coordinates?.length || !data.risk_aware_route?.coordinates?.length) {
      throw new Error("The API response did not contain route coordinates.");
    }
    lastRoutes = data;
    document.dispatchEvent(new Event("journeychange"));
    drawRoutes(data);
    drawJourneyPoints();
    renderResults(data);
    notify(experimental ? "Three routes compared." : "Both route options calculated successfully.");
    return true;
  } catch (error) {
    invalidateRoutes();
    if (experimental) $("compare-status").textContent = "Comparison unavailable. Retry or turn off comparison and calculate again.";
    notify(error.message || "Could not connect to the route API.");
  } finally {
    $("open-report").disabled = false;
    controls.forEach(id => $(id).disabled = false);
    button.disabled = false;
    button.querySelector("span").textContent = "CALCULATE ROUTES";
  }
}
$("calculate-btn").addEventListener("click", calculateRoutes);
$("clear-btn").addEventListener("click", () => {
  invalidateRoutes();
  resetComparison();
  startPoint = [...DEFAULT_START]; destinationPoint = [...DEFAULT_DESTINATION];
  syncInputs(); $("results").classList.add("hidden"); $("result-placeholder").classList.remove("hidden");
  setPickMode(null); map.setView([17.4515, 78.3955], 15); notify("Map reset.");
});
$("toggle-shortest").addEventListener("change", updateRouteVisibility);
$("toggle-safe").addEventListener("change", updateRouteVisibility);
$("toggle-hazards").addEventListener("change", () => {
  if ($("toggle-hazards").checked) map.addLayer(hazardLayer); else map.removeLayer(hazardLayer);
});
$("fit-map").addEventListener("click", () => {
  if (lastRoutes) drawRoutes(lastRoutes);
  else map.fitBounds([startPoint, destinationPoint], { padding: [35,35] });
});

let expiryTimer;
let feedVersion = 0;
async function loadHazards() {
  const version = ++feedVersion;
  $("hazard-list").innerHTML = '<div class="empty-state">Refreshing hazard feed…</div>';
  try {
    const response = await fetch(`${API_BASE}/hazards`, {signal: AbortSignal.timeout(15000)});
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Could not load hazard reports.");
    if (version !== feedVersion) return;
    clearTimeout(expiryTimer);
    if (data.reports.length) {
      const delay = Math.min(...data.reports.map(r => Date.parse(r.expires_at))) - Date.now();
      const renew = () => {
        if (sending || $("refresh-hazards").disabled || dialog.open) {
          expiryTimer = setTimeout(renew, 5000);
          return;
        }
        $("refresh-hazards").click();
      };
      expiryTimer = setTimeout(renew, Math.max(5000, delay + 500));
    }
    $("hazard-count").textContent = data.total_active_reports;
    hazardLayer.clearLayers();
    $("hazard-list").innerHTML = "";
    if (!data.reports.length) $("hazard-list").innerHTML = '<div class="empty-state">No active reports found.</div>';
    data.reports.forEach(report => {
      const marker = L.marker([report.latitude, report.longitude], {
        icon: L.divIcon({ className: "", html: '<div class="hazard-marker"></div>', iconSize: [13,13], iconAnchor: [6,6] })
      }).bindPopup(`<b>${escapeHtml(report.report_id)}</b><br>Source: ${escapeHtml(report.source_type === "manual" ? "Manual (unverified)" : report.source_type)}<br>Current model risk: ${Number(report.current_risk).toFixed(3)}<br>Radius: ${Number(report.radius).toFixed(0)} m<br>Expires: ${new Date(report.expires_at).toLocaleString()}`);
      marker.addTo(hazardLayer);
      L.circle([report.latitude, report.longitude], {
        radius: Number(report.radius), color: "#ffad66", weight: 1, opacity: .65,
        fillColor: "#ffad66", fillOpacity: .09, dashArray: "4 5"
      }).addTo(hazardLayer);
      const item = document.createElement("div");
      item.className = "hazard-item";
      const id = document.createElement("b"); id.textContent = report.report_id;
      const source = document.createElement("small"); source.textContent = `${report.source_type === "manual" ? "MANUAL · UNVERIFIED" : report.source_type.toUpperCase()} · ${Number(report.age_hours).toFixed(2)} H OLD`;
      const score = document.createElement("span"); score.className = "hazard-score"; score.textContent = Number(report.current_risk).toFixed(2);
      item.append(id, source, score); $("hazard-list").appendChild(item);
    });
    if (!$("toggle-hazards").checked) map.removeLayer(hazardLayer);
    return true;
  } catch (error) {
    if (version !== feedVersion) return;
    hazardLayer.clearLayers();
    $("hazard-count").textContent = "!";
    $("hazard-list").innerHTML = `<div class="empty-state">${escapeHtml(error.message)}</div>`;
  }
}
function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, char => ({ "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;" }[char]));
}
$("refresh-hazards").addEventListener("click", () => {
  $("report-status").textContent = "";
  loadHazards();
  if (lastRoutes) calculateRoutes();
});

async function checkHealth() {
  try {
    const response = await fetch(`${API_BASE}/health`);
    const data = await response.json();
    if (!response.ok || !data.road_network_loaded) throw new Error("Engine unavailable");
    $("open-report").hidden = data.report_writes === false;
    if (data.report_writes === false) $("report-status").textContent = "Read-only demo · Report submissions disabled.";
    $("connection-label").textContent = "ROUTE ENGINE CONNECTED";
  } catch (_) {
    $("connection-label").textContent = "ENGINE CONNECTION FAILED";
    notify("Cannot reach FastAPI. Check that the backend is running on port 8001.");
  }
}
syncInputs();
checkHealth();
loadHazards();

const dialog = $("report-dialog");
const form = $("report-form");
let sending = false;
function openReport() {
  setPickMode(null);
  $("report-error").textContent = "";
  dialog.showModal();
}
function resetReport() {
  form.reset();
  $("level").value = "0.50";
  dialog.close();
  setPickMode(null);
}
$("open-report").onclick = openReport;
$("cancel-report").onclick = resetReport;
dialog.oncancel = e => { e.preventDefault(); if (!sending) resetReport(); };
$("severity").oninput = e => $("level").value = Number(e.target.value).toFixed(2);
$("pick-hazard").onclick = () => {
  dialog.close();
  setPickMode("hazard");
  $("map").scrollIntoView({block:"center"});
  notify("Click the hazard location on the map. Press Esc to cancel.");
};
document.addEventListener("keydown", e => {
  if (e.key === "Escape" && pickMode === "hazard") resetReport();
});
form.onsubmit = async e => {
  e.preventDefault();
  if (sending) return;
  const body = {
    latitude: $("lat").valueAsNumber, longitude: $("lng").valueAsNumber,
    severity: $("severity").valueAsNumber, radius: $("radius").valueAsNumber,
    expiry_hours: $("hours").valueAsNumber
  };
  const error = $("report-error");
  if (!(body.radius > 0 && body.expiry_hours > 0)) {
    error.textContent = "Radius and expiry must both be greater than zero.";
    return;
  }
  sending = true;
  error.textContent = "";
  for (const element of form.elements) element.disabled = true;
  $("send-report").textContent = "Submitting…";
  let saved;
  try {
    const response = await fetch(API_BASE + "/hazards", {
      method:"POST", headers:{"Content-Type":"application/json"},
      body: JSON.stringify(body), signal: AbortSignal.timeout(20000)
    });
    const data = await response.json();
    if (!response.ok) {
      error.textContent = Array.isArray(data.detail)
        ? data.detail.map(d => d.msg).join(" ")
        : data.detail || "Report rejected. Check the fields.";
      return;
    }
    saved = data.report;
    if (!saved?.report_id) throw new Error();
  } catch {
    error.textContent = "Submission unconfirmed. Check the feed before trying again.";
    return;
  } finally {
    for (const element of form.elements) element.disabled = false;
    $("send-report").textContent = "Submit report";
    sending = false;
  }
  resetReport();
  const status = $("report-status");
  status.textContent = "Saved " + saved.report_id + " · Manual, unverified";
  notify("Report saved. Refreshing data…");
  const refresh = Boolean(lastRoutes);
  if (refresh) invalidateRoutes();
  $("refresh-hazards").disabled = true;
  $("open-report").disabled = true;
  const [feedOK, routeOK] = await Promise.all([loadHazards(), refresh ? calculateRoutes() : true]);
  $("refresh-hazards").disabled = $("open-report").disabled = false;
  if (!feedOK) status.textContent += " · Refresh the feed to retry.";
  if (!routeOK) status.textContent += " · Recalculate routes to retry.";
  notify(status.textContent);
};

// Weather is optional. A provider outage must never interrupt route or hazard requests.
(() => {
  const panel = document.querySelector(".weather");
  const refresh = $("weather-refresh");
  const status = $("weather-status");
  const fields = [
    ["wx-temp", "temperature_2m", "°C"],
    ["wx-humidity", "relative_humidity_2m", "%"],
    ["wx-total", "precipitation", "mm"],
    ["wx-rain", "rain", "mm"],
    ["wx-showers", "showers", "mm"]
  ];
  async function loadWeather() {
    if (refresh.disabled) return;
    refresh.disabled = true;
    panel.dataset.state = "loading";
    status.textContent = "Updating…";
    try {
      const response = await fetch(API_BASE + "/weather?display_backup=true", {
        cache: "no-store", signal: AbortSignal.timeout(25000)
      });
      if (!response.ok) throw new Error("Weather unavailable");
      const {current, current_units: units, timezone, source, fallback} = await response.json();
      const backup = fallback === true && source === "WeatherAPI.com";
      const shown = backup ? fields.slice(0, 3) : fields;
      if (timezone !== "Asia/Kolkata" || (!backup && !(current.interval > 0)) ||
          !Number.isFinite(Date.parse(current.time + "+05:30")) ||
          shown.some(([, key, unit]) => !Number.isFinite(current[key]) || units[key] !== unit)) {
        throw new Error("Incomplete weather");
      }
      $("weather-primary").hidden = backup;
      $("weather-backup").hidden = !backup;
      for (const [id] of fields) $(id).textContent = "—";
      for (const [id, key, unit] of shown) {
        $(id).textContent = current[key] + (unit === "mm" ? " " : "") + unit;
      }
      const [date, time] = current.time.split("T");
      status.textContent = date + " · " + time.slice(0,5) + " IST · " + (backup ? "Backup" : current.interval / 60 + " min");
      panel.dataset.state = "ready";
    } catch {
      for (const [id] of fields) $(id).textContent = "—";
      $("weather-primary").hidden = $("weather-backup").hidden = true;
      panel.dataset.state = "error";
      status.textContent = "Weather unavailable · Routes use separate data · Auto-retry every 5 min";
    } finally {
      refresh.disabled = false;
    }
  }
  loadWeather();
  refresh.addEventListener("click", loadWeather);
  setInterval(loadWeather, 300000);
})();

// Rainfall covers completed hours, independently of the current weather reading.
(() => {
  const panel = document.querySelector(".rainfall");
  const refresh = $("rain-refresh");
  const status = $("rain-status");
  const meter = $("rain-meter");
  const hours = [3, 6, 24];
  const valid = value => Number.isFinite(value) && value >= 0;

  function render(data) {
    let complete = true;
    for (const h of hours) {
      const total = data?.[`rainfall_${h}h_mm`];
      const rate = data?.average_intensity_mm_per_hour?.[h];
      const available = valid(total) && valid(rate);
      complete = complete && available;
      $("rain-" + h).textContent = available ? total + " mm" : "—";
      $("rate-" + h).textContent = available ? rate + " mm/h" : "—";
    }
    const score = data?.exposure?.exposure_score;
    const show = complete && valid(score) && score <= 1;
    $("rain-score").textContent = show ? score.toFixed(2) + " / 1" : "—";
    meter.hidden = !show;
    if (show) meter.value = score;
    else meter.removeAttribute("value");
    return show;
  }

  function setRainSource(backup) {
    $("rain-primary").hidden = backup;
    $("rain-backup").hidden = !backup;
    $("rain-title").textContent = backup ? "Hourly precipitation totals" : "Recent rainfall";
  }

  async function loadRainfall() {
    if (refresh.disabled || document.hidden) return;
    refresh.disabled = true;
    panel.dataset.state = "loading";
    status.textContent = "Updating…";
    try {
      const response = await fetch(API_BASE + "/rainfall?display_backup=true", {
        cache: "no-store", signal: AbortSignal.timeout(25000)
      });
      if (!response.ok) throw new Error("Rainfall unavailable");
      const data = await response.json();
      if (data.fallback === true && data.source === "WeatherAPI.com" &&
          data.timezone === "Asia/Kolkata" && data.affects_routing === false &&
          valid(data.precipitation_mm?.["3"]) &&
          Number.isFinite(Date.parse(data.last_hour_label + "+05:30"))) {
        render(null);
        setRainSource(true);
        for (const h of hours) {
          const value = data.precipitation_mm[h];
          if (valid(value)) {
            $("rain-" + h).textContent = value + " mm";
            $("rate-" + h).textContent = Number((value / h).toFixed(3)) + " mm/h";
          }
        }
        status.textContent = "Backup · Last hourly label " + data.last_hour_label.replace("T", " ") + " IST";
        panel.dataset.state = "partial";
        return;
      }
      setRainSource(false);
      if (data.timezone !== "Asia/Kolkata" || data.affects_routing !== false ||
          !Number.isFinite(Date.parse(data.end + "+05:30")) ||
          !valid(data.rainfall_3h_mm) || !valid(data.average_intensity_mm_per_hour?.[3])) {
        throw new Error("Invalid rainfall snapshot");
      }
      const complete = render(data);
      panel.dataset.state = complete ? "ready" : "partial";
      status.textContent = "Ending " + data.end.replace("T", " ") + " IST" +
        (complete ? "" : " · Incomplete data");
    } catch {
      render(null);
      setRainSource(false);
      $("rain-primary").hidden = true;
      panel.dataset.state = "error";
      status.textContent = "Rainfall unavailable · Routes use separate data · Auto-retry every 5 min";
    } finally {
      refresh.disabled = false;
    }
  }

  loadRainfall();
  refresh.addEventListener("click", loadRainfall);
  document.addEventListener("visibilitychange", loadRainfall);
  setInterval(loadRainfall, 300000);
})();
