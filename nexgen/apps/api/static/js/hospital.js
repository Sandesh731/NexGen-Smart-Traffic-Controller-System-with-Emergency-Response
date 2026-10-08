// Hospital Emergency Triage Controller

let incomingAmbulances = [];
let bedsData = null;

document.addEventListener('DOMContentLoaded', async () => {
  if (!getToken()) {
    try {
      await quickRoleLogin('hospital', false);
    } catch (e) {
      console.warn('Auto hospital login failed:', e);
    }
  }
  await loadBeds();
  await loadIncoming();

  // Listen to WebSocket events
  initLiveWebSocket({
    'trip_started': (data) => {
      showToast(`🚨 INCOMING AMBULANCE ALERT: ${data.vehicle_code} (${data.emergency_type})`, 'warning');
      loadIncoming();
      playChime();
    },
    'gps_update': (data) => {
      updateAmbulanceEta(data);
    },
    'trip_ended': (data) => {
      showToast(`Unit ${data.trip_code} has safely arrived at ER Bay!`, 'success');
      loadIncoming();
    },
    'hospital_acknowledged': (data) => {
      const btn = document.getElementById(`btn-ack-${data.trip_id}`);
      if (btn) {
        btn.classList.add('acknowledged');
        btn.innerHTML = '✅ Trauma Team Deployed';
      }
    }
  });

  // Auto-refresh incoming every 10s as backup
  setInterval(loadIncoming, 10000);
});

async function loadBeds() {
  try {
    const beds = await apiRequest('/api/hospital/beds');
    if (beds && beds.length > 0) {
      bedsData = beds[0];
      document.getElementById('avail-beds-num').innerText = bedsData.available_beds;
      document.getElementById('total-beds-num').innerText = bedsData.total_beds;
      document.getElementById('icu-beds-num').innerText = bedsData.icu_beds;
    }
  } catch (err) {
    console.error(err);
  }
}

async function loadIncoming() {
  try {
    const list = await apiRequest('/api/hospital/incoming');
    incomingAmbulances = list || [];
    renderIncomingBoard();
  } catch (err) {
    console.error(err);
  }
}

function renderIncomingBoard() {
  const container = document.getElementById('incoming-list-body');
  const alertBanner = document.getElementById('top-alert-banner');
  if (!container) return;

  if (incomingAmbulances.length === 0) {
    container.innerHTML = `
      <tr>
        <td colspan="6" style="text-align:center; padding: 2.5rem; color:#94a3b8;">
          <div style="font-size:2rem; margin-bottom:0.5rem;">🏥</div>
          <strong>No Active Inbound Emergency Runs</strong>
          <div style="font-size:0.8rem; margin-top:0.25rem;">Monitoring emergency dispatch channels...</div>
        </td>
      </tr>
    `;
    if (alertBanner) alertBanner.style.display = 'none';
    return;
  }

  // Top alert banner for the closest ambulance
  const closest = incomingAmbulances[0];
  if (alertBanner && closest) {
    alertBanner.style.display = 'flex';
    document.getElementById('alert-unit-code').innerText = closest.vehicle_code;
    document.getElementById('alert-triage-type').innerText = closest.emergency_type;
    document.getElementById('alert-eta').innerText = Math.round(closest.eta_seconds / 60) + ' min';
    document.getElementById('alert-dist').innerText = closest.distance_km + ' km';
  }

  container.innerHTML = '';
  incomingAmbulances.forEach((amb) => {
    const tr = document.createElement('tr');
    const isRed = amb.triage_color === 'RED';
    tr.innerHTML = `
      <td>
        <strong>${amb.vehicle_code}</strong>
        <div style="font-size:0.75rem; color:#64748b;">${amb.trip_code}</div>
      </td>
      <td>
        <span class="badge-triage ${isRed ? 'badge-code-red' : 'badge-code-yellow'}">
          ${amb.emergency_type}
        </span>
      </td>
      <td>
        <strong id="eta-cell-${amb.trip_id}" style="font-family:var(--font-mono); color:#0284c7; font-size:1.1rem;">
          ${Math.round(amb.eta_seconds / 60)} min
        </strong>
      </td>
      <td>
        <span id="dist-cell-${amb.trip_id}">${amb.distance_km} km</span>
      </td>
      <td>
        <span style="font-weight:600; color:#10b981;">TRAUMA BAY 1</span>
      </td>
      <td>
        <button id="btn-ack-${amb.trip_id}" class="btn-trauma-ready" onclick="acknowledgeTrip('${amb.trip_id}')">
          👨‍⚕️ Mobilize Trauma Team
        </button>
      </td>
    `;
    container.appendChild(tr);
  });
}

function updateAmbulanceEta(gps) {
  const etaCell = document.getElementById(`eta-cell-${gps.trip_id}`);
  const distCell = document.getElementById(`dist-cell-${gps.trip_id}`);
  if (etaCell) {
    etaCell.innerText = Math.round(gps.eta_seconds / 60) + ' min';
  }
  if (distCell) {
    distCell.innerText = gps.distance_km + ' km';
  }
  const topEta = document.getElementById('alert-eta');
  if (topEta) {
    topEta.innerText = Math.round(gps.eta_seconds / 60) + ' min';
  }
}

async function acknowledgeTrip(tripId) {
  try {
    const res = await apiRequest(`/api/hospital/acknowledge/${tripId}`, { method: 'POST' });
    if (res && res.status === 'ok') {
      showToast(res.message, 'success');
      const btn = document.getElementById(`btn-ack-${tripId}`);
      if (btn) {
        btn.classList.add('acknowledged');
        btn.innerHTML = '✅ Trauma Team Deployed';
      }
    }
  } catch (err) {
    console.error(err);
  }
}

function playChime() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.frequency.setValueAtTime(587.33, ctx.currentTime); // D5
    osc.frequency.setValueAtTime(880, ctx.currentTime + 0.15); // A5
    gain.gain.setValueAtTime(0.15, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.5);
    osc.start();
    osc.stop(ctx.currentTime + 0.5);
  } catch (e) {}
}
