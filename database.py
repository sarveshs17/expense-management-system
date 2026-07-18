import mysql.connector
from mysql.connector import Error

def get_connection():
    """
    Create and return a MySQL database connection.
    Raises appropriate exceptions if connection fails.
    """
    try:
        connection = mysql.connector.connect(
            host="localhost",
            user="root",
            password="sarvesh",
            database="expense_db",
            autocommit=False,
            raise_on_warnings=False
        )
        return connection
    except Error as e:
        if e.errno == 2003:
            raise Exception("Database connection failed: MySQL server is not running")
        elif e.errno == 1045:
            raise Exception("Database connection failed: Invalid username or password")
        elif e.errno == 1049:
            raise Exception("Database connection failed: Database 'expense_db' does not exist")
        else:
            raise Exception(f"Database connection error: {str(e)}")
    except Exception as e:
        raise Exception(f"Unexpected error connecting to database: {str(e)}")