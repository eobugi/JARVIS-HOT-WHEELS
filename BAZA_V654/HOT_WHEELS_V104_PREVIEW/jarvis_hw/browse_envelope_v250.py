"""Conservative page envelope checks, shared by existing Browse parser."""
def validate_page(data):
    if not isinstance(data,dict) or 'errors' in data:raise ValueError('Invalid Browse response')
    total=data.get('total')
    if 'total' in data and (type(total) is not int or total<0):raise ValueError('Invalid total')
    if 'itemSummaries' not in data and total!=0:raise ValueError('Unconfirmed empty response')
    items=data.get('itemSummaries',[])
    if not isinstance(items,list) or len(items)>200:raise ValueError('Response limit')
    if 'next' in data and (not isinstance(data['next'],str) or not data['next'].strip()):raise ValueError('Invalid next page')
    if total==0 and (items or 'next' in data):raise ValueError('Contradictory empty response')
    if total is not None and total<len(items):raise ValueError('Contradictory total')
    # total may be approximate; no inference that missing listings ended or sold.
    return items
