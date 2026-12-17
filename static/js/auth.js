/**
 * SMART MESS MANAGEMENT SYSTEM — AUTHENTICATION CLIENT
 * Handles Customer Login, Admin Login, Customer Registration, Google OAuth, and Forgot Password
 */

document.addEventListener('DOMContentLoaded', () => {
  initAuthTabs();
  initPasswordToggles();
  initGoogleAuth();
});

// Toggle between Customer Login and Admin Login
function initAuthTabs() {
  const customerTabBtn = document.getElementById('tab-customer');
  const adminTabBtn = document.getElementById('tab-admin');
  const customerFormBox = document.getElementById('customer-login-box');
  const adminFormBox = document.getElementById('admin-login-box');
  const registerBox = document.getElementById('register-box');
  const forgotBox = document.getElementById('forgot-box');

  if (!customerTabBtn || !adminTabBtn) return;

  customerTabBtn.addEventListener('click', () => {
    customerTabBtn.classList.add('active');
    adminTabBtn.classList.remove('active');
    customerFormBox.style.display = 'block';
    adminFormBox.style.display = 'none';
    if (registerBox) registerBox.style.display = 'none';
    if (forgotBox) forgotBox.style.display = 'none';
  });

  adminTabBtn.addEventListener('click', () => {
    adminTabBtn.classList.add('active');
    customerTabBtn.classList.remove('active');
    adminFormBox.style.display = 'block';
    customerFormBox.style.display = 'none';
    if (registerBox) registerBox.style.display = 'none';
    if (forgotBox) forgotBox.style.display = 'none';
  });
}

// Password Show/Hide Toggle
function initPasswordToggles() {
  document.querySelectorAll('.password-toggle-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const targetId = btn.dataset.target;
      const input = document.getElementById(targetId);
      if (!input) return;
      if (input.type === 'password') {
        input.type = 'text';
        btn.textContent = '🔒 Hide';
      } else {
        input.type = 'password';
        btn.textContent = '👁 Show';
      }
    });
  });
}

// Show Register Box
function showRegisterView() {
  document.getElementById('customer-login-box').style.display = 'none';
  document.getElementById('admin-login-box').style.display = 'none';
  document.getElementById('forgot-box').style.display = 'none';
  document.getElementById('register-box').style.display = 'block';
}

// Show Forgot Password Box
function showForgotView() {
  document.getElementById('customer-login-box').style.display = 'none';
  document.getElementById('admin-login-box').style.display = 'none';
  document.getElementById('register-box').style.display = 'none';
  document.getElementById('forgot-box').style.display = 'block';
}

// Back to Customer Login Box
function showCustomerLoginView() {
  document.getElementById('register-box').style.display = 'none';
  document.getElementById('forgot-box').style.display = 'none';
  document.getElementById('admin-login-box').style.display = 'none';
  document.getElementById('customer-login-box').style.display = 'block';
  document.getElementById('tab-customer').classList.add('active');
  document.getElementById('tab-admin').classList.remove('active');
}

// Customer Login Submission
async function handleCustomerLogin(e) {
  e.preventDefault();
  const identifier = document.getElementById('cust-identifier').value.trim();
  const password = document.getElementById('cust-password').value;

  if (!identifier || !password) {
    Toast.error('Please enter your email/mobile and password.');
    return;
  }

  const submitBtn = document.getElementById('cust-login-btn');
  submitBtn.disabled = true;
  submitBtn.textContent = 'Signing in...';

  const res = await apiRequest('/api/auth/login', 'POST', {
    identifier,
    password,
    role: 'customer'
  });

  submitBtn.disabled = false;
  submitBtn.textContent = 'Login to Dashboard';

  if (res.data.success) {
    Toast.success(res.data.message || 'Login successful!');
    setTimeout(() => {
      window.location.href = '/customer';
    }, 600);
  } else {
    Toast.error(res.data.message || 'Login failed.');
  }
}

// Admin Login Submission
async function handleAdminLogin(e) {
  e.preventDefault();
  const identifier = document.getElementById('admin-email').value.trim();
  const password = document.getElementById('admin-password').value;

  if (!identifier || !password) {
    Toast.error('Please enter admin email and password.');
    return;
  }

  const submitBtn = document.getElementById('admin-login-btn');
  submitBtn.disabled = true;
  submitBtn.textContent = 'Verifying credentials...';

  const res = await apiRequest('/api/auth/login', 'POST', {
    identifier,
    password,
    role: 'admin'
  });

  submitBtn.disabled = false;
  submitBtn.textContent = 'Sign In to Admin Portal';

  if (res.data.success) {
    Toast.success('Admin authentication verified!');
    setTimeout(() => {
      window.location.href = '/admin';
    }, 600);
  } else {
    Toast.error(res.data.message || 'Admin authentication failed.');
  }
}

// Customer Registration Submission
async function handleRegister(e) {
  e.preventDefault();
  const name = document.getElementById('reg-name').value.trim();
  const email = document.getElementById('reg-email').value.trim();
  const mobile = document.getElementById('reg-mobile').value.trim();
  const room = document.getElementById('reg-room').value.trim();
  const password = document.getElementById('reg-password').value;
  const confirm = document.getElementById('reg-confirm').value;

  if (!name || !email || !mobile || !password) {
    Toast.error('Please fill in all required fields.');
    return;
  }

  if (password !== confirm) {
    Toast.error('Passwords do not match.');
    return;
  }

  const submitBtn = document.getElementById('reg-submit-btn');
  submitBtn.disabled = true;
  submitBtn.textContent = 'Registering account...';

  const res = await apiRequest('/api/auth/register', 'POST', {
    name,
    email,
    mobile,
    room_number: room,
    password,
    confirm_password: confirm
  });

  submitBtn.disabled = false;
  submitBtn.textContent = 'Complete Registration';

  if (res.data.success) {
    Toast.success(res.data.message || 'Registration successful!');
    document.getElementById('register-form').reset();
    setTimeout(() => {
      showCustomerLoginView();
      document.getElementById('cust-identifier').value = email;
    }, 1200);
  } else {
    Toast.error(res.data.message || 'Registration failed.');
  }
}

// Forgot Password Request
async function handleForgotPassword(e) {
  e.preventDefault();
  const identifier = document.getElementById('forgot-identifier').value.trim();

  if (!identifier) {
    Toast.error('Please enter your email or mobile.');
    return;
  }

  const submitBtn = document.getElementById('forgot-submit-btn');
  submitBtn.disabled = true;
  submitBtn.textContent = 'Generating instructions...';

  const res = await apiRequest('/api/auth/forgot-password', 'POST', { identifier });

  submitBtn.disabled = false;
  submitBtn.textContent = 'Request Reset Link';

  if (res.data.success) {
    Toast.success(res.data.message);
    const resultBox = document.getElementById('forgot-result-box');
    if (resultBox && res.data.dev_reset_url) {
      resultBox.style.display = 'block';
      resultBox.innerHTML = `
        <div style="background:#eff6ff; border:1px solid #93c5fd; padding:12px; border-radius:8px; font-size:13px; margin-top:14px;">
          <strong>Local Development Password Reset Link:</strong><br/>
          <a href="${res.data.dev_reset_url}" style="word-break:break-all; font-weight:600; color:#1d4ed8;">${window.location.origin}${res.data.dev_reset_url}</a>
        </div>
      `;
    }
  } else {
    Toast.error(res.data.message || 'Unable to process request.');
  }
}

// Google Identity Services Setup
function initGoogleAuth() {
  const clientId = window.GOOGLE_CLIENT_ID || '';
  const googleBtnContainer = document.getElementById('g_id_signin');

  if (clientId && typeof google !== 'undefined' && google.accounts && google.accounts.id) {
    try {
      google.accounts.id.initialize({
        client_id: clientId,
        callback: handleGoogleCredentialResponse,
        auto_select: false
      });
      google.accounts.id.renderButton(
        googleBtnContainer,
        { theme: 'outline', size: 'large', width: '100%', text: 'continue_with' }
      );
    } catch (err) {
      console.warn('Google Identity initialization error:', err);
    }
  }
}

// Google Credential Callback
async function handleGoogleCredentialResponse(response) {
  if (!response || !response.credential) {
    Toast.error('Google Sign-In was cancelled or failed.');
    return;
  }

  Toast.info('Verifying Google credentials with mess backend...');

  const res = await apiRequest('/api/auth/google', 'POST', {
    id_token: response.credential
  });

  if (res.data.success) {
    Toast.success(res.data.message || 'Google authentication verified!');
    setTimeout(() => {
      window.location.href = '/customer';
    }, 600);
  } else {
    Toast.error(res.data.message || 'Google sign-in failed.');
  }
}

// Fallback click handler if official Google GIS button is clicked when Client ID is empty
function handleGooglePlaceholderClick() {
  const clientId = window.GOOGLE_CLIENT_ID || '';
  if (!clientId) {
    Toast.warning('Google Client ID is not configured yet in .env. Please configure GOOGLE_CLIENT_ID or use standard Customer Login.', 6000);
  }
}
