"""Local-only Polish browser UI. No external API or automatic publication."""
from http.server import HTTPServer,BaseHTTPRequestHandler
from urllib.parse import urlsplit,parse_qs,urlencode
from html import escape
from email.parser import BytesParser
from email.policy import default
from pathlib import Path
from datetime import date
import argparse,json,secrets,sqlite3,webbrowser,os,re,csv,io
from dataclasses import asdict
from .catalog import Catalog
from .stock import Stock
from .comps import Comparisons,Comp
from .monitor import Monitor
from .corrections import Corrections
from .intake import add_car,review_car,attach_photos
from .batch import prepare,review_bytes
from .search import collection_links,ebay_url,Lot
from .profit import Costs,evaluate
from .panel import assess
from . import mass_intake,price_import,audit,candidates,photo_batch,review_queue,partial_profit,browse_preview
from .opportunities import Opportunities
from .locations import Locations
from . import gui_backup, runtime, research_queue, print_labels, period_report
from .dispatch import Dispatch
from . import lot_results, ledger_export, stocktake, research_workbench as workbench
from . import market_match, vision_local, sold_review90, research_desk, variant_reference, photo_compare, quick_evidence, collection_research, offer_pricing
from . import market_union,lot_screen,paired_import,photo_export,approved_prices
from . import browser_capture,watch_diff,purchase_ceiling,pair_review,research_sheet,capture_approval,collection_finder,source_status,listing_clip

E=lambda x:escape(str(x),quote=True)
TODAY=lambda:date.today().isoformat()
FIELDS={'sku':'SKU (puste = automatyczne)','name':'Nazwa robocza','casting':'Casting / model','manufacturer':'Marka','series':'Seria','year':'Rok','product_code':'Numer produktu','variant':'Wariant','color':'Kolor','package_condition':'Stan opakowania','car_condition':'Stan auta','source':'Źródło / dowód'}
NAV={'/':'Pulpit','/search':'Okazje','/catalog':'Katalog i zdjęcia','/stock':'Kolekcje i magazyn','/prices':'Ceny i wycena','/drafts':'Szkice DE','/sales':'Sprzedaż i korekty','/quality':'Kontrola danych','/queue':'Kolejka identyfikacji','/browse-preview':'Rynek API (test)','/locations':'Półki i pudełka','/research':'Badanie cen','/labels':'Etykiety','/dispatch':'Wysyłki','/period':'Rozliczenia','/lots-result':'Wyniki kolekcji','/stocktake':'Inwentaryzacja'}
NAV['/workbench']='Analiza kolekcji'
NAV['/market-research']='Wyszukiwarka wariantów'
NAV['/collection-research']='Pracownia cen i zdjęć'
NAV['/market-batch']='Pracownia zbiorcza'
NAV['/buying-desk']='Zakup kolekcji i badanie rynku'
NAV['/finder']='Szukaj kolekcji'
NAV['/lot-preview']='Kolekcja przed zakupem'
STATES={'stock':'W magazynie','draft':'Szkic','listed':'Wystawiony','sold':'Sprzedany'}
CSS='''*{box-sizing:border-box}body{margin:0;background:#f2f5f8;color:#182538;font:16px -apple-system,BlinkMacSystemFont,Arial,sans-serif}header{background:#15263a;color:white;padding:20px max(4%,calc((100% - 1180px)/2));}header b{font-size:24px}header small{display:block;color:#b8c8d8;margin-top:8px}nav{background:#213b53;display:flex;flex-wrap:wrap;gap:4px;padding:8px 4%}nav a{color:white;padding:9px 13px;text-decoration:none;border-radius:6px}nav a:hover,nav a.active{background:#40617f}main{max-width:1180px;margin:24px auto;padding:0 20px}section{background:white;border:1px solid #dce4ec;border-radius:12px;padding:20px;margin:15px 0;overflow:auto}h1{font-size:28px}h2{font-size:20px;margin-top:0}p{line-height:1.55}form{margin:0}label{display:block;font-weight:600;margin:8px 0}input:not([type=checkbox]),select,textarea{width:100%;display:block;padding:9px;border:1px solid #aebdca;border-radius:6px;margin-top:5px;font:inherit;background:white}input[type=checkbox]{margin-right:8px}button{background:#174d76;color:white;border:0;border-radius:7px;padding:11px 16px;font-weight:650;margin-top:12px;cursor:pointer}button:hover{background:#286d9c}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:10px 18px}.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px}.metric{border:1px solid #dce4ec;border-radius:10px;padding:16px;background:white}.metric b{display:block;font-size:26px;margin-top:8px}.hint{color:#52657a;font-size:14px}.msg{padding:14px;background:#e7f2eb;border:1px solid #accdb6;border-radius:8px}.error{background:#fff0eb;border-color:#dbb1a3}a{color:#17547f}table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;padding:9px;border-bottom:1px solid #e1e7ed;vertical-align:top}th{background:#f1f5f8}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px}img.thumb{max-width:120px;max-height:100px;border-radius:5px}details{margin:10px 0}summary{cursor:pointer;font-weight:600}.draft{border:1px solid #dce4ec;padding:12px;margin:8px 0;border-radius:8px}.danger{color:#8e382c}footer{color:#5d7186;font-size:13px;margin:30px 0}@media(max-width:600px){main{padding:0 10px}section{padding:12px}nav a{padding:7px}h1{font-size:23px}}'''
CSS+=' .labelsheet{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:8px}.stocklabel{padding:9px;border:1px solid #444;overflow-wrap:anywhere;break-inside:avoid}.stocklabel strong{font-size:20px}@media print{body:has(.labelsheet) header,body:has(.labelsheet) nav,body:has(.labelsheet) footer,body:has(.labelsheet) form,body:has(.labelsheet) h1,body:has(.labelsheet) .msg,body:has(.labelsheet) section:not(:has(.labelsheet)){display:none}body:has(.labelsheet) main{margin:0;padding:0}body:has(.labelsheet) section{border:0;padding:0}body:has(.labelsheet) .labelsheet{grid-template-columns:repeat(3,1fr)}}'
def inp(name,label,value='',typ='text',required=False):
    return f'<label>{E(label)}<input name="{E(name)}" type="{E(typ)}" value="{E(value)}" {"required" if required else ""}></label>'
def select(name,label,options,chosen=''):
    return f'<label>{E(label)}<select name="{E(name)}">'+''.join(f'<option value="{E(v)}" {"selected" if v==chosen else ""}>{E(t)}</option>' for v,t in options)+'</select></label>'
def check(name,label,value='yes'): return f'<label><input type="checkbox" name="{E(name)}" value="{E(value)}">{E(label)}</label>'
def area(name,label,value=''): return f'<label>{E(label)}<textarea name="{E(name)}" rows="3">{E(value)}</textarea></label>'
def grid(s): return '<div class="grid">'+s+'</div>'
def section(title,s): return f'<section><h2>{E(title)}</h2>{s}</section>'
def table(headers,rows): return '<table><thead><tr>'+''.join(f'<th>{E(x)}</th>' for x in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join(f'<td>{x}</td>' for x in row)+'</tr>' for row in rows)+'</tbody></table>'
def link(url,text): return f'<a href="{E(url)}" target="_blank" rel="noopener noreferrer">{E(text)}</a>'
def pretty(obj): return '<pre>'+E(json.dumps(obj,ensure_ascii=False,indent=2,default=str))+'</pre>'
def money_fields(names): return grid(''.join(inp(k,l,'0',required=True) for k,l in names))
COST_FIELDS=[('other','Inne koszty EUR'),('fee_percent','Prowizja % (własna stawka)'),('fee_fixed_per_order','Opłata stała EUR'),('packing_per_order','Pakowanie EUR/szt.'),('outbound_per_order','Wysyłka EUR/szt.'),('target_profit','Cel zysku EUR')]
def cost_form():
    # Explicit manual inputs, no presumed current eBay fee.
    return grid(''.join(inp(k,l,'' if k=='fee_percent' else '0',required=True) for k,l in COST_FIELDS))
def car_fields(c=None,include_sku=True):
    vals=asdict(c) if c else {'manufacturer':'Hot Wheels'}
    out=''
    for k,l in FIELDS.items():
        if k=='sku' and not include_sku: continue
        v=vals.get(k,'')
        if k=='package_condition': out+=select(k,l,[('','Nieznany'),('sealed','Zamknięte'),('opened','Otwarte'),('loose','Bez opakowania'),('damaged','Uszkodzone')],v)
        elif k=='car_condition': out+=select(k,l,[('','Nieznany'),('new','Nowy'),('used','Używany'),('damaged','Uszkodzony')],v)
        else: out+=inp(k,l,v,required=k in ('name','source'))
    return grid(out)
class Data:
    def __init__(self,db,photos,trial=False):
        self.catalog=Catalog(db);self.stock=Stock(self.catalog);self.comps=Comparisons(self.catalog);self.monitor=Monitor(self.stock);self.corrections=Corrections(self.stock);self.photos=Path(photos).resolve();self.opportunities=Opportunities(self.catalog);self.locations=Locations(self.stock);self.dispatch=Dispatch(self.stock);self.root=Path(db).resolve().parent;self.trial=trial
    def close(self): self.catalog.close()
class UI:
    def __init__(self,data,token): self.d=data;self.token=token
    def form(self,action,body,button='Zapisz lokalnie',upload=False):
        enctype='enctype="multipart/form-data"' if upload else ''
        return f'<form method="post" action="/{action}" {enctype}><input type="hidden" name="csrf" value="{E(self.token)}">{body}<button>{E(button)}</button></form>'
    def choices(self,states=None):
        units={x['sku']:x for x in self.d.stock.all()}; return [(c.sku,c.sku+' | '+c.name) for c in self.d.catalog.all() if states is None or c.sku in units and units[c.sku]['status'] in states]
    def sku(self,states=None): return select('sku','Samochodzik',[('', 'Wybierz')]+self.choices(states))
    def photos(self,c):
        result=[]
        for p in c.photos:
            path=Path(p)
            if path.parent==self.d.photos and re.fullmatch(r'[a-f0-9]{64}\.(jpg|png|webp)',path.name): result.append(f'<img class="thumb" src="/photo/{E(path.name)}" alt="Zdjęcie samochodu">')
        return ''.join(result) or E(f'{len(c.photos)} odwołań do zdjęć')
    def lot_edit(self,lot,session_hidden=''):
        from . import unowned_lot as u
        u.validate(lot)
        body=f'<textarea name="lot" hidden>{E(u.encode(lot).decode())}</textarea>'
        labels=dict(casting='Model',series='Seria',year='Rok',code='Kod Mattel',variant='Wariant / numer serii',color='Kolor',evidence='Dowód lub powód wykluczenia')
        options=[('', 'Brak')]+[(r['id'],str(i)+'. '+(r['casting'] or r['ocr_model'] or 'Bez nazwy')) for i,r in enumerate(lot['rows'],1)]
        for i,r in enumerate(lot['rows'],1):
            prefix=f'r{i}_'
            body+=section(f'{i}. {r["ocr_model"] or "Brak odczytu"} | {r["id"].split(":")[1]}', '<p>Kandydaci OCR: '+E(r['candidate_codes'] or 'brak')+'</p>'+grid(select(prefix+'status','Rozstrzygnięcie',[('unresolved','Jeszcze nie wiem'),('distinct','Odrębna sztuka, sprawdzony wariant i stan'),('duplicate','Powtórne ujęcie tej samej sztuki'),('not_car','Nie jest samochodzikiem')],r['status'])+select(prefix+'duplicate_of','Jeśli powtórne ujęcie, wskaż sztukę',options,r['duplicate_of'])+''.join(inp(prefix+k,label,r[k]) for k,label in labels.items())+select(prefix+'package','Opakowanie',[('','Nieznane'),('sealed','Zamknięte'),('opened','Otwarte'),('loose','Bez opakowania'),('damaged','Uszkodzone')],r['package'])+select(prefix+'condition','Auto',[('','Nieznane'),('new','Nowe'),('used','Używane'),('damaged','Uszkodzone')],r['condition'])))
        return section('Sprawdź fizyczne pozycje','<p>OCR jest tylko kandydatem. Nie zgaduj brakujących pól. Jeżeli nie masz pewności co do sztuki, wariantu lub stanu, pozostaw nierozstrzygnięte.</p>'+self.form('session-correct' if session_hidden else 'lot-queue',session_hidden+body+check('confirmed','Sprawdziłem wpisane rozstrzygnięcia i dowody'),'Zastosuj korektę sesji' if session_hidden else 'Przygotuj kolejkę cen'))
    def lot_work(self,lot):
        from . import unowned_lot as u
        tasks=u.queue(lot,True);hidden=f'<textarea name="lot" hidden>{E(u.encode(lot).decode())}</textarea>'
        rows=lot['rows'];unknown=sum(r['status']=='unresolved' for r in rows)
        body=f'<p>Odrębne sztuki z ręcznie sprawdzonym wariantem: {sum(t["quantity"] for t in tasks)}. Nierozstrzygnięte wycinki: {unknown}. Zadania cenowe: {len(tasks)}.</p>'
        body+=table(['Model','Kod / wariant','Stan','Liczba','Fraza','Publiczne oferty'],[[E(t['model']),E(t['code']+' / '+t['variant']),E(t['condition']),E(t['quantity']),E(t['query']),link(t['active'],'Aktywne')+' · '+link(t['sold'],'Sprzedane')] for t in tasks])
        body+=self.form('lot-save',hidden,'Pobierz arkusz JSON')+self.form('lot-edit',hidden,'Wróć do korekty')
        if tasks:body+=self.form('session-start',hidden,'Rozpocznij sesję badań V8')
        if tasks:
            body+=section('Zbierz jeden raport na dokładny wariant','<p>'+link('https://www.ebay.de/sh/research','Otwórz Produktrecherche')+'. Skopiuj frazę, wyszukaj ręcznie i wklej stronę sprzedanych. Filtry kupujący i sprzedawca: Deutschland. Brak automatycznego połączenia.</p>'+self.form('lot-research',hidden+select('sku','Zadanie',[('','Wybierz')]+[(t['sku'],t['code']+' | '+t['model']+' | '+t['condition']+' | '+t['variant']+' | '+t['color']) for t in tasks])+area('research_text','Cała skopiowana strona'),'Sprawdź wiersze'))
        body+=section('Prognoza zakupu','<p>Wgraj raporty z tej zakładki. Brak raportu lub nierozstrzygnięty wycinek nie otrzymuje ceny. Założenie: jedna sztuka na zamówienie, własne koszty, bez podatków.</p>'+self.form('lot-estimate',hidden+'<label>Raporty JSON (opcjonalne)<input name="photo" type="file" multiple accept=".json"></label>'+inp('as_of','Data odniesienia',TODAY(),'date',True)+grid(inp('purchase','Cena zakupu EUR',required=True)+inp('inbound','Transport kolekcji EUR','0',required=True)+inp('days','Horyzont dni','90',required=True)+inp('sell_percent','Sprzedaż wycenionych sztuk %','100',required=True)+inp('discount_percent','Obniżka cen %','0',required=True))+cost_form()+check('confirmed','Rozumiem, że to częściowy scenariusz oparty na ręcznie sprawdzonych agregatach'),'Oblicz scenariusz',True))
        return section('Kolejka badań cenowych',body)
    def session_work(self,s,as_of):
        from . import research_session as rs
        r=rs.overview(s,as_of);v=r['coverage'];hidden='<textarea name="session" hidden>'+E(rs.export(s).decode())+'</textarea><input type="hidden" name="as_of" value="'+E(as_of)+'">'
        body=f'<p>Wycenione sztuki: {v["priced"]}/{v["total"]}. Nierozstrzygnięte wycinki: {v["unresolved"]}. Suma częściowa: {E(v["subtotal"])} EUR.</p>'
        body+=table(['Model / kod','Sztuki','Status','EUR / powód'],[[E(t['model']+' / '+t['code']),E(t['quantity']),E({'ready':'Raport użyteczny','needs_review':'Sprawdź ponownie','pending':'Do badania','deferred':'Odłożone'}[t['status']]),E(t['estimate'] or t['reason'])] for t in r['tasks']])
        body+=self.form('session-export',hidden,'Pobierz sesję z raportami JSON')+self.form('session-csv',hidden,'Pobierz kolejkę CSV')+self.form('session-edit',hidden,'Popraw rozpoznanie bez utraty zgodnych raportów')
        if s['reports']:body+=self.form('session-discard',hidden+select('task','Raport do odłączenia',[(t['identity'],t['code']+' | '+t['model']+' | '+t['color']) for t in r['tasks'] if t['identity'] in s['reports']])+check('confirmed','Potwierdzam odłączenie; poprzedni plik sesji zachowam'),'Odłącz raport i wróć do badania')
        body+=self.form('session-date','<textarea name="session" hidden>'+E(rs.export(s).decode())+'</textarea>'+inp('as_of','Data odniesienia',as_of,'date',True),'Przelicz aktualność')
        nxt=r['next'];opts=[(t['identity'],t['code']+' | '+t['model']+' | '+t['variant']+' | '+t['color']+' | '+t['condition']) for t in r['tasks']]
        if nxt:body+=section('Następne zadanie',inp('query_display','Fraza do skopiowania',nxt['query'])+'<p>'+link('https://www.ebay.de/sh/research','Otwórz Produktrecherche')+'; ręcznie sprawdź oba filtry Deutschland.</p>')
        body+=self.form('session-preview',hidden+select('task','Wybierz zadanie',opts,nxt['identity'] if nxt else '')+area('research_text','Wklej skopiowaną stronę sprzedanych'),'Sprawdź wyniki')
        pending=[(t['identity'],t['code']+' | '+t['model']) for t in r['tasks'] if t['status']=='pending']
        if pending:body+=self.form('session-defer',hidden+select('task','Odłóż zadanie',pending)+inp('reason','Powód',required=True),'Odłóż bez ceny')
        deferred=[(t['identity'],t['code']+' | '+t['model']) for t in r['tasks'] if t['status']=='deferred']
        if deferred:body+=self.form('session-reopen',hidden+select('task','Wznów zadanie',deferred)+check('confirmed','Potwierdzam'),'Wznów')
        body+=self.form('session-forecast',hidden+grid(inp('purchase','Cena zakupu EUR',required=True)+inp('inbound','Transport EUR','0',required=True)+inp('days','Horyzont dni','90',required=True)+inp('sell_percent','Sprzedaż wycenionych %','100',required=True)+inp('discount_percent','Obniżka cen %','0',required=True))+cost_form()+check('confirmed','Potwierdzam założenia scenariusza'),'Oblicz bez ponownego wgrywania raportów')
        return section('Sesja badań V8 (zapisz JSON przed zamknięciem)',body)
    def purchase_snapshot_view(self,p):
        from . import purchase_snapshot as ps
        p=ps.validate(p);r=p['result'];v=r['coverage'];f=r['forecast'];a=p['assumptions']
        hidden='<textarea name="snapshot" hidden>'+E(ps.export(p).decode())+'</textarea>'
        body='<p>Scenariusz historyczny z datą '+E(p['as_of'])+'. Dane ręczne, bez aktualizacji rynku i bez decyzji zakupowej. Skrót kontroluje spójność, nie autentyczność źródła.</p>'
        body+=table(['Parametr','Wynik'],[[E(k),E(val)] for k,val in [('Wycenione sztuki',str(v['priced'])+'/'+str(v['total'])),('Nierozstrzygnięte wycinki',v['unresolved']),('Suma częściowa EUR',v['subtotal']),('Założona sprzedaż sztuk',r['assumed_sold']),('Zysk przed podatkiem EUR',f['profit_before_tax_eur']),('Pułap ceny zakupu EUR',f['max_purchase_eur'] if f['max_purchase_eur'] is not None else 'Brak dostępnego pułapu')]])
        body+=table(['Założenie','Wartość'],[[E(k),E(val)] for k,val in [('Horyzont dni',a['days']),('Sprzedaż wycenionych %',a['sell_percent']),('Obniżka %',a['discount_percent']),('Cena zakupu EUR',a['costs']['purchase']),('Transport EUR',a['costs']['inbound'])]+[(l,a['costs'][k]) for k,l in COST_FIELDS]])
        body+=self.form('snapshot-export',hidden,'Pobierz scenariusz i dowody JSON')+self.form('snapshot-refresh',hidden+inp('as_of','Nowa data odniesienia',TODAY(),'date',True),'Przelicz aktualność starych dowodów')
        return section('Zapisany scenariusz zakupu (bez zakupu)',body)
    def offer_analysis_view(self,p):
        from . import offer_analysis as oa
        p=oa.validate(p);c=p['coverage'];snap=p['snapshot'];r=snap['result'];row,_=oa.selected_observation(p['observation_tsv'],snap['as_of'],p['item_id'])
        body='<p>'+link(row['url'],row['title'])+' | Obserwacja '+E(row['date'])+'. Dane ręczne, dostępność niezweryfikowana.</p>'
        body+=table(['Parametr','Wynik'],[[E(k),E(v)] for k,v in [('Potwierdzona liczba sztuk',c['declared_quantity']),('Odrębne sztuki w sesji',c['confirmed_distinct']),('Wycenione sztuki',c['priced']),('Sztuki bez ceny',c['without_price']),('Nierozstrzygnięte wycinki',c['unresolved_regions']),('Cena oferty EUR',row['price']),('Dostawa potwierdzona EUR',c['confirmed_shipping']),('Koszt zakupu/szt. EUR',c['unit_purchase_cost']),('Suma tylko wycenionych EUR',r['coverage']['subtotal']),('Prognoza częściowa z pełnym kosztem zakupu EUR',r['forecast']['profit_before_tax_eur']),('Pułap dla całej kolekcji EUR',c['full_collection_ceiling_eur'] if c['full_collection_ceiling_eur'] is not None else 'Brak dostępnego pułapu')]])
        if not c['full_coverage']:body+='<p>Niepełne pokrycie kolekcji. Brakujące sztuki nie otrzymują ceny; nie interpretuj wyniku jako pełnej wyceny.</p>'
        body+=self.form('offer-analysis-export','<textarea name="packet" hidden>'+E(oa.export(p).decode())+'</textarea>','Pobierz ofertę, sesję i obliczenia JSON')
        return section('Analiza wybranej oferty z dowodami cenowymi',body)
    def page(self,path,params=None,message='',error=False,result=''):
        params=params or {}; d=self.d; cars=d.catalog.all(); units=d.stock.all(); content=''
        if path=='/':
            report=d.monitor.report(TODAY()); stats=[('Katalog',len(cars)),('W magazynie',sum(x['status']=='stock' for x in units)),('Szkice',sum(x['status']=='draft' for x in units)),('Wystawione',sum(x['status']=='listed' for x in units)),('Zysk zapisany',report['recorded_profit_before_tax_eur']+' €')]
            content='<div class="metrics">'+''.join(f'<div class="metric">{E(k)}<b>{E(v)}</b></div>' for k,v in stats)+'</div>'+section('Jak zacząć','<p>Znajdź kolekcję, dodaj modele i zdjęcia, zapisz porównania cen, wyceń zakup, przyjmij sztuki na magazyn. Następnie przygotuj szkice po niemiecku. Publikacja i transakcje odbywają się poza programem.</p>')
        elif path=='/search':
            q=params.get('q','Hot Wheels Sammlung'); cap=params.get('max_price',''); links=collection_links(cap or None)
            content=section('Szukaj na eBay.de',f'<form method="get" action="/search">{grid(inp("q","Fraza",q)+inp("max_price","Maks. cena EUR",cap))}<button>Generuj linki</button></form><p>{link(ebay_url(q,max_price=cap or None),"Aktywne oferty")} · {link(ebay_url(q,sold=True,max_price=cap or None),"Zakończone sprzedane, cena może być nieznana")}</p>'+''.join('<p>'+link(u,k)+'</p>' for k,u in links.items())+'<p class="hint">Linki otwierasz samodzielnie. Program nie pobiera wyników.</p>')
            example=json.dumps([{'lot_id':'LOT-1','title':'Nazwa kolekcji','url':'','observed_on':TODAY(),'purchase':'0','inbound':'0','quantity':1,'items':{}}],ensure_ascii=False,indent=2)
            content+=section('Zapisane okazje',table(['ID','Oferta','Sztuki','Cena EUR','Usuń'],[[E(l.lot_id),link(l.url,l.title),E(l.quantity),E(l.purchase),self.form('remove-lot',f'<input type="hidden" name="lot_id" value="{E(l.lot_id)}">'+check('confirmed','Potwierdzam'),'Usuń z listy')] for l in d.opportunities.all()]))
            single=grid(inp('lot_id','ID okazji',required=True)+inp('title','Nazwa kolekcji',required=True)+inp('url','Bezpośredni link eBay.de',required=True)+inp('observed_on','Data obserwacji',TODAY(),'date',True)+inp('purchase','Cena zakupu EUR',required=True)+inp('inbound','Transport EUR','0',required=True)+inp('quantity','Liczba wszystkich sztuk',required=True))+grid(''.join(inp('qty_'+c.sku,c.sku+' | '+c.name,'0') for c in cars if c.confidence=='confirmed'))
            content+=section('Dodaj jedną okazję',self.form('save-one-lot',single,'Zapisz okazję'))
            content+=section('Dodaj wiele okazji',self.form('save-lots',area('rows','Lista JSON: wstaw własne dane, uzupełnij link i cenę przed zapisaniem',example),'Zapisz listę'))
            content+=section('Ranking zapisanych okazji',self.form('rank-lots',cost_form()+grid(inp('as_of','Data porównania',TODAY(),'date',True)+inp('days','Horyzont sprzedaży (założenie)','90',required=True)+inp('buyer_shipping','Wysyłka opłacona przez kupującego EUR','0',required=True)),'Oblicz ranking'))
        elif path=='/browse-preview':
            spec_fields=grid(inp('query','Fraza','Hot Wheels Sammlung',required=True)+inp('maximum','Maksymalna cena EUR')+select('mode','Format',[('fixed','Kup teraz'),('auction','Aukcja'),('both','Oba')])+inp('limit','Wyniki na stronę','50',required=True)+inp('offset','Offset','0',required=True))
            source=select('source','Pochodzenie',[('synthetic','Syntetyczne / test'),('authorized_unverified','Uprawnione źródło, deklaracja ręczna')])
            time=inp('observed_at','Czas obserwacji ISO ze strefą (np. 2026-12-07T12:00:00+01:00)',required=True)
            payload=area('payload','Wklej wyłącznie JSON odpowiedzi, bez nagłówków i poświadczeń')
            content=section('Przygotowanie Browse API','<p>Ten panel działa offline. Osobny klient CLI V7 wymaga uprawnień, tokenu i jawnego uruchomienia. Nie zapisuje danych API w bazie. Wyniki nie są cenami sprzedaży.</p>'+self.form('browse-spec',spec_fields,'Pokaż żądanie bez tokenu'))
            content+=section('Plan wyszukiwania kolekcji V7',self.form('browse-plan',grid(select('profile','Profil',[(k,k) for k in ('all','sealed','premium','loose')])+inp('maximum','Maksymalna cena EUR')+inp('extra','Dodatkowa fraza')+inp('limit','Wyniki na stronę','25',required=True)+inp('pages','Liczba stron na frazę','1',required=True)),'Pokaż plan bez sieci'))
            content+=section('Podgląd wyników i zmian',self.form('browse-compare',spec_fields+source+time+payload+inp('old_at','Poprzedni czas ISO (opcjonalny)')+area('old_payload','Poprzednia odpowiedź tej samej strony (opcjonalna)'),'Porównaj / pokaż wyniki'))
            content+=section('Prognoza zakupu wybranej kolekcji',self.form('browse-lot',spec_fields+source+time+payload+grid(inp('item_id','ID Browse z podglądu',required=True)+inp('quantity','Ręcznie sprawdzona liczba sztuk',required=True)+inp('inbound','Ręcznie potwierdzony transport EUR',required=True)+inp('gross','Zakładany wpływ brutto ze sztuki EUR',required=True)+inp('days','Horyzont prognozy','90',required=True))+cost_form()+check('confirmed','Potwierdzam założenia; to tylko prognoza, nie zakup ani zapis do magazynu'),'Oblicz bez zapisu'))
        elif path=='/lot-preview':
            content=section('Kolekcja jeszcze niekupiona','<p>Arkusz roboczy nie zmienia katalogu, magazynu, cen ani konta eBay. Zaczynaj od zdjęć w zakładce Analiza kolekcji lub wgraj gotowe paczki wycinków.</p>'+self.form('lot-draft','<label>Paczki wycinków ZIP<input type="file" name="photo" accept=".zip" multiple required></label>'+check('confirmed','Sprawdziłem granice wszystkich kart'),'Odczytaj i przygotuj arkusz',True)+self.form('lot-load','<label>Zapisany arkusz JSON<input type="file" name="photo" accept=".json" required></label>','Otwórz arkusz',True)+self.form('session-load','<label>Sesja badań JSON<input type="file" name="photo" accept=".json" required></label>','Wznów sesję V8',True)+self.form('snapshot-load','<label>Scenariusz zakupu JSON<input type="file" name="photo" accept=".json" required></label>','Odtwórz scenariusz zakupu',True))
            content+=section('Odtwórz analizę wybranej oferty',self.form('offer-analysis-load','<label>Pakiet oferty JSON<input name="photo" type="file" accept=".json" required></label>','Otwórz ofertę i obliczenia',True))
        elif path=='/workbench':
            upload='<label>Zdjęcia przodu, jedna sztuka na plik (maks. 40)<input type="file" name="photo" multiple accept="image/jpeg,image/png,image/webp"></label>'
            content=section('Wyszukaj konkretny wariant',self.form('work-search',grid(inp('casting','Model',required=True)+inp('series','Seria')+inp('color','Kolor EN')+inp('markings','Nadruki / sponsor')+inp('code','Kandydat kodu Mattel')+inp('year','Kandydat rocznika')),'Pokaż różne zapytania'))
            content+=section('Przygotuj pakiet do analizy zdjęć','<p>Bez lokalnego modelu AI. Pakiet SHA256 do uzupełnienia przez człowieka lub osobno zatwierdzoną analizę. Zdjęcia nie opuszczają programu.</p>'+self.form('work-manifest',upload,'Pobierz pusty JSON',True))
            content+=section('Odczytaj napisy lokalnie (Apple Vision, wersja próbna)', '<p>macOS z już zainstalowanym Swift; maks. 40 zdjęć. Bez przesyłania do internetu. Kandydaci nazw z OCR i małej listy. Wydanie, kolor i stan wymagają sprawdzenia.</p>'+self.form('work-ocr',upload,'Odczytaj napisy i pokaż kandydatów',True))
            group_upload='<label>Jedno zdjęcie zbiorcze<input type="file" name="photo" accept="image/jpeg,image/png,image/webp" required></label>'
            content+=section('Zdjęcie całej kolekcji: propozycja automatyczna','<p>Heurystyka niebieskich krótkich kart, bez rozpoznawania obiektów. Obejrzyj granice i popraw, jeśli potrzeba.</p>'+self.form('work-group-hint',group_upload+area('layout','Opcjonalny własny układ (puste = propozycja automatyczna; box;lewo;góra;prawo;dół dla każdej karty)'),'Pokaż podgląd granic',True))
            content+=section('Zdjęcie całej kolekcji: podziel na karty','<p>Wpisz np. 4,4 lub 3,4 (liczba kart w kolejnych rzędach). Program zaproponuje równy, wyśrodkowany podział. Jeśli potrzeba, podaj granice każdego rzędu w skali 0–1000: liczba;lewo;góra;prawo;dół. To podział geometryczny, nie wykrywanie obiektów. Otwórz pobrany ZIP i sprawdź wszystkie wycinki.</p>'+self.form('work-group-split',group_upload+area('layout','Układ rzędów','4,4'),'Pobierz wycinki i manifest ZIP',True))
            content+=section('Zdjęcie całej kolekcji: odczyt wycinków','<p>Wgraj ZIP z poprzedniego kroku. Apple Vision na macOS, bez internetu. Wycinki i pozycje bez nazwy są zachowane w raporcie. Nie dodaje do katalogu ani magazynu.</p>'+self.form('work-group-review','<label>ZIP wycinków<input type="file" name="photo" accept=".zip" required></label>'+check('confirmed','Sprawdziłem granice wycinków; nazwy nadal są kandydatami')+check('csv','Pobierz arkusz zapytań CSV zamiast podglądu'),'Odczytaj wycinki',True))
            content+=section('Kolekcja z kilku zdjęć: wspólny arkusz','<p>Do 4 paczek ZIP, do 40 wycinków łącznie. Powtarzające się nazwy oznaczane do sprawdzenia, bez łączenia ani potwierdzania fizycznych sztuk.</p>'+self.form('work-group-batch','<label>Paczki wycinków<input type="file" name="photo" accept=".zip" multiple required></label>'+check('confirmed','Sprawdziłem granice wszystkich wycinków') ,'Pobierz wspólny CSV zapytań',True))
            content+=section('Odczytaj i dodaj kandydatów bez JSON','<p>Jeśli każdy plik pokazuje inną sztukę, potwierdź i wybierz zdjęcia raz. Domyślnie brak nazwy blokuje partię. Możesz zezwolić na zapis tylko rozpoznanych nazw; pominięte pliki zostaną wyświetlone i pozostaną u Ciebie. Nic nie trafia do magazynu.</p>'+self.form('work-ocr-import',upload+check('confirmed','Potwierdzam odrębne fizyczne sztuki i zapis niepotwierdzonych kandydatów')+check('partial','Zapisz rozpoznane nazwy, pomiń nierozpoznane zdjęcia'),'Odczytaj i dodaj do katalogu',True))
            content+=section('Import obserwacji i zdjęć','<p>Jedno zdjęcie przodu na fizyczną sztukę. Zapis kandydatów, nie potwierdzonej identyfikacji. Nie przyjmuje do magazynu.</p>'+self.form('work-import',upload+area('observations','Uzupełniony JSON obserwacji')+check('confirmed','Potwierdzam przypisanie plików do odrębnych fizycznych sztuk'),'Dodaj partię do katalogu',True))
            q=params.get('q','').casefold(); page=max(1,int(params.get('page','1'))); filtered=[c for c in cars if q in ' '.join((c.sku,c.name,c.series,c.product_code,c.variant)).casefold()]; pages=max(1,(len(filtered)+24)//25); page=min(page,pages); visible=filtered[(page-1)*25:page*25]
            content+=section('Katalog roboczy',f'<form method="get" action="/workbench">{inp("q","Szukaj modelu, SKU lub nadruku",q)}<button>Filtruj</button></form>'+table(['SKU','Zdjęcie','Model / wariant','Pewność','Szukaj'],[[E(c.sku),self.photos(c),E(c.name+' | '+c.variant),E(c.confidence),f'<a href="/market-research?{E(urlencode({"sku":c.sku}))}">Wszystkie strategie</a> · '+link(workbench.queries(c.casting or c.name,c.series,c.color,c.variant,c.product_code,c.year)[0]['active'],'Aktywne')+' · '+link(workbench.queries(c.casting or c.name,c.series,c.color,c.variant,c.product_code,c.year)[0]['sold'],'Sprzedane') if len(c.casting or c.name)<=180 and all(len(x)<=180 for x in (c.series,c.color,c.variant,c.product_code,c.year)) else 'Uzupełnij krótsze cechy'] for c in visible])+f'<p>Strona {page} / {pages}; {len(filtered)} pozycji</p>'+''.join(f'<a href="/workbench?{E(urlencode({"q":q,"page":n}))}">{E(t)}</a> ' for n,t in [(page-1,'Poprzednia'),(page+1,'Następna')] if 1<=n<=pages))
            selection=area('skus','SKU do analizy, po jednym w wierszu')
            content+=section('Wycena z pokryciem danych',self.form('work-value',selection+grid(inp('as_of','Stan na dzień',TODAY(),'date',True)+inp('days','Horyzont dni','90',required=True)+inp('purchase','Zakup EUR','0',required=True)+inp('inbound','Transport EUR','0',required=True))+cost_form(),'Oblicz pokrycie i prognozę'))
            content+=section('Podgląd niemieckich ofert',self.form('work-drafts',selection,'Przygotuj podgląd bez publikacji'))
        elif path=='/market-research':
            sku=params.get('sku',''); chosen=d.catalog.get(sku) if sku else None
            content=section('Wybierz samochodzik',f'<form method="get" action="/market-research">{select("sku","SKU",[("","Wybierz")]+self.choices(),sku)}<button>Otwórz badanie cen</button></form>')
            if not chosen:
                pending=sorted((c for c in cars if c.confidence!='confirmed'),key=lambda c:c.sku)
                pg=int(params.get('page','1')); pages=max(1,(len(pending)+24)//25)
                if not 1<=pg<=pages:raise ValueError('Nieprawidłowa strona')
                content+=section('Kolejka identyfikacji i wyceny',f'<p>Do sprawdzenia: {len(pending)}. Strona {pg}/{pages}. Kandydaci nie oznaczają potwierdzonych wariantów.</p>'+table(['SKU','Zdjęcie','Model','Kandydaci bez znanego konfliktu','Konflikty','Badanie'],[[E(c.sku),self.photos(c),E(c.name),E(', '.join(r['code'] for r in opts if not r['conflicts']) or 'Brak'),E(', '.join(r['code'] for r in opts if r['conflicts']) or 'Brak'),f'<a href="/market-research?{E(urlencode({"sku":c.sku}))}">Otwórz</a>'] for c in pending[(pg-1)*25:pg*25] for opts in [variant_reference.review_options(c)]])+''.join(f'<a href="/market-research?page={n}">{E(t)}</a> ' for n,t in ((pg-1,'Poprzednia'),(pg+1,'Następna')) if 1<=n<=pages))
            if chosen:
                research=research_desk.desk(d.catalog,d.comps,sku,TODAY()); summary=research['summary']
                content+=section(chosen.sku+' | '+chosen.name,self.photos(chosen)+'<p>'+E(chosen.series+' | '+chosen.variant+' | '+chosen.product_code)+'</p>'+table(['Strategia','Fraza','Aktywne DE','Sprzedane DE','Aktywne bez filtra DE','Sprzedane bez filtra DE'],[[E(r['reason']),E(r['query']),link(r['active'],'Otwórz'),link(r['sold'],'Otwórz'),link(r['international'],'Otwórz'),link(r['international_sold'],'Otwórz')] for r in research['strategies']]))
                refs=variant_reference.review_options(chosen)
                if refs:
                    content+=section('Kandydaci wydań z katalogów (niepotwierdzeni)', '<p>Sprzeczności mogą oznaczać błąd OCR. Nie wybieraj kodu bez sprawdzenia fizycznej karty, kół i stanu.</p>'+table(['Kod / rok','Seria','Kolor','Zgodność / konflikty','Uwagi','Źródło','Aktywne DE','Sprzedane DE','Przegląd'],[[E(r['code']+' / '+r['year']),E(r['series']+' '+r['series_no']+' '+r.get('collector_no','')),E(r['color']),E('Zgodne: '+', '.join(r['agreements'])+'; konflikty: '+(', '.join(r['conflicts']) or 'brak znanych')),E(r['note']),link(r['source'],'Katalog'),link(ebay_url('Hot Wheels '+r['code']),'Otwórz'),link(ebay_url('Hot Wheels '+r['code'],sold=True),'Otwórz'),f'<a href="/catalog?{E(urlencode({"edit":chosen.sku,"ref_code":r["code"]}))}">Wypełnij podgląd</a>' if not r['conflicts'] and chosen.confidence!='confirmed' else 'Sprawdź ręcznie'] for r in refs]))
                content+=section('Stan dowodów cenowych','<p>Brak potwierdzonego wariantu i stanu.</p>' if summary is None else table(['Typ','Liczba dowodów (90 dni)','Mediana ceny EUR'],[[E(label),E(summary[k]['count']),E(summary[k]['median_item_eur'] if summary[k]['median_item_eur'] is not None else 'Brak')] for k,label in [('active','Ofertowe'),('sold','Rzeczywiste sprzedaże'),('sold_price_unknown','Sprzedane, cena nieznana'),('ended_unsold','Zakończone bez sprzedaży')]])+'<p>Wycena wymaga przynajmniej 3 udokumentowanych sprzedaży. Brak danych nie oznacza ceny zero.</p>')
                content+=section('Przegląd skopiowanych wyników sprzedaży','<p>Wklej tekst kart z eBay, zaczynający się od Verkauft z pełną datą. Podgląd bez zapisu, bez pobierania internetu, bez potwierdzenia ceny lub wariantu.</p>'+self.form('work-sold-review',inp('sku','SKU',sku,required=True)+inp('as_of','Stan na dzień',TODAY(),'date',True)+area('sold_text','Tekst wyników sprzedaży'),'Pokaż ceny i ostrzeżenia'))
                content+=section('Sprawdź tytuł znalezionej oferty',self.form('work-screen',inp('sku','SKU',sku,required=True)+inp('title','Tytuł skopiowany z oferty',required=True),'Sprawdź zgodność'))
            content+=section('Produktrecherche: wklej stronę eBay', '<p>Skopiuj całą stronę sprzedanych z niemieckiego Seller Hub. Odczyt lokalny, bez logowania, zapisu dowodów lub pobierania danych. Kod jest opcjonalny. Średnia dotyczy tylko skopiowanej strony, także innych wariantów. Wyniki aukcji zakończonych sprzedażą są uwzględnione.</p>'+self.form('product-research-clip',select('sku','Samochodzik (opcjonalnie)',[('','Bez przypisania')]+self.choices(),sku)+inp('code','Kod Mattel (opcjonalny)',chosen.product_code if chosen else '')+area('research_text','Wklej skopiowaną stronę'),'Odczytaj tabelę'))
            content+=section('Produktrecherche: wycena kolekcji z raportów', '<p>Wgraj pobrane raporty JSON z tego modułu, po jednym na potwierdzony wariant i stan. Program nie traktuje średnich jako indywidualnych transakcji i nie zapisuje ich do dowodów sprzedaży. Brak ceny pozostaje pusty. Raporty muszą mieć jawne filtry DE i aktualny okres.</p>'+self.form('product-research-portfolio',area('skus','SKU do wyceny, po jednym wierszu','\n'.join(c.sku for c in cars[:1000]))+inp('as_of','Stan na dzień',TODAY(),'date',True)+'<label>Raporty JSON<input type="file" name="photo" accept=".json,application/json" multiple required></label>'+check('confirmed','Potwierdzam ręczne sprawdzenie wariantu i stanu; to wyłącznie scenariusz')+check('csv','Pobierz tabelę CSV zamiast podglądu'),'Oblicz scenariusz',True))
            content+=section('Produktrecherche: opłacalność zakupu z raportów','<p>Scenariusz na podstawie wybranych, ręcznie sprawdzonych agregatów. Brak ceny nie oznacza zera wartości. Do prognozy wliczamy tylko wycenione pozycje, od najtańszej, według podanego udziału sprzedaży i rabatu. Założenie jednego zamówienia na sztukę, koszt wysyłki do kupującego podaj samodzielnie.</p>'+self.form('product-research-purchase',area('skus','SKU do analizy, po jednym w wierszu')+'<label>Raporty JSON<input type="file" name="photo" multiple accept=".json" required></label>'+grid(inp('as_of','Stan na dzień',TODAY(),'date',True)+inp('days','Horyzont dni','90',required=True)+inp('sell_percent','Sprzedana część wycenionych (%)','100',required=True)+inp('discount_percent','Obniżka szacunku (%)','0',required=True)+inp('purchase','Zakup EUR',required=True)+inp('inbound','Transport EUR','0',required=True))+cost_form()+check('confirmed','Potwierdzam ręcznie sprawdzone raporty i założenia'),'Oblicz scenariusz',True))
            header=';'.join(market_match.HEADER)+'\n'
            content+=section('Zbiorczy import dowodów cenowych','<p>Wklej własne, legalnie pozyskane dane CSV rozdzielone średnikiem. Bez pobierania stron. Cena i dostawa osobno w EUR; brak dostawy pozostaw pusty. Rodzaje: active, auction, sold, sold_price_unknown, ended_unsold, unavailable. Dowód: manual_listing, manual_product_research lub authorized_export. Aukcje i niedostępne oferty nie wchodzą do wyceny. Sam tytuł nie potwierdza stanu ani ceny sprzedaży.</p>'+self.form('work-evidence-preview',inp('as_of','Stan na dzień',TODAY(),'date',True)+area('evidence_csv','CSV',header),'Sprawdź partię'))
        elif path=='/collection-research':
            content=section('Katalog referencyjny (lokalny, '+str(len(variant_reference.references()))+' wpisów)',self.form('work-reference',grid(inp('casting','Model')+inp('code','Kod Mattel')+inp('color','Kolor EN')),'Pokaż kandydatów'))
            content+=section('Porównaj dwa zdjęcia', '<p>Wybierz zdjęcie własne i zdjęcie porównawcze pozyskane legalnie. Porównanie całej karty, nie rozpoznanie auta. Nie zatwierdza wariantu. Wymaga istniejącego Pillow.</p>'+self.form('work-photo-compare','<label>Dwa zdjęcia<input type="file" name="photo" accept="image/jpeg,image/png,image/webp" multiple required></label>','Porównaj lokalnie',True))
            content+=section('Porównaj z 10 fotografiami referencyjnymi','<p>Ranking podobieństwa całej fotografii, nie pewność identyfikacji. Nie rozpoznaje dowolnych modeli.</p>'+self.form('work-photo-rank','<label>Jedno zdjęcie<input type="file" name="photo" accept="image/jpeg,image/png,image/webp" required></label>','Pokaż podobne zdjęcia',True))
            content+=section('Dodaj pojedynczy dowód ceny bez CSV',self.form('work-quick-evidence',self.sku()+grid(inp('url','Bezpośredni link eBay.de',required=True)+inp('title','Tytuł oferty',required=True)+select('kind','Typ',[(k,k) for k in market_match.KINDS])+inp('price','Cena auta EUR')+inp('shipping','Dostawa EUR')+inp('date','Data zdarzenia',TODAY(),'date',True)+select('evidence','Źródło',[(k,k) for k in market_match.EVIDENCE])+inp('note','Dowód i uwagi',required=True)),'Sprawdź przed zapisem'))
            content+=section('Kolejka badania kolekcji',self.form('work-collection-queue',area('skus','SKU, po jednym wierszu','\n'.join(c.sku for c in cars[:1000]))+inp('as_of','Stan na dzień',TODAY(),'date',True),'Pokaż priorytety'))
            content+=section('Propozycje cen i ofert DE',self.form('work-price-proposals',area('skus','SKU, po jednym wierszu','\n'.join(c.sku for c in cars[:500]))+inp('as_of','Stan na dzień',TODAY(),'date',True),'Pokaż propozycje bez zapisu'))
        elif path=='/finder':
            header='\t'.join(browser_capture.HEADER)+'\n'
            content=section('Profile wyszukiwania',self.form('finder-links',select('profile','Rodzaj kolekcji',[('all','Wszystkie'),('sealed','W opakowaniach'),('premium','Premium'),('loose','Luzem')])+inp('maximum','Maksymalna cena oferty EUR (bez dostawy)')+inp('extra','Dodatkowa fraza, np. 100 Stück'),'Pokaż linki'))
            content+=section('Wklej skopiowane fragmenty ofert eBay', '<p>Otwórz oferty samodzielnie. Wklej dla każdej bezpośredni adres eBay.de, następnie tytuł, widoczne wiersze ceny, dostawy i rodzaju oferty. Następny adres zaczyna kolejny blok. Pomijaj dane osobowe, inne oferty i reklamy. Odczyt lokalny, bez sieci; nie potwierdza dostępności ani ceny sprzedaży. Jeżeli układ jest nieczytelny, użyj formularza TSV.</p>'+self.form('finder-clip',grid(inp('as_of','Rzeczywista data obserwacji',TODAY(),'date',True)+inp('reference_on','Stan na dzień',TODAY(),'date',True))+area('raw','Własne fragmenty ofert')+grid(inp('max_unit','Maks. koszt sztuki EUR','2',required=True)+inp('min_qty','Minimum sztuk','50',required=True)+inp('max_age','Maks. wiek obserwacji w dniach','7',required=True)),'Odczytaj i pokaż podgląd'))
            content+=section('Selekcja kolekcji z dostarczonych obserwacji','<p>Nie pobiera stron. Cena i liczba z tytułu są tylko wskazówką, nie zweryfikowaną ofertą.</p>'+self.form('finder-screen',grid(inp('as_of','Stan na dzień',TODAY(),'date',True)+inp('max_unit','Maks. koszt sztuki EUR','2',required=True)+inp('min_qty','Minimum sztuk','50',required=True)+inp('max_age','Maks. wiek obserwacji w dniach','7',required=True))+area('rows','Ręcznie zebrane wiersze TSV',header),'Przesiej kolekcje'))
            content+=section('Dowody źródłowe i aktualność', '<p>Osobna kontrola obserwacji: zakończone, z indeksu, niedostępne i ręcznie sprawdzone. Żadna cena nie trafia do sprzedaży ani magazynu.</p>'+self.form('finder-source-status',inp('as_of','Stan na dzień',TODAY(),'date',True)+area('snapshot','Wklej JSON obserwacji', (Path(__file__).resolve().parents[1]/'examples'/'market_snapshot85.json').read_text(encoding='utf-8')),'Sprawdź status źródeł'))
            content+=section('Pytania do sprzedawcy (szkic DE)',self.form('finder-questions',check('quantity_known','Liczba już potwierdzona')+check('condition_known','Stan już potwierdzony')+check('photos_known','Komplet zdjęć już otrzymany')+check('delivery_known','Koszt dostawy już potwierdzony')+check('pickup','Zapytaj o odbiór i rozmiar paczki'),'Przygotuj tekst bez wysyłania'))
        elif path=='/buying-desk':
            header='\t'.join(browser_capture.HEADER)+'\n'
            content=section('Wklej oferty z arkusza TSV','<p>Własne ręcznie zebrane wiersze z przeglądarki; format fixed, auction lub unknown. Kwoty EUR bez waluty. Pusta wysyłka oznacza nieznaną. Nie jest to automatyczny odczyt eBay.</p>'+self.form('capture-market',select('sku','Model (opcjonalny)',[('','Brak')]+self.choices())+inp('as_of','Stan na dzień',TODAY(),'date',True)+area('rows','Nagłówek i własne wiersze, oddzielone tabulatorem',header),'Sprawdź oferty'))
            content+=section('Porównaj obserwacje ofert',self.form('capture-diff',grid(inp('old_on','Data pierwszej próbki',typ='date',required=True)+inp('new_on','Data drugiej próbki',TODAY(),'date',True))+area('old','Starszy TSV',header)+area('new','Nowszy TSV',header),'Pokaż zmiany; brak nie oznacza sprzedaży'))
            content+=section('Zakup z wysyłką lub odbiór pociągiem',self.form('capture-buy',grid(inp('quantity','Liczba sztuk',required=True)+inp('expected_sold','Zakładana liczba sprzedanych',required=True)+inp('gross','Zakładany wpływ brutto/zamówienie EUR',required=True)+inp('purchase','Cena zakupu EUR',required=True)+inp('delivery','Dostawa EUR',required=True)+inp('travel','Cały koszt dojazdu EUR',required=True)+inp('days','Horyzont dni','90',required=True))+cost_form(),'Porównaj scenariusze'))
            content+=section('Przygotuj pakiet kontroli przód/tył',self.form('capture-pairs','<label>Zdjęcia przodu i tyłu<input type="file" name="photo" multiple required></label>'+area('mapping','Mapa JSON: {"front.jpg":"back.jpg"}')+area('rear_text','Opcjonalnie: przepisane napisy z tyłu, JSON: {"back.jpg":"FYD03"}'),'Pobierz pakiet kontroli',True))
            content+=section('Arkusz badań cenowych',self.form('capture-sheet',area('skus','SKU po jednym wierszu (puste = cały katalog)')+inp('as_of','Stan na dzień',TODAY(),'date',True),'Pobierz CSV do Excel / Numbers'))
        elif path=='/market-batch':
            content=section('Scal wyniki wielu zapytań (offline)', '<p>Własne legalnie pozyskane odpowiedzi Browse. Bez sieci i bez potwierdzenia aktualności. Wybierz model lub analizę kolekcji. JSON: lista obiektów query i response; pierwsza strona do 100 wyników na zapytanie.</p>'+self.form('work-merge-market',select('sku','Model (puste = kolekcje)',[('','Kolekcje')]+self.choices())+select('source','Pochodzenie',[('synthetic','Syntetyczne'),('authorized_unverified','Dane autoryzowane, niezweryfikowane')])+inp('observed_at','Czas obserwacji ISO z offsetem',TODAY()+'T12:00:00+01:00')+inp('max_unit','Maksymalny koszt sztuki z dostawą EUR','2')+area('pages','JSON stron Browse'),'Scal i przesiej'))
            content+=section('Import par przód i tył',self.form('work-pair-import','<label>Zdjęcia (maks. 80)<input type="file" name="photo" multiple required></label>'+area('mapping','Mapa JSON: {"front.jpg":"back.jpg"}')+area('observations','JSON obserwacji przodów')+check('confirmed','Potwierdzam każdą parę fizycznych zdjęć'),'Dodaj pary do katalogu',True))
            content+=section('Zdjęcia do ofert (lokalny ZIP)', '<p>Cały kadr, bez retuszu i metadanych EXIF; maks. 1600 px, Pillow. Oryginały zachowane. Wymaga sprawdzenia zdjęć przed wystawieniem.</p>'+self.form('work-photo-export',area('skus','SKU po jednym wierszu'),'Pobierz ZIP zdjęć'))
            content+=section('Zapis zatwierdzonych propozycji cen', '<p>Wybierz pozycje z aktualnego podglądu cen. Zapis tylko do lokalnych szkiców, bez nadpisywania ofert eBay.</p>'+self.form('work-approved-prices',inp('as_of','Stan na dziś',TODAY(),'date',True)+area('approved','JSON: sku, price, condition_note_de, evidence_ids')+check('confirmed','Sprawdziłem każdą cenę, stan i zdjęcia'),'Zapisz lokalne szkice'))
        elif path=='/catalog':
            body=car_fields()+ '<label>Zdjęcia lokalne (JPEG, PNG, WebP)<input type="file" name="photo" accept="image/jpeg,image/png,image/webp" multiple></label>'+check('confirmed','Potwierdzam wszystkie cechy i stan na podstawie zdjęć/dowodu')
            content=section('Dodaj fizyczną sztukę',self.form('add-car',body,'Dodaj do katalogu',True))
            content+=section('Katalog',table(['SKU','Nazwa / wariant','Pewność','Zdjęcia','Przegląd'],[[E(c.sku),E(c.name+' | '+c.variant),E(c.confidence),self.photos(c),f'<a href="/catalog?{E(urlencode({"edit":c.sku}))}">Otwórz</a>'] for c in cars]))
            if params.get('edit'):
                c=d.catalog.get(params['edit']); hidden=f'<input type="hidden" name="sku" value="{E(c.sku)}">'
                review=variant_reference.prefill(c,params['ref_code']) if params.get('ref_code') else c
                hint='<p>Kandydat z katalogu, nie zapisano zmian. Sprawdź wszystkie cechy i stan przed potwierdzeniem.</p>' if params.get('ref_code') else ''
                content=section('Przegląd '+c.sku,self.photos(c)+self.form('suggest-model',hidden+grid(''.join(inp(k,FIELDS[k],getattr(c,k)) for k in candidates.KEYS)),'Szukaj lokalnych kandydatów')+hint+self.form('review-car',hidden+car_fields(review,False)+check('confirmed','Potwierdzam ręczną identyfikację'),'Potwierdź model')+self.form('attach',hidden+'<label>Nowe zdjęcia<input type="file" name="photo" multiple accept="image/jpeg,image/png,image/webp"></label>','Zastąp zdjęcia, cofnij pewność',True))+content
            content+=section('Dodaj zdjęcia wielu sztuk',self.form('photo-batch',area('mapping','Każdy wiersz: dokładna nazwa pliku;SKU (np. IMG_1234.jpg;HW-123). Powtórz SKU dla wielu zdjęć.')+'<label>Pliki JPEG, PNG, WebP (maks. 40)<input type="file" name="photo" multiple accept="image/jpeg,image/png,image/webp"></label>'+check('confirmed','Sprawdziłem nazwy plików i fizyczne przypisanie każdego zdjęcia'),'Dodaj zdjęcia i cofnij potwierdzenia',True))
        elif path=='/queue':
            lot=params.get('lot',''); stage=params.get('stage','all'); pg=int(params.get('page','1')); out=review_queue.queue(d.stock,d.photos,lot,stage,pg)
            content=section('Kolejka fizycznych sztuk',f'<form method="get" action="/queue">{grid(inp("lot","ID kolekcji (puste = wszystkie)",lot)+select("stage","Etap",[("all","Wszystkie"),("photos","Brak poprawnych zdjęć"),("review","Do przeglądu"),("ready","Potwierdzone")],stage))}<button>Filtruj</button></form>'+pretty(out['counts'])+table(['SKU','Nazwa','Kolekcja','Etap','Braki','Przegląd'],[[E(r['sku']),E(r['name']),E(r['lot_id']),E({'photos':'Zdjęcia','review':'Identyfikacja','ready':'Potwierdzone'}[r['stage']]),E(', '.join(r['missing'])),f'<a href="/catalog?{E(urlencode({"edit":r["sku"]}))}">Otwórz</a>'] for r in out['rows']])+f'<p>Strona {pg} / {out["pages"]}</p>'+''.join(f'<a href="/queue?{E(urlencode({"lot":lot,"stage":stage,"page":n}))}">{E(t)}</a> ' for n,t in [(pg-1,'Poprzednia'),(pg+1,'Następna')] if 1<=n<=out['pages']))
        elif path=='/stock':
            stocked={u['sku'] for u in units}; eligible=[c for c in cars if c.sku not in stocked]
            body=grid(inp('lot_id','ID kolekcji',required=True)+inp('source','Źródło zakupu',required=True)+inp('purchased_on','Data zakupu',TODAY(),'date',True))+money_fields([('purchase','Cena zakupu EUR'),('inbound','Transport EUR'),('other','Inne koszty EUR')])+''.join(check('skus',c.sku+' | '+c.name,c.sku) for c in eligible)
            content=section('Przyjmij kolekcję',self.form('receive',body,'Przyjmij wybrane sztuki') if eligible else '<p>Najpierw dodaj sztuki do katalogu. Zaznacz wszystkie fizyczne sztuki danej kolekcji.</p>')+section('Magazyn',table(['SKU','Nazwa','Kolekcja','Koszt EUR','Stan','ID eBay'],[[E(u['sku']),E(d.catalog.get(u['sku']).name),E(u['lot_id']),E(u['cost_eur']),E(STATES[u['status']]),E(u['listing_id'] or '')] for u in units]))
            mass=grid(inp('lot_id','ID kolekcji',required=True)+inp('source','Źródło zakupu',required=True)+inp('purchased_on','Data zakupu',TODAY(),'date',True)+inp('expected','Oczekiwana liczba sztuk',required=True))+money_fields([('purchase','Cena zakupu EUR'),('inbound','Transport EUR'),('other','Inne koszty EUR')])+area('rows','CSV ze średnikami: nagłówek i własne wiersze',';'.join(mass_intake.HEADER)+'\n')+check('confirmed','Potwierdzam fizyczny zakup i liczbę sztuk. Tożsamość pozostaje niepotwierdzona.')
            simple=grid(inp('lot_id','ID kolekcji',required=True)+inp('source','Źródło zakupu',required=True)+inp('purchased_on','Data zakupu',TODAY(),'date',True)+inp('expected','Liczba fizycznych sztuk',required=True)+inp('name','Wspólna nazwa robocza',required=True))+money_fields([('purchase','Cena zakupu EUR'),('inbound','Transport EUR'),('other','Inne koszty EUR')])+check('confirmed','Potwierdzam rzeczywisty zakup. Każda sztuka wymaga osobnego przeglądu.')
            content=section('Szybkie przyjęcie do 1000 sztuk',self.form('mass-simple',simple,'Przyjmij sztuki bez identyfikacji'))+section('Przyjęcie grup modeli z CSV',self.form('mass-receive',mass,'Przyjmij całą partię'))+content
        elif path=='/prices':
            body=self.sku()+grid(inp('record_id','ID porównania (unikalne)',required=True)+select('kind','Typ',[('active','Aktywna oferta'),('sold','Potwierdzona sprzedaż'),('sold_price_unknown','Sprzedana, cena nieznana'),('ended_unsold','Niesprzedana')])+select('evidence','Dowód',[('manual_listing','Ręcznie odczytana oferta'),('manual_product_research','Product Research'),('authorized_export','Dozwolony eksport')])+inp('item_price','Cena auta EUR (pusta jeśli nieznana)')+inp('shipping','Wysyłka EUR (pusta jeśli nieznana)')+inp('event_date','Data',TODAY(),'date',True)+inp('source_url','Link eBay.de',required=True)+inp('source_note','Dowód / uwagi',required=True))+check('confirmed','Potwierdzam zgodny wariant i stan')
            content=section('Zapisz porównanie cen',self.form('comp',body))+section('Porównaj zapisane ceny',self.form('compare',self.sku()+inp('as_of','Stan na dzień',TODAY(),'date',True),'Porównaj'))
            lotbody=grid(inp('lot_id','ID okazji',required=True)+inp('title','Nazwa kolekcji',required=True)+inp('url','Link eBay.de',required=True)+inp('observed_on','Data obserwacji',TODAY(),'date',True)+inp('purchase','Cena kolekcji EUR',required=True)+inp('inbound','Transport EUR','0',required=True)+inp('quantity','Liczba sztuk',required=True)+inp('days','Horyzont dni','90',required=True)+inp('buyer_shipping','Wpływ za wysyłkę / zamówienie EUR','0',required=True))+cost_form()+''.join(inp('qty_'+c.sku,c.sku+' | '+c.name,'0') for c in cars)
            content+=section('Wycena okazji z potwierdzonych sprzedaży', '<p class="hint">Prognoza wymaga co najmniej 3 potwierdzonych sprzedaży w 90 dniach dla każdego wariantu. Własne stawki kosztów. Brak danych blokuje wycenę.</p>'+self.form('value-lot',lotbody,'Wyceń kolekcję'))
            content+=section('Kalkulator własnych założeń',self.form('calculate',grid(inp('purchase','Zakup EUR',required=True)+inp('inbound','Transport EUR','0',required=True)+inp('quantity','Liczba zamówień',required=True)+inp('gross','Wpływ brutto/zamówienie EUR',required=True)+inp('days','Horyzont dni','90',required=True))+cost_form(),'Oblicz prognozę'))
            content=section('Import wielu porównań',self.form('import-comps',area('rows','Własny CSV JARVISA (nie szablon eBay); EUR z kropką',';'.join(price_import.HEADER)+'\n')+inp('as_of','Data graniczna',TODAY(),'date',True)+check('confirmed','Potwierdzam indywidualne źródła, warianty i faktyczne ceny sprzedaży'),'Zapisz wszystkie porównania'))+content
            content+=section('Odzyskanie kosztu przy częściowej sprzedaży',self.form('partial-profit',grid(inp('purchase','Zakup EUR',required=True)+inp('inbound','Transport EUR','0',required=True)+inp('quantity','Wszystkie sztuki',required=True)+inp('gross','Wpływ brutto/zamówienie EUR',required=True)+inp('sold_counts','Scenariusze: sprzedane sztuki oddzielone przecinkiem',required=True)+inp('days','Horyzont dni','90',required=True))+cost_form(),'Oblicz scenariusze'))
        elif path=='/drafts':
            eligible=[u for u in units if u['status'] in ('stock','draft')]; old={x['sku']:x for x in d.stock.drafts()}; body=''
            for u in eligible:
                s=u['sku']; c=d.catalog.get(s); existing=old.get(s,{})
                body+='<div class="draft">'+check('skus',s+' | '+c.name,s)+grid(inp('price_'+s,'Cena EUR',existing.get('price_eur',''))+inp('source_'+s,'Źródło ceny',existing.get('price_source','')))+area('note_'+s,'Ręcznie sprawdzony opis stanu po niemiecku')+check('review_'+s,'Potwierdzam cenę, stan i zdjęcia')+'</div>'
            content=section('Zbiorcze przygotowanie szkiców',self.form('batch',body,'Utwórz wybrane szkice') if body else '<p>Najpierw przyjmij kolekcję.</p>')
            drafts=d.stock.drafts(); content+=section('Gotowe szkice lokalne',self.form('export',''.join(check('skus',x['sku']+' | '+x['title'],x['sku'])+f'<details><summary>Podgląd {E(x["price_eur"])} EUR</summary><pre>{E(x["description"])}</pre></details>' for x in drafts),'Pobierz pakiet JSON do przeglądu') if drafts else '<p>Brak szkiców.</p>')
            content+=section('Zapisz ofertę już wystawioną ręcznie',self.form('listed',self.sku({'draft'})+grid(inp('listing_id','ID oferty eBay',required=True)+inp('listed_on','Data',TODAY(),'date',True))+check('confirmed','Oferta istnieje już na eBay'),'Zapisz status'))
        elif path=='/sales':
            report=d.monitor.report(TODAY()); content=section('Zysk rzeczywisty przed podatkiem',f'<h2>{E(report["recorded_profit_before_tax_eur"])} EUR</h2>'+table(['ID','SKU','Wpływ','Zwrot','Zysk'],[[E(r[k]) for k in ('line_id','sku','gross_eur','refund_eur','profit_eur')] for r in report['sales']]))
            body=self.sku({'listed'})+grid(inp('line_id','ID pozycji transakcji',required=True)+inp('sold_on','Data',TODAY(),'date',True)+inp('source','Dowód',required=True))+money_fields([('item_revenue','Cena auta EUR'),('buyer_shipping','Wpływ za wysyłkę EUR'),('fees','Prowizja EUR'),('shipping','Koszt wysyłki EUR'),('packing','Pakowanie EUR'),('other','Inne koszty EUR')])+check('confirmed','Potwierdzam faktyczną sprzedaż')
            content+=section('Zapisz sprzedaż',self.form('sale',body))
            content+=section('Obserwacja ceny własnej oferty',self.form('observe',self.sku({'listed'})+grid(inp('observation_id','ID obserwacji',required=True)+inp('observed_on','Data',TODAY(),'date',True)+inp('source','Źródło',required=True)+inp('item_price','Cena EUR',required=True)+inp('shipping','Wysyłka EUR','0',required=True))))
            lines=[('', 'Wybierz')]+[(r['line_id'],r['line_id']+' | '+r['sku']) for r in report['sales']]
            content+=section('Korekta finansowa / zwrot pieniędzy',self.form('adjust',select('line_id','Transakcja',lines)+grid(inp('adjustment_id','ID korekty',required=True)+inp('event_on','Data',TODAY(),'date',True)+inp('source','Dowód',required=True))+money_fields([('refund','Zwrot klientowi EUR'),('fee_credit','Zwrócona prowizja EUR'),('other','Inny koszt EUR')])+check('confirmed','Potwierdzam rzeczywistą korektę')))
            content+=section('Wycofanie oferty lub anulowanie przed sprzedażą',self.form('withdraw',self.sku({'listed'})+grid(inp('event_id','ID zdarzenia',required=True)+inp('event_on','Data',TODAY(),'date',True)+inp('source','Dowód',required=True))+check('confirmed','Oferta zakończona poza programem; sztuka dostępna fizycznie')))
            content+=section('Przyjmij zwróconą sztukę / anulowaną sprzedaż',self.form('return',select('line_id','Transakcja',lines)+grid(inp('event_id','ID zdarzenia',required=True)+inp('new_sku','Nowe SKU',required=True)+inp('event_on','Data',TODAY(),'date',True)+inp('source','Dowód',required=True))+check('confirmed','Pełny zwrot wpływu zapisany i sztuka fizycznie u mnie. Wymaga nowych zdjęć i przeglądu.')))
            content+=section('Historia korekt i aktualnie wystawione',pretty({'events':d.corrections.events(),'listed':report['currently_listed']}))
        elif path=='/locations':
            query=params.get('q',''); location=params.get('location',''); rows=d.locations.rows(query,location)
            content=section('Znajdź fizyczną sztukę',f'<form method="get" action="/locations">{grid(inp("q","SKU, nazwa lub kolekcja",query)+inp("location","Dokładna półka (opcjonalna)",location))}<button>Filtruj</button></form>'+E(f'Znaleziono: {len(rows)}')+self.form('assign-location',table(['Wybierz','SKU / nazwa','Kolekcja','Stan','Półka'],[[check('skus',r['sku'],r['sku']),E(r['name']),E(r['lot_id']),E(STATES[r['status']]),E(r['location'] or 'Nieprzypisana')] for r in rows])+inp('location','Nowe oznaczenie półki lub pudełka (np. A1/BOX03)',required=True)+check('confirmed','Potwierdzam fizyczne położenie zaznaczonych sztuk'),'Zapisz miejsce'))
        elif path=='/research':
            day=params.get('as_of',TODAY()); days=int(params.get('days','90')); rows=research_queue.rows(d.stock,d.comps,day,days,d.trial)
            content=section('Kolejka sprawdzania cen',f'<form method="get" action="/research">{grid(inp("as_of","Data odniesienia",day,"date")+inp("days","Wiek danych (dni)",days))}<button>Odśwież</button></form><p>Identyczne potwierdzone warianty grupowane. Cel roboczy: 3 udokumentowane sprzedaże; brak ceny nie oznacza zera. Sprawdź stan i wariant w Produktrecherche. Linki do zakończonych ofert nie potwierdzają ceny.</p>'+link('https://www.ebay.de/help/selling/selling-tools/terapeak-produktrecherche?id=4853','Instrukcja Produktrecherche')+table(['Model / SKU','Stan','Sztuki','Aktywne','Sprzedane','Mediana ceny EUR','Szukaj'],[[E(r['name']+' | '+r['sku']),E(r['package_condition']+' / '+r['car_condition']),E(len(r['skus'])),E(r['active']),E(r['sold']),E(r['median_sold'] if r['median_sold'] is not None else 'Brak'),link(r['active_url'],'Aktywne')+' · '+link(r['sold_url'],'Sprzedane')] for r in rows]))
        elif path=='/labels':
            rows=d.locations.rows(params.get('q',''),params.get('location',''))
            content=section('Etykiety do druku',f'<form method="get" action="/labels">{grid(inp("q","SKU / nazwa / kolekcja",params.get("q",""))+inp("location","Półka",params.get("location","")))}<button>Filtruj</button></form>'+self.form('print-labels',table(['Wybierz','Model','Miejsce'],[[check('skus',r['sku'],r['sku']),E(r['name']),E(r['location'])] for r in rows]),'Przygotuj etykiety'))
        elif path=='/dispatch':
            rows=d.dispatch.rows(); states={'pending':'Do wysłania','hold':'Wstrzymane: pełny zwrot','sent':'Wysłane','returned':'Zwrócone'}
            content=section('Lokalna lista wysyłek', '<p>Wyłącznie zapis własnych czynności. Bez danych kupujących i komunikacji z eBay. Pełny zwrot przed wysyłką wstrzymuje pozycję.</p>'+table(['ID','SKU / nazwa','Półka','Sprzedaż','Status','Wysłano'],[[E(r['line_id']),E(r['sku']+' | '+r['name']),E(r['location']),E(r['sold_on']),E(states[r['status']]),E(r['sent_on'])] for r in rows])+self.form('dispatch-sent',select('line_id','Pozycja do wysyłki',[('','Wybierz')]+[(r['line_id'],r['sku']) for r in rows if r['status']=='pending'])+inp('sent_on','Faktyczna data wysyłki',TODAY(),'date',True)+check('confirmed','Potwierdzam, że sztuka już została wysłana'),'Zapisz wysyłkę'))
            pending=[r for r in rows if r['status']=='pending']
            content+=section('Wspólna wysyłka','<p>Historia grupowania jest lokalna; bieżąca data może pochodzić z późniejszej wysyłki lub korekty. Rozdziel koszty paczki ręcznie między pozycje.</p>'+self.form('dispatch-package',inp('package_id','Lokalne ID paczki',required=True)+table(['Wybierz','Model','Półka'],[[check('lines',r['line_id'],r['line_id']),E(r['name']+' | '+r['sku']),E(r['location'])] for r in pending])+inp('sent_on','Faktyczna data wysyłki',TODAY(),'date',True)+check('confirmed','Potwierdzam rzeczywiste wysłanie tych sztuk w jednej paczce'),'Zapisz paczkę')+table(['Paczka','Pierwotna data','Pozycja','Bieżąca data'],[[E(x or '') for x in r] for r in d.dispatch.packages()]))
            content+=section('Korekta wysyłki',self.form('dispatch-correct',inp('event_id','Unikalne ID korekty',required=True)+select('line_id','Pozycja',[('','Wybierz')]+[(r['line_id'],r['sku']) for r in rows if r['sent_on']])+inp('new_date','Poprawna data (puste = cofnięcie wpisu)','', 'date')+inp('reason','Powód korekty',required=True)+check('confirmed','Potwierdzam korektę lokalnego wpisu'),'Zapisz korektę')+table(['ID','Pozycja','Stara data','Nowa data','Powód','Czas'],[[E(x or '') for x in r] for r in d.dispatch.history()]))
        elif path=='/lots-result':
            cols=[('Kolekcja','lot_id'),('Zakup EUR','purchase_eur'),('Sztuki aktywne','active'),('Koszt pozostałych','remaining_cost_eur'),('Sprzedaże','sales_count'),('Wpływ netto','net_sales_eur'),('Zysk rozliczony','realized_profit_eur'),('Saldo odzyskania całego zakupu','cash_recovery_eur'),('Pozostało odzyskać','unrecovered_eur'),('Różnica alokacji','allocation_gap_eur')]
            content=section('Rzeczywiste wyniki kolekcji','<p>Stan bieżący, wszystkie zapisane zdarzenia. Wpływ netto po kosztach sprzedaży, bez podatków. Zysk rozliczony uwzględnia koszt sprzedanych sztuk; odzysk kosztu odejmuje koszt całej kolekcji. Sprzedaże liczą transakcje, także zwrócone.</p>'+table([x[0] for x in cols],[[E(r[k]) for _,k in cols] for r in lot_results.rows(d.catalog.db)]))
        elif path=='/stocktake':
            content=section('Porównaj stan fizyczny półki','<p>Wpisz lub zeskanuj SKU jako osobne wiersze. Wynik nie zmieni magazynu. Pusta lista oznacza brak fizycznie odczytanych sztuk.</p>'+self.form('stocktake',inp('location','Dokładna półka',required=True)+area('scans','Odczytane SKU')+check('confirmed','Potwierdzam zakończenie liczenia półki'),'Porównaj'))
        elif path=='/period':
            start=params.get('start',TODAY()[:7]+'-01'); end=params.get('end',TODAY()); r=period_report.report(d.catalog.db,start,end)
            content=section('Rozliczenie według dat zdarzeń',f'<form method="get" action="/period">{grid(inp("start","Od",start,"date")+inp("end","Do",end,"date"))}<button>Oblicz</button></form>'+table(['Pozycja','EUR / liczba'],[[E(label),E(r[key])] for label,key in [('Sprzedaże','sales_count'),('Wpływy brutto','gross_eur'),('Zwroty','refund_eur'),('Prowizje','fees_eur'),('Zwrócone prowizje','fee_credit_eur'),('Wysyłka','shipping_eur'),('Pakowanie','packing_eur'),('Inne koszty','other_eur'),('Koszt sprzedanych sztuk','sold_cost_eur'),('Odzyskany koszt zwrotów','returned_cost_eur'),('Wynik przed podatkiem','result_eur'),('Zakupy kolekcji (osobno)','purchases_eur')]])+'<p>'+E(r['warning'])+'</p>'+link('/ledger.csv?'+urlencode({'start':start,'end':end}),'Pobierz szczegółowy CSV zdarzeń'))
        elif path=='/quality':
            a=audit.inspect(d.catalog.db,d.photos)
            content=section('Kontrola tylko do odczytu',pretty(a))+section('Kopia biznesowa i odtwarzanie','<p>Odtwarzanie wyłącznie do nowego katalogu z niezależnym SHA256. Instrukcja EBAY/BUSINESS_RESTORE.md. Nigdy nie przesyłaj prywatnej bazy do czatu. Kopia zapisze się w lokalnym podkatalogu backups.</p>'+self.form('local-backup',check('confirmed','Utwórz lokalną kopię bazy i zdjęć'),'Utwórz kopię'))
            content+=section('Odtwórz kopię lokalnie',self.form('restore-local',select('backup','Kopia',[('','Wybierz')]+[(n,n) for n in gui_backup.list_local(d.root)])+inp('sha256','Niezależnie zapisany SHA256',required=True)+check('confirmed','Odtwórz do NOWEGO katalogu, bez aktywacji i nadpisania'),'Odtwórz'))
        else: raise ValueError('Nieznana strona')
        nav=''.join(f'<a class="{"active" if p==path else ""}" href="{p}">{E(t)}</a>' for p,t in NAV.items())
        msg=f'<p class="msg {"error" if error else ""}">{E(message)}</p>' if message else ''
        trial_notice='<p class="msg error"><b>TRYB PRÓBNY: dane fikcyjne. Usuwane przy normalnym zakończeniu programu. Nie używaj do sprzedaży.</b></p>' if d.trial else ''
        return f'<!doctype html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>JARVIS | {E(NAV[path])}</title><style>{CSS}</style><header><b>JARVIS / HOT WHEELS</b><small>eBay DE · Lokalny prototyp · bez połączenia z kontem</small></header><nav>{nav}</nav><main>{trial_notice}<h1>{E(NAV[path])}</h1>{msg}{result}{content}<footer>Wszystkie dane wprowadzasz ręcznie. Bez publikacji, automatycznego zakupu i synchronizacji. Podstawowy przepływ EBAY45 sprawdzony na M1; nowe funkcje wymagają odbioru.</footer></main></html>'.encode()
    def action(self,action,fields,files):
        d=self.d; f=lambda k:fields.get(k,[''])[0].strip(); many=lambda k:fields.get(k,[]); confirm=lambda k='confirmed': f(k)=='yes'; values=lambda names:{k:f(k) for k in names}; checked=lambda:(_ for _ in ()).throw(ValueError('Wymagane potwierdzenie')) if not confirm() else None
        if action=='finder-source-status':
            rows=source_status.inspect(f('snapshot'),f('as_of'))
            return '/finder','Brak automatycznego zapisu cen',section('Status źródeł',table(['Oferta','Status','Cena historyczna/obserwowana EUR','Do sprawdzenia dziś','Dowód'],[[link(r['url'],r['title']),E(r['status']),E(r['price'] or 'Brak'),E('Tak' if r['review_today'] else 'Nie'),E(r['note'])] for r in rows]))
        if action=='finder-links':
            rows=collection_finder.links(f('profile'),f('maximum'),f('extra'))
            return '/finder','Linki gotowe; otwórz ręcznie',section('Zapytania',table(['Fraza','eBay.de'],[[E(r['query']),link(r['url'],'Otwórz')] for r in rows]))
        if action=='finder-clip':
            rows=listing_clip.preview(f('raw'),f('as_of'))
            body=area('raw','Oryginalny wklejony fragment',f('raw'))+grid(inp('as_of','Data obserwacji',f('as_of'),'date',True)+inp('reference_on','Stan na dzień',f('reference_on'),'date',True))+table(['Wybierz','Oferta'],[[check('selected',r['id'],r['id']),E(r['title'])] for r in rows if r['eligible']])+grid(inp('max_unit','Maks. koszt sztuki EUR',f('max_unit'),required=True)+inp('min_qty','Minimum sztuk',f('min_qty'),required=True)+inp('max_age','Maks. wiek obserwacji',f('max_age'),required=True))+check('confirmed','Sprawdziłem zgodność wybranych obserwacji z oryginalnym źródłem; nie są to ceny sprzedaży')
            # The actual selected controls belong only to the form below.
            result=section('Podgląd własnych obserwacji, bez potwierdzenia rynku',table(['Oferta','Typ','Cena EUR','Dostawa EUR','Ocena'],[[link(r['url'],r['title'] or r['id']),E(r['format']),E(r['price'] or 'Brak'),E(r['shipping'] or 'Nieznana'),E('; '.join(r['reasons']) or 'Sprawdź dane w źródle')] for r in rows]))
            return '/finder','Brak zapisu i pobierania danych',result+section('Prześlij do selekcji kolekcji',self.form('finder-clip-screen',body,'Przesiej wybrane obserwacje'))
        if action=='finder-clip-screen':
            raw=listing_clip.selected_tsv(f('raw'),f('as_of'),many('selected'),confirm())
            return self.action('finder-screen',{'rows':[raw],'as_of':[f('reference_on')],'max_unit':[f('max_unit')],'min_qty':[f('min_qty')],'max_age':[f('max_age')]},[])
        if action=='finder-screen':
            rows=collection_finder.screen(f('rows'),f('as_of'),f('max_unit'),int(f('min_qty')),int(f('max_age')))
            result=section('Kandydaci do ręcznego sprawdzenia',table(['Oferta','Liczba z tytułu','Koszt/szt. EUR','Wiek dni','Ocena'],[[link(r['url'],r['title']),E(r['quantity_hint'] or 'Brak'),E(r['unit_hint'] or 'Brak'),E(r['age_days']),E('; '.join(r['reasons']) or 'Sprawdź w pierwszej kolejności')] for r in rows]))
            body=area('rows','Te same obserwacje',f('rows'))+inp('as_of','Data odniesienia',f('as_of'),'date',True)+select('item_id','Wybrana kolekcja',[('','Wybierz')]+[(r['id'],r['title']) for r in rows if r['kind']=='fixed'])+inp('quantity','Potwierdzona liczba sztuk',required=True)+inp('transport','Potwierdzony całkowity transport EUR',required=True)+check('confirmed','Sprawdziłem aktualną dostępność, cenę CAŁEJ kolekcji, liczbę i transport')
            analysis='<p>Połącz ofertę z zapisaną sesją cenową dotyczącą tej samej kolekcji. Puste pola liczby i transportu użyją wartości z obserwacji, jeśli są jednoznaczne. Sprawdź aktualność i zgodność przed potwierdzeniem.</p>'
            analysis+='<textarea name="rows" hidden>'+E(f('rows'))+'</textarea><input type="hidden" name="as_of" value="'+E(f('as_of'))+'">'+select('item_id','Oferta',[('','Wybierz')]+[(r['id'],r['title']) for r in rows if r['kind']=='fixed'])+'<label>Sesja badań JSON<input name="photo" type="file" accept=".json" required></label>'+grid(inp('quantity','Potwierdzona liczba (puste = z tytułu)')+inp('transport','Transport EUR (puste = z obserwacji)')+inp('days','Horyzont dni','90',required=True)+inp('sell_percent','Sprzedaż wycenionych %','100',required=True)+inp('discount_percent','Obniżka %','0',required=True))+cost_form()+check('confirmed','Sprawdziłem aktualną cenę CAŁEJ kolekcji, liczbę, dostawę, zgodność sesji z ofertą i założenia kosztów')
            return '/finder','',result+section('Połącz z sesją cenową',self.form('offer-analysis-create',analysis,'Oblicz bez przepisywania ceny oferty',True))+section('Zapisz po ręcznej weryfikacji',self.form('finder-save',body,'Zapisz do okazji (bez zakupu)'))
        if action=='finder-questions':
            message=collection_finder.seller_questions(*(confirm(k) for k in ('quantity_known','condition_known','photos_known','delivery_known','pickup')))
            return '/finder','Szkic, nic nie wysłano',section('Wiadomość po niemiecku',area('message','Skopiuj i wyślij samodzielnie',message))
        if action=='finder-save':
            n=collection_finder.save_selected(d.opportunities,f('rows'),f('as_of'),f('item_id'),int(f('quantity')),f('transport'),confirm())
            return '/search',f'Zapisane okazje: {n}; nie zakupiono',''
        if action=='capture-market':
            car=d.catalog.get(f('sku')) if f('sku') else None
            rows=browser_capture.parse(f('rows'),f('as_of'),car)
            result=section('Oferty',table(['Oferta','Format','Cena EUR','Dostawa EUR','Razem EUR','Dopasowanie'],[[link(r['url'],r['title']),E(r['kind']),E(r['price'] or 'Brak'),E(r['shipping'] or 'Brak'),E(r['total'] or 'Brak'),E(r['match']['status'] if r['match'] else 'Nie badano')] for r in rows]))
            eligible=[r for r in rows if car and car.confidence=='confirmed' and r['kind']=='fixed' and r['total'] is not None and r['match']['status']=='candidate']
            if eligible:
                hidden=''.join(f'<input type="hidden" name="{k}" value="{E(f(k))}">' for k in ('sku','as_of'))+f'<textarea hidden name="rows">{E(f("rows"))}</textarea>'
                body=hidden+''.join(check('selected',r['id']+' | '+r['title']+' | '+r['total']+' EUR',r['id']) for r in eligible)
                body+=inp('note','Potwierdzony stan, wariant i dowód',required=True)+check('confirmed','Sprawdziłem każdą wybraną ofertę, stan, walutę EUR, aktualność i ceny')
                result+=section('Zapisz tylko sprawdzone ceny ofertowe',self.form('capture-approve',body,'Zapisz wybrane ceny aktywne'))
            return '/buying-desk','Ręcznie dostarczone obserwacje, bez weryfikacji online',result
        if action=='capture-approve':
            n=capture_approval.store(d.comps,f('sku'),f('rows'),f('as_of'),many('selected'),f('note'),confirm())
            return '/buying-desk',f'Zapisano {n} cen aktywnych; żadnej sprzedaży',''
        if action=='capture-diff':
            rows=watch_diff.compare(f('old'),f('new'),f('old_on'),f('new_on'))
            labels={'newly_observed':'Nowo zaobserwowana','not_in_new_sample':'Brak w nowej próbce','review_changed_identity':'Zmieniony tytuł lub format','lower_total':'Spadek ceny z dostawą','higher_total':'Wzrost ceny z dostawą','same_total':'Bez zmian','not_comparable':'Nieporównywalne'}
            return '/buying-desk','Brak w próbce nie oznacza sprzedaży',section('Zmiany',table(['Oferta','Stan','Stara suma EUR','Nowa suma EUR','Zmiana EUR'],[[link(r['url'],r['title']),E(labels[r['state']]),E(r['old_total'] or 'Brak'),E(r['new_total'] or 'Brak'),E(r['delta'] if r['delta'] is not None else 'Brak')] for r in rows]))
        if action=='capture-buy':
            rows=purchase_ceiling.plan(int(f('quantity')),int(f('expected_sold')),f('gross'),f('purchase'),f('delivery'),f('travel'),f('other'),f('fee_percent'),f('fee_fixed_per_order'),f('packing_per_order'),f('outbound_per_order'),f('target_profit'),int(f('days')))
            return '/buying-desk','Scenariusz na własnych założeniach, nie wycena rynkowa',section('Porównanie zakupu',table(['Tryb','Gotówka na zakup EUR','Koszt sztuki EUR','Niesprzedane','Prognoza EUR','Maksymalna cena zakupu EUR'],[[E('Dostawa' if r['mode']=='delivery' else 'Odbiór'),E(r['cash_at_purchase_eur']),E(r['cost_per_acquired_eur']),E(r['unsold']),E(r['profit_eur']),E(r['max_purchase_eur'] or 'Cel niemożliwy')] for r in rows]))
        if action=='capture-pairs':
            names=many('_upload_names')
            if len(names)!=len(files):raise ValueError('Niezgodne nazwy i zdjęcia')
            packet=pair_review.prepare(f('mapping'),list(zip(names,files)))
            if f('rear_text'):packet['rear_codes']=pair_review.read_codes(packet,f('rear_text'))
            return 'download','',json.dumps(packet,ensure_ascii=False,indent=2).encode()
        if action=='capture-sheet':
            skus=f('skus').splitlines() or [c.sku for c in d.catalog.all()]
            return 'download-research','',research_sheet.build(d.catalog,d.comps,skus,f('as_of'))
        if action=='work-merge-market':
            car=d.catalog.get(f('sku')) if f('sku') else None
            r=market_union.merge(f('pages'),f('observed_at'),f('source'),car)
            if car:
                rows=[[link(x['url'],x['title']),E(x['kind']),E(x['asking'] or 'Brak'),E(x['total'] or 'Brak'),E(x['screen']['status']),E('Konflikt' if x['conflict'] else ', '.join(x['queries']))] for x in r['rows']]
                body=table(['Oferta','Format','Cena EUR','Z dostawą','Dopasowanie','Zapytania / konflikt'],rows)
            else:
                rows=lot_screen.triage(r['rows'],f('max_unit'));body=table(['Oferta','Liczba z tytułu (do kontroli)','Koszt sztuki EUR','Budżet'],[[link(x['url'],x['title']),E(x['quantity_hint'] or 'Brak'),E(x['unit_eur'] or 'Brak'),E('W budżecie' if x['within_budget'] is True else 'Poza' if x['within_budget'] is False else 'Nieznany')] for x in rows])
            return '/market-batch','Podgląd offline; ceny nie są sprzedażami',section('Scalone wyniki',f'<p>Źródło: {E(r["source"])}; zapytania: {r["queries"]}; konflikty: {r["conflicts"]}; odrzucone wiersze: {r["rejected"]}. Nie jest to cały rynek.</p>'+body)
        if action=='work-pair-import':
            checked(); names=many('_upload_names')
            if len(names)!=len(files):raise ValueError('Niezgodne nazwy i zdjęcia')
            rows=paired_import.pair_import(d.catalog,d.photos,f('observations'),f('mapping'),list(zip(names,files)),True)
            return '/market-batch',f'Dodano {len(rows)} niepotwierdzonych kandydatów',section('Nowe pary',table(['SKU','Model','Zdjęcia'],[[E(c.sku),E(c.name),self.photos(c)] for c in rows]))
        if action=='work-photo-export':return 'download-zip','',photo_export.prepare(d.catalog,d.photos,f('skus').splitlines())
        if action=='work-approved-prices':
            checked(); selected=many('selected_sku'); packet=[dict(sku=sku,price=f('price_'+sku),condition_note_de=f('note_'+sku),evidence_ids=json.loads(f('ids_'+sku))) for sku in selected] if selected else json.loads(f('approved')); rows=approved_prices.save(d.stock,d.comps,d.photos,packet,f('as_of'),True)
            return '/market-batch',f'Zapisano {len(rows)} lokalnych szkiców; bez publikacji',''
        if action=='work-reference':
            rows=variant_reference.lookup(f('casting'),color=f('color'),code=f('code'))
            return '/collection-research','Kandydaci, nie potwierdzenie',section('Warianty',table(['Model','Seria','Kolor','Rok / kod','Uwagi','Źródło'],[[E(r['casting']),E(r['series']+' '+r['series_no']),E(r['color']),E(r['year']+' / '+r['code']),E(r['note']),link(r['source'],'Katalog')] for r in rows]))
        if action=='work-photo-compare':
            if len(files)!=2:raise ValueError('Wybierz dokładnie dwa zdjęcia')
            r=photo_compare.compare(*files)
            return '/collection-research','Podobieństwo nie potwierdza wariantu',section('Porównanie zdjęć',table(['Parametr','Wynik'],[[E('Identyczne bajty'),E('Tak' if r['exact_bytes'] else 'Nie')],[E('Różnice układu (0 do 64)'),E(r['layout_distance'])],[E('Różnica kolorów (0 do 1)'),E(r['rgb_distance'])]]))
        if action=='work-photo-rank':
            if len(files)!=1:raise ValueError('Wybierz jedno zdjęcie')
            refs=[(r['code']+' | '+r['casting'],(variant_reference.ROOT/r['photo']).read_bytes()) for r in variant_reference.references() if r['photo']]
            rows=photo_compare.rank(files[0],refs)
            return '/collection-research','Ranking podobieństwa zdjęć, nie identyfikacja',section('Najbliższe obrazy referencyjne',table(['Kandydat','Identyczne bajty','Różnica układu','Różnica RGB'],[[E(r['label']),E('Tak' if r['exact_bytes'] else 'Nie'),E(r['layout_distance']),E(r['rgb_distance'])] for r in rows]))
        if action=='work-quick-evidence':
            csv_text=quick_evidence.packet(values(market_match.HEADER))
            return self.action('work-evidence-preview',{'as_of':[TODAY()],'evidence_csv':[csv_text]},[])
        if action=='work-collection-queue':
            rows=collection_research.queue(d.catalog,d.comps,f('skus').splitlines(),f('as_of'))
            return '/collection-research','Grupowanie tylko potwierdzonych wariantów i stanów',section('Kolejka',table(['SKU','Model','Sztuki','Sprzedaże','Brakuje dowodów','Szukaj'],[[E(r['sku']),E(r['name']),E(r['quantity']),E(r['sold'] if r['sold'] is not None else 'Niepotwierdzony'),E(r['missing'] if r['missing'] is not None else 'Ustal wariant'),link(r['query']['active'],'Oferty')+' · '+link(r['query']['sold'],'Sprzedane')] for r in rows]))
        if action=='work-price-proposals':
            rows=offer_pricing.proposals(d.catalog,d.comps,f('skus').splitlines(),f('as_of'))
            available={u['sku'] for u in d.stock.all() if u['status'] in ('stock','draft')}
            ready=[r for r in rows if r['price'] is not None and r['sku'] in available and d.catalog.get(r['sku']).photos]
            form_body=inp('as_of','Stan na dziś',f('as_of'),'date',True)
            for r in ready:
                sku=r['sku']; form_body+='<div class="draft">'+check('selected_sku',sku+' | '+(r['title'] or ''),sku)+self.photos(d.catalog.get(sku))+f'<p>Cena do zatwierdzenia: {E(r["price"])} EUR</p><input type="hidden" name="price_{E(sku)}" value="{E(r["price"])}"><input type="hidden" name="ids_{E(sku)}" value="{E(json.dumps(r["evidence_ids"]))}">'+area('note_'+sku,'Sprawdzony opis stanu po niemiecku')+'</div>'
            approval=section('Zatwierdź wybrane lokalne szkice',self.form('work-approved-prices',form_body+check('confirmed','Sprawdziłem każdą wybraną cenę, stan i zdjęcia'),'Zapisz lokalne szkice')) if ready else ''
            return '/collection-research','Propozycje, nie zapisano ani nie opublikowano ofert',approval+section('Propozycje ofert DE',table(['SKU','Tytuł i opis','Cena EUR','Zakres sprzedaży EUR','Liczba dowodów'],[[E(r['sku']),E(r['title'] or 'Za długi')+'<pre>'+E(r['description'])+'</pre>',E(r['price'] if r['price'] is not None else 'Brak danych'),E(str(r['price_low'])+' / '+str(r['price_high']) if r['price_low'] is not None else 'Brak'),E(r['sold_count'] if r['sold_count'] is not None else 'Brak') ] for r in rows]))
        if action=='work-search':
            rows=workbench.queries(**values(['casting','series','color','markings','code','year']))
            return '/workbench','Zapytania gotowe; nie pobrano wyników',section('Strategie wyszukiwania',table(['Powód','Fraza','Aktywne','Sprzedane'],[[E(r['reason']),E(r['query']),link(r['active'],'Otwórz'),link(r['sold'],'Otwórz')] for r in rows]))
        if action in ('work-ocr','work-ocr-import'):
            names=many('_upload_names')
            if len(names)!=len(files):raise ValueError('Brak nazw plików')
            if action=='work-ocr-import':checked()
            uploads=list(zip(names,files));rows=vision_local.native(uploads)
            if action=='work-ocr-import':
                from .ocr_batch95 import partition
                recognized,selected,missing=partition(rows,uploads)
                if recognized and (not missing or confirm('partial')):
                    added=workbench.import_observations(d.catalog,d.photos,json.dumps(recognized),selected,True)
                    skipped=section('Pominięte zdjęcia (nie zapisano)',table(['Plik','Powód','Odczyt'],[[E(r['observation']['file']),E(r['reason']),E(r['text'])] for r in missing])) if missing else ''
                    return '/workbench',f'Dodano {len(added)} kandydatów do katalogu (bez potwierdzenia wariantu); pominięto {len(missing)}',section('Nowe SKU',table(['SKU','Model','Zdjęcie'],[[E(c.sku),E(c.name),self.photos(c)] for c in added]))+skipped
            return '/workbench','Odczyt lokalny; niczego nie zapisano',section('Kandydaci OCR do sprawdzenia',table(['Plik','Kandydat','Uwagi','Odczyt'],[[E(r['observation']['file']),E(r['observation']['casting'] or 'Brak'),E(r['reason']),E(r['text'])] for r in rows])+area('candidate_json','Skopiuj i popraw JSON, następnie użyj importu z tymi samymi zdjęciami',json.dumps([r['observation'] for r in rows],ensure_ascii=False,indent=2)))
        if action.startswith('offer-analysis-'):
            from . import offer_analysis as oa, research_session as rs
            if action=='offer-analysis-create':
                if len(files)!=1:raise ValueError('Wybierz jedną sesję JSON')
                p=oa.create(f('rows'),f('item_id'),rs.load(files[0]),f('as_of'),int(f('quantity')) if f('quantity') else None,f('transport') or None,values([k for k,_ in COST_FIELDS]),int(f('days')),f('sell_percent'),f('discount_percent'),confirm())
            elif action=='offer-analysis-load':
                if len(files)!=1:raise ValueError('Wybierz jeden pakiet oferty JSON')
                p=oa.load(files[0])
            elif action=='offer-analysis-export':return 'download','',oa.export(oa.load(f('packet').encode()))
            else:raise ValueError('Nieznana akcja oferty')
            return '/lot-preview','Scenariusz lokalny; nie kupiono, nie odświeżono rynku',self.offer_analysis_view(p)
        if action.startswith('snapshot-'):
            from . import purchase_snapshot as ps
            if action=='snapshot-load':
                if len(files)!=1:raise ValueError('Wybierz jeden scenariusz')
                p=ps.load(files[0])
            else:
                p=ps.load(f('snapshot').encode())
                if action=='snapshot-export':return 'download','',ps.export(p)
                if action=='snapshot-refresh':p=ps.refresh(p,f('as_of'))
                else:raise ValueError('Nieznane działanie scenariusza')
            return '/lot-preview','Odtworzono lokalny scenariusz; bez aktualizacji rynku',self.purchase_snapshot_view(p)+self.session_work(p['session'],p['as_of'])
        if action.startswith('session-'):
            from . import research_session as rs,unowned_lot as u
            if action=='session-start':
                s=rs.start(u.load(f('lot').encode()),True);return '/lot-preview','Sesja robocza bez zapisu do magazynu',self.session_work(s,TODAY())
            if action=='session-load':
                if len(files)!=1:raise ValueError('Wybierz jeden plik sesji')
                return '/lot-preview','Wznowiono sesję',self.session_work(rs.load(files[0]),TODAY())
            s=rs.load(f('session').encode());asof=f('as_of');date.fromisoformat(asof)
            if action=='session-export':return 'download','',rs.export(s)
            if action=='session-csv':return 'download-research','',rs.export_tasks(s,asof)
            if action=='session-edit':return '/lot-preview','Najpierw pobierz poprzednią sesję',self.lot_edit(s['lot'],'<textarea name="session" hidden>'+E(rs.export(s).decode())+'</textarea><input type="hidden" name="as_of" value="'+E(asof)+'">')
            if action=='session-correct':
                checked();lot=u.load(f('lot').encode())
                for i,r in enumerate(lot['rows'],1):
                    for k in (*u.FIELDS,'status','duplicate_of'):
                        if len(many(f'r{i}_{k}'))!=1:raise ValueError('Brak pola rozstrzygnięcia')
                        r[k]=f(f'r{i}_{k}')
                s,changes=rs.correction(s,lot,True)
                return '/lot-preview','Korekta; zachowaj poprzednią sesję',section('Zmiany',table(['Kod','Decyzja'],[[E(c['code']),E({'removed_report':'Odłączono niezgodny raport','retained_report':'Zachowano zgodny raport','new_task':'Nowe zadanie'}[c['action']])] for c in changes]))+self.session_work(s,asof)
            if action=='session-date':return '/lot-preview','Przeliczono aktualność',self.session_work(s,asof)
            key=f('task')
            if action=='session-preview':
                raw=f('research_text');r=rs.preview(s,key,raw)
                body='<textarea name="session" hidden>'+E(rs.export(s).decode())+'</textarea><input type="hidden" name="as_of" value="'+E(asof)+'"><input type="hidden" name="task" value="'+E(key)+'"><textarea name="research_text" hidden>'+E(raw)+'</textarea>'
                body+=table(['Wybór','Tytuł','EUR','Sztuki','Data','Uwagi'],[[check('row','Wybierz',str(x['index'])) if not x['blocked'] else 'Wykluczono']+[E(x[k]) for k in ('title','price','quantity','last_sale')]+[E('; '.join(x['reasons']) or x['assessment'])] for x in r['rows']])
                body+=check('confirmed','Sprawdziłem wariant, stan i wybrane ceny')
                if key in s['reports']:body+=check('replace','Potwierdzam wymianę poprzedniego raportu (zachowaj poprzedni plik sesji)')
                return '/lot-preview','Filtry DE: '+('tak' if r['germany_only'] else 'niepotwierdzone'),section('Sprawdź wiersze',self.form('session-compare' if key in s['reports'] else 'session-record',body,'Porównaj z poprzednim raportem' if key in s['reports'] else 'Zapisz w sesji i przejdź dalej'))+self.session_work(s,asof)
            if action=='session-compare':
                c=rs.compare(s,key,f('research_text'),many('row'),asof,confirm())
                h='<textarea name="session" hidden>'+E(rs.export(s).decode())+'</textarea><input type="hidden" name="as_of" value="'+E(asof)+'"><input type="hidden" name="task" value="'+E(key)+'"><textarea name="research_text" hidden>'+E(f('research_text'))+'</textarea>'+''.join('<input type="hidden" name="row" value="'+E(x)+'">' for x in many('row'))
                result=table(['Parametr','Dotychczas','Propozycja'],[[E('EUR/szt.'),E(c['previous']['estimate'] or c['previous']['reason']),E(c['proposed']['estimate'] or c['proposed']['reason'])],[E('Suma częściowa EUR'),E(c['previous_subtotal']),E(c['proposed_subtotal'])]])
                return '/lot-preview','Porównanie bez zapisu',section('Wymiana raportu',result+'<p>Wspólne wiersze: '+E(c['overlap'])+'. Nie sumujemy raportów.</p>'+self.form('session-record',h+check('confirmed','Sprawdziłem nowe wiersze')+check('replace','Potwierdzam wymianę'),'Zastąp raport'))+self.session_work(s,asof)
            if action=='session-record':s=rs.record(s,key,f('research_text'),many('row'),confirm(),confirm('replace'))
            elif action=='session-discard':s=rs.discard(s,key,confirm())
            elif action=='session-defer':s=rs.defer(s,key,f('reason'))
            elif action=='session-reopen':s=rs.reopen(s,key,confirm())
            elif action=='session-forecast':
                costs=Costs(f('purchase'),f('inbound'),*(f(k) for k,_ in COST_FIELDS))
                from . import purchase_snapshot as ps
                packet=ps.create(s,asof,costs,int(f('days')),f('sell_percent'),f('discount_percent'),confirm())
                return '/lot-preview','Niezweryfikowany scenariusz',self.purchase_snapshot_view(packet)+self.session_work(s,asof)
            else:raise ValueError('Nieznane działanie sesji')
            return '/lot-preview','Zaktualizowano sesję roboczą; pobierz JSON przed zamknięciem',self.session_work(s,asof)
        if action.startswith('lot-') and action not in ('lot-draft',):
            from . import unowned_lot as u
            if action=='lot-load':
                if len(files)!=1:raise ValueError('Wybierz jeden arkusz JSON')
                lot=u.load(files[0]);return '/lot-preview','Arkusz roboczy; bez zapisu',self.lot_edit(lot)
            if action=='lot-from-ocr':
                # The form carries only provisional OCR rows; it cannot confirm identity.
                lot=u.draft(u.load(f('ocr_rows').encode()));return '/lot-preview','Kandydaci; sprawdź każdą sztukę',self.lot_edit(lot)
            lot=u.load(f('lot').encode());u.validate(lot)
            hidden=f'<textarea name="lot" hidden>{E(u.encode(lot).decode())}</textarea>'
            if action=='lot-edit':return '/lot-preview','Korekta bez zapisu',self.lot_edit(lot)
            if action=='lot-save':return 'download','',u.encode(lot)
            if action=='lot-queue':
                checked()
                for i,r in enumerate(lot['rows'],1):
                    for k in (*u.FIELDS,'status','duplicate_of'):
                        if len(many(f'r{i}_{k}'))!=1:raise ValueError('Brak pola rozstrzygnięcia')
                        r[k]=f(f'r{i}_{k}')
                return '/lot-preview','Sprawdzone przez użytkownika; bez przyjęcia na magazyn',self.lot_work(lot)
            if action=='lot-research':
                raw=f('research_text');sku=f('sku');r=u.research(lot,sku,raw)
                body=hidden+f'<input type="hidden" name="sku" value="{E(sku)}"><textarea name="research_text" hidden>{E(raw)}</textarea>'
                body+=table(['Wybór','Tytuł','EUR','Sztuki','Data','Uwagi'],[[check('row','Wybierz',str(x['index'])) if not x['blocked'] else 'Wykluczono']+[E(x[k]) for k in ('title','price','quantity','last_sale')]+[E('; '.join(x['reasons']) or x['assessment'])] for x in r['rows']])
                body+=check('confirmed','Sprawdziłem zdjęcia, dokładny wariant, stan oraz ceny wszystkich wybranych pozycji')
                return '/lot-preview','Wiersze do ręcznej selekcji; filtry DE: '+('tak' if r['germany_only'] else 'niepotwierdzone'),section('Sprzedaże do sprawdzenia',self.form('lot-report',body,'Pobierz raport JSON'))+self.lot_work(lot)
            if action=='lot-report':return 'download','',u.encode(u.report(lot,f('sku'),f('research_text'),many('row'),confirm()))
            if action=='lot-estimate':
                costs=Costs(f('purchase'),f('inbound'),*(f(k) for k,_ in COST_FIELDS))
                out=u.forecast(lot,files,f('as_of'),confirm(),costs,int(f('days')),f('sell_percent'),f('discount_percent'));r=out['coverage'];p=out['forecast']
                pairs=[('Wycenione odrębne sztuki',f'{r["priced"]}/{r["total"]}'),('Nierozstrzygnięte wycinki',r['unresolved']),('Wykluczone ujęcia',r['excluded']),('Suma wyłącznie wycenionych EUR',r['subtotal']),('Założona sprzedaż sztuk',out['assumed_sold']),('Zysk przed podatkiem EUR',p['profit_before_tax_eur']),('Pułap ceny zakupu EUR','Brak danych' if not r['priced'] else p['max_purchase_eur'] if p['max_purchase_eur'] is not None else 'Cel nieosiągalny')]
                return '/lot-preview','Niezweryfikowany scenariusz; bez zakupu',section('Wynik',('<p>Brak pełnej wartości kolekcji. Pułap dotyczy tylko dostępnych cen i założeń.</p>' if not r['complete'] else '<p>Wszystkie odrębne pozycje mają roboczy szacunek.</p>')+table(['Parametr','Wynik'],[[E(k),E(v)] for k,v in pairs])+table(['Model','Kod','EUR','Braki'],[[E(x[k] if x[k] is not None else 'Brak') for k in ('name','code','estimate','reason')] for x in r['rows']]))+self.lot_work(lot)
            raise ValueError('Nieznane działanie kolekcji')
        if action=='lot-draft':
            from .group_batch_review import batch
            from .unowned_lot import draft
            checked();return '/lot-preview','Kandydaci OCR; bez zapisu',self.lot_edit(draft(batch(files)['rows']))
        if action=='work-group-batch':
            from .group_batch_review import batch
            from .group_search import csv_bytes
            checked();return 'download-research','',csv_bytes(batch(files)['rows'])
        if action=='work-group-hint':
            from .group_layout_hint import propose,preview
            from hashlib import sha256
            from base64 import b64encode
            if len(files)!=1:raise ValueError('Wybierz jedno zdjęcie')
            text=f('layout') or propose(files[0])['layout'];digest=sha256(files[0]).hexdigest()
            if f('source_sha256') and f('source_sha256')!=digest:raise ValueError('Wybierz zdjęcie zgodne z podglądem')
            png=b64encode(preview(files[0],text)).decode('ascii')
            body='<img alt="Proponowane granice kart" style="max-width:100%;height:auto" src="data:image/png;base64,'+png+'">'
            fields2='<label>Wybierz ponownie to samo zdjęcie<input type="file" name="photo" accept="image/jpeg,image/png,image/webp" required></label>'+area('layout','Układ do korekty',text)+f'<input type="hidden" name="source_sha256" value="{digest}">'
            fixed=fields2+f'<input type="hidden" name="layout_sha256" value="{sha256(text.encode()).hexdigest()}">'
            return '/workbench','Propozycja, sprawdź wszystkie granice',section('Podgląd i korekta',body+self.form('work-group-direct',fixed+check('confirmed','Sprawdziłem granice po ostatniej zmianie; warianty i liczba fizycznych sztuk niepotwierdzone')+check('csv','Pobierz CSV zapytań'),'Odczytaj bez ręcznego ZIP',True)+self.form('work-group-hint',fields2,'Pokaż poprawiony podgląd',True))
        if action=='work-group-direct':
            from hashlib import sha256
            from .group_packet import build
            if len(files)!=1 or sha256(files[0]).hexdigest()!=f('source_sha256'):raise ValueError('Wybierz zdjęcie zgodne z podglądem')
            if sha256(f('layout').encode()).hexdigest()!=f('layout_sha256'):raise ValueError('Po zmianie układu ponownie pokaż podgląd')
            checked();files=[build(files[0],f('layout'))];action='work-group-review'
        if action in ('work-group-split','work-group-review'):
            if len(files)!=1:raise ValueError('Wybierz jeden plik')
            if action=='work-group-split':
                from .group_packet import build
                return 'download-zip','',build(files[0],f('layout'))
            checked()
            from .group_review import review
            from .group_search import sheet,csv_bytes
            report=review(files[0]);rows=sheet(report)
            if confirm('csv'):return 'download-research','',csv_bytes(rows)
            return '/workbench','Kandydaci z wycinków, bez zapisu',section('Wyniki zdjęcia zbiorczego',f'<p>Nazwy: {report["recognized"]} / {report["regions"]}. Liczba fizycznych sztuk niepotwierdzona.</p>'+table(['Wycinek','Model','Seria','Kody kandydatów','Zapytanie','Aktywne / sprzedane','Uwagi','Odczyt OCR'],[[E(r[k]) for k in ('region','model','series','candidate_codes','query')]+[(link(r['active'],'Aktywne')+' · '+link(r['sold'],'Sprzedane')) if r['query'] else 'Brak',E(r['status']),E(o['ocr'])] for r,o in zip(rows,report['rows'])])+self.form('lot-from-ocr',f'<textarea name="ocr_rows" hidden>{E(json.dumps(rows,ensure_ascii=False))}</textarea>','Przejdź do kolekcji przed zakupem'))
        if action=='product-research-purchase':
            from .portfolio_purchase import plan
            costs=Costs(f('purchase'),f('inbound'),*(f(k) for k,_ in COST_FIELDS))
            result=plan(d.catalog,[v.strip() for v in f('skus').splitlines() if v.strip()],files,f('as_of'),confirm(),costs,int(f('days')),f('sell_percent'),f('discount_percent'));p=result['forecast'];r=result['coverage']
            pairs=[('Pokrycie cen',f'{r["priced"]}/{r["total"]}'),('Sztuki bez ceny',result['unpriced']),('Zakładana sprzedaż',result['assumed_sold']),('Pozostałe sztuki',result['not_sold']),('Przychód EUR',p['gross_eur']),('Zysk przed podatkiem EUR',p['profit_before_tax_eur']),('Maks. cena zakupu EUR',p['max_purchase_eur'] if p['max_purchase_eur'] is not None else 'Cel nieosiągalny')]
            return '/market-research','Scenariusz niezweryfikowany; bez zakupu i zapisu',section('Opłacalność z dostępnych cen',table(['Parametr','Wynik'],[[E(k),E(v)] for k,v in pairs])+('<p>Brak pełnej wyceny kolekcji.</p>' if not r['complete'] else ''))
        if action=='product-research-portfolio':
            from . import research_portfolio as rp
            r=rp.portfolio(d.catalog,[v.strip() for v in f('skus').splitlines() if v.strip()],files,f('as_of'),confirm())
            if confirm('csv'):return 'download-research','',rp.export_csv(r)
            info=f'<p>Szacunek niezweryfikowany: {E(r["priced"])} / {E(r["total"])} sztuk. Suma TYLKO wycenionych: {E(r["subtotal"])} EUR. '+('Wszystkie pozycje mają roboczy szacunek.' if r['complete'] else 'Brak pełnej wartości kolekcji.')+'</p>'
            return '/market-research','Scenariusz, nie potwierdzona wycena. Bez zapisu.',section('Pokrycie cen kolekcji',info+table(['SKU','Model','Kod','Szacunek EUR','Raport SKU','Braki'],[[E(x[k] if x[k] is not None else 'Brak') for k in ('sku','name','code','estimate','source_sku','reason')] for x in r['rows']]))
        if action in ('product-research-clip','product-research-review','product-research-export'):
            from . import product_research_review as pr
            car=d.catalog.get(f('sku')) if f('sku') else None
            raw=f('research_text');code=f('code')
            if action=='product-research-clip':
                r=pr.prepare(raw,code,car)
                info=table(['Parametr','Wynik'],[[E(k),E(v)] for k,v in [('Kraj kupującego',r['buyer']),('Kraj sprzedawcy',r['seller']),('Rynek tylko DE','Tak' if r['germany_only'] else 'Niepotwierdzony'),('Strona',r['page']),('Wiersze',len(r['rows'])),('Sztuki z wierszy',r['quantity']),('Średnia strony EUR (różne warianty)',r['page_average']),('Do ręcznej selekcji',r['selectable'])]])
                hidden=lambda k,v:f'<input type="hidden" name="{E(k)}" value="{E(v)}">'
                body=hidden('sku',r['sku'])+hidden('code',r['code'])+f'<textarea name="research_text" hidden>{E(raw)}</textarea>'
                body+=table(['Wybór','Tytuł','Średnia EUR','Dostawa EUR','Sztuki','Obrót EUR','Format','Ostatnia sprzedaż','Uwagi'],[[check('row','Wybierz',str(x['index'])) if not x['blocked'] else 'Wykluczono']+[E(x[k]) for k in ('title','price','shipping','quantity','revenue','format','last_sale')]+[E('; '.join(x['reasons']) or x['assessment'])] for x in r['rows']])
                body+=check('confirmed','Sprawdziłem zdjęcia, dokładny wariant, stan i ceny wybranych pozycji')
                return '/market-research','Podgląd Produktrecherche; niczego nie zapisano. Brak identyfikatorów ofert.',section('Dane strony',info)+section('Wiersze sprzedaży',self.form('product-research-review',body,'Oblicz średnią wybranych'))
            report=pr.reviewed(raw,code,car,many('row'),confirm())
            if action=='product-research-export':return 'download','',pr.export_report(report)
            info=table(['Parametr','Wynik'],[[E(k),E(v)] for k,v in [('Wybrane wiersze',report['row_count']),('Sztuki wg tabeli',report['quantity']),('Średnia ważona ceny EUR',report['weighted_mean_item_eur']),('Średnia ważona dostawy EUR',report['weighted_mean_shipping_eur']),('Najniższa średnia wiersza EUR',report['min_row_mean_eur']),('Najwyższa średnia wiersza EUR',report['max_row_mean_eur']),('Kraj kupującego',report['buyer']),('Kraj sprzedawcy',report['seller'])]])
            body=f'<textarea name="research_text" hidden>{E(raw)}</textarea>'+''.join(f'<input type="hidden" name="{E(k)}" value="{E(v)}">' for k,v in [('sku',report['sku']),('code',report['code']),('confirmed','yes')]+[('row',i) for i in many('row')])
            return '/market-research','Wybrane agregaty; nie zapisano do wyceny ani magazynu.',section('Analiza wybranych pozycji',info+'<p>'+E(report['warning'])+'</p>'+self.form('product-research-export',body,'Pobierz raport JSON'))
        if action=='work-sold-review':
            rows=sold_review90.review(d.catalog.get(f('sku')),f('sold_text'),f('as_of'))
            return '/market-research','Podgląd tekstu, bez zapisu dowodów',section('Pokrycie kart według regionu',table(['Region','Karty','Widoczne ceny','Nieznana cena','Możliwe duplikaty','Odrzucone'],[[E(k),*[E(r[x]) for x in ('cards','visible','unknown','duplicates','rejected')]] for k,r in sold_review90.summarize_review(rows).items()]))+section('Widoczne ceny (niezweryfikowane)',table(['Data','Tytuł','Widoczna EUR','Cena sprzedaży widoczna EUR','Dostawa EUR','Region','Ocena tytułu','Uwagi'],[[E(r[k] if r[k] is not None else 'Brak') for k in ('date','title','displayed_eur','sale_price_eur','shipping_eur','region','match','reason')] for r in rows]))
        if action=='work-screen':
            car=d.catalog.get(f('sku'));r=market_match.screen(car,f('title'))
            return '/market-research','Kontrola tekstowa; brak automatycznego zatwierdzenia',section(car.sku,table(['Wynik','Uzasadnienie'],[[E({'reject':'Odrzuć','candidate':'Kandydat','review':'Wymaga danych'}[r['status']]),E('; '.join(r['reasons']) or 'Sprawdź zdjęcie, stan i źródło')]]))
        if action in ('work-evidence-preview','work-evidence-save'):
            if action=='work-evidence-save':
                checked();n=market_match.approved_import(d.comps,f('evidence_csv'),f('as_of'),True)
                return '/market-research',f'Zapisano {n} ręcznie potwierdzonych dowodów',''
            rows=market_match.batch_preview(d.catalog,f('evidence_csv'),f('as_of'))
            result=section('Wynik przeglądu',table(['SKU','Źródło','Typ','Cena EUR','Dostawa EUR','Kandydat','Zapis możliwy'],[[E(r['row']['sku']),link(r['row']['url'],r['id']),E(r['row']['kind']),E(r['row']['price'] or 'Nieznana'),E(r['row']['shipping'] or 'Nieznana'),E(r['match']['status']+' '+ '; '.join(r['match']['reasons'])), 'Tak, po sprawdzeniu' if r['eligible'] else 'Nie'] for r in rows]))
            if all(r['eligible'] for r in rows):result+=section('Zapis po ręcznym sprawdzeniu',self.form('work-evidence-save',inp('as_of','Stan na dzień',f('as_of'),'date',True)+area('evidence_csv','Sprawdzona partia',f('evidence_csv'))+check('confirmed','Potwierdzam dokładny wariant, stan, rzeczywiste źródło i cenę każdego wiersza'),'Zapisz dowody lokalnie'))
            return '/market-research','Podgląd, niczego nie zapisano',result
        if action in ('work-manifest','work-import'):
            names=many('_upload_names')
            if len(names)!=len(files):raise ValueError('Brak nazw plików')
            uploads=list(zip(names,files))
            if action=='work-manifest':return 'download','',json.dumps(workbench.manifest(uploads),ensure_ascii=False,indent=2).encode()
            checked();rows=workbench.import_observations(d.catalog,d.photos,f('observations'),uploads,True)
            return '/workbench',f'Dodano {len(rows)} kandydatów do katalogu',section('Nowe SKU',table(['SKU','Model','Zdjęcie'],[[E(c.sku),E(c.name),self.photos(c)] for c in rows]))
        if action=='work-value':
            costs=Costs(**values(['purchase','inbound']+[k for k,_ in COST_FIELDS]));out=workbench.price_coverage(d.catalog,d.comps,f('skus').splitlines(),f('as_of'),costs,int(f('days')))
            result=section('Pokrycie cen',f'<p>Wycenione: {out["priced"]} / {out["total"]}. Suma wycenionych pozycji: {E(out["known_subtotal_eur"])} EUR (nie wartość całości).</p>'+table(['SKU','Model','Oferty','Sprzedaże','Mediana EUR','Uwagi'],[[E(r[k] if r[k] is not None else 'Brak') for k in ('sku','name','active','sold','estimate','reason')] for r in out['rows']])+('<p>Brak pełnej prognozy: za mało danych.</p>' if out['forecast'] is None else table(['Wynik prognozy','EUR'],[[E('Zysk przed podatkiem'),E(out['forecast']['profit_before_tax_eur'])],[E('Maksymalny zakup'),E(out['forecast']['max_purchase_eur'])]])))
            return '/workbench','Prognoza, nie potwierdzony zysk',result
        if action=='work-drafts':
            rows=workbench.listing_previews(d.catalog,f('skus').splitlines())
            return '/workbench','Podgląd do weryfikacji, nie zapisano szkiców',section('Niemieckie propozycje',table(['SKU','Tytuł','Opis','Cena','Zdjęcia'],[[E(r['sku']),E(r['title'] or 'Wymaga skrócenia'),'<pre>'+E(r['description'])+'</pre>','Do ustalenia',self.photos(d.catalog.get(r['sku']))] for r in rows]))
        if action=='print-labels':return '/labels','Drukuj z menu przeglądarki',section('Etykiety',('<p><b>TRYB PRÓBNY: NIE UŻYWAJ DO SPRZEDAŻY</b></p>' if d.trial else '')+print_labels.render(d.locations,many('skus')))
        if action=='dispatch-sent':
            checked();d.dispatch.mark_sent(f('line_id'),f('sent_on'),True);return '/dispatch','Zapisano faktyczną wysyłkę',''
        if action=='dispatch-package':
            checked();d.dispatch.mark_package(f('package_id'),many('lines'),f('sent_on'),True);return '/dispatch','Zapisano wspólną paczkę',''
        if action=='dispatch-correct':
            checked();d.dispatch.correct(f('event_id'),f('line_id'),f('new_date'),f('reason'),True);return '/dispatch','Zapisano korektę wysyłki',''
        if action=='stocktake':
            checked();out=stocktake.compare(d.locations,f('location'),f('scans'));return '/stocktake','Porównanie bez zmiany magazynu',section('Różnice',pretty(out))
        if action=='restore-local':
            checked();out=gui_backup.restore_local(d.root,f('backup'),f('sha256'),True);return '/quality','Odtworzono do osobnego katalogu, bez aktywacji',section('Wynik odtworzenia',pretty(out))
        if action=='assign-location':
            checked();d.locations.assign(many('skus'),f('location'),True);return '/locations','Zapisano fizyczne miejsce',''
        if action=='local-backup':
            checked();out=gui_backup.create(d.root,True);return '/quality','Kopia lokalna (sprawdź kompletność)',section('Wynik kopii',pretty(out))
        if action=='browse-plan':
            from .browse_live import plan
            out=plan(f('profile'),f('maximum'),f('extra'),int(f('limit')),int(f('pages')))
            return '/browse-preview','Plan bez wysyłania zapytań',section('Plan i liczba wywołań',pretty({'calls':len(out),'requests':out,'network':False}))
        if action in ('browse-spec','browse-compare','browse-lot'):
            spec=browse_preview.request_spec(f('query'),f('maximum'),f('mode'),int(f('limit')),int(f('offset')))
            if action=='browse-spec':return '/browse-preview','Żądanie przygotowane, niewysłane',section('Specyfikacja',pretty(spec))
            snap=browse_preview.snapshot(f('payload'),spec,f('observed_at'),f('source'))
            if action=='browse-lot':
                checked();matches=[o for o in snap.offers if o.item_id==f('item_id')]
                if len(matches)!=1:raise ValueError('Nie znaleziono jednoznacznego ID')
                out=browse_preview.lot_preview(matches[0],int(f('quantity')),f('inbound'),f('gross'),f('fee_percent'),f('packing_per_order'),f('other'),f('fee_fixed_per_order'),f('outbound_per_order'),f('target_profit'),int(f('days')))
                return '/browse-preview','Prognoza, bez zapisu. Źródło: '+snap.source,section('Wynik prognozy',pretty(out))
            rows=[[E(o.item_id),E(o.title) if snap.source=='synthetic' else link(o.url,o.title),E(o.kind),E(o.asking if o.asking is not None else 'Brak'),E(o.bid if o.bid is not None else 'Brak'),E(o.shipping if o.shipping is not None else 'Nieznana')] for o in snap.offers]
            out=section('Podgląd aktywnych ofert EUR | '+snap.source,table(['ID','Tytuł','Format','Kup teraz','Licytacja','Dostawa'],rows)+pretty({'total_reported':snap.total_reported,'rejected':snap.rejected}))
            if f('old_payload') or f('old_at'):
                old=browse_preview.snapshot(f('old_payload'),spec,f('old_at'),f('source'));out+=section('Zmiany tej samej strony, bez wnioskowania o sprzedaży',pretty(browse_preview.changes(old,snap)))
            return '/browse-preview','Podgląd nie zapisuje danych',out
        if action in ('mass-receive','mass-simple'):
            checked();raw=f('rows')
            if action=='mass-simple':
                buf=io.StringIO();w=csv.writer(buf,delimiter=';');w.writerow(mass_intake.HEADER);w.writerow([f('expected'),f('name'),f('source')]+['']*9);raw=buf.getvalue()
            out=mass_intake.receive(d.stock,raw,**values(['lot_id','source','purchased_on','purchase','inbound','other']),expected=int(f('expected')),confirmed=True);return '/stock',f"Przyjęto {out['quantity']} sztuk",''
        if action=='save-one-lot':
            items={c.sku:int(f('qty_'+c.sku) or 0) for c in d.catalog.all() if c.confidence=='confirmed'};items={k:v for k,v in items.items() if v}
            l=Lot(**values(['lot_id','title','url','observed_on','purchase','inbound']),quantity=int(f('quantity')),items=items);d.opportunities.add(json.dumps([asdict(l)]));return '/search','Zapisano okazję',''
        if action=='save-lots':return '/search',f"Zapisano {d.opportunities.add(f('rows'))} okazji",''
        if action=='remove-lot':checked();d.opportunities.delete(f('lot_id'),True);return '/search','Usunięto z listy',''
        if action=='rank-lots':
            costs=Costs(purchase='0',inbound='0',**values([k for k,_ in COST_FIELDS]));out=d.opportunities.evaluate(d.comps,costs,f('as_of'),int(f('days')),f('buyer_shipping'))
            rows=[[E(r['lot_id']),E(r['quantity']),E(r['forecast']['conservative']['profit_before_tax_eur']) if r['forecast'] else 'Brak wyceny',E('; '.join(r['missing']))] for r in out['ranked']+out['unranked']]
            return '/search','Ranking prognoz, nie rzeczywiste zyski',section('Ranking według ostrożnego zysku EUR',table(['ID','Sztuki','Zysk EUR','Braki'],rows)+pretty(out))
        if action=='import-comps':checked();return '/prices',f"Zapisano {price_import.store(d.comps,f('rows'),f('as_of'),True)} porównań",''
        if action=='suggest-model':
            out=candidates.suggest(d.catalog,f('sku'),values(candidates.KEYS));return '/catalog','Kandydaci lokalni, bez potwierdzenia',section('Porównaj warianty',pretty(out)+link(out['active_url'],'Aktywne oferty')+' · '+link(out['sold_url'],'Sprzedane, cena może być nieznana'))
        if action=='photo-batch':
            checked();out=photo_batch.append_batch(d.stock,d.photos,photo_batch.map_files(f('mapping'),many('_upload_names')),files,True);return '/queue',f"Dodano {out['photos']} zdjęć do {out['units']} sztuk",''
        if action=='partial-profit':
            costs=Costs(**values(['purchase','inbound']+[k for k,_ in COST_FIELDS]));out=partial_profit.forecast(costs,int(f('quantity')),[int(x.strip()) for x in f('sold_counts').split(',')],f('gross'),int(f('days')));return '/prices','Prognoza odzyskania gotówki, nie rzeczywisty zysk',section('Scenariusze częściowej sprzedaży',pretty(out))
        if action=='add-car': dcar=add_car(d.catalog,d.photos,values(FIELDS),files,confirm());return '/catalog','Dodano '+dcar.sku,''
        if action=='review-car': checked();review_car(d.stock,f('sku'),values([k for k in FIELDS if k!='sku']),'CONFIRM_MANUAL_REVIEW');return '/catalog','Zapisano ręczne potwierdzenie',''
        if action=='attach': attach_photos(d.stock,f('sku'),d.photos,files);return '/catalog','Zdjęcia zapisane; ponów ręczny przegląd',''
        if action=='receive':d.stock.receive(**values(['lot_id','source','purchased_on','purchase','inbound','other']),skus=many('skus'));return '/stock','Przyjęto kolekcję',''
        if action=='comp':
            checked(); c=d.catalog.get(f('sku'));d.comps.add_many([Comp(**values(['record_id','sku','kind','item_price','shipping','event_date','source_url','evidence','source_note']),currency='EUR',match_key=c.match_key())]);return '/prices','Zapisano porównanie',''
        if action=='compare': return '/prices','Porównanie ręcznych danych',section('Wynik porównania',pretty(d.comps.summarize(f('sku'),f('as_of'))))
        if action in ('value-lot','calculate'):
            costs=Costs(**values(['purchase','inbound']+[k for k,_ in COST_FIELDS])); n=int(f('quantity')); days=int(f('days'))
            if not 1<=n<=10000:raise ValueError('Liczba sztuk 1 do 10000')
            if action=='calculate': out=evaluate(costs,[f('gross')]*n,days)
            else:
                items={c.sku:int(f('qty_'+c.sku) or 0) for c in d.catalog.all()};items={k:v for k,v in items.items() if v}; lot=Lot(**values(['lot_id','title','url','observed_on','purchase','inbound']),quantity=n,items=items);out=assess(lot,d.catalog,d.comps,costs,TODAY(),days,buyer_shipping=f('buyer_shipping'))
            return '/prices','Prognoza, nie potwierdzony zysk',section('Wynik wyceny',table(['Parametr','Wynik'],[[E(l),E(out[k] if out[k] is not None else 'Brak')] for l,k in [('Przychód EUR','gross_eur'),('Prowizje EUR','fee_eur'),('Pozostałe koszty EUR','other_costs_eur'),('Zakup EUR','purchase_eur'),('Zysk przed podatkiem EUR','profit_before_tax_eur'),('Próg rentowności EUR','break_even_gross_conservative_eur'),('Maksymalna cena zakupu EUR','max_purchase_eur'),('ROI %','roi_percent')]])+'<details><summary>Dane techniczne</summary>'+pretty(out)+'</details>')
        if action=='batch': prepare(d.stock,[dict(sku=s,price=f('price_'+s),price_source=f('source_'+s),condition_note_de=f('note_'+s),reviewed=confirm('review_'+s)) for s in many('skus')]);return '/drafts','Zapisano szkice lokalne',''
        if action=='export':return 'download','',review_bytes(d.stock,many('skus'))
        if action=='listed':checked();d.stock.record_listed(**values(['sku','listing_id','listed_on']),confirmation='RECORD_EXISTING_LISTING');return '/drafts','Zapisano istniejącą ofertę',''
        if action=='sale':checked();d.monitor.sale(**values(['line_id','sku','sold_on','source','item_revenue','buyer_shipping','fees','shipping','packing','other']),confirmation='RECORD_ACTUAL_SALE');return '/sales','Zapisano sprzedaż',''
        if action=='observe':d.monitor.observe_listing(**values(['observation_id','sku','observed_on','source','item_price','shipping']));return '/sales','Zapisano obserwację',''
        if action=='adjust':checked();d.monitor.adjustment(**values(['adjustment_id','line_id','event_on','source','refund','fee_credit','other']));return '/sales','Zapisano korektę',''
        if action=='withdraw':checked();d.corrections.withdraw(**values(['event_id','sku','event_on','source']),confirmation='CONFIRM_ALREADY_WITHDRAWN');return '/sales','Sztuka wróciła do magazynu',''
        if action=='return':checked();d.corrections.returned(**values(['event_id','line_id','new_sku','event_on','source']),confirmation='CONFIRM_POSSESSION_FULL_REFUND');return '/sales','Zwrócona sztuka zapisana pod nowym SKU',''
        raise ValueError('Nieznana czynność')

class LocalServer(HTTPServer):
    def __init__(self,db,photos,port=0,trial=False):
        self.db_path=db;self.photo_dir=photos;self.trial=trial;self.csrf=secrets.token_urlsafe(32);super().__init__(('127.0.0.1',port),Handler);self.authority=f'127.0.0.1:{self.server_port}';self.url='http://'+self.authority
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass # Do not log business data or form content.
    def send_body(self,body,status=200,ctype='text/html; charset=utf-8',download=False):
        self.send_response(status);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY');self.send_header('Cross-Origin-Resource-Policy','same-origin');self.send_header('Referrer-Policy','same-origin');self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        if download:self.send_header('Content-Disposition','attachment; filename="'+(('jarvis-research.csv' if download=='research' else 'jarvis-ledger.csv') if ctype.startswith('text/csv') else 'jarvis-photos.zip' if ctype=='application/zip' else 'jarvis-local-review.json')+'"')
        self.end_headers();self.wfile.write(body)
    def allowed(self): return self.headers.get('Host')==self.server.authority
    def do_GET(self):
        if not self.allowed():return self.send_body(b'Invalid Host',403,'text/plain')
        p=urlsplit(self.path)
        if p.path.startswith('/photo/'):
            name=p.path[7:];root=Path(self.server.photo_dir).resolve();path=root/name
            if not re.fullmatch(r'[a-f0-9]{64}\.(jpg|png|webp)',name) or not path.is_file() or path.is_symlink():return self.send_body(b'Not found',404,'text/plain')
            return self.send_body(path.read_bytes(),ctype={'jpg':'image/jpeg','png':'image/png','webp':'image/webp'}[name.rsplit('.',1)[1]])
        if p.path=='/ledger.csv':
            d=Data(self.server.db_path,self.server.photo_dir,self.server.trial)
            try:
                params=parse_qs(p.query); body=ledger_export.export(d.catalog.db,params['start'][0],params['end'][0],d.trial);return self.send_body(body,ctype='text/csv; charset=utf-8',download=True)
            except (ValueError,TypeError,KeyError,sqlite3.Error) as e:return self.send_body(E(e).encode(),400)
            finally:d.close()
        if p.path not in NAV:return self.send_body(b'Not found',404,'text/plain')
        d=Data(self.server.db_path,self.server.photo_dir,self.server.trial)
        try: params={k:v[0] for k,v in parse_qs(p.query,keep_blank_values=True).items()}; self.send_body(UI(d,self.server.csrf).page(p.path,params,message=params.get('message','')))
        except (ValueError,TypeError,KeyError,sqlite3.Error) as e:self.send_body(E(e).encode(),400)
        finally:d.close()
    def do_POST(self):
        if not self.allowed() or self.headers.get('Origin') not in (None,self.server.url) or self.headers.get('Sec-Fetch-Site') not in (None,'same-origin','none'):return self.send_body(b'Forbidden',403,'text/plain')
        try:
            size=int(self.headers.get('Content-Length','0'));ct=self.headers.get('Content-Type','');
            if not 0<size<=64*1024*1024:raise ValueError('Rozmiar formularza')
            raw=self.rfile.read(size); files=[]
            if ct.startswith('application/x-www-form-urlencoded'):
                fields=parse_qs(raw.decode('utf-8'),keep_blank_values=True,max_num_fields=10000)
            elif ct.startswith('multipart/form-data'):
                msg=BytesParser(policy=default).parsebytes(b'Content-Type: '+ct.encode('ascii')+b'\r\n\r\n'+raw);fields={}
                if not msg.is_multipart():raise ValueError('Nieprawidłowy formularz zdjęć')
                upload_names=[]
                for part in msg.iter_parts():
                    name=part.get_param('name',header='content-disposition');data=part.get_payload(decode=True) or b''
                    if part.get_filename() is not None:
                        if name!='photo':raise ValueError('Nieznany załącznik')
                        if data:files.append(data);upload_names.append(part.get_filename())
                    elif name:fields.setdefault(name,[]).append(data.decode('utf-8'))
                fields['_upload_names']=upload_names
            else:raise ValueError('Nieobsługiwany formularz')
            if fields.get('csrf')!=[self.server.csrf]:return self.send_body(b'Forbidden',403,'text/plain')
        except (ValueError,UnicodeError,TypeError):return self.send_body(b'Invalid form',400,'text/plain')
        action=urlsplit(self.path).path.lstrip('/');dest={'dispatch-package':'/dispatch','dispatch-correct':'/dispatch','stocktake':'/stocktake','print-labels':'/labels','dispatch-sent':'/dispatch','restore-local':'/quality','assign-location':'/locations','local-backup':'/quality','browse-spec':'/browse-preview','browse-compare':'/browse-preview','browse-lot':'/browse-preview','suggest-model':'/catalog','photo-batch':'/queue','partial-profit':'/prices','mass-simple':'/stock','save-one-lot':'/search','mass-receive':'/stock','save-lots':'/search','remove-lot':'/search','rank-lots':'/search','import-comps':'/prices','add-car':'/catalog','review-car':'/catalog','attach':'/catalog','receive':'/stock','comp':'/prices','compare':'/prices','value-lot':'/prices','calculate':'/prices','batch':'/drafts','export':'/drafts','listed':'/drafts'}.get(action,'/market-research' if action in ('work-screen','work-evidence-preview','work-evidence-save','work-sold-review') else '/collection-research' if action in ('work-reference','work-photo-compare','work-photo-rank','work-quick-evidence','work-collection-queue','work-price-proposals') else '/market-batch' if action in ('work-merge-market','work-pair-import','work-photo-export','work-approved-prices') else '/workbench' if action.startswith('work-') else '/sales')
        if action.startswith('capture-'):dest='/buying-desk'
        if action.startswith('finder-'):dest='/finder'
        if action.startswith('product-research-'):dest='/market-research'
        if action.startswith(('lot-','session-','snapshot-','offer-analysis-')):dest='/lot-preview'
        d=Data(self.server.db_path,self.server.photo_dir,self.server.trial);ui=UI(d,self.server.csrf)
        try:
            path,msg,result=ui.action(action,fields,files)
            if path=='download':return self.send_body(result,ctype='application/json',download=True)
            if path=='download-research':return self.send_body(result,ctype='text/csv; charset=utf-8',download='research')
            if path=='download-zip':return self.send_body(result,ctype='application/zip',download='photos.zip')
            if result: self.send_body(ui.page(path,message=msg,result=result))
            else:
                self.send_response(303); self.send_header('Location',path+'?'+urlencode({'message':msg})); self.send_header('Cache-Control','no-store'); self.send_header('Content-Length','0'); self.end_headers()
        except (ValueError,TypeError,KeyError,sqlite3.Error,OSError) as e:self.send_body(ui.page(dest,message=str(e),error=True),400)
        finally:d.close()

def serve(root,port,opening,trial=False):
    with runtime.exclusive(root):
        with LocalServer(root/'catalog.sqlite3',root/'photos',port,trial=trial) as server:
            print('JARVIS działa lokalnie: '+server.url,flush=True)
            if opening:webbrowser.open(server.url)
            try:server.serve_forever()
            except KeyboardInterrupt:pass

def main():
    import tempfile
    p=argparse.ArgumentParser();p.add_argument('--data-dir',type=Path);p.add_argument('--port',type=int,default=0);p.add_argument('--open',action='store_true');p.add_argument('--trial',action='store_true');args=p.parse_args();os.umask(0o077)
    if args.trial:
        if args.data_dir is not None:p.error('Tryb próbny nie przyjmuje katalogu danych')
        from .trial import seed
        with tempfile.TemporaryDirectory(prefix='jarvis-trial-') as tmp:
            root=Path(tmp);seed(root);serve(root,args.port,args.open,True)
    else:
        root=runtime.preflight(args.data_dir or Path.home()/'.jarvis-ebay');serve(root,args.port,args.open)
if __name__=='__main__':main()
