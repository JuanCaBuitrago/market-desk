"""Configuración general. Ajusta aquí sesiones, exchange y modelo de IA."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WATCHLIST_FILE = ROOT / "watchlist.json"

DEMO = os.getenv("DEMO", "0") == "1"           # datos sintéticos (sin internet)
EXCHANGE = os.getenv("EXCHANGE", "binance")    # exchange ccxt para cripto
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")

DEFAULT_WATCHLIST = {
    "crypto": ["BTC/USDT", "ETH/USDT", "SOL/USDT"],
    "stock": ["AAPL", "NVDA", "TSLA", "SPY"],
}

# Sesiones (hora local de cada mercado; el horario de verano se gestiona solo)
SESSIONS = {
    "asia":   {"tz": "UTC",              "start": "00:00", "end": "08:00", "label": "Asia"},
    "london": {"tz": "Europe/London",    "start": "08:00", "end": "16:30", "label": "Londres"},
    "ny":     {"tz": "America/New_York", "start": "09:30", "end": "16:00", "label": "Nueva York"},
    "pre":    {"tz": "America/New_York", "start": "04:00", "end": "09:30", "label": "Premarket"},
}

TIMEFRAMES = ["15m", "1h", "4h", "1d", "1w"]
