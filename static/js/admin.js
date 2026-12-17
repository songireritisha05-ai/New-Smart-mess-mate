/**
 * SMART MESS MANAGEMENT SYSTEM — ADMIN PORTAL CLIENT
 * Analytics, Customer Management, Membership Approvals, Offline Entry, Menu, Polls, Reports
 */

document.addEventListener('DOMContentLoaded', () => {
  setupSidebarToggle();
  initAdminNavigation();
  loadAdminDashboard();
  loadAdminPendingPayments();
  loadAdminCustomers();
  loadAdminMemberships();
  loadAdminGuestBookings();
  loadAdminMenu();
  loadAdminPolls();
  loadAdminAttendance();
  loadAdminPayments();
  loadAdminFinancialReports();

  window.addEventListener('themeChanged', () => {
    if (typeof loadAdminAnalytics === 'function') loadAdminAnalytics();
  });
});

// Setup Admin Sidebar navigation
function initAdminNavigation() {
  document.querySelectorAll('.sidebar-nav .nav-item').forEach(item => {
    item.addEventListener('click', (e) => {
      e.preventDefault();
      const view = item.dataset.view;
      if (view === 'logout') {
        handleLogout();
        return;
      }
      navigateToSection(view);

      // Section specific refresh
      if (view === 'dashboard') {
        loadAdminDashboard();
        loadAdminAnalytics();
        loadAdminPendingPayments();
      }
      if (view === 'pending-payments') loadAdminPendingPayments();
      if (view === 'customers') loadAdminCustomers();
      if (view === 'memberships') loadAdminMemberships();
      if (view === 'guest-meals') loadAdminGuestBookings();
      if (view === 'menu-mgmt') loadAdminMenu();
      if (view === 'poll-mgmt') loadAdminPolls();
      if (view === 'scanner') {
        if (window.initQrScanner) window.initQrScanner();
      }
      if (view === 'attendance') loadAdminAttendance();
      if (view === 'reports') {
        loadAdminPayments();
        loadAdminFinancialReports();
      }
    });
  });
}

// 1. Load Admin Dashboard Stats
async function loadAdminDashboard() {
  const res = await apiRequest('/api/admin/dashboard-stats');
  if (!res.data.success) {
    if (res.status === 401 || res.status === 403) window.location.href = '/';
    return;
  }

  const stats = res.data.stats;
  document.getElementById('stat-total-customers').textContent = stats.total_customers;
  document.getElementById('stat-active-members').textContent = stats.active_members;
  document.getElementById('stat-pending-approvals').textContent = stats.pending_approvals;
  document.getElementById('stat-today-lunch').textContent = stats.today_lunch_checkins;
  document.getElementById('stat-today-dinner').textContent = stats.today_dinner_checkins;
  document.getElementById('stat-currently-inside').textContent = stats.currently_inside;
  document.getElementById('stat-today-income').textContent = `₹${stats.today_income.toLocaleString('en-IN')}`;
  document.getElementById('stat-month-income').textContent = `₹${stats.monthly_income.toLocaleString('en-IN')}`;

  // Update Pending Alert Banner and Badge
  const pendingAlert = document.getElementById('dash-pending-alert');
  const pendingText = document.getElementById('dash-pending-count-text');
  const pendingNavBadge = document.getElementById('pending-nav-badge');

  if (stats.pending_approvals > 0) {
    if (pendingAlert) pendingAlert.style.display = 'block';
    if (pendingText) pendingText.textContent = `${stats.pending_approvals} Pending Payment Verification${stats.pending_approvals > 1 ? 's' : ''}`;
    if (pendingNavBadge) {
      pendingNavBadge.textContent = stats.pending_approvals;
      pendingNavBadge.style.display = 'inline-block';
    }
  } else {
    if (pendingAlert) pendingAlert.style.display = 'none';
    if (pendingNavBadge) pendingNavBadge.style.display = 'none';
  }

  // Recent scans table
  const tbody = document.getElementById('dash-recent-scans-tbody');
  if (tbody) {
    if (res.data.recent_scans && res.data.recent_scans.length > 0) {
      tbody.innerHTML = res.data.recent_scans.map(s => `
        <tr>
          <td><strong>${s.user_name}</strong></td>
          <td>${s.user_mobile}</td>
          <td><span class="badge ${s.meal_session === 'lunch' ? 'badge-warning' : 'badge-info'}">${s.meal_session.toUpperCase()}</span></td>
          <td>${s.check_in_at ? s.check_in_at.split(' ')[1] : '-'}</td>
          <td>${s.check_out_at ? s.check_out_at.split(' ')[1] : '<span style="color:#0ea5e9;">Inside</span>'}</td>
          <td><span style="font-weight:600; color:#3b82f6;">${s.time_spent_text || (s.check_out_at ? 'Completed' : 'Inside (Not checked out)')}</span></td>
          <td><span class="badge badge-success">${s.status}</span></td>
        </tr>
      `).join('');
    } else {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; color:#94a3b8; padding:20px;">No scans recorded today yet.</td></tr>`;
    }
  }

  // Load interactive admin analytics charts
  loadAdminAnalytics();
}

// 2. Load Customers Management
async function loadAdminCustomers() {
  const search = document.getElementById('cust-search-input')?.value.trim() || '';
  const status = document.getElementById('cust-status-filter')?.value || 'all';

  const res = await apiRequest(`/api/admin/customers?search=${encodeURIComponent(search)}&status=${status}`);
  const tbody = document.getElementById('admin-customers-tbody');
  if (!tbody || !res.data.success) return;

  const customers = res.data.customers;
  if (customers.length === 0) {
    tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; color:#94a3b8; padding:24px;">No customer records matching your filter.</td></tr>`;
    return;
  }

  tbody.innerHTML = customers.map(c => `
    <tr>
      <td>
        <strong>${c.name}</strong><br/>
        <small style="color:#64748b;">${c.email}</small>
      </td>
      <td>${c.mobile}</td>
      <td>${c.room_number || '-'}</td>
      <td>
        <span class="badge ${c.membership_status === 'active' ? 'badge-success' : (c.membership_status === 'pending' ? 'badge-warning' : 'badge-neutral')}">
          ${c.membership_status || 'No Plan'}
        </span><br/>
        <small style="color:#64748b;">${c.plan_name || ''}</small>
      </td>
      <td>
        ${c.start_date ? `${c.start_date} to ${c.end_date}` : '-'}
      </td>
      <td>
        <span class="badge ${c.account_status === 'active' ? 'badge-success' : 'badge-danger'}">
          ${c.account_status}
        </span>
      </td>
      <td>
        <button class="btn btn-outline btn-sm" onclick="toggleCustomerStatus(${c.id}, '${c.account_status === 'active' ? 'inactive' : 'active'}')">
          ${c.account_status === 'active' ? 'Deactivate' : 'Activate'}
        </button>
      </td>
    </tr>
  `).join('');
}

async function toggleCustomerStatus(custId, newStatus) {
  if (!confirm(`Are you sure you want to mark this customer as ${newStatus}?`)) return;

  const res = await apiRequest('/api/admin/customers/update-status', 'POST', {
    customer_id: custId,
    status: newStatus
  });

  if (res.data.success) {
    Toast.success(res.data.message);
    loadAdminCustomers();
  } else {
    Toast.error(res.data.message);
  }
}

async function submitAddCustomer(e) {
  if (e) e.preventDefault();
  const name = document.getElementById('add-cust-name').value.trim();
  const email = document.getElementById('add-cust-email').value.trim();
  const mobile = document.getElementById('add-cust-mobile').value.trim();
  const room = document.getElementById('add-cust-room').value.trim();
  const password = document.getElementById('add-cust-password').value.trim() || 'SmartMess@123';

  const res = await apiRequest('/api/admin/customers/add', 'POST', {
    name, email, mobile, room_number: room, password
  });

  if (res.data.success) {
    Toast.success(res.data.message);
    Modal.close('add-customer-modal');
    document.getElementById('add-customer-form').reset();
    loadAdminCustomers();
    loadAdminDashboard();
  } else {
    Toast.error(res.data.message);
  }
}

// 3. Load Memberships Management
async function loadAdminMemberships() {
  const status = document.getElementById('mem-status-filter')?.value || 'all';
  const res = await apiRequest(`/api/admin/memberships?status=${status}`);
  const tbody = document.getElementById('admin-memberships-tbody');
  if (!tbody || !res.data.success) return;

  const memberships = res.data.memberships;
  if (memberships.length === 0) {
    tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; color:#94a3b8; padding:24px;">No membership requests found.</td></tr>`;
    return;
  }

  tbody.innerHTML = memberships.map(m => `
    <tr>
      <td>
        <strong>${m.customer_name}</strong><br/>
        <small style="color:#64748b;">${m.customer_mobile} | ${m.customer_email}</small>
      </td>
      <td><strong>${m.plan_name}</strong></td>
      <td>₹${m.price.toLocaleString('en-IN')}</td>
      <td>${m.start_date} to ${m.end_date}</td>
      <td>
        <span class="badge ${m.status === 'active' ? 'badge-success' : (m.status === 'pending' ? 'badge-warning' : 'badge-danger')}">
          ${m.status.toUpperCase()}
        </span>
      </td>
      <td>
        <span class="badge ${m.payment_status === 'successful' ? 'badge-success' : 'badge-warning'}">
          ${m.payment_status}
        </span>
      </td>
      <td>
        ${m.status === 'pending' ? `
          <button class="btn btn-success btn-sm" onclick="approveMembership(${m.id})">Approve</button>
          <button class="btn btn-danger btn-sm" onclick="rejectMembership(${m.id})">Reject</button>
        ` : `
          <span style="font-size:12px; color:#64748b;">Processed</span>
        `}
      </td>
    </tr>
  `).join('');
}

async function approveMembership(memId) {
  const res = await apiRequest('/api/admin/memberships/approve', 'POST', { membership_id: memId });
  if (res.data.success) {
    Toast.success(res.data.message);
    loadAdminMemberships();
    loadAdminDashboard();
  } else {
    Toast.error(res.data.message);
  }
}

async function rejectMembership(memId) {
  const reason = prompt('Please enter rejection reason:', 'Payment not received or invalid details.');
  if (reason === null) return;

  const res = await apiRequest('/api/admin/memberships/reject', 'POST', {
    membership_id: memId,
    reason: reason
  });

  if (res.data.success) {
    Toast.success(res.data.message);
    loadAdminMemberships();
  } else {
    Toast.error(res.data.message);
  }
}

// Record Offline Membership Modal
async function openRecordOfflineMembershipModal() {
  const custSelect = document.getElementById('offline-mem-cust-select');
  const planSelect = document.getElementById('offline-mem-plan-select');

  // Populate customers
  const custRes = await apiRequest('/api/admin/customers');
  if (custRes.data.success) {
    custSelect.innerHTML = custRes.data.customers.map(c => `
      <option value="${c.id}">${c.name} (${c.mobile})</option>
    `).join('');
  }

  // Populate plans
  const planRes = await apiRequest('/api/customer/membership-plans');
  if (planRes.data.success) {
    planSelect.innerHTML = planRes.data.plans.map(p => `
      <option value="${p.id}">${p.name} - ₹${p.price.toLocaleString('en-IN')}</option>
    `).join('');
  }

  document.getElementById('offline-mem-start-date').value = new Date().toISOString().split('T')[0];
  Modal.open('record-offline-mem-modal');
}

async function submitRecordOfflineMembership(e) {
  if (e) e.preventDefault();
  const userId = document.getElementById('offline-mem-cust-select').value;
  const planId = document.getElementById('offline-mem-plan-select').value;
  const method = document.getElementById('offline-mem-method').value;
  const startDate = document.getElementById('offline-mem-start-date').value;
  const txnRef = document.getElementById('offline-mem-txn-ref').value.trim();

  const res = await apiRequest('/api/admin/memberships/record-offline', 'POST', {
    user_id: userId,
    plan_id: planId,
    payment_method: method,
    start_date: startDate,
    transaction_reference: txnRef
  });

  if (res.data.success) {
    Toast.success(res.data.message);
    Modal.close('record-offline-mem-modal');
    loadAdminMemberships();
    loadAdminDashboard();
  } else {
    Toast.error(res.data.message);
  }
}

// Configure Monthly Price
async function submitConfigureMonthlyPrice(e) {
  if (e) e.preventDefault();
  const price = document.getElementById('config-monthly-price-input').value;
  const res = await apiRequest('/api/admin/memberships/update-config', 'POST', { monthly_price: price });
  if (res.data.success) {
    Toast.success(res.data.message);
    Modal.close('config-price-modal');
  } else {
    Toast.error(res.data.message);
  }
}

// 4. Load Guest Bookings Management
async function loadAdminGuestBookings() {
  const res = await apiRequest('/api/admin/guest-bookings');
  const tbody = document.getElementById('admin-guest-bookings-tbody');
  if (!tbody || !res.data.success) return;

  const bookings = res.data.bookings;
  if (bookings.length === 0) {
    tbody.innerHTML = `<tr><td colspan="6" style="text-align:center; color:#94a3b8; padding:24px;">No guest meal bookings found.</td></tr>`;
    return;
  }

  tbody.innerHTML = bookings.map(b => `
    <tr>
      <td><strong>${b.guest_name}</strong></td>
      <td>${b.guest_mobile}</td>
      <td>${b.booking_date}</td>
      <td><span class="badge ${b.meal_session === 'lunch' ? 'badge-warning' : 'badge-info'}">${b.meal_session.toUpperCase()}</span></td>
      <td>₹${b.price}</td>
      <td><span class="badge ${b.payment_status === 'successful' ? 'badge-success' : 'badge-warning'}">${b.payment_status}</span></td>
    </tr>
  `).join('');
}

async function submitRecordOfflineGuest(e) {
  if (e) e.preventDefault();
  const name = document.getElementById('offline-guest-name').value.trim();
  const mobile = document.getElementById('offline-guest-mobile').value.trim();
  const sessionVal = document.getElementById('offline-guest-session').value;
  const dateVal = document.getElementById('offline-guest-date').value || new Date().toISOString().split('T')[0];
  const method = document.getElementById('offline-guest-method').value;

  const res = await apiRequest('/api/admin/guest-bookings/record-offline', 'POST', {
    guest_name: name,
    guest_mobile: mobile,
    meal_session: sessionVal,
    booking_date: dateVal,
    payment_method: method
  });

  if (res.data.success) {
    Toast.success(res.data.message);
    Modal.close('record-guest-modal');
    document.getElementById('record-guest-form').reset();
    loadAdminGuestBookings();
    loadAdminDashboard();
  } else {
    Toast.error(res.data.message);
  }
}

// 5. Load Menu Management
async function loadAdminMenu() {
  const dateInput = document.getElementById('menu-mgmt-date');
  if (dateInput && !dateInput.value) {
    dateInput.value = new Date().toISOString().split('T')[0];
  }
  const targetDate = dateInput ? dateInput.value : new Date().toISOString().split('T')[0];

  const res = await apiRequest(`/api/admin/menu?date=${targetDate}`);
  if (res.data.success && res.data.menu) {
    const m = res.data.menu;
    document.getElementById('menu-lunch-items').value = m.lunch_items || '';
    document.getElementById('menu-lunch-desc').value = m.lunch_description || '';
    document.getElementById('menu-dinner-items').value = m.dinner_items || '';
    document.getElementById('menu-dinner-desc').value = m.dinner_description || '';
    document.getElementById('menu-published-toggle').checked = Boolean(m.is_published);
  } else {
    document.getElementById('menu-lunch-items').value = '';
    document.getElementById('menu-lunch-desc').value = '';
    document.getElementById('menu-dinner-items').value = '';
    document.getElementById('menu-dinner-desc').value = '';
    document.getElementById('menu-published-toggle').checked = true;
  }
}

async function submitSaveMenu(e) {
  if (e) e.preventDefault();
  const dateVal = document.getElementById('menu-mgmt-date').value;
  const lunchItems = document.getElementById('menu-lunch-items').value.trim();
  const lunchDesc = document.getElementById('menu-lunch-desc').value.trim();
  const dinnerItems = document.getElementById('menu-dinner-items').value.trim();
  const dinnerDesc = document.getElementById('menu-dinner-desc').value.trim();
  const isPublished = document.getElementById('menu-published-toggle').checked;

  const res = await apiRequest('/api/admin/menu/save', 'POST', {
    menu_date: dateVal,
    lunch_items: lunchItems,
    lunch_description: lunchDesc,
    dinner_items: dinnerItems,
    dinner_description: dinnerDesc,
    is_published: isPublished
  });

  if (res.data.success) {
    Toast.success(res.data.message);
  } else {
    Toast.error(res.data.message);
  }
}

// 6. Load Polls Management
async function loadAdminPolls() {
  const res = await apiRequest('/api/admin/polls');
  const container = document.getElementById('admin-polls-container');
  if (!container || !res.data.success) return;

  const polls = res.data.polls;
  if (polls.length === 0) {
    container.innerHTML = `
      <div class="card" style="text-align:center; padding:32px;">
        <p style="color:#94a3b8;">No polls created yet. Click "Create New Poll" to launch one.</p>
      </div>
    `;
    return;
  }

  container.innerHTML = polls.map(p => `
    <div class="card" style="margin-bottom:20px;">
      <div style="display:flex; justify-content:space-between; align-items:flex-start;">
        <div>
          <h3 style="font-size:16px;">${p.title}</h3>
          <p style="font-size:13px; color:#64748b;">${p.description || ''}</p>
        </div>
        <div>
          <span class="badge ${p.status === 'open' ? 'badge-success' : 'badge-danger'}">${p.status.toUpperCase()}</span>
          ${p.status === 'open' ? `
            <button class="btn btn-outline btn-sm" style="margin-left:8px;" onclick="closeAdminPoll(${p.id})">Close Poll</button>
          ` : ''}
        </div>
      </div>

      <div style="margin-top:14px; background:#f8fafc; padding:12px; border-radius:8px;">
        <strong style="font-size:12px; text-transform:uppercase; color:#64748b;">Current Vote Tally:</strong>
        ${p.options.map(opt => `
          <div style="display:flex; justify-content:space-between; font-size:13px; margin-top:4px;">
            <span>• ${opt}</span>
            <strong>${p.vote_counts[opt] || 0} votes</strong>
          </div>
        `).join('')}
      </div>
    </div>
  `).join('');
}

async function submitCreatePoll(e) {
  if (e) e.preventDefault();
  const title = document.getElementById('poll-title').value.trim();
  const desc = document.getElementById('poll-desc').value.trim();
  const opt1 = document.getElementById('poll-opt-1').value.trim();
  const opt2 = document.getElementById('poll-opt-2').value.trim();
  const opt3 = document.getElementById('poll-opt-3').value.trim();
  const defaultChoice = document.getElementById('poll-default-choice').value.trim() || 'Normal Meal';
  const durationDays = document.getElementById('poll-duration').value || 3;

  const options = [opt1, opt2];
  if (opt3) options.push(opt3);

  const res = await apiRequest('/api/admin/polls/create', 'POST', {
    title,
    description: desc,
    options,
    default_choice: defaultChoice,
    duration_days: durationDays
  });

  if (res.data.success) {
    Toast.success(res.data.message);
    Modal.close('create-poll-modal');
    document.getElementById('create-poll-form').reset();
    loadAdminPolls();
  } else {
    Toast.error(res.data.message);
  }
}

async function closeAdminPoll(pollId) {
  if (!confirm('Are you sure you want to close this poll? Voting will stop.')) return;
  const res = await apiRequest('/api/admin/polls/close', 'POST', { poll_id: pollId });
  if (res.data.success) {
    Toast.success(res.data.message);
    loadAdminPolls();
  } else {
    Toast.error(res.data.message);
  }
}

// 7. Load Attendance Management
async function loadAdminAttendance() {
  const dateInput = document.getElementById('att-filter-date');
  if (dateInput && !dateInput.value) {
    dateInput.value = new Date().toISOString().split('T')[0];
  }
  const targetDate = dateInput ? dateInput.value : new Date().toISOString().split('T')[0];
  const sessionVal = document.getElementById('att-filter-session')?.value || 'all';
  const searchVal = document.getElementById('att-search-input')?.value.trim() || '';

  const res = await apiRequest(`/api/admin/attendance?date=${targetDate}&session=${sessionVal}&search=${encodeURIComponent(searchVal)}`);
  const tbody = document.getElementById('admin-attendance-tbody');
  if (!tbody || !res.data.success) return;

  const records = res.data.attendance;
  if (records.length === 0) {
    tbody.innerHTML = `<tr><td colspan="8" style="text-align:center; color:#94a3b8; padding:24px;">No attendance entries found for ${targetDate}.</td></tr>`;
    return;
  }

  tbody.innerHTML = records.map(r => `
    <tr>
      <td><strong>${r.user_name}</strong></td>
      <td>${r.user_mobile}</td>
      <td><span class="badge ${r.meal_session === 'lunch' ? 'badge-warning' : 'badge-info'}">${r.meal_session.toUpperCase()}</span></td>
      <td>${r.check_in_at ? r.check_in_at.split(' ')[1] : '-'}</td>
      <td>${r.check_out_at ? r.check_out_at.split(' ')[1] : '<span style="color:#0ea5e9;">Inside</span>'}</td>
      <td><span style="font-weight:600; color:#3b82f6;">${r.time_spent_text || (r.check_out_at ? 'Completed' : 'Inside (Not checked out)')}</span></td>
      <td><span class="badge badge-success">${r.entry_type}</span></td>
      <td><span class="badge ${r.status === 'checked_in' ? 'badge-warning' : 'badge-info'}">${r.status}</span></td>
    </tr>
  `).join('');
}

function exportAttendanceCSV() {
  const targetDate = document.getElementById('att-filter-date').value || new Date().toISOString().split('T')[0];
  window.location.href = `/api/admin/attendance/export-csv?date=${targetDate}`;
}

// 8. Pending Payment Verifications
async function loadAdminPendingPayments() {
  const tbody = document.getElementById('admin-pending-payments-tbody');
  if (!tbody) return;

  const res = await apiRequest('/api/admin/payments/pending');
  if (!res.data || !res.data.success) return;

  const list = res.data.pending_payments;
  const count = list.length;

  // Update badge and alert banner
  const pendingNavBadge = document.getElementById('pending-nav-badge');
  const pendingAlert = document.getElementById('dash-pending-alert');
  const pendingText = document.getElementById('dash-pending-count-text');

  if (count > 0) {
    if (pendingNavBadge) {
      pendingNavBadge.textContent = count;
      pendingNavBadge.style.display = 'inline-block';
    }
    if (pendingAlert) pendingAlert.style.display = 'block';
    if (pendingText) pendingText.textContent = `${count} Pending Payment Verification${count > 1 ? 's' : ''}`;
  } else {
    if (pendingNavBadge) pendingNavBadge.style.display = 'none';
    if (pendingAlert) pendingAlert.style.display = 'none';
  }

  if (list.length === 0) {
    tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; color:#94a3b8; padding:32px;">✓ All customer payments have been verified. No pending approvals.</td></tr>`;
    return;
  }

  tbody.innerHTML = list.map(p => `
    <tr>
      <td>
        <strong>${p.customer_name}</strong><br/>
        <small style="color:#64748b;">${p.customer_mobile} | Room: ${p.room_number}</small>
      </td>
      <td><strong>${p.service_name}</strong></td>
      <td><strong style="color:var(--primary); font-size:15px;">${p.amount_formatted}</strong></td>
      <td><span class="badge badge-info">${p.method}</span></td>
      <td><code style="font-weight:700; color:#0f172a;">${p.transaction_reference}</code></td>
      <td><small>${p.submitted_at}</small></td>
      <td>
        <div style="display:flex; gap:6px;">
          <button class="btn btn-success btn-sm" onclick="approvePendingPayment(${p.id})">✓ Approve</button>
          <button class="btn btn-danger btn-sm" onclick="openRejectPaymentModal(${p.id}, '${p.customer_name}', '${p.amount_formatted}', '${p.transaction_reference}')">✕ Reject</button>
        </div>
      </td>
    </tr>
  `).join('');
}

async function approvePendingPayment(payId) {
  if (!confirm('Confirm and approve this payment? Admission pass will immediately be activated.')) return;

  const res = await apiRequest('/api/admin/payments/approve', 'POST', { payment_id: payId });
  if (res.data.success) {
    Toast.success(res.data.message || 'Payment approved successfully!');
    loadAdminPendingPayments();
    loadAdminDashboard();
    loadAdminPayments();
    loadAdminMemberships();
  } else {
    Toast.error(res.data.message);
  }
}

function openRejectPaymentModal(payId, custName, amountFormatted, ref) {
  const idInput = document.getElementById('reject-payment-id');
  const nameEl = document.getElementById('reject-modal-cust-name');
  const detailsEl = document.getElementById('reject-modal-details');
  const reasonInput = document.getElementById('reject-payment-reason');

  if (idInput) idInput.value = payId;
  if (nameEl) nameEl.textContent = custName;
  if (detailsEl) detailsEl.textContent = `Amount: ${amountFormatted} | UTR / Ref: ${ref}`;
  if (reasonInput) reasonInput.value = '';

  Modal.open('reject-payment-modal');
}

async function submitRejectPayment(e) {
  if (e) e.preventDefault();
  const payId = document.getElementById('reject-payment-id').value;
  const reason = document.getElementById('reject-payment-reason').value.trim();

  if (!reason) {
    Toast.error('Please enter a rejection reason.');
    return;
  }

  const res = await apiRequest('/api/admin/payments/reject', 'POST', {
    payment_id: parseInt(payId),
    reason: reason
  });

  if (res.data.success) {
    Toast.success(res.data.message || 'Payment rejected.');
    Modal.close('reject-payment-modal');
    loadAdminPendingPayments();
    loadAdminDashboard();
    loadAdminPayments();
    loadAdminMemberships();
  } else {
    Toast.error(res.data.message);
  }
}

// 9. Load Payments & Financial Reports
async function loadAdminPayments() {
  const status = document.getElementById('pay-filter-status')?.value || 'all';
  const method = document.getElementById('pay-filter-method')?.value || 'all';

  const res = await apiRequest(`/api/admin/payments?status=${status}&method=${method}`);
  const tbody = document.getElementById('admin-payments-tbody');
  if (!tbody || !res.data.success) return;

  const payments = res.data.payments;
  if (payments.length === 0) {
    tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; color:#94a3b8; padding:24px;">No payment transactions found.</td></tr>`;
    return;
  }

  tbody.innerHTML = payments.map(p => {
    let statusBadge = `<span class="badge badge-neutral">${p.status}</span>`;
    if (p.status === 'approved' || p.status === 'successful') statusBadge = `<span class="badge badge-success">APPROVED</span>`;
    if (p.status === 'pending_verification' || p.status === 'pending') statusBadge = `<span class="badge badge-warning">PENDING VERIFICATION</span>`;
    if (p.status === 'rejected') statusBadge = `<span class="badge badge-danger">REJECTED</span>`;
    if (p.status === 'refunded') statusBadge = `<span class="badge badge-neutral">REFUNDED</span>`;

    return `
      <tr>
        <td><code>${p.payment_code}</code></td>
        <td>${p.customer_name || 'Walk-in Guest'}</td>
        <td><strong>₹${p.amount.toLocaleString('en-IN')}.00</strong></td>
        <td>${p.method}</td>
        <td><small>${p.transaction_reference || '-'}</small></td>
        <td>${statusBadge}</td>
        <td>
          ${p.status === 'pending_verification' || p.status === 'pending' ? `
            <button class="btn btn-success btn-sm" onclick="approvePendingPayment(${p.id})">Approve</button>
            <button class="btn btn-danger btn-sm" onclick="openRejectPaymentModal(${p.id}, '${p.customer_name || 'Customer'}', '₹${p.amount}', '${p.transaction_reference || '-'}')">Reject</button>
          ` : ''}
          ${p.status === 'approved' || p.status === 'successful' ? `
            <button class="btn btn-outline btn-sm" onclick="refundAdminPayment(${p.id})">Refund</button>
          ` : ''}
        </td>
      </tr>
    `;
  }).join('');
}

async function refundAdminPayment(payId) {
  const reason = prompt('Please enter refund reason:', 'Customer requested refund.');
  if (reason === null) return;

  const res = await apiRequest('/api/admin/payments/refund', 'POST', {
    payment_id: payId,
    reason: reason
  });

  if (res.data.success) {
    Toast.success(res.data.message);
    loadAdminPayments();
    loadAdminFinancialReports();
    loadAdminDashboard();
  } else {
    Toast.error(res.data.message);
  }
}

async function loadAdminFinancialReports() {
  const res = await apiRequest('/api/admin/reports/financial');
  if (!res.data.success) return;

  const summary = res.data.summary;
  document.getElementById('rep-today-inc').textContent = `₹${summary.today.toLocaleString('en-IN')}.00`;
  document.getElementById('rep-week-inc').textContent = `₹${summary.week.toLocaleString('en-IN')}.00`;
  document.getElementById('rep-month-inc').textContent = `₹${summary.month.toLocaleString('en-IN')}.00`;
  document.getElementById('rep-total-inc').textContent = `₹${summary.total_received.toLocaleString('en-IN')}.00`;

  // Breakdown by method
  const methodBox = document.getElementById('rep-method-breakdown');
  if (methodBox) {
    methodBox.innerHTML = res.data.methods.map(m => `
      <div style="display:flex; justify-content:space-between; padding:8px 0; border-bottom:1px solid #f1f5f9; font-size:13px;">
        <span><strong>${m.method}</strong> (${m.cnt} transactions)</span>
        <strong>₹${m.total.toLocaleString('en-IN')}.00</strong>
      </div>
    `).join('');
  }
}

function exportFinancialCSV() {
  window.location.href = '/api/admin/reports/financial/export-csv';
}

// 10. Admin Analytics (Chart.js)
let adminAttendanceChartInstance = null;
let adminIncomeChartInstance = null;
let adminMembershipsChartInstance = null;
let adminGuestChartInstance = null;

async function loadAdminAnalytics() {
  const attCanvas = document.getElementById('admin-attendance-chart');
  const incCanvas = document.getElementById('admin-income-chart');
  const memCanvas = document.getElementById('admin-memberships-chart');
  const guestCanvas = document.getElementById('admin-guest-chart');

  if (!attCanvas && !incCanvas && !memCanvas && !guestCanvas) return;
  if (typeof Chart === 'undefined') return;

  const res = await apiRequest('/api/admin/analytics');
  if (!res.data || !res.data.success) return;

  const data = res.data;
  const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
  const textColor = isDark ? '#cbd5e1' : '#475569';
  const gridColor = isDark ? 'rgba(255,255,255,0.08)' : 'rgba(0,0,0,0.06)';

  // Chart 1: Attendance Trends (Past 14 Days)
  if (attCanvas) {
    if (adminAttendanceChartInstance) adminAttendanceChartInstance.destroy();
    adminAttendanceChartInstance = new Chart(attCanvas, {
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

  // Chart 2: Verified Daily Income (Past 14 Days)
  if (incCanvas) {
    if (adminIncomeChartInstance) adminIncomeChartInstance.destroy();
    adminIncomeChartInstance = new Chart(incCanvas, {
      type: 'line',
      data: {
        labels: data.income.labels,
        datasets: [
          {
            label: 'Memberships (₹)',
            data: data.income.membership,
            borderColor: '#10b981',
            backgroundColor: 'rgba(16, 185, 129, 0.15)',
            borderWidth: 2,
            tension: 0.3,
            fill: true
          },
          {
            label: 'Guest Meals (₹)',
            data: data.income.guest,
            borderColor: '#6366f1',
            backgroundColor: 'rgba(99, 102, 241, 0.15)',
            borderWidth: 2,
            tension: 0.3,
            fill: true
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
          y: { ticks: { color: textColor }, grid: { color: gridColor }, beginAtZero: true }
        }
      }
    });
  }

  // Chart 3: Membership Status Distribution
  if (memCanvas) {
    if (adminMembershipsChartInstance) adminMembershipsChartInstance.destroy();
    const m = data.memberships;
    const totalM = (m.active || 0) + (m.pending || 0) + (m.expired || 0) + (m.rejected || 0);

    adminMembershipsChartInstance = new Chart(memCanvas, {
      type: 'doughnut',
      data: {
        labels: totalM > 0 ? ['Active', 'Pending Verification', 'Expired', 'Rejected'] : ['No Memberships'],
        datasets: [{
          data: totalM > 0 ? [m.active, m.pending, m.expired, m.rejected] : [1],
          backgroundColor: totalM > 0 ? ['#10b981', '#f59e0b', '#94a3b8', '#ef4444'] : ['#cbd5e1'],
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

  // Chart 4: Guest Meal Demand
  if (guestCanvas) {
    if (adminGuestChartInstance) adminGuestChartInstance.destroy();
    const g = data.guest_meals;
    const totalG = (g.lunch || 0) + (g.dinner || 0);

    adminGuestChartInstance = new Chart(guestCanvas, {
      type: 'doughnut',
      data: {
        labels: totalG > 0 ? [`Lunch (${g.lunch})`, `Dinner (${g.dinner})`] : ['No Bookings'],
        datasets: [{
          data: totalG > 0 ? [g.lunch, g.dinner] : [1],
          backgroundColor: totalG > 0 ? ['#f59e0b', '#3b82f6'] : ['#cbd5e1'],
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
