import os
import sys
import unittest
import json
from datetime import datetime, timedelta

# Ensure parent directory is in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import app
from database import init_db, get_db_connection
from qr_service import process_qr_scan, generate_customer_qr, check_customer_eligibility

class SmartMessSystemTestCase(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        # Configure app for testing
        app.config['TESTING'] = True
        app.config['SECRET_KEY'] = 'test-secret-key-123'
        init_db()

    def setUp(self):
        self.client = app.test_client()

    # -------------------------------------------------------------
    # 1. AUTHENTICATION TESTS
    # -------------------------------------------------------------

    def test_01_customer_registration_success(self):
        import random
        email = f"testuser_{random.randint(100000, 999999)}@smartmess.com"
        mobile = f"98{random.randint(10000000, 99999999)}"
        res = self.client.post('/api/auth/register', json={
            'name': 'Test Student',
            'email': email,
            'mobile': mobile,
            'password': 'Password@123',
            'confirm_password': 'Password@123',
            'room_number': 'Room 101'
        })
        self.assertEqual(res.status_code, 200)
        data = json.loads(res.data)
        self.assertTrue(data['success'])

    def test_02_duplicate_email_rejection(self):
        res = self.client.post('/api/auth/register', json={
            'name': 'Duplicate User',
            'email': 'customer@smartmess.com', # Existing seeded customer
            'mobile': '9998887776',
            'password': 'Password@123',
            'confirm_password': 'Password@123'
        })
        self.assertEqual(res.status_code, 400)
        data = json.loads(res.data)
        self.assertFalse(data['success'])
        self.assertIn('already exists', data['message'])

    def test_03_duplicate_mobile_rejection(self):
        res = self.client.post('/api/auth/register', json={
            'name': 'Duplicate Mobile User',
            'email': 'unique_email_123@domain.com',
            'mobile': '9123456789', # Existing seeded mobile
            'password': 'Password@123',
            'confirm_password': 'Password@123'
        })
        self.assertEqual(res.status_code, 400)
        data = json.loads(res.data)
        self.assertFalse(data['success'])
        self.assertIn('already exists', data['message'])

    def test_04_customer_login_correct_and_incorrect_password(self):
        # Incorrect password
        res_fail = self.client.post('/api/auth/login', json={
            'identifier': 'customer@smartmess.com',
            'password': 'WrongPassword!',
            'role': 'customer'
        })
        self.assertEqual(res_fail.status_code, 401)
        data_fail = json.loads(res_fail.data)
        self.assertFalse(data_fail['success'])

        # Correct password
        res_ok = self.client.post('/api/auth/login', json={
            'identifier': 'customer@smartmess.com',
            'password': 'Customer@123',
            'role': 'customer'
        })
        self.assertEqual(res_ok.status_code, 200)
        data_ok = json.loads(res_ok.data)
        self.assertTrue(data_ok['success'])

    def test_05_admin_login(self):
        res = self.client.post('/api/auth/login', json={
            'identifier': 'admin@smartmess.com',
            'password': 'Admin@12345',
            'role': 'admin'
        })
        self.assertEqual(res.status_code, 200)
        data = json.loads(res.data)
        self.assertTrue(data['success'])
        self.assertEqual(data['user']['role'], 'admin')

    def test_06_customer_blocked_from_admin_routes(self):
        # Log in as customer
        self.client.post('/api/auth/login', json={
            'identifier': 'customer@smartmess.com',
            'password': 'Customer@123',
            'role': 'customer'
        })
        # Try to access admin dashboard stats
        res = self.client.get('/api/admin/dashboard-stats')
        self.assertEqual(res.status_code, 403)

    def test_07_password_reset_flow(self):
        # 1. Request reset
        res_req = self.client.post('/api/auth/forgot-password', json={
            'identifier': 'customer@smartmess.com'
        })
        self.assertEqual(res_req.status_code, 200)
        data_req = json.loads(res_req.data)
        token = data_req.get('token')
        self.assertIsNotNone(token)

        # 2. Confirm reset
        res_conf = self.client.post('/api/auth/reset-password', json={
            'token': token,
            'new_password': 'Customer@123',
            'confirm_password': 'Customer@123'
        })
        self.assertEqual(res_conf.status_code, 200)
        data_conf = json.loads(res_conf.data)
        self.assertTrue(data_conf['success'])

    # -------------------------------------------------------------
    # 2. MEMBERSHIP & GUEST MEAL TESTS
    # -------------------------------------------------------------

    def test_08_membership_plans_and_pricing(self):
        # Log in as customer
        self.client.post('/api/auth/login', json={
            'identifier': 'customer@smartmess.com',
            'password': 'Customer@123',
            'role': 'customer'
        })
        res = self.client.get('/api/customer/membership-plans')
        self.assertEqual(res.status_code, 200)
        data = json.loads(res.data)
        self.assertTrue(data['success'])
        self.assertGreaterEqual(len(data['plans']), 4)

    def test_09_guest_meal_booking(self):
        # Log in as customer
        self.client.post('/api/auth/login', json={
            'identifier': 'customer@smartmess.com',
            'password': 'Customer@123',
            'role': 'customer'
        })
        res = self.client.post('/api/customer/book-guest-meal', json={
            'meal_session': 'lunch',
            'booking_date': datetime.now().strftime('%Y-%m-%d'),
            'payment_method': 'Gateway',
            'transaction_reference': 'GW-TEST-123'
        })
        self.assertEqual(res.status_code, 200)
        data = json.loads(res.data)
        self.assertTrue(data['success'])

    # -------------------------------------------------------------
    # 3. MENU AND POLL TESTS
    # -------------------------------------------------------------

    def test_10_admin_menu_save_and_customer_view(self):
        # Log in as Admin
        self.client.post('/api/auth/login', json={
            'identifier': 'admin@smartmess.com',
            'password': 'Admin@12345',
            'role': 'admin'
        })
        today_str = datetime.now().strftime('%Y-%m-%d')
        res_save = self.client.post('/api/admin/menu/save', json={
            'menu_date': today_str,
            'lunch_items': 'Rajma Chawal, Boondi Raita, Salad, Gulab Jamun',
            'dinner_items': 'Palak Paneer, Tawa Roti, Jeera Rice, Kheer',
            'is_published': True
        })
        self.assertEqual(res_save.status_code, 200)

        # Customer view
        self.client.post('/api/auth/login', json={
            'identifier': 'customer@smartmess.com',
            'password': 'Customer@123',
            'role': 'customer'
        })
        res_view = self.client.get(f'/api/customer/today-menu?date={today_str}')
        self.assertEqual(res_view.status_code, 200)
        data_view = json.loads(res_view.data)
        self.assertIn('Rajma Chawal', data_view['menu']['lunch_items'])

    def test_11_poll_creation_and_voting_restrictions(self):
        # Admin creates poll
        self.client.post('/api/auth/login', json={
            'identifier': 'admin@smartmess.com',
            'password': 'Admin@12345',
            'role': 'admin'
        })
        res_create = self.client.post('/api/admin/polls/create', json={
            'title': 'Test Dessert Choice',
            'description': 'Select your dessert',
            'options': ['Rasgulla', 'Ice Cream'],
            'default_choice': 'Ice Cream',
            'duration_days': 2
        })
        self.assertEqual(res_create.status_code, 200)
        poll_id = json.loads(res_create.data)['poll_id']

        # Customer votes
        self.client.post('/api/auth/login', json={
            'identifier': 'customer@smartmess.com',
            'password': 'Customer@123',
            'role': 'customer'
        })
        res_vote1 = self.client.post('/api/customer/vote-poll', json={
            'poll_id': poll_id,
            'option': 'Rasgulla'
        })
        self.assertEqual(res_vote1.status_code, 200)

        # Duplicate vote attempt must be rejected
        res_vote2 = self.client.post('/api/customer/vote-poll', json={
            'poll_id': poll_id,
            'option': 'Ice Cream'
        })
        self.assertEqual(res_vote2.status_code, 400)
        self.assertIn('already voted', json.loads(res_vote2.data)['message'])

    # -------------------------------------------------------------
    # 4. QR GENERATION AND SCANNER CHECK-IN / CHECK-OUT TESTS
    # -------------------------------------------------------------

    def test_12_qr_generation_and_two_step_scan(self):
        # Get customer ID (customer@smartmess.com has an active membership)
        conn = get_db_connection()
        user = conn.execute('SELECT id FROM users WHERE email = "customer@smartmess.com"').fetchone()
        user_id = user['id']
        admin = conn.execute('SELECT id FROM users WHERE role = "admin"').fetchone()
        admin_id = admin['id']
        today_str = datetime.now().strftime('%Y-%m-%d')
        conn.close()

        # 1. Generate QR
        qr_res = generate_customer_qr(user_id, target_date=today_str, meal_session='lunch')
        self.assertTrue(qr_res['eligible'])
        token_value = qr_res['token_value']
        self.assertIsNotNone(token_value)

        # 2. First scan -> Check-In
        scan1 = process_qr_scan(token_value, admin_id)
        if scan1['success']:
            self.assertEqual(scan1['action'], 'check_in')
            self.assertIn('CHECK-IN SUCCESS', scan1['message'])

            # 3. Rapid immediate scan -> Cooldown rejection
            scan_rapid = process_qr_scan(token_value, admin_id)
            self.assertFalse(scan_rapid['success'])
            self.assertTrue(scan_rapid.get('cooldown', False))

            # 4. Second scan after cooldown simulation (update check_in_at to 10 seconds ago)
            conn = get_db_connection()
            ten_secs_ago = (datetime.now() - timedelta(seconds=10)).strftime('%Y-%m-%d %H:%M:%S')
            conn.execute('''
                UPDATE attendance
                SET check_in_at = ?
                WHERE user_id = ? AND attendance_date = ? AND meal_session = 'lunch'
            ''', (ten_secs_ago, user_id, today_str))
            conn.commit()
            conn.close()

            scan2 = process_qr_scan(token_value, admin_id)
            self.assertTrue(scan2['success'])
            self.assertEqual(scan2['action'], 'check_out')
            self.assertIn('CHECK-OUT SUCCESS', scan2['message'])

            # 5. Third scan after check-out -> rejected
            scan3 = process_qr_scan(token_value, admin_id)
            self.assertFalse(scan3['success'])
            self.assertIn('already completed', scan3['message'])

    def test_13_invalid_qr_token_rejection(self):
        conn = get_db_connection()
        admin = conn.execute('SELECT id FROM users WHERE role = "admin"').fetchone()
        admin_id = admin['id']
        conn.close()

        scan_fake = process_qr_scan("SMM-FAKE-TOKEN-99999", admin_id)
        self.assertFalse(scan_fake['success'])
        self.assertIn('Invalid QR Token', scan_fake['message'])

    # -------------------------------------------------------------
    # 5. REPORTS AND CSV EXPORT TESTS
    # -------------------------------------------------------------

    def test_14_financial_reports_and_csv_export(self):
        # Admin login
        self.client.post('/api/auth/login', json={
            'identifier': 'admin@smartmess.com',
            'password': 'Admin@12345',
            'role': 'admin'
        })
        res_rep = self.client.get('/api/admin/reports/financial')
        self.assertEqual(res_rep.status_code, 200)
        data = json.loads(res_rep.data)
        self.assertTrue(data['success'])
        self.assertIn('summary', data)

        # CSV export
        res_csv = self.client.get('/api/admin/reports/financial/export-csv')
        self.assertEqual(res_csv.status_code, 200)
        self.assertIn('text/csv', res_csv.content_type)
        self.assertIn('Payment ID', res_csv.data.decode('utf-8'))

    def test_15_attendance_csv_export(self):
        # Admin login
        self.client.post('/api/auth/login', json={
            'identifier': 'admin@smartmess.com',
            'password': 'Admin@12345',
            'role': 'admin'
        })
        today_str = datetime.now().strftime('%Y-%m-%d')
        res_csv = self.client.get(f'/api/admin/attendance/export-csv?date={today_str}')
        self.assertEqual(res_csv.status_code, 200)
        self.assertIn('text/csv', res_csv.content_type)
        self.assertIn('Customer Name', res_csv.data.decode('utf-8'))

    # -------------------------------------------------------------
    # 6. PENDING VERIFICATION & ADMIN APPROVAL/REJECTION TESTS
    # -------------------------------------------------------------

    def test_16_pending_verification_and_admin_approval_workflow(self):
        # 1. Register a fresh customer
        import random
        unique_email = f"student_test_{random.randint(10000, 99999)}@smartmess.com"
        unique_mobile = f"98{random.randint(10000000, 99999999)}"
        reg_res = self.client.post('/api/auth/register', json={
            'name': 'Pending Student',
            'email': unique_email,
            'mobile': unique_mobile,
            'password': 'Password@123',
            'confirm_password': 'Password@123',
            'room_number': 'B-204'
        })
        self.assertEqual(reg_res.status_code, 200)

        # 2. Login as customer
        self.client.post('/api/auth/login', json={
            'identifier': unique_email,
            'password': 'Password@123',
            'role': 'customer'
        })

        # 3. Submit membership plan purchase
        res_buy = self.client.post('/api/customer/purchase-membership', json={
            'plan_id': 2, # Quarterly plan (₹4,500)
            'payment_method': 'UPI',
            'transaction_reference': 'UPI-TEST-9988771122'
        })
        self.assertEqual(res_buy.status_code, 200)
        data_buy = json.loads(res_buy.data)
        self.assertTrue(data_buy['success'])
        self.assertEqual(data_buy['payment_status'], 'pending_verification')
        self.assertEqual(data_buy['membership_status'], 'pending_verification')

        # 4. Verify payment amount was authoritatively locked on backend (₹4,500)
        conn = get_db_connection()
        user_row = conn.execute('SELECT id FROM users WHERE email = ?', (unique_email,)).fetchone()
        user_id = user_row['id']
        pay_row = conn.execute('SELECT * FROM payments WHERE user_id = ? ORDER BY id DESC LIMIT 1', (user_id,)).fetchone()
        self.assertEqual(pay_row['amount'], 4500.0)
        self.assertEqual(pay_row['status'], 'pending_verification')
        self.assertEqual(pay_row['transaction_reference'], 'UPI-TEST-9988771122')
        pay_id = pay_row['id']
        conn.close()

        # 5. Gating test: Customer must NOT be eligible for QR pass while payment is pending
        today_str = datetime.now().strftime('%Y-%m-%d')
        elig = check_customer_eligibility(user_id, target_date=today_str, meal_session='lunch')
        self.assertFalse(elig['eligible'])
        self.assertIn('awaiting admin payment verification', elig['message'])

        # 6. Admin logs in
        self.client.post('/api/auth/login', json={
            'identifier': 'admin@smartmess.com',
            'password': 'Admin@12345',
            'role': 'admin'
        })

        # 7. Admin fetches pending list
        res_pend = self.client.get('/api/admin/payments/pending')
        self.assertEqual(res_pend.status_code, 200)
        data_pend = json.loads(res_pend.data)
        self.assertTrue(any(p['id'] == pay_id for p in data_pend['pending_payments']))

        # 8. Admin approves payment
        res_app = self.client.post('/api/admin/payments/approve', json={'payment_id': pay_id})
        self.assertEqual(res_app.status_code, 200)
        data_app = json.loads(res_app.data)
        self.assertTrue(data_app['success'])

        # 9. Verify membership is now active and QR pass unlocks
        elig_after = check_customer_eligibility(user_id, target_date=today_str, meal_session='lunch')
        self.assertTrue(elig_after['eligible'])

    def test_17_admin_reject_payment_workflow(self):
        # 1. Register a fresh customer
        import random
        unique_email = f"reject_test_{random.randint(10000, 99999)}@smartmess.com"
        unique_mobile = f"98{random.randint(10000000, 99999999)}"
        self.client.post('/api/auth/register', json={
            'name': 'Rejected Student',
            'email': unique_email,
            'mobile': unique_mobile,
            'password': 'Password@123',
            'confirm_password': 'Password@123'
        })
        self.client.post('/api/auth/login', json={
            'identifier': unique_email,
            'password': 'Password@123',
            'role': 'customer'
        })

        # 2. Book guest meal
        today_str = datetime.now().strftime('%Y-%m-%d')
        res_guest = self.client.post('/api/customer/book-guest-meal', json={
            'meal_session': 'dinner',
            'booking_date': today_str,
            'payment_method': 'UPI',
            'transaction_reference': 'INVALID-UTR-000'
        })
        self.assertEqual(res_guest.status_code, 200)

        # 3. Find payment record
        conn = get_db_connection()
        user_row = conn.execute('SELECT id FROM users WHERE email = ?', (unique_email,)).fetchone()
        user_id = user_row['id']
        pay_row = conn.execute('SELECT * FROM payments WHERE user_id = ? ORDER BY id DESC LIMIT 1', (user_id,)).fetchone()
        pay_id = pay_row['id']
        self.assertEqual(pay_row['amount'], 80.0) # Locked price for guest meal
        conn.close()

        # 4. Admin logs in and rejects payment
        self.client.post('/api/auth/login', json={
            'identifier': 'admin@smartmess.com',
            'password': 'Admin@12345',
            'role': 'admin'
        })
        res_rej = self.client.post('/api/admin/payments/reject', json={
            'payment_id': pay_id,
            'reason': 'UTR not found in merchant bank records'
        })
        self.assertEqual(res_rej.status_code, 200)

        # 5. Verify database and notification
        conn = get_db_connection()
        updated_pay = conn.execute('SELECT * FROM payments WHERE id = ?', (pay_id,)).fetchone()
        self.assertEqual(updated_pay['status'], 'rejected')
        self.assertEqual(updated_pay['rejection_reason'], 'UTR not found in merchant bank records')
        notif = conn.execute('SELECT * FROM notifications WHERE user_id = ? ORDER BY id DESC LIMIT 1', (user_id,)).fetchone()
        self.assertIn('rejected', notif['title'].lower())
        conn.close()

    def test_18_analytics_endpoints(self):
        # 1. Customer analytics
        self.client.post('/api/auth/login', json={
            'identifier': 'customer@smartmess.com',
            'password': 'Customer@123',
            'role': 'customer'
        })
        res_c = self.client.get('/api/customer/analytics')
        self.assertEqual(res_c.status_code, 200)
        data_c = json.loads(res_c.data)
        self.assertTrue(data_c['success'])
        self.assertIn('attendance', data_c)
        self.assertIn('payments', data_c)
        self.assertIn('membership_progress', data_c)

        # 2. Admin analytics
        self.client.post('/api/auth/login', json={
            'identifier': 'admin@smartmess.com',
            'password': 'Admin@12345',
            'role': 'admin'
        })
        res_a = self.client.get('/api/admin/analytics')
        self.assertEqual(res_a.status_code, 200)
        data_a = json.loads(res_a.data)
        self.assertTrue(data_a['success'])
        self.assertIn('attendance', data_a)
        self.assertIn('income', data_a)
        self.assertIn('memberships', data_a)
        self.assertIn('guest_meals', data_a)

    def test_19_same_qr_scan_duration_and_ist_timestamps(self):
        conn = get_db_connection()
        user = conn.execute('SELECT id FROM users WHERE email = "customer@smartmess.com"').fetchone()
        user_id = user['id']
        admin = conn.execute('SELECT id FROM users WHERE role = "admin"').fetchone()
        admin_id = admin['id']
        today_str = datetime.now().strftime('%Y-%m-%d')
        conn.close()

        # Clear any existing attendance for test reproducibility
        conn = get_db_connection()
        conn.execute('DELETE FROM attendance WHERE user_id = ? AND attendance_date = ? AND meal_session = "dinner"', (user_id, today_str))
        conn.execute('DELETE FROM qr_tokens WHERE user_id = ? AND meal_date = ? AND meal_session = "dinner"', (user_id, today_str))
        conn.commit()
        conn.close()

        # Generate QR for dinner
        qr_gen = generate_customer_qr(user_id, target_date=today_str, meal_session='dinner')
        self.assertTrue(qr_gen['eligible'])
        token = qr_gen['token_value']

        # Scan 1: Check in
        scan1 = process_qr_scan(token, admin_id)
        self.assertTrue(scan1['success'])
        self.assertEqual(scan1['action'], 'check_in')

        # Simulate 45 minutes dining stay
        conn = get_db_connection()
        check_in_sim = (datetime.now() - timedelta(minutes=45)).strftime('%Y-%m-%d %H:%M:%S')
        conn.execute('UPDATE attendance SET check_in_at = ? WHERE user_id = ? AND attendance_date = ? AND meal_session = "dinner"', (check_in_sim, user_id, today_str))
        conn.commit()
        conn.close()

        # Scan 2: Same QR check out
        scan2 = process_qr_scan(token, admin_id)
        self.assertTrue(scan2['success'])
        self.assertEqual(scan2['action'], 'check_out')
        self.assertIn('45 mins', scan2['user']['time_spent_text'])
        self.assertEqual(scan2['user']['time_spent_minutes'], 45)

        # Verify database record
        conn = get_db_connection()
        att_row = conn.execute('SELECT * FROM attendance WHERE user_id = ? AND attendance_date = ? AND meal_session = "dinner"', (user_id, today_str)).fetchone()
        self.assertEqual(att_row['status'], 'checked_out')
        self.assertEqual(att_row['time_spent_minutes'], 45)
        self.assertEqual(att_row['time_spent_text'], '45 mins')
        conn.close()

    def test_20_authoritative_locked_pricing_and_tamper_resistance(self):
        # 1. Admin configures monthly plan price to ₹2,400
        self.client.post('/api/auth/login', json={
            'identifier': 'admin@smartmess.com',
            'password': 'Admin@12345',
            'role': 'admin'
        })
        res_cfg = self.client.post('/api/admin/memberships/update-config', json={'price': 2400.0})
        self.assertEqual(res_cfg.status_code, 200)

        # 2. Customer buys monthly plan with tampered client-side amount (e.g. ₹1)
        import random
        unique_email = f"price_test_{random.randint(10000, 99999)}@smartmess.com"
        self.client.post('/api/auth/register', json={
            'name': 'Price Test Student',
            'email': unique_email,
            'mobile': f"98{random.randint(10000000, 99999999)}",
            'password': 'Password@123',
            'confirm_password': 'Password@123'
        })
        self.client.post('/api/auth/login', json={
            'identifier': unique_email,
            'password': 'Password@123',
            'role': 'customer'
        })

        # Attempt to pass fake amount ₹1
        res_tamper = self.client.post('/api/customer/purchase-membership', json={
            'plan_id': 1, # Monthly plan
            'amount': 1.0, # Attempted client-side price tampering
            'payment_method': 'UPI',
            'transaction_reference': 'TAMPER-CHECK-123'
        })
        self.assertEqual(res_tamper.status_code, 200)
        data_tamper = json.loads(res_tamper.data)
        self.assertEqual(data_tamper['amount'], 2400.0) # Authoritative price enforced!

        # 3. Restore base price to ₹2,000 for test cleanup
        self.client.post('/api/auth/login', json={
            'identifier': 'admin@smartmess.com',
            'password': 'Admin@12345',
            'role': 'admin'
        })
        self.client.post('/api/admin/memberships/update-config', json={'price': 2000.0})

if __name__ == '__main__':
    unittest.main()
