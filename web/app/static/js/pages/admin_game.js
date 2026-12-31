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
    const sort = { key: 'rank', down: false }, gameSort = { honey: { key: 'games', down: true }, sled: { key: 'games', down: true } };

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
    // Time an upgrade takes to pay for itself (null: it never does)
    const payText = s => (s === null ? '—' : s < 60 ? '< 1 min' : span(s));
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

    // Phone or computer, and potato mode, among the players seen since it is measured
    const percent = (n, all) => (all ? `${HG.fmt(n / all * 100)} %` : '—');
    function setupStats(players) {
        const known = players.filter(p => p.device), phones = known.filter(p => p.device === 'mobile');
        const told = players.filter(p => p.potato !== null), potato = told.filter(p => p.potato);
        const phoneTime = known.reduce((n, p) => n + p.on_mobile, 0), time = phoneTime + known.reduce((n, p) => n + p.on_pc, 0);
        const waiting = T('en attente des premières mesures', 'waiting for the first figures');
        return [
            [T('Sur mobile', 'On mobile'), percent(phones.length, known.length), known.length ? T('{n} sur PC (joueurs mesurés : {m})', '{n} on PC (players measured: {m})', { n: percent(known.length - phones.length, known.length), m: HG.fmt(known.length) }) : waiting, '',
                T('Chaque joueur compte une fois, pour l’appareil où il joue le plus. En temps de jeu, le mobile fait {n}. Mesuré depuis le 24 décembre.', 'Each player counts once, for the device they play on the most. In play time, mobile is {n}. Measured since December 24.', { n: percent(phoneTime, time) })],
            [T('Mode patate', 'Potato mode'), percent(potato.length, told.length), told.length ? T('{n} sur {m}, dont {k} sur mobile', '{n} of {m}, {k} on mobile', { n: HG.fmt(potato.length), m: HG.fmt(told.length), k: HG.fmt(potato.filter(p => p.device === 'mobile').length) }) : waiting, '',
                T('Joueurs qui l’avaient activé à leur dernière visite. Mesuré depuis le 24 décembre.', 'Players who had it on at their last visit. Measured since December 24.')],
        ];
    }
    const deviceText = p => (!p.device ? '—' : p.on_mobile && p.on_pc ? T('Mobile et PC', 'Mobile and PC') : p.device === 'mobile' ? T('Mobile', 'Mobile') : 'PC');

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
            ...setupStats(players),
            [T('Messages du chat', 'Chat messages'), HG.fmt(game.messages), T('{n} sur 24 h', '{n} in 24 h', { n: HG.fmt(game.messages_day) })],
        ]);
    }

    const COLUMNS = [
        ['rank', '#', p => (p.owner ? '–' : p.rank)],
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

    // ---- The small games (honey rush, New Year sled): one line per player who played it ----
    const agoText = iso => T('il y a {t}', '{t} ago', { t: span(since(iso)) });
    const SMALL_GAMES = {
        honey: { table: 'gameHoney', can: p => p.levels.bear, among: n => T('sur {n} qui ont l’ours', 'of {n} who have the bear', { n }),
            note: T('Comptées une par une depuis la version 3.84.0. Avant, chaque joueur compte pour une seule partie, avec son record.', 'Counted one by one since version 3.84.0. Before it, each player counts for a single game, with their best score.') },
        sled: { table: 'gameSled', can: () => true, among: n => T('sur {n}', 'of {n}', { n }), note: '' },
    };
    const gameColumns = kind => [
        ['name', T('Joueur', 'Player'), p => COLUMNS[1][2](p)],
        ['games', T('Parties', 'Games'), p => HG.fmt(p[kind].games)],
        ['day', T('Sur 24 h', 'In 24 h'), p => HG.fmt(p[kind].day)],
        ['best', T('Record', 'Best'), p => HG.fmt(p[kind].best)],
        ['average', T('Score moyen', 'Average score'), p => (p[kind].average === null ? '—' : HG.fmt(p[kind].average))],
        ['full', T('Bonus max', 'Best bonus'), p => HG.fmt(p[kind].full)],
        ['stopped', T('Arrêtées', 'Stopped'), p => HG.fmt(p[kind].stopped)],
        ['free', T('Pour le record', 'For the record'), p => HG.fmt(p[kind].free)],
        ['last', T('Dernière partie', 'Last game'), p => `<span title="${HG.esc(moment(p[kind].last))}">${agoText(p[kind].last)}</span>`],
    ];
    function drawSmallGame(kind) {
        const { table, can, among, note } = SMALL_GAMES[kind], columns = gameColumns(kind), by = gameSort[kind];
        const played = game.players.filter(p => p[kind]), sum = key => played.reduce((n, p) => n + p[kind][key], 0);
        const games = sum('games'), whole = games - sum('stopped');
        const top = [...played].sort((a, b) => b[kind].best - a[kind].best)[0], share = n => T('{n} % des parties finies', '{n}% of the finished games', { n: HG.fmt(whole ? n / whole * 100 : 0) });
        renderStats($(table + 'Stats'), [
            [T('Parties', 'Games'), HG.fmt(games), T('{n} sur 24 h', '{n} in 24 h', { n: HG.fmt(sum('day')) }), '', note],
            [T('Joueurs', 'Players'), HG.fmt(played.length), among(HG.fmt(game.players.filter(can).length))],
            [T('Record', 'Best'), top ? HG.fmt(top[kind].best) : '—', top ? top.name : ''],
            [T('Score moyen', 'Average score'), whole ? HG.fmt(played.reduce((n, p) => n + (p[kind].average || 0) * (p[kind].games - p[kind].stopped), 0) / whole) : '—', T('parties finies seulement', 'finished games only')],
            [T('Bonus max', 'Best bonus'), HG.fmt(sum('full')), share(sum('full'))],
        ]);
        $(table).tHead.innerHTML = `<tr>${columns.map(([key, label]) => `<th scope="col"${key === 'name' ? ' class="is-name"' : ''}${by.key === key ? ` aria-sort="${by.down ? 'descending' : 'ascending'}"` : ''}><button type="button" data-sort="${key}">${label}</button></th>`).join('')}</tr>`;
        const value = p => (by.key === 'name' ? p.name : p[kind][by.key] === null ? -1 : p[kind][by.key]);
        const rows = played.sort((a, b) => {
            const x = value(a), y = value(b), order = typeof x === 'string' ? x.localeCompare(y, HG.locale) : x - y;
            return (by.down ? -order : order) || b[kind].best - a[kind].best;
        });
        $(table).tBodies[0].innerHTML = rows.map(p => `<tr data-player="${HG.esc(p.id)}">${columns.map(([key, , cell]) => `<td${key === 'name' ? ' class="is-name"' : ''}>${cell(p)}</td>`).join('')}</tr>`).join('')
            || `<tr><td class="is-name" colspan="${columns.length}">${T('Pas encore de partie', 'No game yet')}</td></tr>`;
    }

    function drawPlayer() {
        const p = game.players.find(x => x.id === chosen);
        $('gamePlayer').hidden = !p;
        if (!p) return;
        const pick = $('gamePlayerPick');
        // Left alone while it is open: a new list would close it
        if (document.activeElement !== pick || pick.value !== p.id) {
            pick.innerHTML = game.players.map(x => `<option value="${HG.esc(x.id)}">${x.owner ? '–' : x.rank + '.'} ${HG.esc(x.name)}</option>`).join('');
            pick.value = p.id;
        }
        $('gamePlayerPrev').disabled = p === game.players[0];
        $('gamePlayerNext').disabled = p === game.players[game.players.length - 1];
        $('gamePlayerName').innerHTML = p.url ? `<a class="adm-link" href="${HG.esc(p.url)}">${HG.esc(p.name)}</a>` : HG.esc(p.name);
        $('gamePlayerDesc').textContent = p.owner ? T('Hors classement, joue depuis le {d}', 'Not ranked, playing since {d}', { d: moment(p.joined) }) : T('{r}e au classement, joue depuis le {d}', 'Rank {r}, playing since {d}', { r: p.rank, d: moment(p.joined) }).replace(/^1e /, '1er ');
        const first = game.players[0];
        renderStats($('gamePlayerStats'), [
            [T('Total', 'Total'), big(p.total), p === first ? T('en tête', 'in the lead') : T('{n} % du premier', '{n}% of the leader', { n: HG.fmt(p.total / first.total * 100) })],
            [T('Production', 'Production'), perSecond(p.rate), p.hour === null ? '' : T('+{n} en 1 h', '+{n} in 1 h', { n: big(p.hour) })],
            [T('Par clic', 'Per click'), big(p.per_click), T('sans bonus temporaire', 'without a temporary bonus')],
            [T('En réserve', 'Unspent'), big(p.flakes), T('{n} % du total', '{n}% of the total', { n: HG.fmt(p.flakes / Math.max(1, p.total) * 100) })],
            [T('Clics à la main', 'Clicks by hand'), HG.fmt(p.clicks), p.play >= 60 ? T('{n} par minute de jeu', '{n} per minute played', { n: HG.fmt(p.clicks / (p.play / 60)) }) : ''],
            [T('Temps de jeu', 'Play time'), span(p.play), seenText(p)],
            [T('Gain sur 24 h', 'Gain in 24 h'), big(p.day), ''],
            [T('Messages du chat', 'Chat messages'), HG.fmt(p.messages), ''],
            [T('Appareil', 'Device'), deviceText(p), p.potato === null ? '' : p.potato ? T('mode patate activé', 'potato mode on') : T('mode patate coupé', 'potato mode off')],
            ...[['honey', T('Ruée vers le miel', 'Honey rush')], ['sled', T('Luge du Nouvel An', 'New Year sled')]].map(([kind, label]) =>
                [label, p[kind] ? HG.fmt(p[kind].games) : '—', p[kind] ? T('record {n}, {t}', 'best {n}, {t}', { n: HG.fmt(p[kind].best), t: agoText(p[kind].last) }) : T('jamais joué', 'never played')]),
        ]);
        curves('gamePlayerChart', [{ name: p.name, color: ACCENT, values: p.series.rate }], perSecond);
        const labels = [T('Amélioration', 'Upgrade'), T('Niveau', 'Level'), T('Dépensé', 'Spent'), T('Part', 'Share'), T('Prochain niveau', 'Next level'), T('Rentabilisé en', 'Pays for itself in')];
        $('gamePlayerLevels').tHead.innerHTML = `<tr>${labels.map((l, i) => `<th scope="col"${i ? '' : ' class="is-name"'}><span>${l}</span></th>`).join('')}</tr>`;
        const mine = new Map(p.items.map(i => [i.key, i]));
        $('gamePlayerLevels').tBodies[0].innerHTML = game.upgrades.map(u => {
            const i = mine.get(u.key);
            const name = `<td class="is-name"><button type="button" class="adm-user" data-item="${u.key}"><span class="adm-cut">${HG.esc(u.name)}</span></button></td>`;
            if (!i) return `<tr class="is-off">${name}<td>—</td><td>—</td><td>—</td><td>—</td><td>—</td></tr>`;
            const top = i.next === null;
            return `<tr>${name}<td>${u.max > 1 ? `${i.level} / ${u.max}` : T('acheté', 'bought')}</td><td>${big(i.spent)}</td>
                <td>${i.share <= 0 ? '—' : i.share < 0.001 ? `< ${HG.fmt(0.1, 1)} %` : `${HG.fmt(i.share * 100, 1)} %`}</td><td>${top ? (u.max > 1 ? T('au maximum', 'maxed') : '—') : big(i.next)}</td><td>${top ? '—' : payText(i.payback)}</td></tr>`;
        }).join('');
        $('gamePlayerDuos').innerHTML = game.duos.filter(d => p.duos.includes(d.key)).map(d => `<li class="is-max">${HG.esc(d.name)}</li>`).join('') || `<li>${T('Aucun', 'None')}</li>`;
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
        Object.keys(SMALL_GAMES).forEach(drawSmallGame);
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

    function choose(id, scroll) {
        chosen = id;
        if (!game) return;
        drawPlayers();
        drawPlayer();
        if (scroll) $('gamePlayer').scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
    function step(by) {
        const next = game.players[game.players.findIndex(p => p.id === chosen) + by];
        if (next) choose(next.id);
    }

    document.addEventListener('DOMContentLoaded', () => {
        $('gamePlayerPick').addEventListener('change', e => choose(e.target.value));
        $('gamePlayerPrev').addEventListener('click', () => step(-1));
        $('gamePlayerNext').addEventListener('click', () => step(1));
        $('gamePlayerLevels').addEventListener('click', e => {
            const item = e.target.closest('[data-item]');
            if (item) window.HGWiki.open(item.dataset.item, chosen);
        });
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
                choose(row.dataset.player, true);
            }
        });
        Object.entries(SMALL_GAMES).forEach(([kind, { table }]) => $(table).addEventListener('click', e => {
            const by = e.target.closest('[data-sort]'), row = e.target.closest('[data-player]');
            if (by) {
                const key = by.dataset.sort, now = gameSort[kind];
                now.down = now.key === key ? !now.down : key !== 'name';
                now.key = key;
                drawSmallGame(kind);
                $(table).querySelector(`[data-sort="${key}"]`).focus();
            } else if (row) {
                choose(row.dataset.player, true);
            }
        }));
        document.querySelectorAll('#gameRace button').forEach(btn => btn.addEventListener('click', () => {
            race = btn.dataset.race;
            document.querySelectorAll('#gameRace button').forEach(b => { b.classList.toggle('active', b === btn); b.setAttribute('aria-pressed', String(b === btn)); });
            if (game) drawRace();
        }));
    });

    // A player's details, asked by the wiki: shown at once, then again with fresh figures
    function open(id) {
        choose(id);
        switchGraphTab('tab-game');
        $('gamePlayer').scrollIntoView({ block: 'start' });
    }

    window.HGGame = { show, load, open, big, payText };
})();
