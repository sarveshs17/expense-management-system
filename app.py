from flask import Flask, render_template, request, jsonify, session, redirect, url_for, make_response
from functools import wraps
from datetime import datetime, timedelta
import secrets
import os
from database import get_connection
from utils import hash_password
from financial_memory import analyze_patterns, get_notifications
from nudges import generate_nudges
from detector import detect_missing_entries
from health_score_module import calculate_health_score
from groups import create_group, join_group, get_group_data, get_user_groups, delete_group
from nfc_handler import handle_nfc_input
from nfc_handler import handle_nfc_input, load_rfid_db, clear_scan, record_scan, latest_scan
import json
import mysql.connector

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SECURE'] = False  # Set to True in production with HTTPS
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(days=7)

# ============= Cache Control - Prevent Caching of HTML Pages =============
@app.after_request
def set_cache_control(response):
    """Set cache control headers to prevent browser caching of HTML pages"""
    if response.mimetype == 'text/html':
        response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'
    return response

# ============= Database Initialization =============
def init_database():
    """Initialize database tables if they don't exist"""
    try:
        con = get_connection()
        cur = con.cursor()
        
        # Check if users table exists
        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INT AUTO_INCREMENT PRIMARY KEY,
                username VARCHAR(100) UNIQUE NOT NULL,
                password_hash VARCHAR(255) NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """)
        
        # Settings table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                setting_id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT NOT NULL UNIQUE,
                monthly_budget DECIMAL(10, 2) DEFAULT 0,
                goal_target DECIMAL(10, 2) DEFAULT 0,
                goal_saved DECIMAL(10, 2) DEFAULT 0,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """)
        
        # Expenses table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS expenses (
                expense_id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT NOT NULL,
                amount DECIMAL(10, 2) NOT NULL,
                category VARCHAR(100) NOT NULL,
                date DATE NOT NULL,
                note VARCHAR(255),
                group_id INT,
                goal_id INT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
                FOREIGN KEY (goal_id) REFERENCES goals(goal_id) ON DELETE SET NULL,
                INDEX idx_user_date (user_id, date),
                INDEX idx_user_category (user_id, category),
                INDEX idx_expenses_group (group_id),
                INDEX idx_expenses_goal (goal_id)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """)
        
        # Income table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS income (
                income_id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT NOT NULL,
                amount DECIMAL(10, 2) NOT NULL,
                source VARCHAR(100) NOT NULL,
                date DATE NOT NULL,
                group_id INT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
                INDEX idx_user_date (user_id, date),
                INDEX idx_income_group (group_id)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """)
        
        # Groups table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS `groups` (
                group_id INT AUTO_INCREMENT PRIMARY KEY,
                group_name VARCHAR(255) NOT NULL,
                group_code VARCHAR(20) NOT NULL UNIQUE,
                created_by INT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (created_by) REFERENCES users(user_id) ON DELETE CASCADE,
                INDEX idx_group_code (group_code)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """)
        
        # Group members table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS group_members (
                group_member_id INT AUTO_INCREMENT PRIMARY KEY,
                group_id INT NOT NULL,
                user_id INT NOT NULL,
                role ENUM('admin', 'member') DEFAULT 'member',
                joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (group_id) REFERENCES `groups`(group_id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
                UNIQUE KEY unique_membership (group_id, user_id),
                INDEX idx_user (user_id)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """)
        
        # Spending patterns table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS spending_patterns (
                pattern_id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT NOT NULL,
                pattern_type VARCHAR(50) NOT NULL,
                pattern_value VARCHAR(255) NOT NULL,
                frequency INT DEFAULT 0,
                average_amount DECIMAL(10, 2) DEFAULT 0,
                last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
                UNIQUE KEY unique_pattern (user_id, pattern_type, pattern_value),
                INDEX idx_user_pattern (user_id, pattern_type)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """)
        
        # Notification history table
        cur.execute("""
            CREATE TABLE IF NOT EXISTS notification_history (
                notification_id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT NOT NULL,
                notification_type VARCHAR(100) NOT NULL,
                title VARCHAR(255) NOT NULL,
                message TEXT NOT NULL,
                priority VARCHAR(20) DEFAULT 'medium',
                is_read TINYINT(1) DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
                INDEX idx_user_unread (user_id, is_read),
                INDEX idx_created_at (created_at)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """)
        
        # Goals table for Goal-Based Savings Planner
        cur.execute("""
            CREATE TABLE IF NOT EXISTS goals (
                goal_id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT NOT NULL,
                goal_name VARCHAR(255) NOT NULL,
                target_amount DECIMAL(10, 2) NOT NULL,
                deadline DATE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
                INDEX idx_user (user_id),
                INDEX idx_user_deadline (user_id, deadline)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """)
        
        # Enable goal_id if it doesn't exist (for existing databases)
        try:
            cur.execute("ALTER TABLE expenses ADD COLUMN goal_id INT")
            cur.execute("ALTER TABLE expenses ADD FOREIGN KEY (goal_id) REFERENCES goals(goal_id) ON DELETE SET NULL")
            cur.execute("ALTER TABLE expenses ADD INDEX idx_expenses_goal (goal_id)")
        except:
            pass  # Column already exists
        
        # Challenges table for Personalized No-Spend Challenges
        cur.execute("""
            CREATE TABLE IF NOT EXISTS challenges (
                challenge_id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT NOT NULL,
                challenge_name VARCHAR(255) NOT NULL,
                description TEXT,
                challenge_type VARCHAR(50) DEFAULT 'no-spend',
                category VARCHAR(100),
                target_amount DECIMAL(10, 2),
                duration_days INT DEFAULT 7,
                start_date DATE NOT NULL,
                end_date DATE NOT NULL,
                status VARCHAR(50) DEFAULT 'active',
                completed TINYINT(1) DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
                INDEX idx_user_status (user_id, status),
                INDEX idx_dates (start_date, end_date)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """)
        
        # User gamification table for points, streaks, and badges
        cur.execute("""
            CREATE TABLE IF NOT EXISTS user_gamification (
                gamification_id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT NOT NULL UNIQUE,
                points INT DEFAULT 0,
                current_streak INT DEFAULT 0,
                longest_streak INT DEFAULT 0,
                last_activity_date DATE,
                level INT DEFAULT 1,
                badges TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
                INDEX idx_user (user_id),
                INDEX idx_points (points)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """)
        
        # Add missing group_id column to expenses if it doesn't exist
        try:
            cur.execute("ALTER TABLE expenses ADD COLUMN group_id INT AFTER note")
        except:
            pass  # Column already exists
        
        # Add missing group_id column to income if it doesn't exist
        try:
            cur.execute("ALTER TABLE income ADD COLUMN group_id INT AFTER date")
        except:
            pass  # Column already exists
        

        
        con.commit()
        cur.close()
        con.close()
        return True
    except Exception as e:
        print(f"[ERROR] Database initialization error: {str(e)}")
        return False

# Initialize database on startup
try:
    if init_database():
        print("[OK] Database initialized successfully")
    else:
        print("[WARNING] Database initialization returned False - check MySQL connection")
except Exception as e:
    print(f"[WARNING] Database initialization error: {str(e)}")
    print("   Make sure MySQL is running and database 'expense_db' exists")
    print("   To create database, run: mysql -u root -p -e 'CREATE DATABASE IF NOT EXISTS expense_db;'")

# ============= Authentication Utilities =============
def login_required(f):
    """Decorator to check if user is logged in"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            if request.path.startswith('/api/'):
                return jsonify({'error': 'Unauthorized'}), 401
            return redirect(url_for('auth_page'))
        return f(*args, **kwargs)
    return decorated_function


# ============= AUTH ROUTES =============
@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('auth_page'))


@app.route('/auth')
def auth_page():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return render_template('auth.html')


@app.route('/api/register', methods=['POST'])
def register():
    try:
        data = request.json
        if not data:
            return jsonify({'error': 'Invalid request - JSON body required'}), 400
            
        username = data.get('username', '').strip()
        password = data.get('password', '')
        confirm_password = data.get('confirm_password', '')
        
        if not username:
            return jsonify({'error': 'Username is required'}), 400
        
        if len(username) < 3:
            return jsonify({'error': 'Username must be at least 3 characters long'}), 400
        
        if not password:
            return jsonify({'error': 'Password is required'}), 400
        
        if len(password) < 6:
            return jsonify({'error': 'Password must be at least 6 characters'}), 400
        
        if password != confirm_password:
            return jsonify({'error': 'Passwords do not match'}), 400
        
        con = None
        try:
            con = get_connection()
            cur = con.cursor()
            
            # Check if user exists
            cur.execute("SELECT user_id FROM users WHERE username = %s", (username,))
            if cur.fetchone():
                con.close()
                return jsonify({'error': 'Username already exists'}), 400
            
            # Create user
            cur.execute("INSERT INTO users (username, password_hash) VALUES (%s, %s)",
                       (username, hash_password(password)))
            con.commit()
            
            # Get the created user ID
            cur.execute("SELECT user_id FROM users WHERE username = %s", (username,))
            user_id = cur.fetchone()[0]
            
            # Create settings for user
            cur.execute("""INSERT INTO settings (user_id, monthly_budget, goal_target, goal_saved)
                          VALUES (%s, 0, 0, 0)""", (user_id,))
            con.commit()
            con.close()
            
            return jsonify({'success': True, 'message': 'Account created successfully', 'user_id': user_id}), 201
            
        except Exception as db_error:
            if con:
                con.close()
            return jsonify({'error': f'Registration failed: {str(db_error)}'}), 500
            
    except Exception as e:
        return jsonify({'error': f'Server error: {str(e)}'}), 500


@app.route('/api/login', methods=['POST'])
def login():
    try:
        data = request.json
        if not data:
            return jsonify({'error': 'Invalid request - JSON body required'}), 400
            
        username = data.get('username', '').strip()
        password = data.get('password', '')
        
        if not username or not password:
            return jsonify({'error': 'Username and password required'}), 400
        
        con = None
        try:
            con = get_connection()
            cur = con.cursor()
            cur.execute("SELECT user_id FROM users WHERE username = %s AND password_hash = %s",
                       (username, hash_password(password)))
            user = cur.fetchone()
            con.close()
            
            if not user:
                return jsonify({'error': 'Invalid username or password'}), 401
            
            session['user_id'] = user[0]
            session['username'] = username
            session.permanent = True
            
            return jsonify({'success': True, 'user_id': user[0], 'message': 'Login successful'}), 200
            
        except Exception as db_error:
            if con:
                con.close()
            return jsonify({'error': f'Login failed: {str(db_error)}'}), 500
            
    except Exception as e:
        return jsonify({'error': f'Server error: {str(e)}'}), 500


@app.route('/api/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({'success': True}), 200


# ============= SETTINGS ROUTES =============
@app.route('/security')
@login_required
def security():
    response = make_response(render_template('security.html'))
    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response


@app.route('/api/user/info', methods=['GET'])
@login_required
def get_user_info():
    """Get current user information"""
    user_id = session['user_id']
    username = session.get('username', '')
    
    try:
        con = get_connection()
        cur = con.cursor()
        
        # Get user creation date
        cur.execute("SELECT created_at FROM users WHERE user_id = %s", (user_id,))
        result = cur.fetchone()
        con.close()
        
        created_at = result[0] if result else None
        
        return jsonify({
            'user_id': user_id,
            'username': username,
            'created_at': created_at.isoformat() if created_at else None
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============= SETTINGS ROUTES =============
@app.route('/api/user/change-password', methods=['POST'])
@login_required
def change_password():
    """Change user password"""
    user_id = session['user_id']
    username = session.get('username', '')
    
    try:
        data = request.json
        if not data:
            return jsonify({'error': 'Invalid request - JSON body required'}), 400
        
        current_password = data.get('current_password', '')
        new_password = data.get('new_password', '')
        
        if not current_password or not new_password:
            return jsonify({'error': 'Current password and new password required'}), 400
        
        if len(new_password) < 6:
            return jsonify({'error': 'New password must be at least 6 characters long'}), 400
        
        con = None
        try:
            con = get_connection()
            cur = con.cursor()
            
            # Verify current password
            cur.execute("SELECT password_hash FROM users WHERE user_id = %s", (user_id,))
            result = cur.fetchone()
            
            if not result:
                con.close()
                return jsonify({'error': 'User not found'}), 401
            
            stored_hash = result[0]
            if hash_password(current_password) != stored_hash:
                con.close()
                return jsonify({'error': 'Current password is incorrect'}), 401
            
            # Update password
            new_hash = hash_password(new_password)
            cur.execute("UPDATE users SET password_hash = %s WHERE user_id = %s", (new_hash, user_id))
            con.commit()
            con.close()
            
            return jsonify({'success': True, 'message': 'Password changed successfully'}), 200
            
        except Exception as db_error:
            if con:
                con.close()
            return jsonify({'error': f'Password change failed: {str(db_error)}'}), 500
            
    except Exception as e:
        return jsonify({'error': f'Server error: {str(e)}'}), 500


# ============= DASHBOARD ROUTES =============
@app.route('/dashboard')
@login_required
def dashboard():
    return render_template('dashboard.html')


@app.route('/api/dashboard/stats')
@login_required
def get_dashboard_stats():
    user_id = session['user_id']
    con = None
    try:
        con = get_connection()
        cur = con.cursor()
        
        # Get totals
        cur.execute("SELECT COALESCE(SUM(amount), 0) FROM income WHERE user_id = %s", (user_id,))
        income = float(cur.fetchone()[0])
        
        cur.execute("SELECT COALESCE(SUM(amount), 0) FROM expenses WHERE user_id = %s", (user_id,))
        expenses = float(cur.fetchone()[0])
        
        # Get settings
        cur.execute("SELECT monthly_budget FROM settings WHERE user_id = %s", (user_id,))
        budget_row = cur.fetchone()
        budget = float(budget_row[0] or 0) if budget_row else 0
        
        # Get health score
        health = calculate_health_score(user_id)
        
        # Get recent transactions
        cur.execute("""SELECT 'expense' as type, amount, category as description, date 
                      FROM expenses WHERE user_id = %s
                      UNION ALL
                      SELECT 'income' as type, amount, source as description, date 
                      FROM income WHERE user_id = %s
                      ORDER BY date DESC LIMIT 10""", (user_id, user_id))
        recent = [{'type': r[0], 'amount': float(r[1]), 'description': r[2], 'date': str(r[3])} 
                 for r in cur.fetchall()]
        
        con.close()
        
        balance = income - expenses
        
        return jsonify({
            'income': income,
            'expenses': expenses,
            'balance': balance,
            'budget': budget,
            'health_score': health,
            'recent_transactions': recent
        }), 200
        
    except Exception as e:
        if con:
            con.close()
        return jsonify({'error': f'Failed to fetch dashboard stats: {str(e)}'}), 500


@app.route('/api/dashboard/health-score')
@login_required
def get_health_score():
    user_id = session['user_id']
    try:
        health = calculate_health_score(user_id)
        
        # Determine status
        if health >= 70:
            status = 'Good'
            color = '#10b981'
        elif health >= 40:
            status = 'Moderate'
            color = '#f59e0b'
        else:
            status = 'Poor'
            color = '#ef4444'
        
        return jsonify({
            'score': health,
            'status': status,
            'color': color,
            'message': f'Your financial health is {status.lower()}'
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============= EXPENSES ROUTES =============
@app.route('/expenses')
@login_required
def expenses_page():
    return render_template('expenses.html')


@app.route('/api/expenses', methods=['GET'])
@login_required
def get_expenses():
    user_id = session['user_id']
    con = None
    try:
        con = get_connection()
        cur = con.cursor()
        cur.execute("""SELECT e.expense_id, e.amount, e.category, e.date, e.note, 
                       COALESCE(e.group_id, 0), COALESCE(g.group_name, 'Personal')
                       FROM expenses e
                       LEFT JOIN `groups` g ON e.group_id = g.group_id
                       WHERE e.user_id = %s ORDER BY e.date DESC""", (user_id,))
        expenses = [{'id': r[0], 'amount': float(r[1]), 'category': r[2], 
                    'date': str(r[3]), 'note': r[4] or '', 'group_id': r[5], 'group_name': r[6]} 
                   for r in cur.fetchall()]
        con.close()
        return jsonify(expenses), 200
    except Exception as e:
        if con:
            con.close()
        return jsonify({'error': f'Failed to fetch expenses: {str(e)}'}), 500


@app.route('/api/expenses', methods=['POST'])
@login_required
def add_expense():
    user_id = session['user_id']
    try:
        data = request.json
        if not data:
            return jsonify({'error': 'Invalid request - JSON body required'}), 400
        
        try:
            amount = float(data.get('amount', 0))
        except (ValueError, TypeError):
            return jsonify({'error': 'Amount must be a valid number'}), 400
        
        category = data.get('category', '').strip()
        date = data.get('date', '').strip()
        note = data.get('note', '').strip()
        group_id = data.get('group_id', None)
        
        if amount <= 0:
            return jsonify({'error': 'Amount must be greater than 0'}), 400
        
        if not category:
            return jsonify({'error': 'Category is required'}), 400
        
        if not date:
            return jsonify({'error': 'Date is required'}), 400
        
        # Validate date format
        try:
            from datetime import datetime as dt
            dt.strptime(date, '%Y-%m-%d')
        except ValueError:
            return jsonify({'error': 'Date must be in YYYY-MM-DD format'}), 400
        
        con = None
        try:
            con = get_connection()
            cur = con.cursor()
            cur.execute("""INSERT INTO expenses (user_id, amount, category, date, note, group_id)
                           VALUES (%s, %s, %s, %s, %s, %s)""",
                        (user_id, amount, category, date, note if note else None, group_id))
            con.commit()
            con.close()
            
            return jsonify({'success': True, 'message': 'Expense added successfully'}), 201
        except Exception as db_error:
            if con:
                con.close()
            return jsonify({'error': f'Failed to add expense: {str(db_error)}'}), 500
            
    except Exception as e:
        return jsonify({'error': f'Server error: {str(e)}'}), 500


@app.route('/api/expenses/<int:expense_id>', methods=['PUT'])
@login_required
def edit_expense(expense_id):
    user_id = session['user_id']
    try:
        data = request.json
        if not data:
            return jsonify({'error': 'Invalid request - JSON body required'}), 400
        
        # Verify ownership
        con = get_connection()
        cur = con.cursor()
        cur.execute("SELECT user_id FROM expenses WHERE expense_id = %s", (expense_id,))
        result = cur.fetchone()
        con.close()
        
        if not result or result[0] != user_id:
            return jsonify({'error': 'Unauthorized - you can only edit your own expenses'}), 403
        
        try:
            amount = float(data.get('amount', 0))
        except (ValueError, TypeError):
            return jsonify({'error': 'Amount must be a valid number'}), 400
        
        category = data.get('category', '').strip()
        date = data.get('date', '').strip()
        note = data.get('note', '').strip()
        
        if amount <= 0:
            return jsonify({'error': 'Amount must be greater than 0'}), 400
        
        if not category:
            return jsonify({'error': 'Category is required'}), 400
        
        if not date:
            return jsonify({'error': 'Date is required'}), 400
        
        # Validate date format
        try:
            from datetime import datetime as dt
            dt.strptime(date, '%Y-%m-%d')
        except ValueError:
            return jsonify({'error': 'Date must be in YYYY-MM-DD format'}), 400
        
        con = None
        try:
            con = get_connection()
            cur = con.cursor()
            cur.execute("""UPDATE expenses 
                          SET amount = %s, category = %s, date = %s, note = %s
                          WHERE expense_id = %s AND user_id = %s""",
                       (amount, category, date, note if note else None, expense_id, user_id))
            con.commit()
            con.close()
            
            return jsonify({'success': True, 'message': 'Expense updated successfully'}), 200
        except Exception as db_error:
            if con:
                con.close()
            return jsonify({'error': f'Failed to update expense: {str(db_error)}'}), 500
            
    except Exception as e:
        return jsonify({'error': f'Server error: {str(e)}'}), 500


@app.route('/api/expenses/<int:expense_id>', methods=['DELETE'])
@login_required
def delete_expense(expense_id):
    user_id = session['user_id']
    try:
        con = get_connection()
        cur = con.cursor()
        cur.execute("DELETE FROM expenses WHERE expense_id = %s AND user_id = %s", 
                   (expense_id, user_id))
        con.commit()
        con.close()
        return jsonify({'success': True}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500
# ============= HARDWARE INTERACTION ROUTE =============

@app.route('/api/rfid/hardware-scan', methods=['POST'])
def hardware_scan():
    """Endpoint for ESP32 to send the UID from the physical card"""
    from nfc_handler import record_scan
    uid = request.form.get('uid') 
    
    if uid:
        record_scan(uid) 
        print(f"[HW] Card detected: {uid}")
        return "OK", 200
    return "Error: No UID provided", 400

# ============= NEW: REGISTRATION ROUTE (Fixes Undefined) =============

@app.route('/api/rfid/register', methods=['POST'])
def register_rfid_tag():
    from nfc_handler import save_rfid_db, load_rfid_db
    data = request.json
    uid = data.get('uid')
    username = data.get('name')
    
    # 1. Load existing data from the actual FILE
    db = load_rfid_db() 
    
    # 2. Update the dictionary
    db[uid] = {"name": username}
    
    # 3. CRITICAL: Write the dictionary back to the physical .json FILE
    save_rfid_db(db) 
    
    return jsonify({'success': True, 'message': 'Card linked permanently!'}), 200

@app.route('/api/rfid/list', methods=['GET'])
def list_rfid_cards():
    return jsonify(load_rfid_db()) # Sends the whole JSON file to the frontend


@app.route('/api/rfid/remove', methods=['POST'])
def remove_rfid_card():
    """Deletes a specific card link from the JSON file"""
    # Import the helper functions from your nfc_handler file
    from nfc_handler import save_rfid_db, load_rfid_db
    
    try:
        data = request.json
        uid = data.get('uid')
        
        if not uid:
            return jsonify({'success': False, 'message': 'No UID provided'}), 400
            
        db = load_rfid_db()
        
        if uid in db:
            del db[uid] # Remove the card from the dictionary
            save_rfid_db(db) # Save the updated dictionary back to rfid_users.json
            return jsonify({'success': True, 'message': f'Card {uid} removed'})
            
        return jsonify({'success': False, 'message': 'Card not found in database'}), 404
        
    except Exception as e:
        print(f"Error removing card: {e}")
        return jsonify({'success': False, 'message': str(e)}), 500

# ============= RFID AUTO-LOGIN ROUTE (Option 2) =============
@app.route('/api/rfid/auto-login', methods=['POST'])
def rfid_auto_login():
    from nfc_handler import load_rfid_db
    uid = request.json.get('uid')
    
    # Always read the file from disk to get the most recent links
    db = load_rfid_db()
    
    # 1. CASE: The card is already registered in rfid_users.json
    if uid in db:
        username = db[uid]['name']
        try:
            con = get_connection()
            cur = con.cursor()
            
            # Find the user in your official MySQL 'users' table
            cur.execute("SELECT user_id FROM users WHERE username = %s", (username,))
            user = cur.fetchone()
            con.close()
            
            if user:
                # Start a real Flask session for this user
                session['user_id'] = user[0]
                session['username'] = username
                session.permanent = True
                
                # Clear the ESP32 scan memory so it's ready for next time
                clear_scan()
                
                return jsonify({
                    'success': True, 
                    'status': 'logged_in', 
                    'message': f'Welcome back, {username}!'
                }), 200
            else:
                return jsonify({'success': False, 'error': 'User found in RFID list but not in MySQL database'}), 404
                
        except Exception as e:
            return jsonify({'error': f'Database bridge failed: {str(e)}'}), 500
            
    # 2. CASE: The card is NOT in rfid_users.json
    # We return 200 with a special status so the frontend can trigger the registration prompt
   # 2. CASE: The card is NOT in rfid_users.json
    return jsonify({
        'success': False, 
        'status': 'new_card_detected', 
        'uid': uid,
        'message': 'New card detected! Please link a username.' # Added this line
    }), 200


@app.route('/api/goals/<int:goal_id>/contribute', methods=['POST'])
@login_required
def contribute_to_goal(goal_id):
    """Contribute money to a specific goal and record as expense"""
    user_id = session['user_id']
    con = None
    try:
        data = request.json
        if not data:
            return jsonify({'error': 'Invalid request - JSON body required'}), 400
        
        try:
            amount = float(data.get('amount', 0))
        except (ValueError, TypeError):
            return jsonify({'error': 'Amount must be a valid number'}), 400
        
        date = data.get('date', '').strip()
        note = data.get('note', 'Goal contribution').strip()
        
        if amount <= 0:
            return jsonify({'error': 'Amount must be greater than 0'}), 400
        
        if not date:
            return jsonify({'error': 'Date is required'}), 400
        
        # Validate date format
        try:
            from datetime import datetime as dt
            dt.strptime(date, '%Y-%m-%d')
        except ValueError:
            return jsonify({'error': 'Date must be in YYYY-MM-DD format'}), 400
        
        con = get_connection()
        cur = con.cursor()
        
        # Verify goal ownership - get title and saved_amount
        cur.execute("SELECT title, saved_amount, target_amount FROM goals WHERE goal_id = %s AND user_id = %s", 
                   (goal_id, user_id))
        goal = cur.fetchone()
        
        if not goal:
            con.close()
            return jsonify({'error': 'Goal not found'}), 404
        
        goal_name, saved_amount, target_amount = goal
        saved_amount = float(saved_amount or 0)
        
        # Update goal with contribution
        new_amount = min(saved_amount + amount, float(target_amount))
        cur.execute("""
            UPDATE goals 
            SET saved_amount = %s
            WHERE goal_id = %s AND user_id = %s
        """, (new_amount, goal_id, user_id))
        
        # Record as expense with special category and link to goal
        cur.execute("""
            INSERT INTO expenses (user_id, amount, category, date, note, goal_id)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (user_id, amount, f'Goal: {goal_name}', date, note, goal_id))
        
        con.commit()
        con.close()
        
        return jsonify({
            'success': True,
            'message': f'Contributed ₹{amount:.2f} to {goal_name}',
            'new_amount': new_amount,
            'target_amount': float(target_amount)
        }), 201
    except Exception as e:
        if con:
            con.close()
        return jsonify({'error': str(e)}), 500


@app.route('/api/goals/all', methods=['GET'])
@login_required
def get_all_goals_list():
    """Get all goals for current user - for dropdown selection"""
    user_id = session['user_id']
    con = None
    try:
        con = get_connection()
        cur = con.cursor()
        
        cur.execute("""
            SELECT goal_id, title as goal_name, target_amount, saved_amount, deadline
            FROM goals WHERE user_id = %s
            ORDER BY deadline ASC
        """, (user_id,))
        
        goals = []
        for row in cur.fetchall():
            goal_id, goal_name, target_amount, saved_amount, deadline = row
            target = float(target_amount)
            saved = float(saved_amount or 0)
            progress = round((saved / target * 100), 1) if target > 0 else 0
            goals.append({
                'goal_id': goal_id,
                'goal_name': goal_name,
                'current_amount': saved,
                'target_amount': target,
                'progress_percent': progress
            })
        
        con.close()
        return jsonify(goals), 200
    except Exception as e:
        if con:
            con.close()
        return jsonify({'error': str(e)}), 500


# ============= INCOME ROUTES =============
@app.route('/income')
@login_required
def income_page():
    return render_template('income.html')


@app.route('/api/income', methods=['GET'])
@login_required
def get_income():
    user_id = session['user_id']
    con = None
    try:
        con = get_connection()
        cur = con.cursor()
        cur.execute("""SELECT i.income_id, i.amount, i.source, i.date, 
                       COALESCE(i.group_id, 0), COALESCE(g.group_name, 'Personal')
                       FROM income i
                       LEFT JOIN `groups` g ON i.group_id = g.group_id
                       WHERE i.user_id = %s ORDER BY i.date DESC""", (user_id,))
        income = [{'id': r[0], 'amount': float(r[1]), 'source': r[2], 
                  'date': str(r[3]), 'group_id': r[4], 'group_name': r[5]} 
                 for r in cur.fetchall()]
        con.close()
        return jsonify(income), 200
    except Exception as e:
        if con:
            con.close()
        return jsonify({'error': f'Failed to fetch income: {str(e)}'}), 500


@app.route('/api/income', methods=['POST'])
@login_required
def add_income():
    user_id = session['user_id']
    try:
        data = request.json
        if not data:
            return jsonify({'error': 'Invalid request - JSON body required'}), 400
        
        try:
            amount = float(data.get('amount', 0))
        except (ValueError, TypeError):
            return jsonify({'error': 'Amount must be a valid number'}), 400
        
        source = data.get('source', '').strip()
        date = data.get('date', '').strip()
        group_id = data.get('group_id', None)
        
        if amount <= 0:
            return jsonify({'error': 'Amount must be greater than 0'}), 400
        
        if not source:
            return jsonify({'error': 'Source is required'}), 400
        
        if not date:
            return jsonify({'error': 'Date is required'}), 400
        
        # Validate date format
        try:
            from datetime import datetime as dt
            dt.strptime(date, '%Y-%m-%d')
        except ValueError:
            return jsonify({'error': 'Date must be in YYYY-MM-DD format'}), 400
        
        con = None
        try:
            con = get_connection()
            cur = con.cursor()
            cur.execute("""INSERT INTO income (user_id, amount, source, date, group_id)
                          VALUES (%s, %s, %s, %s, %s)""",
                       (user_id, amount, source, date, group_id))
            con.commit()
            con.close()
            
            return jsonify({'success': True, 'message': 'Income added successfully'}), 201
        except Exception as db_error:
            if con:
                con.close()
            return jsonify({'error': f'Failed to add income: {str(db_error)}'}), 500
            
    except Exception as e:
        return jsonify({'error': f'Server error: {str(e)}'}), 500


@app.route('/api/income/<int:income_id>', methods=['PUT'])
@login_required
def edit_income(income_id):
    user_id = session['user_id']
    try:
        data = request.json
        if not data:
            return jsonify({'error': 'Invalid request - JSON body required'}), 400
        
        # Verify ownership
        con = get_connection()
        cur = con.cursor()
        cur.execute("SELECT user_id FROM income WHERE income_id = %s", (income_id,))
        result = cur.fetchone()
        con.close()
        
        if not result or result[0] != user_id:
            return jsonify({'error': 'Unauthorized - you can only edit your own income'}), 403
        
        try:
            amount = float(data.get('amount', 0))
        except (ValueError, TypeError):
            return jsonify({'error': 'Amount must be a valid number'}), 400
        
        source = data.get('source', '').strip()
        date = data.get('date', '').strip()
        
        if amount <= 0:
            return jsonify({'error': 'Amount must be greater than 0'}), 400
        
        if not source:
            return jsonify({'error': 'Source is required'}), 400
        
        if not date:
            return jsonify({'error': 'Date is required'}), 400
        
        # Validate date format
        try:
            from datetime import datetime as dt
            dt.strptime(date, '%Y-%m-%d')
        except ValueError:
            return jsonify({'error': 'Date must be in YYYY-MM-DD format'}), 400
        
        con = None
        try:
            con = get_connection()
            cur = con.cursor()
            cur.execute("""UPDATE income 
                          SET amount = %s, source = %s, date = %s
                          WHERE income_id = %s AND user_id = %s""",
                       (amount, source, date, income_id, user_id))
            con.commit()
            con.close()
            
            return jsonify({'success': True, 'message': 'Income updated successfully'}), 200
        except Exception as db_error:
            if con:
                con.close()
            return jsonify({'error': f'Failed to update income: {str(db_error)}'}), 500
            
    except Exception as e:
        return jsonify({'error': f'Server error: {str(e)}'}), 500


@app.route('/api/income/<int:income_id>', methods=['DELETE'])
@login_required
def delete_income(income_id):
    user_id = session['user_id']
    try:
        con = get_connection()
        cur = con.cursor()
        cur.execute("DELETE FROM income WHERE income_id = %s AND user_id = %s", 
                   (income_id, user_id))
        con.commit()
        con.close()
        return jsonify({'success': True}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============= ANALYTICS ROUTES =============
@app.route('/analytics')
@login_required
def analytics_page():
    return render_template('analytics.html')


@app.route('/api/analytics/monthly')
@login_required
def analytics_monthly():
    user_id = session['user_id']
    try:
        con = get_connection()
        cur = con.cursor()
        
        cur.execute("""SELECT DATE_FORMAT(date, '%Y-%m') as month, 
                       SUM(amount) as total
                       FROM expenses WHERE user_id = %s
                       GROUP BY DATE_FORMAT(date, '%Y-%m')
                       ORDER BY month DESC LIMIT 12""", (user_id,))
        
        data = cur.fetchall()
        con.close()
        
        months = [r[0] for r in reversed(data)]
        totals = [float(r[1]) for r in reversed(data)]
        
        return jsonify({'months': months, 'totals': totals}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/analytics/category')
@login_required
def analytics_category():
    user_id = session['user_id']
    try:
        con = get_connection()
        cur = con.cursor()
        
        cur.execute("""SELECT category, SUM(amount) as total
                       FROM expenses WHERE user_id = %s
                       GROUP BY category""", (user_id,))
        
        data = cur.fetchall()
        con.close()
        
        categories = [r[0] for r in data]
        totals = [float(r[1]) for r in data]
        
        return jsonify({'categories': categories, 'totals': totals}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/analytics/comparison')
@login_required
def analytics_comparison():
    user_id = session['user_id']
    try:
        con = get_connection()
        cur = con.cursor()
        
        # Get last 2 months
        cur.execute("""SELECT DATE_FORMAT(date, '%Y-%m') as month, SUM(amount) as total
                       FROM expenses WHERE user_id = %s
                       GROUP BY DATE_FORMAT(date, '%Y-%m')
                       ORDER BY month DESC LIMIT 2""", (user_id,))
        
        months_data = cur.fetchall()
        con.close()
        
        if len(months_data) < 2:
            current = float(months_data[0][1]) if months_data else 0
            previous = 0
        else:
            current = float(months_data[0][1])
            previous = float(months_data[1][1])
        
        change_percent = ((current - previous) / previous * 100) if previous > 0 else 0
        
        return jsonify({
            'current_month': current,
            'previous_month': previous,
            'change_percent': round(change_percent, 2),
            'trend': 'up' if change_percent > 0 else 'down'
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/analytics/category-growth')
@login_required
def analytics_category_growth():
    user_id = session['user_id']
    try:
        con = get_connection()
        cur = con.cursor()
        
        # Get current month's category totals
        cur.execute("""SELECT category, SUM(amount) as total
                       FROM expenses 
                       WHERE user_id = %s AND DATE_FORMAT(date, '%Y-%m') = DATE_FORMAT(NOW(), '%Y-%m')
                       GROUP BY category""", (user_id,))
        
        current_month_data = {r[0]: float(r[1]) for r in cur.fetchall()}
        
        # Get previous month's category totals
        cur.execute("""SELECT category, SUM(amount) as total
                       FROM expenses 
                       WHERE user_id = %s AND DATE_FORMAT(date, '%Y-%m') = DATE_FORMAT(DATE_SUB(NOW(), INTERVAL 1 MONTH), '%Y-%m')
                       GROUP BY category""", (user_id,))
        
        previous_month_data = {r[0]: float(r[1]) for r in cur.fetchall()}
        con.close()
        
        # Calculate growth for each category
        growth_data = []
        all_categories = set(list(current_month_data.keys()) + list(previous_month_data.keys()))
        
        for category in all_categories:
            current = current_month_data.get(category, 0)
            previous = previous_month_data.get(category, 0)
            
            if previous > 0:
                growth_percent = ((current - previous) / previous * 100)
            else:
                growth_percent = 100 if current > 0 else 0
            
            growth_data.append({
                'category': category,
                'current': current,
                'previous': previous,
                'growth_percent': round(growth_percent, 2)
            })
        
        # Sort by growth percentage (descending)
        growth_data.sort(key=lambda x: x['growth_percent'], reverse=True)
        
        return jsonify({'categories': growth_data}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============= NOTIFICATIONS & MEMORY ROUTES =============
@app.route('/notifications')
@login_required
def notifications_page():
    return render_template('notifications.html')


@app.route('/api/notifications/memory')
@login_required
def get_memory_notifications():
    user_id = session['user_id']
    try:
        notifications = get_notifications(user_id)
        return jsonify({'notifications': notifications}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/notifications/nudges')
@login_required
def get_nudges():
    user_id = session['user_id']
    try:
        nudges = generate_nudges(user_id)
        return jsonify({'nudges': nudges}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/notifications/missing')
@login_required
def get_missing_entries():
    user_id = session['user_id']
    try:
        missing = detect_missing_entries(user_id)
        return jsonify({'missing': missing}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============= GOALS & CHALLENGES PAGE ROUTES =============
@app.route('/goals')
@login_required
def goals_page():
    return render_template('goals.html')


@app.route('/challenges')
@login_required
def challenges_page():
    return render_template('challenges.html')


# ============= GROUPS ROUTES =============
@app.route('/groups')
@login_required
def groups_page():
    return render_template('groups.html')


@app.route('/api/group/create', methods=['POST'])
@login_required
def api_create_group():
    user_id = session['user_id']
    data = request.json
    group_name = data.get('group_name', '').strip()
    
    if not group_name:
        return jsonify({'error': 'Group name required'}), 400
    
    try:
        result = create_group(user_id, group_name)
        return jsonify(result), 201
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/group/join', methods=['POST'])
@login_required
def api_join_group():
    user_id = session['user_id']
    data = request.json
    code = data.get('code', '').strip()
    
    if not code:
        return jsonify({'error': 'Group code required'}), 400
    
    try:
        result = join_group(user_id, code)
        return jsonify(result), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/group/data')
@login_required
def api_get_group_data():
    user_id = session['user_id']
    group_id = request.args.get('group_id', type=int)
    
    if not group_id:
        return jsonify({'error': 'Group ID required'}), 400
    
    try:
        result, status = get_group_data(user_id, group_id)
        return jsonify(result), status
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/groups', methods=['GET'])
@login_required
def api_get_user_groups():
    """Get all groups the user is a member of"""
    user_id = session['user_id']
    try:
        groups_list = get_user_groups(user_id)
        return jsonify({'groups': groups_list, 'success': True}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/group/delete', methods=['POST'])
@login_required
def api_delete_group():
    """Delete a group - only creator can delete"""
    user_id = session['user_id']
    data = request.json
    group_id = data.get('group_id')
    
    if not group_id:
        return jsonify({'error': 'Group ID required'}), 400
    
    try:
        result, status_code = delete_group(user_id, group_id)
        return jsonify(result), status_code
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============= NFC HANDLER ROUTES =============
@app.route('/api/nfc/scan', methods=['POST'])
@login_required
def nfc_scan():
    user_id = session['user_id']
    data = request.json
    category = data.get('category', '').strip()
    
    if not category:
        return jsonify({'error': 'Category required'}), 400
    
    try:
        suggestion = handle_nfc_input(user_id, category)
        return jsonify(suggestion), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============= YEARLY EXPENSE PREDICTOR =============
@app.route('/api/analytics/yearly_prediction')
@login_required
def yearly_prediction():
    """Predict yearly expenses based on past spending"""
    user_id = session['user_id']
    con = None
    try:
        con = get_connection()
        cur = con.cursor()
        
        # Get last 12 months of expense data
        cur.execute("""
            SELECT DATE_FORMAT(date, '%Y-%m') as month, SUM(amount) as total
            FROM expenses 
            WHERE user_id = %s AND date >= DATE_SUB(CURDATE(), INTERVAL 12 MONTH)
            GROUP BY DATE_FORMAT(date, '%Y-%m')
            ORDER BY month
        """, (user_id,))
        
        monthly_data = cur.fetchall()
        con.close()
        
        if not monthly_data:
            return jsonify({
                'projected_yearly_expense': 0,
                'projected_savings': 0,
                'average_monthly': 0,
                'data_points': 0
            }), 200
        
        # Calculate average monthly expense
        total_months = len(monthly_data)
        total_expense = sum(float(row[1] or 0) for row in monthly_data)
        average_monthly = total_expense / total_months
        
        # Project to yearly
        projected_yearly = average_monthly * 12
        
        # Get total income to calculate savings
        con = get_connection()
        cur = con.cursor()
        cur.execute("""
            SELECT SUM(amount) FROM income 
            WHERE user_id = %s AND date >= DATE_SUB(CURDATE(), INTERVAL 12 MONTH)
        """, (user_id,))
        result = cur.fetchone()
        total_income = float(result[0] or 0) if result else 0
        con.close()
        
        projected_yearly_income = (total_income / total_months * 12) if total_months > 0 else 0
        projected_savings = projected_yearly_income - projected_yearly
        
        return jsonify({
            'projected_yearly_expense': round(projected_yearly, 2),
            'projected_savings': round(projected_savings, 2),
            'average_monthly': round(average_monthly, 2),
            'data_points': total_months
        }), 200
    except Exception as e:
        if con:
            con.close()
        return jsonify({'error': str(e)}), 500


# ============= GOALS MANAGEMENT =============
@app.route('/api/goals', methods=['GET'])
@login_required
def get_goals():
    """Get all goals for current user"""
    user_id = session['user_id']
    con = None
    try:
        con = get_connection()
        cur = con.cursor()
        
        cur.execute("""
            SELECT goal_id, title as goal_name, target_amount, saved_amount, deadline
            FROM goals
            WHERE user_id = %s
            ORDER BY deadline ASC, goal_id DESC
        """, (user_id,))
        
        goals = []
        for row in cur.fetchall():
            goal_id, goal_name, target_amount, saved_amount, deadline = row
            target = float(target_amount)
            saved = float(saved_amount or 0)
            progress = round((saved / target * 100), 1) if target > 0 else 0
            
            goals.append({
                'goal_id': goal_id,
                'goal_name': goal_name,
                'target_amount': target,
                'current_saved': saved,
                'deadline': str(deadline) if deadline else None,
                'progress_percent': progress,
                'status': 'Completed' if progress >= 100 else 'Near Completion' if progress >= 80 else 'In Progress'
            })
        
        con.close()
        return jsonify(goals), 200
    except Exception as e:
        if con:
            con.close()
        print(f"Error in get_goals: {str(e)}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/goals', methods=['POST'])
@login_required
def create_goal():
    """Create a new goal"""
    user_id = session['user_id']
    data = request.json
    
    try:
        goal_name = data.get('goal_name', '').strip()
        target_amount = float(data.get('target_amount', 0))
        deadline = data.get('deadline', '').strip()
        
        if not goal_name or target_amount <= 0 or not deadline:
            return jsonify({'error': 'Goal name, positive amount, and deadline required'}), 400
        
        con = get_connection()
        cur = con.cursor()
        
        # Try new schema first (with goal_name, category, priority)
        try:
            category = data.get('category', 'Other').strip()
            priority = data.get('priority', 'medium').strip()
            cur.execute("""
                INSERT INTO goals (user_id, goal_name, target_amount, deadline, category, priority)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (user_id, goal_name, target_amount, deadline, category, priority))
        except:
            # Fall back to current schema (uses 'title' column instead of 'goal_name')
            cur.execute("""
                INSERT INTO goals (user_id, title, target_amount, deadline)
                VALUES (%s, %s, %s, %s)
            """, (user_id, goal_name, target_amount, deadline))
        
        con.commit()
        con.close()
        
        return jsonify({'success': True, 'message': 'Goal created successfully'}), 201
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/goals/<int:goal_id>', methods=['PUT'])
@login_required
def update_goal(goal_id):
    """Update a goal"""
    user_id = session['user_id']
    data = request.json
    
    try:
        # Verify ownership
        con = get_connection()
        cur = con.cursor()
        cur.execute("SELECT user_id FROM goals WHERE goal_id = %s", (goal_id,))
        result = cur.fetchone()
        con.close()
        
        if not result or result[0] != user_id:
            return jsonify({'error': 'Unauthorized'}), 403
        
        goal_name = data.get('goal_name', '').strip()
        target_amount = data.get('target_amount')
        deadline = data.get('deadline', '').strip()
        
        con = get_connection()
        cur = con.cursor()
        
        if goal_name:
            cur.execute("UPDATE goals SET title = %s WHERE goal_id = %s", (goal_name, goal_id))
        if target_amount is not None:
            cur.execute("UPDATE goals SET target_amount = %s WHERE goal_id = %s", (target_amount, goal_id))
        if deadline:
            cur.execute("UPDATE goals SET deadline = %s WHERE goal_id = %s", (deadline, goal_id))
        
        con.commit()
        con.close()
        
        return jsonify({'success': True, 'message': 'Goal updated successfully'}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/goals/<int:goal_id>', methods=['DELETE'])
@login_required
def delete_goal(goal_id):
    """Delete a goal"""
    user_id = session['user_id']
    con = None
    try:
        con = get_connection()
        cur = con.cursor()
        cur.execute("DELETE FROM goals WHERE goal_id = %s AND user_id = %s", (goal_id, user_id))
        con.commit()
        con.close()
        
        return jsonify({'success': True}), 200
    except Exception as e:
        if con:
            con.close()
        return jsonify({'error': str(e)}), 500


@app.route('/api/goals/analysis/<int:goal_id>')
@login_required
def goal_analysis(goal_id):
    """Analyze a goal - calculate required monthly savings and comparison"""
    user_id = session['user_id']
    con = None
    try:
        con = get_connection()
        cur = con.cursor()
        
        # Query goal data with error handling
        cur.execute("""
            SELECT goal_id, title as goal_name, target_amount, COALESCE(saved_amount, 0), deadline 
            FROM goals WHERE goal_id = %s AND user_id = %s
        """, (goal_id, user_id))
        goal_row = cur.fetchone()
        
        if not goal_row:
            if con:
                con.close()
            return jsonify({'error': 'Goal not found'}), 404
        
        goal_id_ret, goal_name, target, current, deadline = goal_row
        
        # Calculate required monthly savings
        from datetime import datetime as dt
        try:
            deadline_date = dt.strptime(str(deadline), '%Y-%m-%d') if isinstance(deadline, str) else deadline
        except:
            deadline_date = dt.now()
        
        today = dt.now()
        months_remaining = max(1, (deadline_date.year - today.year) * 12 + (deadline_date.month - today.month))
        
        target_float = float(target or 0)
        current_float = float(current or 0)
        remaining_amount = max(0, target_float - current_float)
        required_monthly = remaining_amount / months_remaining if months_remaining > 0 else 0
        
        # Get current monthly spending
        cur.execute("""
            SELECT SUM(amount) FROM expenses 
            WHERE user_id = %s AND date >= DATE_SUB(CURDATE(), INTERVAL 1 MONTH)
        """, (user_id,))
        result = cur.fetchone()
        current_monthly_spending = float(result[0] or 0) if result else 0
        
        con.close()
        
        shortfall = current_monthly_spending - required_monthly if required_monthly > 0 else 0
        
        return jsonify({
            'goal_id': goal_id_ret,
            'goal_name': goal_name,
            'target_amount': target_float,
            'current_amount': current_float,
            'remaining_amount': remaining_amount,
            'months_remaining': months_remaining,
            'required_monthly_savings': round(required_monthly, 2),
            'current_monthly_spending': round(current_monthly_spending, 2),
            'shortfall': round(max(0, shortfall), 2),
            'on_track': shortfall <= 0
        }), 200
    except Exception as e:
        if con:
            con.close()
        return jsonify({'error': str(e)}), 500


# ============= SPENDING INSIGHTS =============
@app.route('/api/insights/spending')
@login_required
def get_spending_insights():
    """Generate spending insights"""
    user_id = session['user_id']
    con = None
    try:
        con = get_connection()
        cur = con.cursor()
        
        # Top expense category
        cur.execute("""
            SELECT category, SUM(amount) as total
            FROM expenses WHERE user_id = %s
            GROUP BY category ORDER BY total DESC LIMIT 1
        """, (user_id,))
        top_category = cur.fetchone()
        
        # Most frequent category
        cur.execute("""
            SELECT category, COUNT(*) as count
            FROM expenses WHERE user_id = %s
            GROUP BY category ORDER BY count DESC LIMIT 1
        """, (user_id,))
        frequent_category = cur.fetchone()
        
        # Highest spending day
        cur.execute("""
            SELECT date, SUM(amount) as total
            FROM expenses WHERE user_id = %s
            GROUP BY date ORDER BY total DESC LIMIT 1
        """, (user_id,))
        highest_day = cur.fetchone()
        
        # Current month total
        cur.execute("""
            SELECT SUM(amount) FROM expenses 
            WHERE user_id = %s AND DATE_FORMAT(date, '%Y-%m') = DATE_FORMAT(NOW(), '%Y-%m')
        """, (user_id,))
        current_month = float(cur.fetchone()[0] or 0)
        
        con.close()
        
        insights = []
        
        if top_category:
            insights.append(f"💰 Your biggest expense category is {top_category[0]} with ₹{float(top_category[1]):.2f}")
        
        if frequent_category:
            insights.append(f"🔄 You spend most often on {frequent_category[0]} ({frequent_category[1]} times)")
        
        if highest_day:
            insights.append(f"📅 Your highest spending day was {highest_day[0]} with ₹{float(highest_day[1]):.2f}")
        
        if current_month > 0:
            insights.append(f"📊 You've spent ₹{current_month:.2f} this month so far")
        
        return jsonify({'insights': insights}), 200
    except Exception as e:
        if con:
            con.close()
        return jsonify({'error': str(e)}), 500


# ============= MISSED SAVINGS OPPORTUNITIES =============
def detect_missed_savings(user_id):
    """Detect repeated unnecessary expenses and estimate savings"""
    con = None
    try:
        con = get_connection()
        cur = con.cursor()
        
        # Get last 7 days of expenses
        cur.execute("""
            SELECT category, COUNT(*) as frequency, SUM(amount) as total
            FROM expenses 
            WHERE user_id = %s AND date >= DATE_SUB(CURDATE(), INTERVAL 7 DAY)
            GROUP BY category HAVING frequency >= 2
            ORDER BY total DESC
        """, (user_id,))
        
        repeated_expenses = cur.fetchall()
        con.close()
        
        opportunities = []
        total_savings = 0
        
        for category, frequency, total in repeated_expenses:
            if category.lower() in ['food', 'outing', 'entertainment', 'gaming']:
                # Convert Decimal to float first, then multiply
                total_float = float(total)
                savings = total_float * 0.3  # Estimate 30% savings potential
                total_savings += savings
                opportunities.append({
                    'category': category,
                    'frequency': frequency,
                    'total_spent': total_float,
                    'estimated_savings': round(savings, 2),
                    'message': f"You spent ₹{total_float:.2f} on {category} {frequency} times this week. Cooking at home or reducing visits could save ₹{savings:.2f}"
                })
        
        return opportunities, round(total_savings, 2)
    except Exception as e:
        return [], 0


@app.route('/api/insights/missed-savings')
@login_required
def get_missed_savings():
    """Get missed savings opportunities"""
    user_id = session['user_id']
    try:
        opportunities, total_savings = detect_missed_savings(user_id)
        return jsonify({
            'opportunities': opportunities,
            'total_potential_savings': total_savings
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============= CHALLENGES MANAGEMENT =============
@app.route('/api/challenges', methods=['GET'])
@login_required
def get_challenges():
    """Get all challenges for current user"""
    user_id = session['user_id']
    con = None
    try:
        con = get_connection()
        cur = con.cursor()
        cur.execute("""
            SELECT challenge_id, challenge_name, description, challenge_type, category, 
                   target_amount, duration_days, start_date, end_date, status, completed
            FROM challenges WHERE user_id = %s ORDER BY start_date DESC
        """, (user_id,))
        
        challenges = []
        for row in cur.fetchall():
            challenges.append({
                'challenge_id': row[0],
                'challenge_name': row[1],
                'description': row[2],
                'challenge_type': row[3],
                'category': row[4],
                'target_amount': float(row[5]) if row[5] else None,
                'duration_days': row[6],
                'start_date': str(row[7]),
                'end_date': str(row[8]),
                'status': row[9],
                'completed': row[10]
            })
        
        con.close()
        return jsonify(challenges), 200
    except Exception as e:
        if con:
            con.close()
        return jsonify({'error': str(e)}), 500


@app.route('/api/challenges/generate', methods=['POST'])
@login_required
def generate_challenges():
    """Auto-generate personalized challenges based on spending and income"""
    user_id = session['user_id']
    con = None
    try:
        con = get_connection()
        cur = con.cursor()
        
        from datetime import datetime, timedelta
        today = datetime.now().date()
        
        # Get user's monthly income
        cur.execute("""
            SELECT SUM(amount) FROM income 
            WHERE user_id = %s AND date >= DATE_SUB(CURDATE(), INTERVAL 30 DAY)
        """, (user_id,))
        monthly_income = float(cur.fetchone()[0] or 0)
        
        # Get user's monthly budget from settings
        cur.execute("SELECT monthly_budget FROM settings WHERE user_id = %s", (user_id,))
        result = cur.fetchone()
        monthly_budget = float(result[0] or 0) if result else 0
        
        # Determine income level (low, medium, high)
        if monthly_income > 0:
            if monthly_income < 25000:
                income_level = 'low'
            elif monthly_income < 75000:
                income_level = 'medium'
            else:
                income_level = 'high'
        else:
            income_level = 'medium'
        
        # Get spending data to determine challenge
        cur.execute("""
            SELECT category, SUM(amount) as total, COUNT(*) as count
            FROM expenses 
            WHERE user_id = %s AND date >= DATE_SUB(CURDATE(), INTERVAL 30 DAY)
            GROUP BY category ORDER BY total DESC LIMIT 5
        """, (user_id,))
        
        top_categories = cur.fetchall()
        challenges_created = []
        
        # Challenge types based on income and spending patterns
        challenge_templates = {
            'low': [
                {'type': 'no-spend', 'duration': 5, 'multiplier': 0.3, 'template': 'Avoid {category} spending for {duration} days'},
                {'type': 'reduction', 'duration': 7, 'multiplier': 0.7, 'template': 'Reduce {category} spending by 30% this week'},
                {'type': 'limit', 'duration': 14, 'multiplier': 0.8, 'template': 'Keep {category} spending under ₹{target} for 2 weeks'},
            ],
            'medium': [
                {'type': 'no-spend', 'duration': 7, 'multiplier': 0.5, 'template': 'No {category} spending for {duration} days'},
                {'type': 'reduction', 'duration': 10, 'multiplier': 0.6, 'template': 'Cut {category} spending in half this week'},
                {'type': 'limit', 'duration': 14, 'multiplier': 0.75, 'template': 'Limit {category} to ₹{target} per day'},
                {'type': 'save', 'duration': 30, 'multiplier': 0.9, 'template': 'Save ₹{target} by reducing {category} this month'},
            ],
            'high': [
                {'type': 'balance', 'duration': 7, 'multiplier': 0.4, 'template': 'Balance your {category} spending - aim for ₹{target}'},
                {'type': 'reduction', 'duration': 14, 'multiplier': 0.7, 'template': 'Reduce {category} expenses by 25% this week'},
                {'type': 'limit', 'duration': 30, 'multiplier': 0.8, 'template': 'Keep {category} within ₹{target}/month'},
                {'type': 'invest', 'duration': 30, 'multiplier': 0.95, 'template': 'Redirect ₹{target} from {category} to savings'},
            ]
        }
        
        # Selectable categories for challenges
        challenge_categories = ['Food', 'Entertainment', 'Outing', 'Gaming', 'Shopping', 'Miscellaneous']
        
        template_list = challenge_templates.get(income_level, challenge_templates['medium'])
        template_idx = 0
        
        for category, total, count in top_categories:
            if category not in challenge_categories:
                continue
                
            total_float = float(total)
            
            # Select challenge template (rotate through available templates)
            template = template_list[template_idx % len(template_list)]
            template_idx += 1
            
            duration = template['duration']
            challenge_type = template['type']
            target_value = total_float * template['multiplier']
            
            # Create descriptive challenge name
            if challenge_type == 'no-spend':
                challenge_name = f"No {category} for {duration} days"
                description = f"Avoid {category} spending for {duration} consecutive days"
            elif challenge_type == 'reduction':
                reduction_pct = int((1 - template['multiplier']) * 100)
                challenge_name = f"Reduce {category} by {reduction_pct}%"
                description = f"Cut down on {category} spending by {reduction_pct}% this week"
            elif challenge_type == 'limit':
                challenge_name = f"Limit {category} spending"
                description = f"Keep {category} expenses under ₹{target_value:.0f} for {duration} days"
            elif challenge_type == 'save':
                challenge_name = f"Save from {category} cuts"
                description = f"Save ₹{target_value:.0f} by reducing {category} expenses this month"
            elif challenge_type == 'balance':
                challenge_name = f"Balance {category} spending"
                description = f"Maintain balanced {category} expenses at ₹{target_value:.0f}"
            elif challenge_type == 'invest':
                challenge_name = f"Invest {category} savings"
                description = f"Redirect ₹{target_value:.0f} from {category} to your savings"
            
            # Check if similar challenge exists
            cur.execute("""
                SELECT challenge_id FROM challenges 
                WHERE user_id = %s AND challenge_name = %s AND status = 'active'
            """, (user_id, challenge_name))
            
            if not cur.fetchone():
                end_date = today + timedelta(days=duration)
                cur.execute("""
                    INSERT INTO challenges 
                    (user_id, challenge_name, description, challenge_type, category, 
                     target_amount, duration_days, start_date, end_date, status)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """, (user_id, challenge_name, description, 
                      challenge_type, category, target_value, duration, today, end_date, 'active'))
                challenges_created.append(challenge_name)
        
        con.commit()
        con.close()
        
        return jsonify({
            'success': True,
            'challenges_created': challenges_created,
            'income_level': income_level,
            'message': f'Created {len(challenges_created)} personalized challenge(s)'
        }), 201
    except Exception as e:
        if con:
            con.close()
        return jsonify({'error': str(e)}), 500


@app.route('/api/challenges/<int:challenge_id>/complete', methods=['POST'])
@login_required
def complete_challenge(challenge_id):
    """Mark a challenge as completed and award points"""
    user_id = session['user_id']
    con = None
    try:
        con = get_connection()
        cur = con.cursor()
        
        # Verify ownership and update challenge
        cur.execute("""
            UPDATE challenges SET completed = 1, status = 'completed'
            WHERE challenge_id = %s AND user_id = %s
        """, (challenge_id, user_id))
        
        # Award gamification points
        cur.execute("""
            UPDATE user_gamification SET points = points + 50
            WHERE user_id = %s
        """, (user_id,))
        
        con.commit()
        con.close()
        
        return jsonify({'success': True, 'message': 'Challenge completed! +50 points'}), 200
    except Exception as e:
        if con:
            con.close()
        return jsonify({'error': str(e)}), 500


# ============= GAMIFICATION =============
@app.route('/api/gamification/stats')
@login_required
def get_gamification_stats():
    """Get user gamification stats"""
    user_id = session['user_id']
    con = None
    try:
        con = get_connection()
        cur = con.cursor()
        
        # Initialize if doesn't exist
        cur.execute("""
            INSERT IGNORE INTO user_gamification (user_id, points, current_streak, badges)
            VALUES (%s, 0, 0, '[]')
        """, (user_id,))
        
        cur.execute("""
            SELECT points, current_streak, longest_streak, level, badges
            FROM user_gamification WHERE user_id = %s
        """, (user_id,))
        
        result = cur.fetchone()
        con.close()
        
        if result:
            import json
            badges = json.loads(result[4]) if result[4] else []
            return jsonify({
                'points': result[0],
                'current_streak': result[1],
                'longest_streak': result[2],
                'level': result[3],
                'badges': badges
            }), 200
        else:
            return jsonify({
                'points': 0,
                'current_streak': 0,
                'longest_streak': 0,
                'level': 1,
                'badges': []
            }), 200
    except Exception as e:
        if con:
            con.close()
        return jsonify({'error': str(e)}), 500


@app.route('/api/gamification/add-points', methods=['POST'])
@login_required
def add_points():
    """Add points to user"""
    user_id = session['user_id']
    data = request.json
    points = int(data.get('points', 0))
    
    if points <= 0:
        return jsonify({'error': 'Points must be positive'}), 400
    
    con = None
    try:
        con = get_connection()
        cur = con.cursor()
        
        # Initialize if doesn't exist
        cur.execute("""
            INSERT IGNORE INTO user_gamification (user_id, points, current_streak, badges)
            VALUES (%s, 0, 0, '[]')
        """, (user_id,))
        
        cur.execute("""
            UPDATE user_gamification SET points = points + %s WHERE user_id = %s
        """, (points, user_id))
        
        con.commit()
        con.close()
        
        return jsonify({'success': True, 'message': f'Added {points} points'}), 200
    except Exception as e:
        if con:
            con.close()
        return jsonify({'error': str(e)}), 500


# ============= ERROR HANDLERS =============

# ============= API ALIAS ROUTES (For discoverability) =============
@app.route('/api/summary', methods=['GET'])
@login_required
def get_summary():
    """Alias for /api/dashboard/stats"""
    return get_dashboard_stats()

@app.route('/api/health-score', methods=['GET'])
@login_required
def get_health_score_api():
    """Alias for /api/dashboard/health-score"""
    return get_health_score()

@app.route('/api/financial-patterns', methods=['GET'])
@login_required
def get_financial_patterns():
    """Get financial patterns and insights"""
    return get_spending_insights()

@app.route('/api/notifications', methods=['GET'])
@login_required
def get_notifications_api():
    """Get notifications for current user"""
    user_id = session['user_id']
    try:
        con = get_connection()
        cur = con.cursor()
        cur.execute("""
            SELECT notification_id, notification_type, title, message, priority, is_read, created_at
            FROM notification_history
            WHERE user_id = %s
            ORDER BY created_at DESC
            LIMIT 50
        """, (user_id,))
        
        notifications = []
        for row in cur.fetchall():
            notifications.append({
                'notification_id': row[0],
                'type': row[1],
                'title': row[2],
                'message': row[3],
                'priority': row[4],
                'is_read': row[5],
                'created_at': str(row[6]) if row[6] else None
            })
        
        con.close()
        return jsonify(notifications), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# 1. The route the WEBSITE uses to check for scans (FIXES YOUR 404s)
@app.route('/api/rfid/check-login', methods=['GET'])
def check_rfid_login():
    from nfc_handler import latest_scan
    return jsonify(latest_scan)

# 2. The route the WEBSITE uses to clear memory after login
@app.route('/api/rfid/reset', methods=['POST'])
def reset_rfid():
    from nfc_handler import clear_scan
    clear_scan()
    return jsonify({"status": "success"}), 200

# ============= ERROR HANDLERS =============
@app.errorhandler(404)
def not_found(e):
    return jsonify({'error': 'Not found'}), 404

@app.errorhandler(500)
def server_error(e):
    return jsonify({'error': 'Server error'}), 500


if __name__ == '__main__':
    print("=" * 60)
    print("Finance Manager - Web Application")
    print("=" * 60)
    print("\nQUICK SETUP CHECKLIST:")
    print("\n1. Update database credentials in database.py")
    print("   - host: your MySQL host (default: localhost)")
    print("   - user: your MySQL username (default: root)")
    print("   - password: your MySQL password")
    print("   - database: database name (default: expense_db)")
    print("\n2. Create the database (if not exists):")
    print("   mysql -u root -p -e 'CREATE DATABASE IF NOT EXISTS expense_db;'")
    print("\n3. The Flask app has started:")
    print("   Database tables auto-initialize on startup")
    print("\n4. Open in browser:")
    print("   http://localhost:5000")
    print("\n" + "=" * 60)
    print("Server starting on http://0.0.0.0:5000")
    print("=" * 60 + "\n")
    
    app.run(debug=False, host='0.0.0.0', port=5000)
