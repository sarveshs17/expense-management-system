from database import get_connection
from utils import health_score

def calculate_health_score(user_id):
    """
    Calculate enhanced financial health score.
    
    Components:
    - Income vs Expense ratio (base score)
    - Spending consistency
    - Savings trend
    - Budget adherence (if set)
    
    Score: 0-100
    - 0-40: Poor
    - 40-70: Moderate
    - 70-100: Good
    """
    try:
        con = get_connection()
        cur = con.cursor()
        
        # Base score from income/expense ratio (utils.health_score)
        cur.execute("SELECT COALESCE(SUM(amount), 0) FROM income WHERE user_id = %s", (user_id,))
        income = float(cur.fetchone()[0])
        
        cur.execute("SELECT COALESCE(SUM(amount), 0) FROM expenses WHERE user_id = %s", (user_id,))
        expenses = float(cur.fetchone()[0])
        
        base_score = health_score(income, expenses)
        
        # Component 1: Consistency (70% weight if available data)
        cur.execute("""SELECT count(*) as expense_count, count(DISTINCT DATE(date)) as days_with_expenses
                      FROM expenses WHERE user_id = %s""", (user_id,))
        
        expense_count, days_with_expenses = cur.fetchone()
        consistent_score = 50  # neutral
        
        if expense_count > 0:
            if expense_count <= 3:
                consistent_score = 30  # Too few entries
            elif expense_count <= 10:
                consistent_score = 50
            elif expense_count <= 30:
                consistent_score = 70
            else:
                consistent_score = 85
        
        # Component 2: Savings trend (last 2 months comparison)
        cur.execute("""SELECT 
                       SUM(CASE WHEN MONTH(date) = MONTH(CURDATE()) THEN amount ELSE 0 END) as current_expenses,
                       SUM(CASE WHEN MONTH(date) = MONTH(DATE_SUB(CURDATE(), INTERVAL 1 MONTH)) THEN amount ELSE 0 END) as prev_expenses
                      FROM expenses WHERE user_id = %s""", (user_id,))
        
        current_exp, prev_exp = cur.fetchone()
        current_exp = float(current_exp or 0)
        prev_exp = float(prev_exp or 0)
        
        trend_score = 50  # neutral
        if prev_exp > 0:
            if current_exp < prev_exp * 0.9:
                trend_score = 85  # Good - decreasing expenses
            elif current_exp > prev_exp * 1.1:
                trend_score = 30  # Poor - increasing expenses
            else:
                trend_score = 60  # Moderate - stable
        
        # Component 3: Budget adherence
        cur.execute("""SELECT monthly_budget FROM settings WHERE user_id = %s""", (user_id,))
        budget = float(cur.fetchone()[0] or 0)
        
        budget_score = 50  # neutral
        if budget > 0:
            cur.execute("""SELECT COALESCE(SUM(amount), 0) FROM expenses
                          WHERE user_id = %s 
                          AND MONTH(date) = MONTH(CURDATE())
                          AND YEAR(date) = YEAR(CURDATE())""", (user_id,))
            
            month_expenses = float(cur.fetchone()[0])
            
            if month_expenses <= budget:
                budget_score = 90   # Excellent - within budget
            elif month_expenses <= budget * 1.1:
                budget_score = 70   # Good - slightly over
            elif month_expenses <= budget * 1.2:
                budget_score = 50   # Moderate - 20% over
            else:
                budget_score = 30   # Poor - significantly over
        
        con.close()
        
        # Weighted average
        # Base score: 40%, Consistency: 20%, Trend: 20%, Budget: 20%
        final_score = (
            base_score * 0.4 +
            consistent_score * 0.2 +
            trend_score * 0.2 +
            budget_score * 0.2
        )
        
        return round(min(100, max(0, final_score)), 2)
        
    except Exception as e:
        print(f"Error calculating health score: {str(e)}")
        return 50  # Default neutral score


def get_health_status(score):
    """Get status and color based on score"""
    if score >= 70:
        return {
            'status': 'Good',
            'color': '#10b981',
            'message': 'Your financial health is good'
        }
    elif score >= 40:
        return {
            'status': 'Moderate',
            'color': '#f59e0b',
            'message': 'Your financial health is moderate. Room for improvement.'
        }
    else:
        return {
            'status': 'Poor',
            'color': '#ef4444',
            'message': 'Your financial health needs attention'
        }
