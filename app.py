from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
import os
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = 'supersecretkey123'

DB_PATH = 'travel_pass.db'


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    if not os.path.exists(DB_PATH):
        conn = get_db()
        with open('schema.sql', 'r') as f:
            conn.executescript(f.read())

        # Seed zones
        zones = [
            ('East Coast Express', 'Premium travel along the eastern coastline with luxury amenities', 1500.0, 30),
            ('Mountain Pass', 'Travel through scenic eastern mountain ranges', 1200.0, 15),
            ('Urban Metro Link', 'All access to eastern metropolitan city metros', 800.0, 7),
            ('Heritage Circuit', 'Visit historical landmarks and heritage sites', 2000.0, 45),
            ('Coastal Cruise Route', 'Scenic coastal travel with beach stops', 1800.0, 20),
        ]
        for z in zones:
            conn.execute('INSERT INTO zones (name, description, price, duration_days) VALUES (?,?,?,?)', z)

        # Default admin
        conn.execute(
            'INSERT INTO users (username, email, password, full_name, phone, role) VALUES (?,?,?,?,?,?)',
            ('admin', 'admin@epass.com', generate_password_hash('admin123'), 'System Admin', '9999999999', 'admin')
        )
        conn.commit()
        conn.close()


# ─── AUTH ────────────────────────────────────────────────

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        conn = get_db()
        user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
        conn.close()

        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['role'] = user['role']
            session['full_name'] = user['full_name']
            if user['role'] == 'admin':
                return redirect(url_for('admin_dashboard'))
            return redirect(url_for('user_dashboard'))
        flash('Invalid username or password', 'error')
    return render_template('auth.html', action='login')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        full_name = request.form['full_name']
        phone = request.form.get('phone', '')

        conn = get_db()
        try:
            conn.execute(
                'INSERT INTO users (username, email, password, full_name, phone, role) VALUES (?,?,?,?,?,?)',
                (username, email, generate_password_hash(password), full_name, phone, 'user')
            )
            conn.commit()
            flash('Registration successful! Please login.', 'success')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('Username or email already exists', 'error')
        finally:
            conn.close()
    return render_template('auth.html', action='register')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))


# ─── USER DASHBOARD ─────────────────────────────────────

@app.route('/dashboard')
def user_dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    if session.get('role') == 'admin':
        return redirect(url_for('admin_dashboard'))

    conn = get_db()

    # SQL JOIN — passes with zone info
    my_passes = conn.execute('''
        SELECT p.id, p.status, p.travel_date, p.purpose, p.application_date,
               p.admin_remarks, z.name AS zone_name, z.price, z.duration_days, z.description AS zone_desc
        FROM passes p
        JOIN zones z ON p.zone_id = z.id
        WHERE p.user_id = ?
        ORDER BY p.application_date DESC
    ''', (session['user_id'],)).fetchall()

    zones = conn.execute('SELECT * FROM zones WHERE is_active = 1').fetchall()

    # user stats
    total = len(my_passes)
    approved = sum(1 for p in my_passes if p['status'] == 'Approved')
    pending = sum(1 for p in my_passes if p['status'] == 'Pending')
    rejected = sum(1 for p in my_passes if p['status'] == 'Rejected')
    total_spent = sum(p['price'] for p in my_passes if p['status'] == 'Approved')

    # user profile
    user = conn.execute('SELECT * FROM users WHERE id = ?', (session['user_id'],)).fetchone()
    conn.close()

    return render_template('dashboard.html',
        passes=my_passes, zones=zones, user=user,
        total=total, approved=approved, pending=pending,
        rejected=rejected, total_spent=total_spent
    )


@app.route('/apply_pass', methods=['POST'])
def apply_pass():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    zone_id = request.form['zone_id']
    travel_date = request.form.get('travel_date', '')
    purpose = request.form.get('purpose', '')

    conn = get_db()
    conn.execute(
        'INSERT INTO passes (user_id, zone_id, status, travel_date, purpose) VALUES (?,?,?,?,?)',
        (session['user_id'], zone_id, 'Pending', travel_date, purpose)
    )
    conn.commit()
    conn.close()

    flash('Pass application submitted successfully!', 'success')
    return redirect(url_for('user_dashboard'))


# ─── ADMIN DASHBOARD ────────────────────────────────────

@app.route('/admin')
def admin_dashboard():
    if 'user_id' not in session or session.get('role') != 'admin':
        flash('Admin access required', 'error')
        return redirect(url_for('login'))

    conn = get_db()

    # All applications — SQL JOIN across 3 tables
    applications = conn.execute('''
        SELECT p.id, p.status, p.travel_date, p.purpose, p.application_date,
               p.admin_remarks, p.reviewed_at,
               u.username, u.full_name, u.email, u.phone,
               z.name AS zone_name, z.price, z.duration_days
        FROM passes p
        JOIN users u ON p.user_id = u.id
        JOIN zones z ON p.zone_id = z.id
        ORDER BY p.application_date DESC
    ''').fetchall()

    # Stats
    total_users = conn.execute("SELECT COUNT(*) FROM users WHERE role='user'").fetchone()[0]
    total_passes = conn.execute("SELECT COUNT(*) FROM passes").fetchone()[0]
    pending_count = conn.execute("SELECT COUNT(*) FROM passes WHERE status='Pending'").fetchone()[0]
    approved_count = conn.execute("SELECT COUNT(*) FROM passes WHERE status='Approved'").fetchone()[0]
    rejected_count = conn.execute("SELECT COUNT(*) FROM passes WHERE status='Rejected'").fetchone()[0]

    # Revenue — SQL JOIN + aggregate
    total_revenue = conn.execute('''
        SELECT COALESCE(SUM(z.price), 0)
        FROM passes p JOIN zones z ON p.zone_id = z.id
        WHERE p.status = 'Approved'
    ''').fetchone()[0]

    # Revenue by zone — SQL GROUP BY
    zone_revenue = conn.execute('''
        SELECT z.name, COUNT(p.id) AS pass_count, COALESCE(SUM(z.price), 0) AS revenue
        FROM passes p JOIN zones z ON p.zone_id = z.id
        WHERE p.status = 'Approved'
        GROUP BY z.name ORDER BY revenue DESC
    ''').fetchall()

    # All users list
    all_users = conn.execute('''
        SELECT u.id, u.username, u.full_name, u.email, u.phone, u.created_at,
               COUNT(p.id) AS pass_count
        FROM users u
        LEFT JOIN passes p ON u.id = p.user_id
        WHERE u.role = 'user'
        GROUP BY u.id
        ORDER BY u.created_at DESC
    ''').fetchall()

    # All zones
    zones = conn.execute('SELECT * FROM zones').fetchall()

    conn.close()
    return render_template('admin.html',
        applications=applications, total_users=total_users,
        total_passes=total_passes, pending_count=pending_count,
        approved_count=approved_count, rejected_count=rejected_count,
        total_revenue=total_revenue, zone_revenue=zone_revenue,
        all_users=all_users, zones=zones
    )


@app.route('/admin/approve/<int:pass_id>')
def approve_pass(pass_id):
    if 'user_id' not in session or session.get('role') != 'admin':
        return redirect(url_for('login'))
    conn = get_db()
    conn.execute("UPDATE passes SET status='Approved', reviewed_at=? WHERE id=?",
                 (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), pass_id))
    conn.commit()
    conn.close()
    flash('Pass approved successfully!', 'success')
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/reject/<int:pass_id>')
def reject_pass(pass_id):
    if 'user_id' not in session or session.get('role') != 'admin':
        return redirect(url_for('login'))
    conn = get_db()
    conn.execute("UPDATE passes SET status='Rejected', reviewed_at=? WHERE id=?",
                 (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), pass_id))
    conn.commit()
    conn.close()
    flash('Pass rejected.', 'error')
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/toggle_zone/<int:zone_id>')
def toggle_zone(zone_id):
    if 'user_id' not in session or session.get('role') != 'admin':
        return redirect(url_for('login'))
    conn = get_db()
    zone = conn.execute('SELECT is_active FROM zones WHERE id=?', (zone_id,)).fetchone()
    new_status = 0 if zone['is_active'] else 1
    conn.execute('UPDATE zones SET is_active=? WHERE id=?', (new_status, zone_id))
    conn.commit()
    conn.close()
    flash('Zone status updated!', 'success')
    return redirect(url_for('admin_dashboard'))


if __name__ == '__main__':
    init_db()
    app.run(debug=True)
