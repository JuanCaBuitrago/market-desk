# Market Desk

**Dashboard de trading para cripto y acciones que convierte datos de mercado en niveles operables, señales de velas y un análisis redactado por IA.**

Lo construí para seguir las inversiones que gestiono con mi hermano. Las preguntas que responde cada mañana: ¿dónde quedaron los stops del día anterior?, ¿qué hicieron Asia y Londres?, ¿el día arranca por encima o por debajo del cierre?, ¿se está formando alguna señal de giro o una trampa?

![Dashboard](docs/dashboard.png)
<sub>Capturas con datos sintéticos del modo demo.</sub>

## Qué hace

| Área | Funcionalidad |
| --- | --- |
| **Niveles clave** | Máximo/mínimo y cierre del día anterior, semana anterior, rangos de las sesiones de Asia y Londres (cripto) o premarket (acciones), con horario de verano gestionado por zona horaria |
| **Sesgo del día** | Precio frente al cierre anterior, posición dentro del rango de ayer, gap de apertura y barridas de liquidez (p. ej. «Londres barrió el máximo de Asia») |
| **Detección de patrones** | 20 patrones de velas (martillo, estrella fugaz, envolventes, estrellas de la mañana/atardecer, tres soldados / tres cuervos…), rompimientos, trampas de toro/oso, cambio de estructura (CHoCH), divergencias RSI e impulsos. Cada señal con fuerza 1–3 y estado de confirmación |
| **Análisis técnico** | Tendencia multi-timeframe (1W/1D/4H/1H), EMA 20/50/200, RSI, MACD, ATR, VWAP, soportes/resistencias por clustering de pivotes y perfil de volumen (POC, VAH, VAL) |
| **Fundamentales** | Cripto: funding, open interest, ratio long/short, Fear & Greed, dominancia BTC. Acciones: valoración, crecimiento, márgenes, precio objetivo, resultados y noticias. Barra macro (S&P 500, Nasdaq, VIX, DXY, US10Y, oro) |
| **Análisis con IA** | La API de Claude recibe los datos ya calculados y redacta escenarios condicionales por niveles. No inventa precios ni da órdenes |
| **Gestión de posición** | Entrada, stop y objetivo dibujados en el gráfico; P&L, múltiplo R y niveles entre el precio y el stop |
| **Alertas** | Aviso y notificación del navegador cuando aparece una señal nueva de fuerza ≥ 2 |

<table><tr>
<td><img src="docs/senales.png" alt="Pestaña de señales"></td>
<td><img src="docs/tecnico.png" alt="Pestaña de análisis técnico"></td>
</tr></table>

## Arquitectura

```
Binance (ccxt) · Binance Futures · Yahoo Finance · CoinGecko · alternative.me
                              │
                    FastAPI  (caché TTL por endpoint)
     ┌──────────────┬─────────┴─────┬────────────────┬───────────────┐
  levels.py   indicators.py    patterns.py    fundamentals.py   analysis.py
  sesiones,    EMA, RSI, MACD,  velas, rupturas, derivados,       lectura por reglas
  sesgo,       ATR, VWAP, S/R,  trampas, CHoCH,   ratios, macro    + Claude API
  barridas     perfil volumen   divergencias
                              │
     Frontend sin build: Lightweight Charts + vanilla JS, layout dividido redimensionable
```

**Decisiones de diseño**

- **El código calcula, el LLM interpreta.** Todos los niveles e indicadores salen de Python; la IA recibe un JSON cerrado con instrucciones de no inventar cifras. Así el análisis es reproducible y verificable.
- **Señales con confirmación explícita.** Cada patrón se puntúa por contexto (tendencia previa, cercanía a un nivel clave, volumen relativo) y solo se marca como confirmado si el precio cierra más allá de su extremo en las dos velas siguientes.
- **Sesiones por zona horaria, no por offset fijo.** Asia, Londres y Nueva York se definen en su hora local con `zoneinfo`, así que los cambios de horario se aplican solos.
- **Despliegue mínimo.** Un único contenedor, frontend estático sin paso de build, autenticación básica opcional y región UE (Binance bloquea servidores en EE. UU.).

## Stack

Python 3.12 · FastAPI · pandas · NumPy · ccxt · yfinance · httpx · Anthropic API · TradingView Lightweight Charts · JavaScript · Docker · Render

## Ejecutar

```bash
pip install -r requirements.txt
cp .env.example .env          # ANTHROPIC_API_KEY opcional (pestaña IA)
uvicorn app.main:app --port 8000
```

- **Windows:** doble clic en `iniciar.bat`.
- **Sin conexión:** `DEMO=1` genera datos sintéticos.
- **Docker / Render:** `Dockerfile` y `render.yaml` incluidos; `APP_PASSWORD` activa la contraseña.

Manual de usuario completo en [`INSTRUCCIONES.pdf`](INSTRUCCIONES.pdf).

## Estructura

```
app/
  main.py          API y servidor estático
  data.py          descarga de velas (cripto / acciones / demo) y caché
  levels.py        niveles del día y semana anteriores, sesiones, sesgo
  indicators.py    indicadores técnicos, S/R, perfil de volumen
  patterns.py      detección de patrones de velas y estructura
  fundamentals.py  derivados, sentimiento, ratios, macro
  analysis.py      lectura por reglas y prompt para Claude
static/            frontend (HTML, CSS, JS, librerías vendorizadas)
```

## Próximos pasos

- Alertas en segundo plano sobre toda la lista de seguimiento, no solo el gráfico abierto
- Backtesting de las señales para calibrar los umbrales con datos reales
- Fuente de datos en tiempo real para acciones (Alpaca / Polygon) y streaming por WebSocket

---

Herramienta de información y análisis; no es asesoramiento financiero.

**Autor:** Juan Carlos Buitrago · [GitHub](https://github.com/JuanCaBuitrago)
