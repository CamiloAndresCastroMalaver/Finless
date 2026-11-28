import json
import os
import statistics
from datetime import datetime, timedelta
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key

tabla = boto3.resource("dynamodb").Table(os.environ["TABLE"])
SYMBOLS = [s.strip() for s in os.environ["SYMBOLS"].split(",") if s.strip()]
HORIZON = 5
_model = None


def get_model():
    global _model
    if _model is None:
        import torch
        import timesfm

        torch.set_float32_matmul_precision("high")
        m = timesfm.TimesFM_2p5_200M_torch.from_pretrained("google/timesfm-2.5-200m-pytorch")
        m.compile(timesfm.ForecastConfig(
            max_context=1024,
            max_horizon=256,
            normalize_inputs=True,
            use_continuous_quantile_head=True,
            force_flip_invariance=True,
            infer_is_positive=True,
            fix_quantile_crossing=True,
        ))
        _model = m
    return _model


def cargar_cierres(symbol):
    items = tabla.query(
        KeyConditionExpression=Key("symbol").eq(symbol) & Key("date").lt("A"),
        ScanIndexForward=False,
        Limit=100,
    )["Items"]
    items.reverse()
    return [i["date"] for i in items], [float(i["close"]) for i in items]


def proximos_habiles(fecha_str, n):
    d = datetime.strptime(fecha_str, "%Y-%m-%d").date()
    out = []
    while len(out) < n:
        d += timedelta(days=1)
        if d.weekday() < 5:
            out.append(d.isoformat())
    return out


def media_movil(cierres):
    ultimo = cierres[-1]
    sma5 = statistics.mean(cierres[-5:])
    sma20 = statistics.mean(cierres[-20:])
    deriva = (sma5 - sma20) / 7.5
    difs = [cierres[i] - cierres[i - 1] for i in range(max(1, len(cierres) - 20), len(cierres))]
    sigma = statistics.pstdev(difs) if len(difs) > 1 else 0.0
    p10, p50, p90 = [], [], []
    for k in range(1, HORIZON + 1):
        centro = ultimo + deriva * k
        ancho = 1.28 * sigma * (k ** 0.5)
        p10.append(centro - ancho)
        p50.append(centro)
        p90.append(centro + ancho)
    return "promedio movil 5/20", p10, p50, p90


def predecir(cierres):
    try:
        import numpy as np

        _, qf = get_model().forecast(horizon=HORIZON, inputs=[np.array(cierres, dtype=float)])
        q = qf[0]
        return (
            "TimesFM 2.5",
            [float(x) for x in q[:HORIZON, 1]],
            [float(x) for x in q[:HORIZON, 5]],
            [float(x) for x in q[:HORIZON, 9]],
        )
    except Exception as e:
        print("TimesFM fallo, uso media movil:", repr(e))
        return media_movil(cierres)


def dec(lista):
    return [Decimal(str(round(x, 2))) for x in lista]


def handler(event, context):
    resultados = {}
    for s in SYMBOLS:
        try:
            fechas, cierres = cargar_cierres(s)
            if len(cierres) < 30:
                resultados[s] = "pocos datos"
                continue

            modelo, p10, p50, p90 = predecir(cierres)
            ultimo = cierres[-1]
            tendencia = "Sube" if p50[-1] > ultimo else "Baja"
            tabla.put_item(Item={
                "symbol": s,
                "date": "PRED",
                "trend": tendencia,
                "model": modelo,
                "last_close": Decimal(str(round(ultimo, 4))),
                "last_date": fechas[-1],
                "ma5": Decimal(str(round(statistics.mean(cierres[-5:]), 4))),
                "ma20": Decimal(str(round(statistics.mean(cierres[-20:]), 4))),
                "forecast_dates": proximos_habiles(fechas[-1], HORIZON),
                "p10": dec(p10),
                "p50": dec(p50),
                "p90": dec(p90),
            })
            resultados[s] = f"{tendencia} ({modelo})"
        except Exception as e:
            print(f"error {s}: {e!r}")
            resultados[s] = f"error: {e!r}"
    print(json.dumps(resultados))
    return resultados