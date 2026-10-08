// Shared API & WebSocket Client for NexGen Platform

const API_BASE = window.location.origin;

function getToken() {
  return localStorage.getItem('nexgen_token');
}

function setToken(token) {
  localStorage.setItem('nexgen_token', token);
}

function clearAuth() {
  localStorage.removeItem('nexgen_token');
  localStorage.removeItem('nexgen_user');
}

function getStoredUser() {
  try {
    return JSON.parse(localStorage.getItem('nexgen_user') || 'null');
  } catch (e) {
    return null;
  }
}

async function apiRequest(endpoint, options = {}) {
  const token = getToken();
  const headers = {
    'Content-Type': 'application/json',
    ...(options.headers || {}),
  };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  try {
    const res = await fetch(`${API_BASE}${endpoint}`, {
      ...options,
      headers,
    });
    if (res.status === 401 && !endpoint.includes('/login')) {
      showToast('Session expired. Please log in again.', 'warning');
      setTimeout(() => {
        window.location.href = '/login';
      }, 1200);
      return null;
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.detail || `Request failed with status ${res.status}`);
    }
    return data;
  } catch (err) {
    showToast(err.message, 'error');
    throw err;
  }
}

function showToast(message, type = 'info') {
  let container = document.getElementById('toast-container');
  if (!container) {
    container = document.createElement('div');
    container.id = 'toast-container';
    document.body.appendChild(container);
  }

  const toast = document.createElement('div');
  toast.className = `toast toast-${type}`;
  toast.innerHTML = `
    <span>${message}</span>
    <button style="background:none;border:none;cursor:pointer;margin-left:auto;color:#94a3b8;font-size:16px;" onclick="this.parentElement.remove()">&times;</button>
  `;
  container.appendChild(toast);

  setTimeout(() => {
    toast.style.opacity = '0';
    toast.style.transform = 'translateY(10px)';
    toast.style.transition = 'all 0.3s ease';
    setTimeout(() => toast.remove(), 300);
  }, 4000);
}

function initLiveWebSocket(handlers = {}) {
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  const wsUrl = `${protocol}//${window.location.host}/ws/live`;
  let ws = null;
  let retryCount = 0;

  function connect() {
    ws = new WebSocket(wsUrl);

    ws.onopen = () => {
      retryCount = 0;
      const statusEl = document.getElementById('ws-status-badge');
      if (statusEl) {
        statusEl.innerHTML = '<span class="live-indicator"></span> LIVE SIMULATOR';
        statusEl.style.color = '#10b981';
      }
    };

    ws.onmessage = (event) => {
      try {
        const payload = JSON.parse(event.data);
        const eventName = payload.event;
        if (handlers[eventName]) {
          handlers[eventName](payload.data, payload.timestamp);
        } else if (handlers['*']) {
          handlers['*'](eventName, payload.data);
        }
      } catch (err) {
        console.error('WebSocket parse error:', err);
      }
    };

    ws.onclose = () => {
      const statusEl = document.getElementById('ws-status-badge');
      if (statusEl) {
        statusEl.innerHTML = '<span style="width:8px;height:8px;border-radius:50%;background:#ef4444;display:inline-block;"></span> RECONNECTING';
        statusEl.style.color = '#ef4444';
      }
      const delay = Math.min(5000, 1000 * Math.pow(1.5, retryCount++));
      setTimeout(connect, delay);
    };

    ws.onerror = () => {
      ws.close();
    };
  }

  connect();
  return {
    send: (action, data = {}) => {
      if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ action, ...data }));
      }
    }
  };
}

async function quickRoleLogin(role, redirect = true) {
  const roleSlugMap = {
    'admin': 'admin',
    'system_administrator': 'admin',
    'SYSTEM_ADMINISTRATOR': 'admin',
    'control_room': 'control_room',
    'control-room': 'control_room',
    'traffic_control_operator': 'control_room',
    'TRAFFIC_CONTROL_OPERATOR': 'control_room',
    'hospital': 'hospital',
    'hospital_staff': 'hospital',
    'HOSPITAL_STAFF': 'hospital',
    'officer': 'officer',
    'field_officer': 'officer',
    'FIELD_OFFICER': 'officer',
    'ambulance': 'ambulance',
    'emergency_vehicle_user': 'ambulance',
    'EMERGENCY_VEHICLE_USER': 'ambulance',
  };
  const slug = roleSlugMap[role] || role.toLowerCase().replace('-', '_');

  try {
    const res = await apiRequest(`/api/auth/demo-login/${slug}`, { method: 'POST' });
    if (res && res.access_token) {
      setToken(res.access_token);
      localStorage.setItem('nexgen_user', JSON.stringify(res.user));
      showToast(`Logged in as ${res.user.full_name} (${res.user.role})`, 'success');
      if (redirect) {
        const routes = {
          admin: '/admin',
          control_room: '/control-room',
          hospital: '/hospital',
          officer: '/officer',
          ambulance: '/ambulance',
        };
        setTimeout(() => {
          window.location.href = routes[slug] || '/';
        }, 500);
      }
      return res;
    }
  } catch (err) {
    console.error('quickRoleLogin error:', err);
    throw err;
  }
}

// -------------------------------------------------------------
// Operational History & Supabase Data Hub API Helpers
// -------------------------------------------------------------
async function getSupabaseStatus() {
  return await apiRequest('/api/supabase/status');
}

async function triggerSupabaseSync() {
  return await apiRequest('/api/supabase/sync', { method: 'POST' });
}

async function getTripHistory(params = {}) {
  const query = new URLSearchParams(params).toString();
  return await apiRequest(`/api/history/trips${query ? '?' + query : ''}`);
}

async function getTripDetail(tripId) {
  return await apiRequest(`/api/history/trips/${tripId}`);
}

async function getAuditHistory(params = {}) {
  const query = new URLSearchParams(params).toString();
  return await apiRequest(`/api/history/audit${query ? '?' + query : ''}`);
}

async function getSignalHistory(params = {}) {
  const query = new URLSearchParams(params).toString();
  return await apiRequest(`/api/history/signals${query ? '?' + query : ''}`);
}

async function getIncidentHistory(params = {}) {
  const query = new URLSearchParams(params).toString();
  return await apiRequest(`/api/history/incidents${query ? '?' + query : ''}`);
}

async function getGpsHistory(tripId) {
  return await apiRequest(`/api/history/gps/${tripId}`);
}

async function getSystemInformation() {
  return await apiRequest('/api/history/information');
}

async function exportOperationalData() {
  return await apiRequest('/api/history/export');
}

// -------------------------------------------------------------
// OpenStreetMap + Leaflet 24/7 Maps Engine (Zero API Key Required)
// -------------------------------------------------------------
function createOpenStreetMapLayer(options = {}) {
  // Standard OpenStreetMap Tile Layer - 100% Free & Runs 24/7
  return L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19,
    subdomains: ['a', 'b', 'c'],
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors (Live 24/7 &bull; Zero API Key)',
    crossOrigin: true,
    ...options,
  });
}

function createOsmHumanitarianLayer(options = {}) {
  // Humanitarian OpenStreetMap Team layer (Zero API key)
  return L.tileLayer('https://{s}.tile.openstreetmap.fr/hot/{z}/{x}/{y}.png', {
    maxZoom: 19,
    subdomains: ['a', 'b', 'c'],
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors &bull; HOT style',
    crossOrigin: true,
    ...options,
  });
}


