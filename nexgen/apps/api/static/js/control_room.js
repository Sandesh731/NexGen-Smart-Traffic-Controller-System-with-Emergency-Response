// Control Room / Traffic Operations Center Controller

let map = null;
let signalMarkers = {};
let ambulanceMarker = null;
let corridorActive = false;

document.addEventListener('DOMContentLoaded', async () => {
  if (!getToken()) {
    try {
      await quickRoleLogin('control_room', false);
    } catch (e) {
      console.warn('Auto control room login failed:', e);
    }
  }
  initMap();
  await loadSignals();
  await loadStats();

  // Listen to WebSocket events
  initLiveWebSocket({
    'signals_tick': (data) => {
      renderSignalSwitchboard(data.signals);
    },
    'corridor_update': (data) => {
      corridorActive = data.active;
      updateCorridorButtonState();
      showToast(data.active ? 'Corridor wave forced GREEN.' : 'Corridor restored to auto timing.', 'info');
    },
    'trip_started': (data) => {
      showToast(`🚨 Active Ambulance Priority Requested: ${data.vehicle_code}`, 'warning');
      updateAmbulanceMarker(data.current_lat, data.current_lng);
    },
    'gps_update': (data) => {
      updateAmbulanceMarker(data.latitude, data.longitude);
    },
    'trip_ended': () => {
      if (ambulanceMarker) {
        map.removeLayer(ambulanceMarker);
        ambulanceMarker = null;
      }
      showToast('Emergency run completed. City grid normal.', 'success');
    }
  });
});

function initMap() {
  map = L.map('ops-map').setView([21.1350, 79.0780], 13);

  // OpenStreetMap standard tile layer - 100% Free, zero API key, runs 24/7
  const osmStandard = (typeof createOpenStreetMapLayer === 'function')
    ? createOpenStreetMapLayer()
    : L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        maxZoom: 19,
        subdomains: ['a', 'b', 'c'],
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank">OpenStreetMap</a> contributors (Live 24/7 &bull; Zero API Key)',
        crossOrigin: true
      });
  osmStandard.addTo(map);

  const osmHot = (typeof createOsmHumanitarianLayer === 'function')
    ? createOsmHumanitarianLayer()
    : L.tileLayer('https://{s}.tile.openstreetmap.fr/hot/{z}/{x}/{y}.png', {
        maxZoom: 19,
        subdomains: ['a', 'b', 'c'],
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank">OpenStreetMap</a> contributors &bull; HOT style',
        crossOrigin: true
      });

  L.control.layers({
    'OpenStreetMap Standard (24/7)': osmStandard,
    'OpenStreetMap Humanitarian': osmHot
  }, null, { position: 'topright' }).addTo(map);
}

async function loadSignals() {
  try {
    const list = await apiRequest('/api/signals');
    if (list) {
      renderSignalSwitchboard(list);
    }
  } catch (err) {
    console.error(err);
  }
}

async function loadStats() {
  try {
    const stats = await apiRequest('/api/admin/system-stats');
    if (stats) {
      document.getElementById('stat-signals-count').innerText = stats.signals_count;
      document.getElementById('stat-active-trips').innerText = stats.active_trips_count;
      document.getElementById('stat-corridors').innerText = stats.active_corridors_count;
    }
  } catch (err) {
    console.error(err);
  }
}

function renderSignalSwitchboard(signals) {
  const container = document.getElementById('signals-switchboard');
  if (!container) return;
  container.innerHTML = '';

  signals.forEach((sig) => {
    // Map Marker
    const color = sig.phase === 'GREEN' ? '#10b981' : (sig.phase === 'YELLOW' ? '#f59e0b' : '#ef4444');
    if (!signalMarkers[sig.id]) {
      const icon = L.divIcon({
        html: `<div id="ops-sig-${sig.id}" style="background:${color};width:20px;height:20px;border-radius:50%;border:2px solid #fff;box-shadow:0 0 10px ${color};display:flex;align-items:center;justify-content:center;color:#fff;font-size:10px;font-weight:700;">●</div>`,
        className: '',
        iconSize: [20, 20],
        iconAnchor: [10, 10]
      });
      signalMarkers[sig.id] = L.marker([sig.lat || sig.latitude, sig.lng || sig.longitude], { icon }).addTo(map);
      signalMarkers[sig.id].bindPopup(`<strong>${sig.name}</strong><br>Code: ${sig.signal_code}`);
    } else {
      const el = document.getElementById(`ops-sig-${sig.id}`);
      if (el) {
        el.style.background = color;
        el.style.boxShadow = `0 0 10px ${color}`;
      }
    }

    // Switchboard Card
    const pillClass = sig.phase === 'GREEN' ? 'pill-green' : (sig.phase === 'YELLOW' ? 'pill-yellow' : 'pill-red');
    const isOverride = sig.priority && sig.priority !== 'NORMAL';

    const box = document.createElement('div');
    box.className = 'signal-box';
    box.innerHTML = `
      <div class="signal-box-header">
        <div>
          <strong style="font-size:0.9rem;">${sig.signal_code}</strong> &bull; <span style="font-size:0.85rem;">${sig.name}</span>
          ${isOverride ? `<span style="font-size:0.7rem; font-weight:700; color:#e11d48; margin-left:4px;">[${sig.priority}]</span>` : ''}
        </div>
        <span class="signal-light-pill ${pillClass}">
          ${sig.phase} (${sig.seconds_remaining || 0}s)
        </span>
      </div>
      <div style="display:flex; justify-content:space-between; align-items:center;">
        <span style="font-size:0.75rem; color:#64748b;">Cycle: 30s &bull; Mode: ${sig.priority || 'NORMAL'}</span>
        <div class="signal-actions">
          <button class="btn-phase green" onclick="overrideSignal('${sig.id}', 'GREEN')">Force Green</button>
          <button class="btn-phase red" onclick="overrideSignal('${sig.id}', 'RED')">Hold Red</button>
          <button class="btn-phase" onclick="resetSignal('${sig.id}')">Auto</button>
        </div>
      </div>
    `;
    container.appendChild(box);
  });
}

function updateAmbulanceMarker(lat, lng) {
  if (!ambulanceMarker) {
    const icon = L.divIcon({
      html: '<div style="background:#e11d48;color:#fff;border-radius:50%;width:30px;height:30px;display:flex;align-items:center;justify-content:center;box-shadow:0 0 12px #e11d48;font-size:16px;">🚑</div>',
      className: '',
      iconSize: [30, 30],
      iconAnchor: [15, 15]
    });
    ambulanceMarker = L.marker([lat, lng], { icon }).addTo(map);
  } else {
    ambulanceMarker.setLatLng([lat, lng]);
  }
}

async function overrideSignal(signalId, phase) {
  try {
    const res = await apiRequest(`/api/signals/${signalId}/override`, {
      method: 'POST',
      body: JSON.stringify({ phase })
    });
    if (res && res.status === 'ok') {
      showToast(`Signal overridden to ${phase}`, 'success');
      loadSignals();
    }
  } catch (err) {
    console.error(err);
  }
}

async function resetSignal(signalId) {
  try {
    const res = await apiRequest(`/api/signals/${signalId}/reset`, { method: 'POST' });
    if (res && res.status === 'ok') {
      showToast('Signal restored to automatic cycle.', 'info');
      loadSignals();
    }
  } catch (err) {
    console.error(err);
  }
}

async function toggleMasterCorridor() {
  corridorActive = !corridorActive;
  try {
    const res = await apiRequest('/api/signals/corridor-override', {
      method: 'POST',
      body: JSON.stringify({
        activate: corridorActive,
        reason: 'TMC_OPERATOR_MANUAL_WAVE'
      })
    });
    if (res && res.status === 'ok') {
      updateCorridorButtonState();
      loadSignals();
    }
  } catch (err) {
    console.error(err);
  }
}

function updateCorridorButtonState() {
  const btn = document.getElementById('btn-master-corridor');
  const txt = document.getElementById('master-corridor-status');
  if (corridorActive) {
    btn.style.background = '#10b981';
    btn.innerText = 'DISENGAGE GREEN WAVE';
    txt.innerHTML = 'STATUS: <strong style="color:#10b981;">ALL CORRIDORS GREEN</strong>';
  } else {
    btn.style.background = '#2563eb';
    btn.innerText = 'FORCE GREEN WAVE CORRIDOR';
    txt.innerHTML = 'STATUS: <strong>NORMAL AUTO TIMING</strong>';
  }
}
