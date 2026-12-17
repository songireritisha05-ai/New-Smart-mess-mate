/**
 * SMART MESS MANAGEMENT SYSTEM — ADMIN CAMERA QR SCANNER
 * Powered by Html5Qrcode with continuous scan, audio alerts, and manual fallback
 */

let html5QrCode = null;
let isScannerActive = false;
let lastScannedToken = null;
let lastScanTimestamp = 0;
const SCAN_COOLDOWN_MS = 4000; // 4 seconds debounce per token

window.initQrScanner = async function() {
  const readerElement = document.getElementById('reader');
  if (!readerElement) return;

  // Populate cameras
  try {
    if (typeof Html5Qrcode !== 'undefined') {
      const devices = await Html5Qrcode.getCameras();
      const select = document.getElementById('camera-select');
      if (select && devices && devices.length > 0) {
        select.innerHTML = devices.map(d => `<option value="${d.id}">${d.label || 'Camera ' + d.id}</option>`).join('');
      }
    }
  } catch (err) {
    console.warn('Camera enumeration error:', err);
  }
};

window.startCameraScanner = async function() {
  if (isScannerActive) return;

  if (typeof Html5Qrcode === 'undefined') {
    Toast.error('QR Scanner library not loaded. Check internet connection or use manual entry.');
    return;
  }

  const cameraId = document.getElementById('camera-select')?.value;
  html5QrCode = new Html5Qrcode('reader');

  const config = {
    fps: 10,
    qrbox: { width: 250, height: 250 },
    aspectRatio: 1.0
  };

  try {
    const cameraParam = cameraId ? { deviceId: { exact: cameraId } } : { facingMode: "environment" };

    await html5QrCode.start(
      cameraParam,
      config,
      onQrCodeSuccess,
      onQrCodeError
    );

    isScannerActive = true;
    document.getElementById('start-scanner-btn').style.display = 'none';
    document.getElementById('stop-scanner-btn').style.display = 'inline-flex';
    document.getElementById('scanner-overlay').style.display = 'block';
    Toast.success('Camera scanner activated. Point at customer QR pass.');
  } catch (err) {
    console.error('Failed to start camera:', err);
    Toast.error('Camera permission denied or camera not found. Please enable camera permissions or use manual entry.');
  }
};

window.stopCameraScanner = async function() {
  if (!isScannerActive || !html5QrCode) return;

  try {
    await html5QrCode.stop();
    html5QrCode.clear();
    isScannerActive = false;
    document.getElementById('start-scanner-btn').style.display = 'inline-flex';
    document.getElementById('stop-scanner-btn').style.display = 'none';
    document.getElementById('scanner-overlay').style.display = 'none';
    Toast.info('Camera scanner stopped.');
  } catch (err) {
    console.error('Failed to stop camera:', err);
  }
};

// Scan detected by camera
async function onQrCodeSuccess(decodedText, decodedResult) {
  const now = Date.now();
  // Prevent rapid multi-reads of the exact same token
  if (decodedText === lastScannedToken && (now - lastScanTimestamp) < SCAN_COOLDOWN_MS) {
    return;
  }

  lastScannedToken = decodedText;
  lastScanTimestamp = now;

  await handleQrTokenSubmission(decodedText);
}

function onQrCodeError(errorMessage) {
  // Silent frame scan errors are normal while searching for QR
}

// Common token processor (used by both camera and manual entry)
async function handleQrTokenSubmission(token) {
  token = (token || '').trim();
  if (!token) {
    Toast.error('Please enter or scan a valid token.');
    return;
  }

  const resultCard = document.getElementById('scan-result-card');
  resultCard.className = 'scan-result-card';
  resultCard.style.display = 'none';

  const res = await apiRequest('/api/admin/scan-qr', 'POST', { token });

  if (res.data.success) {
    const action = res.data.action;
    const user = res.data.user;

    if (action === 'check_in') {
      Sound.playCheckIn();
      resultCard.className = 'scan-result-card success-checkin';
      resultCard.innerHTML = `
        <div class="scan-result-header">
          <span style="font-size:24px;">✅</span>
          <div>
            <div style="font-size:16px; font-weight:800; color:#065f46;">CHECK-IN SUCCESS</div>
            <div style="font-size:13px; font-weight:normal; color:#047857;">Customer admitted to ${user.meal_session}</div>
          </div>
        </div>
        <div class="scan-result-details">
          <div><span>Customer Name:</span> <strong>${user.name}</strong></div>
          <div><span>Mobile:</span> <strong>${user.mobile}</strong></div>
          <div><span>Room:</span> <strong>${user.room}</strong></div>
          <div><span>Pass Type:</span> <strong>${user.entry_type}</strong></div>
          <div><span>Meal Session:</span> <strong>${user.meal_session}</strong></div>
          <div><span>Check-In Time:</span> <strong>${user.check_in_at.split(' ')[1]}</strong></div>
        </div>
      `;
      Toast.success(`Check-In: Welcome ${user.name}!`);
    } else if (action === 'check_out') {
      Sound.playCheckOut();
      resultCard.className = 'scan-result-card success-checkout';
      resultCard.innerHTML = `
        <div class="scan-result-header">
          <span style="font-size:24px;">👋</span>
          <div>
            <div style="font-size:16px; font-weight:800; color:#1e40af;">CHECK-OUT SUCCESS</div>
            <div style="font-size:13px; font-weight:normal; color:#1d4ed8;">Customer checked out from ${user.meal_session}</div>
          </div>
        </div>
        <div class="scan-result-details">
          <div><span>Customer Name:</span> <strong>${user.name}</strong></div>
          <div><span>Mobile:</span> <strong>${user.mobile}</strong></div>
          <div><span>Check-In Time:</span> <strong>${user.check_in_at.split(' ')[1]}</strong></div>
          <div><span>Check-Out Time:</span> <strong>${user.check_out_at.split(' ')[1]}</strong></div>
        </div>
      `;
      Toast.info(`Check-Out: Good day ${user.name}!`);
    }

    // Refresh dashboard and attendance tables if visible
    if (window.loadAdminDashboard) loadAdminDashboard();
    if (window.loadAdminAttendance) loadAdminAttendance();
  } else {
    // Rejected scan
    Sound.playError();
    if (res.data.cooldown) {
      resultCard.className = 'scan-result-card scan-cooldown';
      resultCard.innerHTML = `
        <div class="scan-result-header">
          <span style="font-size:22px;">⏳</span>
          <div style="font-size:15px; font-weight:700;">DUPLICATE SCAN COOLDOWN</div>
        </div>
        <p style="font-size:13px;">${res.data.message}</p>
      `;
    } else {
      resultCard.className = 'scan-result-card scan-error';
      resultCard.innerHTML = `
        <div class="scan-result-header">
          <span style="font-size:22px;">❌</span>
          <div style="font-size:15px; font-weight:700;">ADMISSION REJECTED</div>
        </div>
        <p style="font-size:13px;">${res.data.message}</p>
      `;
      Toast.error(res.data.message);
    }
  }
}

// Manual Token Entry Handler
window.handleManualTokenSubmit = async function(e) {
  if (e) e.preventDefault();
  const input = document.getElementById('manual-token-input');
  if (!input) return;
  const token = input.value.trim();
  await handleQrTokenSubmission(token);
  input.value = '';
};
