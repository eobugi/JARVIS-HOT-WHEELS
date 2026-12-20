"""Event-date monthly management reports with reconciliation to V24 lifetime result."""
from datetime import date
from calendar import monthrange
from app.period_report import report
from app.search import iso
from decimal import Decimal

def monthly(db,as_of,total):
    end=iso(as_of);first=db.execute('SELECT MIN(purchased_on) FROM purchases').fetchone()[0]
    if first is None:raise ValueError('Missing purchase date')
    start=iso(first)
    if end<start:raise ValueError('Report predates purchase')
    if (end.year-start.year)*12+end.month-start.month>=1200:raise ValueError('Monthly range exceeds 100 years')
    y,m=start.year,start.month;rows=[]
    while (y,m)<=(end.year,end.month):
        lo=max(start,date(y,m,1));hi=min(end,date(y,m,monthrange(y,m)[1]))
        row=report(db,lo.isoformat(),hi.isoformat());row['month']=f'{y:04d}-{m:02d}';row['partial_month']=lo.day!=1 or hi.day!=monthrange(y,m)[1];rows.append(row)
        y,m=(y+1,1) if m==12 else (y,m+1)
    if sum(Decimal(r['result_eur']) for r in rows)!=Decimal(total):raise ValueError('Monthly reports do not reconcile')
    return rows
