// Fetch only on explicit request. The chart never changes route weights.
(() => {
  const panel = $("env-panel"), route = $("env-route"), load = $("env-load");
  const status = $("env-status"), slider = $("env-position"), data = $("env-data");
  const factors = {rainfall:"Rain exposure", terrain:"Terrain depth", water:"Water proximity", hotspot:"Hotspot proximity"};
  let active, result, marker;

  function message(text, error = false) {
    status.textContent = text;
    status.dataset.error = String(error);
  }

  function sync() {
    marker?.remove();
    if (!result || panel.hidden) return;
    const enabled = $(route.value === "shortest" ? "toggle-shortest" : "toggle-safe").checked;
    if (enabled) marker?.addTo(map);
    message(result.sample_count + " samples · Rain ending " + result.rain_end_ist.replace("T"," ") +
      " IST · " + (enabled ? "Move the slider to inspect a point." : "Enable this route to see its marker."));
  }

  function reset() {
    active?.abort();
    marker?.remove();
    active = result = marker = null;
    data.hidden = true;
    load.disabled = !lastRoutes;
    message(lastRoutes ? "Choose a route to inspect its environmental factors." : "Calculate routes first.");
  }

  function select() {
    if (!result) return;
    const index = Number(slider.value), point = result.samples[index];
    const score = point.experimental_score;
    const label = "Sample " + (index+1) + " · " + Math.round(point.distance_m) + " m";
    const value = document.createElement("strong");
    value.textContent = score == null ? "Unavailable" : "Score " + score.toFixed(3) + " / 1";
    $("env-summary").replaceChildren(label, value);
    slider.setAttribute("aria-valuetext",label + " · " + value.textContent);
    [...$("env-bars").children].forEach((el,i) => el.classList.toggle("selected",i===index));
    $("env-values").replaceChildren();
    for (const [key,name] of Object.entries(factors)) {
      const cell = document.createElement("div"), v = document.createElement("b");
      cell.textContent = name;
      v.textContent = point[key] == null ? "Unavailable" : point[key].toFixed(3);
      v.classList.toggle("missing",point[key] == null);
      cell.append(v);
      $("env-values").append(cell);
    }
    $("env-coverage").textContent = "Available weight " + Math.round(point.available_weight*100) +
      "% · " + result.verified_sites + " verified sites · Compare only samples with the same factors.";
    marker?.remove();
    marker = L.circleMarker([point.latitude,point.longitude],{className:"env-marker",
      radius:8,color:"#fff",fillColor:"#0e9dbc",weight:2,fillOpacity:1}).bindTooltip(label);
    sync();
  }

  load.onclick = async () => {
    if (!lastRoutes || active) return;
    reset();
    const controller = new AbortController();
    active = controller;
    const type = route.value, coords = lastRoutes[type+"_route"].coordinates;
    load.disabled = true;
    message("Checking terrain, rainfall and mapped features…");
    const timer = setTimeout(() => controller.abort(),45000);
    try {
      const response = await fetch(API_BASE + "/environmental-assessment", {
        method:"POST",signal:controller.signal,headers:{"Content-Type":"application/json"},
        body:JSON.stringify({route_type:type,start_latitude:startPoint[0],start_longitude:startPoint[1],
          destination_latitude:destinationPoint[0],destination_longitude:destinationPoint[1]})
      });
      if (!response.ok) throw Error();
      const body = await response.json();
      if (controller !== active) return;
      if (body.route_type !== type || coords.length !== body.route_coordinates.length ||
          coords.some((p,i) => p.latitude !== body.route_coordinates[i].latitude ||
            p.longitude !== body.route_coordinates[i].longitude)) {
        message("Route changed. Calculate routes again before assessing.",true);
        return;
      }
      if (!body.samples.length || body.sample_count !== body.samples.length ||
          body.experimental !== true || body.affects_routing !== false) throw Error();
      result = body;
      slider.max = body.samples.length - 1;
      slider.value = 0;
      $("env-bars").replaceChildren(...body.samples.map(p => {
        const bar = document.createElement("span");
        bar.classList.toggle("empty",p.experimental_score == null);
        bar.style.height = (p.experimental_score ?? 0)*100 + "%";
        return bar;
      }));
      data.hidden = false;
      select();
    } catch {
      if (controller !== active) return;
      reset();
      message("Assessment unavailable. Select Assess route to retry.",true);
    } finally {
      clearTimeout(timer);
      if (controller === active) {
        active = null;
        load.disabled = !lastRoutes;
      }
    }
  };
  slider.addEventListener("input",select);
  route.addEventListener("change",reset);
  document.addEventListener("journeychange",reset);
  document.querySelectorAll(".panel-tabs button").forEach(tab => tab.addEventListener("click",sync));
  for (const id of ["toggle-shortest","toggle-safe"]) $(id).addEventListener("change",sync);
})();
