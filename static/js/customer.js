/**
 * SMART MESS MANAGEMENT SYSTEM — CUSTOMER PORTAL CLIENT
 * Real-time Dashboard, Membership, Guest Meals, Menu, Polls, QR Pass, History
 */

let selectedPlanForPurchase = null;

document.addEventListener('DOMContentLoaded', () => {
  setupSidebarToggle();
  initCustomerNavigation();
  loadCustomerDashboard();
  loadMembershipPlans();
  loadTodayMenu();
  loadActivePolls();
  loadCustomerHistory();
  loadNotifications();

  window.addEventListener('themeChanged', () => {
    if (typeof loadCustomerAnalytics === 'function') loadCustomerAnalytics();
  });
});

// Setup sidebar click listeners
function initCustomerNavigation() {
  document.querySelectorAll('.sidebar-nav .nav-item').forEach(item => {
    item.addEventListener('click', (e) => {
      e.preventDefault();
      const view = item.dataset.view;
      if (view === 'logout') {
        handleLogout();
        return;
      }
      navigateToSection(view);
      
      // Refresh section-specific data on navigation
      if (view === 'dashboard') {
        loadCustomerDashboard();
        loadCustomerAnalytics();
      }
      if (view === 'membership') loadMembershipPlans();
      if (view === 'guest-meal') initGuestMealView();
      if (view === 'today-menu') loadTodayMenu();
      if (view === 'meal-poll') loadActivePolls();
      if (view === 'my-qr') loadMyEntryQR();
      if (view === 'history') loadCustomerHistory();
    });
  });
}

// 1. Load Customer Dashboard
async function loadCustomerDashboard() {
  const res = await apiRequest('/api/customer/dashboard');
  if (!res.data.success) {
    if (res.status === 401) window.location.href = '/';
    return;
  }

  const data = res.data;
  const user = data.user;
  const mem = data.membership;
  const today = data.today;

  // Header user info
  document.getElementById('nav-user-name').textContent = user.name;
  document.getElementById('nav-user-avatar').textContent = user.name.charAt(0).toUpperCase();

  // Membership status card
  const memCardStatus = document.getElementById('dash-mem-status');
  const memCardPlan = document.getElementById('dash-mem-plan');
  const memCardExpiry = document.getElementById('dash-mem-expiry');
  const memCardDays = document.getElementById('dash-mem-days');

  if (mem) {
    memCardPlan.textContent = mem.plan_name;
    memCardExpiry.textContent = `Valid till: ${mem.end_date}`;
    memCardDays.textContent = `${mem.days_remaining} Days Remaining`;

    let badgeClass = 'badge-success';
    if (mem.status === 'pending') badgeClass = 'badge-warning';
    if (mem.status === 'expired') badgeClass = 'badge-danger';
    if (mem.status === 'rejected') badgeClass = 'badge-danger';

    memCardStatus.innerHTML = `<span class="badge ${badgeClass}">${mem.status.toUpperCase()}</span>`;
  } else {
    memCardPlan.textContent = 'No Active Membership';
    memCardExpiry.textContent = 'Select a plan to access daily meals';
    memCardDays.textContent = '0 Days';
    memCardStatus.innerHTML = `<span class="badge badge-neutral">INACTIVE</span>`;
  }

  // Today's meal attendance status cards
  const lunchStatusEl = document.getElementById('dash-lunch-status');
  const dinnerStatusEl = document.getElementById('dash-dinner-status');

  lunchStatusEl.innerHTML = formatMealStatusBadge(today.lunch);
  dinnerStatusEl.innerHTML = formatMealStatusBadge(today.dinner);

  // QR Eligibility banner
  const qrBanner = document.getElementById('dash-qr-banner');
  if (qrBanner) {
    if (today.is_eligible_now) {
      qrBanner.className = 'card stat-green';
      qrBanner.innerHTML = `
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:14px; width:100%;">
          <div>
            <h3 style="color:#065f46; margin-bottom:4px;">✓ Daily Meal Pass is Active</h3>
            <p style="color:#047857; font-size:13px;">Your entry pass is ready for ${today.current_session.toUpperCase()}. Scan your QR at the mess counter.</p>
          </div>
          <button class="btn btn-success" onclick="navigateToSection('my-qr'); loadMyEntryQR();">Show My QR Code</button>
        </div>
      `;
    } else {
      qrBanner.className = 'card stat-orange';
      qrBanner.innerHTML = `
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:14px; width:100%;">
          <div>
            <h3 style="color:#92400e; margin-bottom:4px;">⚠ Entry Pass Unavailable</h3>
            <p style="color:#b45309; font-size:13px;">${today.eligibility_message}</p>
          </div>
          <button class="btn btn-primary" onclick="navigateToSection('membership');">View Membership Plans</button>
        </div>
      `;
    }
  }

  // Today's Menu snapshot
  const menuSnapshot = document.getElementById('dash-menu-snapshot');
  if (menuSnapshot) {
    if (data.menu) {
      menuSnapshot.innerHTML = `
        <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(240px, 1fr)); gap:16px;">
          <div style="background:#f8fafc; padding:16px; border-radius:8px; border-left:4px solid var(--primary);">
            <strong style="color:var(--primary); font-size:14px;">☀️ Today's Lunch Menu</strong>
            <p style="margin-top:6px; font-size:13px; color:#334155;">${data.menu.lunch_items}</p>
          </div>
          <div style="background:#f8fafc; padding:16px; border-radius:8px; border-left:4px solid #17213d;">
            <strong style="color:#17213d; font-size:14px;">🌙 Today's Dinner Menu</strong>
            <p style="margin-top:6px; font-size:13px; color:#334155;">${data.menu.dinner_items}</p>
          </div>
        </div>
      `;
    } else {
      menuSnapshot.innerHTML = `<p style="color:#64748b; font-size:14px;">Today's special menu is being prepared by the chef and will be published shortly.</p>`;
    }
  }

  // Active Poll snapshot
  const pollSnapshot = document.getElementById('dash-poll-snapshot');
  if (pollSnapshot) {
    if (data.active_poll) {
      const poll = data.active_poll;
      pollSnapshot.innerHTML = `
        <h4 style="font-size:15px; margin-bottom:6px;">${poll.title}</h4>
        <p style="font-size:13px; color:#64748b; margin-bottom:12px;">${poll.description}</p>
        <div style="display:flex; justify-content:space-between; align-items:center;">
          <span style="font-size:13px;">${poll.user_vote ? `✓ You voted: <strong>${poll.user_vote}</strong>` : 'You have not voted yet.'}</span>
          <button class="btn btn-outline btn-sm" onclick="navigateToSection('meal-poll'); loadActivePolls();">${poll.user_vote ? 'View Results' : 'Cast Vote'}</button>
        </div>
      `;
    } else {
      pollSnapshot.innerHTML = `<p style="color:#64748b; font-size:14px;">No active meal polls at this moment.</p>`;
    }
  }

  // Recent attendance list
  const recentTableBody = document.getElementById('dash-recent-attendance-tbody');
  if (recentTableBody) {
    if (data.recent_attendance && data.recent_attendance.length > 0) {
      recentTableBody.innerHTML = data.recent_attendance.map(r => `
        <tr>
          <td><strong>${r.attendance_date}</strong></td>
          <td><span class="badge ${r.meal_session === 'lunch' ? 'badge-warning' : 'badge-info'}">${r.meal_session.toUpperCase()}</span></td>
          <td>${r.check_in_at ? r.check_in_at.split(' ')[1] : '-'}</td>
          <td>${r.check_out_at ? r.check_out_at.split(' ')[1] : '<span style="color:#0ea5e9;">Inside</span>'}</td>
          <td><span style="font-weight:600; color:#3b82f6;">${r.time_spent_text || (r.check_out_at ? 'Completed' : 'Inside (Not checked out)')}</span></td>
          <td><span class="badge badge-success">${r.entry_type}</span></td>
        </tr>
      `).join('');
    } else {
      recentTableBody.innerHTML = `<tr><td colspan="6" style="text-align:center; color:#94a3b8; padding:20px;">No recent attendance entries recorded.</td></tr>`;
    }
  }

  // Update notification count badge
  const notifBadge = document.getElementById('notif-unread-count');
  if (notifBadge) {
    notifBadge.textContent = data.unread_notifications || '0';
    notifBadge.style.display = data.unread_notifications > 0 ? 'flex' : 'none';
  }

  // Load interactive personal charts
  loadCustomerAnalytics();
}

function formatMealStatusBadge(meal) {
  if (!meal || meal.status === 'not_attended') {
    return `<span class="badge badge-neutral">Not Checked In</span>`;
  }
  if (meal.check_out_at) {
    return `<span class="badge badge-info">Completed (${meal.check_out_at.split(' ')[1]})</span>`;
  }
  return `<span class="badge badge-success">Checked In (${meal.check_in_at.split(' ')[1]})</span>`;
}

// 2. Load Membership Plans
async function loadMembershipPlans() {
  const container = document.getElementById('plans-container');
  if (!container) return;

  const res = await apiRequest('/api/customer/membership-plans');
  if (!res.data.success) return;

  const plans = res.data.plans;
  container.innerHTML = plans.map(p => `
    <div class="plan-card ${p.code === 'quarterly' ? 'featured' : ''}">
      ${p.code === 'quarterly' ? '<div class="plan-tag">Most Popular</div>' : ''}
      ${p.code === 'yearly' ? '<div class="plan-tag" style="background:#059669;">Best Value</div>' : ''}
      <div class="plan-name">${p.name}</div>
      <div class="plan-price">₹${p.price.toLocaleString('en-IN')} <span>/ ${p.duration_months} Month${p.duration_months > 1 ? 's' : ''}</span></div>
      <div class="plan-desc">${p.description}</div>
      <ul class="plan-features">
        <li>Unlimited Daily Lunch & Dinner</li>
        <li>Instant QR Code Meal Entry</li>
        <li>Participate in Weekly Menu Polls</li>
        <li>Complimentary Weekend Specials</li>
        <li>Admin Verified Priority Pass</li>
      </ul>
      <button class="btn ${p.code === 'quarterly' ? 'btn-primary' : 'btn-outline'} btn-block" onclick="openPlanPurchaseModal(${p.id}, '${p.name}', ${p.price})">
        Select ${p.name}
      </button>
    </div>
  `).join('');
}

// Open Plan Purchase Modal
function openPlanPurchaseModal(planId, planName, price) {
  selectedPlanForPurchase = { id: planId, name: planName, price: price };
  const nameEl = document.getElementById('modal-plan-name');
  const priceEl = document.getElementById('modal-plan-price');
  if (nameEl) nameEl.textContent = planName;
  if (priceEl) priceEl.textContent = `₹${price.toLocaleString('en-IN')}.00`;

  const refInput = document.getElementById('plan-txn-ref');
  if (refInput) refInput.value = '';

  Modal.open('plan-purchase-modal');
}

// Handle Plan Purchase Submission
async function submitPlanPurchase() {
  if (!selectedPlanForPurchase) return;

  const methodInput = document.querySelector('input[name="plan-pay-method"]');
  const method = methodInput ? methodInput.value : 'UPI';
  const txnRef = (document.getElementById('plan-txn-ref')?.value || '').trim();

  if (!txnRef) {
    Toast.error('Please enter the UPI Transaction Reference / UTR Number.');
    document.getElementById('plan-txn-ref')?.focus();
    return;
  }

  const submitBtn = document.getElementById('modal-plan-submit-btn');
  if (submitBtn) {
    submitBtn.disabled = true;
    submitBtn.textContent = 'Submitting Payment...';
  }

  const res = await apiRequest('/api/customer/purchase-membership', 'POST', {
    plan_id: selectedPlanForPurchase.id,
    payment_method: method,
    transaction_reference: txnRef
  });

  if (submitBtn) {
    submitBtn.disabled = false;
    submitBtn.textContent = 'Submit Payment for Verification';
  }

  if (res.data.success) {
    Toast.success(res.data.message || 'Payment submitted! Awaiting admin verification.');
    Modal.close('plan-purchase-modal');
    loadCustomerDashboard();
    loadCustomerHistory();
    navigateToSection('dashboard');
  } else {
    Toast.error(res.data.message);
  }
}

// 3. Guest Meal Booking
function initGuestMealView() {
  const dateInput = document.getElementById('guest-booking-date');
  if (dateInput && !dateInput.value) {
    dateInput.value = new Date().toISOString().split('T')[0];
  }
  const refInput = document.getElementById('guest-txn-ref');
  if (refInput) refInput.value = '';
  updateGuestMealPrice();
}

function updateGuestMealPrice() {
  const priceDisplay = document.getElementById('guest-meal-price-display');
  if (priceDisplay) priceDisplay.textContent = '₹80.00';
}

async function submitGuestMealBooking(e) {
  if (e) e.preventDefault();
  const sessionVal = document.getElementById('guest-meal-session').value;
  const dateVal = document.getElementById('guest-booking-date').value;
  const methodInput = document.querySelector('input[name="guest-pay-method"]');
  const method = methodInput ? methodInput.value : 'UPI';
  const txnRef = (document.getElementById('guest-txn-ref')?.value || '').trim();

  if (!txnRef) {
    Toast.error('Please enter the UPI Transaction Reference / UTR Number.');
    document.getElementById('guest-txn-ref')?.focus();
    return;
  }

  const btn = document.getElementById('guest-book-btn');
  if (btn) {
    btn.disabled = true;
    btn.textContent = 'Submitting Booking...';
  }

  const res = await apiRequest('/api/customer/book-guest-meal', 'POST', {
    meal_session: sessionVal,
    booking_date: dateVal,
    payment_method: method,
    transaction_reference: txnRef
  });

  if (btn) {
    btn.disabled = false;
    btn.textContent = 'Submit Payment & Book Guest Meal';
  }

  if (res.data.success) {
    Toast.success(res.data.message || 'Guest meal booked! Awaiting admin verification.');
    loadCustomerHistory();
    navigateToSection('my-qr');
    loadMyEntryQR();
  } else {
    Toast.error(res.data.message);
  }
}

// 4. Load Today's Menu
async function loadTodayMenu() {
  const dateInput = document.getElementById('menu-view-date');
  const targetDate = (dateInput && dateInput.value) ? dateInput.value : new Date().toISOString().split('T')[0];

  const res = await apiRequest(`/api/customer/today-menu?date=${targetDate}`);
  const container = document.getElementById('customer-menu-container');
  if (!container) return;

  if (res.data.success && res.data.menu) {
    const m = res.data.menu;
    container.innerHTML = `
      <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(320px, 1fr)); gap:24px;">
        <div class="card" style="border-top:5px solid var(--primary);">
          <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:14px;">
            <h3 style="color:var(--primary); font-size:18px;">☀️ Lunch Service (11:30 AM - 3:30 PM)</h3>
            <span class="badge badge-success">Freshly Prepared</span>
          </div>
          <div style="background:#f8fafc; border-radius:8px; padding:18px; margin-bottom:16px;">
            <h4 style="font-size:14px; text-transform:uppercase; color:#64748b; margin-bottom:8px;">Menu Items</h4>
            <p style="font-size:15px; font-weight:600; line-height:1.6; color:#1e293b;">${m.lunch_items}</p>
          </div>
          ${m.lunch_description ? `<p style="font-size:13px; color:#64748b; font-style:italic;">Note: ${m.lunch_description}</p>` : ''}
        </div>

        <div class="card" style="border-top:5px solid #17213d;">
          <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:14px;">
            <h3 style="color:#17213d; font-size:18px;">🌙 Dinner Service (7:00 PM - 10:30 PM)</h3>
            <span class="badge badge-info">Evening Feast</span>
          </div>
          <div style="background:#f8fafc; border-radius:8px; padding:18px; margin-bottom:16px;">
            <h4 style="font-size:14px; text-transform:uppercase; color:#64748b; margin-bottom:8px;">Menu Items</h4>
            <p style="font-size:15px; font-weight:600; line-height:1.6; color:#1e293b;">${m.dinner_items}</p>
          </div>
          ${m.dinner_description ? `<p style="font-size:13px; color:#64748b; font-style:italic;">Note: ${m.dinner_description}</p>` : ''}
        </div>
      </div>
    `;
  } else {
    container.innerHTML = `
      <div class="card" style="text-align:center; padding:48px 24px;">
        <div style="font-size:42px; margin-bottom:12px;">🍲</div>
        <h3 style="font-size:18px; color:var(--text-main); margin-bottom:8px;">Menu Not Published Yet</h3>
        <p style="color:var(--text-muted); font-size:14px; max-width:440px; margin:0 auto;">
          The chef and mess administration have not published the menu for <strong>${targetDate}</strong> yet. Please check back soon!
        </p>
      </div>
    `;
  }
}

// 5. Load Active Polls
async function loadActivePolls() {
  const container = document.getElementById('customer-polls-container');
  if (!container) return;

  const res = await apiRequest('/api/customer/active-polls');
  if (!res.data.success) return;

  const polls = res.data.polls;
  if (!polls || polls.length === 0) {
    container.innerHTML = `
      <div class="card" style="text-align:center; padding:48px 24px;">
        <div style="font-size:40px; margin-bottom:12px;">📊</div>
        <h3 style="font-size:18px; color:var(--text-main);">No Active Meal Polls</h3>
        <p style="color:var(--text-muted); font-size:14px;">Polls will appear here when administration asks for student meal preferences.</p>
      </div>
    `;
    return;
  }

  container.innerHTML = polls.map(p => {
    const hasVoted = Boolean(p.user_vote);
    const totalVotes = p.total_votes || 0;

    return `
      <div class="card" style="margin-bottom:24px;">
        <div style="display:flex; justify-content:space-between; align-items:flex-start; margin-bottom:12px;">
          <div>
            <h3 style="font-size:17px; font-weight:700;">${p.title}</h3>
            <p style="color:#64748b; font-size:13px; margin-top:4px;">${p.description}</p>
          </div>
          <span class="badge ${p.status === 'open' ? 'badge-success' : 'badge-danger'}">
            ${p.status === 'open' ? 'OPEN FOR VOTING' : 'CLOSED'}
          </span>
        </div>

        <div style="margin-top:16px;">
          ${p.options.map(opt => {
            const votesForOpt = p.results[opt] || 0;
            const pct = totalVotes > 0 ? Math.round((votesForOpt / totalVotes) * 100) : 0;
            const isUserChoice = p.user_vote === opt;

            return `
              <div style="margin-bottom:14px;">
                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px; font-size:14px;">
                  <label style="display:flex; align-items:center; gap:8px; cursor:${hasVoted || p.status !== 'open' ? 'default' : 'pointer'};">
                    ${!hasVoted && p.status === 'open' ? `
                      <input type="radio" name="poll-opt-${p.id}" value="${opt}" style="width:16px; height:16px; accent-color:var(--primary);">
                    ` : ''}
                    <span style="font-weight:${isUserChoice ? '700' : '500'}; color:${isUserChoice ? 'var(--primary)' : 'inherit'};">
                      ${opt} ${isUserChoice ? '★ (Your Vote)' : ''}
                    </span>
                  </label>
                  <span style="font-size:12px; font-weight:600; color:#64748b;">${votesForOpt} votes (${pct}%)</span>
                </div>
                <div class="poll-option-bar">
                  <div class="poll-fill" style="width:${pct}%; ${isUserChoice ? 'background:var(--primary);' : 'background:#94a3b8;'}"></div>
                </div>
              </div>
            `;
          }).join('')}
        </div>

        <div style="display:flex; justify-content:space-between; align-items:center; margin-top:20px; border-top:1px solid var(--border-color); padding-top:14px;">
          <span style="font-size:12px; color:#64748b;">Total Votes: <strong>${totalVotes}</strong> | Closes on: ${p.end_time.split(' ')[0]}</span>
          ${!hasVoted && p.status === 'open' ? `
            <button class="btn btn-primary btn-sm" onclick="submitPollVote(${p.id})">Submit My Vote</button>
          ` : `
            <span style="font-size:12px; color:var(--success); font-weight:600;">✓ Vote recorded</span>
          `}
        </div>
      </div>
    `;
  }).join('');
}

async function submitPollVote(pollId) {
  const selected = document.querySelector(`input[name="poll-opt-${pollId}"]:checked`);
  if (!selected) {
    Toast.error('Please select an option to vote.');
    return;
  }

  const res = await apiRequest('/api/customer/vote-poll', 'POST', {
    poll_id: pollId,
    option: selected.value
  });

  if (res.data.success) {
    Toast.success(res.data.message);
    loadActivePolls();
  } else {
    Toast.error(res.data.message);
  }
}

// 6. Load My Entry QR
async function loadMyEntryQR() {
  const sessionSelector = document.getElementById('qr-session-select');
  const selectedSession = sessionSelector ? sessionSelector.value : '';

  const url = selectedSession ? `/api/customer/my-qr?session=${selectedSession}` : '/api/customer/my-qr';
  const res = await apiRequest(url);

  const container = document.getElementById('my-qr-display-container');
  if (!container) return;

  if (res.data.success && res.data.eligible) {
    const data = res.data;
    let attBadge = '<span class="badge badge-neutral">Not Checked In</span>';
    if (data.attendance_status === 'checked_in') attBadge = '<span class="badge badge-success">✓ Currently Checked In</span>';
    if (data.attendance_status === 'checked_out') attBadge = '<span class="badge badge-info">✓ Completed (Checked Out)</span>';

    container.innerHTML = `
      <div class="qr-pass-card">
        <div class="qr-pass-header">
          <div style="font-size:11px; text-transform:uppercase; letter-spacing:1px; opacity:0.8; margin-bottom:4px;">Official Mess Entry Pass</div>
          <h3>${data.plan_name}</h3>
          <span style="font-size:13px; opacity:0.9;">Session: <strong>${data.meal_session.toUpperCase()}</strong> (${data.meal_date})</span>
        </div>

        <div class="qr-pass-body">
          <div class="qr-image-wrapper">
            <img src="${data.qr_image}" alt="Meal Entry QR Code" />
          </div>

          <div class="qr-pass-meta">
            <div class="qr-meta-row">
              <span style="color:#64748b;">Status:</span>
              <span>${attBadge}</span>
            </div>
            <div class="qr-meta-row">
              <span style="color:#64748b;">Entry Type:</span>
              <strong>${data.entry_type.toUpperCase()}</strong>
            </div>
            <div class="qr-meta-row">
              <span style="color:#64748b;">Token Reference:</span>
              <code style="font-size:11px;">${data.token_value.substring(0, 18)}...</code>
            </div>
            <div class="qr-meta-row">
              <span style="color:#64748b;">Pass Valid Until:</span>
              <span>${data.expires_at}</span>
            </div>
          </div>

          <p style="font-size:12px; color:#64748b; margin-bottom:16px;">
            Present this QR code to the scanner at the mess entrance for Lunch or Dinner check-in.
          </p>

          <button class="btn btn-outline btn-block" onclick="loadMyEntryQR();">
            🔄 Refresh Entry QR Pass
          </button>
        </div>
      </div>
    `;
  } else {
    // Ineligible state
    container.innerHTML = `
      <div class="qr-pass-card" style="border-top:5px solid var(--danger);">
        <div style="padding:32px 24px; text-align:center;">
          <div style="font-size:48px; margin-bottom:12px;">🚫</div>
          <h3 style="font-size:18px; color:var(--text-main); margin-bottom:10px;">Entry QR Not Available</h3>
          <p style="color:#ef4444; font-weight:600; font-size:14px; margin-bottom:16px;">
            ${res.data.message || 'You do not have an active membership or guest meal for this session.'}
          </p>
          <p style="font-size:13px; color:#64748b; margin-bottom:24px;">
            To enter the mess complex, you can either purchase a monthly/quarterly membership plan or book a one-time guest meal for today.
          </p>
          <div style="display:flex; gap:12px; justify-content:center;">
            <button class="btn btn-primary" onclick="navigateToSection('membership');">Get Membership</button>
            <button class="btn btn-outline" onclick="navigateToSection('guest-meal'); initGuestMealView();">Book Guest Meal</button>
          </div>
        </div>
      </div>
    `;
  }
}

// 7. Load Customer History
async function loadCustomerHistory() {
  const res = await apiRequest('/api/customer/history');
  if (!res.data.success) return;

  const data = res.data;

  // Attendance History Table
  const attTbody = document.getElementById('history-attendance-tbody');
  if (attTbody) {
    if (data.attendance.length > 0) {
      attTbody.innerHTML = data.attendance.map(a => `
        <tr>
          <td><strong>${a.attendance_date}</strong></td>
          <td><span class="badge ${a.meal_session === 'lunch' ? 'badge-warning' : 'badge-info'}">${a.meal_session.toUpperCase()}</span></td>
          <td>${a.check_in_at}</td>
          <td>${a.check_out_at || '<span style="color:#0ea5e9;">Inside</span>'}</td>
          <td><span style="font-weight:600; color:#3b82f6;">${a.time_spent_text || (a.check_out_at ? 'Completed' : 'Inside (Not checked out)')}</span></td>
          <td><span class="badge badge-success">${a.entry_type}</span></td>
        </tr>
      `).join('');
    } else {
      attTbody.innerHTML = `<tr><td colspan="6" style="text-align:center; color:#94a3b8; padding:20px;">No attendance history found.</td></tr>`;
    }
  }

  // Memberships Table
  const memTbody = document.getElementById('history-memberships-tbody');
  if (memTbody) {
    if (data.memberships.length > 0) {
      memTbody.innerHTML = data.memberships.map(m => {
        let statusBadge = `<span class="badge badge-neutral">${m.status}</span>`;
        if (m.status === 'active') statusBadge = `<span class="badge badge-success">ACTIVE</span>`;
        if (m.status === 'pending_verification' || m.status === 'pending') statusBadge = `<span class="badge badge-warning">AWAITING VERIFICATION</span>`;
        if (m.status === 'rejected') statusBadge = `<span class="badge badge-danger">REJECTED</span>`;
        if (m.status === 'expired') statusBadge = `<span class="badge badge-neutral">EXPIRED</span>`;

        let payBadge = `<span class="badge badge-neutral">${m.payment_status}</span>`;
        if (m.payment_status === 'approved' || m.payment_status === 'successful') payBadge = `<span class="badge badge-success">APPROVED</span>`;
        if (m.payment_status === 'pending_verification' || m.payment_status === 'pending') payBadge = `<span class="badge badge-warning">PENDING</span>`;
        if (m.payment_status === 'rejected') payBadge = `<span class="badge badge-danger">REJECTED</span>`;

        return `
          <tr>
            <td><strong>${m.plan_name}</strong></td>
            <td>₹${m.price.toLocaleString('en-IN')}.00</td>
            <td>${m.start_date} to ${m.end_date}</td>
            <td>${statusBadge}</td>
            <td>${payBadge}</td>
          </tr>
        `;
      }).join('');
    } else {
      memTbody.innerHTML = `<tr><td colspan="5" style="text-align:center; color:#94a3b8; padding:20px;">No membership records found.</td></tr>`;
    }
  }

  // Guest Meals Table
  const guestTbody = document.getElementById('history-guest-tbody');
  if (guestTbody) {
    if (data.guest_meals.length > 0) {
      guestTbody.innerHTML = data.guest_meals.map(g => {
        let payBadge = `<span class="badge badge-neutral">${g.payment_status}</span>`;
        if (g.payment_status === 'approved' || g.payment_status === 'successful') payBadge = `<span class="badge badge-success">APPROVED</span>`;
        if (g.payment_status === 'pending_verification' || g.payment_status === 'pending') payBadge = `<span class="badge badge-warning">PENDING</span>`;
        if (g.payment_status === 'rejected') payBadge = `<span class="badge badge-danger">REJECTED</span>`;

        return `
          <tr>
            <td><strong>${g.booking_date}</strong></td>
            <td><span class="badge ${g.meal_session === 'lunch' ? 'badge-warning' : 'badge-info'}">${g.meal_session.toUpperCase()}</span></td>
            <td>₹${g.price}.00</td>
            <td>${payBadge}</td>
            <td>${g.created_at}</td>
          </tr>
        `;
      }).join('');
    } else {
      guestTbody.innerHTML = `<tr><td colspan="5" style="text-align:center; color:#94a3b8; padding:20px;">No guest meal bookings found.</td></tr>`;
    }
  }

  // Payments Table
  const payTbody = document.getElementById('history-payments-tbody');
  if (payTbody) {
    if (data.payments.length > 0) {
      payTbody.innerHTML = data.payments.map(p => {
        let payBadge = `<span class="badge badge-neutral">${p.status}</span>`;
        if (p.status === 'approved' || p.status === 'successful') payBadge = `<span class="badge badge-success">APPROVED</span>`;
        if (p.status === 'pending_verification' || p.status === 'pending') payBadge = `<span class="badge badge-warning">PENDING VERIFICATION</span>`;
        if (p.status === 'rejected') payBadge = `<span class="badge badge-danger">REJECTED</span>`;

        return `
          <tr>
            <td><code>${p.payment_code}</code></td>
            <td><strong>₹${p.amount.toLocaleString('en-IN')}.00</strong></td>
            <td>${p.method}</td>
            <td><small>${p.transaction_reference || '-'}</small></td>
            <td>${payBadge}</td>
            <td>${p.created_at}</td>
          </tr>
        `;
      }).join('');
    } else {
      payTbody.innerHTML = `<tr><td colspan="6" style="text-align:center; color:#94a3b8; padding:20px;">No payment records found.</td></tr>`;
    }
  }
}

// 8. Notifications
async function loadNotifications() {
  const res = await apiRequest('/api/customer/notifications');
  if (!res.data.success) return;

  const notifs = res.data.notifications;
  const listEl = document.getElementById('notifications-list');
  if (!listEl) return;

  if (notifs.length === 0) {
    listEl.innerHTML = `<p style="color:#94a3b8; font-size:13px; text-align:center; padding:16px;">No notifications yet.</p>`;
    return;
  }

  listEl.innerHTML = notifs.map(n => `
    <div style="padding:12px; border-bottom:1px solid #f1f5f9; ${n.is_read ? 'opacity:0.75;' : 'background:#f8fafc; font-weight:600;'}">
      <div style="font-size:13px; color:var(--text-main); margin-bottom:2px;">${n.title}</div>
      <div style="font-size:12px; color:#64748b; font-weight:normal;">${n.message}</div>
      <div style="font-size:10px; color:#94a3b8; margin-top:4px;">${n.created_at}</div>
    </div>
  `).join('');
}

async function markNotificationsRead() {
  await apiRequest('/api/customer/notifications/read', 'POST');
  const notifBadge = document.getElementById('notif-unread-count');
  if (notifBadge) notifBadge.style.display = 'none';
}

// 9. Customer Personal Analytics (Chart.js)
let customerAttendanceChartInstance = null;
let customerPaymentsChartInstance = null;

async function loadCustomerAnalytics() {
  const attCanvas = document.getElementById('customer-attendance-chart');
  const payCanvas = document.getElementById('customer-payments-chart');
  if (!attCanvas && !payCanvas) return;

  if (typeof Chart === 'undefined') return;

  const res = await apiRequest('/api/customer/analytics');
  if (!res.data || !res.data.success) return;

  const data = res.data;
  const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
  const textColor = isDark ? '#cbd5e1' : '#475569';
  const gridColor = isDark ? 'rgba(255,255,255,0.08)' : 'rgba(0,0,0,0.06)';

  // Chart 1: 14 Days Attendance Breakdown
  if (attCanvas) {
    if (customerAttendanceChartInstance) {
      customerAttendanceChartInstance.destroy();
    }

    customerAttendanceChartInstance = new Chart(attCanvas, {
      type: 'bar',
      data: {
        labels: data.attendance.labels,
        datasets: [
          {
            label: 'Lunch',
            data: data.attendance.lunch,
            backgroundColor: 'rgba(245, 158, 11, 0.85)',
            borderColor: '#f59e0b',
            borderWidth: 1,
            borderRadius: 4
          },
          {
            label: 'Dinner',
            data: data.attendance.dinner,
            backgroundColor: 'rgba(59, 130, 246, 0.85)',
            borderColor: '#3b82f6',
            borderWidth: 1,
            borderRadius: 4
          }
        ]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { labels: { color: textColor, font: { size: 12 } } }
        },
        scales: {
          x: { ticks: { color: textColor, maxRotation: 45, minRotation: 45, font: { size: 10 } }, grid: { display: false } },
          y: { ticks: { color: textColor, stepSize: 1, precision: 0 }, grid: { color: gridColor }, beginAtZero: true }
        }
      }
    });
  }

  // Chart 2: Payments & Verification Summary
  if (payCanvas) {
    if (customerPaymentsChartInstance) {
      customerPaymentsChartInstance.destroy();
    }

    const p = data.payments;
    const totalPayments = (p.approved || 0) + (p.pending || 0) + (p.rejected || 0);

    customerPaymentsChartInstance = new Chart(payCanvas, {
      type: 'doughnut',
      data: {
        labels: totalPayments > 0 
          ? [`Verified (₹${(p.approved || 0).toLocaleString('en-IN')})`, `Pending (₹${(p.pending || 0).toLocaleString('en-IN')})`, `Rejected (₹${(p.rejected || 0).toLocaleString('en-IN')})`]
          : ['No Payments Yet'],
        datasets: [{
          data: totalPayments > 0 ? [p.approved || 0, p.pending || 0, p.rejected || 0] : [1],
          backgroundColor: totalPayments > 0 ? ['#10b981', '#f59e0b', '#ef4444'] : ['#cbd5e1'],
          borderWidth: 2,
          borderColor: isDark ? '#1e293b' : '#ffffff'
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { position: 'bottom', labels: { color: textColor, font: { size: 11 } } }
        }
      }
    });
  }
}
