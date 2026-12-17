/**
 * SMART MESS MANAGEMENT SYSTEM — GLOBAL APP UTILITIES
 * Theme Manager (Dark/Light), Toast Notifications, Modals, Audio Synthesizer, Date formatting
 */

// Theme Manager
const Theme = {
  current: 'light',
  init() {
    const saved = localStorage.getItem('smartmess_theme') || 'light';
    this.set(saved);
  },
  set(theme) {
    this.current = theme;
    if (theme === 'dark') {
      document.documentElement.setAttribute('data-theme', 'dark');
    } else {
      document.documentElement.removeAttribute('data-theme');
    }
    localStorage.setItem('smartmess_theme', theme);
    this.updateToggleButtons();

    // Optionally notify backend if logged in
    if (window.currentUser) {
      apiRequest('/api/user/theme-preference', 'POST', { theme }).catch(() => {});
    }
  },
  toggle() {
    const next = this.current === 'dark' ? 'light' : 'dark';
    this.set(next);
  },
  updateToggleButtons() {
    document.querySelectorAll('.theme-toggle-btn').forEach(btn => {
      btn.textContent = this.current === 'dark' ? '☀️' : '🌙';
      btn.setAttribute('title', this.current === 'dark' ? 'Switch to Light Mode' : 'Switch to Dark Mode');
      btn.setAttribute('aria-label', this.current === 'dark' ? 'Switch to Light Mode' : 'Switch to Dark Mode');
    });
  }
};

// Initialize theme on DOM ready
document.addEventListener('DOMContentLoaded', () => {
  Theme.init();
  document.querySelectorAll('.theme-toggle-btn').forEach(btn => {
    btn.addEventListener('click', () => Theme.toggle());
  });
});

// Toast Notifications System
const Toast = {
  show(message, type = 'info', duration = 4000) {
    let container = document.getElementById('toast-container');
    if (!container) {
      container = document.createElement('div');
      container.id = 'toast-container';
      container.className = 'toast-container';
      document.body.appendChild(container);
    }

    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    
    const iconMap = {
      success: '✓',
      danger: '✕',
      warning: '⚠',
      info: 'ℹ'
    };

    toast.innerHTML = `
      <div style="display:flex; align-items:center; gap:10px;">
        <span style="font-weight:bold; font-size:16px;">${iconMap[type] || 'ℹ'}</span>
        <span>${message}</span>
      </div>
      <button style="background:none; border:none; color:inherit; opacity:0.6; cursor:pointer; font-size:16px;" onclick="this.parentElement.remove()">×</button>
    `;

    container.appendChild(toast);

    setTimeout(() => {
      toast.style.transition = 'opacity 0.3s, transform 0.3s';
      toast.style.opacity = '0';
      toast.style.transform = 'translateY(-10px)';
      setTimeout(() => toast.remove(), 300);
    }, duration);
  },

  success(msg, dur) { this.show(msg, 'success', dur); },
  error(msg, dur) { this.show(msg, 'danger', dur); },
  warning(msg, dur) { this.show(msg, 'warning', dur); },
  info(msg, dur) { this.show(msg, 'info', dur); }
};

// Modal System
const Modal = {
  open(modalId) {
    const el = document.getElementById(modalId);
    if (el) el.classList.add('active');
  },
  close(modalId) {
    const el = document.getElementById(modalId);
    if (el) el.classList.remove('active');
  }
};

// Web Audio API Synthesizer for feedback chimes
const Sound = {
  ctx: null,
  init() {
    if (!this.ctx) {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (AudioCtx) this.ctx = new AudioCtx();
    }
  },
  playCheckIn() {
    this.init();
    if (!this.ctx) return;
    const now = this.ctx.currentTime;
    const osc = this.ctx.createOscillator();
    const gain = this.ctx.createGain();
    osc.connect(gain);
    gain.connect(this.ctx.destination);
    osc.type = 'sine';
    osc.frequency.setValueAtTime(587.33, now); // D5
    osc.frequency.setValueAtTime(880, now + 0.1); // A5
    gain.gain.setValueAtTime(0.2, now);
    gain.gain.exponentialRampToValueAtTime(0.01, now + 0.35);
    osc.start(now);
    osc.stop(now + 0.35);
  },
  playCheckOut() {
    this.init();
    if (!this.ctx) return;
    const now = this.ctx.currentTime;
    const osc = this.ctx.createOscillator();
    const gain = this.ctx.createGain();
    osc.connect(gain);
    gain.connect(this.ctx.destination);
    osc.type = 'triangle';
    osc.frequency.setValueAtTime(880, now);
    osc.frequency.setValueAtTime(587.33, now + 0.12);
    gain.gain.setValueAtTime(0.2, now);
    gain.gain.exponentialRampToValueAtTime(0.01, now + 0.35);
    osc.start(now);
    osc.stop(now + 0.35);
  },
  playError() {
    this.init();
    if (!this.ctx) return;
    const now = this.ctx.currentTime;
    const osc = this.ctx.createOscillator();
    const gain = this.ctx.createGain();
    osc.connect(gain);
    gain.connect(this.ctx.destination);
    osc.type = 'sawtooth';
    osc.frequency.setValueAtTime(220, now);
    osc.frequency.setValueAtTime(160, now + 0.1);
    gain.gain.setValueAtTime(0.25, now);
    gain.gain.exponentialRampToValueAtTime(0.01, now + 0.3);
    osc.start(now);
    osc.stop(now + 0.3);
  }
};

// Sidebar Toggle for Mobile
function setupSidebarToggle() {
  const toggleBtn = document.getElementById('mobile-menu-toggle');
  const sidebar = document.getElementById('app-sidebar');
  const backdrop = document.getElementById('sidebar-backdrop');

  if (toggleBtn && sidebar && backdrop) {
    toggleBtn.addEventListener('click', () => {
      sidebar.classList.toggle('open');
      backdrop.classList.toggle('open');
    });

    backdrop.addEventListener('click', () => {
      sidebar.classList.remove('open');
      backdrop.classList.remove('open');
    });
  }
}

// Single-page Section Navigator
function navigateToSection(sectionId) {
  document.querySelectorAll('.view-section').forEach(sec => sec.classList.remove('active'));
  
  const target = document.getElementById(`view-${sectionId}`);
  if (target) target.classList.add('active');

  document.querySelectorAll('.nav-item').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.view === sectionId);
  });

  const titleEl = document.getElementById('header-view-title');
  const activeBtn = document.querySelector(`.nav-item[data-view="${sectionId}"]`);
  if (titleEl && activeBtn) {
    titleEl.textContent = activeBtn.querySelector('.nav-text')?.textContent || 'SMART MESS';
  }

  const sidebar = document.getElementById('app-sidebar');
  const backdrop = document.getElementById('sidebar-backdrop');
  if (sidebar) sidebar.classList.remove('open');
  if (backdrop) backdrop.classList.remove('open');
}

// Global API Fetch helper
async function apiRequest(url, method = 'GET', body = null) {
  const options = {
    method,
    headers: {
      'Content-Type': 'application/json'
    }
  };
  if (body) {
    options.body = JSON.stringify(body);
  }

  try {
    const res = await fetch(url, options);
    const data = await res.json();
    return { status: res.status, ok: res.ok, data };
  } catch (err) {
    console.error('API Error:', err);
    return { status: 500, ok: false, data: { success: false, message: 'Network or server error.' } };
  }
}

// Global Logout function
async function handleLogout() {
  await apiRequest('/api/auth/logout', 'POST');
  window.location.href = '/';
}
