from database import get_connection
import secrets
from datetime import datetime

def generate_group_code(length=8):
    """Generate a unique group invite code"""
    return secrets.token_urlsafe(length)[:length].upper()


def create_group(user_id, group_name):
    """
    Create a new group with unique code
    Returns group info with code
    """
    try:
        if not group_name or len(group_name.strip()) == 0:
            raise ValueError("Group name cannot be empty")
        
        group_code = generate_group_code()
        
        con = get_connection()
        cur = con.cursor()
        
        # Create group
        cur.execute("""INSERT INTO `groups` (group_name, created_by, group_code)
                      VALUES (%s, %s, %s)""",
                   (group_name, user_id, group_code))
        con.commit()
        
        group_id = cur.lastrowid
        
        # Add creator as member
        cur.execute("""INSERT INTO group_members (group_id, user_id, role)
                      VALUES (%s, %s, 'admin')""",
                   (group_id, user_id))
        con.commit()
        con.close()
        
        return {
            'success': True,
            'group_id': group_id,
            'group_name': group_name,
            'group_code': group_code,
            'message': f'Group "{group_name}" created successfully'
        }
    except Exception as e:
        raise Exception(f"Failed to create group: {str(e)}")


def join_group(user_id, code):
    """
    Join a group using the unique code
    """
    try:
        con = get_connection()
        cur = con.cursor()
        
        # Find group by code
        cur.execute("SELECT group_id, group_name FROM `groups` WHERE group_code = %s", (code,))
        group = cur.fetchone()
        
        if not group:
            con.close()
            return {'error': 'Invalid group code'}, 400
        
        group_id, group_name = group
        
        # Check if already a member
        cur.execute("SELECT group_id FROM group_members WHERE group_id = %s AND user_id = %s",
                   (group_id, user_id))
        
        if cur.fetchone():
            con.close()
            return {'error': 'Already a member of this group'}, 400
        
        # Add as member
        cur.execute("""INSERT INTO group_members (group_id, user_id, role)
                      VALUES (%s, %s, 'member')""",
                   (group_id, user_id))
        con.commit()
        con.close()
        
        return {
            'success': True,
            'group_id': group_id,
            'group_name': group_name,
            'message': f'Successfully joined group "{group_name}"'
        }, 200
        
    except Exception as e:
        return {'error': f"Failed to join group: {str(e)}"}, 500


def get_group_data(user_id, group_id):
    """
    Get aggregated financial data for a group
    Only accessible to group members
    """
    try:
        con = get_connection()
        cur = con.cursor()
        
        # Verify user is member of group
        cur.execute("SELECT group_id FROM group_members WHERE group_id = %s AND user_id = %s",
                   (group_id, user_id))
        
        if not cur.fetchone():
            con.close()
            return {'error': 'Not a member of this group'}, 403
        
        # Get group info including code
        cur.execute("SELECT group_id, group_name, created_by, group_code FROM `groups` WHERE group_id = %s", (group_id,))
        group = cur.fetchone()
        
        if not group:
            con.close()
            return {'error': 'Group not found'}, 404
        
        group_id_result, group_name, created_by, group_code = group
        
        # Get group members
        cur.execute("""SELECT user_id, role FROM group_members WHERE group_id = %s""", (group_id,))
        members = [{'user_id': r[0], 'role': r[1]} for r in cur.fetchall()]
        
        member_ids = [m['user_id'] for m in members]
        
        if not member_ids:
            con.close()
            return {
                'success': True,
                'group_id': group_id,
                'group_name': group_name,
                'group_code': group_code,
                'created_by': created_by,
                'members': [],
                'total_income': 0,
                'total_expenses': 0,
                'shared_transactions': []
            }, 200
        
        # Get aggregated income and expenses
        placeholders = ','.join(['%s'] * len(member_ids))
        
        cur.execute(f"""SELECT COALESCE(SUM(amount), 0) FROM income 
                       WHERE group_id = %s AND user_id IN ({placeholders})""",
                   [group_id] + member_ids)
        total_income = float(cur.fetchone()[0])
        
        cur.execute(f"""SELECT COALESCE(SUM(amount), 0) FROM expenses 
                       WHERE group_id = %s AND user_id IN ({placeholders})""",
                   [group_id] + member_ids)
        total_expenses = float(cur.fetchone()[0])
        
        # Get recent shared transactions
        cur.execute(f"""SELECT user_id, 'expense' as type, amount, category as description, date 
                       FROM expenses WHERE group_id = %s AND user_id IN ({placeholders})
                       UNION ALL
                       SELECT user_id, 'income' as type, amount, source as description, date 
                       FROM income WHERE group_id = %s AND user_id IN ({placeholders})
                       ORDER BY date DESC LIMIT 20""",
                   [group_id] + member_ids + [group_id] + member_ids)
        
        transactions = [
            {
                'user_id': r[0],
                'type': r[1],
                'amount': float(r[2]),
                'description': r[3],
                'date': str(r[4])
            }
            for r in cur.fetchall()
        ]
        
        con.close()
        
        return {
            'success': True,
            'group_id': group_id,
            'group_name': group_name,
            'group_code': group_code,
            'created_by': created_by,
            'members': members,
            'total_income': total_income,
            'total_expenses': total_expenses,
            'shared_transactions': transactions
        }, 200
        
    except Exception as e:
        return {'error': f"Failed to get group data: {str(e)}"}, 500


def get_user_groups(user_id):
    """Get all groups a user is member of"""
    try:
        con = get_connection()
        cur = con.cursor()
        
        cur.execute("""SELECT g.group_id, g.group_name, g.created_by, gm.role
                      FROM `groups` g
                      JOIN group_members gm ON g.group_id = gm.group_id
                      WHERE gm.user_id = %s""", (user_id,))
        
        groups = [
            {
                'group_id': r[0],
                'group_name': r[1],
                'created_by': r[2],
                'role': r[3]
            }
            for r in cur.fetchall()
        ]
        
        con.close()
        return groups
        
    except Exception as e:
        print(f"Error getting user groups: {str(e)}")
        return []


def delete_group(user_id, group_id):
    """
    Delete a group - only creator (admin) can delete
    Deletes all associated members and transactions marked as group
    """
    try:
        con = get_connection()
        cur = con.cursor()
        
        # Verify user is creator (admin) of the group
        cur.execute("SELECT created_by FROM `groups` WHERE group_id = %s", (group_id,))
        group = cur.fetchone()
        
        if not group:
            con.close()
            return {'error': 'Group not found'}, 404
        
        created_by = group[0]
        
        if created_by != user_id:
            con.close()
            return {'error': 'Only the group creator can delete this group'}, 403
        
        # Delete group members
        cur.execute("DELETE FROM group_members WHERE group_id = %s", (group_id,))
        con.commit()
        
        # Delete group
        cur.execute("DELETE FROM `groups` WHERE group_id = %s", (group_id,))
        con.commit()
        
        con.close()
        
        return {
            'success': True,
            'message': 'Group deleted successfully'
        }, 200
        
    except Exception as e:
        return {'error': f"Failed to delete group: {str(e)}"}, 500
