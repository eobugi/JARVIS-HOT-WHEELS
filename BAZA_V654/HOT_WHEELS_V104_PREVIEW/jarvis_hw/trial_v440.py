"""Called inside the existing ledger transaction, after a bound receipt check."""
from .receipt_audit_v436 import compare

def record(db,reply,state):
    if state not in ('pending','acknowledged','expired'):return 'unverified'
    stamp=reply.get('last_delivered_at')
    if type(stamp)!=int or not 0<stamp<2**40:return 'unverified'
    if 'delivery_time' not in [r[1] for r in db.execute('pragma table_info(trials)')]:
        db.execute('ALTER TABLE trials ADD COLUMN delivery_time INTEGER')
    old=db.execute("SELECT delivery_time FROM trials WHERE priority='urgent'").fetchone()[0]
    change=compare(old,stamp)
    if change!='inconsistent':
        db.execute("UPDATE trials SET delivery_time=? WHERE priority='urgent'",(stamp,))
    return change
