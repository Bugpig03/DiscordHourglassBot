/* Admin console, "Automation" section: who may play the Christmas game with a tool, and where the snowflakes of each
   player come from (/admin/game/automation), read again every minute while it is open. Uses admin.js and admin_game.js. */
(() => {
    const { big } = window.HGGame;
    const $ = id => document.getElementById(id);
    const LEVELS = {
        script: [T('Script détecté', 'Script detected'), 'ko'], doubt: [T('Soupçon', 'Suspicion'), 'warn'], look: [T('À regarder', 'Worth a look'), ''],
        fine: [T('Rien à signaler', 'Nothing to report'), 'ok'], wait: [T('Pas assez de mesures', 'Not enough figures'), ''],
    };
    const ORDER = ['script', 'doubt', 'look', 'wait', 'fine'];
    // Checked for color blindness on the panel background, in this order
    const SOURCES = [
        ['alone', T('Production du village', 'Production of the village'), '#3987e5'], ['bear', T('Ours', 'Bear'), '#d95926'],
        ['clicks', T('Clics à la main', 'Clicks by hand'), '#199e70'], ['golden', T('Flocons dorés', 'Golden snowflakes'), '#c98500'],
        ['gifts', T('Cadeaux', 'Gifts'), '#d55181'], ['bonus', T('Autres bonus', 'Other bonuses'), '#008300'],
    ];
    const HOW = { hand: T('à la main', 'by hand'), key: T('au clavier', 'with the keyboard'), script: T('par un script', 'by a script'), bare: T('sans la page', 'without the page') };
    let data = null, timer = null, busy = false, chosen = null;

    const span = s => { const m = Math.round(s / 60); return m >= 60 ? `${HG.fmt(Math.floor(m / 60))} h ${String(m % 60).padStart(2, '0')}` : `${m} min`; };
    const seconds = ms => (ms === null ? '—' : `${HG.fmt(ms / 1000, 1)} s`);
    const percent = (n, all, digits = 0) => (all ? `${HG.fmt(n / all * 100, digits)} %` : '—');
    const moment = v => new Date(v).toLocaleString(HG.locale, { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
    const LEVEL_NAMES = [null, T('Petit lutin farceur', 'Little prankster elf'), T('Lutin tricheur', 'Cheating elf'), T('Lutin mécanique', 'Mechanical elf')];
    const STATES = { old: T('Lettre pas encore envoyée', 'Letter not sent yet'), naughty: T('Méchant lutin', 'Naughty elf'), signed: T('Pacte signé', 'Pact signed'), forgiven: T('Pardonné', 'Forgiven'), broken: T('Pacte rompu', 'Pact broken') };
    const markOf = p => data.elves.marks[p.id];
    const elfPill = p => (markOf(p) ? `<span class="adm-pill ${['signed', 'forgiven'].includes(markOf(p).state) ? 'ok' : 'warn'} adm-elf">${STATES[markOf(p).state]}</span>` : '');
    // The level the figures suggest: the admin decides
    const advised = p => { const n = p.scripted; return n >= 300 ? 3 : n >= 100 ? 2 : n >= 3 ? 1 : 0; };
    const pill = level => `<span class="adm-pill ${LEVELS[level][1]}">${LEVELS[level][0]}</span>`;
    const face = p => `<button type="button" class="adm-user">${p.avatar ? `<img src="${HG.esc(p.avatar)}" alt="">` : ''}<span class="adm-cut">${HG.esc(p.name)}</span></button>`;
    const caught = s => (s.shown ? `${HG.fmt(s.caught)} / ${HG.fmt(s.shown)}` : '—');

    function drawStats() {
        const count = level => data.players.filter(p => p.level === level).length;
        renderStats($('watchStats'), [
            [LEVELS.script[0], HG.fmt(count('script')), T('la page a vu un script ramasser ou acheter', 'the page saw a script catch or buy'), count('script') ? 'ko' : ''],
            [LEVELS.doubt[0], HG.fmt(count('doubt')), T('presque impossible à la main, mais pas une preuve', 'hardly possible by hand, but not a proof'), count('doubt') ? 'warn' : ''],
            [LEVELS.look[0], HG.fmt(count('look')), T('un signe rare, sans plus', 'a rare sign, nothing more')],
            [LEVELS.fine[0], HG.fmt(count('fine')), T('assez de mesures, rien de suspect', 'enough figures, nothing suspicious')],
            [LEVELS.wait[0], HG.fmt(count('wait')), T('moins de {n} flocons dorés et peu d’achats', 'under {n} golden snowflakes and few purchases', { n: data.enough })],
        ]);
    }

    function grid(id, labels, rows) {
        $(id).tHead.innerHTML = `<tr>${labels.map((l, i) => `<th scope="col"${i ? '' : ' class="is-name"'}><span>${l}</span></th>`).join('')}</tr>`;
        $(id).tBodies[0].innerHTML = rows.map(([p, cells]) => `<tr data-player="${HG.esc(p.id)}"${p.id === chosen ? ' class="is-on"' : ''}><td class="is-name">${face(p)}</td>${cells.map(c => `<td>${c}</td>`).join('')}</tr>`).join('')
            || `<tr><td class="is-name" colspan="${labels.length}">${T('Pas encore de joueur', 'No player yet')}</td></tr>`;
    }

    const bar = p => `<span class="adm-mix">${SOURCES.map(([key, name, color]) => (p.made_total && p.made[key] / p.made_total >= 0.002
        ? `<i style="width:${p.made[key] / p.made_total * 100}%;background:${color}" title="${HG.esc(`${name} : ${percent(p.made[key], p.made_total, 1)}`)}"></i>` : '')).join('')}</span>`;

    function drawPlayers() {
        const rows = [...data.players].sort((a, b) => ORDER.indexOf(a.level) - ORDER.indexOf(b.level) || a.rank - b.rank);
        grid('watchPlayers', [T('Joueur', 'Player'), T('Avis', 'Verdict'), T('Signe principal', 'Main sign'), T('Flocons dorés', 'Golden snowflakes'), T('Réaction', 'Reaction'), T('Cadeaux', 'Gifts'), T('Réaction achats', 'Buying reaction'), T('Achats sans pause', 'Buying without a pause')],
            rows.map(p => [p, [elfPill(p) + pill(p.level),
                p.signs.length ? `<span class="adm-why" title="${HG.esc(p.signs.map(s => s.text).join('\n'))}">${p.signs.length > 1 ? `<b>${p.signs.length} ·</b> ` : ''}${HG.esc(p.signs[0].text)}</span>` : '—',
                caught(p.golden), seconds(p.golden.median), caught(p.gift),
                seconds(p.buy.median), p.buying ? span(p.buying.seconds) : '—']]));
        $('watchLegend').innerHTML = SOURCES.map(([, name, color]) => `<li><i style="background:${color}"></i>${name}</li>`).join('');
        grid('watchSources', [T('Joueur', 'Player'), T('Répartition', 'Split'), T('Récolté', 'Collected'), ...SOURCES.map(s => s[1])],
            data.players.filter(p => p.made_total).map(p => [p, [bar(p), big(p.made_total), ...SOURCES.map(([key]) => percent(p.made[key], p.made_total, 1))]]));
    }

    // Before and after the letter from Santa
    const phase = (p, key) => p.phases.find(x => x.key === key);
    const perHour = (n, f) => (f.play >= 60 ? HG.fmt(n / f.play * 3600, 1) : '—');
    const byScript = f => (f.caught + f.buys ? `${percent(f.scripted + f.scripted_buys, f.caught + f.buys)}` : '—');
    const PHASES = { before: T('Avant la lettre', 'Before the letter'), letter: T('Depuis la lettre', 'Since the letter'), pact: T('Dont depuis le pacte', 'Of which since the pact') };
    const COMPARED = [
        [T('Durée', 'Length'), f => span(f.seconds)], [T('Temps de jeu', 'Play time'), f => span(f.play)],
        [T('Part faite par un script', 'Share made by a script'), byScript],
        [T('Prises par un script', 'Catches by a script'), f => `${HG.fmt(f.scripted)} / ${HG.fmt(f.caught)}`],
        [T('Achats par un script', 'Purchases by a script'), f => `${HG.fmt(f.scripted_buys)} / ${HG.fmt(f.buys)}`],
        [T('Flocons dorés et cadeaux pris', 'Golden snowflakes and gifts caught'), f => percent(f.caught, f.shown)], [T('Réaction', 'Reaction'), f => seconds(f.median)],
        [T('Prises par heure de jeu', 'Catches per hour played'), f => perHour(f.caught, f)], [T('Achats par heure de jeu', 'Purchases per hour played'), f => perHour(f.buys, f)],
        [T('Clics par heure de jeu', 'Clicks per hour played'), f => perHour(f.clicks, f)],
        [T('Production, à la fin', 'Production, at the end'), f => `${big(f.rate)} /s`], [T('Total, à la fin', 'Total, at the end'), f => big(f.total)],
        [T('Place, à la fin', 'Place, at the end'), f => (f.place ? HG.fmt(f.place) : T('à part', 'apart'))],
    ];
    function drawPhases(p) {
        $('watchPhasesBox').hidden = !markOf(p) || !p.phases.length;
        $('watchPhases').tHead.innerHTML = `<tr><th scope="col" class="is-name"><span>${T('Mesure', 'Measure')}</span></th>${p.phases.map(f => `<th scope="col" title="${HG.esc(`${moment(f.from)} → ${moment(f.to)}`)}"><span>${PHASES[f.key]}</span></th>`).join('')}</tr>`;
        $('watchPhases').tBodies[0].innerHTML = COMPARED.map(([name, get]) => `<tr><td class="is-name">${name}</td>${p.phases.map(f => `<td>${get(f)}</td>`).join('')}</tr>`).join('');
    }
    function drawImpact() {
        const rows = data.players.filter(p => markOf(p) && markOf(p).state !== 'old' && phase(p, 'before'));
        $('watchLetters').hidden = !rows.length;
        const change = (p, get) => `${get(phase(p, 'before'))} → ${phase(p, 'letter') ? get(phase(p, 'letter')) : '…'}`;
        grid('watchImpact', [T('Joueur', 'Player'), T('Lettre', 'Letter'), T('Par un script', 'By a script'), T('Réaction', 'Reaction'), T('Prises par heure de jeu', 'Catches per hour played'), T('Production', 'Production'), T('Place', 'Place')],
            rows.map(p => [p, [markOf(p).read ? moment(markOf(p).read) : T('Pas encore lue, village figé', 'Not read yet, village still'), change(p, byScript), change(p, f => seconds(f.median)), change(p, f => perHour(f.caught, f)),
                change(p, f => `${big(f.rate)} /s`), change(p, f => (f.place ? HG.fmt(f.place) : T('à part', 'apart')))]]));
    }

    // What the pact costs each marked player, beside what the script brought them; the production cut is set here
    function drawCost() {
        if ($('watchCost').contains(document.activeElement) && document.activeElement.matches('input')) return;  // being typed
        const rows = data.players.filter(p => markOf(p) && markOf(p).level && !['old', 'forgiven'].includes(markOf(p).state));
        $('watchCostBox').hidden = !rows.length;
        const place = f => (f && f.place ? HG.fmt(f.place) : T('à part', 'apart'));
        grid('watchCost', [T('Joueur', 'Player'), T('État', 'State'), T('Malus de production', 'Production cut'), T('Rapporté par le script', 'Brought by the script'), T('Pris par le Père Noël', 'Taken by Santa'), T('Pris / rapporté', 'Taken / brought'), T('Place avant → maintenant', 'Place before → now'), T('Le malus lui coûte', 'The cut costs them')],
            rows.map(p => {
                const m = markOf(p), before = phase(p, 'before'), now = phase(p, 'pact') || phase(p, 'letter');
                const signed = m.state === 'signed', cost = signed ? p.rate * m.malus / (100 - m.malus) * 3600 : 0;
                return [p, [elfPill(p), `<span class="adm-malus">−<input type="number" min="0" max="95" step="1" value="${m.malus}" data-was="${m.malus}" aria-label="${HG.esc(T('Malus de production de {name}, en %', 'Production cut of {name}, in %', { name: p.name }))}"${data.elves.over ? ' disabled' : ''}> %<button type="button" class="adm-btn"${data.elves.over ? ' disabled' : ''}>${T('Appliquer', 'Apply')}</button></span>`,
                    p.script_gain ? `≈ ${big(p.script_gain)}` : before && before.scripted_buys ? T('{n} achats seulement', '{n} purchases only', { n: HG.fmt(before.scripted_buys) }) : '—', m.signed ? `${big(m.taken)} (−${m.take} %)` : T('pas signé (−{n} %)', 'not signed (−{n}%)', { n: m.take }),
                    m.signed && p.script_gain ? `× ${HG.fmt(m.taken / p.script_gain, 1)}` : '—', `${place(before)} → ${place(now)}`, signed ? `${big(cost)} /h` : '—']];
            }));
    }

    // Who signed: did they start again? The worst first
    const signedPact = p => markOf(p) && markOf(p).signed && p.pact;
    const againPill = level => (level === 'script' ? `<span class="adm-pill ko">${T('A retriché', 'Cheated again')}</span>` : pill(level));
    function drawPacts() {
        const rows = data.players.filter(signedPact).sort((a, b) => ORDER.indexOf(a.pact.level) - ORDER.indexOf(b.pact.level) || a.rank - b.rank);
        $('watchPactsBox').hidden = !rows.length;
        grid('watchPacts', [T('Joueur', 'Player'), T('Avis depuis le pacte', 'Verdict since the pact'), T('Signé', 'Signed'), T('Temps de jeu depuis', 'Played since'), T('Prises par un script', 'Catches by a script'), T('Achats par un script', 'Purchases by a script'), T('Dernier script', 'Last script'), T('Réaction', 'Reaction')],
            rows.map(p => [p, [(['broken', 'forgiven'].includes(markOf(p).state) ? elfPill(p) : '') + againPill(p.pact.level), moment(p.pact.signed), span(p.pact.play), `${HG.fmt(p.pact.scripted)} / ${HG.fmt(p.pact.caught)}`, `${HG.fmt(p.pact.scripted_buys)} / ${HG.fmt(p.pact.buys)}`,
                p.pact.last_script ? moment(p.pact.last_script) : T('aucun', 'none'), `${phase(p, 'before') ? seconds(phase(p, 'before').median) : '—'} → ${seconds(p.pact.median)}`]]));
    }

    function drawPlayer() {
        const p = data.players.find(x => x.id === chosen);
        $('watchPlayer').hidden = !p;
        if (!p) return;
        $('watchPlayerName').innerHTML = `${HG.esc(p.name)} ${pill(p.level)}${elfPill(p)}`;
        const m = markOf(p), advice = advised(p);
        $('watchMark').innerHTML = [
            ...(!m || !['signed', 'forgiven', 'broken'].includes(m.state) ? data.elves.pacts.map(k => `<button type="button" class="adm-btn${m && m.level === k.level ? ' adm-btn-primary' : ''}" data-level="${k.level}"${data.elves.over ? ' disabled' : ''}>${LEVEL_NAMES[k.level]} <small>−${k.take} % / −${k.malus} %${advice === k.level ? ` · ${T('conseillé', 'suggested')}` : ''}</small></button>`) : []),
            ...(data.elves.over && !m ? [`<button type="button" class="adm-btn" data-level="${advice || 1}">${T('Marquer méchant lutin', 'Mark as naughty elf')}</button>`] : []),
            ...(m && m.state === 'signed' ? [`<button type="button" class="adm-btn" data-level="forgive">${T('Pardonner : redevient gentil lutin', 'Forgive: a nice elf again')}</button>`] : []),
            ...(m && m.state === 'forgiven' ? [`<button type="button" class="adm-btn" data-level="undo">${T('Annuler le pardon', 'Undo the forgiveness')}</button>`] : []),
            ...(m && ['signed', 'forgiven'].includes(m.state) ? [`<button type="button" class="adm-btn" data-level="broken">${T('Pacte rompu', 'Pact broken')}</button>`] : []),
            ...(m ? [`<button type="button" class="adm-btn" data-level="0">${T('Retirer la marque', 'Remove the mark')}</button>`] : [])].join('');
        $('watchPact').innerHTML = !m ? '' : [
            `<b>${STATES[m.state]}</b>${m.level ? ` · ${LEVEL_NAMES[m.level]}` : ` : ${T('niveau choisi tout seul d’après les scripts, si tu n’en prends pas un.', 'the level is worked out from the scripts, unless you pick one.')}`}`,
            m.signed ? T('Signé {d}, flocons pris : {n}.', 'Signed {d}: {n} snowflakes taken.', { d: moment(m.signed), n: big(m.taken) }) : m.level && m.state !== 'old' ? T('N’a pas encore signé.', 'Has not signed yet.') : '',
            m.forgiven && m.state === 'forgiven' ? T('Pardonné {d} : plus de malus, podium et badges comme les autres.', 'Forgiven {d}: no cut any more, podium and badges like the others.', { d: moment(m.forgiven) }) : '',
            m.state === 'old' && !data.elves.out ? T('Lettre envoyée le {d} : rien ne change avant.', 'Letter sent {d}: nothing changes before.', { d: moment(data.elves.letters) }) : '',
            m.level && m.state !== 'old' && !data.elves.over ? (m.read ? T('Lettre lue {d}.', 'Letter read {d}.', { d: moment(m.read) }) : T('Lettre pas encore lue : village figé.', 'Letter not read yet: the village stands still.')) : '',
            m.signed && m.again ? `<b class="adm-again">${T('{n} prises ou achats par script depuis la signature.', '{n} catches or purchases by a script since they signed.', { n: HG.fmt(m.again) })}</b>` : m.signed ? T('Aucun script depuis.', 'No script since then.') : '',
            m.denied ? `<b>${T('Dit ne pas avoir triché ({d}).', 'Says they did not cheat ({d}).', { d: moment(m.denied) })}</b>` : ''].filter(Boolean).join(' · ');
        $('watchPlayerDesc').textContent = p.since ? T('Mesuré depuis {d}, {t} de jeu', 'Measured since {d}, {t} played', { d: moment(p.since), t: span(p.play) }) : T('Pas encore de mesure : pas revenu en jeu depuis la mise en place.', 'No figure yet: not back in the game since it was set up.');
        $('watchSigns').innerHTML = p.signs.map(s => `<li class="is-w${s.proof ? 3 : s.weight > 1 ? 2 : 1}">${HG.esc(s.text)}</li>`).join('') || `<li>${T('Aucun signe d’automatisation', 'No sign of automation')}</li>`;
        const since = signedPact(p) ? p.pact : null;
        $('watchAgain').hidden = !since;
        if (since) {
            $('watchAgain').innerHTML = `<b>${T('Depuis le pacte', 'Since the pact')}</b> ${againPill(since.level)} ${[
                since.last_script ? T('Scripts vus du {a} au {b}.', 'Scripts seen from {a} to {b}.', { a: moment(since.first_script), b: moment(since.last_script) }) : T('Aucun script vu.', 'No script seen.'),
                ...since.signs.map(s => `${s.text}.`)].map(HG.esc).join(' ')}`;
        }
        drawPhases(p);
        const reaction = s => (s.caught ? T('de {a} à {b}, sans les extrêmes', '{a} to {b}, extremes left out', { a: seconds(s.quick), b: seconds(s.slow) }) : '');
        renderStats($('watchPlayerStats'), [
            [T('Réaction aux flocons dorés', 'Reaction to golden snowflakes'), seconds(p.golden.median), reaction(p.golden), '', T('Temps entre l’apparition et le clic, une fois sur deux. À la main, c’est souvent 1 à 5 s, et surtout très variable.', 'Time between the appearance and the click, half of the time. By hand, often 1 to 5 s, and above all very variable.')],
            [T('Flocons dorés pris', 'Golden snowflakes caught'), caught(p.golden), percent(p.golden.caught, p.golden.shown), '', T('Page ouverte seulement.', 'Only with the page open.')],
            [T('D’affilée, sans raté', 'In a row, without a miss'), HG.fmt(p.streak.count), p.streak.count > 1 ? T('pendant {t}', 'for {t}', { t: span(p.streak.seconds) }) : ''],
            [T('Réaction aux cadeaux', 'Reaction to gifts'), seconds(p.gift.median), p.gift.shown ? T('{n} pris', '{n} caught', { n: caught(p.gift) }) : ''],
            [T('Clics réguliers', 'Regular clicks'), percent(p.regular, p.batches), p.cps ? T('{n} clics par seconde', '{n} clicks a second', { n: HG.fmt(p.cps, 1) }) : '', '', T('Part des séries de clics où la pause entre deux clics ne varie presque pas. À la main, c’est rare.', 'Share of the groups of clicks where the pause between two clicks hardly changes. By hand, it is rare.')],
            [T('Au même pixel', 'Same pixel'), percent(p.still, p.clicks), T('clavier : {n}', 'keyboard: {n}', { n: percent(p.keyed, p.clicks) }), '', T('Une souris posée peut rester immobile : ce n’est qu’un détail.', 'A mouse at rest may stay still: only a detail.')],
            [T('Plus longue série de clics', 'Longest clicking run'), p.clicking ? span(p.clicking.seconds) : '—', p.clicking ? T('à {n} par seconde, le {d}', 'at {n} a second, {d}', { n: HG.fmt(p.clicking.cps, 1), d: moment(p.clicking.start) }) : '', '', T('Sans pause de 10 min, depuis le premier relevé de l’événement.', 'Without a 10 min pause, since the first snapshot of the event.')],
            [T('Réaction aux achats', 'Buying reaction'), seconds(p.buy.median), p.buy.caught ? `${reaction(p.buy)} (${HG.fmt(p.buy.caught)})` : '', '', T('Temps entre le moment où une amélioration devient achetable et le clic, une fois sur deux. Seulement après au moins 5 s d’attente.', 'Time between the moment an upgrade can be bought and the click, half of the time. Only after waiting for at least 5 s.')],
            [T('Achats mesurés', 'Purchases measured'), HG.fmt(p.buy.count), p.refused ? T('{n} refusés, faute de flocons', '{n} refused, not enough snowflakes', { n: HG.fmt(p.refused) }) : ''],
            [T('Plus longue série d’achats', 'Longest buying run'), p.buying ? span(p.buying.seconds) : '—', p.buying ? T('{n} niveaux, le {d}', '{n} levels, {d}', { n: HG.fmt(p.buying.levels), d: moment(p.buying.start) }) : '', '', T('Sans pause de 45 min, depuis le premier relevé de l’événement.', 'Without a 45 min pause, since the first snapshot of the event.')],
        ]);

        const shown = p.catches.filter(c => c.ms !== null), kinds = [['golden', T('Flocons dorés', 'Golden snowflakes'), '#c98500'], ['gift', T('Cadeaux', 'Gifts'), '#d55181'], ['buy', T('Achats', 'Purchases'), '#3987e5']];
        $('watchChartBox').hidden = !shown.length;
        if (shown.length) {
            HG.draw('watchChart', {
                grid: HG.grid({ top: 36 }), legend: HG.legend(),
                tooltip: HG.tooltip({ trigger: 'item', formatter: c => HG.tipHtml(moment(c.value[0]), [{ color: c.color, name: `${c.seriesName}, ${HOW[c.value[2]]}`, value: seconds(c.value[1] * 1000) }]) }),
                xAxis: HG.timeAxis({ splitNumber: 5 }), yAxis: HG.valueAxis({ axisLabel: { formatter: v => `${HG.fmt(v, v % 1 ? 1 : 0)} s` } }),
                series: kinds.filter(([kind]) => shown.some(c => c.kind === kind)).map(([kind, name, color]) => ({ type: 'scatter', name, symbolSize: 9, itemStyle: { color, opacity: 0.85 }, data: shown.filter(c => c.kind === kind).map(c => [+new Date(c.at), c.ms / 1000, c.how]) })),
            });
        }

        // Where the lead comes from: the shares of this player beside the average of the others
        const others = data.players.filter(x => x !== p && x.made_total), first = data.players[0];
        const mean = key => (others.length ? others.reduce((n, x) => n + x.made[key] / x.made_total, 0) / others.length : null);
        $('watchLead').tHead.innerHTML = `<tr>${[T('Source', 'Source'), T('Récolté', 'Collected'), T('Sa part', 'Their share'), T('Moyenne des autres', 'Average of the others')].map((l, i) => `<th scope="col"${i ? '' : ' class="is-name"'}><span>${l}</span></th>`).join('')}</tr>`;
        $('watchLead').tBodies[0].innerHTML = SOURCES.map(([key, name, color]) => `<tr><td class="is-name"><i class="adm-dot" style="background:${color}"></i>${name}</td><td>${big(p.made[key])}</td><td>${percent(p.made[key], p.made_total, 1)}</td><td>${mean(key) === null ? '—' : percent(mean(key), 1, 1)}</td></tr>`).join('');
        const average = get => (others.length ? others.reduce((n, x) => n + get(x), 0) / others.length : 0);
        $('watchLeadText').textContent = T('Production : {r} /s, {s} % de celle du premier. Améliorations : {n} niveaux achetés ({m} en moyenne chez les autres). Duos : {d} ({e} en moyenne).', 'Production: {r} /s, {s}% of the leader’s. Upgrades: {n} levels bought ({m} on average for the others). Duos: {d} ({e} on average).', {
            r: big(p.rate), s: first && first.rate ? HG.fmt(p.rate / first.rate * 100) : '—', n: HG.fmt(p.bought), m: HG.fmt(average(x => x.bought)), d: p.duos.length, e: HG.fmt(average(x => x.duos.length), 1) });
    }

    // The marked players, and the badges: handed out by hand once the event is over
    function drawElves(error) {
        const e = data.elves, names = data.players.filter(markOf).map(p => `${p.name} (${STATES[markOf(p).state].toLowerCase()}${markOf(p).denied ? `, ${T('conteste', 'denies it')}` : ''}${markOf(p).again ? `, ${T('a recommencé ?', 'started again?')}` : ''})`);
        $('watchElves').textContent = names.length ? T('{n} marqués : {names}', '{n} marked: {names}', { n: names.length, names: names.join(', ') }) : T('Aucun joueur marqué.', 'No player marked.');
        $('watchBadgesText').textContent = error || (!e.over ? T('Les badges se distribuent ici après la fin ({d}) : aucun ne part tout seul.', 'The badges are handed out here after the end ({d}): none goes out by itself.', { d: moment(e.end) })
            : !e.handed ? T('L’événement est fini : vérifie la liste, puis distribue les badges.', 'The event is over: check the list, then hand out the badges.')
                : e.stale ? T('La liste a changé depuis la distribution : relance-la pour mettre les badges à jour.', 'The list changed since the badges were handed out: do it again to update them.')
                    : T('Badges distribués, à jour avec la liste.', 'Badges handed out, up to date with the list.'));
        $('watchBadges').disabled = !e.over || (e.handed && !e.stale);
        $('watchBadges').querySelector('span').textContent = e.handed ? T('Redistribuer les badges', 'Hand out the badges again') : T('Distribuer les badges', 'Hand out the badges');
        $('watchPreview').href = '/sablier-enneige' + (e.over ? '' : '?preview=1');
    }
    async function post(button, url, fields) {
        const body = new FormData();
        Object.entries({ ...fields, csrf_token: $('watchCsrf').value }).forEach(([k, v]) => body.append(k, v));
        button.disabled = true;
        let answer = null;
        try {
            const res = await fetch(url, { method: 'POST', body, credentials: 'same-origin' });
            if (res.ok) answer = await res.json();
        } catch (err) { console.error('Automation action failed:', err); }
        button.disabled = false;
        if (answer) data.elves = answer.elves;
        drawPlayers();
        drawPlayer();
        load();
        drawElves(answer && answer.ok ? '' : T('L’action a échoué : recharge la page et réessaie.', 'The action failed: reload the page and try again.'));
    }

    function draw() {
        $('watchMeta').textContent = data.since ? T('Mesuré depuis {d}. Ce sont des indices, pas des preuves : un très bon joueur peut ressembler à un outil.', 'Measured since {d}. These are clues, not proof: a very good player can look like a tool.', { d: moment(data.since) })
            : T('Aucune mesure pour le moment : elles arrivent avec les prochains clics des joueurs.', 'No figure yet: they come with the next clicks of the players.');
        if (!chosen && data.players.length) chosen = [...data.players].sort((a, b) => ORDER.indexOf(a.level) - ORDER.indexOf(b.level) || a.rank - b.rank)[0].id;
        drawStats();
        drawElves();
        drawImpact(); drawCost(); drawPacts();
        drawPlayers();
        drawPlayer();
    }
    function load() {
        if (busy) return;
        busy = true;
        fetch('/admin/game/automation', { credentials: 'same-origin' })
            .then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
            .then(json => { data = json; draw(); })
            .catch(err => { console.error('Automation figures failed:', err); $('watchMeta').textContent = T('Erreur de chargement', 'Loading error'); })
            .finally(() => { busy = false; });
    }
    function show(on) {
        clearInterval(timer);
        timer = on ? setInterval(() => { if (!document.hidden) load(); }, 60000) : null;
        if (on) load();
    }
    document.addEventListener('DOMContentLoaded', () => {
        $('watchMark').addEventListener('click', e => {
            const button = e.target.closest('[data-level]'), p = data && data.players.find(x => x.id === chosen);
            if (!button || !p) return;
            const level = button.dataset.level, m = markOf(p), name = p.name;
            const ask = level === '0' ? (m.signed ? T('Retirer la marque de {name} ? Tout ce que le Père Noël a pris lui est rendu.', 'Remove the mark of {name}? They get back everything Santa took.', { name }) : T('Retirer la marque de {name} ?', 'Remove the mark of {name}?', { name }))
                : level === 'broken' ? T('Rompre le pacte de {name} ? Plus de deuxième chance.', 'Break the pact of {name}? No second chance.', { name })
                : level === 'forgive' ? T('Pardonner {name} ? Retour chez les gentils lutins : plus de malus de production, droit au podium, et plus de badge de lutin repenti ni de lutin mécanique. Ce que le Père Noël a pris n’est pas rendu.', 'Forgive {name}? They become a nice elf again: no production cut, the podium is open, and no reformed or mechanical elf badge. What Santa took is not given back.', { name })
                : level === 'undo' ? T('Annuler le pardon de {name} ? Le pacte reprend, avec son malus.', 'Undo the forgiveness of {name}? The pact is back, with its cut.', { name })
                    : !data.elves.out ? T('Marquer {name} : « {level} » ? Rien ne change avant l’envoi des lettres, le {d}.', 'Mark {name}: “{level}”? Nothing changes before the letters go out, {d}.', { name, level: LEVEL_NAMES[level], d: moment(data.elves.letters) })
                    : T('Marquer {name} : « {level} » ? Tout le monde le verra : direction le classement des méchants lutins, et le village s’arrête jusqu’à ce que la lettre soit lue.', 'Mark {name}: “{level}”? Everybody will see it: they join the naughty elves, and their village stops until the letter is read.', { name, level: LEVEL_NAMES[level] });
            if (confirm(ask)) post(button, '/admin/game/elf', { player: p.id, level });
        });
        // Before the click on the row, which opens the figures of the player
        $('watchCost').addEventListener('click', e => {
            const cell = e.target.closest('.adm-malus');
            if (!cell) return;
            e.stopImmediatePropagation();
            const button = e.target.closest('button'), input = cell.querySelector('input'), p = data.players.find(x => x.id === cell.closest('tr').dataset.player);
            if (!button || !p || !input.reportValidity() || input.value === '' || input.value === input.dataset.was) return;
            const values = { name: p.name, a: input.dataset.was, b: input.value };
            if (confirm(markOf(p).state === 'signed' ? T('Passer le malus de {name} de −{a} % à −{b} % ? Ça compte tout de suite.', 'Change the cut of {name} from −{a}% to −{b}%? It counts at once.', values)
                : T('Passer le malus de {name} de −{a} % à −{b} % ? Il comptera avec un pacte signé.', 'Change the cut of {name} from −{a}% to −{b}%? It will count with a signed pact.', values))) post(button, '/admin/game/malus', { player: p.id, malus: input.value });
        });
        $('watchBadges').addEventListener('click', e => {
            const n = data.elves.marked.length;
            if (confirm(T('Distribuer les badges à tous les joueurs ? Joueurs marqués : {n}.', 'Hand out the badges to every player? Marked players: {n}.', { n }))) post(e.currentTarget, '/admin/game/badges', {});
        });
    });
    document.addEventListener('DOMContentLoaded', () => ['watchPlayers', 'watchSources', 'watchImpact', 'watchPacts', 'watchCost'].forEach(id => $(id).addEventListener('click', e => {
        const row = e.target.closest('[data-player]');
        if (!row) return;
        chosen = row.dataset.player;
        drawPlayers();
        drawPlayer();
        $('watchPlayer').scrollIntoView({ behavior: 'smooth', block: 'start' });
    })));
    window.HGWatch = { show, load };
})();
