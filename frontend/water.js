// terrain.js manages the shared collapsible panels. Only the open panel draws layers.
(() => {
  const panel = $("water-panel"), route = $("water-route"), load = $("water-load");
  const status = $("water-status"), results = $("water-results");
  const styles = {
    water: ["Water body", "#57baff"],
    wetland: ["Wetland", "#63ffb0"],
    stream: ["Stream", "#44e6f4"]
  };
  const layers = L.layerGroup(), focus = L.featureGroup();
  let request, inventory, selected, count;
  const visible = () => $(route.value === "shortest" ? "toggle-shortest" : "toggle-safe").checked;
  const latlng = p => [p.latitude, p.longitude];

  function message(text, error = false) {
    status.textContent = text;
    status.dataset.error = String(error);
  }

  function restoreRoute() {
    if (selected && lastRoutes && !panel.hidden) {
      map.fitBounds(L.featureGroup([shortestPolyline, safePolyline]).getBounds().pad(.15), {animate:false});
    }
  }

  function sync() {
    if (panel.hidden || !visible()) layers.remove();
    else layers.addTo(map);
    if (results.childElementCount) {
      message(visible() ? count + " mapped features · Select a distance to see the closest points." :
        "Enable the selected route in Map Layers to see the overlay.");
    }
  }

  function reset() {
    restoreRoute();
    request?.abort();
    request = selected = null;
    focus.clearLayers();
    layers.clearLayers();
    results.replaceChildren();
    load.disabled = !lastRoutes;
    message(lastRoutes ? "Choose a route and select Measure." : "Calculate routes to measure distances.");
  }

  function render(data, geo) {
    count = geo.features.length;
    const outlines = new Map();
    L.geoJSON(geo, {
      style: f => ({color:styles[f.properties.kind][1], weight:2, fillOpacity:.24, interactive:false}),
      onEachFeature: (f,layer) => outlines.set(f.properties.osm_way_id, layer)
    }).addTo(layers);
    focus.addTo(layers);
    for (const [kind, [name, color]] of Object.entries(styles)) {
      const hit = data.nearest_by_kind[kind];
      const button = document.createElement("button");
      button.style.setProperty("--kind",color);
      button.textContent = name;
      const distance = document.createElement("strong"), detail = document.createElement("small");
      distance.textContent = hit ? hit.distance_m.toFixed(2) + " m" : "—";
      detail.textContent = hit ? hit.name || "Unnamed " + (hit.subtype || kind) : "No mapped data";
      button.append(distance,detail);
      button.disabled = !hit;
      button.setAttribute("aria-pressed","false");
      results.append(button);
      if (!hit) continue;
      button.onclick = () => {
        if (!visible()) return sync();
        selected?.setAttribute("aria-pressed","false");
        selected = button;
        button.setAttribute("aria-pressed","true");
        focus.clearLayers();
        const points = [latlng(hit.route_point), latlng(hit.feature_point)];
        L.polyline(points,{color, dashArray:"5 6", weight:3, interactive:false}).addTo(focus);
        points.forEach((point,i) => L.circleMarker(point,{radius:6, color:"#fff",
          fillColor:color,fillOpacity:1,weight:2}).bindTooltip(i ? name : "Closest route point").addTo(focus));
        const bounds = focus.getBounds().extend(outlines.get(hit.osm_way_id).getBounds());
        map.fitBounds(bounds,{padding:[32,32],maxZoom:17,animate:false});
      };
    }
    sync();
    if (!panel.hidden && visible()) results.querySelector("button:enabled")?.click();
  }

  load.onclick = async () => {
    if (!lastRoutes || request) return;
    reset();
    const controller = new AbortController();
    request = controller;
    const type = route.value, coords = lastRoutes[type + "_route"].coordinates;
    load.disabled = true;
    message("Measuring from the full route…");
    const timer = setTimeout(() => controller.abort(), 20000);
    const get = async (path, options = {}) => {
      const res = await fetch(API_BASE + path, {...options,signal:controller.signal,cache:"no-store"});
      if (!res.ok) throw Error();
      return res.json();
    };
    try {
      const [geo, data] = await Promise.all([inventory || get("/water/features"),
        get("/water/proximity", {method:"POST",headers:{"Content-Type":"application/json"},
          body:JSON.stringify({route_type:type,start_latitude:startPoint[0],start_longitude:startPoint[1],
            destination_latitude:destinationPoint[0],destination_longitude:destinationPoint[1]})})]);
      if (request !== controller) return;
      if (data.route_type !== type || coords.length !== data.route_coordinates.length ||
          coords.some((p,i) => p.latitude !== data.route_coordinates[i].latitude ||
            p.longitude !== data.route_coordinates[i].longitude)) {
        message("Route changed. Calculate routes again before measuring.",true);
        return;
      }
      render(data,geo);
      inventory = geo;
    } catch {
      if (request !== controller) return;
      inventory = null;
      reset();
      message("Water data unavailable. Select Measure to retry.",true);
    } finally {
      clearTimeout(timer);
      if (request === controller) {
        request = null;
        load.disabled = !lastRoutes;
      }
    }
  };
  document.addEventListener("journeychange",reset);
  route.addEventListener("change",reset);
  for (const id of ["toggle-shortest","toggle-safe"]) $(id).addEventListener("change",sync);
  document.querySelectorAll(".panel-tabs button").forEach(tab => {
    tab.addEventListener("click", restoreRoute, true);
    tab.addEventListener("click", sync);
  });
})();
