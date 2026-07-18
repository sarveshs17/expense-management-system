import hashlib
from datetime import datetime

def hash_password(p):
    return hashlib.sha256(p.encode()).hexdigest()

def valid_date(d):
    try:
        datetime.strptime(d,"%Y-%m-%d")
        return True
    except:
        return False

def health_score(income,expense):
    if income==0:
        return 0
    r=(income-expense)/income
    return round(max(0,min(100,r*100)),2)

def percent(part,total):
    if total==0:
        return 0
    return round((part/total)*100,2)