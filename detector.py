from database import get_connection
from datetime import datetime, timedelta

def detect_missing_entries(user_id):
    """
    Detect missing expected expense entries.
    
    Logic:
    - If user logs expenses daily, alert if no entry today
    - If user logs expenses on specific days, alert if pattern broken
    """
    try:
        con = get_connection()
        cur = con.cursor()
        alerts = []
        
        # Get user's logging frequency in the last 30 days
        cur.execute("""SELECT COUNT(DISTINCT DATE(date)) as days_with_entries,
                       COUNT(*) as total_entries
                      FROM expenses
                      WHERE user_id = %s AND date >= DATE_SUB(CURDATE(), INTERVAL 30 DAY)""", (user_id,))
        
        result = cur.fetchone()
        days_with_entries = result[0] or 0
        total_entries = result[1] or 0
        
        if days_with_entries == 0:
            con.close()
            return alerts
        
        logging_frequency = days_with_entries / 30  # ratio of days with entries
        
        # Check last 7 days pattern
        cur.execute("""SELECT COUNT(DISTINCT DATE(date))
                      FROM expenses
                      WHERE user_id = %s AND date >= DATE_SUB(CURDATE(), INTERVAL 7 DAY)""", (user_id,))
        
        recent_days = cur.fetchone()[0] or 0
        
        # Alert 1: If typically logs daily but missed today
        if logging_frequency >= 0.8 and recent_days >= 5:  # User is pretty consistent
            cur.execute("""SELECT COUNT(*) FROM expenses 
                          WHERE user_id = %s AND date = CURDATE()""", (user_id,))
            
            today_entries = cur.fetchone()[0]
            if today_entries == 0:
                alerts.append({
                    'type': 'missing_daily_entry',
                    'message': "You usually log expenses daily. Did you miss today?",
                    'icon': '📝',
                    'priority': 'medium',
                    'suggestion': 'Add today\'s expenses'
                })
        
        # Alert 2: Check if any typical logging days are missed
        cur.execute("""SELECT DAYNAME(date) as day, COUNT(*) as count
                      FROM expenses
                      WHERE user_id = %s AND date >= DATE_SUB(CURDATE(), INTERVAL 60 DAY)
                      GROUP BY DAYNAME(date)
                      HAVING count >= CEILING(60/7 * 0.6)""", (user_id,))
        
        typical_days = [r[0] for r in cur.fetchall()]
        
        if typical_days:
            today_name = datetime.now().strftime('%A')
            if today_name in typical_days:
                cur.execute("""SELECT COUNT(*) FROM expenses
                              WHERE user_id = %s AND DATE(date) = CURDATE()""", (user_id,))
                
                if cur.fetchone()[0] == 0:
                    alerts.append({
                        'type': 'typical_day_no_entry',
                        'message': f"You usually log expenses on {today_name}s. Don't forget!",
                        'icon': '🔔',
                        'priority': 'low',
                        'day': today_name
                    })
        
        # Alert 3: Check for gaps in logging
        cur.execute("""SELECT MAX(date) FROM expenses WHERE user_id = %s""", (user_id,))
        last_entry = cur.fetchone()[0]
        
        if last_entry:
            days_since_last = (datetime.now().date() - last_entry).days
            
            # Get average days between entries
            cur.execute("""SELECT AVG(gap) FROM (
                          SELECT DATEDIFF(
                              LAG(date) OVER (ORDER BY date DESC),
                              date
                          ) as gap
                          FROM expenses
                          WHERE user_id = %s
                          LIMIT 20
                      ) gaps""", (user_id,))
            
            avg_gap = cur.fetchone()[0]
            if avg_gap and days_since_last > avg_gap * 2:
                alerts.append({
                    'type': 'unusual_gap',
                    'message': f"It's been {days_since_last} days since your last entry. Unusual for you!",
                    'icon': '⏱️',
                    'priority': 'medium',
                    'days_since': days_since_last
                })
        
        con.close()
        return alerts
        
    except Exception as e:
        print(f"Error detecting missing entries: {str(e)}")
        return []
