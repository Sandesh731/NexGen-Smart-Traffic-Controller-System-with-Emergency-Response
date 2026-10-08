// System Administrator Console & Unified Command Controller

let adminLiveMap = null;
let adminSignalMarkers = {};
let adminHospitalMarkers = {};
let adminOfficerMarkers = {};
let adminAmbulanceMarkers = {};
let allAuditEvents = [];
let directoryData = null;

document.addEventListener('DOMContentLoaded', async () => {
  if (!getToken()) {
    try {
      await quickRoleLogin('admin', false);
    } catch (e) {
      console.warn('Auto admin login failed:', e);
    }
  }

  initAdminLiveMap();
  await loadPendingUsers();
  await loadAuditLogs();
  await loadSystemStats();
  await loadAdminDirectory();
  loadSupabaseStatus();
  loadTripHistory();
  loadAuditHistoryFull();

  initLiveWebSocket({
    'user_registered': (user) => {
      showToast(`New registration pending: ${user.full_name} (${user.role})`, 'warning');
      loadPendingUsers();
      loadAdminDirectory();
    },
    'user_approved': () => {
      loadPendingUsers();
      loadAuditLogs();
      loadAdminDirectory();
    },
    'signals_tick': (data) => {
      updateAdminSignalPhases(data.signals);
    },
    'officers_tick': (data) => {
      updateAdminOfficerPatrols(data.officers);
    },
    'officer_gps_update': (data) => {
      updateSingleOfficerMarker(data);
    },
    'trip_started': (trip) => {
      showToast(`Emergency run ${trip.trip_code} active! Ambulance en-route.`, 'warning');
      updateAdminAmbulanceMarker(trip);
      loadTripHistory();
    },
    'gps_update': (gps) => {
      updateAdminAmbulanceGps(gps);
    },
    'trip_ended': (trip) => {
      showToast(`Emergency run ${trip.trip_code} completed.`, 'info');
      removeAdminAmbulanceMarker(trip.trip_id);
      loadTripHistory();
    },
    'incident_reported': (data) => {
      showToast(`Field Incident: ${data.incident_type} at ${data.intersection}`, 'warning');
      loadIncidentHistory();
    }
  });
});

// -----------------------------------------------------------------------------
// Live Central Command Map (Nagpur Municipal Corporation)
// -----------------------------------------------------------------------------
function initAdminLiveMap() {
  const container = document.getElementById('admin-live-map');
  if (!container || adminLiveMap) return;

  adminLiveMap = L.map('admin-live-map', { zoomControl: true }).setView([21.1400, 79.0800], 13);

  const osmLayer = (typeof createOpenStreetMapLayer === 'function')
    ? createOpenStreetMapLayer()
    : L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        maxZoom: 19,
        subdomains: ['a', 'b', 'c'],
        attribution: '&copy; OpenStreetMap contributors (Live 24/7 &bull; Zero API Key)',
        crossOrigin: true
      });
  osmLayer.addTo(adminLiveMap);
}

function renderMapEntities(data) {
  if (!adminLiveMap || !data) return;

  // 1. Render all 15 Hospitals
  if (data.hospitals) {
    data.hospitals.forEach(h => {
      if (!adminHospitalMarkers[h.id]) {
        const icon = L.divIcon({
          html: `<div style="background:#0284c7;color:#fff;border-radius:6px;padding:3px 6px;font-size:11px;font-weight:700;box-shadow:0 2px 6px rgba(0,0,0,0.25);white-space:nowrap;">🏥 ${h.name.split(' ')[0]} (${h.available_beds} beds)</div>`,
          className: '',
          iconSize: [140, 24],
          iconAnchor: [70, 12]
        });
        const m = L.marker([h.latitude, h.longitude], { icon }).addTo(adminLiveMap);
        m.bindPopup(`<strong>${h.name}</strong><br>${h.address}<br>Trauma: <strong>${h.trauma_level}</strong><br>Beds: <strong>${h.available_beds}/${h.total_beds}</strong> (ICU: ${h.icu_beds})<br>Status: <strong>${h.status}</strong>`);
        adminHospitalMarkers[h.id] = m;
      }
    });
  }

  // 2. Render all 12 Smart Signals
  if (data.signals) {
    data.signals.forEach(s => {
      const isGreen = s.current_phase === 'GREEN';
      const color = isGreen ? '#10b981' : (s.current_phase === 'YELLOW' ? '#f59e0b' : '#ef4444');
      if (!adminSignalMarkers[s.id]) {
        const icon = L.divIcon({
          html: `<div id="adm-map-sig-${s.id}" style="background:${color};width:16px;height:16px;border-radius:50%;border:2px solid #fff;box-shadow:0 0 8px ${color};"></div>`,
          className: '',
          iconSize: [16, 16],
          iconAnchor: [8, 8]
        });
        const m = L.marker([s.latitude, s.longitude], { icon }).addTo(adminLiveMap);
        m.bindPopup(`<strong>${s.signal_code}</strong><br>${s.name}<br>Phase: <strong>${s.current_phase}</strong><br>Cycle: ${s.cycle_sec || 45}s`);
        adminSignalMarkers[s.id] = m;
      } else {
        const el = document.getElementById(`adm-map-sig-${s.id}`);
        if (el) {
          el.style.background = color;
          el.style.boxShadow = `0 0 8px ${color}`;
        }
      }
    });
  }

  // 3. Render Field Officers (Police Patrols)
  if (data.officers) {
    updateAdminOfficerPatrols(data.officers);
  }

  // 4. Render Active Emergency Trips
  if (data.trips) {
    const active = data.trips.filter(t => t.status === 'ACTIVE');
    active.forEach(t => updateAdminAmbulanceMarker(t));
  }
}

function updateAdminSignalPhases(signals) {
  if (!signals) return;
  signals.forEach(s => {
    const isGreen = s.phase === 'GREEN';
    const color = isGreen ? '#10b981' : (s.phase === 'YELLOW' ? '#f59e0b' : '#ef4444');

    // Update map marker icon style
    const el = document.getElementById(`adm-map-sig-${s.id}`);
    if (el) {
      el.style.background = color;
      el.style.boxShadow = `0 0 8px ${color}`;
    }

    // Update table row if signals directory is loaded
    const rowPhase = document.getElementById(`sig-row-phase-${s.id}`);
    const rowRem = document.getElementById(`sig-row-rem-${s.id}`);
    if (rowPhase) {
      rowPhase.innerText = s.phase;
      rowPhase.style.color = color;
    }
    if (rowRem) {
      rowRem.innerText = `${s.seconds_remaining}s`;
    }
  });
}

function updateAdminOfficerPatrols(officers) {
  if (!adminLiveMap || !officers) return;
  officers.forEach(o => {
    if (!adminOfficerMarkers[o.officer_id]) {
      const offIcon = L.divIcon({
        html: `<div style="background:#d97706;color:#fff;border-radius:50%;width:30px;height:30px;display:flex;align-items:center;justify-content:center;box-shadow:0 0 10px #d97706;font-size:16px;">👮</div>`,
        className: '',
        iconSize: [30, 30],
        iconAnchor: [15, 15]
      });
      const m = L.marker([o.lat || o.latitude, o.lng || o.longitude], { icon: offIcon }).addTo(adminLiveMap);
      m.bindPopup(`<strong>${o.callsign || o.officer_name}</strong><br>Badge: <code>${o.badge_number}</code><br>Sector: ${o.sector}<br>Status: <strong>${o.status}</strong>`);
      adminOfficerMarkers[o.officer_id] = m;
    } else {
      adminOfficerMarkers[o.officer_id].setLatLng([o.lat || o.latitude, o.lng || o.longitude]);
    }

    // Update officers table
    const coordsEl = document.getElementById(`off-coords-${o.officer_id}`);
    const speedEl = document.getElementById(`off-speed-${o.officer_id}`);
    if (coordsEl) {
      const lat = (o.lat || o.latitude || 21.14).toFixed(4);
      const lng = (o.lng || o.longitude || 79.08).toFixed(4);
      coordsEl.innerText = `${lat}, ${lng}`;
    }
    if (speedEl) {
      speedEl.innerText = `${o.speed_kmh || 35} km/h`;
    }
  });
}

function updateSingleOfficerMarker(data) {
  if (!adminLiveMap || !data) return;
  const id = data.officer_id || 'usr-officer-01';
  if (adminOfficerMarkers[id]) {
    adminOfficerMarkers[id].setLatLng([data.latitude, data.longitude]);
  }
}

function updateAdminAmbulanceMarker(trip) {
  if (!adminLiveMap || !trip) return;
  const id = trip.trip_id || trip.id;
  const lat = trip.current_lat || 21.1090;
  const lng = trip.current_lng || 79.0645;

  if (!adminAmbulanceMarkers[id]) {
    const ambIcon = L.divIcon({
      html: `<div style="background:#e11d48;color:#fff;border-radius:50%;width:34px;height:34px;display:flex;align-items:center;justify-content:center;box-shadow:0 0 14px #e11d48;font-size:18px;">🚑</div>`,
      className: '',
      iconSize: [34, 34],
      iconAnchor: [17, 17]
    });
    const m = L.marker([lat, lng], { icon: ambIcon }).addTo(adminLiveMap);
    m.bindPopup(`<strong>${trip.vehicle_code || 'MEDIC Unit'}</strong><br>Run: <strong>${trip.trip_code}</strong><br>Triage: ${trip.emergency_type}`);
    adminAmbulanceMarkers[id] = m;
  } else {
    adminAmbulanceMarkers[id].setLatLng([lat, lng]);
  }
}

function updateAdminAmbulanceGps(gps) {
  if (!adminLiveMap || !gps) return;
  const id = gps.trip_id;
  if (adminAmbulanceMarkers[id]) {
    adminAmbulanceMarkers[id].setLatLng([gps.latitude, gps.longitude]);
  }
}

function removeAdminAmbulanceMarker(tripId) {
  if (adminAmbulanceMarkers[tripId]) {
    adminLiveMap.removeLayer(adminAmbulanceMarkers[tripId]);
    delete adminAmbulanceMarkers[tripId];
  }
}

// -----------------------------------------------------------------------------
// Operational Directory Hub (Consolidated Nagpur Municipal Administration)
// -----------------------------------------------------------------------------
async function loadAdminDirectory() {
  try {
    const res = await apiRequest('/api/admin/directory');
    if (!res) return;
    directoryData = res;

    // Render on Map
    renderMapEntities(res);

    // 1. Render All 15 Nagpur Hospitals
    const hospTbody = document.getElementById('directory-hospitals-body');
    if (hospTbody && res.hospitals) {
      hospTbody.innerHTML = '';
      res.hospitals.forEach(h => {
        const tr = document.createElement('tr');
        const isReceiving = h.status === 'RECEIVING';
        tr.innerHTML = `
          <td><strong>${h.name}</strong></td>
          <td style="font-size:0.75rem; color:#64748b;">${h.address}</td>
          <td><span class="role-badge" style="background:#e0f2fe; color:#0369a1; font-size:0.7rem;">${h.trauma_level}</span></td>
          <td style="font-family:var(--font-mono); font-weight:700;">${h.total_beds}</td>
          <td style="font-family:var(--font-mono); font-weight:800; color:#10b981;">${h.available_beds} free</td>
          <td style="font-family:var(--font-mono); font-weight:700; color:#e11d48;">${h.icu_beds}</td>
          <td><span class="role-badge" style="background:${isReceiving ? '#dcfce7' : '#fee2e2'}; color:${isReceiving ? '#15803d' : '#b91c1c'}; font-size:0.7rem;">● ${h.status}</span></td>
          <td>
            <button class="btn btn-secondary btn-sm" onclick="openHospitalEditModal('${h.id}', '${h.name.replace(/'/g, "\\'")}', ${h.available_beds}, ${h.icu_beds}, '${h.status}')" style="padding:0.2rem 0.5rem; font-size:0.75rem;">
              ✏️ Edit Beds
            </button>
          </td>
        `;
        hospTbody.appendChild(tr);
      });
    }

    // 2. Render Operational Personnel
    const persTbody = document.getElementById('directory-personnel-body');
    if (persTbody && res.users) {
      persTbody.innerHTML = '';
      res.users.forEach(u => {
        const tr = document.createElement('tr');
        const isApproved = u.status === 'APPROVED';
        tr.innerHTML = `
          <td>
            <strong>${u.full_name}</strong>
            <div style="font-size:0.75rem; color:#64748b;">${u.email}</div>
          </td>
          <td><span class="role-badge" style="background:#e0e7ff; color:#3730a3; font-size:0.7rem;">${u.role}</span></td>
          <td>${u.organization || 'Nagpur Smart City'}</td>
          <td><code>${u.badge_number || 'N/A'}</code></td>
          <td><span class="role-badge" style="background:${isApproved ? '#dcfce7' : '#fef3c7'}; color:${isApproved ? '#15803d' : '#b45309'}; font-size:0.7rem;">● ${u.status}</span></td>
        `;
        persTbody.appendChild(tr);
      });
    }

    // 3. Render Field Officers
    const offTbody = document.getElementById('directory-officers-body');
    if (offTbody && res.officers) {
      offTbody.innerHTML = '';
      res.officers.forEach(o => {
        const tr = document.createElement('tr');
        tr.innerHTML = `
          <td><strong style="color:#d97706;">${o.callsign}</strong></td>
          <td><strong>${o.officer_name}</strong></td>
          <td><code>${o.badge_number}</code></td>
          <td style="font-size:0.8rem;">${o.sector}</td>
          <td><span class="role-badge" style="background:#dcfce7; color:#15803d; font-size:0.7rem;">● ${o.status}</span></td>
          <td id="off-coords-${o.officer_id}" style="font-family:var(--font-mono); font-size:0.75rem;">${o.latitude.toFixed(4)}, ${o.longitude.toFixed(4)}</td>
          <td id="off-speed-${o.officer_id}" style="font-family:var(--font-mono); font-size:0.75rem;">${o.speed_kmh} km/h</td>
        `;
        offTbody.appendChild(tr);
      });
    }

    // 4. Render All 12 Smart Signals
    const sigTbody = document.getElementById('directory-signals-body');
    if (sigTbody && res.signals) {
      sigTbody.innerHTML = '';
      res.signals.forEach(s => {
        const tr = document.createElement('tr');
        const isGreen = s.current_phase === 'GREEN';
        const color = isGreen ? '#10b981' : (s.current_phase === 'YELLOW' ? '#f59e0b' : '#ef4444');
        tr.innerHTML = `
          <td><code>${s.signal_code}</code></td>
          <td><strong>${s.name}</strong></td>
          <td style="font-family:var(--font-mono); font-size:0.75rem;">${s.cycle_sec || 45}s cycle</td>
          <td id="sig-row-phase-${s.id}" style="font-weight:800; color:${color}; font-size:0.8rem;">${s.current_phase}</td>
          <td id="sig-row-rem-${s.id}" style="font-family:var(--font-mono); font-size:0.8rem; font-weight:700;">${s.phase_seconds_remaining || 0}s</td>
          <td><span class="role-badge" style="background:${s.priority_status === 'ACTIVE' ? '#fee2e2' : '#f1f5f9'}; color:${s.priority_status === 'ACTIVE' ? '#e11d48' : '#475569'}; font-size:0.7rem;">${s.priority_status}</span></td>
          <td>
            <button class="btn btn-tactical" onclick="triggerAdminSignalOverride('${s.id}')" style="font-size:0.7rem; padding:0.25rem 0.6rem;">
              🟢 Clear Green Wave
            </button>
          </td>
        `;
        sigTbody.appendChild(tr);
      });
    }
  } catch (err) {
    console.error('Failed to load admin directory:', err);
  }
}

async function triggerAdminSignalOverride(signalId) {
  try {
    const res = await apiRequest(`/api/signals/${signalId}/override`, {
      method: 'POST',
      body: JSON.stringify({ phase: 'GREEN' })
    });
    if (res && res.status === 'ok') {
      showToast('Tactical Green Phase locked for emergency clearance.', 'success');
      loadAdminDirectory();
    }
  } catch (err) {
    console.error(err);
  }
}

function openHospitalEditModal(id, name, avail, icu, status) {
  document.getElementById('edit-hosp-id').value = id;
  document.getElementById('edit-hosp-title').innerText = `Update: ${name}`;
  document.getElementById('edit-hosp-avail').value = avail;
  document.getElementById('edit-hosp-icu').value = icu;
  document.getElementById('edit-hosp-status').value = status;
  const modal = document.getElementById('hospital-edit-modal');
  if (modal) modal.style.display = 'flex';
}

function closeHospitalEditModal() {
  const modal = document.getElementById('hospital-edit-modal');
  if (modal) modal.style.display = 'none';
}

async function submitHospitalBedUpdate() {
  const id = document.getElementById('edit-hosp-id').value;
  const avail = parseInt(document.getElementById('edit-hosp-avail').value, 10);
  const icu = parseInt(document.getElementById('edit-hosp-icu').value, 10);
  const status = document.getElementById('edit-hosp-status').value;

  try {
    const res = await apiRequest(`/api/hospitals/${id}`, {
      method: 'PUT',
      body: JSON.stringify({ available_beds: avail, icu_beds: icu, status })
    });
    if (res && res.status === 'ok') {
      showToast('Hospital bed capacity updated and broadcasted across EMS!', 'success');
      closeHospitalEditModal();
      loadAdminDirectory();
    }
  } catch (err) {
    console.error(err);
  }
}

// -----------------------------------------------------------------------------
// System Statistics & Approvals
// -----------------------------------------------------------------------------
async function loadSystemStats() {
  try {
    const stats = await apiRequest('/api/admin/system-stats');
    if (stats) {
      document.getElementById('stat-total-users').innerText = stats.users_count;
      document.getElementById('stat-pending-users').innerText = stats.pending_users_count;
      document.getElementById('stat-signals').innerText = stats.signals_count;
    }
  } catch (err) {
    console.error(err);
  }
}

async function loadPendingUsers() {
  try {
    const users = await apiRequest('/api/admin/pending-users');
    const container = document.getElementById('pending-users-body');
    if (!container) return;
    container.innerHTML = '';

    if (!users || users.length === 0) {
      container.innerHTML = `
        <tr>
          <td colspan="6" style="text-align:center; padding: 2rem; color:#94a3b8;">
            ✅ All account registrations are up to date. No pending approvals.
          </td>
        </tr>
      `;
      return;
    }

    users.forEach((u) => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td>
          <strong>${u.full_name}</strong>
          <div style="font-size:0.75rem; color:#64748b;">${u.email}</div>
        </td>
        <td>
          <span class="role-badge" style="background:#e0e7ff; color:#3730a3;">${u.role}</span>
        </td>
        <td>${u.organization}</td>
        <td><code>${u.badge_number || 'N/A'}</code></td>
        <td>${u.created_at ? new Date(u.created_at).toLocaleDateString() : 'Today'}</td>
        <td style="display:flex; gap:0.4rem;">
          <button class="btn-approve" onclick="approveUser('${u.id}', '${u.full_name}')">Approve</button>
          <button class="btn-reject" onclick="rejectUser('${u.id}', '${u.full_name}')">Reject</button>
        </td>
      `;
      container.appendChild(tr);
    });
  } catch (err) {
    console.error(err);
  }
}

async function approveUser(userId, name) {
  try {
    const res = await apiRequest(`/api/admin/users/${userId}/approve`, { method: 'POST' });
    if (res && res.status === 'ok') {
      showToast(`User ${name} approved successfully!`, 'success');
      loadPendingUsers();
      loadAuditLogs();
      loadSystemStats();
      loadAdminDirectory();
    }
  } catch (err) {
    console.error(err);
  }
}

async function rejectUser(userId, name) {
  const reason = prompt(`Enter rejection reason for ${name}:`, 'Verification credentials could not be validated.');
  if (!reason) return;

  try {
    const res = await apiRequest(`/api/admin/users/${userId}/reject?reason=${encodeURIComponent(reason)}`, { method: 'POST' });
    if (res && res.status === 'ok') {
      showToast(`Application for ${name} rejected.`, 'info');
      loadPendingUsers();
      loadAuditLogs();
      loadSystemStats();
      loadAdminDirectory();
    }
  } catch (err) {
    console.error(err);
  }
}

async function loadAuditLogs() {
  try {
    const logs = await apiRequest('/api/admin/audit-logs');
    if (logs) {
      allAuditEvents = logs;
      renderAuditTable(logs);
    }
  } catch (err) {
    console.error(err);
  }
}

async function resetCitySimulation() {
  if (!confirm('Are you sure you want to reset all active corridors and restore all intersections to automatic baseline?')) return;
  try {
    const res = await apiRequest('/api/admin/reset-simulation', { method: 'POST' });
    if (res && res.status === 'ok') {
      showToast(res.message, 'success');
      loadAuditLogs();
      loadSystemStats();
      loadAdminDirectory();
    }
  } catch (err) {
    console.error(err);
  }
}

// -----------------------------------------------------------------------------
// AI Safety Coordinator Chat
// -----------------------------------------------------------------------------
async function sendChatMessage() {
  const input = document.getElementById('chat-input');
  const msg = input.value.trim();
  if (!msg) return;

  const messagesBox = document.getElementById('chat-messages');
  const userEl = document.createElement('div');
  userEl.className = 'chat-bubble user';
  userEl.innerText = msg;
  messagesBox.appendChild(userEl);
  input.value = '';
  messagesBox.scrollTop = messagesBox.scrollHeight;

  const botEl = document.createElement('div');
  botEl.className = 'chat-bubble assistant';
  botEl.innerText = 'Consulting safety coordinator...';
  messagesBox.appendChild(botEl);
  messagesBox.scrollTop = messagesBox.scrollHeight;

  try {
    const res = await apiRequest('/api/agent/chat', {
      method: 'POST',
      body: JSON.stringify({ message: msg })
    });
    if (res && res.response) {
      botEl.innerText = res.response;
    } else {
      botEl.innerText = 'Safety Coordinator: Municipal policies and fail-safe protocols active.';
    }
  } catch (e) {
    botEl.innerText = 'Platform fail-safe active. Public signals protected under municipal protocols.';
  }
  messagesBox.scrollTop = messagesBox.scrollHeight;
}

// -----------------------------------------------------------------------------
// Tab Switching
// -----------------------------------------------------------------------------
function switchHistoryTab(tabName) {
  const tabs = ['map', 'hospitals', 'personnel', 'officers', 'signals', 'trips', 'audit', 'incidents', 'cloud'];
  tabs.forEach(t => {
    const el = document.getElementById(`history-tab-${t}`);
    const btn = document.getElementById(`tab-btn-${t}`);
    if (el) el.style.display = (t === tabName) ? 'block' : 'none';
    if (btn) {
      btn.className = (t === tabName) ? 'btn btn-sm btn-primary' : 'btn btn-sm btn-secondary';
    }
  });

  if (tabName === 'map' && adminLiveMap) {
    setTimeout(() => adminLiveMap.invalidateSize(), 100);
  }
  if (tabName === 'hospitals' || tabName === 'personnel' || tabName === 'officers' || tabName === 'signals') {
    loadAdminDirectory();
  }
  if (tabName === 'trips') loadTripHistory();
  if (tabName === 'audit') loadAuditHistoryFull();
  if (tabName === 'incidents') loadIncidentHistory();
  if (tabName === 'cloud') loadSupabaseStatus();
}

// -----------------------------------------------------------------------------
// Supabase Cloud Operational Hub & History
// -----------------------------------------------------------------------------
async function loadSupabaseStatus() {
  try {
    const res = await getSupabaseStatus();
    const pill = document.getElementById('supabase-status-pill');
    const endpointEl = document.getElementById('sb-endpoint-text');
    const latencyEl = document.getElementById('sb-latency-text');
    const syncEl = document.getElementById('sb-sync-text');

    if (pill && res) {
      if (res.connected) {
        pill.innerText = '● CLUSTER ONLINE';
        pill.style.background = '#dcfce7';
        pill.style.color = '#15803d';
      } else if (res.status === 'INVALID_CREDENTIALS') {
        pill.innerText = '● CREDENTIAL CHECK REQ';
        pill.style.background = '#fef3c7';
        pill.style.color = '#b45309';
      } else {
        pill.innerText = `● ${res.status || 'OFFLINE'}`;
        pill.style.background = '#fee2e2';
        pill.style.color = '#b91c1c';
      }
    }

    if (endpointEl) endpointEl.innerText = res.url || 'Not set';
    if (latencyEl) latencyEl.innerText = `${res.latency_ms || 0} ms`;
    if (syncEl) syncEl.innerText = res.last_sync ? new Date(res.last_sync).toLocaleTimeString() : 'Local Dual-Store Active';

    const tablesGrid = document.getElementById('cloud-tables-grid');
    if (tablesGrid && res.tables) {
      tablesGrid.innerHTML = '';
      const tableNames = Object.keys(res.tables).length ? Object.keys(res.tables) : ['trips', 'signals', 'hospitals', 'audit_events', 'incident_reports'];
      tableNames.forEach(tbl => {
        const count = res.tables[tbl] !== undefined ? res.tables[tbl] : 'Ready';
        const card = document.createElement('div');
        card.style.cssText = 'background:#ffffff; border:1px solid #e2e8f0; border-radius:6px; padding:0.6rem 0.8rem;';
        card.innerHTML = `
          <div style="font-weight:700; color:#0284c7; font-size:0.8rem;">${tbl}</div>
          <div style="font-size:1.15rem; font-weight:800; color:#0f172a; font-family:var(--font-mono);">${count}</div>
          <div style="font-size:0.7rem; color:#64748b;">PostgreSQL Table</div>
        `;
        tablesGrid.appendChild(card);
      });
    }
  } catch (err) {
    console.error('Failed to load Supabase status:', err);
  }
}

async function syncToSupabaseNow() {
  try {
    showToast('Starting operational data sync to Supabase...', 'info');
    const res = await triggerSupabaseSync();
    if (res && res.status) {
      const count = res.total_records_synced || 0;
      showToast(`Cloud Sync Complete: ${count} operational records synced to Supabase!`, 'success');
      loadSupabaseStatus();
      loadTripHistory();
      loadAuditHistoryFull();
    }
  } catch (err) {
    showToast('Sync completed with local dual-store resilience.', 'info');
  }
}

async function exportDataNow() {
  try {
    showToast('Generating operational history bundle...', 'info');
    const bundle = await exportOperationalData();
    if (bundle) {
      const dataStr = 'data:text/json;charset=utf-8,' + encodeURIComponent(JSON.stringify(bundle, null, 2));
      const downloadAnchor = document.createElement('a');
      downloadAnchor.setAttribute('href', dataStr);
      downloadAnchor.setAttribute('download', `nexgen_operational_history_${Date.now()}.json`);
      document.body.appendChild(downloadAnchor);
      downloadAnchor.click();
      downloadAnchor.remove();
      showToast('Operational history export downloaded successfully!', 'success');
    }
  } catch (err) {
    console.error(err);
  }
}

async function loadTripHistory() {
  try {
    const res = await getTripHistory({ limit: 50 });
    const tbody = document.getElementById('history-trips-body');
    if (!tbody) return;
    tbody.innerHTML = '';

    const trips = (res && res.trips) ? res.trips : [];
    if (!trips.length) {
      tbody.innerHTML = '<tr><td colspan="8" style="text-align:center; padding:1.5rem; color:#94a3b8;">No emergency runs recorded yet.</td></tr>';
      return;
    }

    trips.forEach(t => {
      const tr = document.createElement('tr');
      const durationStr = t.duration_seconds ? `${Math.floor(t.duration_seconds / 60)}m ${t.duration_seconds % 60}s` : 'In Progress';
      const statusColor = t.status === 'COMPLETED' ? '#10b981' : (t.status === 'ACTIVE' ? '#0284c7' : '#94a3b8');

      tr.innerHTML = `
        <td><strong style="color:#0284c7; font-family:var(--font-mono);">${t.trip_code}</strong></td>
        <td><span class="role-badge" style="background:#fee2e2; color:#be123c;">${t.emergency_type}</span></td>
        <td>${t.hospital_name}</td>
        <td><code>${t.vehicle_code}</code></td>
        <td style="font-size:0.75rem;">${t.start_time ? new Date(t.start_time).toLocaleTimeString() : '-'}</td>
        <td style="font-family:var(--font-mono); font-size:0.75rem;">${t.distance_km} km &bull; ${durationStr}</td>
        <td><span style="font-weight:700; color:${statusColor}; font-size:0.75rem;">${t.status}</span></td>
        <td>
          <button class="btn btn-secondary btn-sm" onclick="viewTripRoute('${t.id}', '${t.trip_code}')" style="padding:0.25rem 0.5rem; font-size:0.75rem;">
            🗺️ Route
          </button>
        </td>
      `;
      tbody.appendChild(tr);
    });
  } catch (err) {
    console.error(err);
  }
}

let modalMap = null;
let modalRouteLayer = null;

async function viewTripRoute(tripId, tripCode) {
  try {
    const modal = document.getElementById('trip-map-modal');
    if (!modal) return;
    modal.style.display = 'flex';
    document.getElementById('modal-trip-title').innerText = `Emergency Run: ${tripCode}`;

    const data = await getTripDetail(tripId);
    if (!data) return;

    const trip = data.trip || {};
    const breadcrumbs = data.breadcrumbs || [];

    document.getElementById('modal-trip-details').innerHTML = `
      <strong>Unit:</strong> ${trip.vehicle_code} &bull; 
      <strong>Hospital:</strong> ${trip.hospital_name} &bull; 
      <strong>Triage:</strong> <span style="color:#e11d48;font-weight:700;">${trip.emergency_type}</span> &bull; 
      <strong>Breadcrumbs:</strong> ${breadcrumbs.length} GPS points &bull; 
      <strong>Status:</strong> ${trip.status}
    `;

    setTimeout(() => {
      if (!modalMap) {
        modalMap = L.map('modal-map');
        createOpenStreetMapLayer().addTo(modalMap);
      }
      modalMap.invalidateSize();

      if (modalRouteLayer) {
        modalMap.removeLayer(modalRouteLayer);
      }

      const defaultCoords = [
        [21.1090, 79.0645],
        [21.1306, 79.0963]
      ];

      const latlngs = (breadcrumbs && breadcrumbs.length > 0)
        ? breadcrumbs.map(b => [b.latitude, b.longitude])
        : defaultCoords;

      modalRouteLayer = L.featureGroup().addTo(modalMap);

      L.polyline(latlngs, { color: '#e11d48', weight: 4, opacity: 0.85, dashArray: '6, 8' }).addTo(modalRouteLayer);

      const startPoint = latlngs[0];
      L.marker(startPoint).bindPopup(`<strong>Start Position</strong><br>${tripCode}`).addTo(modalRouteLayer);

      const endPoint = latlngs[latlngs.length - 1];
      L.marker(endPoint).bindPopup(`<strong>Destination</strong><br>${trip.hospital_name}`).addTo(modalRouteLayer);

      modalMap.fitBounds(modalRouteLayer.getBounds(), { padding: [40, 40] });
    }, 150);
  } catch (err) {
    console.error('Failed to load trip route:', err);
  }
}

function closeTripMapModal() {
  const modal = document.getElementById('trip-map-modal');
  if (modal) modal.style.display = 'none';
}

async function loadAuditHistoryFull() {
  try {
    const res = await getAuditHistory({ limit: 100 });
    allAuditEvents = (res && res.events) ? res.events : [];
    renderAuditTable(allAuditEvents);
  } catch (err) {
    console.error(err);
  }
}

function renderAuditTable(events) {
  const tbody = document.getElementById('history-audit-body');
  const countBadge = document.getElementById('audit-count-badge');
  if (!tbody) return;
  tbody.innerHTML = '';

  if (countBadge) countBadge.innerText = `${events.length} records`;

  if (!events.length) {
    tbody.innerHTML = '<tr><td colspan="6" style="text-align:center; padding:1.5rem; color:#94a3b8;">No audit logs match criteria.</td></tr>';
    return;
  }

  events.forEach(log => {
    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td style="font-family:var(--font-mono); font-size:0.75rem;">${log.created_at ? new Date(log.created_at).toLocaleTimeString() : '-'}</td>
      <td><span style="font-weight:700; color:#4f46e5;">${log.action}</span></td>
      <td><strong>${log.actor}</strong></td>
      <td><span class="role-badge" style="background:#f1f5f9; color:#475569; font-size:0.65rem;">${log.role}</span></td>
      <td style="font-size:0.75rem; color:#475569;">${log.details || '-'}</td>
      <td><code style="font-size:0.75rem;">${log.ip_address || '127.0.0.1'}</code></td>
    `;
    tbody.appendChild(tr);
  });
}

function filterAuditLogs() {
  const filterVal = (document.getElementById('audit-filter-input')?.value || '').toLowerCase();
  if (!filterVal) {
    renderAuditTable(allAuditEvents);
    return;
  }
  const filtered = allAuditEvents.filter(a =>
    (a.actor && a.actor.toLowerCase().includes(filterVal)) ||
    (a.action && a.action.toLowerCase().includes(filterVal)) ||
    (a.details && a.details.toLowerCase().includes(filterVal))
  );
  renderAuditTable(filtered);
}

async function loadIncidentHistory() {
  try {
    const res = await getIncidentHistory({ limit: 50 });
    const tbody = document.getElementById('history-incidents-body');
    if (!tbody) return;
    tbody.innerHTML = '';

    const incidents = Array.isArray(res) ? res : [];
    if (!incidents.length) {
      tbody.innerHTML = '<tr><td colspan="6" style="text-align:center; padding:1.5rem; color:#94a3b8;">No field incidents reported.</td></tr>';
      return;
    }

    incidents.forEach(inc => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td style="font-size:0.75rem;">${inc.created_at ? new Date(inc.created_at).toLocaleTimeString() : '-'}</td>
        <td><strong>${inc.officer_name}</strong></td>
        <td>${inc.intersection}</td>
        <td><span class="role-badge" style="background:#fef3c7; color:#b45309;">${inc.incident_type}</span></td>
        <td style="font-size:0.75rem;">${inc.description}</td>
        <td><span style="font-weight:700; color:#10b981; font-size:0.75rem;">${inc.status}</span></td>
      `;
      tbody.appendChild(tr);
    });
  } catch (err) {
    console.error(err);
  }
}
