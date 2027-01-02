/* Analytics page: three tabs (Évolution, Horaires, Communauté) fed by /api/graphs/data (cached 5 min server side). */
const PAGE_CFG = JSON.parse(document.getElementById('hgPageConfig').textContent);
const T = (fr, en, vars) => HG.tr(fr, en, vars);

const charts = {};
const initializedTabs = new Set();
let apiData = null;
let currentTab = 'tab-trends';

function switchGraphTab(tabId, initial) {
    if (!document.getElementById(tabId)) tabId = 'tab-trends';
    currentTab = tabId;
    document.querySelectorAll('.graphs-tab-btn').forEach(btn => btn.classList.toggle('active', btn.dataset.tab === tabId));
    document.querySelectorAll('.graphs-tab-pane').forEach(pane => pane.classList.toggle('active', pane.id === tabId));
    initTab(tabId);
    requestAnimationFrame(() => Object.values(charts).forEach(c => { try { c.resize(); } catch (e) {} }));
    // The address only gets a #tab once the visitor switches: a #fragment present when the page finishes loading
    // makes the browser jump down to that section, past the header card
    if (!initial && window.history && window.history.replaceState) window.history.replaceState(null, '', '#' + tabId);
}

const COLORS = { hours: '#717cf8', messages: '#3fd1a0' };

function unit(metric) {
    return metric === 'hours' ? 'h' : HG.tr('msgs', 'msgs');
}

function fmtValue(metric, v) {
    return metric === 'hours' ? `${HG.fmt(v, 1)} h` : `${HG.fmt(v)} ${T('messages', 'messages')}`;
}

// ---------------------------------------------------------------------------
// Summary cards (last 30 days vs the 30 days before)
// ---------------------------------------------------------------------------
function renderKpis(summary) {
    const cur = summary.current, prev = summary.previous;
    const text = {
        hours: v => `${HG.fmt(v, 1)} h`,
        messages: v => HG.fmt(v),
        members: v => HG.fmt(v),
        servers: v => HG.fmt(v),
    };
    // The trend of a figure against the 30 days before (the figure of the 30 days before is in the hover)
    const trends = (now, before) => Object.keys(text).forEach(key => {
        const delta = document.getElementById('delta-' + key);
        const b = before[key] || 0;
        document.getElementById('fact-' + key).dataset.tip = `${T('30 jours précédents', 'Previous 30 days')} : ${text[key](b)}`;
        if (!b) {
            delta.textContent = '';
            delta.className = 'an-delta';
            return;
        }
        const pct = ((now[key] - b) / b) * 100;
        // Grey figure, only the arrow in colour (so it never mixes with the colours of the figures)
        delta.innerHTML = `<i class="an-arrow">${pct >= 0 ? '▲' : '▼'}</i> ${HG.fmt(Math.abs(pct), Math.abs(pct) < 10 ? 1 : 0)} %`;
        delta.className = 'an-delta ' + (pct >= 0 ? 'up' : 'down');
    });
    Object.keys(text).forEach(key => { document.getElementById('kpi-' + key).textContent = text[key](cur[key] || 0); });
    trends(cur, prev);

    const all = summary.alltime;
    if (!all) return;
    document.getElementById('kpi-all-hours').textContent = `${HG.fmt(all.seconds / 3600, 1)} h`;
    document.getElementById('fact-all-hours').dataset.tip = `${HG.fmt(Math.floor(all.seconds / 3600))} h ${Math.floor(all.seconds % 3600 / 60)} min ${all.seconds % 60} s`;
    ['messages', 'members', 'servers'].forEach(k => { document.getElementById('kpi-all-' + k).textContent = HG.fmt(all[k] || 0); });

    // Both lines live, like the home page (static/js/live-figures.js): read again at once (this data may be a few
    // minutes old), then every 30 seconds, the voice hours growing with the people in voice
    const hours = document.getElementById('kpi-all-hours');
    hours.dataset.liveHours = 'voice_secs';
    hours.dataset.secs = all.seconds;
    [['messages', 'messages'], ['members', 'users'], ['servers', 'servers']].forEach(([id, key]) => { document.getElementById('kpi-all-' + id).dataset.live = key; });
    const h30 = document.getElementById('kpi-hours');
    h30.dataset.liveHours = 'voice_30d_secs';
    h30.dataset.secs = cur.seconds ?? Math.round((cur.hours || 0) * 3600);
    h30.dataset.liveSessionsKey = 'in_voice_30d_sessions'; // only the sessions started in the window
    h30.dataset.liveSessions = cur.sessions || 0;
    ['messages', 'members', 'servers'].forEach(k => { document.getElementById('kpi-' + k).dataset.live = k + '_30d'; });
    const root = document.querySelector('.an-facts-all').parentElement;
    root.dataset.liveUrl = '/api/live/graphs';
    root.dataset.liveSessions = all.sessions || 0;
    root.dataset.liveReadNow = '1';
    root.addEventListener('hg:live', e => {
        const d = e.detail;
        if (d.previous) trends({ hours: d.voice_30d_secs / 3600, messages: d.messages_30d, members: d.members_30d, servers: d.servers_30d }, d.previous);
    });
    if (HG.liveFigures) HG.liveFigures(root);
}

// ---------------------------------------------------------------------------
// Active members per day (90 days): bars, 7-day average, stickiness (daily actives / actives over 30 days)
// ---------------------------------------------------------------------------
const MEMBER = '#b07cff';

function renderActive() {
    const a = apiData.active_daily;
    if (!a) return;
    const vals = a.members;
    const avg7 = vals.map((_, i) => {
        const win = vals.slice(Math.max(0, i - 6), i + 1);
        return Math.round(win.reduce((s, v) => s + v, 0) / win.length * 10) / 10;
    });
    const last30 = vals.slice(-30);
    const mean30 = last30.reduce((s, v) => s + v, 0) / Math.max(1, last30.length);
    document.getElementById('badgeActiveAvg').textContent = `${T('Moyenne', 'Average')} : ${HG.fmt(mean30, 0)} / ${T('jour', 'day')}`;
    document.getElementById('badgeStickiness').textContent = `${T('Fidélité', 'Stickiness')} : ${a.monthly ? HG.fmt(mean30 / a.monthly * 100, 0) + ' %' : '--'}`;
    const zoom = HG.zoom(vals.length, { min: 30 });
    charts.active = HG.draw('activeChart', {
        grid: HG.grid({ top: 30, bottom: zoom.bottom }),
        tooltip: HG.tooltip({
            axisPointer: HG.barPointer,
            formatter: ps => {
                const i = ps[0].dataIndex;
                return HG.tipHtml(a.labels[i], [
                    { color: MEMBER, name: T('membres actifs', 'active members'), value: HG.fmt(vals[i]) },
                    { color: '#e3e5e8', name: T('moyenne 7 jours', '7-day average'), value: HG.fmt(avg7[i], 1) },
                ]);
            },
        }),
        xAxis: HG.categoryAxis(a.labels),
        yAxis: HG.valueAxis({ minInterval: 1 }),
        dataZoom: zoom.dataZoom,
        series: [{
            type: 'bar', name: T('Membres actifs', 'Active members'), data: vals, barMaxWidth: 14,
            itemStyle: { color: HG.rgba(MEMBER, 0.75) },
            emphasis: { itemStyle: { color: MEMBER } },
        }, {
            type: 'line', name: T('Moyenne 7 jours', '7-day average'), data: avg7, smooth: 0.3,
            showSymbol: false, symbol: 'circle', symbolSize: 6,
            lineStyle: { width: 2, color: '#e3e5e8' }, itemStyle: { color: '#e3e5e8', borderColor: '#0b0b13', borderWidth: 2 },
            z: 3,
        }],
    });
}

// ---------------------------------------------------------------------------
// Tendances: a single chart, voice or messages, monthly or 30 days, per period or cumulative
// ---------------------------------------------------------------------------
const trendState = { metric: 'hours', period: 'month', mode: 'period' };

function renderTrends() {
    const key = trendState.period + (trendState.mode === 'cumul' ? '_cumul' : '');
    const series = apiData.trends[key];
    const metric = trendState.metric;
    const values = series[metric];
    const cumul = trendState.mode === 'cumul';
    const per = trendState.period === 'month' ? T('mois', 'month') : T('jour', 'day');

    const summary = document.getElementById('trendsSummary');
    if (cumul) {
        summary.textContent = `${T('Total', 'Total')} : ${fmtValue(metric, values[values.length - 1] || 0)}`;
    } else {
        const complete = HG.measuredValues(values, series);
        const avg = complete.reduce((a, b) => a + b, 0) / Math.max(1, complete.length);
        const total = values.reduce((a, b) => a + b, 0);
        summary.textContent = `${T('Total sur la période', 'Total over the period')} : ${fmtValue(metric, total)} · ${T('moyenne', 'average')} ${fmtValue(metric, avg)} / ${per}`;
    }
    charts.trends = HG.draw('trendsChart', HG.trendOption({
        labels: series.labels, values, series, metric, cumul, color: COLORS[metric], perLabel: per,
    }));
}

function bindTrendControls() {
    document.querySelectorAll('[data-trend]').forEach(btn => {
        btn.addEventListener('click', () => {
            const group = btn.dataset.trend;
            trendState[group] = btn.dataset.value;
            document.querySelectorAll(`[data-trend="${group}"]`).forEach(b => b.classList.toggle('active', b === btn));
            if (apiData) renderTrends();
        });
    });
}

// ---------------------------------------------------------------------------
// Horaires: presence over 48 h / 7 days, peak hours (one metric at a time) + day x hour grid
// ---------------------------------------------------------------------------
let peakMetric = 'hours';
function hourLabel(h) {
    return HG.lang === 'fr' ? `${h}h` : `${h}:00`;
}

function renderHourly() {
    const d = apiData.hourly;
    const isVoice = peakMetric === 'hours';
    const values = (isVoice ? d.voice_hours : d.messages_count) || [];
    const max = Math.max(0, ...values);
    const peak = max > 0 ? values.indexOf(max) : -1;
    // Demo: one plain view (sentence, 24 bars, cleaned grid) instead of the hourly chart and the heat map
    document.getElementById('peakDesc').textContent = HG.rhythmView(document.getElementById('rhythmView'), values, apiData.punchcard && apiData.punchcard.days, peakMetric);
}

function renderPunchcard(data) {
    const container = document.getElementById('punchcardContent');
    if (!container || !data || !data.days) return;
    const isVoice = peakMetric === 'hours';
    document.getElementById('punchTitle').textContent = isVoice
        ? T('Détail par jour de la semaine (vocal)', 'Detail per day of the week (voice)')
        : T('Détail par jour de la semaine (messages)', 'Detail per day of the week (messages)');
    charts.punch = HG.draw(container, HG.punchOption(data.days, peakMetric));
    HG.punchFilter(charts.punch, document.querySelector('.an-punch-head'), peakMetric);
}

function bindPeakControls() {
    document.querySelectorAll('[data-peak]').forEach(btn => {
        btn.addEventListener('click', () => {
            peakMetric = btn.dataset.peak;
            document.querySelectorAll('[data-peak]').forEach(b => b.classList.toggle('active', b === btn));
            if (apiData && initializedTabs.has('tab-rhythm')) renderHourly();
        });
    });
}

// Voice session length (last 30 days): number of sessions or hours per length bucket
let sessionsMetric = 'counts';

function fmtDuration(sec) {
    const h = Math.floor(sec / 3600), m = Math.round(sec % 3600 / 60);
    return h ? `${h} h${m ? ' ' + String(m).padStart(2, '0') : ''}` : `${m} min`;
}

function sessionLabels(edges) {
    const f = m => (m >= 60 ? `${m / 60} h` : `${m} min`);
    const labels = [`1–${f(edges[0])}`];
    for (let i = 1; i < edges.length; i++) {
        const lo = edges[i - 1], hi = edges[i];
        labels.push(hi < 60 || lo >= 60 ? `${lo >= 60 ? lo / 60 : lo}–${f(hi)}` : `${f(lo)} – ${f(hi)}`);
    }
    labels.push(`${f(edges[edges.length - 1])} +`);
    return labels;
}

function renderSessions() {
    const s = apiData.sessions;
    if (!s) return;
    const total = s.counts.reduce((a, b) => a + b, 0);
    const totalHours = s.hours.reduce((a, b) => a + b, 0);
    const empty = !total;
    document.getElementById('sessionsEmpty').hidden = !empty;
    document.getElementById('sessionsChart').hidden = empty;
    document.getElementById('badgeSessionMedian').textContent = `${T('Session médiane', 'Median session')} : ${empty ? '--' : fmtDuration(s.median_seconds)}`;
    if (empty) { if (charts.sessions) charts.sessions.clear(); return; }
    const labels = sessionLabels(s.edges);
    const isCount = sessionsMetric === 'counts';
    const values = isCount ? s.counts : s.hours;
    charts.sessions = HG.draw('sessionsChart', {
        grid: HG.grid({ top: 24, bottom: 10 }),
        tooltip: HG.tooltip({
            axisPointer: HG.barPointer,
            formatter: ps => {
                const i = ps[0].dataIndex;
                return HG.tipHtml(labels[i], [
                    { color: COLORS.hours, name: T('sessions', 'sessions'), value: `${HG.fmt(s.counts[i])} · ${HG.fmt(s.counts[i] / total * 100, 0)} %` },
                    { color: '#e3e5e8', name: T('de vocal', 'of voice'), value: `${HG.fmt(s.hours[i], 1)} h · ${HG.fmt(totalHours ? s.hours[i] / totalHours * 100 : 0, 0)} %` },
                ]);
            },
        }),
        xAxis: HG.categoryAxis(labels),
        yAxis: HG.valueAxis({ minInterval: 1 }),
        series: [{
            type: 'bar', data: values, barMaxWidth: 48,
            itemStyle: { color: HG.rgba(COLORS.hours, 0.8) },
            emphasis: { itemStyle: { color: COLORS.hours } },
        }],
    });
}

document.addEventListener('click', e => {
    const btn = e.target.closest('[data-sessions]');
    if (!btn || !apiData) return;
    sessionsMetric = btn.dataset.sessions;
    document.querySelectorAll('[data-sessions]').forEach(b => b.classList.toggle('active', b === btn));
    renderSessions();
});

let presenceRange = '7d';

function rangeLabel(range) {
    return { '48h': T('sur 48 h', 'over 48 h'), '7d': T('sur 7 jours', 'over 7 days'), '30d': T('sur 30 jours', 'over 30 days') }[range];
}

// Points of a time series: [local time, value] on a time axis (zoom keeps sensible ticks), or the labels sent by
// the server when the data was computed before the times were added
function timePoints(p, values) {
    return p.times ? values.map((v, i) => [new Date(p.times[i]).getTime(), v]) : values;
}
function timeX(p) {
    return p.times ? HG.timeAxis() : HG.categoryAxis(p.labels, { boundaryGap: false });
}

function renderPresence() {
    const p = apiData.presence[presenceRange];
    const label = rangeLabel(presenceRange);
    document.getElementById('badgePresence').textContent = `${T('Connectés en moyenne', 'Online on average')} ${label} : ${HG.fmt(p.avg_ratio || 0, 1)} %`;
    const empty = !p.labels || !p.labels.length;
    document.getElementById('presenceEmpty').hidden = !empty;
    document.getElementById('presenceChart').hidden = empty;
    if (empty) {
        document.getElementById('badgePresence').textContent = `${T('Connectés en moyenne', 'Online on average')} ${label} : --`;
        if (charts.presence) charts.presence.clear();
        return;
    }
    const SERIES = [
        { key: 'online', name: T('En ligne', 'Online'), color: '#22c55e' },
        { key: 'idle', name: T('Absent', 'Idle'), color: '#f59e0b' },
        { key: 'dnd', name: T('Ne pas déranger', 'Do not disturb'), color: '#ef4444' },
        { key: 'offline', name: T('Hors ligne', 'Offline'), color: '#8b8e98' },
    ];
    const zoom = HG.zoom(p.labels.length, { min: 60, minSpan: p.times ? 6 * 3600 * 1000 : 6 });
    charts.presence = HG.draw('presenceChart', {
        grid: HG.grid({ top: 40, bottom: zoom.bottom }),
        // Offline members dwarf the other curves: hidden by default, one click on the legend shows them
        legend: HG.legend({ selected: { [SERIES[3].name]: false } }),
        tooltip: HG.tooltip({
            formatter: ps => {
                const rows = HG.sortedRows(ps, v => HG.fmt(v));
                const sum = rows.reduce((a, r) => a + r.raw, 0);
                rows.forEach(r => { r.pct = sum ? `${Math.round(r.raw / sum * 100)} %` : ''; });
                return HG.tipHtml(p.labels[ps[0].dataIndex], rows, { total: rows.length > 1 ? HG.fmt(sum) : null, pctColumn: true });
            },
        }),
        xAxis: timeX(p),
        yAxis: HG.valueAxis({ min: HG.fitMin }),
        dataZoom: zoom.dataZoom,
        series: SERIES.map(s => ({
            name: s.name, type: 'line', data: timePoints(p, p[s.key]),
            showSymbol: false, smooth: 0.3, symbolSize: 6,
            lineStyle: { width: 1.6, color: s.color }, itemStyle: { color: s.color },
            // Each curve at its own value (not stacked): a light fill under it, fading out
            areaStyle: { color: HG.areaFill(s.color, 0.16, 0) },
            emphasis: { focus: 'series', lineStyle: { width: 2.6 } },
            blur: { lineStyle: { opacity: 0.2 }, areaStyle: { opacity: 0.05 } },
        })),
    });
}

function bindPresenceControls() {
    document.querySelectorAll('[data-presence]').forEach(btn => {
        btn.addEventListener('click', () => {
            presenceRange = btn.dataset.presence;
            document.querySelectorAll('[data-presence]').forEach(b => b.classList.toggle('active', b === btn));
            if (apiData && initializedTabs.has('tab-rhythm')) renderPresence();
        });
    });
}

let voiceLiveRange = '7d';

// Members in voice at every arrival and departure (from the voice sessions), over 48 h, 7 or 30 days:
// [[time, number], ...], with what was true when the period starts
const VOICE_HOURS = { '48h': 48, '7d': 168, '30d': 720 };
let voiceAll = null;
function voicePoints() {
    const h = apiData.voice_live && apiData.voice_live.history;
    if (!h || !h.has_data) return [];
    if (!voiceAll || voiceAll.from !== h) {
        let t = new Date(h.start).getTime();
        voiceAll = { from: h, points: h.steps.map((s, i) => [t += s * 1000, h.voice[i]]), start: new Date(h.start).getTime() };
    }
    const { points, start } = voiceAll;
    const from = start + (VOICE_HOURS['30d'] - VOICE_HOURS[voiceLiveRange]) * 3600 * 1000;
    const first = points.findIndex(p => p[0] > from);
    if (first === 0) return points;
    if (first < 0) return [[from, points[points.length - 1][1]]];
    return [[from, points[first - 1][1]], ...points.slice(first)];
}
// The end of the curve: right now, with the live number once it is known
const withNow = points => (points.length ? [...points, liveNow ? [liveNow.t, liveNow.v] : [Math.max(Date.now(), points[points.length - 1][0]), points[points.length - 1][1]]] : points);

// The scale and the gold pin follow the part that is shown
function voiceScale(points, low = -Infinity, high = Infinity) {
    let min = Infinity, top = null;
    points.forEach(([t, v], i) => {
        const until = points[i + 1] ? points[i + 1][0] : t;
        if (t > high || until < low) return;
        min = Math.min(min, v);
        if (!top || v > top[1]) top = [Math.max(t, low), v];
    });
    if (!top) return null;
    const interval = [1, 2, 5, 10, 20, 50].find(s => (top[1] - min + 2) / s <= 7) || 100;
    return { top, axis: { interval, min: Math.max(0, Math.floor((min - 1) / interval) * interval), max: Math.ceil((top[1] + 1) / interval) * interval } };
}
const voicePin = top => [{ name: T('Pic', 'Peak'), coord: top, value: top[1] }];

function renderVoiceLive() {
    const points = voicePoints();
    const badge = document.getElementById('badgeVoiceLive');
    const empty = !points.length;
    document.getElementById('voiceLiveEmpty').hidden = !empty;
    document.getElementById('voiceLiveChart').hidden = empty;
    const label = rangeLabel(voiceLiveRange);
    badge.textContent = `${T('Pic', 'Peak')} ${label} : ${empty ? '--' : HG.fmt(voiceScale(points).top[1])}`;
    const rec = apiData.voice_live && apiData.voice_live.record;
    const recBadge = document.getElementById('badgeVoiceRecord');
    recBadge.hidden = !rec;
    if (rec) {
        const when = new Date(rec.at).toLocaleString(HG.lang, { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' });
        recBadge.textContent = `${T('Record absolu', 'All-time record')} : ${HG.fmt(rec.count)} · ${when}`;
    }
    if (empty) {
        if (charts.voiceLive) charts.voiceLive.clear();
        return;
    }
    const data = withNow(points), scale = voiceScale(data);
    const zoom = HG.zoom(data.length, { min: 2, minSpan: 10 * 60 * 1000 });
    // Every point is kept when zoomed: the line goes on to both edges
    zoom.dataZoom.forEach(z => { z.filterMode = 'none'; });
    charts.voiceLive = HG.draw('voiceLiveChart', {
        grid: HG.grid({ top: 30, bottom: zoom.bottom }),
        tooltip: HG.tooltip({
            formatter: ps => {
                const [time, n] = ps[0].value;
                const when = liveNow && time >= liveNow.t ? T('Maintenant', 'Right now')
                    : new Date(time).toLocaleString(HG.locale, { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', second: '2-digit' });
                return HG.tipHtml(when, [{ color: '#8b80ea', name: T('en vocal', 'in voice'), value: HG.fmt(n) }]);
            },
        }),
        xAxis: HG.timeAxis(),
        yAxis: HG.valueAxis({ ...scale.axis }),
        dataZoom: zoom.dataZoom,
        series: [{
            id: 'voice', name: T('En vocal', 'In voice'), type: 'line', data,
            // Flat until somebody comes or leaves; where the points are closer than the pixels, the highest and lowest stay
            step: 'end', showSymbol: false, sampling: 'minmax', symbolSize: 7,
            lineStyle: { width: 2, color: '#8b80ea' }, itemStyle: { color: '#8b80ea' },
            areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
                { offset: 0, color: 'rgba(177, 168, 245, 0.45)' }, { offset: 1, color: 'rgba(61, 53, 145, 0.04)' },
            ]) },
            // The peak of the period, in gold like the record badge
            markPoint: {
                symbol: 'pin', symbolSize: 40, itemStyle: { color: '#fbbf3c' },
                label: { color: '#15161a', fontWeight: 700, fontSize: 11 },
                data: voicePin(scale.top),
            },
        }, {
            // Right now: a pulsing dot at the end of the curve, moved every minute
            id: 'live', type: 'effectScatter', data: [], symbolSize: 9, z: 5,
            rippleEffect: { scale: 3.2, brushType: 'stroke', period: 2.4 },
            itemStyle: { color: '#b1a8f5', shadowBlur: 10, shadowColor: 'rgba(177, 168, 245, 0.8)' },
            tooltip: { show: false },
        }],
    });
    if (!charts.voiceLive.hgVoice) {
        charts.voiceLive.hgVoice = true;
        let asked = 0;
        charts.voiceLive.on('datazoom', () => { cancelAnimationFrame(asked); asked = requestAnimationFrame(fitVoice); });
    }
    paintLive();
    startLive();
}

function fitVoice() {
    const z = charts.voiceLive.getOption().dataZoom[0], points = withNow(voicePoints());
    if (!z || !points.length) return;
    const whole = z.start <= 0.01 && z.end >= 99.99;
    const scale = whole ? voiceScale(points) : voiceScale(points, z.startValue, z.endValue);
    if (scale) charts.voiceLive.setOption({ yAxis: scale.axis, series: [{ id: 'voice', markPoint: { data: voicePin(scale.top) } }] });
}

// ---------------------------------------------------------------------------
// Live count of members in voice (/api/live/voice), every minute while the Horaires tab is open
// ---------------------------------------------------------------------------
let liveNow = null;
let liveTimer = null;

function paintLive() {
    const points = apiData ? voicePoints() : [];
    let badge = document.getElementById('badgeVoiceNow');
    if (!badge) {
        badge = document.createElement('span');
        badge.id = 'badgeVoiceNow';
        badge.className = 'an-badge an-badge-live';
        badge.hidden = true;
        document.getElementById('badgeVoiceLive').before(badge);
    }
    if (!liveNow) return;
    badge.hidden = false;
    badge.innerHTML = `<i aria-hidden="true"></i>${HG.esc(T('{n} en vocal maintenant', '{n} in voice right now', { n: HG.fmt(liveNow.v) }))}`;
    if (!charts.voiceLive || !points.length) return;
    const point = [liveNow.t, liveNow.v];
    charts.voiceLive.setOption({ series: [{ id: 'voice', data: withNow(points) }, { id: 'live', data: [point] }] });
    fitVoice();
}

function liveTick() {
    if (document.hidden || currentTab !== 'tab-rhythm') return;
    fetch('/api/live/voice', { credentials: 'same-origin' })
        .then(r => (r.ok ? r.json() : null))
        .then(d => {
            if (!d || d.in_voice == null) return;
            liveNow = { t: Date.now(), v: d.in_voice };
            paintLive();
        })
        .catch(() => {});
}

function startLive() {
    if (liveTimer) return;
    liveTick();
    liveTimer = setInterval(liveTick, 60000);
    document.addEventListener('visibilitychange', () => { if (!document.hidden) liveTick(); });
}

function bindVoiceLiveControls() {
    document.querySelectorAll('[data-voicelive]').forEach(btn => {
        btn.addEventListener('click', () => {
            voiceLiveRange = btn.dataset.voicelive;
            document.querySelectorAll('[data-voicelive]').forEach(b => b.classList.toggle('active', b === btn));
            if (apiData && initializedTabs.has('tab-rhythm')) renderVoiceLive();
        });
    });
}

// ---------------------------------------------------------------------------
// Communauté: growth + compact rankings with links to the full pages
// ---------------------------------------------------------------------------
// Members or servers (one at a time): newcomers per month as bars, running total as a line on its own axis
let growthKind = 'users';
function renderGrowth() {
    const g = apiData.growth;
    const isUsers = growthKind === 'users';
    const monthly = (isUsers ? g.new_users : g.new_servers) || [];
    let running = 0;
    const total = monthly.map(v => (running += v || 0));
    const color = isUsers ? '#b07cff' : '#ff6b5e';
    const hover = isUsers ? '#c9a3ff' : '#ff9289';
    const newName = isUsers ? T('Nouveaux membres', 'New members') : T('Nouveaux serveurs', 'New servers');
    const totalName = isUsers ? T('Membres au total', 'Members in total') : T('Serveurs au total', 'Servers in total');
    const zoom = HG.zoom(g.labels.length, { min: 40, compact: true, label: v => v });
    if (charts.growth) charts.growth.clear();
    charts.growth = HG.draw('growthChart', {
        grid: HG.grid({ top: 40, bottom: zoom.bottom }),
        legend: HG.legend({ left: 'center' }),
        tooltip: HG.tooltip({
            axisPointer: HG.barPointer,
            formatter: ps => {
                const i = ps[0].dataIndex;
                return HG.tipHtml(ps[0].axisValueLabel || ps[0].name, [
                    { color, name: newName.toLowerCase(), value: HG.fmt(monthly[i] || 0) },
                    { color: '#e3e5e8', name: totalName.toLowerCase(), value: HG.fmt(total[i] || 0) },
                ]);
            },
        }),
        xAxis: HG.categoryAxis(g.labels),
        yAxis: [
            HG.valueAxis({ minInterval: 1, axisLabel: { color } }),
            // Same grid lines as the left axis, so both scales read together
            HG.valueAxis({ minInterval: 1, alignTicks: true, splitLine: { show: false }, axisLabel: { color: '#a3a6b0' } }),
        ],
        dataZoom: zoom.dataZoom,
        series: [{
            type: 'bar', name: newName, data: monthly, barMaxWidth: 34, yAxisIndex: 0,
            itemStyle: { color },
            emphasis: { itemStyle: { color: hover } },
        }, {
            // Running total on the right axis: one point on top of each column, straight segments between months
            type: 'line', name: totalName, data: total, yAxisIndex: 1, smooth: false,
            symbol: 'circle', symbolSize: 6, showSymbol: g.labels.length <= 40,
            lineStyle: { width: 2, color: '#e3e5e8' },
            itemStyle: { color: '#e3e5e8', borderColor: '#0b0b13', borderWidth: 2 },
            areaStyle: { color: HG.areaFill('#e3e5e8', 0.08) },
            z: 3,
        }],
    });
}

document.addEventListener('click', e => {
    const btn = e.target.closest('[data-growth]');
    if (!btn || !apiData) return;
    growthKind = btn.dataset.growth;
    document.querySelectorAll('[data-growth]').forEach(b => b.classList.toggle('active', b === btn));
    renderGrowth();
});

// What moved lately: biggest rises in voice (30 days against the 30 before) and newcomers of the last 30 days
function renderMovers(card, kind) {
    const list = card.querySelector('[data-rank-list]');
    const what = card.dataset.movers;
    const data = apiData.movers && apiData.movers[what] && apiData.movers[what][kind];
    const rows = data || [];
    const max = Math.max(1, ...rows.map(r => r.value));
    const day = d => (d ? new Date(d + 'T12:00').toLocaleDateString(HG.locale, { day: 'numeric', month: 'short' }) : '');
    list.innerHTML = rows.map((r, i) => {
        const href = kind === 'servers'
            ? PAGE_CFG.server_url.replace(/0$/, encodeURIComponent(r.id))
            : PAGE_CFG.profile_url.replace(/0$/, encodeURIComponent(r.id));
        const fallback = kind === 'servers' ? PAGE_CFG.server_icon : PAGE_CFG.user_icon;
        const avatar = `<img src="${HG.esc(r.avatar || fallback)}" data-fallback="${HG.esc(fallback)}" alt=""${kind === 'members' ? ' class="is-member"' : ''}>`;
        const value = what === 'progress' ? `+${HG.fmt(r.value, 1)} h` : `${HG.fmt(r.value, 1)} h`;
        const tip = what === 'progress'
            ? T('{a} h ces 30 jours, contre {b} h les 30 jours d’avant', '{a} h these 30 days, against {b} h the 30 days before', { a: HG.fmt(r.current, 1), b: HG.fmt(r.previous, 1) })
            : T('Arrivé le {d}', 'Arrived on {d}', { d: day(r.since) });
        const sub = what === 'progress'
            ? T('{a} h · avant {b} h', '{a} h · before {b} h', { a: HG.fmt(r.current, 1), b: HG.fmt(r.previous, 1) })
            : T('depuis le {d}', 'since {d}', { d: day(r.since) });
        return `<li class="an-rank-item${i < 3 ? ' podium-' + (i + 1) : ''}" data-tip="${HG.esc(tip)}">
            <span class="an-rank-pos">${i + 1}</span>
            ${avatar}
            <span class="an-rank-who"><a class="an-rank-name" href="${href}">${HG.esc(r.name)}</a><small class="an-rank-sub">${HG.esc(sub)}</small></span>
            <span class="an-rank-bar"><i style="width: ${Math.max(3, (r.value / max) * 100)}%"></i></span>
            <span class="an-rank-value${what === 'progress' ? ' is-up' : ''}">${value}</span>
        </li>`;
    }).join('') || `<li class="an-rank-empty">${what === 'progress'
        ? T('Personne n’a progressé ces 30 derniers jours.', 'Nobody rose over the last 30 days.')
        : T('Aucune arrivée ces 30 derniers jours.', 'No arrival in the last 30 days.')}</li>`;
}

function bindMovers() {
    document.querySelectorAll('[data-movers]').forEach(card => {
        card.querySelectorAll('[data-movers-kind]').forEach(btn => {
            btn.addEventListener('click', () => {
                card.querySelectorAll('[data-movers-kind]').forEach(b => b.classList.toggle('active', b === btn));
                if (apiData) renderMovers(card, btn.dataset.moversKind);
            });
        });
    });
}

// ---------------------------------------------------------------------------
// Lazy initialisation per tab, once the data is loaded
// ---------------------------------------------------------------------------
function initTab(tabId) {
    if (!apiData || initializedTabs.has(tabId)) return;
    initializedTabs.add(tabId);
    if (tabId === 'tab-trends') { renderTrends(); renderActive(); }
    else if (tabId === 'tab-rhythm') { renderPresence(); renderVoiceLive(); renderHourly(); renderSessions(); }
    else if (tabId === 'tab-community') { renderGrowth(); document.querySelectorAll('[data-movers]').forEach(c => renderMovers(c, 'members')); }
}

document.addEventListener('DOMContentLoaded', () => {
    bindTrendControls();
    bindMovers();
    bindPresenceControls();
    bindVoiceLiveControls();
    bindPeakControls();

    const hash = window.location.hash.replace('#', '');
    switchGraphTab(hash || 'tab-trends', true);

    // Data inlined in the page when the server already had it, otherwise one request (preloaded in the page)
    const inline = document.getElementById('graphsInitialData');
    const load = inline
        ? Promise.resolve().then(() => JSON.parse(inline.textContent))
        : fetch('/api/graphs/data').then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); });
    load
        .then(data => {
            apiData = data;
            renderKpis(data.summary);
            initTab(currentTab);
            document.querySelectorAll('.chart-loading-overlay').forEach(el => el.classList.add('loaded'));
        })
        .catch(err => {
            console.error('Failed to load analytics:', err);
            document.querySelectorAll('.chart-spinner-text').forEach(el => {
                el.textContent = T('Erreur de chargement', 'Error loading data');
                el.style.color = '#ef4444';
            });
        });
});
