import json, os
from decimal import Decimal
import boto3
from boto3.dynamodb.conditions import Key

T = boto3.resource('dynamodb').Table(os.environ['TABLE'])
SYMS = [s.strip().upper() for s in os.environ['SYMBOLS'].split(',') if s.strip()]

def num(o):
    if isinstance(o, Decimal):
        return float(o)
    raise TypeError

def one(sym):
    hist = T.query(KeyConditionExpression=Key('symbol').eq(sym) & Key('date').lt('A'),
         ScanIndexForward=False, Limit=100)['Items']
    pred = T.get_item(Key={'symbol': sym, 'date': 'PRED'}).get('Item')
    live = T.get_item(Key={'symbol': sym, 'date': 'LIVE'}).get('Item')
    return {'symbol': sym, 'history': list(reversed(hist)), 'prediction': pred, 'live': live}

def handler(event, context):
    q = event.get('queryStringParameters') or {}
    want = (q.get('symbol') or '').upper()
    syms = [want] if want in SYMS else SYMS
    return {'statusCode': 200,
            'headers': {'Content-Type': 'application/json'},
            'body': json.dumps([one(s) for s in syms], default=num)}
