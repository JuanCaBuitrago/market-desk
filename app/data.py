"""Descarga de velas: cripto (ccxt) y acciones (yfinance). Todo en UTC."""
import time
import hashlib
import numpy as np
import pandas as pd

from .config import DEMO, EXCHANGE

_cache: dict = {}


def cached(key, ttl, fn):
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    val = fn()
    _cache[key] = (time.time(), val)
    return val


def asset_type(symbol: str) -> str:
    return "crypto" if "/" in symbol else "stock"


# ---------- cripto ----------
_exchange = None


def _ex():
    global _exchange
    if _exchange is None:
        import ccxt
        _exchange = getattr(ccxt, EXCHANGE)({"enableRateLimit": True})
    return _exchange


def _crypto(symbol, tf, limit=1000):
    rows = _ex().fetch_ohlcv(symbol, timeframe=tf, limit=limit)
    df = pd.DataFrame(rows, columns=["ts", "open", "high", "low", "close", "volume"])
    df.index = pd.to_datetime(df.pop("ts"), unit="ms", utc=True)
    return df


# ---------- acciones ----------
_YF = {  # tf -> (interval, period)
    "15m": ("15m", "30d"), "1h": ("1h", "180d"), "4h": ("1h", "720d"),
    "1d": ("1d", "5y"), "1w": ("1wk", "10y"),
}


def _stock(symbol, tf, prepost=True):
    import yfinance as yf
    interval, period = _YF[tf]
    intraday = tf in ("15m", "1h", "4h")
    h = yf.Ticker(symbol).history(period=period, interval=interval,
                                  prepost=prepost and intraday, auto_adjust=False)
    if h.empty:
        raise ValueError(f"Sin datos para {symbol}")
    df = h.rename(columns=str.lower)[["open", "high", "low", "close", "volume"]]
    if intraday:
        df.index = df.index.tz_convert("UTC")
    else:  # velas diarias/semanales: fecha de sesión a medianoche UTC
        df.index = pd.to_datetime(df.index.date).tz_localize("UTC")
    if tf == "4h":
        df = resample(df, "4h")
    return df


def resample(df, rule):
    return df.resample(rule, label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}).dropna()


# ---------- demo ----------
_DEMO_FREQ = {"15m": "15min", "1h": "1h", "4h": "4h", "1d": "1D", "1w": "W-MON"}


def _demo(symbol, tf):
    seed = int(hashlib.md5(symbol.encode()).hexdigest()[:8], 16)
    rng = np.random.default_rng(seed)
    n = 60 * 24 * 4  # 60 días de 15m
    end = pd.Timestamp.now(tz="UTC").floor("15min")
    idx = pd.date_range(end=end, periods=n, freq="15min")
    base = 95000 if "BTC" in symbol else 3500 if "ETH" in symbol else 180
    rets = rng.normal(0.00005, 0.003, n) + 0.002 * np.sin(np.arange(n) / 400)
    close = base * np.exp(np.cumsum(rets) * 0.5)
    open_ = np.r_[close[0], close[:-1]]
    spread = np.abs(rng.normal(0, 0.0015, n)) * close
    df = pd.DataFrame({
        "open": open_, "close": close,
        "high": np.maximum(open_, close) + spread,
        "low": np.minimum(open_, close) - spread,
        "volume": rng.lognormal(10, 0.6, n)}, index=idx)
    if tf == "15m":
        return df
    if tf == "1w":
        return df.resample("W-MON", label="left", closed="left").agg(
            {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}).dropna()
    return resample(df, _DEMO_FREQ[tf])


# ---------- API pública ----------
def candles(symbol: str, tf: str) -> pd.DataFrame:
    ttl = 30 if tf in ("15m", "1h") else 120
    if DEMO:
        return cached(("c", symbol, tf), 3600, lambda: _demo(symbol, tf))
    fn = _crypto if asset_type(symbol) == "crypto" else _stock
    return cached(("c", symbol, tf), ttl, lambda: fn(symbol, tf))


def to_records(df: pd.DataFrame):
    out = []
    for ts, r in df.iterrows():
        out.append({"time": int(ts.timestamp()), "open": float(r.open), "high": float(r.high),
                    "low": float(r.low), "close": float(r.close), "volume": float(r.volume)})
    return out
