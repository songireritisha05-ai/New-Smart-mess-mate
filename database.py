import sqlite3
import os
import json
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash
from time_utils import now_ist_str, today_ist_str

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'smart_mess.db')

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()

    # 1. Users
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        mobile TEXT UNIQUE NOT NULL,
        password_hash TEXT,
        role TEXT NOT NULL DEFAULT 'customer',
        account_status TEXT NOT NULL DEFAULT 'active',
        room_number TEXT,
        theme_preference TEXT DEFAULT 'light',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')

    # 2. Google Identities
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS google_identities (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER UNIQUE NOT NULL,
        google_subject TEXT UNIQUE NOT NULL,
        email TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    )
    ''')

    # 3. Membership Plans
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS membership_plans (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        code TEXT UNIQUE NOT NULL,
        duration_months INTEGER NOT NULL,
        price REAL NOT NULL,
        description TEXT,
        is_active INTEGER NOT NULL DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')

    # 4. Memberships
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS memberships (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        plan_id INTEGER NOT NULL,
        start_date TEXT NOT NULL,
        end_date TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending_verification',
        payment_status TEXT NOT NULL DEFAULT 'pending_verification',
        approved_by INTEGER,
        approved_at TIMESTAMP,
        rejection_reason TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
        FOREIGN KEY (plan_id) REFERENCES membership_plans(id),
        FOREIGN KEY (approved_by) REFERENCES users(id)
    )
    ''')

    # 5. Guest Bookings
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS guest_bookings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        guest_name TEXT NOT NULL,
        guest_mobile TEXT NOT NULL,
        booking_date TEXT NOT NULL,
        meal_session TEXT NOT NULL,
        price REAL NOT NULL,
        payment_status TEXT NOT NULL DEFAULT 'pending_verification',
        payment_id INTEGER,
        approved_by INTEGER,
        approved_at TIMESTAMP,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL,
        FOREIGN KEY (payment_id) REFERENCES payments(id),
        FOREIGN KEY (approved_by) REFERENCES users(id)
    )
    ''')

    # 6. Payments
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS payments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        payment_code TEXT UNIQUE NOT NULL,
        user_id INTEGER,
        membership_id INTEGER,
        guest_booking_id INTEGER,
        amount REAL NOT NULL,
        currency TEXT NOT NULL DEFAULT 'INR',
        method TEXT NOT NULL DEFAULT 'UPI',
        transaction_reference TEXT,
        provider_payment_id TEXT,
        status TEXT NOT NULL DEFAULT 'pending_verification',
        notes TEXT,
        rejection_reason TEXT,
        verified_by INTEGER,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        verified_at TIMESTAMP,
        refunded_at TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL,
        FOREIGN KEY (membership_id) REFERENCES memberships(id) ON DELETE SET NULL,
        FOREIGN KEY (guest_booking_id) REFERENCES guest_bookings(id) ON DELETE SET NULL,
        FOREIGN KEY (verified_by) REFERENCES users(id)
    )
    ''')

    # 7. Menus
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS menus (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        menu_date TEXT UNIQUE NOT NULL,
        lunch_items TEXT NOT NULL,
        dinner_items TEXT NOT NULL,
        lunch_description TEXT,
        dinner_description TEXT,
        is_published INTEGER NOT NULL DEFAULT 1,
        created_by INTEGER,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (created_by) REFERENCES users(id)
    )
    ''')

    # 8. Polls
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS polls (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        description TEXT,
        options_json TEXT NOT NULL,
        start_time TIMESTAMP NOT NULL,
        end_time TIMESTAMP NOT NULL,
        status TEXT NOT NULL DEFAULT 'open',
        default_choice TEXT NOT NULL DEFAULT 'Normal Meal',
        created_by INTEGER,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (created_by) REFERENCES users(id)
    )
    ''')

    # 9. Poll Votes
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS poll_votes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        poll_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        selected_option TEXT NOT NULL,
        voted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(poll_id, user_id),
        FOREIGN KEY (poll_id) REFERENCES polls(id) ON DELETE CASCADE,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    )
    ''')

    # 10. QR Tokens
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS qr_tokens (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        token_hash TEXT UNIQUE NOT NULL,
        token_value TEXT NOT NULL,
        meal_date TEXT NOT NULL,
        meal_session TEXT NOT NULL,
        purpose TEXT NOT NULL,
        reference_id INTEGER,
        status TEXT NOT NULL DEFAULT 'active',
        is_used INTEGER NOT NULL DEFAULT 0,
        checkin_at TIMESTAMP,
        checkout_at TIMESTAMP,
        expires_at TIMESTAMP NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    )
    ''')

    # 11. Attendance
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS attendance (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        attendance_date TEXT NOT NULL,
        meal_session TEXT NOT NULL,
        check_in_at TIMESTAMP NOT NULL,
        check_out_at TIMESTAMP,
        time_spent_minutes INTEGER,
        time_spent_text TEXT,
        qr_token_id INTEGER,
        entry_type TEXT NOT NULL DEFAULT 'member',
        reference_id INTEGER,
        status TEXT NOT NULL DEFAULT 'checked_in',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(user_id, attendance_date, meal_session),
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
        FOREIGN KEY (qr_token_id) REFERENCES qr_tokens(id)
    )
    ''')

    # 12. Password Resets
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS password_resets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        token TEXT UNIQUE NOT NULL,
        expires_at TIMESTAMP NOT NULL,
        is_used INTEGER NOT NULL DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    )
    ''')

    # 13. Notifications
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS notifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        message TEXT NOT NULL,
        type TEXT NOT NULL DEFAULT 'info',
        is_read INTEGER NOT NULL DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    )
    ''')

    # 14. Audit Logs
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS audit_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        admin_id INTEGER,
        action TEXT NOT NULL,
        target_type TEXT,
        target_id INTEGER,
        details TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (admin_id) REFERENCES users(id)
    )
    ''')

    # 15. System Settings
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS system_settings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        setting_key TEXT UNIQUE NOT NULL,
        setting_value TEXT NOT NULL,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    ''')

    # Create Indexes
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_users_mobile ON users(mobile);')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_memberships_user ON memberships(user_id);')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_memberships_status ON memberships(status);')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_attendance_date ON attendance(attendance_date, meal_session);')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_payments_user ON payments(user_id);')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_payments_status ON payments(status);')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_qr_tokens_hash ON qr_tokens(token_hash);')

    # Run safe schema migrations
    migrate_db(conn)

    conn.commit()
    seed_initial_data(conn)
    conn.close()

def migrate_db(conn):
    """Safely adds missing columns to existing tables without data loss."""
    cursor = conn.cursor()

    def add_col_if_missing(table, column, col_type):
        cursor.execute(f"PRAGMA table_info({table})")
        columns = [row[1] for row in cursor.fetchall()]
        if column not in columns:
            try:
                cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}")
            except Exception as e:
                print(f"Migration notice ({table}.{column}): {e}")

    add_col_if_missing('users', 'theme_preference', "TEXT DEFAULT 'light'")
    add_col_if_missing('payments', 'rejection_reason', "TEXT")
    add_col_if_missing('payments', 'verified_by', "INTEGER")
    add_col_if_missing('guest_bookings', 'approved_by', "INTEGER")
    add_col_if_missing('guest_bookings', 'approved_at', "TIMESTAMP")
    add_col_if_missing('attendance', 'time_spent_minutes', "INTEGER")
    add_col_if_missing('attendance', 'time_spent_text', "TEXT")

def seed_initial_data(conn):
    cursor = conn.cursor()

    # 1. System Settings
    default_settings = [
        ('monthly_plan_price', '2000'),
        ('guest_lunch_price', '80'),
        ('guest_dinner_price', '80'),
        ('mess_name', 'SMART MESS'),
        ('upi_id', 'smartmess@upi'),
        ('upi_qr_image', '/static/images/upi_qr_code.png'),
        ('contact_number', '+91 9876543210'),
        ('address', 'Hostel Mess Complex, Campus Central')
    ]
    for key, val in default_settings:
        cursor.execute('''
            INSERT OR IGNORE INTO system_settings (setting_key, setting_value)
            VALUES (?, ?)
        ''', (key, val))

    # 2. Membership Plans
    default_plans = [
        ('Monthly Membership', 'monthly', 1, 2000.0, 'Access to delicious Lunch & Dinner daily for 1 full month with flexible options.'),
        ('Quarterly Membership', 'quarterly', 3, 4500.0, '3 Months complete Mess access with priority service (Save ₹1,500).'),
        ('Half-Yearly Membership', 'half_yearly', 6, 8000.0, '6 Months hassle-free daily Lunch & Dinner access (Save ₹4,000).'),
        ('Yearly Membership', 'yearly', 12, 15000.0, 'Complete 12 Months annual VIP Mess membership (Best Value).')
    ]
    for name, code, duration, price, desc in default_plans:
        cursor.execute('''
            INSERT OR IGNORE INTO membership_plans (name, code, duration_months, price, description)
            VALUES (?, ?, ?, ?, ?)
        ''', (name, code, duration, price, desc))

    # 3. Default Admin Account
    cursor.execute('SELECT id FROM users WHERE email = ?', ('admin@smartmess.com',))
    admin_exists = cursor.fetchone()
    if not admin_exists:
        admin_pass = generate_password_hash('Admin@12345')
        cursor.execute('''
            INSERT INTO users (name, email, mobile, password_hash, role, account_status)
            VALUES (?, ?, ?, ?, 'admin', 'active')
        ''', ('Smart Mess Administrator', 'admin@smartmess.com', '9876543210', admin_pass))
        admin_id = cursor.lastrowid
    else:
        admin_id = admin_exists['id']

    # 4. Default Sample Customer Account
    cursor.execute('SELECT id FROM users WHERE email = ?', ('customer@smartmess.com',))
    cust_exists = cursor.fetchone()
    if not cust_exists:
        cust_pass = generate_password_hash('Customer@123')
        cursor.execute('''
            INSERT INTO users (name, email, mobile, password_hash, role, account_status, room_number)
            VALUES (?, ?, ?, ?, 'customer', 'active', 'Room 304, Block B')
        ''', ('Rahul Sharma', 'customer@smartmess.com', '9123456789', cust_pass))
        cust_id = cursor.lastrowid

        # Give sample active membership with verified payment for demonstration
        today = datetime.now()
        start_date = today.strftime('%Y-%m-%d')
        end_date = (today + timedelta(days=30)).strftime('%Y-%m-%d')
        cursor.execute('''
            INSERT INTO memberships (user_id, plan_id, start_date, end_date, status, payment_status, approved_by, approved_at)
            VALUES (?, 1, ?, ?, 'active', 'approved', ?, CURRENT_TIMESTAMP)
        ''', (cust_id, start_date, end_date, admin_id))
        mem_id = cursor.lastrowid

        # Record payment as approved
        pay_code = f"PAY-{today.strftime('%Y%m%d')}-0001"
        cursor.execute('''
            INSERT INTO payments (payment_code, user_id, membership_id, amount, method, transaction_reference, status, verified_by, verified_at)
            VALUES (?, ?, ?, 2000.0, 'UPI', 'UPI/REF/984729104', 'approved', ?, CURRENT_TIMESTAMP)
        ''', (pay_code, cust_id, mem_id, admin_id))

        cursor.execute('''
            INSERT INTO notifications (user_id, title, message, type)
            VALUES (?, 'Welcome to SMART MESS', 'Your Monthly Membership is Active and Approved! You can now generate your Daily Meal Entry QR pass.', 'success')
        ''', (cust_id,))

    # 5. Today's Menu
    today_str = today_ist_str()
    cursor.execute('SELECT id FROM menus WHERE menu_date = ?', (today_str,))
    if not cursor.fetchone():
        cursor.execute('''
            INSERT INTO menus (menu_date, lunch_items, dinner_items, lunch_description, dinner_description, is_published, created_by)
            VALUES (?, ?, ?, ?, ?, 1, ?)
        ''', (
            today_str,
            "Paneer Butter Masala, Dal Tadka, Jeera Rice, Tawa Phulka (4 pcs), Fresh Cucumber Salad, Gulab Jamun",
            "Special Mix Veg Curry, Dal Makhani, Steamed Rice, Butter Roti, Roasted Papad, Moong Dal Halwa",
            "Fresh cottage cheese in rich tomato-butter gravy with aromatic cumin rice.",
            "Slow-cooked black lentils with whole spices and soft butter rotis.",
            admin_id
        ))

    # 6. Sample Active Poll
    cursor.execute('SELECT id FROM polls WHERE status = "open"')
    if not cursor.fetchone():
        start_t = now_ist_str()
        end_t = (datetime.now() + timedelta(days=5)).strftime('%Y-%m-%d %H:%M:%S')
        poll_options = json.dumps([
            "Sunday Special Veg Feast (Paneer Tikka + Biryani)",
            "Special South Indian Thali (Masala Dosa + Vada + Payasam)",
            "Regular Balanced Meal"
        ])
        cursor.execute('''
            INSERT INTO polls (title, description, options_json, start_time, end_time, status, default_choice, created_by)
            VALUES (?, ?, ?, ?, ?, 'open', ?, ?)
        ''', (
            "Upcoming Weekend Special Menu Poll",
            "Vote for your favorite menu for this Sunday's lunch! Majority votes will decide the mess menu.",
            poll_options,
            start_t,
            end_t,
            "Regular Balanced Meal",
            admin_id
        ))

    conn.commit()

if __name__ == '__main__':
    print("Initializing SMART MESS database...")
    init_db()
    print("Database initialized successfully at:", DB_PATH)
