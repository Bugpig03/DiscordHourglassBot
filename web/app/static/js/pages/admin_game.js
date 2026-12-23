/* Admin console, "Christmas game" section: figures of every player from /admin/game, read again every minute while
   the section is open. Uses the helpers of admin.js (T, renderStats, tipAttr). */
(() => {
    const EVERY_MS = 60000;
    const RACERS = 6;
    // Checked for color blindness on the panel background, in this order
    const COLORS = ['#3987e5', '#d95926', '#199e70', '#c98500', '#d55181', '#008300'];
    const ACCENT = '#717cf8';
    const $ = id => document.getElementById(id);
    let game = null, timer = null, busy = false, drawn = false;
    let race = 'total', chosen = null;
    const sort = { key: 'rank', down: false };

    // Same units as the game: milliard, billion (10^12), billiard (10^15) in French
    const FR_UNITS = [[1e18, 'trillion', 'trillions'], [1e15, 'billiard', 'billiards'], [1e12, 'billion', 'billions'], [1e9, 'Md'], [1e6, 'M'], [1e3, 'k']];
    const compact = new Intl.NumberFormat(HG.locale, { notation: 'compact', maximumFractionDigits: 2 });
    const short = new Intl.NumberFormat(HG.locale, { maximumFractionDigits: 2 });
    function big(n) {
        if (n === null || n === undefined) return '—';
        if (HG.lang !== 'fr') return compact.format(n);
        for (const [unit, one, many] of FR_UNITS) if (n >= unit) return `${short.format(n / unit)} ${many && n / unit >= 2 ? many : one}`;
        return HG.fmt(n);
    }
    const perSecond = n => `${big(n)} /s`;
    function span(seconds) {
        const m = Math.round(seconds / 60);
        if (m >= 2880) return `${HG.fmt(Math.floor(m / 1440))} ${T('j', 'd')} ${Math.floor(m % 1440 / 60)} h`;
        return m >= 60 ? `${HG.fmt(Math.floor(m / 60))} h ${String(m % 60).padStart(2, '0')}` : `${m} min`;
    }
    const since = iso => (new Date(game.generated_at) - new Date(iso)) / 1000;
    const seenText = p => (p.online ? T('en jeu', 'playing') : T('il y a {t}', '{t} ago', { t: span(since(p.seen)) }));
    const moment = v => new Date(v).toLocaleString(HG.locale, { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

    // Curves over time, one per series: [{name, color, values}]
    function curves(id, series, text) {
        const at = game.timeline.at.map(t => +new Date(t));
        const several = series.length > 1;
        HG.draw(id, {
            grid: HG.grid({ top: several ? 36 : 14 }),
            legend: several ? HG.legend() : undefined,
            tooltip: HG.tooltip({ formatter: ps => HG.tipHtml(moment(ps[0].value[0]), HG.sortedRows(ps, text)) }),
            xAxis: HG.timeAxis({ splitNumber: $(id).clientWidth < 520 ? 3 : 6 }),
            yAxis: HG.valueAxis({ axisLabel: { formatter: big } }),
            series: series.map(s => ({
                type: 'line', name: s.name, data: s.values.map((v, i) => [at[i], v]), showSymbol: at.length < 2, symbolSize: 6,
                lineStyle: { width: 2, color: s.color }, itemStyle: { color: s.color },
                areaStyle: several ? undefined : { color: HG.areaFill(s.color, 0.22) },
                emphasis: { focus: several ? 'series' : 'none' },
            })),
        });
    }

    // Bars of what happened during each hour (the first moment has nothing before it to compare with)
    function hourBars(id, name, values) {
        const hours = game.timeline.at.slice(1), shown = values.slice(1);
        HG.draw(id, {
            grid: HG.grid({ top: 14 }),
            tooltip: HG.tooltip({ axisPointer: HG.barPointer, formatter: ps => HG.tipHtml(moment(hours[ps[0].dataIndex]), [{ color: ACCENT, name, value: HG.fmt(shown[ps[0].dataIndex]) }]) }),
            xAxis: HG.categoryAxis(hours.map(t => new Date(t).toLocaleString(HG.locale, { weekday: 'short', hour: '2-digit' }))),
            yAxis: HG.valueAxis({ minInterval: 1, axisLabel: { formatter: big } }),
            series: [{ type: 'bar', name, data: shown, barMaxWidth: 22, itemStyle: { color: ACCENT } }],
        });
    }

    function drawStats() {
        const sum = key => game.players.reduce((n, p) => n + p[key], 0);
        const g = game.goal, players = game.players, play = sum('play'), clicks = sum('clicks');
        const active = players.filter(p => p.online).length;
        const collected = players.reduce((n, p) => n + (p.day || 0), 0);
        renderStats($('gameStats'), [
            [T('Joueurs', 'Players'), HG.fmt(players.length), T('{n} vus sur 24 h', '{n} seen in 24 h', { n: HG.fmt(game.seen_day) }), '',
                T('Joueurs avec au moins un flocon.', 'Players with at least one snowflake.')],
            [T('En jeu maintenant', 'Playing now'), HG.fmt(active), players.filter(p => p.online).slice(0, 3).map(p => p.name).join(', ') + (active > 3 ? '…' : ''), active ? 'ok' : '',
                T('Joueurs dont la page du jeu est ouverte et affichée.', 'Players with the game page open and shown.')],
            [T('Flocons récoltés', 'Snowflakes collected'), big(g.total), players.some(p => p.day !== null) ? T('+{n} sur 24 h', '+{n} in 24 h', { n: big(collected) }) : ''],
            [T('Production', 'Production'), perSecond(g.rate), T('tous les joueurs ensemble', 'all the players together')],
            [T('Objectif commun', 'Shared goal'), `${HG.fmt(Math.min(100, g.total / g.goal * 100), 1)} %`,
                g.seconds === null ? T('sur {n}', 'of {n}', { n: big(g.goal) }) : T('sur {n}, dans {t}', 'of {n}, in {t}', { n: big(g.goal), t: span(g.seconds) }), '',
                T('Étape {n}. Le temps restant suppose une production qui ne bouge plus : en vrai, ce sera plus court.', 'Step {n}. The time left assumes the production stays as it is: it will really be shorter.', { n: g.step })],
            [T('Total à la fin', 'Total at the end'), big(g.at_end), T('sans aucun nouvel achat', 'without any new purchase'), '',
                T('Total de tous les joueurs à la fin de l’événement si la production ne bouge plus : un minimum.', 'Total of all the players at the end of the event if the production stays as it is: a minimum.')],
            [T('Clics à la main', 'Clicks by hand'), HG.fmt(clicks), T('{n} par joueur en moyenne', '{n} per player on average', { n: HG.fmt(clicks / Math.max(1, players.length)) })],
            [T('Temps de jeu', 'Play time'), span(play), T('{t} par joueur en moyenne', '{t} per player on average', { t: span(play / Math.max(1, players.length)) }), '',
                T('Temps passé avec la page du jeu affichée, compté depuis le 21 décembre au matin.', 'Time spent with the game page shown, counted since the morning of December 21.')],
            [T('Messages du chat', 'Chat messages'), HG.fmt(game.messages), T('{n} sur 24 h', '{n} in 24 h', { n: HG.fmt(game.messages_day) })],
        ]);
    }

    const COLUMNS = [
        ['rank', '#', p => p.rank],
        ['name', T('Joueur', 'Player'), p => `<button type="button" class="adm-user">${p.avatar ? `<img src="${HG.esc(p.avatar)}" alt="">` : ''}${p.online ? `<i class="adm-live" title="${T('en jeu', 'playing')}"></i>` : ''}<span class="adm-cut">${HG.esc(p.name)}</span></button>`],
        ['total', T('Total', 'Total'), p => big(p.total)],
        ['rate', T('Production', 'Production'), p => perSecond(p.rate)],
        ['hour', T('Gain 1 h', 'Gain 1 h'), p => big(p.hour)],
        ['day', T('Gain 24 h', 'Gain 24 h'), p => big(p.day)],
        ['flakes', T('En réserve', 'Unspent'), p => big(p.flakes)],
        ['clicks', T('Clics', 'Clicks'), p => HG.fmt(p.clicks)],
        ['play', T('Temps de jeu', 'Play time'), p => span(p.play)],
        ['messages', T('Messages', 'Messages'), p => HG.fmt(p.messages)],
        ['seen', T('Vu', 'Seen'), seenText],
    ];

    function drawPlayers() {
        const head = COLUMNS.map(([key, label]) => `<th scope="col"${key === 'name' ? ' class="is-name"' : ''}${sort.key === key ? ` aria-sort="${sort.down ? 'descending' : 'ascending'}"` : ''}><button type="button" data-sort="${key}">${label}</button></th>`);
        $('gamePlayers').tHead.innerHTML = `<tr>${head.join('')}</tr>`;
        const value = p => (p[sort.key] === null ? -1 : p[sort.key]);
        const rows = [...game.players].sort((a, b) => {
            const x = value(a), y = value(b);
            const order = typeof x === 'string' ? x.localeCompare(y, HG.locale) : x - y;
            return (sort.down ? -order : order) || a.rank - b.rank;
        });
        $('gamePlayers').tBodies[0].innerHTML = rows.map(p => `<tr data-player="${HG.esc(p.id)}"${p.id === chosen ? ' class="is-on"' : ''}>${
            COLUMNS.map(([key, , cell]) => `<td${key === 'name' ? ' class="is-name"' : ''}>${cell(p)}</td>`).join('')}</tr>`).join('')
            || `<tr><td class="is-name" colspan="${COLUMNS.length}">${T('Pas encore de joueur', 'No player yet')}</td></tr>`;
    }

    function drawPlayer() {
        const p = game.players.find(x => x.id === chosen);
        $('gamePlayer').hidden = !p;
        if (!p) return;
        $('gamePlayerName').innerHTML = p.url ? `<a class="adm-link" href="${HG.esc(p.url)}">${HG.esc(p.name)}</a>` : HG.esc(p.name);
        $('gamePlayerDesc').textContent = T('{r}e au classement, joue depuis le {d}', 'Rank {r}, playing since {d}', { r: p.rank, d: moment(p.joined) }).replace(/^1e /, '1er ');
        const first = game.players[0];
        renderStats($('gamePlayerStats'), [
            [T('Total', 'Total'), big(p.total), p === first ? T('en tête', 'in the lead') : T('{n} % du premier', '{n}% of the leader', { n: HG.fmt(p.total / first.total * 100) })],
            [T('Production', 'Production'), perSecond(p.rate), p.hour === null ? '' : T('+{n} en 1 h', '+{n} in 1 h', { n: big(p.hour) })],
            [T('En réserve', 'Unspent'), big(p.flakes), T('{n} % du total', '{n}% of the total', { n: HG.fmt(p.flakes / Math.max(1, p.total) * 100) })],
            [T('Clics à la main', 'Clicks by hand'), HG.fmt(p.clicks), p.play >= 60 ? T('{n} par minute de jeu', '{n} per minute played', { n: HG.fmt(p.clicks / (p.play / 60)) }) : ''],
            [T('Temps de jeu', 'Play time'), span(p.play), seenText(p)],
        ]);
        curves('gamePlayerChart', [{ name: p.name, color: ACCENT, values: p.series.rate }], perSecond);
        const chip = (name, level, max) => `<li${level >= max ? ' class="is-max"' : ''}>${HG.esc(name)}${max > 1 ? ` <b>${level}</b> / ${max}` : ''}</li>`;
        $('gamePlayerLevels').innerHTML = game.upgrades.filter(u => p.levels[u.key]).map(u => chip(u.name, p.levels[u.key], u.max)).join('') || `<li>${T('Aucune', 'None')}</li>`;
        $('gamePlayerDuos').innerHTML = game.duos.filter(d => p.duos.includes(d.key)).map(d => chip(d.name, 1, 1)).join('') || `<li>${T('Aucun', 'None')}</li>`;
    }

    function drawRace() {
        // The color stays with the player when two of them swap places
        const top = game.players.slice(0, RACERS);
        const color = new Map([...top].sort((a, b) => a.id.localeCompare(b.id)).map((p, i) => [p.id, COLORS[i]]));
        curves('gameRaceChart', top.map(p => ({ name: p.name, color: color.get(p.id), values: p.series[race] })), race === 'rate' ? perSecond : big);
    }

    function drawUpgrades() {
        const labels = [T('Amélioration', 'Upgrade'), T('Joueurs', 'Players'), T('Niveau moyen', 'Average level'), T('Meilleur', 'Best'), T('Au maximum', 'Maxed')];
        $('gameUpgrades').tHead.innerHTML = `<tr>${labels.map((l, i) => `<th scope="col"${i ? '' : ' class="is-name"'}><span>${l}</span></th>`).join('')}</tr>`;
        $('gameUpgrades').tBodies[0].innerHTML = game.upgrades.map(u => `<tr><td class="is-name">${HG.esc(u.name)}</td>
            <td>${HG.fmt(u.owners)} / ${HG.fmt(game.players.length)}</td>
            <td>${u.owners && u.max > 1 ? HG.fmt(u.average, 1) : '—'}</td><td>${u.owners && u.max > 1 ? `${u.best} / ${u.max}` : '—'}</td><td>${u.max > 1 ? HG.fmt(u.maxed) : '—'}</td></tr>`).join('');
        const all = Math.max(1, game.players.length);
        $('gameDuos').innerHTML = game.duos.map((d, i) => `<li class="an-rank-item"${tipAttr(d.players.join(', '))}><span class="an-rank-pos">${i + 1}</span>
            <span class="an-rank-name">${HG.esc(d.name)}</span><span class="an-rank-bar"><i style="width:${d.count / all * 100}%"></i></span>
            <span class="an-rank-value">${HG.fmt(d.count)}</span></li>`).join('');
    }

    function draw() {
        const state = { open: T('Événement en cours', 'Event running'), closed: T('Événement terminé', 'Event over') }[game.status] || T('Événement pas encore commencé', 'Event not started yet');
        $('gameMeta').textContent = `${state} · ${T('fin le {d}', 'ends {d}', { d: moment(game.end) })} · ${T('chiffres de {h}, relus toutes les minutes', 'figures of {h}, read again every minute',
            { h: new Date(game.generated_at).toLocaleTimeString(HG.locale, { hour: '2-digit', minute: '2-digit' }) })}`;
        if (!chosen && game.players.length) chosen = game.players[0].id;
        drawStats();
        curves('gameTotalChart', [{ name: T('Flocons récoltés', 'Snowflakes collected'), color: ACCENT, values: game.timeline.total }], big);
        curves('gameRateChart', [{ name: T('Production', 'Production'), color: ACCENT, values: game.timeline.rate }], perSecond);
        hourBars('gameClicksChart', T('clics', 'clicks'), game.timeline.clicks);
        hourBars('gamePlayersChart', T('joueurs', 'players'), game.timeline.clickers);
        drawRace();
        drawPlayers();
        drawPlayer();
        drawUpgrades();
        drawn = true;
    }

    function load() {
        if (busy) return Promise.resolve();
        busy = true;
        return fetch('/admin/game', { credentials: 'same-origin' })
            .then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
            .then(json => { game = json; draw(); })
            .catch(err => {
                console.error('Game figures failed:', err);
                $('gameMeta').textContent = drawn ? T('Mise à jour impossible, chiffres précédents affichés', 'Update failed, previous figures shown') : T('Erreur de chargement', 'Loading error');
            })
            .finally(() => { busy = false; });
    }

    // Section opened or left: the figures are only read while it is on screen
    function show(on) {
        clearInterval(timer);
        timer = on ? setInterval(() => { if (!document.hidden) load(); }, EVERY_MS) : null;
        if (on) load();
    }

    document.addEventListener('DOMContentLoaded', () => {
        $('gamePlayers').addEventListener('click', e => {
            const by = e.target.closest('[data-sort]'), row = e.target.closest('[data-player]');
            if (by) {
                const key = by.dataset.sort;
                // Figures: the biggest first; place and name: from the start
                sort.down = sort.key === key ? !sort.down : !['rank', 'name'].includes(key);
                sort.key = key;
                drawPlayers();
                $('gamePlayers').querySelector(`[data-sort="${key}"]`).focus();
            } else if (row) {
                chosen = row.dataset.player;
                drawPlayers();
                drawPlayer();
                $('gamePlayer').scrollIntoView({ behavior: 'smooth', block: 'start' });
            }
        });
        document.querySelectorAll('#gameRace button').forEach(btn => btn.addEventListener('click', () => {
            race = btn.dataset.race;
            document.querySelectorAll('#gameRace button').forEach(b => { b.classList.toggle('active', b === btn); b.setAttribute('aria-pressed', String(b === btn)); });
            if (game) drawRace();
        }));
    });

    window.HGGame = { show, load };
})();
