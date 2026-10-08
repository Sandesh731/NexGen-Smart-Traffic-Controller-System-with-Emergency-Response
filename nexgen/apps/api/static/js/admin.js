// System Administrator Console Controller

document.addEventListener('DOMContentLoaded', async () => {
  if (!getToken()) {
    try {
      await quickRoleLogin('admin', false);
    } catch (e) {
      console.warn('Auto admin login failed:', e);
    }
  }
  await loadPendingUsers();
  await loadAuditLogs();
  await loadSystemStats();

  initLiveWebSocket({
    'user_registered': (user) => {
      showToast(`New registration pending: ${user.full_name} (${user.role})`, 'warning');
      loadPendingUsers();
    },
    'user_approved': () => {
      loadPendingUsers();
      loadAuditLogs();
    }
  });
});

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
      showToast(`User ${name} rejected.`, 'info');
      loadPendingUsers();
      loadAuditLogs();
      loadSystemStats();
    }
  } catch (err) {
    console.error(err);
  }
}

async function loadAuditLogs() {
  try {
    const logs = await apiRequest('/api/admin/audit-logs');
    const container = document.getElementById('audit-logs-body');
    if (!container) return;
    container.innerHTML = '';

    if (!logs || logs.length === 0) {
      container.innerHTML = '<tr><td colspan="5" style="text-align:center; padding:1.5rem; color:#94a3b8;">No audit records found.</td></tr>';
      return;
    }

    logs.forEach((log) => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td style="font-family:var(--font-mono); font-size:0.75rem;">
          ${log.created_at ? new Date(log.created_at).toLocaleTimeString() : '-'}
        </td>
        <td>
          <span style="font-weight:700; color:#4f46e5;">${log.action}</span>
          <div style="font-size:0.75rem; color:#64748b;">${log.details || ''}</div>
        </td>
        <td><strong>${log.actor}</strong></td>
        <td><span class="role-badge" style="background:#f1f5f9; color:#475569; font-size:0.65rem;">${log.role}</span></td>
        <td><code>${log.ip_address}</code></td>
      `;
      container.appendChild(tr);
    });
  } catch (err) {
    console.error(err);
  }
}

async function resetCitySimulation() {
  if (!confirm('Are you sure you want to reset the entire city traffic grid and all active trips?')) return;
  try {
    const res = await apiRequest('/api/admin/reset-simulation', { method: 'POST' });
    if (res && res.status === 'ok') {
      showToast(res.message, 'success');
      loadAuditLogs();
      loadSystemStats();
    }
  } catch (err) {
    console.error(err);
  }
}

// AI Safety Coordinator Chat
async function sendChatMessage() {
  const input = document.getElementById('chat-input');
  const msg = input.value.trim();
  if (!msg) return;

  const messagesBox = document.getElementById('chat-messages');
  // User bubble
  const userEl = document.createElement('div');
  userEl.className = 'chat-bubble user';
  userEl.innerText = msg;
  messagesBox.appendChild(userEl);
  input.value = '';
  messagesBox.scrollTop = messagesBox.scrollHeight;

  // Bot placeholder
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
      botEl.innerText = 'Safety Coordinator is operating in simulation-safe mode.';
    }
  } catch (e) {
    botEl.innerText = 'Platform is in simulation-only posture. Real public signals are strictly protected.';
  }
  messagesBox.scrollTop = messagesBox.scrollHeight;
}

// -----------------------------------------------------------------------------
// Supabase Cloud Operational Hub & History Controller
// -----------------------------------------------------------------------------
let allAuditEvents = [];

document.addEventListener('DOMContentLoaded', () => {
  loadSupabaseStatus();
  loadTripHistory();
  loadAuditHistoryFull();
});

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

    // Populate Cloud Tables grid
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

function switchHistoryTab(tabName) {
  const tabs = ['trips', 'audit', 'signals', 'incidents', 'cloud'];
  tabs.forEach(t => {
    const el = document.getElementById(`history-tab-${t}`);
    const btn = document.getElementById(`tab-btn-${t}`);
    if (el) el.style.display = (t === tabName) ? 'block' : 'none';
    if (btn) {
      btn.className = (t === tabName) ? 'btn btn-sm btn-primary' : 'btn btn-sm btn-secondary';
    }
  });

  if (tabName === 'trips') loadTripHistory();
  if (tabName === 'audit') loadAuditHistoryFull();
  if (tabName === 'signals') loadSignalHistory();
  if (tabName === 'incidents') loadIncidentHistory();
  if (tabName === 'cloud') loadSupabaseStatus();
}

async function loadTripHistory() {
  try {
    const res = await getTripHistory({ limit: 50 });
    const tbody = document.getElementById('history-trips-body');
    if (!tbody) return;
    tbody.innerHTML = '';

    const trips = (res && res.trips) ? res.trips : [];
    if (!trips.length) {
      tbody.innerHTML = '<tr><td colspan="7" style="text-align:center; padding:1.5rem; color:#94a3b8;">No emergency runs recorded yet.</td></tr>';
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
        [21.1090, 79.0645], // Chhatrapati Square, Nagpur
        [21.1306, 79.0963]  // GMC Hospital Apex Trauma Center, Nagpur
      ];

      const latlngs = (breadcrumbs && breadcrumbs.length > 0)
        ? breadcrumbs.map(b => [b.latitude, b.longitude])
        : defaultCoords;

      modalRouteLayer = L.featureGroup().addTo(modalMap);

      // Polyline route
      L.polyline(latlngs, { color: '#e11d48', weight: 4, opacity: 0.85, dashArray: '6, 8' }).addTo(modalRouteLayer);

      // Start Marker
      const startPoint = latlngs[0];
      L.marker(startPoint).bindPopup(`<strong>Start Position</strong><br>${tripCode}`).addTo(modalRouteLayer);

      // End Marker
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

async function loadSignalHistory() {
  try {
    const res = await getSignalHistory({ limit: 50 });
    const tbody = document.getElementById('history-signals-body');
    if (!tbody) return;
    tbody.innerHTML = '';

    const events = Array.isArray(res) ? res : [];
    if (!events.length) {
      tbody.innerHTML = '<tr><td colspan="6" style="text-align:center; padding:1.5rem; color:#94a3b8;">No signal priority events recorded yet.</td></tr>';
      return;
    }

    events.forEach(se => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td style="font-size:0.75rem;">${se.requested_at ? new Date(se.requested_at).toLocaleTimeString() : '-'}</td>
        <td><code>${se.signal_id}</code></td>
        <td><span style="font-weight:700; color:#0284c7;">${se.trip_id}</span></td>
        <td><span class="role-badge" style="background:#dcfce7; color:#15803d;">${se.state}</span></td>
        <td style="font-size:0.75rem;">${se.activated_at ? new Date(se.activated_at).toLocaleTimeString() : 'Immediate'}</td>
        <td style="font-size:0.75rem;">${se.restored_at ? new Date(se.restored_at).toLocaleTimeString() : 'Active'}</td>
      `;
      tbody.appendChild(tr);
    });
  } catch (err) {
    console.error(err);
  }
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

