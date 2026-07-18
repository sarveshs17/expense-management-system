from database import get_connection
from datetime import datetime, timedelta

def generate_nudges(user_id):
    """
    Generate smart behavioral nudges based on spending patterns.
    
    Detects:
    - Repeated spending
    - Frequent small purchases
    - Projected category spend
    """
    try:
        con = get_connection()
        cur = con.cursor()
        nudges = []
        
        # Nudge 1: Repeated category spending this week
        cur.execute("""SELECT category, COUNT(*) as count, SUM(amount) as total
                      FROM expenses
                      WHERE user_id = %s AND date >= DATE_SUB(CURDATE(), INTERVAL 7 DAY)
                      GROUP BY category
                      ORDER BY count DESC""", (user_id,))
        
        week_data = cur.fetchall()
        for category, count, total in week_data:
            if count >= 6:
                nudges.append({
                    'type': 'repeated_spending',
                    'category': category,
                    'message': f"This is your {count}th {category.lower()} expense this week",
                    'icon': '🔄',
                    'priority': 'high',
                    'total': float(total)
                })
            elif count >= 3:
                nudges.append({
                    'type': 'frequent_spending',
                    'category': category,
                    'message': f"You've spent {count} times on {category.lower()} this week (₹{float(total):.2f})",
                    'icon': '📈',
                    'priority': 'medium',
                    'total': float(total)
                })
        
        # Nudge 2: Small purchases adding up
        cur.execute("""SELECT COUNT(*) as count, SUM(amount) as total
                      FROM expenses
                      WHERE user_id = %s 
                      AND amount < 50 
                      AND date >= DATE_SUB(CURDATE(), INTERVAL 30 DAY)""", (user_id,))
        
        small_purchases = cur.fetchone()
        if small_purchases and small_purchases[0] > 5:
            total_small = float(small_purchases[1] or 0)
            nudges.append({
                'type': 'small_purchases',
                'message': f"Small expenses are adding up to ₹{total_small:.2f} this month",
                'icon': '💸',
                'priority': 'medium',
                'count': small_purchases[0],
                'total': total_small
            })
        
        # Nudge 3: Projected spend for current month
        cur.execute("""SELECT COALESCE(SUM(amount), 0) as total
                      FROM expenses
                      WHERE user_id = %s 
                      AND MONTH(date) = MONTH(CURDATE())
                      AND YEAR(date) = YEAR(CURDATE())""", (user_id,))
        
        current_month_spend = float(cur.fetchone()[0])
        
        # Get average monthly spend
        cur.execute("""SELECT AVG(monthly_total) as avg_monthly
                      FROM (
                          SELECT SUM(amount) as monthly_total
                          FROM expenses
                          WHERE user_id = %s
                          GROUP BY YEAR(date), MONTH(date)
                      ) as monthly_totals""", (user_id,))
        
        avg_monthly = float(cur.fetchone()[0] or 0)
        
        if avg_monthly > 0:
            if current_month_spend > avg_monthly * 1.2:
                nudges.append({
                    'type': 'excessive_spending',
                    'message': f"You are on track to spend ₹{current_month_spend:.2f} this month (20% above average)",
                    'icon': '⚠️',
                    'priority': 'high'
                })
            elif current_month_spend < avg_monthly * 0.8:
                nudges.append({
                    'type': 'low_spending',
                    'message': f"You are on track to spend ₹{current_month_spend:.2f} this month (below average)",
                    'icon': '💚',
                    'priority': 'low'
                })
            else:
                nudges.append({
                    'type': 'on_track',
                    'message': f"You are on track with ₹{current_month_spend:.2f} spent this month",
                    'icon': '✅',
                    'priority': 'low'
                })
        
        # Nudge 4: Category growth comparison
        cur.execute("""SELECT category, 
                       SUM(CASE WHEN MONTH(date) = MONTH(CURDATE()) THEN amount ELSE 0 END) as current_month,
                       SUM(CASE WHEN MONTH(date) = MONTH(DATE_SUB(CURDATE(), INTERVAL 1 MONTH)) THEN amount ELSE 0 END) as prev_month
                      FROM expenses
                      WHERE user_id = %s 
                      AND YEAR(date) IN (YEAR(CURDATE()), YEAR(DATE_SUB(CURDATE(), INTERVAL 1 MONTH)))
                      GROUP BY category""", (user_id,))
        
        category_comps = cur.fetchall()
        for category, curr, prev in category_comps:
            curr = float(curr or 0)
            prev = float(prev or 0)
            
            if prev > 0:
                change_percent = ((curr - prev) / prev) * 100
                
                if change_percent > 20:
                    nudges.append({
                        'type': 'category_growth',
                        'category': category,
                        'message': f"{category} expenses increased by {change_percent:.1f}% compared to last month",
                        'icon': '📊',
                        'priority': 'medium',
                        'change_percent': round(change_percent, 2)
                    })
        
        con.close()
        
        # Sort by priority
        priority_order = {'high': 0, 'medium': 1, 'low': 2}
        nudges.sort(key=lambda x: priority_order.get(x.get('priority', 'low'), 3))
        
        return nudges
        
    except Exception as e:
        print(f"Error generating nudges: {str(e)}")
        return []
