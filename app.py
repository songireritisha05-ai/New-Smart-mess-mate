import os
import io
import csv
import json
import secrets
from datetime import datetime, timedelta
from flask import Flask, render_template, request, jsonify, session, redirect, url_for, Response
from flask_cors import CORS
from dotenv import load_dotenv

# Load environment variables from .env if present
load_dotenv()

from database import init_db, get_db_connection
from auth import (
    register_customer, login_user, verify_google_token_and_login,
    request_password_reset, confirm_password_reset,
    login_required, admin_required, customer_required, get_current_user
)
from qr_service import (
    get_current_meal_session, generate_customer_qr, process_qr_scan,
    check_customer_eligibility
)
from time_utils import (
    now_ist, now_ist_str, today_ist_str,
    format_ist_datetime, format_ist_date, format_ist_time, format_duration, parse_datetime
)

app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY', secrets.token_hex(32))
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(days=7)

CORS(app)

# Ensure database is initialized and migrated on startup
with app.app_context():
    init_db()

# -------------------------------------------------------------
# PAGE ROUTING
# -------------------------------------------------------------

@app.route('/')
def index():
    if 'user_id' in session:
        if session.get('role') == 'admin':
            return redirect(url_for('admin_portal'))
        return redirect(url_for('customer_portal'))
    google_client_id = os.getenv('GOOGLE_CLIENT_ID', '').strip()
    return render_template('index.html', google_client_id=google_client_id)

@app.route('/customer')
@customer_required
def customer_portal():
    user = get_current_user()
    return render_template('customer.html', user=user)

@app.route('/admin')
@admin_required
def admin_portal():
    user = get_current_user()
    return render_template('admin.html', user=user)

@app.route('/reset-password')
def reset_password_page():
    token = request.args.get('token', '')
    return render_template('reset_password.html', token=token)

# -------------------------------------------------------------
# AUTHENTICATION APIS
# -------------------------------------------------------------

@app.route('/api/auth/register', methods=['POST'])
def api_register():
    data = request.get_json() or {}
    res = register_customer(
        name=data.get('name'),
        email=data.get('email'),
        mobile=data.get('mobile'),
        password=data.get('password'),
        confirm_password=data.get('confirm_password'),
        room_number=data.get('room_number', '')
    )
    status_code = 200 if res['success'] else 400
    return jsonify(res), status_code

@app.route('/api/auth/login', methods=['POST'])
def api_login():
    data = request.get_json() or {}
    identifier = data.get('identifier', '')
    password = data.get('password', '')
    role = data.get('role', None)  # 'customer' or 'admin'
    res = login_user(identifier, password, expected_role=role)
    status_code = 200 if res['success'] else 401
    return jsonify(res), status_code

@app.route('/api/auth/google', methods=['POST'])
def api_google_login():
    data = request.get_json() or {}
    id_token = data.get('id_token', '')
    res = verify_google_token_and_login(id_token)
    status_code = 200 if res['success'] else 400
    return jsonify(res), status_code

@app.route('/api/auth/forgot-password', methods=['POST'])
def api_forgot_password():
    data = request.get_json() or {}
    identifier = data.get('identifier', '')
    res = request_password_reset(identifier)
    return jsonify(res), 200

@app.route('/api/auth/reset-password', methods=['POST'])
def api_confirm_reset_password():
    data = request.get_json() or {}
    token = data.get('token', '')
    new_password = data.get('new_password', '')
    confirm_password = data.get('confirm_password', '')
    res = confirm_password_reset(token, new_password, confirm_password)
    status_code = 200 if res['success'] else 400
    return jsonify(res), status_code

@app.route('/api/auth/logout', methods=['POST', 'GET'])
def api_logout():
    session.clear()
    return jsonify({'success': True, 'message': 'Logged out successfully.'})

@app.route('/api/auth/me', methods=['GET'])
def api_me():
    user = get_current_user()
    if not user:
        return jsonify({'authenticated': False}), 200
    return jsonify({'authenticated': True, 'user': user}), 200

@app.route('/api/user/theme-preference', methods=['POST'])
@login_required
def api_update_theme_preference():
    data = request.get_json() or {}
    theme = data.get('theme', 'light')
    if theme not in ('light', 'dark'):
        theme = 'light'
    user_id = session['user_id']
    conn = get_db_connection()
    conn.execute('UPDATE users SET theme_preference = ? WHERE id = ?', (theme, user_id))
    conn.commit()
    conn.close()
    return jsonify({'success': True, 'theme': theme})

# -------------------------------------------------------------
# CUSTOMER APIS
# -------------------------------------------------------------

@app.route('/api/customer/dashboard', methods=['GET'])
@customer_required
def api_customer_dashboard():
    user_id = session['user_id']
    conn = get_db_connection()
    today_str = today_ist_str()
    current_session = get_current_meal_session()

    # User details
    user = conn.execute('SELECT id, name, email, mobile, room_number, theme_preference FROM users WHERE id = ?', (user_id,)).fetchone()

    # Active or latest membership
    membership = conn.execute('''
        SELECT m.id, m.start_date, m.end_date, m.status, m.payment_status, m.rejection_reason,
               p.name as plan_name, p.price, p.duration_months
        FROM memberships m
        JOIN membership_plans p ON m.plan_id = p.id
        WHERE m.user_id = ?
        ORDER BY m.id DESC LIMIT 1
    ''', (user_id,)).fetchone()

    membership_data = None
    days_remaining = 0
    if membership:
        membership_data = dict(membership)
        membership_data['start_date_formatted'] = format_ist_date(membership['start_date'])
        membership_data['end_date_formatted'] = format_ist_date(membership['end_date'])
        if membership['end_date']:
            try:
                end_dt = parse_datetime(membership['end_date'])
                now_dt = now_ist()
                diff = (end_dt.date() - now_dt.date()).days
                days_remaining = max(0, diff)
            except Exception:
                days_remaining = 0
        membership_data['days_remaining'] = days_remaining

    # Today's attendance for Lunch and Dinner
    lunch_att = conn.execute('''
        SELECT check_in_at, check_out_at, time_spent_text, status
        FROM attendance
        WHERE user_id = ? AND attendance_date = ? AND meal_session = 'lunch'
    ''', (user_id, today_str)).fetchone()

    dinner_att = conn.execute('''
        SELECT check_in_at, check_out_at, time_spent_text, status
        FROM attendance
        WHERE user_id = ? AND attendance_date = ? AND meal_session = 'dinner'
    ''', (user_id, today_str)).fetchone()

    def format_att_entry(row):
        if not row:
            return {'status': 'not_attended', 'check_in': '-', 'check_out': '-', 'duration': '-'}
        return {
            'status': row['status'],
            'check_in': format_ist_time(row['check_in_at']),
            'check_out': format_ist_time(row['check_out_at'], fallback='Inside (Not checked out)'),
            'duration': row['time_spent_text'] or ('Inside' if not row['check_out_at'] else '-')
        }

    # Today's menu preview
    menu = conn.execute('SELECT lunch_items, dinner_items, is_published FROM menus WHERE menu_date = ?', (today_str,)).fetchone()

    # Active poll
    poll = conn.execute('''
        SELECT p.id, p.title, p.description, p.options_json, p.end_time,
               v.selected_option as user_vote
        FROM polls p
        LEFT JOIN poll_votes v ON p.id = v.poll_id AND v.user_id = ?
        WHERE p.status = 'open'
        ORDER BY p.id DESC LIMIT 1
    ''', (user_id,)).fetchone()
    poll_data = None
    if poll:
        poll_data = dict(poll)
        poll_data['options'] = json.loads(poll['options_json'])

    # Recent 5 attendance
    recent_att = conn.execute('''
        SELECT attendance_date, meal_session, check_in_at, check_out_at, time_spent_text, entry_type, status
        FROM attendance
        WHERE user_id = ?
        ORDER BY attendance_date DESC, id DESC LIMIT 5
    ''', (user_id,)).fetchall()

    recent_att_list = []
    for r in recent_att:
        item = dict(r)
        item['date_formatted'] = format_ist_date(r['attendance_date'])
        item['check_in_formatted'] = format_ist_time(r['check_in_at'])
        item['check_out_formatted'] = format_ist_time(r['check_out_at'], fallback='Inside (Not checked out)')
        item['time_spent_formatted'] = r['time_spent_text'] or ('Inside' if not r['check_out_at'] else '-')
        recent_att_list.append(item)

    # Unread notifications count
    unread_notifs = conn.execute('SELECT COUNT(*) as cnt FROM notifications WHERE user_id = ? AND is_read = 0', (user_id,)).fetchone()['cnt']

    conn.close()

    # Check entry eligibility for current session
    eligibility = check_customer_eligibility(user_id, today_str, current_session)

    return jsonify({
        'success': True,
        'user': dict(user),
        'membership': membership_data,
        'today': {
            'date': today_str,
            'date_formatted': format_ist_date(today_str),
            'current_session': current_session,
            'is_eligible_now': eligibility['eligible'],
            'eligibility_message': eligibility.get('reason', 'Active Pass Ready'),
            'lunch': format_att_entry(lunch_att),
            'dinner': format_att_entry(dinner_att)
        },
        'menu': dict(menu) if menu and menu['is_published'] else None,
        'active_poll': poll_data,
        'recent_attendance': recent_att_list,
        'unread_notifications': unread_notifs
    })

@app.route('/api/customer/membership-plans', methods=['GET'])
@customer_required
def api_get_membership_plans():
    conn = get_db_connection()
    setting = conn.execute('SELECT setting_value FROM system_settings WHERE setting_key = "monthly_plan_price"').fetchone()
    monthly_price = float(setting['setting_value']) if setting else 2000.0

    plans = conn.execute('SELECT id, name, code, duration_months, price, description FROM membership_plans WHERE is_active = 1 ORDER BY duration_months ASC').fetchall()
    plan_list = []
    for p in plans:
        item = dict(p)
        if item['code'] == 'monthly':
            item['price'] = monthly_price
        item['price_formatted'] = f"₹{item['price']:,.2f}"
        plan_list.append(item)
    conn.close()
    return jsonify({'success': True, 'plans': plan_list})

@app.route('/api/customer/purchase-membership', methods=['POST'])
@customer_required
def api_purchase_membership():
    user_id = session['user_id']
    data = request.get_json() or {}
    plan_id = data.get('plan_id')
    txn_ref = data.get('transaction_reference', '').strip()

    if not plan_id:
        return jsonify({'success': False, 'message': 'Please select a valid membership plan.'}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    # Authoritative calculation of plan details and amount directly from the database
    plan = cursor.execute('SELECT * FROM membership_plans WHERE id = ?', (plan_id,)).fetchone()
    if not plan:
        conn.close()
        return jsonify({'success': False, 'message': 'Selected membership plan not found.'}), 404

    authoritative_price = plan['price']
    if plan['code'] == 'monthly':
        setting = cursor.execute('SELECT setting_value FROM system_settings WHERE setting_key = "monthly_plan_price"').fetchone()
        if setting:
            authoritative_price = float(setting['setting_value'])

    # Determine start date and end date
    today_dt = now_ist()
    today_str = today_ist_str()

    existing = cursor.execute('''
        SELECT id, status, end_date FROM memberships
        WHERE user_id = ? AND (status = 'active' AND end_date >= ?)
        ORDER BY id DESC LIMIT 1
    ''', (user_id, today_str)).fetchone()

    if existing:
        try:
            prev_end = parse_datetime(existing['end_date'])
            start_date_dt = prev_end + timedelta(days=1)
        except Exception:
            start_date_dt = today_dt
    else:
        start_date_dt = today_dt

    days_to_add = plan['duration_months'] * 30
    end_date_dt = start_date_dt + timedelta(days=days_to_add)

    start_date = start_date_dt.strftime('%Y-%m-%d')
    end_date = end_date_dt.strftime('%Y-%m-%d')

    # All customer online UPI submissions require admin verification!
    mem_status = 'pending_verification'
    pay_status = 'pending_verification'

    cursor.execute('''
        INSERT INTO memberships (user_id, plan_id, start_date, end_date, status, payment_status)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (user_id, plan_id, start_date, end_date, mem_status, pay_status))
    new_mem_id = cursor.lastrowid

    # Create payment record with locked authoritative amount
    now_str = now_ist_str()
    pay_code = f"PAY-{now_ist().strftime('%Y%m%d%H%M%S')}-{secrets.token_hex(2).upper()}"
    cursor.execute('''
        INSERT INTO payments (payment_code, user_id, membership_id, amount, method, transaction_reference, status, created_at)
        VALUES (?, ?, ?, ?, 'UPI', ?, ?, ?)
    ''', (
        pay_code,
        user_id,
        new_mem_id,
        authoritative_price,
        txn_ref or 'AWAITING_REF',
        pay_status,
        now_str
    ))

    # Add notification for customer
    notif_msg = f"Your payment of ₹{authoritative_price:,.2f} for {plan['name']} was submitted (Ref: {txn_ref or 'Pending'}). Awaiting admin verification."
    cursor.execute('''
        INSERT INTO notifications (user_id, title, message, type)
        VALUES (?, 'Payment Submitted for Verification', ?, 'info')
    ''', (user_id, notif_msg))

    conn.commit()
    conn.close()

    return jsonify({
        'success': True,
        'message': 'Payment submitted successfully. Your payment is awaiting admin verification. Your membership will be activated after approval.',
        'membership_id': new_mem_id,
        'amount': authoritative_price,
        'status': mem_status,
        'membership_status': mem_status,
        'payment_status': pay_status
    })

@app.route('/api/customer/book-guest-meal', methods=['POST'])
@customer_required
def api_book_guest_meal():
    user_id = session['user_id']
    data = request.get_json() or {}
    meal_session = (data.get('meal_session') or 'lunch').lower()
    booking_date = data.get('booking_date') or today_ist_str()
    txn_ref = data.get('transaction_reference', '').strip()

    if meal_session not in ['lunch', 'dinner']:
        return jsonify({'success': False, 'message': 'Meal session must be Lunch or Dinner.'}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    user = cursor.execute('SELECT name, mobile FROM users WHERE id = ?', (user_id,)).fetchone()

    # Authoritative calculation of price directly from database
    price_key = 'guest_lunch_price' if meal_session == 'lunch' else 'guest_dinner_price'
    setting = cursor.execute('SELECT setting_value FROM system_settings WHERE setting_key = ?', (price_key,)).fetchone()
    authoritative_price = float(setting['setting_value']) if setting else 80.0

    pay_status = 'pending_verification'

    cursor.execute('''
        INSERT INTO guest_bookings (user_id, guest_name, guest_mobile, booking_date, meal_session, price, payment_status)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (user_id, user['name'], user['mobile'], booking_date, meal_session, authoritative_price, pay_status))
    booking_id = cursor.lastrowid

    now_str = now_ist_str()
    pay_code = f"GB-{now_ist().strftime('%Y%m%d%H%M%S')}-{secrets.token_hex(2).upper()}"
    cursor.execute('''
        INSERT INTO payments (payment_code, user_id, guest_booking_id, amount, method, transaction_reference, status, created_at)
        VALUES (?, ?, ?, ?, 'UPI', ?, ?, ?)
    ''', (
        pay_code,
        user_id,
        booking_id,
        authoritative_price,
        txn_ref or 'AWAITING_REF',
        pay_status,
        now_str
    ))
    pay_id = cursor.lastrowid

    cursor.execute('UPDATE guest_bookings SET payment_id = ? WHERE id = ?', (pay_id, booking_id))

    cursor.execute('''
        INSERT INTO notifications (user_id, title, message, type)
        VALUES (?, 'Guest Meal Payment Submitted', ?, 'info')
    ''', (user_id, f"Guest Meal payment for {format_ist_date(booking_date)} ({meal_session.capitalize()}) - ₹{authoritative_price:,.2f} is awaiting admin approval."))

    conn.commit()
    conn.close()

    return jsonify({
        'success': True,
        'message': 'Payment submitted successfully. Your payment is awaiting admin verification. Your meal entry will be activated after approval.',
        'booking_id': booking_id,
        'amount': authoritative_price,
        'payment_status': pay_status
    })

@app.route('/api/customer/my-qr', methods=['GET'])
@customer_required
def api_customer_my_qr():
    user_id = session['user_id']
    target_date = request.args.get('date', today_ist_str())
    meal_session = request.args.get('session', get_current_meal_session())

    res = generate_customer_qr(user_id, target_date=target_date, meal_session=meal_session)
    status_code = 200 if res['eligible'] else 403
    return jsonify(res), status_code

@app.route('/api/customer/today-menu', methods=['GET'])
@customer_required
def api_customer_menu():
    date_str = request.args.get('date', today_ist_str())
    conn = get_db_connection()
    menu = conn.execute('SELECT * FROM menus WHERE menu_date = ? AND is_published = 1', (date_str,)).fetchone()
    conn.close()
    if not menu:
        return jsonify({'success': False, 'message': f'Menu for {format_ist_date(date_str)} has not been published yet.'}), 200
    res = dict(menu)
    res['date_formatted'] = format_ist_date(date_str)
    return jsonify({'success': True, 'menu': res})

@app.route('/api/customer/active-polls', methods=['GET'])
@customer_required
def api_customer_polls():
    user_id = session['user_id']
    conn = get_db_connection()
    polls = conn.execute('''
        SELECT p.*, v.selected_option as user_vote,
               (SELECT COUNT(*) FROM poll_votes WHERE poll_id = p.id) as total_votes
        FROM polls p
        LEFT JOIN poll_votes v ON p.id = v.poll_id AND v.user_id = ?
        ORDER BY p.id DESC
    ''', (user_id,)).fetchall()

    poll_list = []
    for p in polls:
        item = dict(p)
        item['options'] = json.loads(p['options_json'])
        item['end_time_formatted'] = format_ist_date(p['end_time'])
        votes_counts = conn.execute('''
            SELECT selected_option, COUNT(*) as cnt
            FROM poll_votes
            WHERE poll_id = ?
            GROUP BY selected_option
        ''', (p['id'],)).fetchall()
        vote_map = {row['selected_option']: row['cnt'] for row in votes_counts}
        item['results'] = vote_map
        poll_list.append(item)

    conn.close()
    return jsonify({'success': True, 'polls': poll_list})

@app.route('/api/customer/vote-poll', methods=['POST'])
@customer_required
def api_customer_vote():
    user_id = session['user_id']
    data = request.get_json() or {}
    poll_id = data.get('poll_id')
    selected_option = data.get('option', '').strip()

    if not poll_id or not selected_option:
        return jsonify({'success': False, 'message': 'Please select a valid option.'}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    poll = cursor.execute('SELECT id, status, options_json, end_time FROM polls WHERE id = ?', (poll_id,)).fetchone()
    if not poll:
        conn.close()
        return jsonify({'success': False, 'message': 'Poll not found.'}), 404

    if poll['status'] != 'open':
        conn.close()
        return jsonify({'success': False, 'message': 'This poll is already closed.'}), 400

    options = json.loads(poll['options_json'])
    if selected_option not in options:
        conn.close()
        return jsonify({'success': False, 'message': 'Invalid choice selected.'}), 400

    existing_vote = cursor.execute('SELECT id FROM poll_votes WHERE poll_id = ? AND user_id = ?', (poll_id, user_id)).fetchone()
    if existing_vote:
        conn.close()
        return jsonify({'success': False, 'message': 'You have already voted in this poll. Multiple votes are not permitted.'}), 400

    cursor.execute('''
        INSERT INTO poll_votes (poll_id, user_id, selected_option)
        VALUES (?, ?, ?)
    ''', (poll_id, user_id, selected_option))
    conn.commit()
    conn.close()

    return jsonify({'success': True, 'message': f'Your vote for "{selected_option}" has been recorded!'})

@app.route('/api/customer/history', methods=['GET'])
@customer_required
def api_customer_history():
    user_id = session['user_id']
    conn = get_db_connection()

    attendance = conn.execute('''
        SELECT attendance_date, meal_session, check_in_at, check_out_at, time_spent_text, entry_type, status
        FROM attendance
        WHERE user_id = ?
        ORDER BY attendance_date DESC, id DESC LIMIT 50
    ''', (user_id,)).fetchall()

    memberships = conn.execute('''
        SELECT m.id, m.start_date, m.end_date, m.status, m.payment_status, m.created_at, m.approved_at,
               p.name as plan_name, p.price
        FROM memberships m
        JOIN membership_plans p ON m.plan_id = p.id
        WHERE m.user_id = ?
        ORDER BY m.id DESC LIMIT 50
    ''', (user_id,)).fetchall()

    guest_meals = conn.execute('''
        SELECT id, booking_date, meal_session, price, payment_status, created_at, approved_at
        FROM guest_bookings
        WHERE user_id = ?
        ORDER BY id DESC LIMIT 50
    ''', (user_id,)).fetchall()

    payments = conn.execute('''
        SELECT p.payment_code, p.amount, p.method, p.transaction_reference, p.status, p.created_at, p.verified_at,
               u2.name as verified_by_name
        FROM payments p
        LEFT JOIN users u2 ON p.verified_by = u2.id
        WHERE p.user_id = ?
        ORDER BY p.id DESC LIMIT 50
    ''', (user_id,)).fetchall()

    conn.close()

    formatted_attendance = []
    for a in attendance:
        formatted_attendance.append({
            'date': format_ist_date(a['attendance_date']),
            'meal_session': a['meal_session'],
            'check_in_time': format_ist_time(a['check_in_at']),
            'check_out_time': format_ist_time(a['check_out_at'], fallback='Inside (Not checked out)'),
            'time_spent': a['time_spent_text'] or ('Inside' if not a['check_out_at'] else '-'),
            'entry_type': a['entry_type'],
            'status': a['status']
        })

    formatted_memberships = []
    for m in memberships:
        formatted_memberships.append({
            'id': m['id'],
            'plan_name': m['plan_name'],
            'price': m['price'],
            'start_date': format_ist_date(m['start_date']),
            'end_date': format_ist_date(m['end_date']),
            'status': m['status'],
            'payment_status': m['payment_status'],
            'purchase_date': format_ist_datetime(m['created_at']),
            'approval_date': format_ist_datetime(m['approved_at'], fallback='Awaiting verification')
        })

    formatted_guest_meals = []
    for g in guest_meals:
        formatted_guest_meals.append({
            'id': g['id'],
            'booking_date': format_ist_date(g['booking_date']),
            'meal_session': g['meal_session'],
            'price': g['price'],
            'payment_status': g['payment_status'],
            'submission_time': format_ist_datetime(g['created_at']),
            'approval_time': format_ist_datetime(g['approved_at'], fallback='Awaiting verification')
        })

    formatted_payments = []
    for p in payments:
        formatted_payments.append({
            'payment_code': p['payment_code'],
            'amount': p['amount'],
            'method': p['method'],
            'transaction_reference': p['transaction_reference'] or '-',
            'status': p['status'],
            'submission_time': format_ist_datetime(p['created_at']),
            'verification_time': format_ist_datetime(p['verified_at'], fallback='Awaiting verification'),
            'verified_by': p['verified_by_name'] or '-'
        })

    return jsonify({
        'success': True,
        'attendance': formatted_attendance,
        'memberships': formatted_memberships,
        'guest_meals': formatted_guest_meals,
        'payments': formatted_payments
    })

@app.route('/api/customer/analytics', methods=['GET'])
@customer_required
def api_customer_analytics():
    user_id = session['user_id']
    conn = get_db_connection()

    # 1. Personal Attendance breakdown for past 14 days
    past_dates = [(now_ist().date() - timedelta(days=i)).strftime('%Y-%m-%d') for i in range(13, -1, -1)]
    attendance_labels = [format_ist_date(d) for d in past_dates]
    lunch_counts = []
    dinner_counts = []

    for d in past_dates:
        l = conn.execute('SELECT COUNT(*) FROM attendance WHERE user_id = ? AND attendance_date = ? AND meal_session = "lunch"', (user_id, d)).fetchone()[0]
        dn = conn.execute('SELECT COUNT(*) FROM attendance WHERE user_id = ? AND attendance_date = ? AND meal_session = "dinner"', (user_id, d)).fetchone()[0]
        lunch_counts.append(l)
        dinner_counts.append(dn)

    # 2. Personal Payments summary
    approved_amt = conn.execute('SELECT COALESCE(SUM(amount), 0) FROM payments WHERE user_id = ? AND status IN ("approved", "successful")', (user_id,)).fetchone()[0]
    pending_amt = conn.execute('SELECT COALESCE(SUM(amount), 0) FROM payments WHERE user_id = ? AND status = "pending_verification"', (user_id,)).fetchone()[0]
    rejected_amt = conn.execute('SELECT COALESCE(SUM(amount), 0) FROM payments WHERE user_id = ? AND status = "rejected"', (user_id,)).fetchone()[0]

    # 3. Active Membership progress
    membership = conn.execute('''
        SELECT start_date, end_date, p.duration_months
        FROM memberships m
        JOIN membership_plans p ON m.plan_id = p.id
        WHERE m.user_id = ? AND m.status = 'active'
        ORDER BY m.id DESC LIMIT 1
    ''', (user_id,)).fetchone()

    total_days = 0
    days_used = 0
    days_remaining = 0
    if membership:
        st = parse_datetime(membership['start_date'])
        en = parse_datetime(membership['end_date'])
        now_dt = now_ist()
        total_days = max(1, (en.date() - st.date()).days)
        days_used = max(0, min(total_days, (now_dt.date() - st.date()).days))
        days_remaining = max(0, (en.date() - now_dt.date()).days)

    conn.close()

    return jsonify({
        'success': True,
        'attendance': {
            'labels': attendance_labels,
            'lunch': lunch_counts,
            'dinner': dinner_counts
        },
        'payments': {
            'approved': approved_amt,
            'pending': pending_amt,
            'rejected': rejected_amt
        },
        'membership_progress': {
            'total_days': total_days,
            'days_used': days_used,
            'days_remaining': days_remaining
        }
    })

@app.route('/api/customer/notifications', methods=['GET'])
@customer_required
def api_customer_notifications():
    user_id = session['user_id']
    conn = get_db_connection()
    notifs = conn.execute('''
        SELECT id, title, message, type, is_read, created_at
        FROM notifications
        WHERE user_id = ?
        ORDER BY id DESC LIMIT 20
    ''', (user_id,)).fetchall()
    conn.close()

    res = []
    for n in notifs:
        item = dict(n)
        item['created_at_formatted'] = format_ist_datetime(n['created_at'])
        res.append(item)
    return jsonify({'success': True, 'notifications': res})

@app.route('/api/customer/notifications/read', methods=['POST'])
@customer_required
def api_mark_notifications_read():
    user_id = session['user_id']
    conn = get_db_connection()
    conn.execute('UPDATE notifications SET is_read = 1 WHERE user_id = ?', (user_id,))
    conn.commit()
    conn.close()
    return jsonify({'success': True})

# -------------------------------------------------------------
# ADMIN APIS
# -------------------------------------------------------------

@app.route('/api/admin/dashboard-stats', methods=['GET'])
@admin_required
def api_admin_stats():
    conn = get_db_connection()
    today_str = today_ist_str()
    first_of_month = now_ist().strftime('%Y-%m-01')

    total_customers = conn.execute('SELECT COUNT(*) as cnt FROM users WHERE role = "customer"').fetchone()['cnt']

    active_members = conn.execute('''
        SELECT COUNT(DISTINCT user_id) as cnt FROM memberships
        WHERE status = 'active' AND start_date <= ? AND end_date >= ?
    ''', (today_str, today_str)).fetchone()['cnt']

    # Pending payment verifications
    pending_verifications = conn.execute('SELECT COUNT(*) as cnt FROM payments WHERE status = "pending_verification"').fetchone()['cnt']

    today_lunch_checkins = conn.execute('''
        SELECT COUNT(*) as cnt FROM attendance
        WHERE attendance_date = ? AND meal_session = 'lunch'
    ''', (today_str,)).fetchone()['cnt']

    today_dinner_checkins = conn.execute('''
        SELECT COUNT(*) as cnt FROM attendance
        WHERE attendance_date = ? AND meal_session = 'dinner'
    ''', (today_str,)).fetchone()['cnt']

    currently_inside = conn.execute('''
        SELECT COUNT(*) as cnt FROM attendance
        WHERE attendance_date = ? AND check_out_at IS NULL
    ''', (today_str,)).fetchone()['cnt']

    # VERIFIED RECEIVED INCOME ONLY (excludes pending_verification or rejected)
    today_income_res = conn.execute('''
        SELECT COALESCE(SUM(amount), 0) as total FROM payments
        WHERE status IN ('approved', 'successful') AND DATE(created_at) = ?
    ''', (today_str,)).fetchone()['total']

    monthly_income_res = conn.execute('''
        SELECT COALESCE(SUM(amount), 0) as total FROM payments
        WHERE status IN ('approved', 'successful') AND DATE(created_at) >= ?
    ''', (first_of_month,)).fetchone()['total']

    total_income_res = conn.execute('''
        SELECT COALESCE(SUM(amount), 0) as total FROM payments
        WHERE status IN ('approved', 'successful')
    ''', ()).fetchone()['total']

    successful_payments_cnt = conn.execute('SELECT COUNT(*) as cnt FROM payments WHERE status IN ("approved", "successful")').fetchone()['cnt']

    recent_scans = conn.execute('''
        SELECT a.attendance_date, a.meal_session, a.check_in_at, a.check_out_at, a.time_spent_text, a.entry_type, a.status,
               u.name as user_name, u.mobile as user_mobile
        FROM attendance a
        JOIN users u ON a.user_id = u.id
        WHERE a.attendance_date = ?
        ORDER BY a.id DESC LIMIT 8
    ''', (today_str,)).fetchall()

    recent_scans_list = []
    for s in recent_scans:
        recent_scans_list.append({
            'user_name': s['user_name'],
            'user_mobile': s['user_mobile'],
            'meal_session': s['meal_session'],
            'check_in_formatted': format_ist_time(s['check_in_at']),
            'check_out_formatted': format_ist_time(s['check_out_at'], fallback='Inside (Not checked out)'),
            'time_spent': s['time_spent_text'] or ('Inside' if not s['check_out_at'] else '-'),
            'status': s['status']
        })

    conn.close()

    return jsonify({
        'success': True,
        'stats': {
            'total_customers': total_customers,
            'active_members': active_members,
            'pending_verifications': pending_verifications,
            'today_lunch_checkins': today_lunch_checkins,
            'today_dinner_checkins': today_dinner_checkins,
            'currently_inside': currently_inside,
            'today_income': today_income_res,
            'monthly_income': monthly_income_res,
            'total_income': total_income_res,
            'successful_payments': successful_payments_cnt
        },
        'recent_scans': recent_scans_list
    })

@app.route('/api/admin/analytics', methods=['GET'])
@admin_required
def api_admin_analytics():
    conn = get_db_connection()

    # 1. Attendance Graph: Past 14 days lunch vs dinner
    past_dates = [(now_ist().date() - timedelta(days=i)).strftime('%Y-%m-%d') for i in range(13, -1, -1)]
    date_labels = [format_ist_date(d) for d in past_dates]
    lunch_series = []
    dinner_series = []

    for d in past_dates:
        l = conn.execute('SELECT COUNT(*) FROM attendance WHERE attendance_date = ? AND meal_session = "lunch"', (d,)).fetchone()[0]
        dn = conn.execute('SELECT COUNT(*) FROM attendance WHERE attendance_date = ? AND meal_session = "dinner"', (d,)).fetchone()[0]
        lunch_series.append(l)
        dinner_series.append(dn)

    # 2. Income Graph: Past 14 days daily verified income (membership vs guest meal)
    mem_income_series = []
    guest_income_series = []

    for d in past_dates:
        mi = conn.execute('''
            SELECT COALESCE(SUM(amount), 0) FROM payments
            WHERE status IN ('approved', 'successful') AND membership_id IS NOT NULL AND DATE(created_at) = ?
        ''', (d,)).fetchone()[0]
        gi = conn.execute('''
            SELECT COALESCE(SUM(amount), 0) FROM payments
            WHERE status IN ('approved', 'successful') AND guest_booking_id IS NOT NULL AND DATE(created_at) = ?
        ''', (d,)).fetchone()[0]
        mem_income_series.append(mi)
        guest_income_series.append(gi)

    # 3. Membership status breakdown
    active_cnt = conn.execute('SELECT COUNT(*) FROM memberships WHERE status = "active"').fetchone()[0]
    pending_cnt = conn.execute('SELECT COUNT(*) FROM memberships WHERE status = "pending_verification"').fetchone()[0]
    rejected_cnt = conn.execute('SELECT COUNT(*) FROM memberships WHERE status = "rejected"').fetchone()[0]
    expired_cnt = conn.execute('SELECT COUNT(*) FROM memberships WHERE status = "active" AND end_date < ?', (today_ist_str(),)).fetchone()[0]

    # 4. Guest meals breakdown
    guest_lunch = conn.execute('SELECT COUNT(*) FROM guest_bookings WHERE meal_session = "lunch"').fetchone()[0]
    guest_dinner = conn.execute('SELECT COUNT(*) FROM guest_bookings WHERE meal_session = "dinner"').fetchone()[0]

    conn.close()

    return jsonify({
        'success': True,
        'attendance': {
            'labels': date_labels,
            'lunch': lunch_series,
            'dinner': dinner_series
        },
        'income': {
            'labels': date_labels,
            'membership': mem_income_series,
            'guest': guest_income_series
        },
        'memberships': {
            'active': active_cnt,
            'pending': pending_cnt,
            'rejected': rejected_cnt,
            'expired': expired_cnt
        },
        'guest_meals': {
            'lunch': guest_lunch,
            'dinner': guest_dinner
        }
    })

@app.route('/api/admin/payments/pending', methods=['GET'])
@admin_required
def api_admin_pending_payments():
    conn = get_db_connection()
    rows = conn.execute('''
        SELECT p.id, p.payment_code, p.amount, p.currency, p.method, p.transaction_reference,
               p.status, p.created_at,
               u.name as customer_name, u.mobile as customer_mobile, u.email as customer_email, u.room_number,
               m.id as membership_id, mp.name as plan_name,
               g.id as guest_booking_id, g.meal_session as guest_meal_session, g.booking_date as guest_booking_date
        FROM payments p
        LEFT JOIN users u ON p.user_id = u.id
        LEFT JOIN memberships m ON p.membership_id = m.id
        LEFT JOIN membership_plans mp ON m.plan_id = mp.id
        LEFT JOIN guest_bookings g ON p.guest_booking_id = g.id
        WHERE p.status = 'pending_verification'
        ORDER BY p.id ASC
    ''').fetchall()
    conn.close()

    res = []
    for r in rows:
        service_name = r['plan_name'] if r['plan_name'] else (f"Guest Meal ({r['guest_meal_session'].capitalize()} - {format_ist_date(r['guest_booking_date'])})" if r['guest_meal_session'] else 'Mess Service')
        res.append({
            'id': r['id'],
            'payment_code': r['payment_code'],
            'customer_name': r['customer_name'] or 'Customer',
            'customer_mobile': r['customer_mobile'] or '-',
            'customer_email': r['customer_email'] or '-',
            'room_number': r['room_number'] or '-',
            'service_name': service_name,
            'amount': r['amount'],
            'amount_formatted': f"₹{r['amount']:,.2f}",
            'method': r['method'],
            'transaction_reference': r['transaction_reference'] or 'Awaiting reference',
            'status': r['status'],
            'submitted_at': format_ist_datetime(r['created_at'])
        })
    return jsonify({'success': True, 'pending_payments': res})

@app.route('/api/admin/payments/approve', methods=['POST'])
@admin_required
def api_admin_approve_payment():
    admin_id = session['user_id']
    data = request.get_json() or {}
    pay_id = data.get('payment_id')

    if not pay_id:
        return jsonify({'success': False, 'message': 'Payment ID is required.'}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    pay = cursor.execute('SELECT * FROM payments WHERE id = ?', (pay_id,)).fetchone()
    if not pay:
        conn.close()
        return jsonify({'success': False, 'message': 'Payment record not found.'}), 404

    if pay['status'] == 'approved':
        conn.close()
        return jsonify({'success': False, 'message': 'This payment has already been approved.'}), 400

    now_str = now_ist_str()

    # 1. Update payment to approved
    cursor.execute('''
        UPDATE payments
        SET status = 'approved', verified_by = ?, verified_at = ?
        WHERE id = ?
    ''', (admin_id, now_str, pay_id))

    # 2. If linked to membership, activate membership
    if pay['membership_id']:
        cursor.execute('''
            UPDATE memberships
            SET status = 'active', payment_status = 'approved', approved_by = ?, approved_at = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (admin_id, now_str, pay['membership_id']))
        if pay['user_id']:
            cursor.execute('''
                INSERT INTO notifications (user_id, title, message, type)
                VALUES (?, 'Membership Payment Approved!', 'Your payment has been verified by the admin. Your membership pass is now ACTIVE!', 'success')
            ''', (pay['user_id'],))

    # 3. If linked to guest booking, approve guest booking
    if pay['guest_booking_id']:
        cursor.execute('''
            UPDATE guest_bookings
            SET payment_status = 'approved', approved_by = ?, approved_at = ?
            WHERE id = ?
        ''', (admin_id, now_str, pay['guest_booking_id']))
        if pay['user_id']:
            cursor.execute('''
                INSERT INTO notifications (user_id, title, message, type)
                VALUES (?, 'Guest Meal Approved!', 'Your guest meal payment was verified. Your entry QR is now available for entry!', 'success')
            ''', (pay['user_id'],))

    # 4. Audit Log
    cursor.execute('''
        INSERT INTO audit_logs (admin_id, action, target_type, target_id, details)
        VALUES (?, 'approve_payment', 'payment', ?, ?)
    ''', (admin_id, pay_id, f"Approved payment {pay['payment_code']} of ₹{pay['amount']} (Ref: {pay['transaction_reference']})."))

    conn.commit()
    conn.close()

    return jsonify({'success': True, 'message': f"Payment {pay['payment_code']} approved successfully! Customer pass is now active."})

@app.route('/api/admin/payments/reject', methods=['POST'])
@admin_required
def api_admin_reject_payment():
    admin_id = session['user_id']
    data = request.get_json() or {}
    pay_id = data.get('payment_id')
    reason = (data.get('reason') or 'Payment could not be verified with bank / UTR mismatch.').strip()

    if not pay_id:
        return jsonify({'success': False, 'message': 'Payment ID is required.'}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    pay = cursor.execute('SELECT * FROM payments WHERE id = ?', (pay_id,)).fetchone()
    if not pay:
        conn.close()
        return jsonify({'success': False, 'message': 'Payment record not found.'}), 404

    now_str = now_ist_str()

    cursor.execute('''
        UPDATE payments
        SET status = 'rejected', rejection_reason = ?, verified_by = ?, verified_at = ?
        WHERE id = ?
    ''', (reason, admin_id, now_str, pay_id))

    if pay['membership_id']:
        cursor.execute('''
            UPDATE memberships
            SET status = 'rejected', payment_status = 'rejected', rejection_reason = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (reason, pay['membership_id']))

    if pay['guest_booking_id']:
        cursor.execute('''
            UPDATE guest_bookings
            SET payment_status = 'rejected'
            WHERE id = ?
        ''', (pay['guest_booking_id'],))

    if pay['user_id']:
        cursor.execute('''
            INSERT INTO notifications (user_id, title, message, type)
            VALUES (?, 'Payment Verification Rejected', ?, 'warning')
        ''', (pay['user_id'], f"Your payment of ₹{pay['amount']} was rejected. Reason: {reason}"))

    cursor.execute('''
        INSERT INTO audit_logs (admin_id, action, target_type, target_id, details)
        VALUES (?, 'reject_payment', 'payment', ?, ?)
    ''', (admin_id, pay_id, f"Rejected payment {pay['payment_code']}. Reason: {reason}"))

    conn.commit()
    conn.close()

    return jsonify({'success': True, 'message': f"Payment {pay['payment_code']} has been rejected."})

@app.route('/api/admin/customers', methods=['GET'])
@admin_required
def api_admin_get_customers():
    search = request.args.get('search', '').strip().lower()
    status_filter = request.args.get('status', 'all')

    conn = get_db_connection()
    query = '''
        SELECT u.id, u.name, u.email, u.mobile, u.room_number, u.account_status, u.created_at,
               m.status as membership_status, m.start_date, m.end_date, p.name as plan_name,
               (SELECT COUNT(*) FROM attendance WHERE user_id = u.id) as total_attendances
        FROM users u
        LEFT JOIN (
            SELECT user_id, status, start_date, end_date, plan_id
            FROM memberships
            WHERE id IN (SELECT MAX(id) FROM memberships GROUP BY user_id)
        ) m ON u.id = m.user_id
        LEFT JOIN membership_plans p ON m.plan_id = p.id
        WHERE u.role = 'customer'
    '''
    params = []
    if search:
        query += ' AND (LOWER(u.name) LIKE ? OR u.mobile LIKE ? OR LOWER(u.email) LIKE ?)'
        wildcard = f'%{search}%'
        params.extend([wildcard, wildcard, wildcard])

    if status_filter != 'all':
        today_str = today_ist_str()
        if status_filter == 'active':
            query += ' AND m.status = "active" AND m.start_date <= ? AND m.end_date >= ?'
            params.extend([today_str, today_str])
        elif status_filter == 'pending':
            query += ' AND m.status = "pending_verification"'
        elif status_filter == 'expired':
            query += ' AND (m.status = "active" AND m.end_date < ?)'
            params.append(today_str)
        elif status_filter == 'inactive':
            query += ' AND u.account_status = "inactive"'

    query += ' ORDER BY u.id DESC'
    rows = conn.execute(query, params).fetchall()
    conn.close()

    res = []
    for r in rows:
        item = dict(r)
        item['start_date_formatted'] = format_ist_date(r['start_date'])
        item['end_date_formatted'] = format_ist_date(r['end_date'])
        item['registered_at_formatted'] = format_ist_datetime(r['created_at'])
        res.append(item)

    return jsonify({'success': True, 'customers': res})

@app.route('/api/admin/customers/add', methods=['POST'])
@admin_required
def api_admin_add_customer():
    data = request.get_json() or {}
    name = (data.get('name') or '').strip()
    email = (data.get('email') or '').strip().lower()
    mobile = (data.get('mobile') or '').strip()
    room = (data.get('room_number') or '').strip()
    password = data.get('password') or 'SmartMess@123'

    res = register_customer(name, email, mobile, password, password, room_number=room)
    if not res['success']:
        return jsonify(res), 400

    admin_id = session['user_id']
    conn = get_db_connection()
    conn.execute('''
        INSERT INTO audit_logs (admin_id, action, target_type, target_id, details)
        VALUES (?, 'add_customer', 'user', ?, ?)
    ''', (admin_id, res['user_id'], f"Admin created customer account for {name} ({mobile})"))
    conn.commit()
    conn.close()

    return jsonify({'success': True, 'message': f'Customer {name} added successfully!'})

@app.route('/api/admin/customers/update-status', methods=['POST'])
@admin_required
def api_admin_update_customer_status():
    data = request.get_json() or {}
    customer_id = data.get('customer_id')
    new_status = data.get('status')

    if not customer_id or new_status not in ['active', 'inactive']:
        return jsonify({'success': False, 'message': 'Invalid parameters.'}), 400

    conn = get_db_connection()
    conn.execute('UPDATE users SET account_status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?', (new_status, customer_id))
    conn.execute('''
        INSERT INTO audit_logs (admin_id, action, target_type, target_id, details)
        VALUES (?, 'update_user_status', 'user', ?, ?)
    ''', (session['user_id'], customer_id, f"Customer account status changed to {new_status}."))
    conn.commit()
    conn.close()

    return jsonify({'success': True, 'message': f'Customer status updated to {new_status}.'})

@app.route('/api/admin/memberships', methods=['GET'])
@admin_required
def api_admin_get_memberships():
    status_filter = request.args.get('status', 'all')
    conn = get_db_connection()

    query = '''
        SELECT m.id, m.user_id, m.start_date, m.end_date, m.status, m.payment_status, m.created_at, m.approved_at,
               u.name as customer_name, u.email as customer_email, u.mobile as customer_mobile, u.room_number,
               p.name as plan_name, p.price, p.duration_months
        FROM memberships m
        JOIN users u ON m.user_id = u.id
        JOIN membership_plans p ON m.plan_id = p.id
    '''
    params = []
    if status_filter != 'all':
        query += ' WHERE m.status = ?'
        params.append(status_filter)

    query += ' ORDER BY m.id DESC'
    rows = conn.execute(query, params).fetchall()
    conn.close()

    res = []
    for r in rows:
        item = dict(r)
        item['start_date_formatted'] = format_ist_date(r['start_date'])
        item['end_date_formatted'] = format_ist_date(r['end_date'])
        item['submitted_at_formatted'] = format_ist_datetime(r['created_at'])
        item['approved_at_formatted'] = format_ist_datetime(r['approved_at'], fallback='Awaiting verification')
        res.append(item)

    return jsonify({'success': True, 'memberships': res})

@app.route('/api/admin/memberships/record-offline', methods=['POST'])
@admin_required
def api_admin_record_offline_membership():
    admin_id = session['user_id']
    data = request.get_json() or {}
    user_id = data.get('user_id')
    plan_id = data.get('plan_id')
    payment_method = data.get('payment_method', 'Cash')
    txn_ref = data.get('transaction_reference', '').strip()
    start_date = data.get('start_date') or today_ist_str()

    if not user_id or not plan_id:
        return jsonify({'success': False, 'message': 'Customer and plan selection required.'}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    plan = cursor.execute('SELECT * FROM membership_plans WHERE id = ?', (plan_id,)).fetchone()
    if not plan:
        conn.close()
        return jsonify({'success': False, 'message': 'Plan not found.'}), 404

    authoritative_price = plan['price']
    if plan['code'] == 'monthly':
        setting = cursor.execute('SELECT setting_value FROM system_settings WHERE setting_key = "monthly_plan_price"').fetchone()
        if setting:
            authoritative_price = float(setting['setting_value'])

    start_dt = parse_datetime(start_date)
    end_dt = start_dt + timedelta(days=plan['duration_months'] * 30)
    end_date = end_dt.strftime('%Y-%m-%d')

    now_str = now_ist_str()

    cursor.execute('''
        INSERT INTO memberships (user_id, plan_id, start_date, end_date, status, payment_status, approved_by, approved_at)
        VALUES (?, ?, ?, ?, 'active', 'approved', ?, ?)
    ''', (user_id, plan_id, start_date, end_date, admin_id, now_str))
    mem_id = cursor.lastrowid

    pay_code = f"OFF-{now_ist().strftime('%Y%m%d%H%M%S')}-{secrets.token_hex(2).upper()}"
    cursor.execute('''
        INSERT INTO payments (payment_code, user_id, membership_id, amount, method, transaction_reference, status, verified_by, verified_at, notes)
        VALUES (?, ?, ?, ?, ?, ?, 'approved', ?, ?, 'Offline payment recorded and approved by admin.')
    ''', (pay_code, user_id, mem_id, authoritative_price, payment_method, txn_ref or 'CASH/COUNTER', admin_id, now_str))

    cursor.execute('''
        INSERT INTO notifications (user_id, title, message, type)
        VALUES (?, 'Offline Membership Activated', ?, 'success')
    ''', (user_id, f"Admin activated your {plan['name']} (₹{authoritative_price:,.2f}) via {payment_method}."))

    cursor.execute('''
        INSERT INTO audit_logs (admin_id, action, target_type, target_id, details)
        VALUES (?, 'record_offline_membership', 'membership', ?, ?)
    ''', (admin_id, mem_id, f"Recorded offline {payment_method} membership of ₹{authoritative_price} for user ID {user_id}."))

    conn.commit()
    conn.close()

    return jsonify({'success': True, 'message': 'Offline membership recorded and activated successfully!'})

@app.route('/api/admin/memberships/update-config', methods=['POST'])
@admin_required
def api_admin_update_monthly_price():
    data = request.get_json() or {}
    new_price = data.get('monthly_price') if data.get('monthly_price') is not None else data.get('price')
    try:
        new_price = float(new_price)
        if new_price <= 0:
            raise ValueError()
    except Exception:
        return jsonify({'success': False, 'message': 'Please provide a valid positive price.'}), 400

    conn = get_db_connection()
    conn.execute('''
        INSERT INTO system_settings (setting_key, setting_value, updated_at)
        VALUES ('monthly_plan_price', ?, CURRENT_TIMESTAMP)
        ON CONFLICT(setting_key) DO UPDATE SET setting_value = excluded.setting_value, updated_at = CURRENT_TIMESTAMP
    ''', (str(new_price),))
    conn.commit()
    conn.close()

    return jsonify({'success': True, 'message': f'Monthly membership price updated to ₹{new_price:,.2f}.'})

@app.route('/api/admin/guest-bookings', methods=['GET'])
@admin_required
def api_admin_get_guest_bookings():
    conn = get_db_connection()
    bookings = conn.execute('''
        SELECT g.*, u.name as customer_name, p.payment_code, p.method as payment_method
        FROM guest_bookings g
        LEFT JOIN users u ON g.user_id = u.id
        LEFT JOIN payments p ON g.payment_id = p.id
        ORDER BY g.id DESC
    ''').fetchall()
    conn.close()

    res = []
    for b in bookings:
        item = dict(b)
        item['booking_date_formatted'] = format_ist_date(b['booking_date'])
        item['created_at_formatted'] = format_ist_datetime(b['created_at'])
        res.append(item)

    return jsonify({'success': True, 'bookings': res})

@app.route('/api/admin/guest-bookings/record-offline', methods=['POST'])
@admin_required
def api_admin_record_offline_guest():
    admin_id = session['user_id']
    data = request.get_json() or {}
    guest_name = (data.get('guest_name') or '').strip()
    guest_mobile = (data.get('guest_mobile') or '').strip()
    booking_date = data.get('booking_date') or today_ist_str()
    meal_session = (data.get('meal_session') or 'lunch').lower()
    payment_method = data.get('payment_method', 'Cash')

    if not guest_name or not guest_mobile:
        return jsonify({'success': False, 'message': 'Guest name and mobile number required.'}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    price_key = 'guest_lunch_price' if meal_session == 'lunch' else 'guest_dinner_price'
    setting = cursor.execute('SELECT setting_value FROM system_settings WHERE setting_key = ?', (price_key,)).fetchone()
    authoritative_price = float(setting['setting_value']) if setting else 80.0

    now_str = now_ist_str()

    cursor.execute('''
        INSERT INTO guest_bookings (guest_name, guest_mobile, booking_date, meal_session, price, payment_status, approved_by, approved_at)
        VALUES (?, ?, ?, ?, ?, 'approved', ?, ?)
    ''', (guest_name, guest_mobile, booking_date, meal_session, authoritative_price, admin_id, now_str))
    booking_id = cursor.lastrowid

    pay_code = f"GB-OFF-{now_ist().strftime('%Y%m%d%H%M%S')}-{secrets.token_hex(2).upper()}"
    cursor.execute('''
        INSERT INTO payments (payment_code, guest_booking_id, amount, method, transaction_reference, status, verified_by, verified_at, notes)
        VALUES (?, ?, ?, ?, 'OFFLINE/COUNTER', 'approved', ?, ?, 'Offline guest booking recorded by admin.')
    ''', (pay_code, booking_id, authoritative_price, payment_method, admin_id, now_str))
    pay_id = cursor.lastrowid

    cursor.execute('UPDATE guest_bookings SET payment_id = ? WHERE id = ?', (pay_id, booking_id))

    cursor.execute('''
        INSERT INTO audit_logs (admin_id, action, target_type, target_id, details)
        VALUES (?, 'record_offline_guest', 'guest_booking', ?, ?)
    ''', (admin_id, booking_id, f"Recorded offline {payment_method} guest meal for {guest_name} ({meal_session})."))

    conn.commit()
    conn.close()

    return jsonify({'success': True, 'message': f'Offline guest meal for {guest_name} recorded successfully!'})

@app.route('/api/admin/menu', methods=['GET'])
@admin_required
def api_admin_get_menu():
    date_str = request.args.get('date', today_ist_str())
    conn = get_db_connection()
    menu = conn.execute('SELECT * FROM menus WHERE menu_date = ?', (date_str,)).fetchone()
    conn.close()
    return jsonify({'success': True, 'menu': dict(menu) if menu else None, 'date': date_str, 'date_formatted': format_ist_date(date_str)})

@app.route('/api/admin/menu/save', methods=['POST'])
@admin_required
def api_admin_save_menu():
    admin_id = session['user_id']
    data = request.get_json() or {}
    menu_date = data.get('menu_date') or today_ist_str()
    lunch_items = (data.get('lunch_items') or '').strip()
    dinner_items = (data.get('dinner_items') or '').strip()
    lunch_desc = (data.get('lunch_description') or '').strip()
    dinner_desc = (data.get('dinner_description') or '').strip()
    is_published = 1 if data.get('is_published', True) else 0

    if not lunch_items or not dinner_items:
        return jsonify({'success': False, 'message': 'Please provide items for both Lunch and Dinner.'}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute('''
        INSERT INTO menus (menu_date, lunch_items, dinner_items, lunch_description, dinner_description, is_published, created_by, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(menu_date) DO UPDATE SET
            lunch_items = excluded.lunch_items,
            dinner_items = excluded.dinner_items,
            lunch_description = excluded.lunch_description,
            dinner_description = excluded.dinner_description,
            is_published = excluded.is_published,
            updated_at = CURRENT_TIMESTAMP
    ''', (menu_date, lunch_items, dinner_items, lunch_desc, dinner_desc, is_published, admin_id))

    cursor.execute('''
        INSERT INTO audit_logs (admin_id, action, target_type, details)
        VALUES (?, 'update_menu', 'menu', ?)
    ''', (admin_id, f"Updated menu for {format_ist_date(menu_date)} (Published={is_published})."))

    conn.commit()
    conn.close()

    return jsonify({'success': True, 'message': f'Menu for {format_ist_date(menu_date)} saved successfully!'})

@app.route('/api/admin/polls', methods=['GET'])
@admin_required
def api_admin_get_polls():
    conn = get_db_connection()
    polls = conn.execute('SELECT * FROM polls ORDER BY id DESC').fetchall()

    poll_list = []
    for p in polls:
        item = dict(p)
        item['options'] = json.loads(p['options_json'])
        item['end_time_formatted'] = format_ist_date(p['end_time'])
        votes = conn.execute('''
            SELECT selected_option, COUNT(*) as cnt
            FROM poll_votes WHERE poll_id = ? GROUP BY selected_option
        ''', (p['id'],)).fetchall()
        item['vote_counts'] = {v['selected_option']: v['cnt'] for v in votes}
        item['total_votes'] = sum(item['vote_counts'].values())
        poll_list.append(item)

    conn.close()
    return jsonify({'success': True, 'polls': poll_list})

@app.route('/api/admin/polls/create', methods=['POST'])
@admin_required
def api_admin_create_poll():
    admin_id = session['user_id']
    data = request.get_json() or {}
    title = (data.get('title') or '').strip()
    desc = (data.get('description') or '').strip()
    options = data.get('options', [])
    default_choice = (data.get('default_choice') or 'Normal Meal').strip()
    days_duration = int(data.get('duration_days', 3))

    if not title:
        return jsonify({'success': False, 'message': 'Poll title is required.'}), 400
    if len(options) < 2:
        return jsonify({'success': False, 'message': 'Please provide at least two poll options.'}), 400

    now_dt = now_ist()
    start_time = now_dt.strftime('%Y-%m-%d %H:%M:%S')
    end_time = (now_dt + timedelta(days=days_duration)).strftime('%Y-%m-%d %H:%M:%S')

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO polls (title, description, options_json, start_time, end_time, status, default_choice, created_by)
        VALUES (?, ?, ?, ?, ?, 'open', ?, ?)
    ''', (title, desc, json.dumps(options), start_time, end_time, default_choice, admin_id))
    new_poll_id = cursor.lastrowid

    cursor.execute('''
        INSERT INTO audit_logs (admin_id, action, target_type, target_id, details)
        VALUES (?, 'create_poll', 'poll', ?, ?)
    ''', (admin_id, new_poll_id, f"Created new poll '{title}'."))

    conn.commit()
    conn.close()

    return jsonify({'success': True, 'message': 'New poll published successfully!', 'poll_id': new_poll_id})

@app.route('/api/admin/polls/close', methods=['POST'])
@admin_required
def api_admin_close_poll():
    admin_id = session['user_id']
    data = request.get_json() or {}
    poll_id = data.get('poll_id')

    if not poll_id:
        return jsonify({'success': False, 'message': 'Poll ID required.'}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    poll = cursor.execute('SELECT * FROM polls WHERE id = ?', (poll_id,)).fetchone()
    if not poll:
        conn.close()
        return jsonify({'success': False, 'message': 'Poll not found.'}), 404

    cursor.execute('UPDATE polls SET status = "closed" WHERE id = ?', (poll_id,))

    votes = cursor.execute('''
        SELECT selected_option, COUNT(*) as cnt
        FROM poll_votes WHERE poll_id = ?
        GROUP BY selected_option ORDER BY cnt DESC LIMIT 1
    ''', (poll_id,)).fetchone()

    final_result = votes['selected_option'] if votes else poll['default_choice']

    cursor.execute('''
        INSERT INTO audit_logs (admin_id, action, target_type, target_id, details)
        VALUES (?, 'close_poll', 'poll', ?, ?)
    ''', (admin_id, poll_id, f"Closed poll '{poll['title']}'. Winning choice: {final_result}."))

    conn.commit()
    conn.close()

    return jsonify({'success': True, 'message': f'Poll closed. Winning selection: {final_result}'})

@app.route('/api/admin/scan-qr', methods=['POST'])
@admin_required
def api_admin_scan_qr():
    admin_id = session['user_id']
    data = request.get_json() or {}
    token_value = data.get('token', '')

    res = process_qr_scan(token_value, admin_id)
    status_code = 200 if res['success'] else 400
    return jsonify(res), status_code

@app.route('/api/admin/attendance', methods=['GET'])
@admin_required
def api_admin_attendance():
    date_filter = request.args.get('date', today_ist_str())
    session_filter = request.args.get('session', 'all')
    search = request.args.get('search', '').strip().lower()

    conn = get_db_connection()
    query = '''
        SELECT a.id, a.attendance_date, a.meal_session, a.check_in_at, a.check_out_at,
               a.time_spent_text, a.entry_type, a.status,
               u.name as user_name, u.mobile as user_mobile, u.room_number, u.email as user_email
        FROM attendance a
        JOIN users u ON a.user_id = u.id
        WHERE a.attendance_date = ?
    '''
    params = [date_filter]

    if session_filter != 'all':
        query += ' AND a.meal_session = ?'
        params.append(session_filter)

    if search:
        query += ' AND (LOWER(u.name) LIKE ? OR u.mobile LIKE ?)'
        wildcard = f'%{search}%'
        params.extend([wildcard, wildcard])

    query += ' ORDER BY a.id DESC'
    rows = conn.execute(query, params).fetchall()
    conn.close()

    res = []
    for r in rows:
        res.append({
            'id': r['id'],
            'customer_name': r['user_name'],
            'customer_mobile': r['user_mobile'],
            'room_number': r['room_number'] or '-',
            'date_formatted': format_ist_date(r['attendance_date']),
            'meal_session': r['meal_session'],
            'check_in_time': format_ist_time(r['check_in_at']),
            'check_out_time': format_ist_time(r['check_out_at'], fallback='Inside (Not checked out)'),
            'time_spent': r['time_spent_text'] or ('Inside' if not r['check_out_at'] else '-'),
            'entry_type': r['entry_type'],
            'status': r['status']
        })

    return jsonify({'success': True, 'attendance': res})

@app.route('/api/admin/attendance/export-csv', methods=['GET'])
@admin_required
def api_admin_export_attendance_csv():
    date_filter = request.args.get('date', today_ist_str())
    conn = get_db_connection()
    rows = conn.execute('''
        SELECT a.id, a.attendance_date, a.meal_session, a.check_in_at, a.check_out_at,
               a.time_spent_text, a.entry_type, a.status,
               u.name as user_name, u.mobile as user_mobile, u.room_number
        FROM attendance a
        JOIN users u ON a.user_id = u.id
        WHERE a.attendance_date = ?
        ORDER BY a.id ASC
    ''', (date_filter,)).fetchall()
    conn.close()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Record ID', 'Customer Name', 'Mobile Number', 'Room', 'Date', 'Meal Session', 'Check-in Time', 'Check-out Time', 'Duration', 'Type', 'Status'])

    for r in rows:
        writer.writerow([
            r['id'],
            r['user_name'],
            r['user_mobile'],
            r['room_number'] or '',
            format_ist_date(r['attendance_date']),
            r['meal_session'].capitalize(),
            format_ist_time(r['check_in_at']),
            format_ist_time(r['check_out_at'], fallback='Inside (Not checked out)'),
            r['time_spent_text'] or ('Inside' if not r['check_out_at'] else '-'),
            r['entry_type'].capitalize(),
            r['status'].capitalize()
        ])

    output.seek(0)
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment;filename=attendance_{date_filter}.csv"}
    )

@app.route('/api/admin/payments', methods=['GET'])
@admin_required
def api_admin_get_payments():
    status_filter = request.args.get('status', 'all')
    method_filter = request.args.get('method', 'all')

    conn = get_db_connection()
    query = '''
        SELECT p.*, u.name as customer_name, u.mobile as customer_mobile,
               u2.name as verified_by_name
        FROM payments p
        LEFT JOIN users u ON p.user_id = u.id
        LEFT JOIN users u2 ON p.verified_by = u2.id
    '''
    conditions = []
    params = []

    if status_filter != 'all':
        conditions.append('p.status = ?')
        params.append(status_filter)

    if method_filter != 'all':
        conditions.append('p.method = ?')
        params.append(method_filter)

    if conditions:
        query += ' WHERE ' + ' AND '.join(conditions)

    query += ' ORDER BY p.id DESC'
    rows = conn.execute(query, params).fetchall()
    conn.close()

    res = []
    for r in rows:
        item = dict(r)
        item['submitted_at_formatted'] = format_ist_datetime(r['created_at'])
        item['verified_at_formatted'] = format_ist_datetime(r['verified_at'], fallback='Awaiting verification')
        item['verified_by_name'] = r['verified_by_name'] or '-'
        item['amount_formatted'] = f"₹{r['amount']:,.2f}"
        res.append(item)

    return jsonify({'success': True, 'payments': res})

@app.route('/api/admin/reports/financial', methods=['GET'])
@admin_required
def api_admin_financial_reports():
    conn = get_db_connection()
    today_str = today_ist_str()
    first_of_week = (now_ist().date() - timedelta(days=now_ist().weekday())).strftime('%Y-%m-%d')
    first_of_month = now_ist().strftime('%Y-%m-01')

    # Verified income ONLY: WHERE status IN ('approved', 'successful')
    today_inc = conn.execute('''
        SELECT COALESCE(SUM(amount), 0) FROM payments
        WHERE status IN ('approved', 'successful') AND DATE(created_at) = ?
    ''', (today_str,)).fetchone()[0]

    week_inc = conn.execute('''
        SELECT COALESCE(SUM(amount), 0) FROM payments
        WHERE status IN ('approved', 'successful') AND DATE(created_at) >= ?
    ''', (first_of_week,)).fetchone()[0]

    month_inc = conn.execute('''
        SELECT COALESCE(SUM(amount), 0) FROM payments
        WHERE status IN ('approved', 'successful') AND DATE(created_at) >= ?
    ''', (first_of_month,)).fetchone()[0]

    mem_inc = conn.execute('''
        SELECT COALESCE(SUM(amount), 0) FROM payments
        WHERE status IN ('approved', 'successful') AND membership_id IS NOT NULL
    ''').fetchone()[0]

    guest_inc = conn.execute('''
        SELECT COALESCE(SUM(amount), 0) FROM payments
        WHERE status IN ('approved', 'successful') AND guest_booking_id IS NOT NULL
    ''').fetchone()[0]

    method_rows = conn.execute('''
        SELECT method, COALESCE(SUM(amount), 0) as total, COUNT(*) as cnt
        FROM payments
        WHERE status IN ('approved', 'successful')
        GROUP BY method
    ''').fetchall()

    status_rows = conn.execute('''
        SELECT status, COUNT(*) as cnt, COALESCE(SUM(amount), 0) as total
        FROM payments
        GROUP BY status
    ''').fetchall()

    conn.close()

    return jsonify({
        'success': True,
        'summary': {
            'today': today_inc,
            'week': week_inc,
            'month': month_inc,
            'total_received': mem_inc + guest_inc,
            'membership_income': mem_inc,
            'guest_meal_income': guest_inc
        },
        'methods': [dict(m) for m in method_rows],
        'statuses': [dict(s) for s in status_rows]
    })

@app.route('/api/admin/reports/financial/export-csv', methods=['GET'])
@admin_required
def api_admin_export_financial_csv():
    conn = get_db_connection()
    rows = conn.execute('''
        SELECT p.payment_code, p.amount, p.currency, p.method, p.transaction_reference,
               p.status, p.created_at, p.verified_at,
               u.name as customer_name, u.mobile as customer_mobile,
               u2.name as verified_by_name,
               CASE
                   WHEN p.membership_id IS NOT NULL THEN 'Membership'
                   WHEN p.guest_booking_id IS NOT NULL THEN 'Guest Meal'
                   ELSE 'Other'
               END as purpose
        FROM payments p
        LEFT JOIN users u ON p.user_id = u.id
        LEFT JOIN users u2 ON p.verified_by = u2.id
        ORDER BY p.id ASC
    ''').fetchall()
    conn.close()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Payment ID', 'Customer Name', 'Mobile', 'Purpose', 'Amount (INR)', 'Method', 'UTR / Ref', 'Status', 'Submitted At', 'Verified At', 'Verified By'])

    for r in rows:
        writer.writerow([
            r['payment_code'],
            r['customer_name'] or 'Walk-in Guest',
            r['customer_mobile'] or '-',
            r['purpose'],
            r['amount'],
            r['method'],
            r['transaction_reference'] or '-',
            r['status'].capitalize(),
            format_ist_datetime(r['created_at']),
            format_ist_datetime(r['verified_at'], fallback='Awaiting verification'),
            r['verified_by_name'] or '-'
        ])

    output.seek(0)
    today_str = today_ist_str()
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment;filename=financial_report_{today_str}.csv"}
    )

@app.route('/api/admin/system-settings', methods=['GET', 'POST'])
@admin_required
def api_admin_system_settings():
    conn = get_db_connection()
    if request.method == 'POST':
        data = request.get_json() or {}
        cursor = conn.cursor()
        for k, v in data.items():
            cursor.execute('''
                INSERT INTO system_settings (setting_key, setting_value, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(setting_key) DO UPDATE SET setting_value = excluded.setting_value, updated_at = CURRENT_TIMESTAMP
            ''', (k, str(v)))
        conn.commit()
        conn.close()
        return jsonify({'success': True, 'message': 'System settings updated successfully!'})

    rows = conn.execute('SELECT setting_key, setting_value FROM system_settings').fetchall()
    conn.close()
    settings_dict = {r['setting_key']: r['setting_value'] for r in rows}
    return jsonify({'success': True, 'settings': settings_dict})

# -------------------------------------------------------------
# RUN APPLICATION
# -------------------------------------------------------------

if __name__ == '__main__':
    port = int(os.getenv('PORT', 5000))
    debug = os.getenv('FLASK_DEBUG', 'False').lower() in ['true', '1']
    print(f"Starting SMART MESS MANAGEMENT SYSTEM on http://127.0.0.1:{port}")
    app.run(host='0.0.0.0', port=port, debug=debug)
