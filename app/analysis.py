"""Análisis: lectura por reglas (siempre disponible) + narrativa con Claude (opcional)."""
import json
import os

from .config import ANTHROPIC_MODEL
from .data import candles, asset_type
from . import indicators as ind
from . import patterns as pt


def technical(symbol):
    kind = asset_type(symbol)
    mtf = {}
    for tf in ("1w", "1d", "4h", "1h"):
        try:
            mtf[tf] = ind.trend_label(candles(symbol, tf))
        except Exception:
            mtf[tf] = {"trend": "n/d", "score": 0}
    d1 = candles(symbol, "1d")
    h1 = candles(symbol, "1h")
    price = float(candles(symbol, "15m").close.iloc[-1])
    c = d1.close
    m, sg, h = ind.macd(c)
    res_d, sup_d = ind.support_resistance(d1, price)
    res_h, sup_h = ind.support_resistance(h1, price)
    recent = []
    for tf, bars in (("1d", 2), ("4h", 3), ("1h", 4)):
        try:
            for sg_ in pt.detect(candles(symbol, tf), tf, lookback=60):
                if sg_["bars_ago"] < bars and sg_["strength"] >= 2:
                    recent.append({**sg_, "tf": tf})
        except Exception:
            pass
    return {
        "price": price,
        "mtf": mtf,
        "signals": recent,
        "daily": {
            "ema20": float(ind.ema(c, 20).iloc[-1]), "ema50": float(ind.ema(c, 50).iloc[-1]),
            "ema200": float(ind.ema(c, 200).iloc[-1]) if len(c) >= 200 else None,
            "rsi": round(float(ind.rsi(c).iloc[-1]), 1),
            "macd_hist": float(h.iloc[-1]), "macd_cross": "alcista" if m.iloc[-1] > sg.iloc[-1] else "bajista",
            "atr": float(ind.atr(d1).iloc[-1]),
            "atr_pct": round(float(ind.atr(d1).iloc[-1]) / price * 100, 2),
        },
        "sr_daily": {"resistances": res_d, "supports": sup_d},
        "sr_1h": {"resistances": res_h, "supports": sup_h},
        "volume_profile_1h": ind.volume_profile(h1),
        "type": kind,
    }


def _fmt(x):
    if x is None:
        return "n/d"
    return f"{x:,.2f}" if abs(x) >= 1 else f"{x:.5f}"


def reading(levels, tech, fund):
    """Lectura objetiva en bullets + escenarios por niveles. No da órdenes de compra/venta."""
    p = levels["price"]
    b = levels["bias"]
    out, scen = [], []
    arrow = "▲" if b["direction"] == "arriba" else "▼"
    out.append(f"{arrow} Precio {'por encima' if b['direction'] == 'arriba' else 'por debajo'} del cierre anterior ({b['vs_close_pct']:+.2f}%), {b['range']}.")
    if b.get("gap"):
        out.append(f"Apertura con {b['gap']['type']} ({b['gap']['pct']:+.2f}%).")
    out += levels["events"]

    mtf = tech["mtf"]
    out.append("Tendencia: " + " · ".join(f"{k.upper()} {v['trend']}" for k, v in mtf.items()))
    d = tech["daily"]
    if d["rsi"] >= 70:
        out.append(f"RSI diario {d['rsi']}: sobrecompra.")
    elif d["rsi"] <= 30:
        out.append(f"RSI diario {d['rsi']}: sobreventa.")
    else:
        out.append(f"RSI diario {d['rsi']} (neutral). MACD con cruce {d['macd_cross']}.")
    for sg_ in tech.get("signals", [])[:6]:
        icon = "▲" if sg_["dir"] == "alcista" else "▼" if sg_["dir"] == "bajista" else "•"
        st = f", {sg_['status']}" if sg_["status"] not in ("—", None) else ""
        out.append(f"{icon} Señal {sg_['tf'].upper()}: {sg_['name']} (fuerza {sg_['strength']}/3{st}).")
    out.append(f"Volatilidad (ATR diario): {_fmt(d['atr'])} ≈ {d['atr_pct']}% del precio.")

    if levels["type"] == "crypto" and fund:
        fr = fund.get("funding_rate_pct")
        if fr is not None:
            tag = "largos pagando, posicionamiento alcista cargado" if fr > 0.03 else \
                  "cortos pagando, posible combustible para squeeze" if fr < 0 else "neutral"
            out.append(f"Funding {fr:+.4f}% ({tag}).")
        if fund.get("oi_change_24h_pct") is not None:
            out.append(f"Open interest 24h {fund['oi_change_24h_pct']:+.2f}%.")
        if fund.get("fear_greed"):
            out.append(f"Fear & Greed: {fund['fear_greed']['value']} ({fund['fear_greed']['label']}).")

    # Niveles por encima/debajo para escenarios
    cands = [("PDH", levels["PDH"]), ("PDL", levels["PDL"]), ("PDC", levels["PDC"]),
             ("PWH", levels.get("PWH")), ("PWL", levels.get("PWL"))]
    for s in levels["sessions"]:
        cands += [(f"{s['label']} H", s["high"]), (f"{s['label']} L", s["low"])]
    vp = tech["volume_profile_1h"]
    cands += [("POC", vp["poc"])]
    cands += [("R diaria", r["price"]) for r in tech["sr_daily"]["resistances"]]
    cands += [("S diario", s["price"]) for s in tech["sr_daily"]["supports"]]
    above = sorted([c for c in cands if c[1] and c[1] > p], key=lambda c: c[1])[:3]
    below = sorted([c for c in cands if c[1] and c[1] < p], key=lambda c: -c[1])[:3]
    if above:
        nxt = f", siguiente referencia {above[1][0]} {_fmt(above[1][1])}" if len(above) > 1 else ""
        scen.append(f"Alcista: aceptación por encima de {above[0][0]} {_fmt(above[0][1])}{nxt}.")
    if below:
        nxt = f", siguiente referencia {below[1][0]} {_fmt(below[1][1])}" if len(below) > 1 else ""
        scen.append(f"Bajista: pérdida de {below[0][0]} {_fmt(below[0][1])}{nxt}.")
    nearest = [{"name": n, "price": v, "dist_pct": round((v / p - 1) * 100, 2)} for n, v in above + below]
    nearest.sort(key=lambda x: -x["price"])
    return {"bullets": out, "scenarios": scen, "nearest": nearest}


SYSTEM = """Eres un analista de mercados que escribe en español para dos inversores particulares que tienen
posiciones abiertas a medio plazo y quieren empezar a operar intradía. Recibes datos YA CALCULADOS
(niveles, indicadores, derivados, fundamentales, macro). Reglas:
- No inventes precios ni niveles: usa solo los números del JSON.
- No des órdenes de compra/venta ni tamaños de posición; plantea escenarios condicionales por niveles
  ("si acepta por encima de X... / si pierde Y...") e indica qué invalidaría cada uno.
- Estructura en Markdown: ## Contexto del día · ## Estructura técnica (multi-timeframe) · ## Señales y patrones de velas (valora si están confirmadas y sobre qué nivel) ·
  ## Liquidez y niveles clave · ## Fundamentales / sentimiento · ## Escenarios intradía · ## Para la posición abierta (si hay datos de posición)
  · ## Riesgos y eventos.
- Conciso: máximo ~350 palabras. Termina con una línea recordando que es información, no asesoramiento."""


def ai(symbol, payload, position=None):
    key = os.getenv("ANTHROPIC_API_KEY")
    if not key:
        return {"error": "Falta ANTHROPIC_API_KEY en el entorno (.env). La lectura automática sigue disponible."}
    import anthropic
    client = anthropic.Anthropic(api_key=key)
    data = dict(payload)
    if position:
        data["position"] = position
    msg = client.messages.create(
        model=ANTHROPIC_MODEL, max_tokens=1500, system=SYSTEM,
        messages=[{"role": "user", "content": f"Activo: {symbol}\n\n```json\n{json.dumps(data, default=str)}\n```"}])
    return {"markdown": "".join(b.text for b in msg.content if getattr(b, "type", "") == "text"),
            "model": ANTHROPIC_MODEL}
