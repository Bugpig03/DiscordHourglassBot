/* Detailed statistics of the Christmas event (templates/event_stats.html). The server gives the snapshots (one line
   per player: total, stock, production, clicks; the purchases of each hour) and the final figures (app/events/stats.py);
   everything else is worked out here. The settings are kept in the address (#…), so a chart can be shared. */
(function () {
    const CFG = JSON.parse(document.getElementById('stConfig').textContent);
    const T = (fr, en, vars) => HG.tr(fr, en, vars);
    const $ = id => document.getElementById(id);
    const HOUR = 3600, DAY = 86400;
    const NO_AVATAR = '/static/images/base_avatar_big.png';
    const C = HG.chartColors;

    let data = null;            // hourly figures, with the players
    const byStep = {};          // minutes between two points -> figures
    const charts = {};

    /* ---------------------------------------------------------------- Writing */
    const tidy = n => Number(n.toPrecision(12));  // 999 999 999 999 999 900 is a trillion
    const short = value => { const n = tidy(value); return (Math.abs(n) >= 1e4 ? HG.shortNumber(n) : HG.fmt(n, n % 1 && n < 100 ? 1 : 0)); };
    const hours = s => (s >= HOUR ? `${HG.fmt(Math.floor(s / HOUR))} h ${String(Math.floor(s % HOUR / 60)).padStart(2, '0')}` : `${Math.floor(s / 60)} min`);
    const percent = v => `${v > 0 && v < 0.0001 ? '< ' : ''}${HG.fmt(v > 0 ? Math.max(0.01, v * 100) : 0, v > 0 && v < 0.1 ? 2 : 1)} %`;
    const moment = s => new Date(s * 1000).toLocaleString(HG.locale, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
    const since = s => (s >= DAY ? `${Math.floor(s / DAY)} ${T('j', 'd')} ${Math.floor(s % DAY / HOUR)} h` : `${Math.floor(s / HOUR)} h`);
    const icon = key => document.querySelector(`#stIcons [data-key="${key}"]`)?.innerHTML || '';

    /* ---------------------------------------------------------------- Metrics
       Curves. add: it can be told per period; low: the smallest is the best */
    const CURVES = {
        score: { name: T('Flocons récoltés', 'Snowflakes collected'), add: true },
        rate: { name: T('Production par seconde', 'Production per second') },
        clicks: { name: T('Clics à la main', 'Clicks by hand'), add: true },
        flakes: { name: T('Flocons en réserve', 'Snowflakes in stock') },
        spent: { name: T('Flocons dépensés', 'Snowflakes spent'), add: true },
        levels: { name: T('Niveaux achetés', 'Levels bought'), add: true, hourly: true },
        place: { name: T('Place au classement', 'Place in the ranking'), low: true, alone: true },
        share: { name: T('Part du total de tous', 'Share of everybody’s total'), format: percent },
    };
    // Figures that grow a thousand times bigger from one day to the next read better on a log scale; the others do not
    const HUGE = ['score', 'rate', 'flakes', 'spent'];
    // Final figures of a player
    const FINAL = {
        place: { name: T('Place', 'Place'), get: p => p.place, low: true },
        score: { name: T('Flocons récoltés', 'Snowflakes collected'), get: p => p.score },
        share: { name: T('Part du total de tous', 'Share of everybody’s total'), get: p => p.score / data.total, format: percent },
        rate: { name: T('Production par seconde', 'Production per second'), get: p => p.rate },
        spent: { name: T('Flocons dépensés', 'Snowflakes spent'), get: p => p.spent },
        flakes: { name: T('Flocons en réserve', 'Snowflakes in stock'), get: p => p.flakes },
        clicks: { name: T('Clics à la main', 'Clicks by hand'), get: p => p.clicks },
        bestHour: { name: T('Clics de la meilleure heure', 'Clicks of the best hour'), get: p => p.bestHour },
        play: { name: T('Temps de jeu', 'Play time'), get: p => p.play, format: hours },
        active: { name: T('Temps passé à cliquer', 'Time spent clicking'), get: p => p.active, format: hours },
        perHour: { name: T('Clics par heure de jeu', 'Clicks per hour played'), get: p => (p.play >= 60 ? p.clicks / p.play * HOUR : 0) },
        bought: { name: T('Niveaux achetés', 'Levels bought'), get: p => p.bought },
        kinds: { name: T('Améliorations différentes', 'Different upgrades'), get: p => Object.keys(p.levels).length },
        duos: { name: T('Duos trouvés', 'Duos found'), get: p => p.duos.length },
        emoji: { name: T('Émojis débloqués', 'Emoji unlocked'), get: p => p.emoji },
        messages: { name: T('Messages', 'Messages'), get: p => p.messages },
        honeyBest: { name: T('Miel : record', 'Honey: best score'), get: p => p.games.honey.best },
        honeyGames: { name: T('Miel : parties', 'Honey: games'), get: p => p.games.honey.count },
        sledBest: { name: T('Luge : record', 'Sled: best score'), get: p => p.games.sled.best },
        sledGames: { name: T('Luge : parties', 'Sled: games'), get: p => p.games.sled.count },
        joined: { name: T('Première visite', 'First visit'), get: p => p.joined, format: moment, low: true, table: true },
    };
    const HEATS = {
        clicks: T('Clics à la main', 'Clicks by hand'),
        score: T('Flocons récoltés', 'Snowflakes collected'),
        levels: T('Niveaux achetés', 'Levels bought'),
        messages: T('Messages', 'Messages'),
        games: T('Parties de mini-jeux', 'Mini-games played'),
        players: T('Joueurs qui ont cliqué', 'Players who clicked'),
    };
    const number = p => (p.place == null ? '–' : '#' + p.place);
    const show = (def, v) => (v == null ? '–' : def.format ? def.format(v) : def.low ? HG.fmt(v) : short(v));

    /* ---------------------------------------------------------------- Settings, kept in the address */
    const DEFAULTS = {
        tab: 'curves', 'c.metric': 'score', 'c.view': 'lines', 'c.mode': 'total', 'c.step': '60', 'c.scale': 'log', 'c.axis': 'date', 'c.players': 'top5', 'c.from': '', 'c.to': '',
        'g.kind': 'honey', 'g.who': 'all', 'b.metric': 'score', 'b.top': '25', 'b.scale': 'log', 's.x': 'clicks', 's.y': 'score', 's.size': 'play', 's.scale': 'log',
        'h.metric': 'clicks', 'h.who': 'all', 'u.who': '', 't.numbers': 'short', 't.sort': 'place', 't.columns': 'place,score,share,rate,spent,clicks,bestHour,play,bought,honeyBest,sledBest,duos,emoji,messages', 'm.time': 'date',
    };
    const state = { ...DEFAULTS };
    const CHOICES = { tab: ['curves', 'compare', 'rhythm', 'upgrades', 'games', 'tables'] };

    function readAddress() {
        new URLSearchParams(location.hash.slice(1)).forEach((value, key) => { if (key in DEFAULTS) state[key] = value; });
        // A setting that does not exist (old or edited address): the usual one
        const known = (key, values) => { if (!values.includes(state[key])) state[key] = DEFAULTS[key]; };
        known('tab', CHOICES.tab);
        known('c.metric', Object.keys(CURVES));
        known('h.metric', Object.keys(HEATS));
        ['b.metric', 's.x', 's.y', 's.size'].forEach(key => known(key, Object.keys(FINAL).filter(k => !FINAL[k].table)));
        const buttons = {};
        document.querySelectorAll('button[data-set]').forEach(b => { (buttons[b.dataset.set] ??= []).push(b.dataset.value); });
        Object.entries(buttons).forEach(([key, values]) => known(key, values));
        const ids = data.players.map(p => p.id);
        ['h.who', 'g.who'].forEach(key => { if (state[key] !== 'all') known(key, ['all', ...ids]); });
        if (state['b.metric'] === 'place') state['b.metric'] = DEFAULTS['b.metric'];  // a place has no length
        if (!ids.includes(state['u.who'])) state['u.who'] = ids.includes(CFG.me) ? CFG.me : ids[0];
        if (!FINAL[state['t.sort'].replace('-', '')]) state['t.sort'] = DEFAULTS['t.sort'];
        ['c.from', 'c.to'].forEach(key => { if (!(Number(state[key]) > 0)) state[key] = ''; });
    }
    function writeAddress() {
        const out = new URLSearchParams();
        Object.keys(DEFAULTS).forEach(key => { if (String(state[key]) !== DEFAULTS[key] && (key !== 'u.who' || state.tab === 'upgrades')) out.set(key, state[key]); });
        const text = decodeURIComponent(out.toString());
        history.replaceState(null, '', location.pathname + location.search + (text ? '#' + text : ''));
    }

    /* ---------------------------------------------------------------- Players shown in the curves: each keeps its color
       as long as it is shown (10 colors, then the same ones dashed and dotted) */
    const slots = new Map();
    function chosen() {
        const value = state['c.players'];
        const top = /^top(\d+)$/.exec(value);
        if (value === 'all') return data.players.map((_, i) => i);
        if (top) return data.players.map((_, i) => i).slice(0, Number(top[1]));
        const ids = value.split(',');
        return data.players.map((p, i) => (ids.includes(p.id) ? i : -1)).filter(i => i >= 0);
    }
    function paint(list) {
        [...slots.keys()].forEach(i => { if (!list.includes(i)) slots.delete(i); });
        list.forEach(i => {
            if (slots.has(i)) return;
            let slot = 0;
            while ([...slots.values()].includes(slot)) slot += 1;
            slots.set(i, slot);
        });
    }
    const PALETTE = HG.RANK_COLORS.slice(0, 10);
    const color = i => PALETTE[slots.get(i) % 10];
    const dash = i => ['solid', 'dashed', 'dotted'][Math.min(2, Math.floor(slots.get(i) / 10))];
    function choose(value) {
        state['c.players'] = value;
        drawPlayers();
        renderCurves();
        writeAddress();
    }

    /* ---------------------------------------------------------------- Series */
    async function load(step) {
        if (byStep[step]) return byStep[step];
        const url = new URL(CFG.data, location.origin);
        url.searchParams.set('step', step);
        const answer = await fetch(url, { credentials: 'same-origin' });
        if (!answer.ok) throw new Error(String(answer.status));
        return (byStep[step] = await answer.json());
    }

    // Everything the snapshots do not say themselves: spent, levels, places, share
    function complete(d) {
        // A missing snapshot between two others: nothing moved as far as anybody knows (a hole would drop the totals to zero)
        [d.score, d.flakes, d.rate, d.clicks].forEach(lines => lines.forEach(line => {
            const end = line.findLastIndex(v => v != null);
            for (let i = line.findIndex(v => v != null) + 1; i < end; i++) if (line[i] == null) line[i] = line[i - 1];
        }));
        const n = d.times.length, players = d.score.length, elf = (d.players || data.players).map(p => (p.elf ? 1 : 0)), owner = (d.players || data.players).map(p => p.owner);
        d.spent = d.score.map((line, p) => line.map((v, i) => (v == null ? null : Math.max(0, v - d.flakes[p][i]))));
        d.place = d.score.map(() => Array(n).fill(null));
        d.share = d.score.map(() => Array(n).fill(null));
        for (let i = 0; i < n; i++) {
            const order = [];
            let all = 0;
            for (let p = 0; p < players; p++) if (d.score[p][i] != null) { order.push(p); all += d.score[p][i]; }
            order.sort((a, b) => elf[a] - elf[b] || d.score[b][i] - d.score[a][i]);  // the mechanical elves after the others
            order.filter(p => !owner[p]).forEach((p, k) => { d.place[p][i] = k + 1; });  // the admin of the game has no place
            order.forEach(p => { d.share[p][i] = all ? d.score[p][i] / all : 0; });
        }
        if (d.buys) {
            const held = d.score.map(() => ({})), changes = d.score.map(() => ({}));
            d.buys.forEach(([i, p, u, level]) => { changes[p][i] = (changes[p][i] || 0) + level - (held[p][u] || 0); held[p][u] = level; });
            d.levels = d.score.map((line, p) => {
                let sum = 0;
                return line.map((v, i) => { sum += changes[p][i] || 0; return v == null ? null : sum; });
            });
        }
        return d;
    }

    // What was made between two points: [start of the period, amount], a hole when a snapshot is missing before it
    function made(d, line) {
        const step = d.times.length > 1 ? Math.min(...d.times.slice(1, 60).map((t, i) => t - d.times[i]).filter(s => s > 60)) : HOUR;
        const out = [];
        for (let i = 1; i < d.times.length; i++) {
            if (line[i] == null) continue;
            const gap = d.times[i] - d.times[i - 1];
            // First point of a player who came during the event: all they had was made in it
            const before = line[i - 1] == null ? 0 : line[i - 1];
            out.push([d.times[i - 1], gap > step * 1.5 ? null : Math.max(0, line[i] - before)]);
        }
        return out;
    }
    const dayOf = t => { const d = new Date(t * 1000); d.setHours(0, 0, 0, 0); return d.getTime() / 1000; };

    // Points [seconds, value] of one player with the settings of the curves
    function points(d, p) {
        const def = CURVES[state['c.metric']], line = d[state['c.metric']][p], daily = state['c.step'] === 'day';
        if (def.add && state['c.mode'] === 'period') {
            const list = made(d, line);
            if (!daily) return list;
            const days = new Map();
            list.forEach(([t, v]) => { if (v != null) days.set(dayOf(t), (days.get(dayOf(t)) || 0) + v); });
            return [...days];
        }
        const list = d.times.map((t, i) => [t, line[i]]).filter(([, v]) => v != null);
        if (!daily) return list;
        const last = new Map();
        list.forEach(([t, v]) => last.set(dayOf(t - 1), v));  // midnight closes the day before
        return [...last];
    }

    /* ---------------------------------------------------------------- Curves */
    let turn = 0;
    async function renderCurves() {
        const mine = turn += 1, metric = state['c.metric'], def = CURVES[metric];
        // Settings that mean nothing for this metric
        const locks = { 'c.mode': !def.add, 'c.scale': metric === 'place' || metric === 'share' || (state['c.view'] === 'stack' && !def.alone), 'c.view': !!def.alone, 'c.axis': state['c.view'] !== 'lines' && !def.alone };
        const lock10 = !!def.hourly;
        document.querySelectorAll('[data-setting^="c."]').forEach(b => { b.hidden = !!locks[b.dataset.setting]; });
        document.querySelector('[data-set="c.step"][data-value="10"]').hidden = lock10;
        if (lock10 && state['c.step'] === '10') { state['c.step'] = '60'; showSettings(); }
        const step = state['c.step'] === '10' && !lock10 ? 10 : 60;
        let d;
        const wait = $('curveChart').closest('.gray-box').querySelector('.chart-loading-overlay');
        if (!byStep[step]) wait.classList.remove('loaded');
        try {
            d = await load(step);
            if (!d.place) complete(d);
        } catch (e) {
            $('stError').hidden = false;
            wait.classList.add('loaded');
            return;
        }
        wait.classList.add('loaded');
        if (mine !== turn) return;

        const list = chosen(), view = def.alone ? 'lines' : state['c.view'], from = state['c.axis'] === 'since' && view === 'lines';
        const period = def.add && state['c.mode'] === 'period';
        const log = !locks['c.scale'] && state['c.scale'] === 'log' && view !== 'stack';
        paint(list);
        $('curveTitle').textContent = def.name + (period ? ` · ${{ 10: T('par 10 minutes', 'per 10 minutes'), 60: T('par heure', 'per hour'), day: T('par jour', 'per day') }[state['c.step']]}` : '');
        $('curveEmpty').hidden = list.length > 0;
        drawLegend(list, view);

        let lines = list.map(i => {
            const pts = points(d, i), start = from && pts.length ? data.players[i].joined : 0;
            return { i, name: data.players[i].name, color: color(i), dash: dash(i), pts: pts.map(([t, v]) => [from ? Math.max(0, t - start) : t, v]) };
        });
        if (view === 'sum' && lines.length) {
            const all = new Map();
            lines.forEach(l => l.pts.forEach(([t, v]) => { if (v != null) all.set(t, (all.get(t) || 0) + v); }));
            lines = [{ i: -1, name: T('Ensemble', 'Together'), color: '#717cf8', dash: 'solid', pts: [...all].sort((a, b) => a[0] - b[0]) }];
        }
        if (view === 'stack') {  // every line needs the same moments to pile up
            const moments = [...new Set(lines.flatMap(l => l.pts.map(p => p[0])))].sort((a, b) => a - b);
            lines.forEach(l => { const have = new Map(l.pts); l.pts = moments.map(t => [t, have.get(t) ?? 0]); });
        }
        const count = Math.max(0, ...lines.map(l => l.pts.length)), big = isBig('curveChart');
        const zoom = HG.zoom(count, { min: 8, minSpan: from ? 2 : 2 * HOUR * 1000, label: from ? v => since(v * HOUR) : undefined });
        const scale = from ? 1 / HOUR : 1000;  // hours since they joined, or a date
        zoom.dataZoom.forEach(z => {
            z.filterMode = 'none';
            if (state['c.from'] && state['c.to']) { z.startValue = Number(state['c.from']) * scale; z.endValue = Number(state['c.to']) * scale; }
        });
        if (zoom.dataZoom.length) {
            const { startValue, endValue } = zoom.dataZoom[0];
            zoom.dataZoom.push({ type: 'inside', filterMode: 'none', zoomOnMouseWheel: big || 'ctrl', moveOnMouseWheel: false, moveOnMouseMove: big || matchMedia('(pointer: fine)').matches, minValueSpan: zoom.dataZoom[0].minValueSpan, startValue, endValue });
        }
        // Log: the curve is drawn on the exponents, so every line of the scale is a power of ten
        const say = log ? v => show(def, tidy(10 ** v)) : v => show(def, v);
        const bars = period && view !== 'lines';  // what was made in each period, by everybody: columns
        const drawn = lines.map(l => l.pts.map(([t, v]) => [t * scale, v == null ? null : !log ? v : v > 0 ? Math.log10(v) : null]));

        // The scale follows the part of the time that is shown, so a zoom also brings out the small differences
        function height(low, high) {
            let min = Infinity, max = -Infinity;
            const piles = new Map();
            drawn.forEach(points_ => points_.forEach(([t, v]) => {
                if (v == null || t < low || t > high) return;
                if (view === 'stack') { piles.set(t, (piles.get(t) || 0) + v); return; }
                min = Math.min(min, v); max = Math.max(max, v);
            }));
            piles.forEach(v => { max = Math.max(max, v); });
            if (max === -Infinity) return {};
            if (def.low) { const top = Math.max(1, min - 1), bottom = Math.min(data.players.length, max + 1); return { min: top, max: Math.max(top + 1, bottom), interval: null }; }
            const whole = low === -Infinity;
            if (view === 'stack' || bars) return { min: 0, max: metric === 'share' ? Math.min(1, max * 1.06) : whole ? null : max * 1.06, interval: null };
            if (log) {
                const floor = Math.max(0, Math.floor(min)), rung = [1, 2, 3, 6].find(r => (max - floor) / r <= 7) || 6;
                if (max - min >= 1.5) return { min: floor, max: floor + rung * Math.ceil((max - floor) / rung), interval: rung };
            }
            const room = Math.max((max - min) * 0.08, Math.abs(max) * 0.0005, 1e-9);
            return whole && !log ? { min: 0, max: null, interval: null } : { min: Math.max(0, min - room), max: max + room, interval: null };
        }
        const window_ = () => (state['c.from'] && state['c.to'] ? [Number(state['c.from']) * scale, Number(state['c.to']) * scale] : [-Infinity, Infinity]);
        const named = view === 'lines' && lines.length > 1 && lines.length <= 10 && $('curveChart').clientWidth > 700;  // each name at the end of its curve
        const axis = from ? HG.valueAxis({ min: 0, max: 'dataMax', splitLine: { show: false }, axisLabel: { color: C.muted, formatter: v => since(v * HOUR) } }) : HG.timeAxis();
        const label = { hideOverlap: true, formatter: def.low ? v => (Number.isInteger(v) ? `#${v}` : '') : say };
        charts.curves = HG.draw('curveChart', {
            grid: HG.grid({ top: 16, right: named ? 118 : 28, bottom: zoom.bottom }),
            tooltip: HG.tooltip({
                axisPointer: bars ? HG.barPointer : undefined,
                formatter: ps => {
                    const rows = HG.sortedRows(ps, say).filter(r => view === 'lines' || r.raw > 0);
                    if (def.low) rows.reverse();
                    const t = ps[0].value[0], over = rows.length - 15;
                    const total = view === 'stack' ? say(ps.reduce((sum, p) => sum + (p.value[1] || 0), 0)) : undefined;
                    return HG.tipHtml(from ? T('{t} après son arrivée', '{t} after they joined', { t: since(t * HOUR) }) : state['c.step'] === 'day' ? new Date(t).toLocaleDateString(HG.locale, { weekday: 'long', day: 'numeric', month: 'long' }) : moment(t / 1000),
                        rows.slice(0, 15), { total, notes: over > 0 ? [T('et {n} autres', 'and {n} more', { n: over })] : [] });
                },
            }),
            xAxis: axis, yAxis: HG.valueAxis({ ...(def.low ? { inverse: true, minInterval: 1 } : {}), ...height(...window_()), axisLabel: { ...label, ...(state['c.from'] ? { showMinLabel: false, showMaxLabel: false } : {}) } }), dataZoom: zoom.dataZoom,
            series: lines.map((l, k) => (bars ? { type: 'bar', name: l.name, data: drawn[k], stack: 'all', barMaxWidth: 46, barCategoryGap: '18%', itemStyle: { color: view === 'sum' ? l.color : HG.rgba(l.color, 0.85) }, emphasis: { focus: 'series' } } : {
                type: 'line', name: l.name, data: drawn[k],
                stack: view === 'stack' ? 'all' : undefined, step: def.low ? 'end' : false, sampling: count > 600 ? 'lttb' : undefined,
                showSymbol: count < 40, symbol: 'circle', symbolSize: 5, connectNulls: false,
                lineStyle: { width: view === 'stack' ? 1 : big ? 2.5 : 2, color: l.color, type: view === 'stack' ? 'solid' : l.dash }, itemStyle: { color: l.color },
                areaStyle: view === 'stack' ? { color: HG.rgba(l.color, 0.55) } : lines.length === 1 && !def.low ? { color: HG.areaFill(l.color, 0.32, 0.02), origin: 'start' } : undefined,
                endLabel: named ? { show: true, color: l.color, fontSize: 11.5, fontWeight: 600, distance: 8, formatter: () => clip(l.name, 14) } : undefined,
                labelLayout: named ? { moveOverlap: 'shiftY' } : undefined,
                emphasis: { focus: 'series' },
            })),
        });
        charts.curves.stFit = () => {
            const z = charts.curves.getOption().dataZoom?.[0], whole = !z || (z.start <= 0.01 && z.end >= 99.99);
            state['c.from'] = whole ? '' : String(Math.round(z.startValue / scale));
            state['c.to'] = whole ? '' : String(Math.round(z.endValue / scale));
            charts.curves.setOption({ yAxis: { ...height(...window_()), axisLabel: { showMinLabel: whole ? null : false, showMaxLabel: whole ? null : false } } });
            clearTimeout(charts.curves.stTimer);
            charts.curves.stTimer = setTimeout(writeAddress, 300);
        };
        if (!charts.curves.stHeard) {
            charts.curves.stHeard = true;
            let asked = 0;
            charts.curves.on('datazoom', () => { cancelAnimationFrame(asked); asked = requestAnimationFrame(() => charts.curves.stFit()); });
        }
    }

    /* ---------------------------------------------------------------- Zoom of the big view: the wheel or two fingers, a
       drag to move, the buttons above the chart, a double click to see everything again */
    const isBig = id => !!$(id).closest('.hg-chart-big-card');
    const clip = (text, n) => (text.length > n ? text.slice(0, n - 1) + '…' : text);
    // Both directions at once, or one of them; nothing in the normal view, where the wheel scrolls the page
    const inside = (id, axes, extra = {}) => (!isBig(id) ? [] : axes.map(axis => ({ type: 'inside', [`${axis}AxisIndex`]: 0, filterMode: 'none', zoomOnMouseWheel: true, moveOnMouseMove: true, moveOnMouseWheel: false, ...extra })));
    function zoomBy(id, by) {
        const chart = echarts.getInstanceByDom($(id));
        const parts = chart?.getOption().dataZoom || [], done = new Set();
        parts.forEach((z, i) => {
            const axis = z.yAxisIndex != null && z.xAxisIndex == null ? 'y' : z.orient === 'vertical' ? 'y' : 'x';
            if (done.has(axis)) return;  // the slider and the wheel of one axis move together
            done.add(axis);
            const middle = (z.start + z.end) / 2, half = by ? Math.min(50, (z.end - z.start) / 2 * by) : 50;
            const start = Math.max(0, Math.min(100 - half * 2, middle - half));
            chart.dispatchAction({ type: 'dataZoom', dataZoomIndex: i, start, end: Math.min(100, start + half * 2) });
        });
    }

    function drawLegend(list, view) {
        $('curveLegend').innerHTML = view === 'sum' ? '' : list.map(i => `<li><button type="button" data-off="${data.players[i].id}" title="${HG.esc(T('Retirer', 'Remove'))}">`
            + `<i class="is-${view === 'stack' ? 'solid' : dash(i)}" style="--c:${color(i)}"></i>${HG.esc(data.players[i].name)}</button></li>`).join('');
    }
    function drawPlayers() {
        const list = chosen(), text = $('playersSearch').value.trim().toLowerCase();
        $('playersCount').textContent = list.length;
        $('playersList').innerHTML = data.players.map((p, i) => (text && !p.name.toLowerCase().includes(text) ? '' :
            `<label><input type="checkbox" value="${p.id}"${list.includes(i) ? ' checked' : ''}><img src="${HG.esc(p.avatar || NO_AVATAR)}" data-fallback="${NO_AVATAR}" alt="" loading="lazy"><span>${HG.esc(p.name)}</span><small>${number(p)}</small></label>`)).join('');
    }
    function toggle(id, on) {
        const ids = chosen().map(i => data.players[i].id).filter(x => x !== id);
        if (on) ids.push(id);
        choose(ids.join(',') || 'none');
    }

    /* ---------------------------------------------------------------- Compare */
    const finalPlayers = key => {
        const def = FINAL[key];
        return data.players.filter(p => def.get(p) != null).sort((a, b) => (def.low ? def.get(a) - def.get(b) : def.get(b) - def.get(a)));
    };
    const barColor = p => (p.id === CFG.me ? '#d9a043' : '#717cf8');
    function renderCompare() {
        const def = FINAL[state['b.metric']], log = state['b.scale'] === 'log', big = isBig('barChart');
        const list = finalPlayers(state['b.metric']).slice(0, state['b.top'] === 'all' ? undefined : Number(state['b.top']));
        const values = list.map(def.get), above = values.filter(v => v > 0), low = Math.min(...above), high = Math.max(...above);
        $('barTitle').textContent = def.name;
        const head = !big && $('barBox').clientWidth < 600 ? 34 : 4;  // on a phone, the first figure would be under the button that enlarges
        if (!big) $('barBox').style.height = `${Math.max(180, list.length * 30 + 46 + head)}px`;
        // On a log scale the smallest bar keeps a tenth of the width: a bar has no real start there
        const start = above.length ? Math.log10(low) - Math.max(0.3, (Math.log10(high) - Math.log10(low)) * 0.12) : 0;
        const long = v => (log ? (v > 0 ? Math.log10(v) - start : null) : v);
        const shown = big ? Math.max(6, Math.floor($('barChart').clientHeight / 30)) : list.length;
        charts.bars = HG.draw('barChart', {
            grid: HG.grid({ left: 8, right: 104, top: head }),
            tooltip: HG.tooltip({ axisPointer: HG.barPointer, formatter: ps => { const p = list[ps[0].dataIndex]; return HG.tipHtml(`${number(p)} ${p.name}`, [{ color: ps[0].color, name: def.name, value: show(def, def.get(p)) }], { sub: values[0] > 0 && ps[0].dataIndex ? T('{n} du premier', '{n} of the first one', { n: percent(def.get(p) / values[0]) }) : '' }); } }),
            xAxis: HG.valueAxis({ min: 0, max: log && above.length ? Math.log10(high) - start : undefined, splitLine: { show: !log, lineStyle: { color: C.grid } }, axisLabel: { show: !log, formatter: v => show(def, v), hideOverlap: true } }),
            yAxis: HG.categoryAxis(list.map((_, i) => String(i)), { inverse: true, axisLabel: { color: C.text, interval: 0, formatter: i => `{name|${clip(list[i].name, 16)}} {f${i}|}`,
                rich: { name: { color: C.text, fontSize: 12.5, align: 'right' }, ...Object.fromEntries(list.map((p, i) => [`f${i}`, { width: 20, height: 20, backgroundColor: { image: p.avatar || NO_AVATAR } }])) } } }),
            dataZoom: big && list.length > shown ? inside('barChart', ['y'], { startValue: 0, endValue: shown - 1, zoomOnMouseWheel: 'ctrl', moveOnMouseWheel: true }) : [],
            series: [{
                type: 'bar', barMaxWidth: 18, data: values.map((v, i) => ({ value: long(v), itemStyle: { color: new echarts.graphic.LinearGradient(0, 0, 1, 0, [{ offset: 0, color: HG.rgba(barColor(list[i]), 0.55) }, { offset: 1, color: barColor(list[i]) }]) } })),
                label: { show: true, position: 'right', color: C.text, fontWeight: 600, formatter: p => show(def, values[p.dataIndex]) },
            }],
        });

        const X = FINAL[state['s.x']], Y = FINAL[state['s.y']], S = FINAL[state['s.size']], logs = state['s.scale'] === 'log';
        const biggest = Math.max(...data.players.map(p => S.get(p) || 0), 1);
        // Only the figures spread over a wide range go on a log scale
        const kind = def2 => { const all = data.players.map(def2.get).filter(v => v > 0); return { logged: logs && !def2.low && all.length > 1 && Math.max(...all) / Math.min(...all) > 30, all }; };
        const kx = kind(X), ky = kind(Y);
        const side = (def2, { logged, all }) => HG.valueAxis({ name: def2.name, nameLocation: 'middle', nameTextStyle: { color: C.muted, fontWeight: 600 }, type: logged ? 'log' : 'value', inverse: !!def2.low, scale: true,
            min: logged ? Math.min(...all) / 1.6 : def2.low ? 1 : 0, max: logged ? Math.max(...all) * 1.6 : undefined, axisLabel: { color: C.muted, hideOverlap: true, showMinLabel: logged ? false : null, showMaxLabel: logged ? false : null, formatter: v => show(def2, v) } });
        const spots = data.players.filter(p => [X, Y, S].every(m => m.get(p) != null) && (!kx.logged || X.get(p) > 0) && (!ky.logged || Y.get(p) > 0));
        charts.scatter = HG.draw('scatterChart', {
            grid: HG.grid({ left: 34, right: 24, top: 24, bottom: 34 }),
            tooltip: HG.tooltip({ trigger: 'item', formatter: p => { const who = spots[p.dataIndex]; return HG.tipHtml(`${number(who)} ${who.name}`, [...new Set([X, Y, S])].map(m => ({ color: p.color, name: m.name, value: show(m, m.get(who)), big: false }))); } }),
            xAxis: { ...side(X, kx), nameGap: 30, splitLine: { show: false } }, yAxis: { ...side(Y, ky), nameGap: 84 },
            dataZoom: inside('scatterChart', ['x', 'y']),
            series: [{
                type: 'scatter', clip: true, data: spots.map(p => ({ value: [X.get(p), Y.get(p)], itemStyle: { color: HG.rgba(barColor(p), 0.75), borderColor: C.panel, borderWidth: 2 } })),
                symbolSize: (_, p) => 10 + 30 * Math.sqrt(Math.max(0, S.low ? 1 / S.get(spots[p.dataIndex]) : S.get(spots[p.dataIndex]) / biggest)),
                label: { show: true, position: 'top', color: C.text, fontSize: 11, formatter: p => spots[p.dataIndex].name }, labelLayout: { hideOverlap: true },
            }],
        });
    }

    /* ---------------------------------------------------------------- Rhythm */
    function hourly() {
        const metric = state['h.metric'], who = state['h.who'] === 'all' ? null : data.players.findIndex(p => p.id === state['h.who']);
        const out = new Map(), add = (t, v) => out.set(t, (out.get(t) || 0) + v);
        if (metric === 'messages') data.messages.forEach(([t, p, n]) => { if (who == null || p === who) add(t, n); });
        else if (metric === 'games') Object.values(data.games).forEach(list => list.forEach(([t, p]) => { if (who == null || p === who) add(Math.floor(t / HOUR) * HOUR, 1); }));
        else {
            const lines = data[metric === 'players' ? 'clicks' : metric];
            lines.forEach((line, p) => { if (who == null || p === who) made(data, line).forEach(([t, v]) => { if (v != null) add(t, metric === 'players' ? Number(v > 0) : v); }); });
        }
        return out;
    }
    function renderRhythm() {
        const values = hourly(), first = data.times[0], last = data.times.at(-1), growing = state['h.metric'] === 'score';
        const days = [];
        for (const d = new Date(dayOf(first) * 1000); d.getTime() / 1000 < last; d.setDate(d.getDate() + 1)) days.push(d.getTime() / 1000);
        const cells = [], sums = Array.from({ length: 24 }, () => [0, 0]);
        days.forEach((day, row) => {
            for (let h = 0; h < 24; h++) {
                const at = new Date(day * 1000); at.setHours(h);
                const t = at.getTime() / 1000;
                if (t + HOUR <= first || t >= last) continue;
                const v = values.get(t) || 0;
                cells.push([h, row, v]);
                sums[h][0] += v; sums[h][1] += 1;
            }
        });
        const best = cells.reduce((a, b) => (b[2] > (a ? a[2] : 0) ? b : a), null);
        const name = HEATS[state['h.metric']], dayName = row => new Date(days[row] * 1000).toLocaleDateString(HG.locale, { weekday: 'short', day: 'numeric' });
        const at = h => new Date(2026, 0, 1, h).toLocaleTimeString(HG.locale, { hour: '2-digit', minute: '2-digit' });
        $('heatNote').textContent = best && best[2] ? T('Record : {day} à {hour}, {n}.', 'Record: {day} at {hour}, {n}.', { day: dayName(best[1]), hour: at(best[0]), n: short(best[2]) }) : T('Rien à montrer ici.', 'Nothing to show here.');
        // The total grows a thousand times bigger from one day to the next: its colors follow the order of magnitude
        const tone = v => (growing ? Math.log10(1 + v) : v), tones = cells.map(c => tone(c[2])).filter(v => v > 0);
        const lo = Math.min(...tones), hi = Math.max(...tones);
        const big = isBig('heatChart');
        charts.heat = HG.draw('heatChart', {
            dataZoom: inside('heatChart', ['x', 'y']),
            grid: HG.grid({ top: 8, right: 8 }),
            tooltip: HG.tooltip({ trigger: 'item', formatter: p => HG.tipHtml(`${dayName(p.value[1])}, ${at(p.value[0])}`, [{ color: p.color, name, value: short(p.value[2]) }]) }),
            xAxis: HG.categoryAxis(Array.from({ length: 24 }, (_, h) => at(h))), yAxis: HG.categoryAxis(days.map((_, i) => dayName(i)), { inverse: true, axisLabel: { color: C.muted, interval: 0 } }),
            series: [{
                type: 'custom', clip: true, data: cells,
                renderItem(params, api) {
                    const [x, y] = api.coord([api.value(0), api.value(1)]), [w, h] = api.size([1, 1]);
                    const value = api.value(2), cell = { type: 'rect', shape: { x: x - w / 2 + 1, y: y - h / 2 + 1, width: Math.max(1, w - 2), height: Math.max(1, h - 2) }, style: { fill: HG.heatColor('hours', tone(value), lo, hi) }, emphasis: { style: { stroke: C.strong, lineWidth: 1.5 } } };
                    // Opened big: the figure of each hour, once there is room for it
                    if (!big || !value || w < 46 || h < 18) return cell;
                    const deep = hi > lo ? (tone(value) - lo) / (hi - lo) : 1;
                    return { type: 'group', children: [cell, { type: 'text', silent: true, style: { x, y, text: short(value), fill: deep > 0.7 ? '#14151e' : '#fff', align: 'center', verticalAlign: 'middle', font: `600 ${w > 90 ? 13 : 11}px sans-serif` } }] };
                },
            }],
        });
        const mean = sums.map(([sum, n]) => (n ? sum / n : 0));
        charts.hours = HG.draw('hourChart', {
            grid: HG.grid(), xAxis: HG.categoryAxis(mean.map((_, h) => at(h))), yAxis: HG.valueAxis({ axisLabel: { formatter: v => short(v) } }),
            tooltip: HG.tooltip({ axisPointer: HG.barPointer, formatter: ps => HG.tipHtml(at(ps[0].dataIndex), [{ color: '#717cf8', name, value: short(mean[ps[0].dataIndex]) }]) }),
            series: [{ type: 'bar', name, data: mean, barMaxWidth: isBig('hourChart') ? 44 : 26, itemStyle: { color: '#717cf8' }, label: { show: isBig('hourChart'), position: 'top', color: C.text, formatter: p => (mean[p.dataIndex] ? short(mean[p.dataIndex]) : '') } }],
        });
    }

    /* ---------------------------------------------------------------- Upgrades */
    const known = CFG.upgrades.map((u, i) => (u ? { ...u, i } : null)).filter(Boolean);
    function renderUpgrades() {
        const who = data.players.findIndex(p => p.id === state['u.who']), had = {}, rows = known.slice();
        const buys = [];
        data.buys.forEach(([i, p, u, level]) => {
            if (p !== who) return;
            buys.push([data.times[i] * 1000, rows.findIndex(r => r.i === u), level - (had[u] || 0), level]);
            had[u] = level;
        });
        const used = rows.map((r, k) => k).filter(k => buys.some(b => b[1] === k)), most = Math.max(1, ...buys.map(b => b[2]));
        const zoom = HG.zoom(100, { min: 1, minSpan: 2 * HOUR * 1000 });
        charts.buys = HG.draw('buyChart', {
            grid: HG.grid({ top: 8, bottom: zoom.bottom }), dataZoom: [...zoom.dataZoom.map(z => ({ ...z, filterMode: 'none' })), ...inside('buyChart', ['x'], { minValueSpan: 2 * HOUR * 1000 })],
            tooltip: HG.tooltip({ trigger: 'item', formatter: p => HG.tipHtml(moment(p.value[0] / 1000), [{ color: p.color, name: rows[used[p.value[1]]].name, value: T('niveau {n}', 'level {n}', { n: p.value[3] }), big: false }], { sub: T('+{n} dans l’heure', '+{n} within the hour', { n: p.value[2] }) }) }),
            xAxis: { ...HG.timeAxis(), min: (data.times[0] - HOUR) * 1000, max: (data.times.at(-1) + HOUR) * 1000 },
            yAxis: HG.categoryAxis(used.map(k => rows[k].name), { inverse: true, axisLabel: { color: C.text, interval: 0, width: innerWidth < 640 ? 100 : 190, overflow: 'truncate' }, splitLine: { show: true, lineStyle: { color: C.grid } } }),
            series: [{ type: 'scatter', data: buys.map(b => [b[0], used.indexOf(b[1]), b[2], b[3]]), symbolSize: v => 7 + 17 * Math.sqrt(v[2] / most), itemStyle: { color: HG.rgba('#717cf8', 0.7) } }],
        });

        const firsts = {};
        data.buys.forEach(([i, p, u]) => { firsts[u] ??= [i, p]; });
        table($('upgradeTable'), [
            { key: 'name', name: T('Amélioration', 'Upgrade'), text: true, get: u => u.name, html: u => `<span class="st-name">${icon(u.key)}<span>${HG.esc(u.name)}</span></span>` },
            { key: 'owners', name: T('Joueurs', 'Players'), get: u => u.levels.length },
            { key: 'mean', name: T('Niveau moyen', 'Average level'), get: u => u.sum / Math.max(1, u.levels.length), show: v => HG.fmt(v, 1) },
            { key: 'best', name: T('Plus haut niveau', 'Highest level'), get: u => Math.max(0, ...u.levels), show: (v, u) => `${v} / ${u.max}` },
            { key: 'maxed', name: T('Au maximum', 'Maxed'), get: u => u.levels.filter(l => l >= u.max).length },
            { key: 'sum', name: T('Niveaux achetés', 'Levels bought'), get: u => u.sum },
            { key: 'share', name: T('Part de la production', 'Share of the production'), get: u => data.shares[u.key] || 0, show: v => (v ? percent(v) : '–') },
            { key: 'first', name: T('Premier à l’avoir', 'First to get it'), low: true, get: u => (firsts[u.i] ? firsts[u.i][0] : Infinity),
                // In the very first snapshot: nobody knows who was first
                show: (v, u) => (!firsts[u.i] ? '–' : v === 0 ? T('avant le {date}', 'before {date}', { date: moment(data.times[0]) }) : `${data.players[firsts[u.i][1]].name} · ${moment(data.times[v])}`) },
        ], known.map(u => { const levels = data.players.map(p => p.levels[u.key] || 0).filter(Boolean); return { ...u, levels, sum: levels.reduce((a, b) => a + b, 0) }; }), null);

        table($('duoTable'), [
            { key: 'name', name: T('Duo', 'Duo'), text: true, get: d => d.name, html: d => `<span class="st-name"><span>${HG.esc(d.name)}</span></span>` },
            { key: 'owners', name: T('Joueurs', 'Players'), get: d => d.who.length },
            { key: 'who', name: T('Trouvé par', 'Found by'), text: true, get: d => d.who.join(', '), html: d => `<span class="st-who">${HG.esc(d.who.join(', '))}</span>` },
        ], CFG.duos.map(d => ({ ...d, who: data.players.filter(p => p.duos.includes(d.key)).map(p => p.name) })), null);
        $('duoCard').hidden = !CFG.duos.length;

        table($('matrixTable'), [
            playerColumn,
            ...known.map(u => ({ key: u.key, name: u.name, head: icon(u.key), get: p => p.levels[u.key] || 0, show: v => (v ? String(v) : '·'), heat: v => (v ? 0.1 + 0.6 * Math.min(1, v / u.max) : 0) })),
        ], data.players, null);
    }

    /* ---------------------------------------------------------------- Mini-games: the honey and the sled, played to the end */
    function drawFacts(node, facts) {
        node.innerHTML = facts.map(([value, text, more]) => `<li><b>${HG.esc(value)}</b><span>${HG.esc(text)}</span>${more ? `<small>${HG.esc(more)}</small>` : ''}</li>`).join('');
    }
    function renderGames() {
        const kind = state['g.kind'], list = data.games[kind], who = state['g.who'] === 'all' ? -1 : data.players.findIndex(p => p.id === state['g.who']);
        const mine = list.filter(g => g[1] === who), gold = '#fbbf3c', blue = '#717cf8', big = isBig('gameChart');
        const mean = games => (games.length ? games.reduce((sum, g) => sum + g[2], 0) / games.length : 0);
        const fair = list.filter(g => !data.players[g[1]].elf);  // no record for the mechanical elves
        const best = fair.reduce((a, g) => (!a || g[2] > a[2] ? g : a), null), facts = who < 0 ? list : mine;
        const top = facts.reduce((a, g) => ((who >= 0 || !data.players[g[1]].elf) && (!a || g[2] > a[2]) ? g : a), null);
        $('gameEmpty').hidden = list.length > 0;
        drawFacts($('gameFacts'), [
            [HG.fmt(facts.length), T('parties jouées', 'games played')],
            ...(who < 0 ? [[HG.fmt(new Set(list.map(g => g[1])).size), T('joueurs', 'players')]] : []),
            [top ? HG.fmt(top[2]) : '–', T('record', 'record'), top ? `${who < 0 ? data.players[top[1]].name + ' · ' : ''}${moment(top[0])}` : ''],
            [facts.length ? HG.fmt(mean(facts)) : '–', T('score moyen', 'average score')],
            [short(facts.reduce((sum, g) => sum + g[2], 0)), kind === 'honey' ? T('points en tout', 'points in all') : T('feux ramenés', 'fireworks brought back')],
        ]);

        // Every game, and the record as it went up
        let record = 0;
        const steps = [];
        fair.forEach(g => { if (g[2] > record) { record = g[2]; steps.push([g[0] * 1000, record, g[1]]); } });
        if (steps.length) steps.push([list.at(-1)[0] * 1000, record, steps.at(-1)[2]]);
        const zoom = HG.zoom(list.length, { min: 8, minSpan: HOUR * 1000 });
        const dots = (games, color, size, name, z) => ({ type: 'scatter', name, z, data: games.map(g => [g[0] * 1000, g[2], g[1]]), symbolSize: size, itemStyle: { color }, large: false });
        charts.games = HG.draw('gameChart', {
            grid: HG.grid({ top: 16, right: 24, bottom: zoom.bottom }), xAxis: HG.timeAxis(), yAxis: HG.valueAxis(big ? { axisLabel: { showMinLabel: false, showMaxLabel: false } } : {}),
            dataZoom: [...zoom.dataZoom.map(z => ({ ...z, filterMode: 'none' })), ...inside('gameChart', ['x', 'y'])],
            tooltip: HG.tooltip({ trigger: 'item', formatter: p => HG.tipHtml(data.players[p.value[2]].name, [{ color: p.color, name: p.seriesName, value: HG.fmt(p.value[1]), big: false }], { sub: moment(p.value[0] / 1000) }) }),
            series: [
                dots(who < 0 ? list : list.filter(g => g[1] !== who), HG.rgba(blue, who < 0 ? 0.6 : 0.22), big ? 9 : 7, T('Score', 'Score'), 2),
                { type: 'line', name: T('Record', 'Record'), step: 'end', data: steps, showSymbol: true, symbol: 'circle', symbolSize: 6, z: 3, lineStyle: { color: '#3bb38c', width: 2 }, itemStyle: { color: '#3bb38c' } },
                dots(mine, gold, big ? 12 : 10, T('Score', 'Score'), 4),
            ],
        });

        // Spread: about twenty columns of a round width
        const shown = who < 0 ? list : mine, highest = Math.max(1, ...shown.map(g => g[2]));
        const width = [1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000].find(w => highest / w <= 20) || 2000;
        const piles = Array(Math.floor(highest / width) + 1).fill(0);
        shown.forEach(g => { piles[Math.floor(g[2] / width)] += 1; });
        const range = i => `${HG.fmt(i * width)} – ${HG.fmt((i + 1) * width - 1)}`;
        charts.spread = HG.draw('spreadChart', {
            grid: HG.grid({ top: 16 }), xAxis: HG.categoryAxis(piles.map((_, i) => HG.fmt(i * width))), yAxis: HG.valueAxis({ minInterval: 1 }),
            tooltip: HG.tooltip({ axisPointer: HG.barPointer, formatter: ps => HG.tipHtml(range(ps[0].dataIndex), [{ color: blue, name: T('parties', 'games'), value: HG.fmt(piles[ps[0].dataIndex]) }], { sub: percent(piles[ps[0].dataIndex] / Math.max(1, shown.length)) }) }),
            series: [{ type: 'bar', data: piles, barMaxWidth: 40, itemStyle: { color: who < 0 ? blue : gold } }],
        });

        // The first game of each player, their second one…: as long as three players got there
        const turns = [], seen = {};
        list.forEach(g => { const n = seen[g[1]] = (seen[g[1]] || 0) + 1; (turns[n - 1] ??= []).push(g[2]); });
        const wide = Math.max(turns.filter(t => t.length >= Math.min(3, Object.keys(seen).length)).length, mine.length);
        const average = turns.slice(0, wide).map(t => (t.length >= Math.min(3, Object.keys(seen).length) ? Math.round(t.reduce((a, b) => a + b, 0) / t.length) : null));
        charts.learn = HG.draw('learnChart', {
            grid: HG.grid({ top: 16 }), xAxis: HG.categoryAxis(Array.from({ length: wide }, (_, i) => String(i + 1)), { boundaryGap: false }), yAxis: HG.valueAxis(),
            tooltip: HG.tooltip({ formatter: ps => HG.tipHtml(T('Partie n° {n}', 'Game no. {n}', { n: ps[0].dataIndex + 1 }), HG.sortedRows(ps, v => HG.fmt(v)).map(r => ({ ...r, big: false })), { sub: T('{n} joueurs', '{n} players', { n: turns[ps[0].dataIndex].length }) }) }),
            series: [
                { type: 'line', name: T('Moyenne', 'Average'), data: average, showSymbol: average.length < 30, symbol: 'circle', symbolSize: 6, lineStyle: { color: blue, width: 2 }, itemStyle: { color: blue }, areaStyle: { color: HG.areaFill(blue, 0.3) } },
                ...(who < 0 ? [] : [{ type: 'line', name: data.players[who].name, data: mine.map(g => g[2]), showSymbol: true, symbol: 'circle', symbolSize: 7, lineStyle: { color: gold, width: 2 }, itemStyle: { color: gold } }]),
            ],
        });

        const of = p => p.games[kind];
        table($('gameTable'), [
            playerColumn,
            { key: 'best', name: T('Record', 'Record'), get: p => of(p).best, show: v => HG.fmt(v) },
            { key: 'mean', name: T('Score moyen', 'Average score'), get: p => of(p).sum / of(p).count, show: v => HG.fmt(v) },
            { key: 'count', name: T('Parties', 'Games'), get: p => of(p).count, show: v => HG.fmt(v) },
            { key: 'sum', name: T('Total', 'Total'), get: p => of(p).sum, show: v => HG.fmt(v) },
            { key: 'last', name: T('Dernière partie', 'Last game'), get: p => of(p).last, show: moment },
        ], data.players.filter(p => of(p).count), sorts.gameTable || 'best');
    }

    /* ---------------------------------------------------------------- Tables: sorted by a click on a title */
    const face = p => `<span class="st-name"><img src="${HG.esc(p.avatar || NO_AVATAR)}" data-fallback="${NO_AVATAR}" alt="" loading="lazy"><span>${HG.esc(p.name)}</span></span>`;
    const playerColumn = { key: 'player', name: T('Joueur', 'Player'), text: true, get: p => p.name, html: face };
    const sorts = {};
    // columns: { key, name, head (HTML of the title), get, show, html, low (smallest first), text, heat }
    function table(node, columns, rows, sort, onSort) {
        let by = sort || sorts[node.id] || null;
        const column = by && columns.find(c => c.key === by.replace('-', ''));
        const back = by && by.startsWith('-');  // the other way round
        const list = rows.slice();
        if (column) {
            const way = (column.low || column.text ? 1 : -1) * (back ? -1 : 1);
            const get = r => (column.low ? column.get(r) ?? Infinity : column.get(r));  // no place: after the others
            list.sort((a, b) => way * (column.text ? column.get(a).localeCompare(column.get(b), HG.locale) : (get(a) === get(b) ? 0 : get(a) < get(b) ? -1 : 1)));
        }
        const rises = c => !!(c.low || c.text) !== !!back;
        node.innerHTML = `<thead><tr>${columns.map(c => `<th scope="col"${c === column ? ` aria-sort="${rises(c) ? 'ascending' : 'descending'}"` : ''}><button type="button" data-sort="${c.key}"${c.head ? ` data-tip="${HG.esc(c.name)}" aria-label="${HG.esc(c.name)}"` : ''}>${c.head || HG.esc(c.name)}</button></th>`).join('')}</tr></thead>`
            + `<tbody>${list.map(r => `<tr${r.id && r.id === CFG.me ? ' class="is-me"' : ''}>${columns.map(c => { const v = c.get(r); return `<td${c.heat ? ` style="--heat:${c.heat(v).toFixed(2)}"` : ''}>${c.html ? c.html(r) : HG.esc(c.show ? c.show(v, r) : short(v))}</td>`; }).join('')}</tr>`).join('')}</tbody>`;
        node.stTable = { columns, rows, list };
        node.onclick = e => {
            const button = e.target.closest('[data-sort]');
            if (!button) return;
            const next = by === button.dataset.sort ? `-${button.dataset.sort}` : button.dataset.sort;
            sorts[node.id] = next;
            if (onSort) onSort(next); else table(node, columns, rows, next);
            node.querySelector(`[data-sort="${button.dataset.sort}"]`)?.focus({ preventScroll: true });
        };
    }
    function renderPlayers() {
        const wanted = state['t.columns'].split(','), full = state['t.numbers'] === 'full', text = $('tableSearch').value.trim().toLowerCase();
        table($('playerTable'), [playerColumn, ...Object.entries(FINAL).filter(([key]) => wanted.includes(key)).map(([key, def]) => ({
            key, name: def.name, low: def.low, get: def.get, show: v => (def.format ? def.format(v) : full ? HG.fmt(v) : show(def, v)),
        }))], data.players.filter(p => !text || p.name.toLowerCase().includes(text)), state['t.sort'], next => { state['t.sort'] = next; renderPlayers(); writeAddress(); });
    }
    function renderColumns() {
        const wanted = state['t.columns'].split(',');
        $('columnsList').innerHTML = Object.entries(FINAL).map(([key, def]) => `<label><input type="checkbox" value="${key}"${wanted.includes(key) ? ' checked' : ''}><span>${HG.esc(def.name)}</span></label>`).join('');
    }
    function renderRace() {
        const top = Math.max(...data.players.map(p => p.score));
        const goals = [1e6, 1e9, 1e12, 1e13, 1e14, 1e15, 1e16, 1e17, 1e18].filter(g => g <= top);
        const when = data.score.map(line => goals.map(goal => {
            const i = line.findIndex(v => v != null && v >= goal);
            // Already there at the very first snapshot of the event: nobody knows when
            return i < 0 || i === 0 ? null : data.times[i];
        }));
        const rows = data.players.map((p, i) => ({ ...p, when: when[i] })), after = state['m.time'] === 'since';
        table($('raceTable'), [playerColumn, ...goals.map((goal, g) => ({
            key: `g${g}`, name: HG.shortNumber(goal), low: true, get: r => (r.when[g] == null ? Infinity : after ? Math.max(0, r.when[g] - r.joined) : r.when[g]), show: v => (v === Infinity ? '–' : after ? since(v) : moment(v)),
        }))], rows, null);
    }

    /* ---------------------------------------------------------------- Files */
    function save(name, href) {
        const a = document.createElement('a');
        a.download = name; a.href = href;
        a.click();
    }
    // Excel wants the separator of the language; a name can never start a formula
    const cell = v => { const s = typeof v === 'number' ? String(v).replace('.', HG.lang === 'en' ? '.' : ',') : String(v ?? '').replace(/^([=+\-@\t\r])/, "'$1"); return /[";,\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
    function saveCsv(name, rows) {
        const url = URL.createObjectURL(new Blob(['\ufeff' + rows.map(r => r.map(cell).join(HG.lang === 'en' ? ',' : ';')).join('\r\n')], { type: 'text/csv' }));
        save(`${name}.csv`, url);
        setTimeout(() => URL.revokeObjectURL(url), 5000);
    }
    const exact = (c, r) => { const v = c.get(r); return v === Infinity ? '' : c.key === 'joined' || c.key === 'last' || (c.key[0] === 'g' && v > 1e9) ? new Date(v * 1000).toISOString() : c.key === 'first' ? c.show(v, r) : v; };
    function saveTable(id) {
        const { columns, list } = $(id).stTable;
        saveCsv(`sablier-${id}`, [columns.map(c => c.name), ...list.map(r => columns.map(c => exact(c, r)))]);
    }
    async function saveCurves() {
        const step = state['c.step'] === '10' && !CURVES[state['c.metric']].hourly ? 10 : 60, d = await load(step), list = chosen();
        const lines = list.map(i => new Map(points(d, i))), moments = [...new Set(lines.flatMap(l => [...l.keys()]))].sort((a, b) => a - b);
        saveCsv(`sablier-${state['c.metric']}`, [[T('Date', 'Date'), ...list.map(i => data.players[i].name)], ...moments.map(t => [new Date(t * 1000).toISOString(), ...lines.map(l => l.get(t) ?? '')])]);
    }

    /* ---------------------------------------------------------------- Page */
    const RENDER = {
        curves: () => { drawPlayers(); return renderCurves(); }, compare: renderCompare, rhythm: renderRhythm, upgrades: renderUpgrades,
        games: renderGames,
        tables: () => { renderColumns(); renderPlayers(); renderRace(); },
    };
    const PART = { c: () => renderCurves(), b: renderCompare, s: renderCompare, h: renderRhythm, u: renderUpgrades, g: renderGames, t: renderPlayers, m: renderRace };
    function showSettings() {
        document.querySelectorAll('button[data-set]').forEach(b => {
            const on = state[b.dataset.set] === b.dataset.value;
            b.classList.toggle('active', on);
            b.setAttribute('aria-pressed', String(on));
        });
        document.querySelectorAll('select[data-set]').forEach(s => { if (s.value !== state[s.dataset.set]) { s.value = state[s.dataset.set]; s.dispatchEvent(new Event('change', { bubbles: true })); } });
    }
    function open(tab) {
        state.tab = tab;
        document.querySelectorAll('.graphs-tab-btn').forEach(b => { b.classList.toggle('active', b.dataset.tab === tab); b.setAttribute('aria-selected', String(b.dataset.tab === tab)); });
        CHOICES.tab.forEach(key => $(`st-${key}`).classList.toggle('active', key === tab));
        RENDER[tab]();
    }
    function set(key, value) {
        if (state[key] === value) return;
        state[key] = value;
        // Each figure starts on the scale that suits it
        if (key === 'c.metric' || key === 'c.mode') state['c.scale'] = HUGE.includes(state['c.metric']) ? 'log' : 'linear';
        if (key === 'b.metric') state['b.scale'] = HUGE.includes(value) ? 'log' : 'linear';
        if (key === 'c.axis' || key === 'c.view') state['c.from'] = state['c.to'] = '';  // not the same time any more
        showSettings();
        PART[key[0]]();
        writeAddress();
    }

    function bind() {
        document.addEventListener('click', e => {
            const b = e.target.closest('button');
            // A panel closes with a click beside it
            document.querySelectorAll('.st-panel:not([hidden])').forEach(panel => { if (!panel.parentElement.contains(e.target)) { panel.hidden = true; panel.previousElementSibling.setAttribute('aria-expanded', 'false'); } });
            if (!b) return;
            if (b.dataset.by) zoomBy(b.closest('[data-zoom]').dataset.zoom, Number(b.dataset.by));
            else if (b.dataset.set) set(b.dataset.set, b.dataset.value);
            else if (b.dataset.tab) { open(b.dataset.tab); writeAddress(); }
            else if (b.getAttribute('aria-controls')?.endsWith('Panel')) { const panel = $(b.getAttribute('aria-controls')); panel.hidden = !panel.hidden; b.setAttribute('aria-expanded', String(!panel.hidden)); }
            else if (b.dataset.players) choose({ all: 'all', none: 'none', me: CFG.me && data.players.some(p => p.id === CFG.me) ? CFG.me : 'none' }[b.dataset.players] || `top${b.dataset.players}`);
            else if (b.dataset.off) toggle(b.dataset.off, false);
            else if (b.dataset.csv) saveTable(b.dataset.csv);
            else if (b.dataset.act === 'csv') saveCurves();
            else if (b.dataset.act === 'png') save('sablier.png', charts.curves.getDataURL({ pixelRatio: 2, backgroundColor: C.panel }));
            else if (b.dataset.act === 'reset') { state['c.from'] = state['c.to'] = ''; renderCurves(); writeAddress(); }
        });
        document.addEventListener('change', e => {
            const s = e.target;
            if (s.matches('select[data-set]')) set(s.dataset.set, s.value);
            else if (s.closest('#playersList')) toggle(s.value, s.checked);
            else if (s.closest('#columnsList')) {
                state['t.columns'] = [...document.querySelectorAll('#columnsList input:checked')].map(i => i.value).join(',') || 'place';
                renderPlayers();
                writeAddress();
            }
        });
        document.addEventListener('chart:big', () => RENDER[state.tab]());
        document.addEventListener('dblclick', e => { const box = e.target.closest('.hg-chart-big-card .an-chart > .st-fill'); if (box) zoomBy(box.id, 0); });
        document.addEventListener('keydown', e => {
            if (e.key !== 'Escape') return;
            document.querySelectorAll('.st-panel:not([hidden])').forEach(panel => { panel.hidden = true; panel.previousElementSibling.setAttribute('aria-expanded', 'false'); panel.previousElementSibling.focus(); });
        });
        $('playersSearch').addEventListener('input', drawPlayers);
        $('tableSearch').addEventListener('input', renderPlayers);
        window.addEventListener('hashchange', () => { Object.assign(state, DEFAULTS); readAddress(); showSettings(); open(state.tab); });
    }

    async function start() {
        try {
            data = complete(await load(60));
            data.players.forEach(p => { if (p.elf) p.name += ` (${T('lutin', 'elf')})`; });
        } catch (e) {
            $('stError').hidden = false;
            document.querySelectorAll('.chart-loading-overlay').forEach(n => n.classList.add('loaded'));
            return;
        }
        data.total = data.players.reduce((sum, p) => sum + p.score, 0);
        // Nobody came after their own first snapshot
        data.players.forEach((p, i) => { p.joined = Math.min(p.joined, data.times[Math.max(0, data.score[i].findIndex(v => v != null))]); });
        data.players.forEach((p, i) => { p.bestHour = Math.max(0, ...made(data, data.clicks[i]).map(([, v]) => v || 0)); });
        data.players.forEach((p, i) => {
            p.games = Object.fromEntries(Object.entries(data.games).map(([kind, list]) => {
                const mine = list.filter(g => g[1] === i), sum = mine.reduce((all, g) => all + g[2], 0);
                return [kind, { count: mine.length, best: Math.max(0, ...mine.map(g => g[2])), sum, last: mine.at(-1)?.[0] }];
            }));
        });
        drawFacts($('stFacts'), [
            [HG.fmt(data.players.length), T('joueurs', 'players')], [short(data.total), T('flocons récoltés', 'snowflakes collected')],
            [short(data.players.reduce((n, p) => n + p.clicks, 0)), T('clics', 'clicks')], [`${HG.fmt(Math.floor(data.players.reduce((n, p) => n + p.play, 0) / HOUR))} h`, T('de jeu', 'of play')],
            [short(data.players.reduce((n, p) => n + p.bought, 0)), T('niveaux achetés', 'levels bought')], [HG.fmt(Object.values(data.games).reduce((n, list) => n + list.length, 0)), T('parties de mini-jeux', 'mini-games')],
        ]);
        // A picture that is gone (new avatar since): the usual one, also in the charts, which cannot do it alone
        data.players.forEach(p => { if (!p.avatar) return; const img = new Image(); img.onerror = () => { p.avatar = null; clearTimeout(start.again); start.again = setTimeout(() => { if (state.tab === 'compare') renderCompare(); }, 300); }; img.src = p.avatar; });
        const fill = (id, pairs) => { $(id).innerHTML = pairs.map(([value, text]) => `<option value="${value}">${HG.esc(text)}</option>`).join(''); };
        const people = data.players.map(p => [p.id, `${number(p)} ${p.name}`]), figures = Object.entries(FINAL).filter(([, def]) => !def.table).map(([key, def]) => [key, def.name]);
        fill('st-c-metric', Object.entries(CURVES).map(([key, def]) => [key, def.name]));
        ['st-b-metric', 'st-s-x', 'st-s-y', 'st-s-size'].forEach(id => fill(id, id === 'st-b-metric' ? figures.filter(([key]) => key !== 'place') : figures));
        fill('st-h-metric', Object.entries(HEATS));
        fill('st-g-who', [['all', T('Tout le monde', 'Everybody')], ...people]);
        fill('st-h-who', [['all', T('Tout le monde', 'Everybody')], ...people]);
        fill('st-u-who', people);
        readAddress();
        showSettings();
        bind();
        document.querySelectorAll('select[data-set]').forEach(s => s.dispatchEvent(new Event('change', { bubbles: true })));
        open(state.tab);
    }
    start();
}());
