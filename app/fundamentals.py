"""Fundamentales y contexto: derivados/sentimiento para cripto, ratios/noticias para acciones, macro común."""
import httpx

from .config import DEMO
from .data import cached, asset_type

_http = httpx.Client(timeout=8)


def _get(url, **params):
    try:
        r = _http.get(url, params=params)
        r.raise_for_status()
        return r.json()
    except Exception:
        return None


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


# ---------- cripto ----------
def crypto(symbol):
    if DEMO:
        return {"funding_rate_pct": 0.012, "open_interest": 98000, "oi_change_24h_pct": 3.4,
                "long_short_ratio": 1.42, "fear_greed": {"value": 64, "label": "Greed"},
                "btc_dominance": 57.8, "mcap_change_24h_pct": 1.1, "news": []}
    pair = symbol.replace("/", "")
    out = {}
    pi = _get("https://fapi.binance.com/fapi/v1/premiumIndex", symbol=pair)
    if pi:
        out["funding_rate_pct"] = round(_f(pi.get("lastFundingRate")) * 100, 4)
        out["mark_price"] = _f(pi.get("markPrice"))
    oi = _get("https://fapi.binance.com/futures/data/openInterestHist", symbol=pair, period="1h", limit=25)
    if oi and len(oi) > 1:
        a, b = _f(oi[0]["sumOpenInterestValue"]), _f(oi[-1]["sumOpenInterestValue"])
        out["open_interest_usd"] = b
        out["oi_change_24h_pct"] = round((b / a - 1) * 100, 2) if a else None
    ls = _get("https://fapi.binance.com/futures/data/globalLongShortAccountRatio", symbol=pair, period="1h", limit=1)
    if ls:
        out["long_short_ratio"] = _f(ls[-1]["longShortRatio"])
    fg = _get("https://api.alternative.me/fng/", limit=1)
    if fg and fg.get("data"):
        out["fear_greed"] = {"value": int(fg["data"][0]["value"]), "label": fg["data"][0]["value_classification"]}
    gl = _get("https://api.coingecko.com/api/v3/global")
    if gl and gl.get("data"):
        out["btc_dominance"] = round(gl["data"]["market_cap_percentage"].get("btc", 0), 2)
        out["mcap_change_24h_pct"] = round(gl["data"].get("market_cap_change_percentage_24h_usd", 0), 2)
    return out


# ---------- acciones ----------
_KEYS = ["longName", "sector", "industry", "marketCap", "trailingPE", "forwardPE", "priceToBook",
         "profitMargins", "revenueGrowth", "earningsGrowth", "debtToEquity", "dividendYield", "beta",
         "targetMeanPrice", "recommendationKey", "numberOfAnalystOpinions", "shortPercentOfFloat",
         "fiftyTwoWeekHigh", "fiftyTwoWeekLow"]


def _news(t):
    out = []
    for n in (t.news or [])[:6]:
        c = n.get("content", n)
        title = c.get("title")
        link = (c.get("canonicalUrl") or {}).get("url") if isinstance(c.get("canonicalUrl"), dict) else c.get("link")
        pub = (c.get("provider") or {}).get("displayName") if isinstance(c.get("provider"), dict) else c.get("publisher")
        if title:
            out.append({"title": title, "url": link, "source": pub, "date": c.get("pubDate")})
    return out


def stock(symbol):
    if DEMO:
        return {"longName": symbol + " Inc.", "sector": "Technology", "marketCap": 2.9e12, "trailingPE": 31.2,
                "forwardPE": 27.5, "revenueGrowth": 0.08, "profitMargins": 0.25, "targetMeanPrice": 210,
                "recommendationKey": "buy", "earnings_date": "2027-01-29", "news": []}
    import yfinance as yf
    t = yf.Ticker(symbol)
    info = {}
    try:
        info = t.info or {}
    except Exception:
        pass
    out = {k: info.get(k) for k in _KEYS if info.get(k) is not None}
    try:
        cal = t.calendar or {}
        ed = cal.get("Earnings Date")
        if ed:
            out["earnings_date"] = str(ed[0] if isinstance(ed, list) else ed)
    except Exception:
        pass
    try:
        out["news"] = _news(t)
    except Exception:
        out["news"] = []
    return out


def get(symbol):
    fn = crypto if asset_type(symbol) == "crypto" else stock
    return cached(("f", symbol), 600, lambda: fn(symbol))


# ---------- macro ----------
MACRO = {"S&P 500": "^GSPC", "Nasdaq": "^IXIC", "VIX": "^VIX", "DXY": "DX-Y.NYB", "US10Y": "^TNX", "Oro": "GC=F"}


def macro():
    def _load():
        if DEMO:
            return [{"name": k, "value": v, "chg_pct": c} for k, v, c in
                    [("S&P 500", 6020, 0.4), ("Nasdaq", 19800, 0.7), ("VIX", 15.2, -3.1),
                     ("DXY", 104.1, -0.2), ("US10Y", 4.31, 0.5), ("Oro", 2650, 0.3)]]
        import yfinance as yf
        out = []
        for name, tk in MACRO.items():
            try:
                h = yf.Ticker(tk).history(period="5d", interval="1d")
                v, p = float(h.close.iloc[-1]), float(h.close.iloc[-2])
                out.append({"name": name, "value": round(v, 2), "chg_pct": round((v / p - 1) * 100, 2)})
            except Exception:
                pass
        return out
    return cached(("macro",), 300, _load)
