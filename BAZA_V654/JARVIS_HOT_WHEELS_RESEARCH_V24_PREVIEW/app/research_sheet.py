"""EBAY70: portable research worksheet; grouping only confirmed exact match keys."""
from .collection_research import queue
import csv,io

def spreadsheet_safe(text):
    text=str(text)
    return "'"+text if text.lstrip().startswith(('=','+','-','@')) or text.startswith(('\t','\r','\n')) else text

def build(catalog,comps,skus,as_of):
    rows=queue(catalog,comps,skus,as_of); b=io.StringIO();w=csv.writer(b,delimiter=';',lineterminator='\r\n')
    w.writerow(['SKU','Model','Liczba sztuk','Identyfikacja','Sprzedaże 90 dni','Brakujące dowody','Aktywne oferty URL','Sprzedane URL','Notatka ręczna'])
    for r in rows:
        w.writerow([spreadsheet_safe(r['sku']),spreadsheet_safe(r['name']),r['quantity'],'potwierdzona' if r['confirmed'] else 'do sprawdzenia',r['sold'] if r['sold'] is not None else '',r['missing'] if r['missing'] is not None else '',r['query']['active'],r['query']['sold'],''])
    return ('\ufeff'+b.getvalue()).encode('utf-8')
