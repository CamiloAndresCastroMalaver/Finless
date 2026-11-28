import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

import boto3

table = boto3.resource("dynamodb").Table(os.environ["TABLE"])
SYMBOLS = [s.strip() for s in os.environ["SYMBOLS"].split(",") if s.strip()]
KEY = os.environ["FINNHUB_API_KEY"]
NY = ZoneInfo("America/New_York")


def en_horario(ahora):
    if ahora.weekday() >= 5:
        return False
    minutos = ahora.hour * 60 + ahora.minute
    return 9 * 60 + 30 <= minutos <= 16 * 60


def cotizacion(symbol):
    qs = urllib.parse.urlencode({"symbol": symbol, "token": KEY})
    with urllib.request.urlopen("https://finnhub.io/api/v1/quote?" + qs, timeout=10) as r:
        return json.loads(r.read())


def handler(event, context):
    if not en_horario(datetime.now(NY)):
        print("fuera de horario de mercado")
        return {"guardados": 0}

    guardados = 0
    for s in SYMBOLS:
        try:
            q = cotizacion(s)
            if not q.get("c") or not q.get("t"):
                continue
            ts = datetime.fromtimestamp(q["t"], timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            table.put_item(Item={
                "symbol": s,
                "date": "LIVE",
                "price": Decimal(str(q["c"])),
                "open": Decimal(str(q.get("o", 0))),
                "high": Decimal(str(q.get("h", 0))),
                "low": Decimal(str(q.get("l", 0))),
                "prev_close": Decimal(str(q.get("pc", 0))),
                "ts": ts,
            })
            guardados += 1
        except Exception as e:
            print(f"error {s}: {e!r}")
    return {"guardados": guardados}