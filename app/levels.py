"""Niveles clave: día anterior, semana anterior, sesiones Asia/Londres o premarket y sesgo del día."""
from datetime import datetime, time as dtime
from zoneinfo import ZoneInfo

import pandas as pd

from .config import SESSIONS
from .data import candles, asset_type


def _pct(a, b):
    return round((a / b - 1) * 100, 2) if a and b else None


def _session_window(name, day_utc):
    """Ventana [start, end) en UTC de la sesión 'name' para el día de calendario day_utc."""
    s = SESSIONS[name]
    tz = ZoneInfo(s["tz"])
    h1, m1 = map(int, s["start"].split(":"))
    h2, m2 = map(int, s["end"].split(":"))
    d = day_utc.date() if hasattr(day_utc, "date") else day_utc
    start = datetime.combine(d, dtime(h1, m1), tz).astimezone(ZoneInfo("UTC"))
    end = datetime.combine(d, dtime(h2, m2), tz).astimezone(ZoneInfo("UTC"))
    return pd.Timestamp(start), pd.Timestamp(end), s["label"]


def _session_hl(intraday, name, day):
    start, end, label = _session_window(name, day)
    now = pd.Timestamp.now(tz="UTC")
    if now < start:
        return None
    seg = intraday[(intraday.index >= start) & (intraday.index < end)]
    if seg.empty:
        return None
    return {"key": name, "label": label, "high": float(seg.high.max()), "low": float(seg.low.min()),
            "start": int(start.timestamp()), "end": int(end.timestamp()), "live": bool(now < end)}


def compute(symbol: str):
    kind = asset_type(symbol)
    d1 = candles(symbol, "1d")
    w1 = candles(symbol, "1w")
    m15 = candles(symbol, "15m")
    price = float(m15.close.iloc[-1])
    now = pd.Timestamp.now(tz="UTC")

    # "Hoy" = día UTC en cripto, día de sesión NY en acciones
    if kind == "crypto":
        today = now.floor("1D")
    else:
        today = pd.Timestamp(now.tz_convert("America/New_York").date()).tz_localize("UTC")

    done = d1[d1.index < today]
    prev = done.iloc[-1]
    prev_day = done.index[-1]
    wdone = w1[w1.index < now.floor("1D") - pd.Timedelta(days=now.weekday())]
    pw = wdone.iloc[-1] if len(wdone) else None

    lv = {
        "symbol": symbol, "type": kind, "price": price,
        "prev_day": str(prev_day.date()),
        "PDH": float(prev.high), "PDL": float(prev.low), "PDC": float(prev.close),
        "PWH": float(pw.high) if pw is not None else None,
        "PWL": float(pw.low) if pw is not None else None,
        "sessions": [],
    }

    if kind == "crypto":
        today_bars = m15[m15.index >= today]
        lv["day_open"] = float(today_bars.open.iloc[0]) if len(today_bars) else price
        for s in ("asia", "london"):
            hl = _session_hl(m15, s, today)
            if hl:
                lv["sessions"].append(hl)
        # precio en la apertura de NY (si ya pasó)
        ny_start, _, _ = _session_window("ny", today)
        after = m15[m15.index >= ny_start]
        lv["ny_open"] = float(after.open.iloc[0]) if len(after) else None
    else:
        ny_day = today
        pre = _session_hl(m15, "pre", ny_day)
        if pre:
            lv["sessions"].append(pre)
        ny_start, _, _ = _session_window("ny", ny_day)
        reg = m15[(m15.index >= ny_start)]
        lv["day_open"] = float(reg.open.iloc[0]) if len(reg) else None
        lv["ny_open"] = lv["day_open"]
        today_bars = m15[m15.index >= ny_start]

    lv["today_high"] = float(today_bars.high.max()) if len(today_bars) else None
    lv["today_low"] = float(today_bars.low.min()) if len(today_bars) else None

    # ---- sesgo ----
    pdc = lv["PDC"]
    ref_open = lv["ny_open"] or lv["day_open"]
    bias = {
        "vs_close_pct": _pct(price, pdc),
        "direction": "arriba" if price > pdc else "abajo",
        "open_vs_close_pct": _pct(ref_open, pdc) if ref_open else None,
        "range": ("por encima del PDH" if price > lv["PDH"] else
                  "por debajo del PDL" if price < lv["PDL"] else "dentro del rango de ayer"),
    }
    if kind == "stock" and lv["day_open"]:
        g = _pct(lv["day_open"], pdc)
        bias["gap"] = {"pct": g, "type": "gap alcista" if g > 0.3 else "gap bajista" if g < -0.3 else "sin gap"}
    lv["bias"] = bias

    # ---- barridas de liquidez ----
    ev = []
    if lv["today_high"] and lv["today_high"] > lv["PDH"]:
        ev.append(f"Hoy ya barrió el máximo de ayer (PDH {lv['PDH']:,.2f})")
    if lv["today_low"] and lv["today_low"] < lv["PDL"]:
        ev.append(f"Hoy ya barrió el mínimo de ayer (PDL {lv['PDL']:,.2f})")
    ss = {s["key"]: s for s in lv["sessions"]}
    if "asia" in ss and "london" in ss:
        a, l = ss["asia"], ss["london"]
        if l["high"] > a["high"]:
            ev.append("Londres barrió el máximo de Asia")
        if l["low"] < a["low"]:
            ev.append("Londres barrió el mínimo de Asia")
        if l["high"] <= a["high"] and l["low"] >= a["low"]:
            ev.append("Londres se mantuvo dentro del rango de Asia (compresión)")
    lv["events"] = ev
    return lv
