/* Market Desk — frontend */
const LW = LightweightCharts;
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const store = {
  get: (k, d) => { try { const v = localStorage.getItem(k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set: (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} },
};
const TZ = 'Europe/Madrid';
const COLORS = { daily: '#e8c547', asia: '#b07cff', london: '#39b6ff', pre: '#ff8a3d', week: '#9aa4b2',
  vp: '#ff6fb5', sr: '#6c7a91', entry: '#4f8cff', stop: '#f0506e', target: '#22c48a' };

const S = {
  symbol: store.get('symbol', 'BTC/USDT'), tf: store.get('tf', '1h'), layout: store.get('layout', 'split-h'),
  ov: store.get('ov', {}), overview: null, chartData: null, priceLines: [], timers: [],
  sigf: store.get('sigf', { min: 2, conf: false, kinds: { vela: true, estructura: true, momentum: true, divergencia: true } }),
  seen: new Set(), seenInit: new Set(),
};

/* ---------- utils ---------- */
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
function fmt(x, d) {
  if (x == null || isNaN(x)) return '—';
  const a = Math.abs(x);
  const dec = d ?? (a >= 1000 ? 2 : a >= 1 ? 2 : a >= 0.01 ? 4 : 6);
  return x.toLocaleString('es-ES', { minimumFractionDigits: dec, maximumFractionDigits: dec });
}
const pct = (x, d = 2) => x == null ? '—' : `${x > 0 ? '+' : ''}${x.toFixed(d)}%`;
const cls = x => x > 0 ? 'up' : x < 0 ? 'down' : '';
const big = x => x == null ? '—' : x >= 1e12 ? fmt(x / 1e12, 2) + ' T' : x >= 1e9 ? fmt(x / 1e9, 2) + ' B' : x >= 1e6 ? fmt(x / 1e6, 2) + ' M' : fmt(x, 0);
async function api(path, opts) {
  const r = await fetch(path, opts);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.detail || r.statusText);
  return j;
}
const dtf = (o) => new Intl.DateTimeFormat('es-ES', { timeZone: TZ, ...o });
const fTime = dtf({ hour: '2-digit', minute: '2-digit' });
const fDay = dtf({ day: '2-digit', month: 'short' });
const fFull = dtf({ weekday: 'short', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' });

/* ---------- chart ---------- */
const chart = LW.createChart($('#chart'), {
  autoSize: true,
  layout: { background: { type: 'solid', color: '#0a0d13' }, textColor: '#7d8899', fontSize: 11,
    panes: { separatorColor: '#222938', separatorHoverColor: '#4f8cff' } },
  grid: { vertLines: { color: '#131824' }, horzLines: { color: '#131824' } },
  crosshair: { mode: LW.CrosshairMode.Normal },
  rightPriceScale: { borderColor: '#222938' },
  timeScale: { borderColor: '#222938', timeVisible: true, rightOffset: 8,
    tickMarkFormatter: (t, type) => type >= 3 ? fTime.format(t * 1000) : fDay.format(t * 1000) },
  localization: { locale: 'es-ES', timeFormatter: t => fFull.format(t * 1000) },
});
const candle = chart.addSeries(LW.CandlestickSeries, {
  upColor: '#22c48a', downColor: '#f0506e', borderVisible: false, wickUpColor: '#22c48a', wickDownColor: '#f0506e' });
const volume = chart.addSeries(LW.HistogramSeries, { priceScaleId: 'vol', priceFormat: { type: 'volume' }, lastValueVisible: false, priceLineVisible: false });
const markersApi = LW.createSeriesMarkers(candle, []);
volume.priceScale().applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
const line = (color, w = 1, pane = 0, extra = {}) => chart.addSeries(LW.LineSeries,
  { color, lineWidth: w, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false, ...extra }, pane);
const ema20 = line('#4f8cff'), ema50 = line('#f5a524'), ema200 = line('#e34fff', 2);
const vwap = line('#00d1c1', 1, 0, { lineStyle: LW.LineStyle.Dotted });
const rsi = line('#b07cff', 1, 1, { lastValueVisible: true });
rsi.createPriceLine({ price: 70, color: '#f0506e55', lineStyle: 2, axisLabelVisible: false });
rsi.createPriceLine({ price: 30, color: '#22c48a55', lineStyle: 2, axisLabelVisible: false });
let macdS = null;

function setPaneHeights() {
  const panes = chart.panes();
  if (panes[1]) panes[1].setHeight(90);
  if (panes[2]) panes[2].setHeight(90);
}

function toggleMacd(on) {
  if (on && !macdS) {
    macdS = {
      hist: chart.addSeries(LW.HistogramSeries, { priceLineVisible: false, lastValueVisible: false }, 2),
      macd: line('#4f8cff', 1, 2), signal: line('#f5a524', 1, 2),
    };
  } else if (!on && macdS) {
    Object.values(macdS).forEach(s => chart.removeSeries(s));
    macdS = null;
  }
  if (macdS && S.chartData) fillMacd();
  setPaneHeights();
}
function fillMacd() {
  const s = S.chartData.series;
  macdS.hist.setData(s.hist.map(p => ({ ...p, color: p.value >= 0 ? '#22c48a88' : '#f0506e88' })));
  macdS.macd.setData(s.macd); macdS.signal.setData(s.signal);
}

function precisionFor(p) {
  const d = p >= 1000 ? 2 : p >= 1 ? 2 : p >= 0.01 ? 4 : 6;
  return { type: 'price', precision: d, minMove: 1 / 10 ** d };
}

async function loadChart(fit = false) {
  const sym = S.symbol, tf = S.tf;
  try {
    const d = await api(`/api/chart?symbol=${encodeURIComponent(sym)}&tf=${tf}`);
    if (sym !== S.symbol || tf !== S.tf) return;
    S.chartData = d;
    $('#chartMsg').classList.add('hidden');
    const last = d.candles.at(-1);
    candle.applyOptions({ priceFormat: precisionFor(last?.close || 1) });
    candle.setData(d.candles);
    volume.setData(d.candles.map(c => ({ time: c.time, value: c.volume, color: c.close >= c.open ? '#22c48a33' : '#f0506e33' })));
    ema20.setData(d.series.ema20); ema50.setData(d.series.ema50); ema200.setData(d.series.ema200);
    vwap.setData(d.series.vwap || []);
    rsi.setData(d.series.rsi);
    if (macdS) fillMacd();
    S.signals = d.signals || [];
    checkAlerts(sym, tf);
    renderSignals();
    applyVisibility();
    setPaneHeights();
    if (fit) {
      const n = d.candles.length;
      chart.timeScale().setVisibleLogicalRange({ from: Math.max(0, n - 180), to: n + 8 });
    }
    updateHeaderPrice();
  } catch (e) {
    $('#chartMsg').textContent = `No se pudieron cargar las velas: ${e.message}`;
    $('#chartMsg').classList.remove('hidden');
  }
}

function applyVisibility() {
  const on = k => S.ov[k] !== false && (S.ov[k] ?? defaultOv[k]);
  [ema20, ema50, ema200].forEach(s => s.applyOptions({ visible: !!on('ema') }));
  vwap.applyOptions({ visible: !!on('vwap') && ['15m', '1h', '4h'].includes(S.tf) });
  toggleMacd(!!on('macd'));
  drawLevels();
  drawMarkers();
}
const defaultOv = { signals: true, daily: true, sessions: true, weekly: false, vp: false, sr: false, ema: true, vwap: true, macd: false, pos: true };
const ovOn = k => S.ov[k] ?? defaultOv[k];

function drawLevels() {
  S.priceLines.forEach(l => candle.removePriceLine(l));
  S.priceLines = [];
  const ov = S.overview; if (!ov) return;
  const L = ov.levels, T = ov.technical;
  const add = (price, color, title, style = LW.LineStyle.Dashed, width = 1) => {
    if (price == null) return;
    S.priceLines.push(candle.createPriceLine({ price, color, title, lineStyle: style, lineWidth: width, axisLabelVisible: true }));
  };
  if (ovOn('daily')) {
    add(L.PDH, COLORS.daily, 'PDH', LW.LineStyle.Solid, 1);
    add(L.PDL, COLORS.daily, 'PDL', LW.LineStyle.Solid, 1);
    add(L.PDC, COLORS.daily, 'Cierre ant.', LW.LineStyle.Dotted);
  }
  if (ovOn('sessions')) {
    L.sessions.forEach(s => {
      const c = COLORS[s.key] || '#aaa';
      add(s.high, c, `${s.label} H`); add(s.low, c, `${s.label} L`);
    });
  }
  if (ovOn('weekly')) { add(L.PWH, COLORS.week, 'PWH', LW.LineStyle.LargeDashed); add(L.PWL, COLORS.week, 'PWL', LW.LineStyle.LargeDashed); }
  if (ovOn('vp')) {
    const v = T.volume_profile_1h;
    add(v.poc, COLORS.vp, 'POC', LW.LineStyle.Solid, 2); add(v.vah, COLORS.vp, 'VAH', LW.LineStyle.Dotted); add(v.val, COLORS.vp, 'VAL', LW.LineStyle.Dotted);
  }
  if (ovOn('sr')) {
    T.sr_daily.resistances.forEach(r => add(r.price, COLORS.sr, `R (${r.touches})`, LW.LineStyle.SparseDotted));
    T.sr_daily.supports.forEach(r => add(r.price, COLORS.sr, `S (${r.touches})`, LW.LineStyle.SparseDotted));
  }
  const p = getPos();
  if (ovOn('pos') && p) {
    add(p.entry, COLORS.entry, `Entrada ${p.side === 'long' ? '▲' : '▼'}`, LW.LineStyle.Solid, 2);
    add(p.stop, COLORS.stop, 'Stop', LW.LineStyle.Solid, 1);
    add(p.target, COLORS.target, 'Objetivo', LW.LineStyle.Solid, 1);
  }
}


/* ---------- señales / patrones ---------- */
const SHORT = { 'Martillo': 'Martillo', 'Hombre colgado': 'H. colgado', 'Estrella fugaz': 'E. fugaz', 'Martillo invertido': 'M. invertido',
  'Doji libélula': 'Doji', 'Doji lápida': 'Doji', 'Doji': 'Doji', 'Marubozu': 'Marubozu', 'Envolvente alcista': 'Envolvente',
  'Envolvente bajista': 'Envolvente', 'Harami alcista': 'Harami', 'Harami bajista': 'Harami', 'Línea penetrante': 'Penetrante',
  'Nube oscura': 'Nube oscura', 'Suelo en pinzas': 'Pinzas', 'Techo en pinzas': 'Pinzas', 'Estrella de la mañana': 'E. mañana',
  'Estrella del atardecer': 'E. atardecer', 'Tres soldados blancos': '3 soldados', 'Tres cuervos negros': '3 cuervos',
  'Trampa de toro': 'TRAMPA', 'Trampa de oso': 'TRAMPA', 'Rompimiento alcista': 'Ruptura', 'Rompimiento bajista': 'Ruptura',
  'Cambio de estructura alcista': 'CHoCH', 'Cambio de estructura bajista': 'CHoCH', 'Divergencia bajista RSI': 'Div. RSI',
  'Divergencia alcista RSI': 'Div. RSI', 'Impulso alcista (bull run)': 'BULL RUN', 'Impulso bajista': 'Impulso ▼', 'RSI sobreextendido': 'RSI' };
const KIND_LABEL = { vela: 'Vela', estructura: 'Estructura', momentum: 'Momentum', divergencia: 'Divergencia' };

function filteredSignals() {
  const f = S.sigf;
  return (S.signals || []).filter(x => x.strength >= f.min && f.kinds[x.kind] !== false && (!f.conf || x.status === 'confirmada' || x.status === '—'));
}

function drawMarkers() {
  if (!ovOn('signals')) { markersApi.setMarkers([]); return; }
  const m = filteredSignals().map(x => {
    const up = x.dir === 'alcista', dn = x.dir === 'bajista';
    const trap = x.name.startsWith('Trampa');
    return { time: x.time, position: up ? 'belowBar' : dn ? 'aboveBar' : 'inBar',
      shape: up ? 'arrowUp' : dn ? 'arrowDown' : 'circle',
      color: trap ? '#f5a524' : up ? '#22c48a' : dn ? '#f0506e' : '#9aa4b2',
      size: x.strength >= 3 ? 1.4 : 1, text: (x.bars_ago <= 20 || x.strength >= 3 && x.bars_ago <= 80) ? (SHORT[x.name] || x.name) : '' };
  }).sort((a, b) => a.time - b.time);
  markersApi.setMarkers(m);
}

function stars(n) { return '●'.repeat(n) + '○'.repeat(3 - n); }
function statusPill(st) {
  if (!st || st === '—') return '';
  return `<span class="st ${st === 'no confirmada' ? 'no' : st}">${esc(st)}</span>`;
}

function renderSignals() {
  const list = filteredSignals().slice().reverse();
  const recent = list.filter(x => x.bars_ago <= 4);
  const cnt = $('#sigCount');
  cnt.textContent = recent.length || '';
  cnt.classList.toggle('hot', recent.some(x => x.bars_ago <= 1));
  $$('#strSeg button').forEach(b => b.classList.toggle('on', +b.dataset.min === S.sigf.min));
  $('#onlyConf').checked = S.sigf.conf;
  $$('#kindFilter input').forEach(i => i.checked = S.sigf.kinds[i.dataset.kind] !== false);
  if (!list.length) { $('#sigList').innerHTML = '<p class="muted">Sin señales con estos filtros en este timeframe.</p>'; return; }
  $('#sigList').innerHTML = `<p class="muted" style="margin:0 0 6px">${list.length} señales en ${S.tf.toUpperCase()} · clic para verla en el gráfico</p>` +
    list.slice(0, 80).map(x => {
      const ic = x.dir === 'alcista' ? '<span class="up">▲</span>' : x.dir === 'bajista' ? '<span class="down">▼</span>' : '<span class="muted">•</span>';
      const ago = x.bars_ago === 0 ? 'vela actual' : x.bars_ago === 1 ? 'vela anterior' : `hace ${x.bars_ago} velas`;
      return `<div class="sig ${x.bars_ago <= 1 ? 'new' : ''}" data-t="${x.time}">
        <div class="ic">${ic}</div>
        <div><span class="nm">${esc(x.name)}</span>${statusPill(x.status)}</div>
        <div class="meta"><span class="dots" title="Fuerza ${x.strength}/3">${stars(x.strength)}</span><br>${esc(fFull.format(x.time * 1000))} · ${ago}</div>
        <div class="ds">${esc(KIND_LABEL[x.kind] || '')} · ${esc(x.desc)}</div></div>`;
    }).join('');
  $$('#sigList .sig').forEach(el => el.onclick = () => goTo(+el.dataset.t));
}

function goTo(time) {
  const i = S.chartData?.candles.findIndex(c => c.time === time);
  if (i == null || i < 0) return;
  chart.timeScale().setVisibleLogicalRange({ from: i - 60, to: i + 25 });
}

function saveSigf() { store.set('sigf', S.sigf); renderSignals(); drawMarkers(); }
$$('#strSeg button').forEach(b => b.onclick = () => { S.sigf.min = +b.dataset.min; saveSigf(); });
$('#onlyConf').onchange = e => { S.sigf.conf = e.target.checked; saveSigf(); };
$$('#kindFilter input').forEach(i => i.onchange = () => { S.sigf.kinds[i.dataset.kind] = i.checked; saveSigf(); });

/* alertas: señales nuevas (vela actual o anterior, fuerza >= 2) */
$('#alertsOn').checked = store.get('alerts', false);
$('#alertsOn').onchange = async e => {
  store.set('alerts', e.target.checked);
  if (e.target.checked && 'Notification' in window && Notification.permission === 'default') {
    try { await Notification.requestPermission(); } catch {}
  }
};
function checkAlerts(sym, tf) {
  const ctx = sym + '|' + tf;
  const fresh = (S.signals || []).filter(x => x.bars_ago <= 1 && x.strength >= 2);
  const first = !S.seenInit.has(ctx);
  S.seenInit.add(ctx);
  for (const x of fresh) {
    const key = `${ctx}|${x.time}|${x.name}`;
    if (S.seen.has(key)) continue;
    S.seen.add(key);
    if (first || !$('#alertsOn').checked) continue;
    toast(x, sym, tf);
  }
}
function toast(x, sym, tf) {
  const el = document.createElement('div');
  el.className = 'toast ' + (x.dir === 'alcista' ? 'up' : x.dir === 'bajista' ? 'down' : '');
  el.innerHTML = `<b>${esc(sym)} · ${esc(tf.toUpperCase())}: ${esc(x.name)}</b><small>Fuerza ${x.strength}/3 · ${esc(x.desc)}</small>`;
  el.onclick = () => { el.remove(); $('#tabs button[data-tab="senales"]').click(); goTo(x.time); };
  $('#toasts').prepend(el);
  setTimeout(() => el.remove(), 30000);
  try {
    if ('Notification' in window && Notification.permission === 'granted')
      new Notification(`${sym} ${tf.toUpperCase()}: ${x.name}`, { body: `Fuerza ${x.strength}/3 · ${x.desc}` });
  } catch {}
}

/* ---------- overview / side panel ---------- */
async function loadOverview() {
  const sym = S.symbol;
  try {
    const d = await api(`/api/overview?symbol=${encodeURIComponent(sym)}`);
    if (sym !== S.symbol) return;
    S.overview = d;
    renderBias(); renderResumen(); renderNiveles(); renderTecnico(); renderFundamental(); renderPos();
    drawLevels(); updateHeaderPrice();
  } catch (e) {
    $('#biasCard').innerHTML = `<div class="err" style="grid-column:span 2">Error cargando análisis: ${esc(e.message)}</div>`;
  }
}

function lastPrice() {
  return S.chartData?.candles.at(-1)?.close ?? S.overview?.levels.price;
}

function updateHeaderPrice() {
  $('#symName').textContent = S.symbol;
  const p = lastPrice(); const L = S.overview?.levels;
  $('#symPrice').textContent = fmt(p);
  if (L && p) {
    const c = (p / L.PDC - 1) * 100;
    $('#symChg').textContent = `${pct(c)} vs cierre`;
    $('#symChg').className = 'chg ' + cls(c);
  }
  document.title = `${fmt(p)} · ${S.symbol} — Market Desk`;
}

function renderBias() {
  const L = S.overview.levels, b = L.bias;
  const up = b.direction === 'arriba';
  const gap = b.gap ? ` · ${b.gap.type} ${pct(b.gap.pct)}` : '';
  const open = b.open_vs_close_pct != null && L.type === 'crypto' && L.ny_open
    ? ` · apertura NY ${pct(b.open_vs_close_pct)}` : '';
  $('#biasCard').innerHTML = `
    <div class="big ${up ? 'up' : 'down'}">${up ? '▲' : '▼'} ${pct(b.vs_close_pct)}</div>
    <div class="t1">El día va ${up ? 'POR ENCIMA' : 'POR DEBAJO'} del cierre anterior (${fmt(L.PDC)})</div>
    <div class="t2">${esc(b.range)}${gap}${open} · día anterior ${esc(L.prev_day)}</div>`;
}

function renderResumen() {
  const R = S.overview.reading, p = lastPrice();
  const ladder = [...R.nearest, { name: 'PRECIO', price: p, now: true }].sort((a, b) => b.price - a.price);
  $('#tab-resumen').innerHTML = `
    <h3>Lectura</h3><ul class="bul">${R.bullets.map(x => `<li>${esc(x)}</li>`).join('')}</ul>
    <h3>Escenarios por niveles</h3>
    ${R.scenarios.map(s => `<div class="scen ${s.startsWith('Alcista') ? 'bull' : 'bear'}">${esc(s)}</div>`).join('')}
    <h3>Escalera de niveles cercanos</h3>
    <div class="ladder">${ladder.map(l => `<div class="r ${l.now ? 'now' : ''}"><span>${esc(l.name)}</span><span>${fmt(l.price)}</span>
      <span class="${cls(l.dist_pct)}" style="text-align:right">${l.now ? '' : pct(l.dist_pct)}</span></div>`).join('')}</div>`;
}

function renderNiveles() {
  const L = S.overview.levels, T = S.overview.technical, p = lastPrice();
  const rows = [
    ['PDH · máx. día anterior', L.PDH, COLORS.daily, 'daily'], ['PDL · mín. día anterior', L.PDL, COLORS.daily, 'daily'],
    ['Cierre día anterior', L.PDC, COLORS.daily, 'daily'],
    ['PWH · máx. semana anterior', L.PWH, COLORS.week, 'weekly'], ['PWL · mín. semana anterior', L.PWL, COLORS.week, 'weekly'],
    ['Máx. de hoy', L.today_high, '#d7dde8'], ['Mín. de hoy', L.today_low, '#d7dde8'],
    ['POC (perfil vol. 1H)', T.volume_profile_1h.poc, COLORS.vp, 'vp'],
  ];
  if (L.ny_open) rows.push([L.type === 'crypto' ? 'Precio apertura NY' : 'Apertura regular', L.ny_open, '#d7dde8']);
  L.sessions.forEach(s => {
    rows.push([`${s.label} máx.${s.live ? ' ●' : ''}`, s.high, COLORS[s.key], 'sessions']);
    rows.push([`${s.label} mín.${s.live ? ' ●' : ''}`, s.low, COLORS[s.key], 'sessions']);
  });
  rows.push(['PRECIO ACTUAL', p, '#4f8cff', null, true]);
  rows.sort((a, b) => (b[1] ?? -1) - (a[1] ?? -1));
  const sess = L.sessions.map(s => `${s.label}: ${fTime.format(s.start * 1000)}–${fTime.format(s.end * 1000)}`).join(' · ');
  $('#tab-niveles').innerHTML = `
    <table class="t"><tr><th>Nivel</th><th style="text-align:right">Precio</th><th style="text-align:right">Distancia</th></tr>
    ${rows.filter(r => r[1] != null).map(([n, v, c, ov, now]) => `<tr class="${now ? 'now' : 'lvl'}" data-ov="${ov || ''}">
      <td><i class="tag" style="background:${c}"></i>${esc(n).replace('●', '<span class="live-dot">● en curso</span>')}</td>
      <td class="n">${fmt(v)}</td><td class="n ${cls(v - p)}">${now ? '' : pct((v / p - 1) * 100)}</td></tr>`).join('')}
    </table>
    <p class="muted" style="margin-top:10px">Horario sesiones (Madrid): ${esc(sess) || '—'}.<br>
    ${L.type === 'crypto' ? 'Día cripto = 00:00–24:00 UTC.' : 'Día = sesión regular NY (15:30–22:00 Madrid).'} Clic en un nivel para mostrarlo en el gráfico.</p>
    ${L.events.length ? `<h3>Barridas de liquidez</h3><ul class="bul">${L.events.map(e => `<li>${esc(e)}</li>`).join('')}</ul>` : ''}`;
  $$('#tab-niveles tr.lvl').forEach(tr => tr.onclick = () => {
    const k = tr.dataset.ov; if (!k) return;
    S.ov[k] = true; store.set('ov', S.ov); syncOverlayInputs(); drawLevels();
  });
}

function renderTecnico() {
  const T = S.overview.technical, d = T.daily, p = lastPrice();
  const pill = t => `<span class="pill ${t === 'n/d' ? 'nd' : t}">${t}</span>`;
  const srRows = (arr, kind) => arr.map(x => `<tr><td>${kind} <span class="muted">(${x.touches} toques)</span></td><td class="n">${fmt(x.price)}</td><td class="n ${cls(x.price - p)}">${pct((x.price / p - 1) * 100)}</td></tr>`).join('');
  $('#tab-tecnico').innerHTML = `
    <h3>Tendencia multi-timeframe</h3>
    <table class="t"><tr><th>TF</th><th>Tendencia</th><th style="text-align:right">Score</th><th style="text-align:right">RSI</th></tr>
    ${Object.entries(T.mtf).map(([k, v]) => `<tr><td>${k.toUpperCase()}</td><td>${pill(v.trend)}</td><td class="n">${v.score > 0 ? '+' : ''}${v.score}</td><td class="n">${v.rsi ?? '—'}</td></tr>`).join('')}
    </table>
    <h3>Diario</h3>
    <div class="cards">
      <div class="card"><div class="k">EMA 20</div><div class="v ${cls(p - d.ema20)}">${fmt(d.ema20)}</div><div class="s">${pct((p / d.ema20 - 1) * 100)}</div></div>
      <div class="card"><div class="k">EMA 50</div><div class="v ${cls(p - d.ema50)}">${fmt(d.ema50)}</div><div class="s">${pct((p / d.ema50 - 1) * 100)}</div></div>
      <div class="card"><div class="k">EMA 200</div><div class="v ${cls(p - d.ema200)}">${fmt(d.ema200)}</div><div class="s">${d.ema200 ? pct((p / d.ema200 - 1) * 100) : 'histórico corto'}</div></div>
      <div class="card"><div class="k">RSI 14</div><div class="v">${d.rsi}</div><div class="s">${d.rsi >= 70 ? 'sobrecompra' : d.rsi <= 30 ? 'sobreventa' : 'neutral'}</div></div>
      <div class="card"><div class="k">MACD</div><div class="v ${d.macd_cross === 'alcista' ? 'up' : 'down'}">${d.macd_cross}</div><div class="s">hist ${fmt(d.macd_hist)}</div></div>
      <div class="card"><div class="k">ATR 14</div><div class="v">${fmt(d.atr)}</div><div class="s">${d.atr_pct}% del precio</div></div>
    </div>
    <h3>Soportes y resistencias (diario)</h3>
    <table class="t">${srRows(T.sr_daily.resistances.slice().reverse(), 'R')}${srRows(T.sr_daily.supports, 'S')}</table>
    <h3>Soportes y resistencias (1H)</h3>
    <table class="t">${srRows(T.sr_1h.resistances.slice().reverse(), 'R')}${srRows(T.sr_1h.supports, 'S')}</table>
    <h3>Perfil de volumen (1H, últimas 300 velas)</h3>
    <div class="cards">
      <div class="card"><div class="k">VAH</div><div class="v">${fmt(T.volume_profile_1h.vah)}</div></div>
      <div class="card"><div class="k">POC</div><div class="v">${fmt(T.volume_profile_1h.poc)}</div></div>
      <div class="card"><div class="k">VAL</div><div class="v">${fmt(T.volume_profile_1h.val)}</div></div>
    </div>`;
}

function renderFundamental() {
  const F = S.overview.fundamentals || {}, type = S.overview.levels.type;
  const card = (k, v, s = '', c = '') => `<div class="card"><div class="k">${k}</div><div class="v ${c}">${v}</div><div class="s">${s}</div></div>`;
  let html = '';
  if (F.error) html += `<p class="err">${esc(F.error)}</p>`;
  if (type === 'crypto') {
    const fg = F.fear_greed;
    html += `<h3>Derivados (Binance Futures)</h3><div class="cards">
      ${card('Funding', F.funding_rate_pct != null ? pct(F.funding_rate_pct, 4) : '—', F.funding_rate_pct > 0.03 ? 'largos cargados' : F.funding_rate_pct < 0 ? 'cortos pagando' : 'neutral', cls(F.funding_rate_pct))}
      ${card('Open interest', F.open_interest_usd ? '$' + big(F.open_interest_usd) : '—', '24h ' + pct(F.oi_change_24h_pct), cls(F.oi_change_24h_pct))}
      ${card('Long/Short', F.long_short_ratio != null ? fmt(F.long_short_ratio) : '—', 'ratio de cuentas')}
    </div>
    <h3>Sentimiento y mercado</h3><div class="cards">
      <div class="card"><div class="k">Fear & Greed</div><div class="v">${fg ? fg.value : '—'}</div><div class="s">${fg ? esc(fg.label) : ''}</div>
        ${fg ? `<div class="gauge"><i style="left:${fg.value}%"></i></div>` : ''}</div>
      ${card('Dominancia BTC', F.btc_dominance != null ? F.btc_dominance + '%' : '—')}
      ${card('Market cap 24h', pct(F.mcap_change_24h_pct), 'total cripto', cls(F.mcap_change_24h_pct))}
    </div>`;
  } else {
    const p = lastPrice();
    const up = F.targetMeanPrice ? (F.targetMeanPrice / p - 1) * 100 : null;
    const r = v => v == null ? '—' : pct(v * 100, 1);
    html += `<h3>${esc(F.longName || S.symbol)}</h3><p class="muted" style="margin:-4px 0 10px">${esc([F.sector, F.industry].filter(Boolean).join(' · '))}</p>
    <div class="cards">
      ${card('Capitalización', F.marketCap ? '$' + big(F.marketCap) : '—')}
      ${card('PER', F.trailingPE ? fmt(F.trailingPE, 1) : '—', 'forward ' + (F.forwardPE ? fmt(F.forwardPE, 1) : '—'))}
      ${card('P/VC', F.priceToBook ? fmt(F.priceToBook, 1) : '—')}
      ${card('Crec. ingresos', r(F.revenueGrowth), 'interanual', cls(F.revenueGrowth))}
      ${card('Crec. beneficio', r(F.earningsGrowth), 'interanual', cls(F.earningsGrowth))}
      ${card('Margen neto', r(F.profitMargins))}
      ${card('Deuda/Patrimonio', F.debtToEquity != null ? fmt(F.debtToEquity, 1) : '—')}
      ${card('Beta', F.beta != null ? fmt(F.beta, 2) : '—')}
      ${card('Short float', r(F.shortPercentOfFloat))}
      ${card('Precio objetivo', F.targetMeanPrice ? fmt(F.targetMeanPrice) : '—', up != null ? `${pct(up, 1)} · ${esc(F.recommendationKey || '')} (${F.numberOfAnalystOpinions ?? '?'})` : '', cls(up))}
      ${card('Próximos resultados', F.earnings_date ? esc(F.earnings_date.slice(0, 10)) : '—')}
      ${card('Rango 52s', F.fiftyTwoWeekLow ? `${fmt(F.fiftyTwoWeekLow)}–${fmt(F.fiftyTwoWeekHigh)}` : '—')}
    </div>`;
  }
  const news = F.news || [];
  html += `<h3>Noticias</h3>${news.length ? `<div class="news">${news.map(n => `<a href="${esc(n.url || '#')}" target="_blank" rel="noopener">${esc(n.title)}<small>${esc(n.source || '')} ${n.date ? '· ' + esc(String(n.date).slice(0, 10)) : ''}</small></a>`).join('')}</div>` : '<p class="muted">Sin noticias disponibles para este activo.</p>'}`;
  $('#tab-fundamental').innerHTML = html;
}

/* ---------- posición ---------- */
const posKey = () => 'pos:' + S.symbol;
const getPos = () => store.get(posKey(), null);
let posSide = 'long';
function renderPos() {
  const p = getPos(), f = $('#posForm');
  posSide = p?.side || 'long';
  $$('#sideSeg button').forEach(b => b.classList.toggle('on', b.dataset.side === posSide));
  ['entry', 'stop', 'target', 'qty'].forEach(k => f[k].value = p?.[k] ?? '');
  const px = lastPrice();
  if (!p || !px) { $('#posStats').innerHTML = '<p class="muted">Guarda tu entrada para verla en el gráfico y en el análisis de IA.</p>'; return; }
  const dir = p.side === 'long' ? 1 : -1;
  const pnl = dir * (px / p.entry - 1) * 100;
  const risk = p.stop ? Math.abs(p.entry - p.stop) : null;
  const R = risk ? dir * (px - p.entry) / risk : null;
  const rr = risk && p.target ? Math.abs(p.target - p.entry) / risk : null;
  const card = (k, v, s = '', c = '') => `<div class="card"><div class="k">${k}</div><div class="v ${c}">${v}</div><div class="s">${s}</div></div>`;
  // niveles entre el precio y el stop: posibles zonas de defensa/alerta
  const near = (S.overview?.reading.nearest || []).filter(l => p.stop && ((l.price - px) * (l.price - p.stop) < 0));
  $('#posStats').innerHTML = `<div class="cards">
    ${card('P&L', pct(pnl), p.qty ? fmt(dir * (px - p.entry) * p.qty) : '', cls(pnl))}
    ${card('Múltiplo R', R != null ? (R > 0 ? '+' : '') + R.toFixed(2) + 'R' : '—', rr ? `R:R plan ${rr.toFixed(2)}` : '', cls(R))}
    ${card('Al stop', p.stop ? pct((p.stop / px - 1) * 100) : '—', p.stop ? fmt(p.stop) : 'sin stop')}
    ${card('Al objetivo', p.target ? pct((p.target / px - 1) * 100) : '—', p.target ? fmt(p.target) : '')}
  </div>
  ${near.length ? `<h3>Niveles entre el precio y tu stop</h3><ul class="bul">${near.map(l => `<li>${esc(l.name)} ${fmt(l.price)} (${pct(l.dist_pct)})</li>`).join('')}</ul>` : ''}`;
}
$$('#sideSeg button').forEach(b => b.onclick = () => { posSide = b.dataset.side; $$('#sideSeg button').forEach(x => x.classList.toggle('on', x === b)); });
$('#posForm').onsubmit = e => {
  e.preventDefault();
  const f = e.target, n = k => f[k].value === '' ? null : parseFloat(f[k].value);
  store.set(posKey(), { side: posSide, entry: n('entry'), stop: n('stop'), target: n('target'), qty: n('qty') });
  renderPos(); drawLevels();
};
$('#posClear').onclick = () => { localStorage.removeItem(posKey()); renderPos(); drawLevels(); };

/* ---------- IA ---------- */
$('#aiBtn').onclick = async () => {
  const out = $('#aiOut'), btn = $('#aiBtn');
  btn.disabled = true; out.innerHTML = '<span class="spinner"></span>Analizando…';
  try {
    const r = await api('/api/ai', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ symbol: S.symbol, position: getPos() }) });
    out.innerHTML = r.error ? `<p class="err">${esc(r.error)}</p>`
      : marked.parse(r.markdown.replace(/</g, '&lt;')) + `<p class="muted">Modelo: ${esc(r.model)} · ${fFull.format(Date.now())}</p>`;
  } catch (e) { out.innerHTML = `<p class="err">${esc(e.message)}</p>`; }
  btn.disabled = false;
};

/* ---------- watchlist ---------- */
async function loadWatchlist() {
  const wl = await api('/api/watchlist');
  $('#demoBadge').classList.toggle('hidden', !wl.demo);
  for (const k of ['crypto', 'stock']) {
    $(`#wl-${k}`).innerHTML = wl[k].map(s => `<span class="chip ${s === S.symbol ? 'on' : ''}" data-s="${esc(s)}">${esc(s.replace('/USDT', ''))}<span class="x" data-x="${esc(s)}">×</span></span>`).join('');
  }
  $$('.chip').forEach(c => c.onclick = e => {
    if (e.target.dataset.x) return removeSymbol(e.target.dataset.x);
    selectSymbol(c.dataset.s);
  });
  const all = [...wl.crypto, ...wl.stock];
  if (!all.includes(S.symbol) && all.length) selectSymbol(all[0]);
}
async function removeSymbol(s) {
  if (!confirm(`¿Quitar ${s} de la lista?`)) return;
  await api(`/api/watchlist?symbol=${encodeURIComponent(s)}`, { method: 'DELETE' });
  loadWatchlist();
}
$('#addForm').onsubmit = async e => {
  e.preventDefault();
  const inp = $('#addInput'), v = inp.value.trim(); if (!v) return;
  inp.disabled = true;
  try {
    await api('/api/watchlist', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ symbol: v }) });
    inp.value = ''; await loadWatchlist();
    const s = v.toUpperCase().endsWith('USDT') && !v.includes('/') ? v.toUpperCase().slice(0, -4) + '/USDT' : v.toUpperCase();
    selectSymbol(s);
  } catch (err) { alert('No se pudo añadir: ' + err.message); }
  inp.disabled = false;
};

function selectSymbol(s) {
  S.symbol = s; store.set('symbol', s);
  $$('.chip').forEach(c => c.classList.toggle('on', c.dataset.s === s));
  S.overview = null; S.chartData = null;
  $('#aiOut').innerHTML = '';
  $('#biasCard').innerHTML = '<div class="muted" style="grid-column:span 2"><span class="spinner"></span>Cargando…</div>';
  loadChart(true); loadOverview(); renderPos();
}

/* ---------- controles ---------- */
$$('#tfSeg button').forEach(b => b.onclick = () => {
  S.tf = b.dataset.tf; store.set('tf', S.tf);
  $$('#tfSeg button').forEach(x => x.classList.toggle('on', x === b));
  loadChart(true);
});
function syncOverlayInputs() { $$('#overlays input').forEach(i => i.checked = !!ovOn(i.dataset.ov)); }
$$('#overlays input').forEach(i => i.onchange = () => { S.ov[i.dataset.ov] = i.checked; store.set('ov', S.ov); applyVisibility(); });
$$('#tabs button').forEach(b => b.onclick = () => {
  $$('#tabs button').forEach(x => x.classList.toggle('on', x === b));
  $$('.tab').forEach(t => t.classList.toggle('on', t.id === 'tab-' + b.dataset.tab));
});

/* layout + splitter */
function setLayout(l) {
  S.layout = l; store.set('layout', l);
  const sp = $('#split'); sp.className = 'split ' + l;
  $$('#layoutSeg button').forEach(b => b.classList.toggle('on', b.dataset.layout === l));
  const size = store.get('size:' + l, null);
  $('#chartPane').style.flexBasis = size ? size + '%' : '';
}
$$('#layoutSeg button').forEach(b => b.onclick = () => setLayout(b.dataset.layout));
(() => {
  const g = $('#gutter'), sp = $('#split');
  let drag = false;
  g.onpointerdown = e => { drag = true; g.classList.add('drag'); g.setPointerCapture(e.pointerId); };
  g.onpointermove = e => {
    if (!drag) return;
    const r = sp.getBoundingClientRect(), v = S.layout === 'split-v';
    let p = v ? (e.clientY - r.top) / r.height * 100 : (e.clientX - r.left) / r.width * 100;
    p = Math.min(85, Math.max(25, p));
    $('#chartPane').style.flexBasis = p + '%';
    store.set('size:' + S.layout, +p.toFixed(1));
  };
  g.onpointerup = () => { drag = false; g.classList.remove('drag'); };
})();

/* teclado: 1-5 timeframes, L layout */
document.addEventListener('keydown', e => {
  if (e.target.tagName === 'INPUT') return;
  const tfs = ['15m', '1h', '4h', '1d', '1w'];
  if (e.key >= '1' && e.key <= '5') $(`#tfSeg button[data-tf="${tfs[+e.key - 1]}"]`).click();
  if (e.key.toLowerCase() === 'l') {
    const ls = ['split-h', 'split-v', 'chart', 'side'];
    setLayout(ls[(ls.indexOf(S.layout) + 1) % ls.length]);
  }
});

/* macro + reloj */
async function loadMacro() {
  try {
    const m = await api('/api/macro');
    $('#macro').innerHTML = m.map(x => `<span class="m"><b>${esc(x.name)}</b>${fmt(x.value)} <span class="${cls(x.chg_pct)}">${pct(x.chg_pct)}</span></span>`).join('');
  } catch {}
}
setInterval(() => $('#clock').textContent = fFull.format(Date.now()) + ' Madrid', 1000);

/* tiempo real */
function schedule() {
  S.timers.forEach(clearInterval); S.timers = [];
  if (!$('#autoRefresh').checked) return;
  S.timers.push(setInterval(() => loadChart(false), 20000));
  S.timers.push(setInterval(loadOverview, 60000));
  S.timers.push(setInterval(loadMacro, 300000));
}
$('#autoRefresh').onchange = schedule;

/* init */
setLayout(S.layout);
$$('#tfSeg button').forEach(b => b.classList.toggle('on', b.dataset.tf === S.tf));
syncOverlayInputs();
loadWatchlist().then(() => selectSymbol(S.symbol));
loadMacro(); schedule();
