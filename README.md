# Market Desk

Manual de uso completo: `INSTRUCCIONES.pdf`.

Dashboard de cripto y acciones: detección de patrones de velas y estructura (martillo, estrella fugaz, envolventes, tres cuervos, rupturas, trampas de toro/oso, CHoCH, divergencias, bull run) con alertas, niveles del día anterior (PDH/PDL/cierre), sesiones Asia/Londres (cripto) o premarket (acciones), sesgo del día, análisis técnico multi-timeframe, derivados y sentimiento, fundamentales, posición abierta y análisis con IA.

## En local
**Windows:** doble clic en `iniciar.bat` (necesita Python instalado). Se abre solo en el navegador.

Manual:
```bash
pip install -r requirements.txt
cp .env.example .env        # rellena ANTHROPIC_API_KEY si quieres la pestaña IA
uvicorn app.main:app --port 8000
```
Abre http://localhost:8000. Prueba sin internet con `DEMO=1`.

## Compartir con un enlace (Render)
1. Sube esta carpeta a un repositorio **privado** de GitHub.
2. En render.com: New → Blueprint → elige el repo (usa `render.yaml`).
3. Define `APP_PASSWORD` y `ANTHROPIC_API_KEY`. Render te da una URL `https://market-desk-xxxx.onrender.com`.
4. Comparte la URL y la contraseña con tu hermano (el usuario puede ser cualquiera).

Región Frankfurt: Binance bloquea las peticiones desde servidores en EE. UU.

## Atajos
`1`–`5` cambian el timeframe · `L` rota el layout · arrastra la barra central para redimensionar.

## Datos
- Cripto: Binance (velas, funding, open interest, ratio long/short), alternative.me (Fear & Greed), CoinGecko (dominancia).
- Acciones y macro: Yahoo Finance (yfinance). Para la bolsa española usa sufijo `.MC` (SAN.MC, ITX.MC).
- Las posiciones se guardan en el navegador de cada uno; la lista de seguimiento, en el servidor (compartida).
