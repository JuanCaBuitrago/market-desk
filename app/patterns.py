"""Detección de patrones de velas y de estructura.

Cada señal: time, name, dir (alcista/bajista/neutral), kind (vela/estructura/momentum/divergencia),
strength 1-3, status (confirmada/pendiente/no confirmada/—), desc, level (opcional).

Reglas de fuerza: base del patrón, +1 si se forma sobre un nivel clave, +1 si el volumen es alto
(>1,3x la media de 20), -1 si no se confirmó. Confirmación: en las 2 velas siguientes cierre por
encima del máximo (alcista) o por debajo del mínimo (bajista) de la vela del patrón.
"""
import numpy as np
import pandas as pd

from .indicators import ema, rsi, atr

UP, DN, NE = "alcista", "bajista", "neutral"


def _prev_day_levels(df):
    day = df.index.floor("1D")
    g = df.groupby(day).agg(h=("high", "max"), l=("low", "min"))
    g = g.shift(1)
    return g.h.reindex(day).values, g.l.reindex(day).values


def detect(df: pd.DataFrame, tf: str, lookback: int = 400):
    df = df.tail(lookback + 60)
    n = len(df)
    if n < 40:
        return []
    o, h, l, c, v = (df[k].values.astype(float) for k in ("open", "high", "low", "close", "volume"))
    t = [int(x.timestamp()) for x in df.index]
    body = np.abs(c - o)
    rng = np.maximum(h - l, 1e-12)
    upper = h - np.maximum(o, c)
    lower = np.minimum(o, c) - l
    bull = c > o
    bear = c < o
    a = atr(df).values
    e20 = ema(df.close, 20).values
    e50 = ema(df.close, 50).values
    r = rsi(df.close).values
    vavg = pd.Series(v).rolling(20).mean().shift(1).values
    hivol = v > 1.3 * np.nan_to_num(vavg, nan=np.inf)
    intraday = tf in ("15m", "1h", "4h")

    # niveles por vela: día anterior (intradía) + canal de 20 velas previas
    don_h = pd.Series(h).rolling(50).max().shift(1).values
    don_l = pd.Series(l).rolling(50).min().shift(1).values
    if intraday:
        pdh, pdl = _prev_day_levels(df)
    else:
        pdh = pdl = np.full(n, np.nan)

    def levels_at(i):
        out = []
        for name, val in (("máx. día anterior", pdh[i]), ("mín. día anterior", pdl[i]),
                          ("máx. 50 velas", don_h[i]), ("mín. 50 velas", don_l[i])):
            if not np.isnan(val):
                out.append((name, val))
        return out

    def near_level(i):
        tol = 0.25 * a[i]
        for name, val in levels_at(i):
            if l[i] - tol <= val <= h[i] + tol:
                return name, val
        return None

    def trend(i):
        if i < 6:
            return NE
        if c[i - 1] < e20[i - 1] and c[i - 1] < c[i - 6]:
            return DN
        if c[i - 1] > e20[i - 1] and c[i - 1] > c[i - 6]:
            return UP
        return NE

    sig = []

    def add(i, name, d, kind, base, desc, confirm=True, level=None):
        lvl = level or (near_level(i) if kind == "vela" else None)
        s = base + (1 if lvl else 0) + (1 if hivol[i] else 0)
        status = "—"
        if confirm and d != NE:
            nxt = c[i + 1:i + 3]
            if len(nxt) == 0:
                status = "pendiente"
            elif (d == UP and (nxt > h[i]).any()) or (d == DN and (nxt < l[i]).any()):
                status = "confirmada"
                s += 1
            elif len(nxt) >= 2:
                status = "no confirmada"
                s -= 1
            else:
                status = "pendiente"
        txt = desc
        if lvl:
            txt += f" Sobre nivel clave: {lvl[0]} ({lvl[1]:,.2f})."
        if hivol[i]:
            txt += " Con volumen alto."
        sig.append({"time": t[i], "idx": i, "name": name, "dir": d, "kind": kind,
                    "strength": int(max(1, min(3, s))), "status": status, "desc": txt,
                    "level": float(lvl[1]) if lvl else None})

    # ---------------- patrones de velas ----------------
    for i in range(25, n):
        tr = trend(i)
        meaningful = rng[i] >= 0.5 * a[i]
        # 1 vela
        if meaningful and lower[i] >= 2 * body[i] and upper[i] <= 0.15 * rng[i] and body[i] > 0.03 * rng[i]:
            if tr == DN:
                add(i, "Martillo", UP, "vela", 1, "Mecha inferior larga tras caída: rechazo de precios bajos.")
            elif tr == UP:
                add(i, "Hombre colgado", DN, "vela", 1, "Mecha inferior larga tras subida: posible agotamiento.")
        elif meaningful and upper[i] >= 2 * body[i] and lower[i] <= 0.15 * rng[i] and body[i] > 0.03 * rng[i]:
            if tr == UP:
                add(i, "Estrella fugaz", DN, "vela", 1, "Mecha superior larga tras subida: rechazo de precios altos.")
            elif tr == DN:
                add(i, "Martillo invertido", UP, "vela", 1, "Mecha superior larga tras caída: compradores asomando.")
        elif meaningful and body[i] <= 0.1 * rng[i] and tr != NE and near_level(i):
            if lower[i] >= 0.6 * rng[i]:
                add(i, "Doji libélula", UP if tr == DN else NE, "vela", 1, "Indecisión con rechazo de mínimos.")
            elif upper[i] >= 0.6 * rng[i]:
                add(i, "Doji lápida", DN if tr == UP else NE, "vela", 1, "Indecisión con rechazo de máximos.")
            else:
                add(i, "Doji", NE, "vela", 1, "Indecisión tras tendencia, sobre un nivel.", confirm=False)
        if body[i] >= 0.9 * rng[i] and rng[i] >= 1.5 * a[i]:
            add(i, "Marubozu", UP if bull[i] else DN, "vela", 1, "Vela de fuerza casi sin mechas.", confirm=False)

        # 2 velas
        j = i - 1
        if bear[j] and bull[i] and o[i] <= c[j] and c[i] >= o[j] and body[i] > body[j] and tr == DN and body[i] > 0.4 * a[i]:
            add(i, "Envolvente alcista", UP, "vela", 2, "El cuerpo verde envuelve al rojo anterior tras caída.")
        if bull[j] and bear[i] and o[i] >= c[j] and c[i] <= o[j] and body[i] > body[j] and tr == UP and body[i] > 0.4 * a[i]:
            add(i, "Envolvente bajista", DN, "vela", 2, "El cuerpo rojo envuelve al verde anterior tras subida.")
        if body[j] > 0.6 * a[i] and body[i] < 0.5 * body[j] and max(o[i], c[i]) <= max(o[j], c[j]) \
                and min(o[i], c[i]) >= min(o[j], c[j]) and bull[i] != bull[j] and body[i] > 0:
            if bear[j] and tr == DN:
                add(i, "Harami alcista", UP, "vela", 1, "Vela pequeña dentro de la bajista anterior: la caída pierde fuerza.")
            elif bull[j] and tr == UP:
                add(i, "Harami bajista", DN, "vela", 1, "Vela pequeña dentro de la alcista anterior: la subida pierde fuerza.")
        mid = (o[j] + c[j]) / 2
        if bear[j] and bull[i] and body[j] > 0.6 * a[i] and o[i] <= c[j] and mid < c[i] < o[j] and tr == DN:
            add(i, "Línea penetrante", UP, "vela", 2, "Cierra por encima de la mitad de la vela bajista anterior.")
        if bull[j] and bear[i] and body[j] > 0.6 * a[i] and o[i] >= c[j] and o[j] < c[i] < mid and tr == UP:
            add(i, "Nube oscura", DN, "vela", 2, "Cierra por debajo de la mitad de la vela alcista anterior.")
        if abs(l[i] - l[j]) <= 0.1 * a[i] and bear[j] and bull[i] and tr == DN:
            add(i, "Suelo en pinzas", UP, "vela", 1, "Dos mínimos casi iguales: soporte defendido.")
        if abs(h[i] - h[j]) <= 0.1 * a[i] and bull[j] and bear[i] and tr == UP:
            add(i, "Techo en pinzas", DN, "vela", 1, "Dos máximos casi iguales: resistencia defendida.")

        # 3 velas
        k = i - 2
        tr3 = trend(k)
        if bear[k] and body[k] > 0.6 * a[i] and body[j] < 0.35 * body[k] and bull[i] and c[i] > (o[k] + c[k]) / 2 and tr3 == DN:
            add(i, "Estrella de la mañana", UP, "vela", 2, "Bajista fuerte, vela pequeña y alcista que recupera más de la mitad.")
        if bull[k] and body[k] > 0.6 * a[i] and body[j] < 0.35 * body[k] and bear[i] and c[i] < (o[k] + c[k]) / 2 and tr3 == UP:
            add(i, "Estrella del atardecer", DN, "vela", 2, "Alcista fuerte, vela pequeña y bajista que borra más de la mitad.")
        idx3 = [k, j, i]
        if all(bull[x] for x in idx3) and c[k] < c[j] < c[i] and all(body[x] > 0.5 * a[i] and upper[x] < 0.35 * body[x] for x in idx3) \
                and o[j] >= o[k] and o[i] >= o[j]:
            add(i, "Tres soldados blancos", UP, "vela", 2, "Tres velas alcistas firmes seguidas: presión compradora sostenida.")
        if all(bear[x] for x in idx3) and c[k] > c[j] > c[i] and all(body[x] > 0.5 * a[i] and lower[x] < 0.35 * body[x] for x in idx3) \
                and o[j] <= o[k] and o[i] <= o[j]:
            add(i, "Tres cuervos negros", DN, "vela", 2, "Tres velas bajistas firmes seguidas: presión vendedora sostenida.")

    # ---------------- rompimientos y trampas ----------------
    for i in range(25, n):
        for name, val in levels_at(i):
            is_high = name.startswith("máx")
            if is_high:
                if c[i] > val and c[i - 1] <= val and body[i] > 0.6 * a[i]:
                    held = c[i + 1:i + 3]
                    if len(held) and (held < val).any():
                        add(i + int(np.argmax(held < val)) + 1, "Trampa de toro", DN, "estructura", 2,
                            f"Rompió el {name} y volvió a cerrar por debajo: ruptura fallida.",
                            level=(name, val))
                    else:
                        add(i, "Rompimiento alcista", UP, "estructura", 2 if hivol[i] else 1,
                            f"Cierre por encima del {name}.", confirm=False, level=(name, val))
                elif h[i] > val and c[i] < val and upper[i] >= 0.5 * rng[i] and c[i - 1] < val:
                    add(i, "Trampa de toro", DN, "estructura", 2,
                        f"Barrió el {name} con mecha y cerró por debajo: liquidez tomada arriba.", level=(name, val))
            else:
                if c[i] < val and c[i - 1] >= val and body[i] > 0.6 * a[i]:
                    held = c[i + 1:i + 3]
                    if len(held) and (held > val).any():
                        add(i + int(np.argmax(held > val)) + 1, "Trampa de oso", UP, "estructura", 2,
                            f"Perdió el {name} y volvió a cerrar por encima: ruptura fallida.",
                            level=(name, val))
                    else:
                        add(i, "Rompimiento bajista", DN, "estructura", 2 if hivol[i] else 1,
                            f"Cierre por debajo del {name}.", confirm=False, level=(name, val))
                elif l[i] < val and c[i] > val and lower[i] >= 0.5 * rng[i] and c[i - 1] > val:
                    add(i, "Trampa de oso", UP, "estructura", 2,
                        f"Barrió el {name} con mecha y cerró por encima: liquidez tomada abajo.", level=(name, val))

    # ---------------- estructura (pivotes) y divergencias ----------------
    K = 3
    piv_h = [i for i in range(K, n - K) if h[i] == h[i - K:i + K + 1].max()]
    piv_l = [i for i in range(K, n - K) if l[i] == l[i - K:i + K + 1].min()]
    for i in range(30, n):
        ph = [p for p in piv_h if p <= i - K]
        pl = [p for p in piv_l if p <= i - K]
        if len(ph) >= 2 and len(pl) >= 2:
            # bajista: máximos decrecientes; cierre por encima del último máximo
            if h[ph[-1]] < h[ph[-2]] and c[i] > h[ph[-1]] and c[i - 1] <= h[ph[-1]]:
                add(i, "Cambio de estructura alcista", UP, "estructura", 2,
                    "Tras máximos decrecientes, cierra por encima del último máximo relevante (CHoCH).",
                    confirm=False, level=("último máximo", h[ph[-1]]))
            if l[pl[-1]] > l[pl[-2]] and c[i] < l[pl[-1]] and c[i - 1] >= l[pl[-1]]:
                add(i, "Cambio de estructura bajista", DN, "estructura", 2,
                    "Tras mínimos crecientes, cierra por debajo del último mínimo relevante (CHoCH).",
                    confirm=False, level=("último mínimo", l[pl[-1]]))
    for a_, b_ in zip(piv_h, piv_h[1:]):
        if 3 <= b_ - a_ <= 40 and h[b_] > h[a_] and r[b_] < r[a_] - 2 and r[a_] > 55:
            add(b_ + K, "Divergencia bajista RSI", DN, "divergencia", 2,
                f"Máximo más alto en precio pero RSI más bajo ({r[a_]:.0f}→{r[b_]:.0f}): alerta de reversión.",
                confirm=False)
    for a_, b_ in zip(piv_l, piv_l[1:]):
        if 3 <= b_ - a_ <= 40 and l[b_] < l[a_] and r[b_] > r[a_] + 2 and r[a_] < 45:
            add(b_ + K, "Divergencia alcista RSI", UP, "divergencia", 2,
                f"Mínimo más bajo en precio pero RSI más alto ({r[a_]:.0f}→{r[b_]:.0f}): alerta de reversión.",
                confirm=False)

    # ---------------- momentum: bull run / bear run ----------------
    run_prev = None
    for i in range(25, n):
        w = slice(i - 4, i + 1)
        hl = (np.diff(l[w]) > 0).sum()
        lh = (np.diff(h[w]) < 0).sum()
        up = c[i] > e20[i] > e50[i] and e20[i] > e20[i - 3] and hl >= 3 and bull[w].sum() >= 3 and (c[i] - c[i - 4]) > 1.5 * a[i]
        dn = c[i] < e20[i] < e50[i] and e20[i] < e20[i - 3] and lh >= 3 and bear[w].sum() >= 3 and (c[i - 4] - c[i]) > 1.5 * a[i]
        state = UP if up else DN if dn else None
        if state and state != run_prev:
            if state == UP:
                add(i, "Impulso alcista (bull run)", UP, "momentum", 2,
                    "Mínimos crecientes, precio sobre EMA 20 y 50 y avance de más de 1,5 ATR en 5 velas.", confirm=False)
            else:
                add(i, "Impulso bajista", DN, "momentum", 2,
                    "Máximos decrecientes, precio bajo EMA 20 y 50 y caída de más de 1,5 ATR en 5 velas.", confirm=False)
        run_prev = state

    # sobreextensión en el último tramo
    if r[-1] >= 75:
        add(n - 1, "RSI sobreextendido", DN, "momentum", 1, f"RSI {r[-1]:.0f}: subida muy estirada, riesgo de corrección.", confirm=False)
    elif r[-1] <= 25:
        add(n - 1, "RSI sobreextendido", UP, "momentum", 1, f"RSI {r[-1]:.0f}: caída muy estirada, riesgo de rebote.", confirm=False)

    # limpiar: dentro de la ventana, sin duplicados cercanos del mismo nombre
    start = n - lookback
    sig = [s for s in sig if s["idx"] >= start and s["idx"] < n]
    sig.sort(key=lambda s: (s["idx"], -s["strength"]))
    out, last = [], {}
    for s in sig:
        k = (s["name"], s["dir"])
        gap = 3 if s["kind"] == "vela" else 12
        if k in last and s["idx"] - last[k] <= gap:
            continue
        last[k] = s["idx"]
        s["bars_ago"] = n - 1 - s["idx"]
        del s["idx"]
        out.append(s)
    return out
