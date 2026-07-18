from database import get_connection
from datetime import datetime, timedelta
import json
import os

def handle_nfc_input(user_id, category):
    """
    NFC Placeholder: Handle NFC input with category suggestion.
    
    When category is passed via NFC scan, suggest amount based on
    user's past expenses in that category.
    
    This is a placeholder for future Android NFC integration.
    """
    try:
        con = get_connection()
        cur = con.cursor()
        
        suggestion = {
            'category': category,
            'success': True
        }
        
        # Get average amount spent in this category
        cur.execute("""SELECT AVG(amount), MAX(amount), MIN(amount), COUNT(*)
                      FROM expenses
                      WHERE user_id = %s AND category = %s
                      AND date >= DATE_SUB(CURDATE(), INTERVAL 90 DAY)""", (user_id, category))
        
        result = cur.fetchone()
        
        if result and result[3] > 0:  # If there are past entries
            avg_amount = float(result[0] or 0)
            max_amount = float(result[1] or 0)
            min_amount = float(result[2] or 0)
            count = result[3]
            
            suggestion['suggested_amount'] = round(avg_amount, 2)
            suggestion['max_amount'] = round(max_amount, 2)
            suggestion['min_amount'] = round(min_amount, 2)
            suggestion['frequency'] = count
            suggestion['message'] = f"Based on your history, you usually spend ₹{round(avg_amount, 2)} on {category}"
        else:
            # No past data, estimate based on default categories
            default_estimates = {
                'Food': 50,
                'Outing': 200,
                'Shopping': 500,
                'Gaming': 100,
                'Education': 1000,
                'Savings': 5000,
                'Donations': 100,
                'Miscellaneous': 100
            }
            
            suggested = default_estimates.get(category, 100)
            suggestion['suggested_amount'] = suggested
            suggestion['message'] = f"No history found. Try entering ₹{suggested} for {category}"
        
        con.close()
        
        return suggestion
        
    except Exception as e:
        return {
            'success': False,
            'error': str(e),
            'category': category
        }


def validate_nfc_category(category):
    """Validate if category is recognized"""
    valid_categories = [
        'Food', 'Outing', 'Shopping', 'Gaming', 'Miscellaneous',
        'Education', 'Savings', 'Donations', 'Other'
    ]
    return category in valid_categories



# --- New RFID Login Logic ---
DB_FILE = "rfid_users.json"
# This acts as the "bridge" between the ESP32 and your Web App
latest_scan = {"uid": None, "status": "waiting"}

def load_rfid_db():
    """Loads the RFID user database from JSON"""
    if not os.path.exists(DB_FILE):
        return {}
    with open(DB_FILE, "r") as f:
        return json.load(f)

def save_rfid_db(db):
    """Saves the RFID user database to JSON"""
    with open(DB_FILE, "w") as f:
        json.dump(db, f, indent=4)

def record_scan(uid):
    """Called when the ESP32 scans a tag"""
    global latest_scan
    latest_scan = {"uid": uid.upper(), "status": "success"}

def clear_scan():
    """Resets the scan memory after login (Fixes the ImportError)"""
    global latest_scan
    latest_scan = {"uid": None, "status": "waiting"}