"""EBAY58: single evidence form uses the same strict screening and approval pipeline as CSV."""
import csv,io
from . import market_match as m

def packet(values):
    if set(values)!=set(m.HEADER):raise ValueError('Niepełny dowód')
    stream=io.StringIO(newline='');w=csv.DictWriter(stream,fieldnames=m.HEADER,delimiter=';');w.writeheader();w.writerow(values);return stream.getvalue()

def preview(catalog,values,as_of):return m.batch_preview(catalog,packet(values),as_of)[0]
