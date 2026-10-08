// Ambulance Cockpit Controller

let map = null;
let ambulanceMarker = null;
let hospitalMarker = null;
let signalMarkers = {};
let currentTrip = null;
let simInterval = null;
let sirenActive = false;

// Nagpur City Lifeline Emergency Corridor Route Waypoints (Wardha Road -> Medical Square -> GMC Trauma Center)
const routeWaypoints = [
  { lat: 21.1090, lng: 79.0645, speed: 45 }, // Chhatrapati Square (South Ring Road / Wardha Rd)
  { lat: 21.1150, lng: 79.0700, speed: 65 }, // Ajni Flyover approach
  { lat: 21.1215, lng: 79.0755, speed: 70 }, // Rahate Colony Square (SIG-NAG-04)
  { lat: 21.1275, lng: 79.0765, speed: 68 }, // Dhantoli approach
  { lat: 21.1338, lng: 79.0772, speed: 65 }, // Lokmat Square (SIG-NAG-03)
  { lat: 21.1320, lng: 79.0880, speed: 58 }, // Baidyanath Chowk link
  { lat: 21.1305, lng: 79.0960, speed: 40 }, // Medical Square (SIG-NAG-06)
  { lat: 21.1306, lng: 79.0963, speed: 15 }, // GMC Hospital & Apex Trauma Center ER Bay
];
let waypointIndex = 0;

document.addEventListener('DOMContentLoaded', async () => {
  if (!getToken()) {
    try {
      await quickRoleLogin('ambulance', false);
    } catch (e) {
      console.warn('Auto ambulance login failed:', e);
    }
  }
  initMap();
  await loadSignals();
  await checkActiveTrip();

  // Listen for WebSocket live updates
  initLiveWebSocket({
    'signals_tick': (data) => updateSignalsDisplay(data.signals),
    'priority_corridor_active': () => {
      document.getElementById('btn-corridor').classList.add('active');
      document.getElementById('corridor-status-text').innerText = 'PRIORITY WAVE ENGAGED';
      showToast('Green wave corridor active on all signals!', 'success');
    },
    'trip_ended': () => {
      stopGpsSim();
      showToast('Trip ended successfully.', 'info');
    }
  });
});

function initMap() {
  const start = routeWaypoints[0];
  map = L.map('map', { zoomControl: true }).setView([start.lat, start.lng], 14);

  // OpenStreetMap standard tile layer - 100% Free, zero API key, runs 24/7
  const osmLayer = (typeof createOpenStreetMapLayer === 'function')
    ? createOpenStreetMapLayer()
    : L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        maxZoom: 19,
        subdomains: ['a', 'b', 'c'],
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank">OpenStreetMap</a> contributors (Live 24/7 &bull; Zero API Key)',
        crossOrigin: true
      });
  osmLayer.addTo(map);

  // Optional layer switcher for OpenStreetMap Humanitarian
  const osmHot = (typeof createOsmHumanitarianLayer === 'function')
    ? createOsmHumanitarianLayer()
    : L.tileLayer('https://{s}.tile.openstreetmap.fr/hot/{z}/{x}/{y}.png', {
        maxZoom: 19,
        subdomains: ['a', 'b', 'c'],
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank">OpenStreetMap</a> contributors &bull; HOT style',
        crossOrigin: true
      });

  L.control.layers({
    'OpenStreetMap Standard (24/7)': osmLayer,
    'OpenStreetMap Humanitarian': osmHot
  }, null, { position: 'topright' }).addTo(map);

  // Ambulance Marker (Nagpur 108 EMS)
  const ambIcon = L.divIcon({
    html: '<div style="background:#e11d48;color:#fff;border-radius:50%;width:34px;height:34px;display:flex;align-items:center;justify-content:center;box-shadow:0 0 14px #e11d48;font-size:18px;">🚑</div>',
    className: '',
    iconSize: [34, 34],
    iconAnchor: [17, 17]
  });
  ambulanceMarker = L.marker([start.lat, start.lng], { icon: ambIcon }).addTo(map);
  ambulanceMarker.bindPopup('<strong>Nagpur 108 MEDIC-1 Unit</strong><br>Sector: Wardha Road Corridor');

  // Destination Hospital Marker (GMC Trauma Center)
  const dest = routeWaypoints[routeWaypoints.length - 1];
  const hospIcon = L.divIcon({
    html: '<div style="background:#0284c7;color:#fff;border-radius:8px;padding:4px 8px;font-weight:700;font-size:12px;box-shadow:0 2px 8px rgba(0,0,0,0.2);display:flex;align-items:center;gap:4px;">🏥 GMC TRAUMA CENTER</div>',
    className: '',
    iconSize: [180, 30],
    iconAnchor: [90, 15]
  });
  hospitalMarker = L.marker([dest.lat, dest.lng], { icon: hospIcon }).addTo(map);
  hospitalMarker.bindPopup('<strong>GMC Hospital & Apex Trauma Center</strong><br>Medical Square, Nagpur');

  // Draw Route Polyline
  const polylineCoords = routeWaypoints.map(w => [w.lat, w.lng]);
  L.polyline(polylineCoords, {
    color: '#e11d48',
    weight: 5,
    opacity: 0.7,
    dashArray: '8, 8'
  }).addTo(map);
}

async function loadSignals() {
  try {
    const signals = await apiRequest('/api/signals');
    if (signals) {
      updateSignalsDisplay(signals);
    }
  } catch (err) {
    console.error('Failed to load signals:', err);
  }
}

function updateSignalsDisplay(signals) {
  const listEl = document.getElementById('signals-list');
  if (!listEl) return;
  listEl.innerHTML = '';

  signals.forEach((sig) => {
    // Update map marker
    const color = sig.phase === 'GREEN' ? '#10b981' : (sig.phase === 'YELLOW' ? '#f59e0b' : '#ef4444');
    if (!signalMarkers[sig.id]) {
      const icon = L.divIcon({
        html: `<div id="map-sig-${sig.id}" style="background:${color};width:16px;height:16px;border-radius:50%;border:2px solid #fff;box-shadow:0 0 6px ${color};"></div>`,
        className: '',
        iconSize: [16, 16],
        iconAnchor: [8, 8]
      });
      signalMarkers[sig.id] = L.marker([sig.lat, sig.lng], { icon }).addTo(map);
      signalMarkers[sig.id].bindPopup(`<strong>${sig.name}</strong><br>Code: ${sig.signal_code}`);
    } else {
      const el = document.getElementById(`map-sig-${sig.id}`);
      if (el) {
        el.style.background = color;
        el.style.boxShadow = `0 0 8px ${color}`;
      }
    }

    // List item
    const dotClass = sig.phase === 'GREEN' ? 'dot-green' : (sig.phase === 'YELLOW' ? 'dot-yellow' : 'dot-red');
    const item = document.createElement('div');
    item.className = 'signal-step-pill';
    item.innerHTML = `
      <div>
        <strong>${sig.signal_code}</strong> - ${sig.name}
        <div style="font-size:0.75rem;color:#64748b;">Status: ${sig.priority || 'NORMAL'}</div>
      </div>
      <div style="display:flex;align-items:center;gap:0.5rem;">
        <span style="font-family:var(--font-mono);font-weight:700;">${sig.seconds_remaining || 0}s</span>
        <span class="signal-dot ${dotClass}"></span>
      </div>
    `;
    listEl.appendChild(item);
  });
}

async function checkActiveTrip() {
  try {
    const trips = await apiRequest('/api/trips');
    const active = trips?.find(t => t.status === 'ACTIVE');
    if (active) {
      currentTrip = active;
      setCockpitActive(true);
      document.getElementById('trip-code-display').innerText = active.trip_code;
      document.getElementById('eta-display').innerText = Math.round(active.eta_seconds / 60) + ' min';
      document.getElementById('dist-display').innerText = active.distance_km + ' km';
      startGpsSim();
    }
  } catch (err) {
    console.error(err);
  }
}

async function startNewRun() {
  const emergencyType = document.getElementById('emergency-type').value;
  try {
    const res = await apiRequest('/api/trips/start', {
      method: 'POST',
      body: JSON.stringify({
        vehicle_id: 'veh-101',
        destination_hospital_id: 'hosp-01',
        emergency_type: emergencyType
      })
    });
    if (res && res.status === 'ok') {
      currentTrip = { id: res.trip_id, trip_code: res.trip_code };
      showToast(`Emergency run ${res.trip_code} started!`, 'success');
      setCockpitActive(true);
      document.getElementById('trip-code-display').innerText = res.trip_code;
      waypointIndex = 0;
      startGpsSim();
      if (!sirenActive) toggleSiren();
    }
  } catch (err) {
    console.error(err);
  }
}

async function requestEmergencyCorridor() {
  if (!currentTrip) {
    showToast('Start an emergency run first.', 'warning');
    return;
  }
  try {
    const res = await apiRequest(`/api/trips/${currentTrip.id}/request-priority`, { method: 'POST' });
    if (res && res.status === 'ok') {
      document.getElementById('btn-corridor').classList.add('active');
      document.getElementById('corridor-status-text').innerText = 'PRIORITY WAVE ENGAGED';
      showToast('Green corridor wave active! All intersections clearing.', 'success');
    }
  } catch (err) {
    console.error(err);
  }
}

function startGpsSim() {
  if (simInterval) clearInterval(simInterval);
  simInterval = setInterval(async () => {
    if (!currentTrip) return;
    waypointIndex = (waypointIndex + 1) % routeWaypoints.length;
    const pt = routeWaypoints[waypointIndex];

    // Update marker
    ambulanceMarker.setLatLng([pt.lat, pt.lng]);
    map.panTo([pt.lat, pt.lng]);

    // Speed fluctuation
    const currentSpeed = pt.speed + Math.floor(Math.random() * 8 - 4);
    document.getElementById('speed-num').innerText = currentSpeed;

    // Post to backend
    try {
      const res = await apiRequest(`/api/trips/${currentTrip.id}/gps`, {
        method: 'POST',
        body: JSON.stringify({
          latitude: pt.lat,
          longitude: pt.lng,
          speed_kmh: currentSpeed
        })
      });
      if (res) {
        document.getElementById('eta-display').innerText = Math.round(res.eta_seconds / 60) + ' min';
        document.getElementById('dist-display').innerText = res.distance_km + ' km';
        if (res.distance_km <= 0.2) {
          showToast('Approaching hospital trauma entrance!', 'info');
        }
      }
    } catch (e) {}
  }, 3000);
}

function stopGpsSim() {
  if (simInterval) {
    clearInterval(simInterval);
    simInterval = null;
  }
}

async function completeRun() {
  if (!currentTrip) return;
  try {
    const res = await apiRequest(`/api/trips/${currentTrip.id}/end`, { method: 'POST' });
    if (res && res.status === 'ok') {
      showToast(res.message, 'success');
      stopGpsSim();
      setCockpitActive(false);
      currentTrip = null;
      document.getElementById('btn-corridor').classList.remove('active');
      document.getElementById('corridor-status-text').innerText = 'REQUEST PRIORITY CORRIDOR';
      if (sirenActive) toggleSiren();
    }
  } catch (err) {
    console.error(err);
  }
}

function setCockpitActive(isActive) {
  document.getElementById('active-run-panel').style.display = isActive ? 'block' : 'none';
  document.getElementById('new-run-panel').style.display = isActive ? 'none' : 'block';
}

function toggleSiren() {
  sirenActive = !sirenActive;
  const btn = document.getElementById('btn-siren');
  if (sirenActive) {
    btn.classList.add('active');
    btn.innerHTML = '🚨 SIRENS & BEACONS ACTIVE';
  } else {
    btn.classList.remove('active');
    btn.innerHTML = '🚨 SIRENS MUTED';
  }
}
