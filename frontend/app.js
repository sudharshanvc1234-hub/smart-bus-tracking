const state = {
  map: null,
  routes: [],
  selectedRouteId: null,
  selectedRoute: null,
  routePolyline: null,
  stopMarkers: [],
  busMarker: null,
  userMarker: null,
  trackingPaused: false,
  userLocation: null
};

const els = {
  routeSelect: document.getElementById("routeSelect"),
  busId: document.getElementById("busId"),
  busSpeed: document.getElementById("busSpeed"),
  nextEta: document.getElementById("nextEta"),
  nextStop: document.getElementById("nextStop"),
  nearestStop: document.getElementById("nearestStop"),
  leaveNow: document.getElementById("leaveNow"),
  crowdLevel: document.getElementById("crowdLevel"),
  bestOption: document.getElementById("bestOption"),
  arrivalEstimate: document.getElementById("arrivalEstimate"),
  recommendedAction: document.getElementById("recommendedAction"),
  recoveryPlan: document.getElementById("recoveryPlan"),
  transportOptions: document.getElementById("transportOptions"),
  alertsList: document.getElementById("alertsList"),
  analyticsSummary: document.getElementById("analyticsSummary"),
  toggleTrackingBtn: document.getElementById("toggleTrackingBtn"),
  toastContainer: document.getElementById("toastContainer")
};

function toast(message, type = "success") {
  const node = document.createElement("div");
  node.className = `toast ${type}`;
  node.textContent = message;
  els.toastContainer.appendChild(node);
  setTimeout(() => node.remove(), 4200);
}

async function api(path, options = {}) {
  const response = await fetch(`${CONFIG.API_BASE_URL}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.error || "Request failed");
  }
  return data;
}

function initMap() {
  state.map = new google.maps.Map(document.getElementById("map"), {
    center: { lat: 12.9716, lng: 77.5946 },
    zoom: 11,
    mapTypeControl: false,
    streetViewControl: false,
    fullscreenControl: false
  });
}

function loadMaps() {
  return new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = `https://maps.googleapis.com/maps/api/js?key=${CONFIG.GOOGLE_MAPS_API_KEY}`;
    script.async = true;
    script.defer = true;
    script.onload = () => {
      initMap();
      resolve();
    };
    script.onerror = () => reject(new Error("Failed to load Google Maps. Check frontend/config.js."));
    document.head.appendChild(script);
  });
}

function setRouteChoices(routes) {
  els.routeSelect.innerHTML = routes
    .map((route) => `<option value="${route.id}">${route.name} • ${route.bus_id}</option>`)
    .join("");
}

function clearRoute() {
  if (state.routePolyline) {
    state.routePolyline.setMap(null);
  }
  state.stopMarkers.forEach((marker) => marker.setMap(null));
  state.stopMarkers = [];
}

function drawRoute(route) {
  clearRoute();
  state.routePolyline = new google.maps.Polyline({
    path: route.stops.map((stop) => ({ lat: stop.lat, lng: stop.lng })),
    strokeColor: "#ea580c",
    strokeOpacity: 0.92,
    strokeWeight: 5,
    map: state.map
  });

  route.stops.forEach((stop, index) => {
    const active = route.active_stop_ids.includes(stop.id) || index === route.stops.length - 1;
    const marker = new google.maps.Marker({
      position: { lat: stop.lat, lng: stop.lng },
      map: state.map,
      title: stop.name,
      icon: {
        path: google.maps.SymbolPath.CIRCLE,
        fillColor: active ? "#0f766e" : "#9ca3af",
        fillOpacity: 1,
        scale: 7,
        strokeColor: "#fff",
        strokeWeight: 2
      }
    });
    const info = new google.maps.InfoWindow({
      content: `<strong>${stop.name}</strong><div>Waiting students: ${stop.students_waiting}</div><div>${active ? "Scheduled stop" : "Likely skipped"}</div>`
    });
    marker.addListener("click", () => info.open({ anchor: marker, map: state.map }));
    state.stopMarkers.push(marker);
  });

  const bounds = new google.maps.LatLngBounds();
  route.stops.forEach((stop) => bounds.extend({ lat: stop.lat, lng: stop.lng }));
  if (state.userLocation) {
    bounds.extend(state.userLocation);
  }
  state.map.fitBounds(bounds, 60);
}

function drawBus(route) {
  const position = route.bus.position;
  if (!state.busMarker) {
    state.busMarker = new google.maps.Marker({
      position,
      map: state.map,
      title: route.bus_id,
      label: "BUS"
    });
  } else {
    state.busMarker.setPosition(position);
  }
}

function drawUser() {
  if (!state.userLocation) {
    return;
  }
  if (!state.userMarker) {
    state.userMarker = new google.maps.Marker({
      position: state.userLocation,
      map: state.map,
      title: "You",
      icon: {
        path: google.maps.SymbolPath.CIRCLE,
        fillColor: "#2563eb",
        fillOpacity: 1,
        scale: 8,
        strokeColor: "#fff",
        strokeWeight: 3
      }
    });
  } else {
    state.userMarker.setPosition(state.userLocation);
  }
}

function renderRoute(route) {
  state.selectedRoute = route;
  els.busId.textContent = route.bus_id;
  els.busSpeed.textContent = `Speed: ${route.bus.speed_kmph} km/h`;
  els.nextEta.textContent = `${route.next_stop_eta_minutes} min`;
  els.nextStop.textContent = `Next stop: ${route.next_stop.name}`;
  els.crowdLevel.textContent = route.crowd_level;
  els.recommendedAction.textContent = route.bus.paused
    ? "Switch commuters to recovery mode"
    : `Students near ${route.next_stop.name} should prepare to leave`;
  drawRoute(route);
  drawBus(route);
  drawUser();
}

function renderTransport(data) {
  els.bestOption.textContent = `Best option: ${data.best_option}`;
  els.arrivalEstimate.textContent = `Arrival: ${data.missed_bus_recovery.estimated_arrival_to_college_minutes} min`;
  els.recoveryPlan.textContent = `If missed, use ${data.missed_bus_recovery.alternative_transport}. Next bus in ${data.missed_bus_recovery.next_bus_in_minutes} min.`;
  els.transportOptions.innerHTML = data.options
    .map(
      (option) => `
        <article class="transport-card ${option.mode === data.best_option ? "best" : ""}">
          <strong>${option.mode}</strong>
          <div class="transport-meta">
            <span>${option.time_minutes} min</span>
            <span>₹${option.cost_inr}</span>
            <span>Risk: ${option.risk}</span>
          </div>
        </article>
      `
    )
    .join("");
}

function renderAlerts(data) {
  els.alertsList.innerHTML = data.alerts
    .slice()
    .reverse()
    .map(
      (alert) => `
        <article class="alert-card">
          <strong>${alert.type.toUpperCase()}</strong>
          <p>${alert.message}</p>
          <div class="alert-meta">
            <span>${new Date(alert.timestamp).toLocaleTimeString()}</span>
          </div>
        </article>
      `
    )
    .join("");
}

function renderAnalytics(data) {
  els.analyticsSummary.innerHTML = `
    <div><strong>${data.network_summary.total_routes}</strong> routes live</div>
    <div><strong>${data.network_summary.late_students}</strong> late-student risk points</div>
    <div><strong>${data.network_summary.total_delay_minutes}</strong> total delay minutes</div>
    <div><strong>${data.network_summary.active_emergencies}</strong> active emergencies</div>
  `;
}

async function refreshNearestStop() {
  if (!state.userLocation) {
    els.nearestStop.textContent = "Location needed";
    els.leaveNow.textContent = "Leave now: unavailable";
    return;
  }
  const nearest = await api("/nearest-stop", {
    method: "POST",
    body: JSON.stringify(state.userLocation)
  });
  els.nearestStop.textContent = nearest.stop_name;
  els.leaveNow.textContent = nearest.recommended
    ? `Leave in ${nearest.leave_now_in_minutes} min`
    : `Walk ${nearest.walking_minutes} min`;
}

async function refreshRoute() {
  if (!state.selectedRouteId || state.trackingPaused) {
    return;
  }
  const route = await api(`/routes/${state.selectedRouteId}`);
  renderRoute(route);
  const [transport, alerts, analytics] = await Promise.all([
    api(`/transport-options?route_id=${state.selectedRouteId}`),
    api(`/alerts/${state.selectedRouteId}`),
    api("/analytics")
  ]);
  renderTransport(transport);
  renderAlerts(alerts);
  renderAnalytics(analytics);
  await refreshNearestStop();
}

async function locateMe() {
  if (!navigator.geolocation) {
    toast("Geolocation is not supported.", "warning");
    return;
  }
  navigator.geolocation.getCurrentPosition(
    async (position) => {
      state.userLocation = { lat: position.coords.latitude, lng: position.coords.longitude };
      drawUser();
      state.map.panTo(state.userLocation);
      await refreshNearestStop();
      toast("Location updated. Leave-now guidance refreshed.");
    },
    () => toast("Unable to fetch your location.", "warning")
  );
}

async function checkIn() {
  if (!state.selectedRoute?.next_stop) {
    return;
  }
  const data = await api("/check-in", {
    method: "POST",
    body: JSON.stringify({
      route_id: state.selectedRoute.id,
      stop_id: state.selectedRoute.next_stop.id,
      student_id: `web-${Date.now()}`
    })
  });
  toast(`${data.message} Crowd: ${data.crowd_level}`);
  await refreshRoute();
}

async function changeRoute() {
  if (!state.selectedRoute) {
    return;
  }
  const anchor = state.selectedRoute.stops[1];
  const data = await api("/control/change-route", {
    method: "POST",
    body: JSON.stringify({
      route_id: state.selectedRoute.id,
      new_stop: {
        id: `${state.selectedRoute.id}-ALT-${Date.now()}`,
        name: "Diversion Pickup",
        lat: anchor.lat + 0.006,
        lng: anchor.lng - 0.005,
        students_waiting: 6
      }
    })
  });
  toast(data.message, "warning");
  await refreshRoute();
}

async function emergency() {
  if (!state.selectedRoute) {
    return;
  }
  const payload = {
    type: "Safety issue",
    bus_id: state.selectedRoute.bus_id,
    route_id: state.selectedRoute.id,
    location: state.userLocation || state.selectedRoute.bus.position,
    description: "Emergency triggered from dashboard."
  };
  const data = await api("/emergency", { method: "POST", body: JSON.stringify(payload) });
  toast(`${data.message} ${data.emergency.id}`, "danger");
  await refreshRoute();
}

async function toggleTracking() {
  state.trackingPaused = !state.trackingPaused;
  els.toggleTrackingBtn.textContent = state.trackingPaused ? "Resume Tracking" : "Pause Tracking";
  const endpoint = state.trackingPaused ? `/control/pause/${state.selectedRouteId}` : `/control/resume/${state.selectedRouteId}`;
  const data = await api(endpoint, { method: "POST" });
  toast(data.message, state.trackingPaused ? "warning" : "success");
  if (!state.trackingPaused) {
    await refreshRoute();
  }
}

function bindEvents() {
  els.routeSelect.addEventListener("change", async (event) => {
    state.selectedRouteId = event.target.value;
    await refreshRoute();
  });
  document.getElementById("locateBtn").addEventListener("click", locateMe);
  document.getElementById("checkInBtn").addEventListener("click", checkIn);
  document.getElementById("divertBtn").addEventListener("click", changeRoute);
  document.getElementById("emergencyBtn").addEventListener("click", emergency);
  els.toggleTrackingBtn.addEventListener("click", toggleTracking);
}

async function start() {
  try {
    await loadMaps();
    const routes = await api("/routes");
    state.routes = routes;
    state.selectedRouteId = routes[0]?.id || null;
    setRouteChoices(routes);
    els.routeSelect.value = state.selectedRouteId;
    bindEvents();
    await refreshRoute();
    window.setInterval(() => {
      refreshRoute().catch((error) => toast(error.message, "danger"));
    }, 5000);
  } catch (error) {
    toast(error.message, "danger");
    els.recommendedAction.textContent = "Check backend server and Google Maps API key.";
  }
}

start();
