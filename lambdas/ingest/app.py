import json, os, time, urllib.request
from decimal import Decimal
import boto3

T = boto3.resource('dynamodb').Table(os.environ['TABLE'])
KEY = os.environ['AV_KEY']
SYMS = [s.strip().upper() for s in os.environ['SYMBOLS'].split(',') if s.strip()]

def D(x):
    return Decimal(str(round(x, 4)))

def fetch(sym):
    url = ('https://www.alphavantage.co/query?function=TIME_SERIES_DAILY'
           f'&symbol={sym}&outputsize=compact&apikey={KEY}')
    with urllib.request.urlopen(url, timeout=30) as r:
        data = json.load(r)
    ts = data.get('Time Series (Daily)')
    if not ts:
        raise RuntimeError(f'{sym}: {data}')
    return sorted(ts.items())

def handler(event, context):
    out = {}
    for i, sym in enumerate(SYMS):
        if i:
            time.sleep(13)  # limite gratis: 5 consultas por minuto
        try:
            rows = fetch(sym)
        except Exception as e:
            print('ERROR', e)
            out[sym] = 'error'
            continue
        closes = []
        with T.batch_writer() as b:
            prev = None
            for d, v in rows:
                c = float(v['4. close'])
                item = {'symbol': sym, 'date': d, 'close': D(c),
                        'volume': int(v['5. volume'])}
                if prev:
                    item['change_pct'] = D((c - prev) / prev * 100)
                b.put_item(Item=item)
                closes.append(c)
                prev = c
        ma5 = sum(closes[-5:]) / len(closes[-5:])
        ma20 = sum(closes[-20:]) / len(closes[-20:])
        trend = 'Sube' if ma5 > ma20 else 'Baja'
        T.put_item(Item={'symbol': sym, 'date': 'PRED', 'trend': trend,
                         'ma5': D(ma5), 'ma20': D(ma20),
                         'last_close': D(closes[-1]), 'last_date': rows[-1][0],
                         'model': 'promedio movil 5/20'})
        out[sym] = trend
    print(out)
    return out
