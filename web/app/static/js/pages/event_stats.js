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
        joined: { name: T('Première visite', 'First visit'), get: p => p.joined, format: moment, low: true, table: true },
    };
    const HEATS = {
        clicks: T('Clics à la main', 'Clicks by hand'),
        score: T('Flocons récoltés', 'Snowflakes collected'),
        levels: T('Niveaux achetés', 'Levels bought'),
        messages: T('Messages', 'Messages'),
        players: T('Joueurs qui ont cliqué', 'Players who clicked'),
    };
    const number = p => (p.place == null ? '–' : '#' + p.place);
    const show = (def, v) => (v == null ? '–' : def.format ? def.format(v) : def.low ? HG.fmt(v) : short(v));

    /* ---------------------------------------------------------------- Settings, kept in the address */
    const DEFAULTS = {
        tab: 'curves', 'c.metric': 'score', 'c.view': 'lines', 'c.mode': 'total', 'c.step': '60', 'c.scale': 'log', 'c.axis': 'date', 'c.players': 'top5', 'c.from': '', 'c.to': '',
        'b.metric': 'score', 'b.top': '25', 'b.scale': 'log', 's.x': 'clicks', 's.y': 'score', 's.size': 'play', 's.scale': 'log',
        'h.metric': 'clicks', 'h.who': 'all', 'u.who': '', 't.numbers': 'short', 't.sort': 'place', 't.columns': 'place,score,share,rate,spent,clicks,bestHour,play,bought,duos,emoji,messages', 'm.time': 'date',
    };
    const state = { ...DEFAULTS };
    const CHOICES = { tab: ['curves', 'compare', 'rhythm', 'upgrades', 'tables'] };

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
        if (state['h.who'] !== 'all') known('h.who', ['all', ...ids]);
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
        document.querySelectorAll('#st-curves button[data-set]').forEach(b => { b.disabled = !!locks[b.dataset.set] || (lock10 && b.dataset.set === 'c.step' && b.dataset.value === '10'); });
        const step = state['c.step'] === '10' && !lock10 ? 10 : 60;
        let d;
        const wait = document.querySelector('#st-curves .chart-loading-overlay');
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
        const count = Math.max(0, ...lines.map(l => l.pts.length));
        const zoom = HG.zoom(count, { min: 8, minSpan: from ? 2 : 2 * HOUR * 1000, label: from ? v => since(v * HOUR) : undefined });
        const scale = from ? 1 / HOUR : 1000;  // hours since they joined, or a date
        zoom.dataZoom.forEach(z => {
            z.filterMode = 'none';
            if (state['c.from'] && state['c.to']) { z.startValue = Number(state['c.from']) * scale; z.endValue = Number(state['c.to']) * scale; }
        });
        if (zoom.dataZoom.length) {
            const { startValue, endValue } = zoom.dataZoom[0];
            zoom.dataZoom.push({ type: 'inside', filterMode: 'none', zoomOnMouseWheel: 'ctrl', moveOnMouseWheel: false, moveOnMouseMove: matchMedia('(pointer: fine)').matches, startValue, endValue });
        }
        // Log: the curve is drawn on the exponents, so every line of the scale is a power of ten
        const say = log ? v => show(def, tidy(10 ** v)) : v => show(def, v);
        let low = Infinity, high = 0;
        lines.forEach(l => l.pts.forEach(p => { if (p[1] > 0) { low = Math.min(low, p[1]); high = Math.max(high, p[1]); } }));
        const bottom = Math.max(0, Math.floor(Math.log10(low))), span = Math.log10(high) - bottom;
        const rung = [1, 2, 3, 6].find(r => span / r <= 7) || 6;  // powers of ten between two lines
        const axis = from ? HG.valueAxis({ min: 0, max: 'dataMax', splitLine: { show: false }, axisLabel: { color: C.muted, formatter: v => since(v * HOUR) } }) : HG.timeAxis();
        const up = def.low ? { inverse: true, min: 1, max: data.players.length, minInterval: 1, axisLabel: { formatter: v => `#${v}` } }
            : log && high ? { min: bottom, max: bottom + rung * Math.ceil((Math.log10(high) - bottom) / rung), interval: rung, axisLabel: { formatter: say } } : { axisLabel: { formatter: say } };
        charts.curves = HG.draw('curveChart', {
            grid: HG.grid({ top: 16, right: 28, bottom: zoom.bottom }),
            tooltip: HG.tooltip({
                formatter: ps => {
                    const rows = HG.sortedRows(ps, say);
                    if (def.low) rows.reverse();
                    const t = ps[0].value[0], over = rows.length - 15;
                    const total = view === 'stack' ? say(ps.reduce((sum, p) => sum + (p.value[1] || 0), 0)) : undefined;
                    return HG.tipHtml(from ? T('{t} après son arrivée', '{t} after they joined', { t: since(t * HOUR) }) : state['c.step'] === 'day' ? new Date(t).toLocaleDateString(HG.locale, { weekday: 'long', day: 'numeric', month: 'long' }) : moment(t / 1000),
                        rows.slice(0, 15), { total, notes: over > 0 ? [T('et {n} autres', 'and {n} more', { n: over })] : [] });
                },
            }),
            xAxis: axis, yAxis: HG.valueAxis(up), dataZoom: zoom.dataZoom,
            series: lines.map(l => ({
                type: 'line', name: l.name, data: l.pts.map(([t, v]) => [t * scale, !log ? v : v > 0 ? Math.log10(v) : null]),
                stack: view === 'stack' ? 'all' : undefined, step: def.low ? 'end' : false, sampling: count > 600 ? 'lttb' : undefined,
                showSymbol: count < 40, symbol: 'circle', symbolSize: 5, connectNulls: false,
                lineStyle: { width: view === 'stack' ? 1 : 2, color: l.color, type: view === 'stack' ? 'solid' : l.dash }, itemStyle: { color: l.color },
                areaStyle: view === 'stack' ? { color: HG.rgba(l.color, 0.55) } : view === 'sum' ? { color: HG.rgba(l.color, 0.16) } : undefined,
                emphasis: { focus: 'series' },
            })),
        });
        if (!charts.curves.stHeard) {
            charts.curves.stHeard = true;
            charts.curves.on('datazoom', () => {
                const z = charts.curves.getOption().dataZoom[0], k = state['c.axis'] === 'since' && state['c.view'] === 'lines' ? 1 / HOUR : 1000;
                const whole = z.start <= 0.01 && z.end >= 99.99;
                state['c.from'] = whole ? '' : String(Math.round(z.startValue / k));
                state['c.to'] = whole ? '' : String(Math.round(z.endValue / k));
                clearTimeout(charts.curves.stTimer);
                charts.curves.stTimer = setTimeout(writeAddress, 300);
            });
        }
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
        const def = FINAL[state['b.metric']], log = state['b.scale'] === 'log' && !def.low;
        const list = finalPlayers(state['b.metric']).slice(0, state['b.top'] === 'all' ? undefined : Number(state['b.top']));
        $('barTitle').textContent = def.name;
        $('barBox').style.height = `${Math.max(180, list.length * 27 + 50)}px`;
        const values = list.map(def.get), low = Math.min(...values.filter(v => v > 0));
        charts.bars = HG.draw('barChart', {
            grid: HG.grid({ left: 8, right: 96, top: 4 }),
            tooltip: HG.tooltip({ axisPointer: HG.barPointer, formatter: ps => HG.tipHtml(list[ps[0].dataIndex].name, [{ color: ps[0].color, name: def.name, value: show(def, def.get(list[ps[0].dataIndex])) }]) }),
            xAxis: HG.valueAxis(log ? { type: 'log', min: 10 ** Math.floor(Math.log10(low > 0 && Number.isFinite(low) ? low : 1)) / 10, axisLabel: { formatter: v => show(def, v), hideOverlap: true } } : { axisLabel: { formatter: v => show(def, v), hideOverlap: true } }),
            yAxis: HG.categoryAxis(list.map(p => p.name), { inverse: true, axisLabel: { color: C.text, width: 120, overflow: 'truncate', interval: 0 } }),
            series: [{
                type: 'bar', barMaxWidth: 16, data: values.map((v, i) => ({ value: log && !(v > 0) ? null : v, itemStyle: { color: barColor(list[i]) } })),
                label: { show: true, position: 'right', color: C.text, formatter: p => show(def, values[p.dataIndex]) },
            }],
        });

        const X = FINAL[state['s.x']], Y = FINAL[state['s.y']], S = FINAL[state['s.size']], logs = state['s.scale'] === 'log';
        const biggest = Math.max(...data.players.map(S.get), 1);
        const side = def2 => {
            const lows = data.players.map(def2.get).filter(v => v > 0), logged = logs && !def2.low && lows.length > 0;
            return HG.valueAxis({ name: def2.name, nameLocation: 'middle', nameTextStyle: { color: C.muted }, type: logged ? 'log' : 'value', inverse: !!def2.low,
                min: logged ? 10 ** Math.floor(Math.log10(Math.min(...lows))) : def2.low ? 1 : 0, axisLabel: { color: C.muted, hideOverlap: true, formatter: v => show(def2, v) } });
        };
        const spots = data.players.filter(p => [X, Y, S].every(m => m.get(p) != null) && (!logs || ((X.low || X.get(p) > 0) && (Y.low || Y.get(p) > 0))));
        charts.scatter = HG.draw('scatterChart', {
            grid: HG.grid({ left: 34, right: 24, top: 24, bottom: 30 }),
            tooltip: HG.tooltip({ trigger: 'item', formatter: p => { const who = spots[p.dataIndex]; return HG.tipHtml(`${number(who)} ${who.name}`, [...new Set([X, Y, S])].map(m => ({ color: p.color, name: m.name, value: show(m, m.get(who)), big: false }))); } }),
            xAxis: { ...side(X), nameGap: 30, splitLine: { show: false } }, yAxis: { ...side(Y), nameGap: 96 },
            series: [{
                type: 'scatter', data: spots.map(p => ({ value: [X.get(p), Y.get(p)], itemStyle: { color: HG.rgba(barColor(p), 0.75), borderColor: C.panel, borderWidth: 2 } })),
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
        charts.heat = HG.draw('heatChart', {
            grid: HG.grid({ top: 8, right: 8 }),
            tooltip: HG.tooltip({ trigger: 'item', formatter: p => HG.tipHtml(`${dayName(p.value[1])}, ${at(p.value[0])}`, [{ color: p.color, name, value: short(p.value[2]) }]) }),
            xAxis: HG.categoryAxis(Array.from({ length: 24 }, (_, h) => at(h))), yAxis: HG.categoryAxis(days.map((_, i) => dayName(i)), { inverse: true, axisLabel: { color: C.muted, interval: 0 } }),
            series: [{
                type: 'custom', data: cells,
                renderItem(params, api) {
                    const [x, y] = api.coord([api.value(0), api.value(1)]), [w, h] = api.size([1, 1]);
                    return { type: 'rect', shape: { x: x - w / 2 + 1, y: y - h / 2 + 1, width: Math.max(1, w - 2), height: Math.max(1, h - 2) }, style: { fill: HG.heatColor('hours', tone(api.value(2)), lo, hi) }, emphasis: { style: { stroke: C.strong, lineWidth: 1.5 } } };
                },
            }],
        });
        const mean = sums.map(([sum, n]) => (n ? sum / n : 0));
        charts.hours = HG.draw('hourChart', {
            grid: HG.grid(), xAxis: HG.categoryAxis(mean.map((_, h) => at(h))), yAxis: HG.valueAxis({ axisLabel: { formatter: v => short(v) } }),
            tooltip: HG.tooltip({ axisPointer: HG.barPointer, formatter: ps => HG.tipHtml(at(ps[0].dataIndex), [{ color: '#717cf8', name, value: short(mean[ps[0].dataIndex]) }]) }),
            series: [{ type: 'bar', name, data: mean, barMaxWidth: 26, itemStyle: { color: '#717cf8' } }],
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
            grid: HG.grid({ top: 8, bottom: zoom.bottom }), dataZoom: zoom.dataZoom,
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
            { key: 'share', name: T('Part de la production', 'Share of the production'), get: u => data.shares[u.key] || 0, show: percent },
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
        const rises = c => (c.low || c.text) !== !!back;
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
    const exact = (c, r) => { const v = c.get(r); return v === Infinity ? '' : c.key === 'joined' || (c.key[0] === 'g' && v > 1e9) ? new Date(v * 1000).toISOString() : c.key === 'first' ? c.show(v, r) : v; };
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
        tables: () => { renderColumns(); renderPlayers(); renderRace(); },
    };
    const PART = { c: () => renderCurves(), b: renderCompare, s: renderCompare, h: renderRhythm, u: renderUpgrades, t: renderPlayers, m: renderRace };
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
            if (b.dataset.set) set(b.dataset.set, b.dataset.value);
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
        const fill = (id, pairs) => { $(id).innerHTML = pairs.map(([value, text]) => `<option value="${value}">${HG.esc(text)}</option>`).join(''); };
        const people = data.players.map(p => [p.id, `${number(p)} ${p.name}`]), figures = Object.entries(FINAL).filter(([, def]) => !def.table).map(([key, def]) => [key, def.name]);
        fill('st-c-metric', Object.entries(CURVES).map(([key, def]) => [key, def.name]));
        ['st-b-metric', 'st-s-x', 'st-s-y', 'st-s-size'].forEach(id => fill(id, figures));
        fill('st-h-metric', Object.entries(HEATS));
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
