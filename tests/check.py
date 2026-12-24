import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pipeline import OUT,validate,features,ET,pd,datetime,timedelta
from agent import read_packet
d=pd.read_csv(OUT/'prices.csv',index_col=0,parse_dates=True)
end=d.index[-1]
validate(d,end)
for bad in [d.iloc[:-1],d.drop(d.index[-5]),pd.concat([d,d.tail(1)]),d.assign(Low=-1),d.assign(Close=float('nan'))]:
    try: validate(bad,end)
    except ValueError: continue
    raise AssertionError("Invalid data passed")
pd.testing.assert_frame_equal(features(d.iloc[:-20]),features(d).iloc[:-20])
time=datetime.combine(end.date(),datetime.min.time(),ET)+timedelta(hours=20)
assert read_packet(time)['symbol']=='SPY'
try: read_packet(time+timedelta(days=7))
except ValueError: pass
else: raise AssertionError("Stale packet accepted")
print('OK')
