import json
import math
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Body
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

# carga .env sencilla
_env = Path(__file__).resolve().parent.parent / ".env"
if _env.exists():
    for line in _env.read_text().splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            v = v.split(" #")[0].strip()
            if v:
                os.environ.setdefault(k.strip(), v)

from .config import ROOT, WATCHLIST_FILE, DEFAULT_WATCHLIST, TIMEFRAMES, DEMO  # noqa: E402
from .data import candles, to_records, asset_type  # noqa: E402
from . import indicators as ind, levels as lv, fundamentals as fd, analysis as an, patterns as pt  # noqa: E402

app = FastAPI(title="Market Desk")

# Contraseña opcional (APP_PASSWORD) para cuando está publicada en internet
import base64, secrets  # noqa: E402
from fastapi import Request  # noqa: E402
from fastapi.responses import Response  # noqa: E402

_PWD = os.getenv("APP_PASSWORD")


@app.middleware("http")
async def basic_auth(request: Request, call_next):
    if _PWD:
        ok_ = False
        h = request.headers.get("authorization", "")
        if h.startswith("Basic "):
            try:
                _, pwd = base64.b64decode(h[6:]).decode().split(":", 1)
                ok_ = secrets.compare_digest(pwd, _PWD)
            except Exception:
                pass
        if not ok_:
            return Response("Acceso restringido", 401, {"WWW-Authenticate": 'Basic realm="Market Desk"'})
    return await call_next(request)


def clean(o):
    """NaN/inf -> None para JSON válido."""
    if isinstance(o, float):
        return None if (math.isnan(o) or math.isinf(o)) else o
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    return o


def ok(o):
    return JSONResponse(clean(o))


def guard(fn):
    try:
        return fn()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(502, f"{type(e).__name__}: {e}")


# ---------- watchlist ----------
def _wl():
    if WATCHLIST_FILE.exists():
        return json.loads(WATCHLIST_FILE.read_text())
    return DEFAULT_WATCHLIST


@app.get("/api/watchlist")
def get_watchlist():
    return {**_wl(), "demo": DEMO}


@app.post("/api/watchlist")
def add_symbol(symbol: str = Body(..., embed=True)):
    s = symbol.strip().upper()
    if not s:
        raise HTTPException(400, "Símbolo vacío")
    if asset_type(s) == "stock" and s.endswith("USDT"):
        s = s[:-4] + "/USDT"
    kind = asset_type(s)
    guard(lambda: candles(s, "1d"))  # valida que existe
    wl = _wl()
    if s not in wl[kind]:
        wl[kind].append(s)
    WATCHLIST_FILE.write_text(json.dumps(wl, indent=2))
    return wl


@app.delete("/api/watchlist")
def remove_symbol(symbol: str):
    wl = _wl()
    for k in wl:
        if symbol in wl[k]:
            wl[k].remove(symbol)
    WATCHLIST_FILE.write_text(json.dumps(wl, indent=2))
    return wl


# ---------- datos ----------
@app.get("/api/chart")
def chart(symbol: str, tf: str = "1h"):
    if tf not in TIMEFRAMES:
        raise HTTPException(400, "Timeframe no válido")

    def _run():
        df = candles(symbol, tf)
        return {"candles": to_records(df.tail(1500)),
                "series": ind.series_payload(df.tail(1500), tf in ("15m", "1h", "4h")),
                "signals": pt.detect(df, tf)}
    return ok(guard(_run))


@app.get("/api/overview")
def overview(symbol: str):
    def _run():
        levels = lv.compute(symbol)
        tech = an.technical(symbol)
        try:
            fund = fd.get(symbol)
        except Exception as e:
            fund = {"error": str(e)}
        return {"levels": levels, "technical": tech, "fundamentals": fund,
                "reading": an.reading(levels, tech, fund)}
    return ok(guard(_run))


@app.get("/api/macro")
def macro():
    return ok(guard(fd.macro))


@app.post("/api/ai")
def ai(symbol: str = Body(...), position: dict | None = Body(None)):
    def _run():
        ov = json.loads(overview(symbol).body)
        ov["macro"] = fd.macro()
        return an.ai(symbol, ov, position)
    return ok(guard(_run))


# ---------- frontend ----------
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


@app.get("/")
def index():
    return FileResponse(ROOT / "static" / "index.html")
