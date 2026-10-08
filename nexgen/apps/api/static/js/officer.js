// Field Officer Tactical Controller

let nearbySignals = [];
let officerMap = null;
let officerMarker = null;
let signalMapMarkers = {};
let ambulanceMarker = null;

document.addEventListener('DOMContentLoaded', async () => {
  if (!getToken()) {
    try {
      await quickRoleLogin('officer', false);
    } catch (e) {
      console.warn('Auto officer login failed:', e);
    }
  }
  initOfficerMap();
  await loadOfficerSignals();
  await loadIncidents();

  initLiveWebSocket({
    'signals_tick': (data) => {
      updateSignalPhases(data.signals);
    },
    'officers_tick': (data) => {
      updateOfficerPatrolMarkers(data.officers);
    },
    'trip_started': (data) => {
      showAlertAmbulanceApproaching(data);
    },
    'gps_update': (data) => {
      updateAmbulanceDistance(data);
    },
    'incident_reported': (data) => {
      showToast(`Incident reported at ${data.intersection}`, 'info');
      loadIncidents();
    }
  });
});

function initOfficerMap() {
  const container = document.getElementById('officer-map');
  if (!container || officerMap) return;

  officerMap = L.map('officer-map', { zoomControl: true }).setView([21.1305, 79.0850], 14);

  // OpenStreetMap standard tile layer - 100% Free, zero API key, runs 24/7
  const osmStandard = (typeof createOpenStreetMapLayer === 'function')
    ? createOpenStreetMapLayer()
    : L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        maxZoom: 19,
        subdomains: ['a', 'b', 'c'],
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank">OpenStreetMap</a> contributors (Live 24/7 &bull; Zero API Key)',
        crossOrigin: true
      });
  osmStandard.addTo(officerMap);

  // Officer Patrol Unit Marker (Nagpur City Police)
  const offIcon = L.divIcon({
    html: '<div style="background:#d97706;color:#fff;border-radius:50%;width:34px;height:34px;display:flex;align-items:center;justify-content:center;box-shadow:0 0 14px #d97706;font-size:18px;">👮</div>',
    className: '',
    iconSize: [34, 34],
    iconAnchor: [17, 17]
  });
  officerMarker = L.marker([21.1305, 79.0850], { icon: offIcon, draggable: true }).addTo(officerMap);
  officerMarker.bindPopup('<strong>Nagpur Police Patrol Unit NPD-9142</strong><br>Sector: Central / Wardha Road Corridor<br><small>Drag to relocate patrol post</small>');

  officerMarker.on('dragend', async (e) => {
    const latlng = e.target.getLatLng();
    try {
      await apiRequest('/api/officer/gps', {
        method: 'POST',
        body: JSON.stringify({
          latitude: latlng.lat,
          longitude: latlng.lng,
          speed_kmh: 32.0,
          heading_deg: 180.0
        })
      });
      showToast('Patrol post coordinates updated across city grid.', 'success');
    } catch(err) {
      console.error(err);
    }
  });
}

function updateOfficerPatrolMarkers(officers) {
  if (!officerMap || !officers) return;
  officers.forEach(o => {
    if (o.badge_number === 'NPD-9142' && officerMarker) {
      officerMarker.setLatLng([o.lat, o.lng]);
    }
  });
}

async function loadOfficerSignals() {
  try {
    const list = await apiRequest('/api/officer/signals');
    nearbySignals = list || [];
    renderNearbySignals();
    renderSignalsOnOfficerMap();
  } catch (err) {
    console.error(err);
  }
}

function renderSignalsOnOfficerMap() {
  if (!officerMap) return;

  // Pre-mapped Nagpur coordinates for signals
  const coordsMap = {
    'SIG-NAG-01': [21.1458, 79.0825],
    'SIG-NAG-02': [21.1526, 79.0815],
    'SIG-NAG-03': [21.1338, 79.0772],
    'SIG-NAG-04': [21.1215, 79.0755],
    'SIG-NAG-05': [21.1090, 79.0645],
    'SIG-NAG-06': [21.1305, 79.0960],
    'SIG-NAG-07': [21.1352, 79.0562],
  };

  nearbySignals.forEach(sig => {
    const coords = (sig.latitude && sig.longitude)
      ? [sig.latitude, sig.longitude]
      : (coordsMap[sig.signal_code] || [21.1350 + Math.random() * 0.005, 79.0780 + Math.random() * 0.005]);
    const isGreen = sig.current_phase === 'GREEN';
    const color = isGreen ? '#10b981' : (sig.current_phase === 'YELLOW' ? '#f59e0b' : '#ef4444');

    if (!signalMapMarkers[sig.id]) {
      const marker = L.circleMarker(coords, {
        radius: 11,
        fillColor: color,
        color: '#ffffff',
        weight: 3,
        opacity: 1,
        fillOpacity: 0.95
      }).addTo(officerMap);

      marker.bindPopup(`<strong>${sig.signal_code}</strong><br>${sig.name}<br>Phase: <strong>${sig.current_phase}</strong>`);
      signalMapMarkers[sig.id] = marker;
    } else {
      signalMapMarkers[sig.id].setStyle({ fillColor: color });
    }
  });
}

function renderNearbySignals() {
  const container = document.getElementById('nearby-signals-list');
  if (!container) return;
  container.innerHTML = '';

  nearbySignals.forEach((sig) => {
    const isGreen = sig.current_phase === 'GREEN';
    const item = document.createElement('div');
    item.className = 'proximity-radar-item';
    item.innerHTML = `
      <div>
        <div style="font-weight:700;">${sig.signal_code} &bull; ${sig.name}</div>
        <div style="font-size:0.75rem; color:#64748b;">
          Radar Distance: <strong>${sig.distance_meters}m</strong> &bull; Phase: 
          <span id="phase-txt-${sig.id}" style="color:${isGreen ? '#10b981' : '#ef4444'}; font-weight:700;">
            ${sig.current_phase}
          </span>
        </div>
      </div>
      <div style="display:flex; gap:0.4rem;">
        <button class="btn-tactical" onclick="triggerTacticalGreen('${sig.id}')">
          🟢 Clear Wave
        </button>
      </div>
    `;
    container.appendChild(item);
  });
}

function updateSignalPhases(signals) {
  signals.forEach((s) => {
    const el = document.getElementById(`phase-txt-${s.id}`);
    if (el) {
      el.innerText = s.phase;
      el.style.color = s.phase === 'GREEN' ? '#10b981' : (s.phase === 'YELLOW' ? '#f59e0b' : '#ef4444');
    }
    if (signalMapMarkers[s.id]) {
      const color = s.phase === 'GREEN' ? '#10b981' : (s.phase === 'YELLOW' ? '#f59e0b' : '#ef4444');
      signalMapMarkers[s.id].setStyle({ fillColor: color });
    }
  });
}

async function triggerTacticalGreen(signalId) {
  try {
    const res = await apiRequest(`/api/signals/${signalId}/override`, {
      method: 'POST',
      body: JSON.stringify({ phase: 'GREEN' })
    });
    if (res && res.status === 'ok') {
      showToast('Tactical Green Wave locked at intersection.', 'success');
      loadOfficerSignals();
    }
  } catch (err) {
    console.error(err);
  }
}

function showAlertAmbulanceApproaching(trip) {
  const box = document.getElementById('ambulance-proximity-alert');
  if (box) {
    box.style.display = 'block';
    document.getElementById('approaching-unit-code').innerText = trip.vehicle_code;
    document.getElementById('approaching-type').innerText = trip.emergency_type;
  }

  if (officerMap && trip.current_lat && trip.current_lng) {
    if (!ambulanceMarker) {
      const ambIcon = L.divIcon({
        html: '<div style="background:#e11d48;color:#fff;border-radius:50%;width:34px;height:34px;display:flex;align-items:center;justify-content:center;box-shadow:0 0 14px #e11d48;font-size:18px;">🚑</div>',
        className: '',
        iconSize: [34, 34],
        iconAnchor: [17, 17]
      });
      ambulanceMarker = L.marker([trip.current_lat, trip.current_lng], { icon: ambIcon }).addTo(officerMap);
    } else {
      ambulanceMarker.setLatLng([trip.current_lat, trip.current_lng]);
    }
    ambulanceMarker.bindPopup(`<strong>Incoming ${trip.vehicle_code}</strong><br>Triage: ${trip.emergency_type}`);
  }
}

function updateAmbulanceDistance(gps) {
  const distEl = document.getElementById('approaching-dist');
  if (distEl) {
    distEl.innerText = gps.distance_km + ' km';
  }

  if (officerMap && gps.latitude && gps.longitude) {
    if (!ambulanceMarker) {
      const ambIcon = L.divIcon({
        html: '<div style="background:#e11d48;color:#fff;border-radius:50%;width:34px;height:34px;display:flex;align-items:center;justify-content:center;box-shadow:0 0 14px #e11d48;font-size:18px;">🚑</div>',
        className: '',
        iconSize: [34, 34],
        iconAnchor: [17, 17]
      });
      ambulanceMarker = L.marker([gps.latitude, gps.longitude], { icon: ambIcon }).addTo(officerMap);
    } else {
      ambulanceMarker.setLatLng([gps.latitude, gps.longitude]);
    }
  }
}

async function submitIncident() {
  const intersection = document.getElementById('incident-intersection').value;
  const incident_type = document.getElementById('incident-type').value;
  const description = document.getElementById('incident-desc').value.trim();

  if (!description) {
    showToast('Please enter an incident description.', 'warning');
    return;
  }

  try {
    const res = await apiRequest('/api/officer/incidents', {
      method: 'POST',
      body: JSON.stringify({
        intersection,
        incident_type,
        description
      })
    });
    if (res && res.status === 'ok') {
      showToast('Incident reported to Control Room!', 'success');
      document.getElementById('incident-desc').value = '';
      loadIncidents();
    }
  } catch (err) {
    console.error(err);
  }
}

async function loadIncidents() {
  try {
    const list = await apiRequest('/api/officer/incidents');
    const container = document.getElementById('incidents-history');
    if (!container) return;
    container.innerHTML = '';
    if (!list || list.length === 0) {
      container.innerHTML = '<div style="color:#94a3b8; font-size:0.8rem; text-align:center; padding:1rem;">No recent field incidents.</div>';
      return;
    }
    list.slice(0, 5).forEach((inc) => {
      const item = document.createElement('div');
      item.style.padding = '0.75rem';
      item.style.borderBottom = '1px solid #f1f5f9';
      item.style.fontSize = '0.8rem';
      item.innerHTML = `
        <div style="display:flex; justify-content:space-between; font-weight:700;">
          <span>${inc.incident_type} &bull; ${inc.intersection}</span>
          <span style="color:#d97706;">${inc.status}</span>
        </div>
        <div style="color:#475569; margin-top:2px;">${inc.description}</div>
      `;
      container.appendChild(item);
    });
  } catch (err) {
    console.error(err);
  }
}
