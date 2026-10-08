// Real-World Ambulance Cockpit Controller & Routing Engine

let map = null;
let ambulanceMarker = null;
let hospitalMarker = null;
let signalMarkers = {};
let routePolyline = null;
let currentTrip = null;
let simInterval = null;
let sirenActive = false;

// Default Ambulance Base (Chhatrapati Square, Wardha Road, Nagpur)
let currentOrigin = { lat: 21.1090, lng: 79.0645 };
let dynamicRouteWaypoints = [];
let waypointIndex = 0;
let hospitalsList = [];

document.addEventListener('DOMContentLoaded', async () => {
  if (!getToken()) {
    try {
      await quickRoleLogin('ambulance', false);
    } catch (e) {
      console.warn('Auto ambulance login failed:', e);
    }
  }
  initMap();
  await loadHospitals();
  await loadSignals();
  await checkActiveTrip();
  await previewCalculatedRoute();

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
      showToast('Emergency run ended successfully.', 'info');
    }
  });
});

function initMap() {
  map = L.map('map', { zoomControl: true }).setView([currentOrigin.lat, currentOrigin.lng], 14);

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

  // Ambulance Unit Marker (Nagpur 108 EMS)
  const ambIcon = L.divIcon({
    html: '<div style="background:#e11d48;color:#fff;border-radius:50%;width:34px;height:34px;display:flex;align-items:center;justify-content:center;box-shadow:0 0 14px #e11d48;font-size:18px;">🚑</div>',
    className: '',
    iconSize: [34, 34],
    iconAnchor: [17, 17]
  });
  ambulanceMarker = L.marker([currentOrigin.lat, currentOrigin.lng], { icon: ambIcon, draggable: true }).addTo(map);
  ambulanceMarker.bindPopup('<strong>Nagpur 108 MEDIC-1 Unit</strong><br>Drag or click map to change pickup location');

  ambulanceMarker.on('dragend', function (e) {
    const coord = e.target.getLatLng();
    setPickupLocation(coord.lat, coord.lng, `Pin (${coord.lat.toFixed(4)}, ${coord.lng.toFixed(4)})`);
  });

  // Map click to place pickup position
  map.on('click', (e) => {
    if (!currentTrip) {
      setPickupLocation(e.latlng.lat, e.latlng.lng, `Pin (${e.latlng.lat.toFixed(4)}, ${e.latlng.lng.toFixed(4)})`);
    }
  });
}

async function loadHospitals() {
  try {
    const list = await apiRequest('/api/hospitals');
    if (list && list.length > 0) {
      hospitalsList = list;
      const select = document.getElementById('destination-hospital');
      if (select) {
        select.innerHTML = '';
        list.forEach(h => {
          const opt = document.createElement('option');
          opt.value = h.id;
          opt.innerText = `🏥 ${h.name} (${h.available_beds} beds free)`;
          select.appendChild(opt);
        });
      }
    }
  } catch (err) {
    console.error('Failed to load hospitals list:', err);
  }
}

async function previewCalculatedRoute() {
  const select = document.getElementById('destination-hospital');
  const hospId = select ? select.value : 'hosp-01';
  const hosp = hospitalsList.find(h => h.id === hospId) || hospitalsList[0] || {
    name: 'GMC Hospital Apex Trauma Center',
    latitude: 21.1306,
    longitude: 79.0963,
  };

  const summaryEl = document.getElementById('route-summary-box');
  if (summaryEl) {
    summaryEl.innerHTML = '🔄 Finding optimal road route via real-world routing engine...';
  }

  try {
    const res = await apiRequest(`/api/routes/directions?origin_lat=${currentOrigin.lat}&origin_lng=${currentOrigin.lng}&dest_lat=${hosp.latitude}&dest_lng=${hosp.longitude}`);
    if (res && res.coordinates && res.coordinates.length > 0) {
      dynamicRouteWaypoints = res.coordinates.map((pt, idx) => ({
        lat: pt[0],
        lng: pt[1],
        speed: 55 + Math.floor(Math.sin(idx) * 10),
      }));

      // Render Hospital Marker
      const hospIcon = L.divIcon({
        html: `<div style="background:#0284c7;color:#fff;border-radius:8px;padding:4px 8px;font-weight:700;font-size:12px;box-shadow:0 2px 8px rgba(0,0,0,0.2);display:flex;align-items:center;gap:4px;">🏥 ${hosp.name.toUpperCase()}</div>`,
        className: '',
        iconSize: [210, 30],
        iconAnchor: [105, 15]
      });
      if (!hospitalMarker) {
        hospitalMarker = L.marker([hosp.latitude, hosp.longitude], { icon: hospIcon }).addTo(map);
      } else {
        hospitalMarker.setLatLng([hosp.latitude, hosp.longitude]);
        hospitalMarker.setIcon(hospIcon);
      }
      hospitalMarker.bindPopup(`<strong>${hosp.name}</strong><br>Receiving Facility`);

      // Update Polyline
      if (routePolyline) {
        map.removeLayer(routePolyline);
      }
      routePolyline = L.polyline(res.coordinates, {
        color: '#e11d48',
        weight: 5,
        opacity: 0.85,
        dashArray: '8, 8'
      }).addTo(map);

      map.fitBounds(routePolyline.getBounds(), { padding: [40, 40] });

      const minEst = Math.round(res.duration_seconds / 60);
      const sigsCount = res.corridor_signals ? res.corridor_signals.length : 0;
      if (summaryEl) {
        summaryEl.innerHTML = `
          <strong>🛣️ Real Road Route (${res.provider})</strong><br>
          Distance: <strong>${res.distance_km} km</strong> &bull; ETA: <strong>${minEst} min</strong> &bull; Corridor Intersections: <strong>${sigsCount}</strong>
        `;
      }
    }
  } catch (err) {
    console.error('Route calculation error:', err);
    if (summaryEl) {
      summaryEl.innerHTML = '⚠️ Using city arterial highway corridor.';
    }
  }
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
  const destinationHospitalId = document.getElementById('destination-hospital')?.value || 'hosp-01';

  try {
    const res = await apiRequest('/api/trips/start', {
      method: 'POST',
      body: JSON.stringify({
        vehicle_id: 'veh-101',
        destination_hospital_id: destinationHospitalId,
        emergency_type: emergencyType,
        origin_lat: currentOrigin.lat,
        origin_lng: currentOrigin.lng,
      })
    });
    if (res && res.status === 'ok') {
      currentTrip = { id: res.trip_id, trip_code: res.trip_code };
      showToast(`Emergency run ${res.trip_code} initiated! Routing via ${res.routing_provider || 'OSRM'}`, 'success');
      setCockpitActive(true);
      document.getElementById('trip-code-display').innerText = res.trip_code;
      document.getElementById('eta-display').innerText = Math.round(res.eta_seconds / 60) + ' min';
      document.getElementById('dist-display').innerText = res.distance_km + ' km';

      if (res.route_coordinates && res.route_coordinates.length > 0) {
        dynamicRouteWaypoints = res.route_coordinates.map((pt, idx) => ({
          lat: pt[0],
          lng: pt[1],
          speed: 60 + Math.floor(Math.sin(idx) * 8),
        }));
      }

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
  const waypoints = (dynamicRouteWaypoints && dynamicRouteWaypoints.length > 0)
    ? dynamicRouteWaypoints
    : [currentOrigin];

  simInterval = setInterval(async () => {
    if (!currentTrip) return;
    const prevIdx = waypointIndex;
    waypointIndex = (waypointIndex + 1) % waypoints.length;
    const pt = waypoints[waypointIndex];
    const prevPt = waypoints[prevIdx] || pt;

    // Calculate heading angle
    const heading = Math.round((Math.atan2(pt.lng - prevPt.lng, pt.lat - prevPt.lat) * 180 / Math.PI + 360) % 360);

    // Update marker
    ambulanceMarker.setLatLng([pt.lat, pt.lng]);
    map.panTo([pt.lat, pt.lng]);

    // Speed fluctuation
    const currentSpeed = (pt.speed || 60) + Math.floor(Math.random() * 6 - 3);
    document.getElementById('speed-num').innerText = currentSpeed;

    // Post to backend with sub 1-4s interval (1.6s real-time telemetry gap)
    try {
      const res = await apiRequest(`/api/trips/${currentTrip.id}/gps`, {
        method: 'POST',
        body: JSON.stringify({
          latitude: pt.lat,
          longitude: pt.lng,
          speed_kmh: currentSpeed,
          heading_deg: heading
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
  }, 1600);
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
      await previewCalculatedRoute();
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

// Nagpur Landmark Database & Google Maps-style Location Picker
const NAGPUR_LANDMARKS = [
  { name: 'Sitabuldi Interchange & Metro', lat: 21.1458, lng: 79.0825 },
  { name: 'Dharampeth / Law College Square', lat: 21.1420, lng: 79.0585 },
  { name: 'Dr. Babasaheb Ambedkar Airport / MIHAN', lat: 21.0560, lng: 79.0280 },
  { name: 'Sadar Residency Road / Central Point', lat: 21.1600, lng: 79.0830 },
  { name: 'Chhatrapati Square / Ring Road', lat: 21.1090, lng: 79.0645 },
  { name: 'Samvidhan Chowk / RBI Civil Lines', lat: 21.1526, lng: 79.0815 },
  { name: 'Medical Square (GMC Emergency Gate)', lat: 21.1305, lng: 79.0960 },
  { name: 'Lokmat Square / Wardha Road', lat: 21.1338, lng: 79.0772 },
  { name: 'Rahate Colony Square / Wardha Rd', lat: 21.1215, lng: 79.0755 },
  { name: 'Shankar Nagar Square / West Ambazari', lat: 21.1352, lng: 79.0562 },
  { name: 'Panchsheel Square / Ramdaspeth', lat: 21.1405, lng: 79.0810 },
  { name: 'Khamla Square / Deo Nagar', lat: 21.1155, lng: 79.0615 },
  { name: 'Mankapur Sports Complex / Koradi Rd', lat: 21.1870, lng: 79.0750 },
  { name: 'Trimurti Nagar Square / Ring Road', lat: 21.1120, lng: 79.0390 },
  { name: 'Manewada Square / South Ring Road', lat: 21.1020, lng: 79.0980 },
  { name: 'Pratap Nagar Square', lat: 21.1220, lng: 79.0520 },
  { name: 'IT Park Gayatri Nagar / VNIT', lat: 21.1250, lng: 79.0510 },
  { name: 'Futala Lake Road / Telangkhedi', lat: 21.1540, lng: 79.0430 }
];

let searchDebounce = null;

function handleOriginSearch(query) {
  clearTimeout(searchDebounce);
  const container = document.getElementById('origin-search-suggestions');
  if (!container) return;
  const q = (query || '').trim().toLowerCase();
  if (q.length < 2) {
    container.style.display = 'none';
    return;
  }

  searchDebounce = setTimeout(async () => {
    // 1. Check local landmarks first
    const localMatches = NAGPUR_LANDMARKS.filter(lm => lm.name.toLowerCase().includes(q));
    
    container.innerHTML = '';
    localMatches.slice(0, 5).forEach(m => {
      const item = document.createElement('div');
      item.style.padding = '0.5rem 0.75rem';
      item.style.cursor = 'pointer';
      item.style.borderBottom = '1px solid #f1f5f9';
      item.style.fontSize = '0.8rem';
      item.innerHTML = `📍 <strong>${m.name}</strong> <span style="color:#64748b; font-size:0.7rem;">(${m.lat.toFixed(4)}, ${m.lng.toFixed(4)})</span>`;
      item.onmousedown = () => {
        setPickupLocation(m.lat, m.lng, m.name);
        container.style.display = 'none';
      };
      container.appendChild(item);
    });

    if (localMatches.length > 0) {
      container.style.display = 'block';
    } else {
      // Nominatim search fallback for Nagpur
      try {
        const resp = await fetch(`https://nominatim.openstreetmap.org/search?format=json&q=${encodeURIComponent(q + ', Nagpur')}&limit=4`);
        const results = await resp.json();
        if (results && results.length > 0) {
          container.innerHTML = '';
          results.forEach(r => {
            const item = document.createElement('div');
            item.style.padding = '0.5rem 0.75rem';
            item.style.cursor = 'pointer';
            item.style.borderBottom = '1px solid #f1f5f9';
            item.style.fontSize = '0.8rem';
            item.innerHTML = `📍 <strong>${r.display_name.split(',')[0]}</strong> <span style="color:#64748b; font-size:0.7rem;">(${parseFloat(r.lat).toFixed(4)}, ${parseFloat(r.lon).toFixed(4)})</span>`;
            item.onmousedown = () => {
              setPickupLocation(parseFloat(r.lat), parseFloat(r.lon), r.display_name.split(',')[0]);
              container.style.display = 'none';
            };
            container.appendChild(item);
          });
          container.style.display = 'block';
        } else {
          container.style.display = 'none';
        }
      } catch (e) {
        container.style.display = 'none';
      }
    }
  }, 300);
}

function setPickupLocation(lat, lng, name) {
  currentOrigin = { lat, lng };
  if (ambulanceMarker) {
    ambulanceMarker.setLatLng([lat, lng]);
  }
  if (map) {
    map.panTo([lat, lng]);
  }
  const input = document.getElementById('origin-search-input');
  if (input) input.value = name || `${lat.toFixed(4)}, ${lng.toFixed(4)}`;
  const disp = document.getElementById('origin-coord-display');
  if (disp) disp.innerText = `${name || 'Custom Coordinates'} (${lat.toFixed(4)}, ${lng.toFixed(4)})`;
  previewCalculatedRoute();
}

function useDeviceGpsLocation() {
  if (navigator.geolocation) {
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setPickupLocation(pos.coords.latitude, pos.coords.longitude, 'Live Device GPS');
        showToast('Live device GPS coordinates locked.', 'success');
      },
      (err) => {
        showToast('Device GPS unavailable. Using Nagpur central beacon.', 'info');
        setPickupLocation(21.1090, 79.0645, 'Chhatrapati Sq Base');
      },
      { enableHighAccuracy: true, timeout: 5000 }
    );
  } else {
    setPickupLocation(21.1090, 79.0645, 'Chhatrapati Sq Base');
  }
}

