"""Isolated fictional collection for hands-on acceptance. No real data or external requests."""
import base64
from pathlib import Path
from .intake import add_car
from .batch import prepare

PNG=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=')

def seed(root):
    from .ui import Data
    root=Path(root)
    if any(root.iterdir()):raise ValueError('Tryb próbny wymaga pustego katalogu')
    d=Data(root/'catalog.sqlite3',root/'photos',trial=True)
    try:
        for i in range(1,5):
            values=dict(sku=f'TEST-{i:02}',name=f'FIKCYJNY model {i}',casting='Fikcyjny casting',manufacturer='Hot Wheels',series='Test',year='2025',product_code='TEST',variant='TEST',color='red',package_condition='sealed',car_condition='new',source='Dane syntetyczne, nie oferta eBay')
            add_car(d.catalog,d.photos,values,[PNG] if i!=4 else [],i!=4)
        d.stock.receive('TEST-LOT','Fikcyjny zakup','2026-01-01','10','2','0',[f'TEST-{i:02}' for i in range(1,5)])
        d.locations.assign(['TEST-01','TEST-02','TEST-03'],'TEST-A1',True)
        prepare(d.stock,[dict(sku='TEST-02',price='8',price_source='Fikcyjna cena testowa',condition_note_de='Fiktiver Testzustand',reviewed=True),dict(sku='TEST-03',price='8',price_source='Fikcyjna cena testowa',condition_note_de='Fiktiver Testzustand',reviewed=True)])
        d.stock.record_listed('TEST-03','TEST-LISTING','2026-01-02','RECORD_EXISTING_LISTING')
        d.monitor.sale('TEST-LINE','TEST-03','2026-01-03','Fikcyjna transakcja','8','0','1','0','0.50','0','RECORD_ACTUAL_SALE')
    finally:d.close()
