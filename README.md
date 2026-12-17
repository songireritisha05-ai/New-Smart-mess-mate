# 🍽️ SMART MESS MANAGEMENT SYSTEM

A complete, professional, responsive, and fully functional full-stack web application for automated hostel and mess dining management.

---

## 🌟 Highlights & Architecture

- **Visual Theme & Identity**: Professional, modern UI styled with primary accent `#3157d5` and dark sidebar `#17213d`, responsive cards, tables, badges, and modals.
- **Backend**: Python 3.12 with Flask, session encryption, Werkzeug PBKDF2 password hashing, and clean RESTful API architecture.
- **Database**: SQLite (production-upgradeable to PostgreSQL), foreign key constraints, indexes, transaction boundaries, and automatic initial seeding.
- **Role-Based Access Control**: Strict segregation between **Customer** and **Admin** permissions, authentication flows, and dashboards.
- **Official Google Identity Services**: Ready for Google Sign-In with backend token verification (`google-auth`).
- **Dynamic Entry QR Pass**: Cryptographic unpredictable token (`secrets.token_urlsafe(24)`), dynamic high-res QR code, valid only for approved active members or paid guest bookings.
- **Live Camera QR Scanner**: Admin camera scanner powered by `html5-qrcode`. Supports webcams, phone cameras, real-time 1st-scan check-in, 2nd-scan check-out, rapid scan debounce/cooldown protection, audio feedback via Web Audio API, and manual token entry fallback.
- **Meal Preference Polls**: Democratic student polling (e.g., Weekend Specials) with 1-vote-per-user restriction, live percentages, and admin closing logic.
- **Daily Dining Menu**: Chef-controlled daily menu for Lunch & Dinner with item descriptions and publishing toggle.
- **Financial Reports & CSV Exports**: Audited payment records, breakdown by channel (Cash, UPI, Gateway), net received revenue, 1-click CSV download for attendance and payments, and print stylesheets.

---

## 📁 Project Structure

```
smart_mess_system/
├── app.py                     # Main Flask entrypoint, routes, and RESTful APIs
├── database.py                # Database schema, foreign keys, constraints, and initial seeds
├── auth.py                    # Registration, hashing, sessions, Google OAuth, password reset
├── qr_service.py              # QR generation, cryptographic tokens, check-in/out logic
├── smart_mess.db              # Persistent SQLite database file
├── requirements.txt           # Python backend dependencies
├── .env.example               # Environment variables template
├── .env                       # Local environment configuration
├── static/
│   ├── css/
│   │   ├── style.css          # Theme styles (#3157d5 accent, #17213d sidebar, layout)
│   │   └── scanner.css        # Live camera viewfinder, animations, and scan feedback
│   └── js/
│       ├── app.js             # Global utilities, toasts, audio synth, navigation, modals
│       ├── auth.js            # Customer & Admin login, registration, Google GIS
│       ├── customer.js        # Customer portal (Dashboard, Plans, Guest, Menu, Polls, QR)
│       ├── admin.js           # Admin portal (Stats, Approvals, Offline entry, Reports)
│       └── scanner.js         # Camera QR scanning engine and check-in/out handler
├── templates/
│   ├── index.html             # Centered login portal (Customer & Admin tabs)
│   ├── customer.html          # Customer portal (8 sidebar views)
│   ├── admin.html             # Admin portal (10 sidebar views & camera scanner)
│   └── reset_password.html    # Password reset token confirmation page
└── tests/
    └── test_system.py         # Automated test suite (15 test cases, 100% passing)
```

---

## 🚀 Quick Start & How to Run

### Step 1: Navigate to the Project Folder
Open PowerShell or Command Prompt:
```powershell
cd C:\Users\Diptesh\Desktop\smart_mess_system
```

### Step 2: Activate the Virtual Environment
```powershell
.\venv\Scripts\Activate.ps1
```
*(Or in Command Prompt: `.\venv\Scripts\activate.bat`)*

### Step 3: Install Dependencies (Already installed)
```powershell
pip install -r requirements.txt
```

### Step 4: Run the Application
```powershell
python app.py
```

Open your browser and navigate to:
👉 **`http://127.0.0.1:5000`**

---

## 🔑 Default Login Credentials

### 🛡️ Administrator Account
- **Portal Tab**: Admin Portal
- **Email**: `admin@smartmess.com`
- **Password**: `Admin@12345`
- **Capabilities**: Approve memberships, view live camera scanner, manage menu, create polls, view financial reports, export attendance CSV.

### 👤 Sample Customer Account
- **Portal Tab**: Customer Portal
- **Email**: `customer@smartmess.com` *(or Mobile: `9123456789`)*
- **Password**: `Customer@123`
- **Capabilities**: Active Monthly Plan, view today's entry QR pass, vote in meal polls, check today's menu, view attendance history.

### 📝 New Customer Registration
You can also click **"Create a new account"** on the login page to register with your own details.

---

## 🌐 Google Authentication Setup (Official Google Identity Services)

To enable "Continue with Google":

1. Go to the [Google Cloud Console](https://console.cloud.google.com/).
2. Create a new project (e.g. `Smart Mess Management`).
3. Navigate to **APIs & Services > Credentials**.
4. Click **Create Credentials > OAuth Client ID**.
5. Application Type: **Web application**.
6. Under **Authorized JavaScript origins**, add:
   - `http://127.0.0.1:5000`
   - `http://localhost:5000`
7. Under **Authorized redirect URIs**, add:
   - `http://127.0.0.1:5000`
   - `http://localhost:5000`
8. Copy your **Client ID** (e.g. `xxxxxxxxxxxx-xxxxxxxx.apps.googleusercontent.com`).
9. Open `.env` in the `smart_mess_system` folder and update:
   ```env
   GOOGLE_CLIENT_ID=your_actual_client_id_here.apps.googleusercontent.com
   ```
10. Restart `app.py`. The official Google Sign-In button will render seamlessly!

---

## 💳 Payment Gateway Setup (Optional Online Gateway)

For simulated testing, selecting **Online Payment Gateway** provides instant verification and marks the membership or guest meal booking as verified.

To connect with live Razorpay or UPI payment gateways:
1. Obtain your Key ID and Secret from your Razorpay Dashboard.
2. In `.env`, add:
   ```env
   PAYMENT_GATEWAY_KEY=rzp_live_xxxxxxxxxx
   PAYMENT_GATEWAY_SECRET=xxxxxxxxxxxxxxxxxxxx
   ```
3. For offline cash or UPI payments, customers enter their UPI UTR / reference, and administrators verify the payment with 1-click under **Payment & Income Reports**.

---

## 🧪 Automated Testing

To run the complete test suite:
```powershell
.\venv\Scripts\python.exe -m unittest tests/test_system.py
```

### Test Coverage (15/15 Passed):
- ✅ Customer registration & duplicate validation
- ✅ Duplicate email & mobile rejection
- ✅ Correct and incorrect password authentication
- ✅ Admin login & role authorization
- ✅ Customer route protection from admin portal
- ✅ Password reset token creation & secure consumption
- ✅ Membership plan listing & dynamic price configuration
- ✅ Guest meal booking & payment status verification
- ✅ Daily menu publishing and customer viewing
- ✅ Poll creation, voting, and 1-vote-per-user restriction
- ✅ QR code pass generation with cryptographic tokens
- ✅ 1st Scan Check-in & 2nd Scan Check-out logic
- ✅ Rapid scan debounce / cooldown protection
- ✅ Invalid QR token rejection
- ✅ Financial reports, attendance metrics & CSV exports

---

## 🔒 Security Best Practices Implemented

- Passwords hashed using PBKDF2 with SHA-256 (Werkzeug Security).
- Role-based decorators (`@login_required`, `@admin_required`, `@customer_required`).
- Cryptographically unpredictable tokens (`secrets.token_urlsafe`) with hash verification.
- Cooldown protection against camera QR replay attacks.
- SQL injection protection using parameterized SQLite queries.
- CSRF-safe JSON REST APIs with HttpOnly SameSite session cookies.
- No plaintext credentials or secrets in source code.
