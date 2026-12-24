"""Run from the kit directory. Every row is a completed US trading session."""
from pathlib import Path
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import argparse, json, os, tempfile
import numpy as np
import pandas as pd
import exchange_calendars as xc
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier

BASE = Path(__file__).resolve().parent
OUT = BASE / 'outputs'
ET = ZoneInfo('America/New_York')
CAL = xc.get_calendar('XNYS')
COLS = ['Open','High','Low','Close','Adj Close','Volume']
FEATURES = ['ret_1','ret_5','ret_20','log_return','gap_sma20','gap_sma50',
            'vol_20','volume_ratio','range_pct','rsi_14','drawdown_60']
FEE = .0005  # hypothetical 5 bps per side

def cutoff(now):
    days = CAL.sessions_in_range(str(now.date()-timedelta(days=14)), str(now.date()))
    return next(d for d in reversed(days)
                if CAL.session_close(d).to_pydatetime()+timedelta(hours=1) <= now)

def validate(raw, end):
    if raw.empty or not set(COLS).issubset(raw.columns):
        raise ValueError('Missing data or required columns')
    d = raw[COLS].copy()
    # yfinance daily bars are labeled in exchange local time.
    d.index = pd.to_datetime(pd.Index(d.index.astype(str)).str[:10], format='%Y-%m-%d', errors='raise')
    d.index.name = 'Date'
    if d.index.hasnans or d.index.has_duplicates:
        raise ValueError('Missing or duplicate date')
    d = d.sort_index().loc[:end].apply(pd.to_numeric, errors='raise')
    if len(d)<600 or d.index[-1]!=end:
        raise ValueError(f'Expected at least 600 sessions through {end.date()}')
    if not CAL.sessions_in_range(d.index[0], end).equals(d.index):
        raise ValueError('Missing or unexpected trading session')
    if not np.isfinite(d.to_numpy()).all() or (d<=0).any().any():
        raise ValueError('Missing, nonpositive or infinite price/volume')
    if ((d.Low>d[['Open','Close']].min(axis=1)) |
        (d.High<d[['Open','Close']].max(axis=1))).any():
        raise ValueError('OHLC range mismatch')
    return d

def features(d):
    p = d['Adj Close']
    f = pd.DataFrame(index=d.index)
    for n in [1,5,20]:
        f[f'ret_{n}'] = p/p.shift(n)-1
    f['log_return'] = np.log(p/p.shift())
    for n in [20,50]:
        f[f'gap_sma{n}'] = p/p.rolling(n).mean()-1
    f['vol_20'] = f.ret_1.rolling(20).std()
    f['volume_ratio'] = d.Volume/d.Volume.rolling(20).mean()
    f['range_pct'] = (d.High-d.Low)/d.Open
    delta = p.diff()
    up = delta.clip(lower=0).rolling(14).mean()
    down = (-delta).clip(lower=0).rolling(14).mean()
    f['rsi_14'] = (100*up/(up+down)).where(up+down!=0,50)
    f['drawdown_60'] = p/p.rolling(60).max()-1
    f = f.loc[:,FEATURES].iloc[59:]
    if not np.isfinite(f.values).all():
        raise ValueError('Nonfinite feature')
    return f

def evaluate(d, f):
    # At the close of t predict t+1 open-to-close. Last row has no realized label.
    df = f.iloc[:-1].copy()
    df['target_date'] = d.index.to_series().shift(-1).reindex(df.index)
    df['next_return'] = (d.Close/d.Open-1).shift(-1).reindex(df.index)
    df['up'] = (df.next_return>0).astype(int)
    blocks=[]
    for start in range(504,len(df),63):
        train = df.iloc[:start]
        test = df.iloc[start:start+63]
        assert train.target_date.max() <= test.index.min()
        block = test[['target_date','next_return','up']].copy()
        block['train_n'] = len(train)
        block['base'] = train.up.mean()
        models = dict(logit=make_pipeline(StandardScaler(),LogisticRegression(max_iter=1000)),
                      forest=RandomForestClassifier(n_estimators=100,min_samples_leaf=20,random_state=42))
        for key,model in models.items():
            model.fit(train[FEATURES],train.up)
            block[key] = model.predict_proba(test[FEATURES])[:,1]
        blocks.append(block)
    b = pd.concat(blocks)
    b['score'] = (b.logit+b.forest)/2
    b['exposed'] = (b.score>=.55).astype(int)
    net = (1+b.next_return)*(1-FEE)**2-1
    b['strategy'] = b.exposed*net
    b['every_session'] = net
    # Buy at first test open, include adjusted overnight changes, sell at last close.
    g = d.loc[b.target_date]
    buy = g['Adj Close']/g['Adj Close'].shift()
    buy.iloc[0] = g.Close.iloc[0]/g.Open.iloc[0]*(1-FEE)
    buy.iloc[-1] *= 1-FEE
    b['hold'] = buy.to_numpy()-1
    return df,b

def atomic(path, text):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w',dir=path.parent,delete=False,encoding='utf8') as t:
        t.write(text)
    os.replace(t.name,path)

def publish(name, obj):
    atomic(OUT/name,json.dumps(obj,indent=2,allow_nan=False)+'\n')

def packet(d,f,now,source):
    return dict(schema='quantlab.spy.v1',symbol='SPY',as_of=str(d.index[-1].date()),
                generated_at=now.isoformat(),source=source,scope='research_only',
                units='USD, shares, decimal returns, daily sample volatility, RSI 0–100',
                bar=d.iloc[-1].to_dict(),features=f.iloc[-1].to_dict())

def build(raw, now, source):
    d = validate(raw,cutoff(now))
    f = features(d)
    train,b = evaluate(d,f)
    for name,frame in [('prices',d),('features',f),('training',train),('backtest',b)]:
        atomic(OUT/(name+'.csv'),frame.to_csv())
    publish('snapshot.json',packet(d,f,now,source))
    print('SPY:',d.index[0].date(),d.index[-1].date(),len(d),len(f),len(train),len(b))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--csv',type=Path,help='Local SPY daily CSV with Date in first column')
    args=parser.parse_args()
    now=datetime.now(ET)
    publish('snapshot.json',{'status':'unavailable','scope':'research_only'})
    if args.csv:
        raw=pd.read_csv(args.csv,index_col=0)
        source='user-supplied SPY CSV'
    else:
        import yfinance as yf
        raw=yf.Ticker('SPY').history(period='5y',interval='1d',auto_adjust=False,timeout=30)
        source='Yahoo Finance via yfinance'
    build(raw,now,source)
