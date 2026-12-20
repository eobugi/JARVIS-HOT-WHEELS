def compare(before,after):
    if not all(type(x) is int and 0<x<2**40 for x in (before,after)):
        return 'unverified'
    return 'later' if after>before else 'unchanged' if after==before else 'inconsistent'

class Observation:
    def __init__(self,receipt):
        self._receipt=receipt
        self.last=None
    def read(self,**options):
        from .pushover_v127 import receipt_status
        data=receipt_status(self._receipt,diagnostics=True,**options)
        data.pop('receipt',None)
        stamp=data.get('last_delivered_at')
        data['delivery_change']=compare(self.last,stamp)
        if stamp and data['delivery_change']!='inconsistent':
            self.last=stamp
        return dict(data,physical_sound_verified=False)
