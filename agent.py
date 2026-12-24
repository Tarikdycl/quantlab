"""Read-only STDOUT bridge. Nonzero exit means there is no usable snapshot."""
import json,sys,math
from datetime import datetime
from pipeline import OUT, ET, cutoff, FEATURES, COLS

def read_packet(now):
    p=json.loads((OUT/'snapshot.json').read_text())
    if (p['schema']!='quantlab.spy.v1' or p['scope']!='research_only' or
        p['symbol']!='SPY' or p['as_of']!=str(cutoff(now).date())):
        raise ValueError('Unexpected schema, instrument or stale session')
    for key,fields in [('bar',COLS),('features',FEATURES)]:
        if set(p[key])!=set(fields) or not all(type(v) in (int,float) and math.isfinite(v)
                                               for v in p[key].values()):
            raise ValueError('Invalid fields')
    return p

if __name__=='__main__':
    try:
        print(json.dumps(read_packet(datetime.now(ET)),allow_nan=False))
    except Exception:
        print(json.dumps({'status':'unavailable','reason':'Refresh or validate SPY data','scope':'research_only'}))
        sys.exit(1)
