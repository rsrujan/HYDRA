// Loaded after script.js. Terrain is opt-in and never changes route costs.
(() => {
  const tabs = [...document.querySelectorAll(".panel-tabs button")];
  const panel = $("terrain-panel"), route = $("terrain-route"), load = $("terrain-load");
  const status = $("terrain-status"), graph = $("terrain-graph"), slider = $("profile-index");
  const markers = L.layerGroup();
  let active, cursor;

  function message(text, error = false) {
    status.textContent = text;
    status.dataset.error = String(error);
  }

  function visibility() {
    const checked = $(route.value === "shortest" ? "toggle-shortest" : "toggle-safe").checked;
    if (!panel.hidden && checked) markers.addTo(map);
    else markers.remove();
    $("terrain-layer-note").hidden = checked || $("terrain-data").hidden;
  }

  for (const tab of tabs) {
    tab.addEventListener("click", () => {
      const expand = tab.getAttribute("aria-expanded") === "false";
      for (const item of tabs) {
        const open = item === tab && expand;
        item.setAttribute("aria-expanded", String(open));
        $(item.getAttribute("aria-controls")).hidden = !open;
      }
      visibility();
    });
  }
  for (const layer of ["toggle-shortest", "toggle-safe"]) {
    $(layer).addEventListener("change", visibility);
  }

  function clear() {
    active?.abort();
    active = cursor = null;
    markers.clearLayers();
    $("terrain-data").hidden = true;
    $("terrain-layer-note").hidden = true;
    $("terrain-lows").replaceChildren();
    load.disabled = !lastRoutes;
    message(lastRoutes ? "Select a route and analyse its elevation." : "Calculate routes to explore terrain.");
  }
  document.addEventListener("journeychange", clear);
  route.addEventListener("change", clear);

  function plot(data) {
    const points = data.profile.samples, grades = data.slopes.segments;
    const lows = data.low_points.candidates;
    const valid = Number.isFinite;
    if (points.length < 2 || grades.length !== points.length - 1 ||
        points.some((p,i) => ![p.distance_m,p.elevation_m,p.latitude,p.longitude].every(valid) ||
          (i && p.distance_m <= points[i-1].distance_m)) ||
        grades.some(g => !valid(g.slope_percent)) ||
        (points.length > 2 && !Array.isArray(lows))) throw Error();
    const length = points.at(-1).distance_m;
    const min = data.profile.min_elevation_m, max = data.profile.max_elevation_m;
    const x = p => 600 * p.distance_m / length;
    const y = p => min === max ? 55 : 100 - 90 * (p.elevation_m - min) / (max - min);
    const line = points.map((p,i) => (i ? "L" : "M") + x(p) + " " + y(p)).join(" ");
    $("profile-line").setAttribute("d", line);
    $("profile-area").setAttribute("d", line + " L600 110 L0 110 Z");
    $("profile-end").textContent = formatKm(length);
    $("terrain-stats").replaceChildren();
    for (const label of [min + "–" + max + " m", "↑ " + data.slopes.ascent_m + " m ascent",
      "↓ " + data.slopes.descent_m + " m descent", data.slopes.net_grade_percent + "% net grade"]) {
      const span = document.createElement("span");
      span.textContent = label;
      $("terrain-stats").append(span);
    }
    const latlng = p => [p.latitude, p.longitude];
    cursor = L.circleMarker(latlng(points[0]), {
      radius:5, color:"#fff", fillColor:"#39e7ff", fillOpacity:1, interactive:false
    }).addTo(markers);
    slider.max = points.length - 1;
    function select(i) {
      const p = points[i];
      slider.value = i;
      const label = p.distance_m + " m · Elev. " + p.elevation_m + " m" +
        (i ? " · " + grades[i-1].slope_percent + "% incoming" : " · Start");
      $("profile-readout").textContent = label;
      slider.setAttribute("aria-valuetext", label);
      $("profile-guide").setAttribute("d", "M" + x(p) + " 0 V110");
      cursor.setLatLng(latlng(p)).bringToFront();
    }
    slider.oninput = () => select(Number(slider.value));
    graph.onpointermove = graph.onclick = event => {
      const rect = graph.getBoundingClientRect();
      const distance = (event.clientX - rect.left) / rect.width * length;
      let best = 0;
      points.forEach((p,i) => {
        if (Math.abs(p.distance_m-distance) < Math.abs(points[best].distance_m-distance)) best = i;
      });
      select(best);
    };
    $("profile-lows").replaceChildren();
    const list = $("terrain-lows");
    list.textContent = lows === null ? "Too few samples to identify low points." :
      lows.length ? "Low points · relative depth" : "No local minima in these samples.";
    for (const low of lows ?? []) {
      const i = points.findIndex(p => p.distance_m === low.start_m);
      const end = points.find(p => p.distance_m === low.end_m);
      const label = Math.round(low.start_m) + (low.end_m === low.start_m ? "" : "–" + Math.round(low.end_m)) +
        " m · " + low.relative_depth_m + " m";
      const dot = document.createElementNS(graph.namespaceURI, "path");
      dot.setAttribute("d", "M" + x(points[i]) + " " + y(points[i]) + " H" + (x(end)+0.01));
      dot.setAttribute("stroke", "#c4a5ff");
      dot.setAttribute("stroke-width", "7");
      dot.setAttribute("stroke-linecap", "round");
      dot.setAttribute("vector-effect", "non-scaling-stroke");
      $("profile-lows").append(dot);
      const marker = L.circleMarker(latlng(points[i]), {
        className:"terrain-low", radius:9, color:"#c4a5ff", fillColor:"#1b153e", fillOpacity:0.18, weight:3
      }).addTo(markers);
      const tip = document.createElement("span");
      tip.textContent = "Low point at " + label + " relative depth";
      marker.bindTooltip(tip).on("click", () => select(i));
      const button = document.createElement("button");
      button.textContent = label;
      button.onclick = () => {
        select(i);
        if (map.hasLayer(markers)) marker.openTooltip();
      };
      list.append(button);
    }
    select(0);
    $("terrain-data").hidden = false;
    visibility();
    message(route.options[route.selectedIndex].text + " · " + points.length + " samples · Move over the chart or use the slider.");
  }

  load.onclick = async () => {
    if (!lastRoutes || active) return;
    clear();
    const controller = new AbortController();
    active = controller;
    const type = route.value;
    const expected = lastRoutes[type + "_route"].coordinates;
    load.disabled = true;
    message("Loading terrain…");
    const timer = setTimeout(() => controller.abort(), 50000);
    try {
      const response = await fetch(API_BASE + "/terrain", {
        method:"POST", headers:{"Content-Type":"application/json"}, signal:controller.signal,
        body:JSON.stringify({route_type:type, start_latitude:startPoint[0], start_longitude:startPoint[1],
          destination_latitude:destinationPoint[0], destination_longitude:destinationPoint[1]})
      });
      if (!response.ok) throw Error();
      const data = await response.json();
      if (active !== controller) return;
      if (data.route_type !== type || data.route_coordinates.length !== expected.length ||
          expected.some((p,i) => p.latitude !== data.route_coordinates[i].latitude ||
            p.longitude !== data.route_coordinates[i].longitude)) {
        message("Route changed. Calculate routes again before analysing terrain.", true);
        return;
      }
      plot(data);
    } catch {
      if (active !== controller) return;
      clear();
      message("Terrain unavailable. Try again. Route results are unchanged.", true);
    } finally {
      clearTimeout(timer);
      if (active === controller) {
        active = null;
        load.disabled = !lastRoutes;
      }
    }
  };
})();
