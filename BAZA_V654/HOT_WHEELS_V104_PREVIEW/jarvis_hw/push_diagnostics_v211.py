"""Plan one controlled notification test at a time; no actual sending."""
from .push_setup_v210 import assess

def plan(observations):
    a=assess(observations);s=a['observations'];step=a['next_step']
    if step=='normal_sound_retest':
        actions=[{'id':k,'instruction':t} for k,t in [('forwarding_disabled','Tymczasowo wyłącz przekazywanie Pushover na oba zegarki.'),('silent_disabled','Sprawdź, czy tryb cichy jest wyłączony.'),('focus_disabled','Sprawdź, czy tryb skupienia jest wyłączony na czas testu.')] if s[k]!='yes']
        actions.append(dict(id='normal_web_test',instruction='Zablokuj iPhone. Wyślij z panelu WWW jedną wiadomość z niepustym polem Message, urządzenie iphone, Sound Siren, Priority Normal. Potwierdź dźwięk i ekran blokady.'))
    elif step=='urgent_retest':actions=[dict(id='urgent_consent',instruction='Po zwykłym alarmie uzyskaj osobną zgodę na pilny test i sprawdź potwierdzenie odbioru. Nie zakładaj obejścia wyciszenia.')]
    elif step=='local_m1_acceptance':actions=[dict(id='m1',instruction='Powtórz odbiór z lokalnego JARVISA według V129, zwykły i pilny, przed eBay.')]
    else:actions=[dict(id=step,instruction='Dokończ wskazany krok konfiguracji konta.')]
    return dict(next_action=actions[0],remaining=actions,possible_causes_not_confirmed=True,network_used=False,notification_sent=False)
