"""Indicadores técnicos calculados en código (el LLM solo interpreta)."""
import numpy as np
import pandas as pd


def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()


def rsi(s, n=14):
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def macd(s, f=12, sl=26, sig=9):
    m = ema(s, f) - ema(s, sl)
    sg = ema(m, sig)
    return m, sg, m - sg


def atr(df, n=14):
    pc = df.close.shift()
    tr = pd.concat([df.high - df.low, (df.high - pc).abs(), (df.low - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def vwap_daily(df):
    tp = (df.high + df.low + df.close) / 3
    day = df.index.floor("1D")
    pv = (tp * df.volume).groupby(day).cumsum()
    v = df.volume.groupby(day).cumsum()
    return pv / v


def pivots(df, k=5):
    """Máximos/mínimos fractales (k velas a cada lado)."""
    hi, lo = df.high.values, df.low.values
    highs, lows = [], []
    for i in range(k, len(df) - k):
        if hi[i] == hi[i - k:i + k + 1].max():
            highs.append(float(hi[i]))
        if lo[i] == lo[i - k:i + k + 1].min():
            lows.append(float(lo[i]))
    return highs, lows


def _cluster(levels, tol):
    levels = sorted(levels)
    out = []
    for lv in levels:
        if out and abs(lv - out[-1][0]) <= tol:
            c, n = out[-1]
            out[-1] = ((c * n + lv) / (n + 1), n + 1)
        else:
            out.append((lv, 1))
    return out


def support_resistance(df, price, n=3):
    highs, lows = pivots(df.tail(400))
    tol = float(atr(df).iloc[-1]) * 0.5
    cl = _cluster(highs + lows, tol)
    res = sorted([c for c in cl if c[0] > price], key=lambda c: c[0])[:n]
    sup = sorted([c for c in cl if c[0] < price], key=lambda c: -c[0])[:n]
    fmt = lambda c: {"price": round(c[0], 6), "touches": c[1]}
    return [fmt(c) for c in res], [fmt(c) for c in sup]


def volume_profile(df, bins=40):
    d = df.tail(300)
    lo, hi = d.low.min(), d.high.max()
    edges = np.linspace(lo, hi, bins + 1)
    tp = ((d.high + d.low + d.close) / 3).values
    hist, _ = np.histogram(tp, bins=edges, weights=d.volume.values)
    mids = (edges[:-1] + edges[1:]) / 2
    poc_i = int(hist.argmax())
    # value area 70%
    order = np.argsort(hist)[::-1]
    tot, acc, sel = hist.sum(), 0, []
    for i in order:
        sel.append(i)
        acc += hist[i]
        if acc >= 0.7 * tot:
            break
    return {"poc": float(mids[poc_i]), "vah": float(mids[max(sel)]), "val": float(mids[min(sel)])}


def trend_label(df):
    c = df.close
    if len(c) < 60:
        return {"trend": "n/d", "score": 0}
    e20, e50 = ema(c, 20), ema(c, 50)
    e200 = ema(c, 200) if len(c) >= 200 else e50
    p = c.iloc[-1]
    score = 0
    score += 1 if p > e20.iloc[-1] else -1
    score += 1 if p > e50.iloc[-1] else -1
    score += 1 if e50.iloc[-1] > e200.iloc[-1] else -1
    score += 1 if e20.iloc[-1] > e20.iloc[-5] else -1
    label = "alcista" if score >= 3 else "bajista" if score <= -3 else "lateral"
    return {"trend": label, "score": score, "rsi": round(float(rsi(c).iloc[-1]), 1)}


def series_payload(df, intraday: bool):
    """Series para dibujar en el gráfico."""
    c = df.close
    t = [int(x.timestamp()) for x in df.index]
    pack = lambda s: [{"time": tt, "value": round(float(v), 6)} for tt, v in zip(t, s) if pd.notna(v)]
    m, sg, h = macd(c)
    out = {"ema20": pack(ema(c, 20)), "ema50": pack(ema(c, 50)), "ema200": pack(ema(c, 200)),
           "rsi": pack(rsi(c)), "macd": pack(m), "signal": pack(sg), "hist": pack(h)}
    if intraday:
        out["vwap"] = pack(vwap_daily(df))
    return out
