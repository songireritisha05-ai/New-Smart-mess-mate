import os
import io
import base64
import hashlib
import secrets
from datetime import datetime, timedelta
import qrcode
from database import get_db_connection
from time_utils import now_ist, now_ist_str, today_ist_str, format_ist_datetime, format_ist_date, format_ist_time, format_duration, parse_datetime

def get_current_meal_session(dt=None):
    if dt is None:
        dt = now_ist()
    hour = dt.hour + (dt.minute / 60.0)
    
    # Between 6:00 AM and 16:00 (4:00 PM) -> Lunch session
    if 6.0 <= hour < 16.0:
        return 'lunch'
    # Otherwise -> Dinner session
    else:
        return 'dinner'

def check_customer_eligibility(user_id, target_date, meal_session):
    """
    Checks if a user is eligible for meal entry on target_date for meal_session.
    Eligible if:
    1. Has an 'active' membership where target_date is between start_date and end_date,
       and payment_status in ('approved', 'successful').
    OR
    2. Has a 'guest_booking' for target_date and meal_session with payment_status in ('approved', 'successful').
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    # 1. Check User Account Status
    cursor.execute('SELECT account_status FROM users WHERE id = ?', (user_id,))
    user = cursor.fetchone()
    if not user or user['account_status'] != 'active':
        conn.close()
        return {'eligible': False, 'reason': 'Account is inactive or suspended. Please contact mess management.'}

    # 2. Check Active Membership
    cursor.execute('''
        SELECT m.id, m.status, m.payment_status, m.start_date, m.end_date, m.rejection_reason, p.name as plan_name
        FROM memberships m
        JOIN membership_plans p ON m.plan_id = p.id
        WHERE m.user_id = ?
        ORDER BY m.id DESC LIMIT 1
    ''', (user_id,))
    membership = cursor.fetchone()

    if membership:
        if membership['status'] in ('pending', 'pending_verification') or membership['payment_status'] == 'pending_verification':
            conn.close()
            r = f'Your {membership["plan_name"]} is awaiting admin payment verification.'
            return {'eligible': False, 'reason': r, 'message': r}
        elif membership['status'] == 'rejected' or membership['payment_status'] == 'rejected':
            reason = membership['rejection_reason'] or 'Payment rejected by administration.'
            conn.close()
            r = f'Membership rejected: {reason}'
            return {'eligible': False, 'reason': r, 'message': r}
        elif membership['status'] == 'active':
            if membership['payment_status'] not in ('approved', 'successful'):
                conn.close()
                r = f'Membership payment is {membership["payment_status"]}. Awaiting admin verification.'
                return {'eligible': False, 'reason': r, 'message': r}
            
            # Check date range
            if membership['start_date'] <= target_date <= membership['end_date']:
                conn.close()
                return {
                    'eligible': True,
                    'type': 'member',
                    'plan_name': membership['plan_name'],
                    'reference_id': membership['id']
                }
            elif target_date > membership['end_date']:
                conn.close()
                r = f'Membership expired on {format_ist_date(membership["end_date"])}. Please renew.'
                return {'eligible': False, 'reason': r, 'message': r}
            elif target_date < membership['start_date']:
                conn.close()
                r = f'Membership starts on {format_ist_date(membership["start_date"])}.'
                return {'eligible': False, 'reason': r, 'message': r}

    # 3. Check Guest Booking for today
    cursor.execute('''
        SELECT id, payment_status
        FROM guest_bookings
        WHERE user_id = ? AND booking_date = ? AND meal_session = ?
        ORDER BY id DESC LIMIT 1
    ''', (user_id, target_date, meal_session))
    guest = cursor.fetchone()

    if guest:
        if guest['payment_status'] in ('approved', 'successful'):
            conn.close()
            return {
                'eligible': True,
                'type': 'guest',
                'plan_name': f'Guest Meal ({meal_session.capitalize()})',
                'reference_id': guest['id']
            }
        elif guest['payment_status'] == 'pending_verification':
            conn.close()
            r = f'Guest meal for {meal_session.capitalize()} is awaiting admin payment verification.'
            return {'eligible': False, 'reason': r, 'message': r}
        else:
            conn.close()
            r = f'Guest meal payment status is {guest["payment_status"]}. Entry unavailable.'
            return {'eligible': False, 'reason': r, 'message': r}

    conn.close()
    r = f'No approved membership or guest meal booking found for {format_ist_date(target_date)} ({meal_session.capitalize()}).'
    return {'eligible': False, 'reason': r, 'message': r}

def generate_customer_qr(user_id, target_date=None, meal_session=None):
    if not target_date:
        target_date = today_ist_str()
    if not meal_session:
        meal_session = get_current_meal_session()

    eligibility = check_customer_eligibility(user_id, target_date, meal_session)
    if not eligibility['eligible']:
        return {
            'success': False,
            'eligible': False,
            'message': eligibility['reason'],
            'target_date': target_date,
            'meal_session': meal_session
        }

    conn = get_db_connection()
    cursor = conn.cursor()

    # Check if a valid token already exists for this session today
    cursor.execute('''
        SELECT id, token_value, expires_at, status
        FROM qr_tokens
        WHERE user_id = ? AND meal_date = ? AND meal_session = ?
        ORDER BY id DESC LIMIT 1
    ''', (user_id, target_date, meal_session))
    existing_token = cursor.fetchone()

    # Check attendance status to see if already checked in or checked out
    cursor.execute('''
        SELECT check_in_at, check_out_at, status, time_spent_text
        FROM attendance
        WHERE user_id = ? AND attendance_date = ? AND meal_session = ?
    ''', (user_id, target_date, meal_session))
    attendance_record = cursor.fetchone()

    attendance_status = 'not_checked_in'
    time_spent = '-'
    if attendance_record:
        if attendance_record['check_out_at']:
            attendance_status = 'checked_out'
            time_spent = attendance_record['time_spent_text'] or format_duration(attendance_record['check_in_at'], attendance_record['check_out_at'])
        else:
            attendance_status = 'checked_in'
            time_spent = 'Inside (Active)'

    now_dt = now_ist()

    if existing_token and now_dt < parse_datetime(existing_token['expires_at']):
        token_value = existing_token['token_value']
        expires_at = existing_token['expires_at']
    else:
        # Generate new cryptographically secure token
        token_value = f"SMM-{user_id}-{meal_session.upper()[:1]}-{secrets.token_urlsafe(24)}"
        token_hash = hashlib.sha256(token_value.encode()).hexdigest()
        
        # Token valid until end of the day (8 hours)
        expires_at = (now_dt + timedelta(hours=8)).strftime('%Y-%m-%d %H:%M:%S')

        cursor.execute('''
            INSERT INTO qr_tokens (user_id, token_hash, token_value, meal_date, meal_session, purpose, reference_id, expires_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            user_id,
            token_hash,
            token_value,
            target_date,
            meal_session,
            eligibility['type'],
            eligibility['reference_id'],
            expires_at
        ))
        conn.commit()

    conn.close()

    # Generate QR Code image (base64 PNG) with dark navy modules and crisp white background for high contrast scanning
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=3,
    )
    qr.add_data(token_value)
    qr.make(fit=True)

    img = qr.make_image(fill_color="#17213d", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    qr_b64 = base64.b64encode(buffer.getvalue()).decode('utf-8')
    qr_image_data = f"data:image/png;base64,{qr_b64}"

    return {
        'success': True,
        'eligible': True,
        'token_value': token_value,
        'qr_image': qr_image_data,
        'meal_date': target_date,
        'meal_date_formatted': format_ist_date(target_date),
        'meal_session': meal_session,
        'plan_name': eligibility['plan_name'],
        'entry_type': eligibility['type'],
        'expires_at': format_ist_time(expires_at),
        'attendance_status': attendance_status,
        'time_spent': time_spent
    }

def process_qr_scan(token_value, admin_id):
    """
    Authoritative backend scan processing:
    Validates token, checks eligibility, verifies date and session.
    FIRST VALID SCAN  -> CHECK-IN SUCCESSFUL (stores check-in timestamp)
    SECOND VALID SCAN -> CHECK-OUT SUCCESSFUL (stores check-out timestamp, calculates time spent)
    Duplicate rapid scan protection with cooldown debounce.
    """
    token_value = (token_value or '').strip()
    if not token_value:
        return {'success': False, 'message': 'Empty QR token scanned.'}

    conn = get_db_connection()
    cursor = conn.cursor()

    # Look up token
    cursor.execute('''
        SELECT t.id, t.user_id, t.meal_date, t.meal_session, t.purpose, t.reference_id,
               t.status as token_status, t.expires_at, t.checkin_at, t.checkout_at,
               u.name as user_name, u.email as user_email, u.mobile as user_mobile, u.account_status, u.room_number
        FROM qr_tokens t
        JOIN users u ON t.user_id = u.id
        WHERE t.token_value = ?
    ''', (token_value,))
    token_row = cursor.fetchone()

    if not token_row:
        conn.close()
        return {'success': False, 'message': 'Invalid QR Token. Token does not exist in mess records.'}

    user_id = token_row['user_id']
    target_date = token_row['meal_date']
    meal_session = token_row['meal_session']
    today_str = today_ist_str()

    # Date check
    if target_date != today_str:
        conn.close()
        return {
            'success': False,
            'message': f'Date Mismatch: This QR is issued for {format_ist_date(target_date)}, not today ({format_ist_date(today_str)}).'
        }

    # Expiry check
    expires_dt = parse_datetime(token_row['expires_at'])
    if now_ist() > expires_dt:
        conn.close()
        return {'success': False, 'message': 'This QR token has expired. Please refresh your QR pass.'}

    # Re-verify eligibility on the backend
    eligibility = check_customer_eligibility(user_id, target_date, meal_session)
    if not eligibility['eligible']:
        conn.close()
        return {'success': False, 'message': f'Admission Ineligible: {eligibility["reason"]}'}

    # Fetch current attendance record for today & session
    cursor.execute('''
        SELECT id, check_in_at, check_out_at, status
        FROM attendance
        WHERE user_id = ? AND attendance_date = ? AND meal_session = ?
    ''', (user_id, target_date, meal_session))
    att_record = cursor.fetchone()

    now_str = now_ist_str()
    now_dt = now_ist()

    # 1. FIRST SCAN: No attendance record exists for this session -> Record Check-in
    if not att_record:
        cursor.execute('''
            INSERT INTO attendance (user_id, attendance_date, meal_session, check_in_at, qr_token_id, entry_type, reference_id, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'checked_in')
        ''', (
            user_id,
            target_date,
            meal_session,
            now_str,
            token_row['id'],
            token_row['purpose'],
            token_row['reference_id']
        ))
        att_id = cursor.lastrowid

        # Update qr_token checkin timestamp (keep token active for checkout!)
        cursor.execute('''
            UPDATE qr_tokens
            SET checkin_at = ?, status = 'checked_in'
            WHERE id = ?
        ''', (now_str, token_row['id']))

        # Audit log
        cursor.execute('''
            INSERT INTO audit_logs (admin_id, action, target_type, target_id, details)
            VALUES (?, 'qr_check_in', 'attendance', ?, ?)
        ''', (admin_id, att_id, f"Customer {token_row['user_name']} checked in for {meal_session}."))

        conn.commit()
        conn.close()

        return {
            'success': True,
            'action': 'check_in',
            'message': f"CHECK-IN SUCCESSFUL: Welcome {token_row['user_name']} to {meal_session.capitalize()}!",
            'user': {
                'id': user_id,
                'name': token_row['user_name'],
                'mobile': token_row['user_mobile'],
                'room': token_row['room_number'] or 'N/A',
                'meal_session': meal_session.capitalize(),
                'entry_type': token_row['purpose'].capitalize(),
                'check_in_at': format_ist_time(now_str),
                'date': format_ist_date(target_date)
            }
        }

    # 2. ALREADY CHECKED IN: Verify cooldown or proceed to Check-out
    check_in_dt = parse_datetime(att_record['check_in_at'])
    
    # Duplicate scan cooldown: If scanned within 5 seconds of check-in, reject duplicate camera read
    if (now_dt - check_in_dt).total_seconds() < 5:
        conn.close()
        return {
            'success': False,
            'cooldown': True,
            'message': f"Already Checked-In just now. Please wait before scanning again for check-out."
        }

    # If already checked out
    if att_record['check_out_at']:
        conn.close()
        return {
            'success': False,
            'action': 'already_completed',
            'message': f"{token_row['user_name']} has already completed {meal_session.capitalize()} entry & exit today. No further admissions permitted."
        }

    # 3. SECOND SCAN: Record Check-out on the same attendance session!
    time_spent_text = format_duration(att_record['check_in_at'], now_str)
    mins = int((now_dt - check_in_dt).total_seconds() // 60)

    cursor.execute('''
        UPDATE attendance
        SET check_out_at = ?, time_spent_minutes = ?, time_spent_text = ?, status = 'checked_out', updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
    ''', (now_str, mins, time_spent_text, att_record['id']))

    cursor.execute('''
        UPDATE qr_tokens
        SET checkout_at = ?, status = 'checked_out', is_used = 1
        WHERE id = ?
    ''', (now_str, token_row['id']))

    # Audit log
    cursor.execute('''
        INSERT INTO audit_logs (admin_id, action, target_type, target_id, details)
        VALUES (?, 'qr_check_out', 'attendance', ?, ?)
    ''', (admin_id, att_record['id'], f"Customer {token_row['user_name']} checked out from {meal_session} (Time spent: {time_spent_text})."))

    conn.commit()
    conn.close()

    return {
        'success': True,
        'action': 'check_out',
        'message': f"CHECK-OUT SUCCESSFUL: {token_row['user_name']} checked out from {meal_session.capitalize()}!",
        'time_spent': time_spent_text,
        'user': {
            'id': user_id,
            'name': token_row['user_name'],
            'mobile': token_row['user_mobile'],
            'room': token_row['room_number'] or 'N/A',
            'meal_session': meal_session.capitalize(),
            'entry_type': token_row['purpose'].capitalize(),
            'check_in_at': format_ist_time(att_record['check_in_at']),
            'check_out_at': format_ist_time(now_str),
            'time_spent': time_spent_text,
            'time_spent_text': time_spent_text,
            'time_spent_minutes': mins
        }
    }
