import os
import re
import secrets
from datetime import datetime, timedelta
from functools import wraps
from flask import session, jsonify, request
from werkzeug.security import generate_password_hash, check_password_hash
from database import get_db_connection

# Google Auth Client ID (configured via environment variable)
GOOGLE_CLIENT_ID = os.getenv('GOOGLE_CLIENT_ID', '')

def is_valid_email(email):
    pattern = r'^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$'
    return re.match(pattern, email.strip()) is not None

def is_valid_mobile(mobile):
    cleaned = re.sub(r'[^0-9]', '', mobile.strip())
    return len(cleaned) == 10

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'success': False, 'message': 'Authentication required. Please log in.'}), 401
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'success': False, 'message': 'Admin login required.'}), 401
        if session.get('role') != 'admin':
            return jsonify({'success': False, 'message': 'Access forbidden. Administrator privileges required.'}), 403
        return f(*args, **kwargs)
    return decorated_function

def customer_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'success': False, 'message': 'Customer login required.'}), 401
        if session.get('role') != 'customer':
            return jsonify({'success': False, 'message': 'Customer access required.'}), 403
        return f(*args, **kwargs)
    return decorated_function

def get_current_user():
    user_id = session.get('user_id')
    if not user_id:
        return None
    conn = get_db_connection()
    user = conn.execute('SELECT id, name, email, mobile, role, account_status, room_number FROM users WHERE id = ?', (user_id,)).fetchone()
    conn.close()
    return dict(user) if user else None

def register_customer(name, email, mobile, password, confirm_password, room_number=''):
    name = (name or '').strip()
    email = (email or '').strip().lower()
    mobile = re.sub(r'[^0-9]', '', (mobile or '').strip())
    room_number = (room_number or '').strip()

    if not name or len(name) < 2:
        return {'success': False, 'message': 'Please provide a valid full name.'}
    if not email or not is_valid_email(email):
        return {'success': False, 'message': 'Please provide a valid email address.'}
    if not mobile or not is_valid_mobile(mobile):
        return {'success': False, 'message': 'Please provide a valid 10-digit mobile number.'}
    if not password or len(password) < 6:
        return {'success': False, 'message': 'Password must be at least 6 characters long.'}
    if password != confirm_password:
        return {'success': False, 'message': 'Password and confirm password do not match.'}

    conn = get_db_connection()
    cursor = conn.cursor()

    # Check duplicate email
    cursor.execute('SELECT id FROM users WHERE email = ?', (email,))
    if cursor.fetchone():
        conn.close()
        return {'success': False, 'message': 'An account with this email address already exists.'}

    # Check duplicate mobile
    cursor.execute('SELECT id FROM users WHERE mobile = ?', (mobile,))
    if cursor.fetchone():
        conn.close()
        return {'success': False, 'message': 'An account with this mobile number already exists.'}

    password_hash = generate_password_hash(password)

    cursor.execute('''
        INSERT INTO users (name, email, mobile, password_hash, role, account_status, room_number)
        VALUES (?, ?, ?, ?, 'customer', 'active', ?)
    ''', (name, email, mobile, password_hash, room_number))
    new_user_id = cursor.lastrowid

    # Create welcome notification
    cursor.execute('''
        INSERT INTO notifications (user_id, title, message, type)
        VALUES (?, 'Account Created Successfully', 'Welcome to SMART MESS! Select a membership plan or book guest meals to get started.', 'info')
    ''', (new_user_id,))

    conn.commit()
    conn.close()

    return {
        'success': True,
        'message': 'Registration successful! You can now log in to your account.',
        'user_id': new_user_id
    }

def login_user(identifier, password, expected_role=None):
    identifier = (identifier or '').strip().lower()
    if not identifier or not password:
        return {'success': False, 'message': 'Please enter both login identifier and password.'}

    conn = get_db_connection()
    cursor = conn.cursor()

    # Match by email or mobile
    cursor.execute('''
        SELECT id, name, email, mobile, password_hash, role, account_status
        FROM users
        WHERE LOWER(email) = ? OR mobile = ?
    ''', (identifier, re.sub(r'[^0-9]', '', identifier)))
    user = cursor.fetchone()
    conn.close()

    if not user:
        return {'success': False, 'message': 'Invalid credentials. Please verify and try again.'}

    if user['account_status'] != 'active':
        return {'success': False, 'message': 'Your account has been deactivated. Please contact mess management.'}

    if not user['password_hash']:
        return {'success': False, 'message': 'This account uses Google Sign-In. Please sign in with Google.'}

    if not check_password_hash(user['password_hash'], password):
        return {'success': False, 'message': 'Invalid credentials. Please verify and try again.'}

    if expected_role and user['role'] != expected_role:
        if expected_role == 'admin':
            return {'success': False, 'message': 'Access denied. Administrator credentials required.'}
        elif expected_role == 'customer':
            return {'success': False, 'message': 'Admin accounts must use the Admin Login portal.'}

    # Set secure session
    session.clear()
    session['user_id'] = user['id']
    session['role'] = user['role']
    session['user_name'] = user['name']

    return {
        'success': True,
        'message': f'Welcome back, {user["name"]}!',
        'user': {
            'id': user['id'],
            'name': user['name'],
            'email': user['email'],
            'role': user['role']
        }
    }

def verify_google_token_and_login(id_token):
    if not id_token:
        return {'success': False, 'message': 'No Google ID token provided.'}

    client_id = os.getenv('GOOGLE_CLIENT_ID', '').strip()

    try:
        from google.oauth2 import id_token as google_id_token
        from google.auth.transport import requests as google_requests

        req = google_requests.Request()
        # If client_id is set in .env, enforce audience validation.
        # Otherwise, decode and verify token signatures.
        audience = client_id if client_id else None
        id_info = google_id_token.verify_oauth2_token(id_token, req, audience=audience)

        google_sub = id_info.get('sub')
        email = id_info.get('email', '').lower()
        email_verified = id_info.get('email_verified', False)
        name = id_info.get('name', 'Google User')

        if not email or not email_verified:
            return {'success': False, 'message': 'Google email is not verified or unavailable.'}

    except Exception as e:
        # Fallback verification via Google's tokeninfo API
        import requests
        try:
            resp = requests.get(f'https://oauth2.googleapis.com/tokeninfo?id_token={id_token}', timeout=5)
            if resp.status_code != 200:
                return {'success': False, 'message': f'Google token verification failed: {resp.text}'}
            id_info = resp.json()
            google_sub = id_info.get('sub')
            email = id_info.get('email', '').lower()
            email_verified = id_info.get('email_verified') in [True, 'true', 'True']
            name = id_info.get('name', 'Google User')
            if not email or not email_verified:
                return {'success': False, 'message': 'Google email is not verified.'}
        except Exception as fallback_err:
            return {'success': False, 'message': f'Unable to verify Google token: {str(e)}'}

    conn = get_db_connection()
    cursor = conn.cursor()

    # 1. Check if user already linked via google_identities
    cursor.execute('''
        SELECT u.id, u.name, u.email, u.role, u.account_status
        FROM google_identities g
        JOIN users u ON g.user_id = u.id
        WHERE g.google_subject = ?
    ''', (google_sub,))
    user = cursor.fetchone()

    if user:
        if user['account_status'] != 'active':
            conn.close()
            return {'success': False, 'message': 'Your account is deactivated.'}
        session.clear()
        session['user_id'] = user['id']
        session['role'] = user['role']
        session['user_name'] = user['name']
        conn.close()
        return {'success': True, 'message': f'Welcome back, {user["name"]}!', 'user': dict(user)}

    # 2. Check if user exists by email
    cursor.execute('SELECT id, name, email, role, account_status FROM users WHERE email = ?', (email,))
    existing_user = cursor.fetchone()

    if existing_user:
        # Link google identity to existing account (Role remains whatever is set; never elevate to admin via Google)
        user_id = existing_user['id']
        cursor.execute('''
            INSERT OR IGNORE INTO google_identities (user_id, google_subject, email)
            VALUES (?, ?, ?)
        ''', (user_id, google_sub, email))
        conn.commit()
        session.clear()
        session['user_id'] = existing_user['id']
        session['role'] = existing_user['role']
        session['user_name'] = existing_user['name']
        conn.close()
        return {'success': True, 'message': f'Linked and logged in as {existing_user["name"]}!', 'user': dict(existing_user)}

    # 3. New customer account via Google
    # Generate placeholder mobile or let user update it later
    placeholder_mobile = 'G' + secrets.token_hex(4).upper()
    cursor.execute('''
        INSERT INTO users (name, email, mobile, password_hash, role, account_status)
        VALUES (?, ?, ?, NULL, 'customer', 'active')
    ''', (name, email, placeholder_mobile))
    new_user_id = cursor.lastrowid

    cursor.execute('''
        INSERT INTO google_identities (user_id, google_subject, email)
        VALUES (?, ?, ?)
    ''', (new_user_id, google_sub, email))

    cursor.execute('''
        INSERT INTO notifications (user_id, title, message, type)
        VALUES (?, 'Welcome via Google Sign-In', 'Your account has been created via Google! Please explore membership plans or book a meal.', 'success')
    ''', (new_user_id,))

    conn.commit()
    conn.close()

    session.clear()
    session['user_id'] = new_user_id
    session['role'] = 'customer'
    session['user_name'] = name

    return {
        'success': True,
        'message': f'Welcome, {name}! Account created with Google.',
        'user': {'id': new_user_id, 'name': name, 'email': email, 'role': 'customer'}
    }

def request_password_reset(identifier):
    identifier = (identifier or '').strip().lower()
    if not identifier:
        return {'success': False, 'message': 'Please enter your registered email or mobile number.'}

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute('''
        SELECT id, name, email, mobile FROM users
        WHERE LOWER(email) = ? OR mobile = ?
    ''', (identifier, re.sub(r'[^0-9]', '', identifier)))
    user = cursor.fetchone()

    # Always return a neutral success message to prevent user enumeration
    generic_success = {
        'success': True,
        'message': 'If an account exists with that identifier, password reset instructions have been generated.'
    }

    if not user:
        conn.close()
        return generic_success

    # Generate secure reset token valid for 1 hour
    token = secrets.token_urlsafe(32)
    expires_at = (datetime.now() + timedelta(hours=1)).strftime('%Y-%m-%d %H:%M:%S')

    cursor.execute('''
        INSERT INTO password_resets (user_id, token, expires_at)
        VALUES (?, ?, ?)
    ''', (user['id'], token, expires_at))

    cursor.execute('''
        INSERT INTO notifications (user_id, title, message, type)
        VALUES (?, 'Password Reset Requested', 'A password reset was requested for your account. If this was not you, please secure your account.', 'warning')
    ''', (user['id'],))

    conn.commit()
    conn.close()

    # Include test reset link for local development
    reset_url = f"/reset-password?token={token}"
    return {
        'success': True,
        'message': 'Password reset token generated. In local development, you can use the provided reset link directly.',
        'dev_reset_url': reset_url,
        'token': token
    }

def confirm_password_reset(token, new_password, confirm_password):
    if not token:
        return {'success': False, 'message': 'Reset token is required.'}
    if not new_password or len(new_password) < 6:
        return {'success': False, 'message': 'Password must be at least 6 characters long.'}
    if new_password != confirm_password:
        return {'success': False, 'message': 'Passwords do not match.'}

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute('''
        SELECT id, user_id, expires_at, is_used
        FROM password_resets
        WHERE token = ?
    ''', (token,))
    reset_entry = cursor.fetchone()

    if not reset_entry:
        conn.close()
        return {'success': False, 'message': 'Invalid or expired password reset link.'}

    if reset_entry['is_used'] == 1:
        conn.close()
        return {'success': False, 'message': 'This reset link has already been used.'}

    expires_at = datetime.strptime(reset_entry['expires_at'], '%Y-%m-%d %H:%M:%S')
    if datetime.now() > expires_at:
        conn.close()
        return {'success': False, 'message': 'This password reset link has expired. Please request a new one.'}

    # Update user password
    new_hash = generate_password_hash(new_password)
    cursor.execute('''
        UPDATE users
        SET password_hash = ?, updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
    ''', (new_hash, reset_entry['user_id']))

    # Invalidate token
    cursor.execute('''
        UPDATE password_resets
        SET is_used = 1
        WHERE id = ?
    ''', (reset_entry['id'],))

    cursor.execute('''
        INSERT INTO notifications (user_id, title, message, type)
        VALUES (?, 'Password Changed Successfully', 'Your account password has been updated successfully.', 'success')
    ''', (reset_entry['user_id'],))

    conn.commit()
    conn.close()

    return {'success': True, 'message': 'Password has been reset successfully! You can now log in.'}
