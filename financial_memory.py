from database import get_connection
from datetime import datetime, timedelta
from collections import defaultdict

def analyze_patterns(user_id):
    """
    Analyze user spending patterns:
    - Time-based (which hours/times)
    - Day-based (which days of week)
    - Category frequency
    """
    try:
        con = get_connection()
        cur = con.cursor()
        
        # Get all expenses for analysis
        cur.execute("""SELECT amount, category, date FROM expenses 
                      WHERE user_id = %s ORDER BY date""", (user_id,))
        expenses = cur.fetchall()
        con.close()
        
        if not expenses:
            return None
        
        patterns = {
            'by_category': defaultdict(lambda: {'count': 0, 'total': 0, 'avg': 0}),
            'by_day_of_week': defaultdict(lambda: {'count': 0, 'total': 0}),
            'by_hour': defaultdict(lambda: {'count': 0, 'total': 0}),
            'frequent_categories': [],
            'avg_daily_spend': 0,
            'total_spend': 0
        }
        
        day_names = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
        total_spend = 0
        total_days = set()
        
        for amount, category, date_str in expenses:
            amount = float(amount)
            
            # Category patterns
            patterns['by_category'][category]['count'] += 1
            patterns['by_category'][category]['total'] += amount
            
            # Day of week patterns
            date_obj = datetime.strptime(date_str, '%Y-%m-%d')
            day_name = day_names[date_obj.weekday()]
            patterns['by_day_of_week'][day_name]['count'] += 1
            patterns['by_day_of_week'][day_name]['total'] += amount
            
            total_spend += amount
            total_days.add(date_str)
        
        # Calculate averages
        for category in patterns['by_category']:
            total = patterns['by_category'][category]['total']
            count = patterns['by_category'][category]['count']
            patterns['by_category'][category]['avg'] = total / count if count > 0 else 0
        
        patterns['avg_daily_spend'] = total_spend / len(total_days) if total_days else 0
        patterns['total_spend'] = total_spend
        patterns['frequent_categories'] = sorted(
            patterns['by_category'].items(),
            key=lambda x: x[1]['count'],
            reverse=True
        )[:3]
        
        return patterns
        
    except Exception as e:
        print(f"Error analyzing patterns: {str(e)}")
        return None


def get_notifications(user_id):
    """
    Generate notifications based on spending patterns.
    Returns list of notification objects.
    """
    try:
        patterns = analyze_patterns(user_id)
        if not patterns:
            return []
        
        notifications = []
        
        # Pattern 1: Category frequency notification
        if patterns['frequent_categories']:
            top_category = patterns['frequent_categories'][0][0]
            top_count = patterns['frequent_categories'][0][1]['count']
            if top_count > 5:
                notifications.append({
                    'type': 'pattern',
                    'title': f'Frequent Spender Pattern',
                    'message': f'You usually spend on {top_category.lower()} frequently. This is your top spending category.',
                    'icon': '📊',
                    'priority': 'medium'
                })
        
        # Pattern 2: Time-based reminder
        con = get_connection()
        cur = con.cursor()
        
        # Check last 7 days spending by time
        cur.execute("""SELECT category, COUNT(*) as count 
                      FROM expenses 
                      WHERE user_id = %s AND date >= DATE_SUB(NOW(), INTERVAL 7 DAY)
                      GROUP BY category
                      ORDER BY count DESC""", (user_id,))
        
        recent_patterns = cur.fetchall()
        if recent_patterns:
            top_recent = recent_patterns[0]
            if top_recent[1] >= 3:
                notifications.append({
                    'type': 'memory',
                    'title': f'You usually spend on {top_recent[0]} around this time',
                    'message': f'Based on your spending history, {top_recent[0].lower()} expenses are common for you.',
                    'icon': '💭',
                    'priority': 'low'
                })
        
        # Pattern 3: No expenses today reminder
        cur.execute("""SELECT COUNT(*) FROM expenses 
                      WHERE user_id = %s AND date = CURDATE()""", (user_id,))
        
        today_count = cur.fetchone()[0]
        if today_count == 0:
            notifications.append({
                'type': 'reminder',
                'title': "You haven't logged any expenses today",
                'message': 'Keep track of your spending by logging your expenses.',
                'icon': '📝',
                'priority': 'low'
            })
        
        con.close()
        
        return notifications
        
    except Exception as e:
        print(f"Error getting notifications: {str(e)}")
        return []
