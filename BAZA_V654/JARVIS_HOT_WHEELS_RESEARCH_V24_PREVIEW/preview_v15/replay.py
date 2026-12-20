from pathlib import Path
import json
from name_match import suggest,compact
ROOT=Path(__file__).parent

def run():
    rows=[json.loads(l) for l in (ROOT/'M1_V14_TEST_78.txt').read_text().splitlines() if l.startswith('{')]
    names=json.loads((ROOT/'development_names.json').read_text())
    stats=dict(total=0,scored=0,v14_correct=0,v15_correct=0,v15_wrong=0,v15_abstain=0,unscored_suggestions=0)
    for row in rows:
        if 'id' not in row:continue
        pred=suggest(row['ocr'],names); expected=row['expected']; stats['total']+=1
        if expected is not None:
            stats['scored']+=1;stats['v14_correct']+=int(row['match'] is True)
            if not pred['name']:stats['v15_abstain']+=1
            elif compact(pred['name'])==compact(expected):stats['v15_correct']+=1
            else:stats['v15_wrong']+=1
        else:stats['unscored_suggestions']+=int(bool(pred['name']))
        print(json.dumps(dict(id=row['id'],expected=expected,ocr=row['ocr'],**pred),ensure_ascii=False))
    print(json.dumps(dict(**stats,development_replay=True,independent=False,native_ocr_rerun=False,variant_confirmed=False,business_db_used=False)))
if __name__=='__main__':run()
