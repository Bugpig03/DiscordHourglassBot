/* Christmas 2026 clicker (app/events/christmas.py): the server keeps the game, this page only shows it.
   Clicks are counted here and sent in batches; between two syncs the figures move with the production per second,
   then the server's answer replaces them. Purchases go to the server at once. */
(function () {
    const root = document.getElementById('xmRoot');
    if (!root) return;
    const T = (fr, en, vars) => HG.tr(fr, en, vars);
    // New version online while the page stays open (a game tab lives for hours): every answer of the server says
    // its version (X-Build). Hidden tab: reloaded at once; tab in front: a banner offers it, and it reloads as soon
    // as the tab goes to the background. The clicks not sent yet leave with the page (pagehide).
    let newBuild = false;
    // The event is over: the village is caught in the ice (the page came frozen, or freeze() did it at the very end)
    let frozen = root.classList.contains('is-frozen');
    let endReached = null;  // what the countdown does at the end (set by the game; none: the page is loaded again)
    let gameBusy = () => false;  // a request of the game still running (set once the game is loaded)
    function reloadNow() {
        const go = () => (gameBusy() ? setTimeout(go, 300) : location.reload());
        go();
    }
    let covered = false;  // a small game is over the village, which rests meanwhile
    const smallGames = {};  // their windows (honey, sled), once opened
    const inGame = () => Object.values(smallGames).some(g => g.playing());  // never reloaded in the middle of one
    let tipItem = null;  // what the shared tooltip tells about; up here: the ranking is drawn, and asks, before the tooltip is made
    function seeBuild(r) {
        const b = r && r.headers ? r.headers.get('X-Build') : null;
        if (newBuild || !b || !root.dataset.build || b === root.dataset.build) return r;
        newBuild = true;
        if (document.hidden && !inGame()) { reloadNow(); return r; }
        const bar = document.createElement('div');
        bar.className = 'xm-update';
        bar.setAttribute('role', 'status');
        bar.innerHTML = `<span>${HG.esc(T('Une nouvelle version du jeu est en ligne.', 'A new version of the game is online.'))}</span>`
            + `<button type="button">${HG.esc(T('Mettre à jour', 'Update'))}</button>`;
        bar.querySelector('button').addEventListener('click', reloadNow);
        document.body.appendChild(bar);
        return r;
    }
    document.addEventListener('visibilitychange', () => { if (newBuild && document.hidden && !inGame()) reloadNow(); });
    const reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    // Potato mode: the member's choice, for slow devices. Same game, far fewer effects (rules at the end of the CSS)
    let lite = false;
    try { lite = localStorage.getItem('hgXmasLite') === '1'; } catch (e) { /* private mode */ }
    root.classList.toggle('is-lite', lite);
    const fmt = new Intl.NumberFormat(HG.locale, { maximumFractionDigits: 0 });
    const fmtRate = new Intl.NumberFormat(HG.locale, { maximumFractionDigits: 1 });
    // Up to 9 999 in full, then 12,5 k / 1,2 M… (localized), so the figures stay short
    const fmtPercent = new Intl.NumberFormat(HG.locale, { style: 'percent', maximumFractionDigits: 2 });
    const fmt2 = new Intl.NumberFormat(HG.locale, { maximumFractionDigits: 2 });
    const fmt1 = new Intl.NumberFormat(HG.locale, { maximumFractionDigits: 1 });
    const french = String(HG.locale || document.documentElement.lang || '').toLowerCase().startsWith('fr');
    const short = HG.shortNumber;  // js/story.js: the stories of the end write their figures the same way
    const big = n => (n >= 1e3 ? short(n) : fmt.format(Math.floor(n)));
    // Small rates keep their decimal (0,2 /s), bigger ones are shortened like the rest
    const rate = n => (n >= 1e3 ? short(n) : fmtRate.format(n));
    // Shortened figure on screen, the exact one on hover
    const exact = n => (n >= 1e3 ? fmt.format(Math.floor(n)) : '');
    function setNum(node, text, n) {
        if (!node) return;
        if (node.textContent !== text) node.textContent = text;
        const full = exact(n);
        if (node.title !== full) node.title = full;
    }

    // ---- Falling pixel snow behind the page ----
    const snow = root.querySelector('.xm-snow');
    if (snow && !reduceMotion) {
        for (let i = 0; i < 40; i++) {
            const f = document.createElement('i');
            f.style.left = (Math.random() * 100) + '%';
            f.style.animationDuration = (8 + Math.random() * 10) + 's';
            f.style.animationDelay = (-Math.random() * 18) + 's';
            f.style.setProperty('--s', (2 + Math.floor(Math.random() * 3)) * 2 + 'px');
            f.style.setProperty('--drift', (Math.random() * 60 - 30) + 'px');
            snow.appendChild(f);
        }
    }

    // ---- Countdowns (opening, end) ----
    function countdown(el, target) {
        function tick() {
            const left = Math.max(0, target - Date.now());
            const d = Math.floor(left / 86400000), h = Math.floor(left / 3600000) % 24;
            const m = Math.floor(left / 60000) % 60, s = Math.floor(left / 1000) % 60;
            const pad = v => String(v).padStart(2, '0');
            el.textContent = (d ? T('{d} j ', '{d} d ', { d }) : '') + pad(h) + ':' + pad(m) + ':' + pad(s);
            if (left === 0) {
                if (el.dataset.countdown === 'end' && endReached) endReached(); else setTimeout(() => location.reload(), 1500);
                return;
            }
            setTimeout(tick, 1000);
        }
        tick();
    }
    document.querySelectorAll('[data-countdown]').forEach(el => {
        countdown(el, Date.parse(el.dataset.countdown === 'start' ? root.dataset.start : root.dataset.end));
    });

    // ---- Ranking: refreshed every 20 seconds, and in between every total keeps counting with its player's production ----
    const rankingList = document.getElementById('xmRanking');
    const rankingCount = document.getElementById('xmRankingCount');
    let rankingAt = performance.now();
    // "en jeu" next to the players who have the game open (markup from the page: translated, with its pixel snowflake)
    const LIVE_TAG = (document.getElementById('xmLiveTag') || { innerHTML: '' }).innerHTML.trim();
    // Play time (private: only the member's own, under the hourglass): minutes under an hour, then hours and minutes (counted by the server while the game page is open)
    const playTime = seconds => {
        const m = Math.floor(seconds / 60);
        if (m < 60) return T('{m} min', '{m} min', { m: Math.max(1, m) });
        return T('{h} h {m}', '{h}h {m}', { h: fmt.format(Math.floor(m / 60)), m: String(m % 60).padStart(2, '0') });
    };
    const [ELF_TAG, NICE_TAG, PACT_TAG, OWNER_TAG] = ['xmElfTag', 'xmNiceTag', 'xmPactTag', 'xmOwnerTag'].map(id => document.getElementById(id)?.innerHTML.trim() || '');
    // All the players, the nice elves only or the naughty ones only (ranked apart)
    let rankGroup = 'all';
    const rankLine = (p, meId, byRate) => `<li class="xm-rank${p.elf ? ' is-elf' : !p.owner && p.rank <= 5 ? ' is-top' : ''}${meId && p.user_id === meId ? ' is-me' : ''}" data-player="${HG.esc(p.user_id)}">
            <span class="xm-rank-place">${p.owner || (p.elf && rankGroup === 'all') ? '–' : p.rank}</span>
            <span class="xm-rank-av"><img src="${HG.esc(p.avatar || '/static/images/base_avatar_big.png')}" alt="" loading="lazy" width="32" height="32" data-fallback="/static/images/base_avatar_big.png"></span>
            ${p.profile === false ? `<span class="xm-rank-name">${HG.esc(p.name)}</span>` : `<a class="xm-rank-name" href="/profile/${HG.esc(p.user_id)}">${HG.esc(p.name)}</a>`}${p.owner ? OWNER_TAG : p.elf ? ELF_TAG : p.pact ? PACT_TAG : NICE_TAG}${p.online ? LIVE_TAG : ''}
            <span class="xm-rank-score">${byRate
        ? `<b class="xm-rank-prod" title="${HG.esc(fmt.format(Math.floor(p.rate)))} /s">+${big(p.rate)}/s</b><small class="xm-rank-total" data-total="${p.total}" data-rate="${p.rate}"></small>`
        : `<span class="xm-rank-total" data-total="${p.total}" data-rate="${p.rate}"></span>${p.rate ? `<small class="xm-rank-rate" data-rate="${p.rate}"></small>` : ''}`}</span></li>`;
    // Overtaken, or overtaking someone: a short message naming the player who really changed side (it was below
    // and is now above, or the other way round), between two refreshes of the ranking
    const rankingData = (() => { try { return JSON.parse(document.getElementById('xmRankingData').textContent); } catch (e) { return null; } })();
    const ranksOf = data => Object.fromEntries([...(data.top || []), ...(data.around || [])].filter(p => !p.elf && !p.owner).map(p => [p.user_id, p]));
    let before = rankingData ? { place: rankingData.place, ranks: ranksOf(rankingData) } : null;
    function overtakes(data) {
        const place = data.place, now = ranksOf(data);
        if (!frozen && before && before.place && place && place !== before.place && document.getElementById('xmState')) {
            const worse = place > before.place;
            const other = Object.values(now).find(p => {
                const was = before.ranks[p.user_id];
                if (!was || (data.me && p.user_id === data.me.user_id)) return false;
                return worse ? (was.rank > before.place && p.rank < place) : (was.rank < before.place && p.rank > place);
            });
            if (other) {
                showToast(worse ? T('{name} t’a dépassé !', '{name} overtook you!', { name: other.name })
                    : T('Tu as dépassé {name} !', 'You overtook {name}!', { name: other.name }), worse ? '#a8322a' : '#2f8f5b', true);
            }
        }
        before = { place, ranks: now };
    }
    // Sorted on the total collected (the real ranking, the badges), or on who produces the most right now
    let rankSort = 'total';
    try { if (localStorage.getItem('hgXmasRankSort') === 'rate') rankSort = 'rate'; } catch (e) {}
    const sortButton = document.getElementById('xmRankSort');
    if (!sortButton) rankSort = 'total';
    function showSort() {
        if (!sortButton) return;
        const byRate = rankSort === 'rate';
        const next = byRate ? sortButton.dataset.toTotal : sortButton.dataset.toRate;
        sortButton.classList.toggle('is-rate', byRate);
        sortButton.closest('.xm-rank-head').classList.toggle('is-rate', byRate);
        sortButton.setAttribute('aria-pressed', byRate ? 'true' : 'false');
        sortButton.title = next;
        sortButton.setAttribute('aria-label', next);
        document.getElementById('xmRankCol').textContent = byRate ? sortButton.dataset.rate : sortButton.dataset.total;
    }
    let lastRanking = rankingData;
    // Pages of 10 players (the near players around the member only come with the first one)
    let rankPage = 1;
    const pager = document.getElementById('xmRankPager');
    function pagesOf(data) {
        const count = rankSort === 'rate' && data.producers ? data.producers.count : data.count;
        return Math.max(1, Math.ceil((count || 0) / (data.per_page || 10)));
    }
    function showPager(data) {
        if (!pager) return;
        const pages = pagesOf(data);
        pager.hidden = pages <= 1;
        const text = pager.querySelector('[data-pager-text]');
        text.textContent = text.dataset.label.replace('{p}', fmt.format(rankPage)).replace('{n}', fmt.format(pages));
        pager.querySelector('[data-page="-1"]').disabled = rankPage <= 1;
        pager.querySelector('[data-page="1"]').disabled = rankPage >= pages;
    }
    let rankFetching = 0;
    function loadRanking() {
        const ask = ++rankFetching;
        return fetch(`/sablier-enneige/ranking?page=${rankPage}&group=${rankGroup}`, { credentials: 'same-origin' }).then(seeBuild).then(r => r.ok ? r.json() : null)
            .then(data => { if (ask === rankFetching) drawRanking(data); }).catch(() => {});
    }
    const groupBar = document.getElementById('xmRankGroups');
    function showGroup(data) {
        if (!groupBar) return;
        groupBar.toggleAttribute('data-early', !data.letters);  // no elf beside the names before the letters go out
        groupBar.hidden = !data.counts.naughty && rankGroup === 'all';
        groupBar.querySelectorAll('button').forEach(b => {
            b.setAttribute('aria-pressed', b.dataset.group === rankGroup ? 'true' : 'false');
            b.querySelector('small').textContent = fmt.format(data.counts[b.dataset.group]);
        });
        document.getElementById('xmRankNaughty').hidden = rankGroup !== 'naughty';
    }
    groupBar?.addEventListener('click', e => {
        const b = e.target.closest('button[data-group]');
        if (!b || b.dataset.group === rankGroup) return;
        rankGroup = b.dataset.group;
        rankPage = 1;
        loadRanking();
    });
    pager?.addEventListener('click', e => {
        const b = e.target.closest('button[data-page]');
        if (!b || b.disabled || !lastRanking) return;
        rankPage = Math.min(pagesOf(lastRanking), Math.max(1, rankPage + Number(b.dataset.page)));
        showPager(lastRanking);
        loadRanking();
    });
    function drawRanking(data) {
        if (!rankingList || !data || !data.players) return;
        // the list got shorter than the page shown (players left the production ranking): back to its last page
        if (rankPage > pagesOf(data)) { rankPage = pagesOf(data); loadRanking(); return; }
        lastRanking = data;
        showGroup(data);
        const meId = data.me ? data.me.user_id : null;
        const byRate = rankSort === 'rate' && data.producers;
        const view = byRate ? data.producers : data;
        showSort();
        let html = view.top.map(p => rankLine(p, meId, byRate)).join('');
        const around = view.around || [];
        if (around.length && around[0].pos > view.top.length + 1) html += '<li class="xm-rank-gap" aria-hidden="true">···</li>';
        html += around.map(p => rankLine(p, meId, byRate)).join('');
        showPager(data);
        rankingList.innerHTML = html || `<li class="xm-rank-empty">${HG.esc(T('Personne ne produit encore de flocons.', 'Nobody produces snowflakes yet.'))}</li>`;
        tipFollow();
        overtakes(data);
        if (frozen && document.getElementById('xmPlace')) document.getElementById('xmPlace').textContent = data.place ? fmt.format(data.place) : '–';
        rankingCount.textContent = T('{n} joueurs', '{n} players', { n: fmt.format(data.players) })
            + (data.online ? ' · ' + T('{n} en ligne', '{n} online', { n: fmt.format(data.online) }) : '');
        rankingAt = performance.now();
        if (data.community && goalBox) {
            goalBox.dataset.total = data.community.total;
            goalBox.dataset.rate = data.community.rate;
            goalBox.dataset.goal = data.community.goal;
            secretSteps(data.community);
            togetherBadge(data.community.badge);
        }
        rankingList.querySelectorAll('.xm-rank-rate').forEach(el => { el.textContent = '+' + big(parseFloat(el.dataset.rate)) + '/s'; });
        rankingTick();
    }
    // The mouse on a player (a tap on a phone): what their production is made of, in the shared tooltip
    const each = n => T('{n} /s', '{n} /s', { n: n >= 10 ? big(n) : fmt2.format(n) });
    const POINTER = ['W......', 'WW.....', 'WWW....', 'WWWW...', 'WWWWW..', 'WWWWWW.', 'WWWWWWW', 'WWWW...', 'W..WW..', '...WW..'];
    let makingIcons = null;
    // The pictures in front of the lines, drawn once
    const makingIcon = name => {
        const svg = html => (html.match(/<svg[\s\S]*<\/svg>/) || [''])[0];
        makingIcons = makingIcons || {
            village: spriteFit(SPRITES.workshop, 18, 'workshop', 0), bear: spriteFit(SPRITES.bear, 18, 'bear', 0), honey: spriteFit(POT, 16, 'honey_pot', 0), rocket: spriteFit(ROCKET, 17, 'rocket', 0), star: spriteFit(STAR, 16, 'star', 0), stars: spriteFit(STARDUST, 17, 'duo_stardust', 0), chest: spriteFit(CHEST, 17, 'chest', 0), bell: bellRing ? spriteFit(bellRing.BELL, 17, 'divine_bell', 0) : '',
            nice: svg(NICE_TAG), naughty: svg(ELF_TAG), reformed: svg(PACT_TAG), all: svg(LIVE_TAG), click: spriteFit(SPRITES.mittens, 15, 'mittens', 0), hand: spriteFit(POINTER, 14, 'pointer', 0),
        };
        return `<i>${makingIcons[name]}</i>`;
    };
    function makingHtml(id) {
        const m = lastRanking && lastRanking.making && lastRanking.making[id];
        const p = m && [lastRanking, lastRanking.producers || {}].flatMap(v => [...(v.top || []), ...(v.around || [])]).find(x => x.user_id === id);
        if (!p) return '';
        const percent = T('{n} %', '{n}%', { n: fmt.format(Math.abs(m.percent)) });
        const sign = m.percent < 0 ? '−' : '+';
        const elf = m.percent === -100 ? T('Village figé', 'Village standing still') : p.elf ? T('Méchant lutin', 'Naughty elf') : p.pact ? T('Lutin repenti', 'Reformed elf') : T('Gentil lutin', 'Nice elf');
        const rows = [['village', T('Village', 'Village'), each(m.village)]];
        if (m.bear) rows.push(['bear', T('Clics de l’ours', 'Clicks of the bear'), each(m.bear)]);
        if (lastRanking.letters) rows.push([p.elf || m.percent === -100 ? 'naughty' : p.pact ? 'reformed' : 'nice', m.percent ? `${elf} (${sign}${percent})` : elf, m.percent ? sign + each(Math.abs(m.bonus)) : T('aucun bonus', 'no bonus'), m.percent > 0 ? 'is-up' : m.percent < 0 ? 'is-down' : '']);
        if (m.stars) rows.push(['stars', T('Heure des étoiles (+{p} %)', 'Star time (+{p}%)', { p: m.stars.percent }), '+' + each(m.stars.bonus), 'is-up']);
        const part = n => '+' + each(m.party.bonus * n / (m.party.year + m.party.shine + m.party.bells));
        if (m.party) {
            if (m.party.year) rows.push(['star', T('Nouvel An (+{p} %)', 'New Year (+{p}%)', { p: m.party.year }), part(m.party.year), 'is-up']);
            if (m.party.shine) rows.push(['chest', T('Trésors (+{p} %)', 'Treasures (+{p}%)', { p: fmt1.format(m.party.shine) }), part(m.party.shine), 'is-up']);
            if (m.party.bells) rows.push(['bell', T('Grelots divins (+{p} %)', 'Divine bells (+{p}%)', { p: m.party.bells }), part(m.party.bells), 'is-up']);
        }
        // The bonuses of the small games come last: the honey with all it brings, then the fireworks, on everything before them
        if (m.honey) rows.push(['honey', T('Miel : {p} % par clic de l’ours', 'Honey: {p}% per bear click', { p: fmt2.format(m.honey.percent) }), '+' + each(m.honey.bonus), 'is-up']);
        if (m.party && m.party.sled) rows.push(['rocket', T('Feux d’artifice (+{p} %)', 'Fireworks (+{p}%)', { p: m.party.sled }), '+' + each(m.party.fires), 'is-up']);
        if (m.lively) rows.push(['village', T('Village animé (+{p} %)', 'Lively village (+{p}%)', { p: m.lively.percent }), '+' + each(m.lively.bonus), 'is-up']);
        rows.push(['all', T('Production', 'Production'), each(m.rate), 'is-sum'], ['click', T('Un clic rapporte', 'One click makes'), m.click >= 10 ? big(m.click) : fmt2.format(m.click)]);
        if (m.clicks !== null) rows.push(['hand', T('Clics à la main', 'Clicks by hand'), m.clicks ? '≈ ' + each(m.clicks) : T('aucun', 'none')]);
        return `<h4>${HG.esc(p.name)}</h4><dl class="is-making">${rows.map(([icon, a, b, kind = '']) => `<dt class="${kind === 'is-sum' ? kind : ''}">${makingIcon(icon)}${HG.esc(a.replace(/ (?=%)/g, '\u00a0'))}</dt><dd class="${kind}">${HG.esc(b)}</dd>`).join('')}</dl>`
            + (m.owner ? `<p>${T('Créateur du jeu, hors classement', 'Creator of the game, not ranked')}</p>` : '');
    }
    const rankRow = e => { const row = e.target.closest('.xm-rank[data-player]'); return row && !frozen && makingHtml(row.dataset.player) ? row : null; };
    rankingList?.addEventListener('pointerover', e => {
        if (e.pointerType !== 'mouse') return;
        const row = rankRow(e);
        if (row && row !== tipItem) tipShow(row);
    });
    rankingList?.addEventListener('pointerout', e => { if (e.pointerType === 'mouse' && tipItem?.dataset.player && !tipItem.contains(e.relatedTarget)) tipHide(); });
    rankingList?.addEventListener('focusin', e => { const row = e.target.matches(':focus-visible') && rankRow(e); if (row) tipShow(row); });
    rankingList?.addEventListener('focusout', () => { if (tipItem?.dataset.player) tipHide(); });
    rankingList?.addEventListener('click', e => {
        if (e.pointerType === 'mouse' || e.target.closest('a')) return;  // the name opens the profile
        const row = rankRow(e), open = row && tipItem === row;
        if (tipItem) tipHide();
        if (row && !open) tipShow(row);
        e.stopPropagation();
    });
    // The list was drawn again: the tooltip follows its player, or closes
    function tipFollow() {
        if (!tipItem?.dataset.player) return;
        const row = rankingList.querySelector(`.xm-rank[data-player="${tipItem.dataset.player}"]`);
        if (row && !frozen && makingHtml(row.dataset.player)) tipShow(row); else tipHide();
    }
    // Shared goal: every player's snowflakes together, counted live between two refreshes
    const goalBox = document.getElementById('xmGoal');
    // Its badge: one only, the best step reached
    function togetherBadge(badge) {
        const card = document.getElementById('xmTogether');
        if (!card || Number(card.dataset.step) === badge.step) return;
        card.dataset.step = badge.step;
        card.className = 'xm-badge rarity-' + (badge.step > 1 ? 'mythic' : 'legend');
        card.innerHTML = `<span class="xm-badge-icon">${badge.icon}</span><span class="xm-badge-text"><strong>${HG.esc(badge.title)}</strong><small>${HG.esc(badge.text)}</small></span>`;
    }
    // Second step and the next ones: a surprise, the server sends the texts of each one once the one before is reached
    function secretSteps(goal) {
        const steps = goal.secret || [];
        if (!steps.length || goal.step <= Number(goalBox.dataset.step)) return;
        const { title, info, toast: text } = steps[steps.length - 1], tip = goalBox.querySelector('[data-info]');
        goalBox.dataset.step = goal.step;
        goalBox.querySelector('[data-goal-title]').textContent = title;
        goalBox.querySelector('[role=progressbar]').setAttribute('aria-label', title);
        tip.dataset.info = info;
        tip.setAttribute('aria-label', info);
        if (document.getElementById('xmState')) showToast(text, '', false, 7000);
    }
    function goalTick(seconds) {
        if (!goalBox) return;
        const goal = parseFloat(goalBox.dataset.goal) || 1;
        const total = Math.min(goal, parseFloat(goalBox.dataset.total) + (parseFloat(goalBox.dataset.rate) || 0) * seconds);
        const pct = Math.min(100, total / goal * 100);
        const text = `${big(total)} / ${big(goal)} · ${pct < 10 ? fmt2.format(pct) : fmt.format(Math.floor(pct))} %`;
        const node = goalBox.querySelector('[data-goal-text]');
        if (node.textContent !== text) node.textContent = text;
        node.title = fmt.format(Math.floor(total)) + ' / ' + fmt.format(goal);
        goalBox.querySelector('[data-goal-fill]').style.width = pct + '%';
        goalBox.querySelector('[role=progressbar]').setAttribute('aria-valuenow', String(Math.floor(pct)));
        goalBox.classList.toggle('is-done', total >= goal);
    }
    function rankingTick() {
        if (!rankingList) return;
        const seconds = (performance.now() - rankingAt) / 1000;
        goalTick(seconds);
        rankingList.querySelectorAll('.xm-rank-total').forEach(el => {
            const n = parseFloat(el.dataset.total) + (parseFloat(el.dataset.rate) || 0) * seconds;
            const text = big(n);
            if (el.textContent !== text) el.textContent = text;
            const full = n >= 1e3 ? fmt.format(Math.floor(n)) : '';
            if (el.title !== full) el.title = full;
        });
    }
    rankingList?.querySelectorAll('.xm-rank-rate').forEach(el => { el.textContent = '+' + big(parseFloat(el.dataset.rate)) + '/s'; });
    rankingTick();
    sortButton?.addEventListener('click', () => {
        rankSort = rankSort === 'rate' ? 'total' : 'rate';
        try { localStorage.setItem('hgXmasRankSort', rankSort); } catch (e) {}
        // the other order has its own pages: back to the first one
        if (rankPage !== 1) { rankPage = 1; loadRanking(); } else drawRanking(lastRanking || rankingData);
    });
    if (rankSort === 'rate' && rankingData) drawRanking(rankingData);
    if (root.dataset.status === 'open') {
        setInterval(() => { if (!document.hidden && !frozen) rankingTick(); }, 1000);
        setInterval(() => {
            if (document.hidden || frozen) return;
            loadRanking();
        }, 20000);
    }

    // ---- The end: the recap of the player and the results of everybody, as stories (js/story.js) ----
    HG.storyDates(root);
    const stories = {};  // already asked for: opened again at once
    root.querySelectorAll('[data-story]').forEach(btn => btn.addEventListener('click', () => {
        const name = btn.dataset.story;
        if (stories[name]) { stories[name].open(); return; }
        if (btn.disabled) return;
        btn.disabled = true;
        fetch('/sablier-enneige/' + name + (root.dataset.preview ? '?preview=1' : ''), { credentials: 'same-origin' })
            .then(r => (r.ok ? r.text() : Promise.reject(new Error('http ' + r.status)))).then(html => {
                const box = document.createElement('template');
                box.innerHTML = html;
                const node = box.content.querySelector('.wr-story');
                document.body.appendChild(node);
                // The story has its own music: the one of the game stops meanwhile
                let playing = false;
                node.addEventListener('story:open', () => { playing = Sound.musicOn; if (playing) Sound.stopMusic(); });
                node.addEventListener('story:close', () => { if (playing && musicWanted) Sound.startMusic(); });
                stories[name] = HG.story(node);
                btn.disabled = false;
                btn.focus({ preventScroll: true });
                stories[name].open();
            }).catch(() => { btn.disabled = false; });
    }));

    // ---- Music: "Silent Night" (Franz Gruber, 1818, public domain), arranged here as a soft lullaby: a celesta-like
    // melody over warm chords, in a gentle reverb. Synthesized in the browser (no file). Music and sounds (clicks,
    // purchases, bells…) have their own switch; both are on by default and the choice is kept.
    const Sound = (() => {
        // [note, length in eighth notes]; each bar (6 eighths) has its chord
        const MELODY = [['G4', 3], ['A4', 1], ['G4', 2], ['E4', 6], ['G4', 3], ['A4', 1], ['G4', 2], ['E4', 6],
            ['D5', 4], ['D5', 2], ['B4', 6], ['C5', 4], ['C5', 2], ['G4', 6],
            ['A4', 4], ['A4', 2], ['C5', 3], ['B4', 1], ['A4', 2], ['G4', 3], ['A4', 1], ['G4', 2], ['E4', 6],
            ['A4', 4], ['A4', 2], ['C5', 3], ['B4', 1], ['A4', 2], ['G4', 3], ['A4', 1], ['G4', 2], ['E4', 6],
            ['D5', 4], ['D5', 2], ['F5', 3], ['D5', 1], ['B4', 2], ['C5', 6], ['E5', 6],
            ['C5', 3], ['G4', 1], ['E4', 2], ['G4', 3], ['F4', 1], ['D4', 2], ['C4', 12]];
        const CHORDS = { C: ['C3', 'G3', 'E4'], G: ['G2', 'D3', 'B3'], F: ['F2', 'C3', 'A3'], G7: ['G2', 'F3', 'B3'] };
        const BARS = ['C', 'C', 'C', 'C', 'G', 'G', 'C', 'C', 'F', 'F', 'C', 'C', 'F', 'F', 'C', 'C', 'G7', 'G7', 'C', 'C', 'C', 'G7', 'C', 'C'];
        const STEPS = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 };
        const hz = n => 440 * Math.pow(2, (STEPS[n[0]] + (parseInt(n.slice(-1), 10) - 4) * 12 - 9) / 12);
        const EIGHTH = 0.3;  // seconds: about 66 beats a minute, a lullaby
        let ctx = null, room = null, music = null, sfx = null, timer = null, musicOn = false;
        // Which sounds are played: on: those of the game, gift: those of the gifts and of the golden snowflake, fires
        const play_ = { on: true, gift: true, fires: true };
        const heard = kind => play_[kind || 'on'] && ctx && ctx.state === 'running';
        // One room (reverb) for everything; music and sounds each go in through their own volume
        function bus() {
            if (!ctx) ctx = new (window.AudioContext || window.webkitAudioContext)();
            if (room) return room;
            const out = room = ctx.createGain();
            out.gain.value = 0.22;
            // Reverb: a short decaying noise as the room
            const reverb = ctx.createConvolver(), length = ctx.sampleRate * 2.6, ir = ctx.createBuffer(2, length, ctx.sampleRate);
            for (let c = 0; c < 2; c++) {
                const data = ir.getChannelData(c);
                for (let i = 0; i < length; i++) { const k = 1 - i / length; data[i] = (Math.random() * 2 - 1) * k * k * k; }
            }
            reverb.buffer = ir;
            const wet = ctx.createGain(), dry = ctx.createGain(), tone = ctx.createBiquadFilter();
            wet.gain.value = 0.35; dry.gain.value = 0.75;
            tone.type = 'lowpass'; tone.frequency.value = 5200;
            out.connect(tone); tone.connect(dry); dry.connect(ctx.destination);
            if (!lite) tone.connect(reverb);  // the heaviest part of the sound
            reverb.connect(wet); wet.connect(ctx.destination);
            return out;
        }
        function channel() { const g = ctx.createGain(); g.connect(bus()); return g; }
        // Celesta-like note: a soft sine with a faint bell overtone, quick attack, long natural fade
        function celesta(freq, t, volume, dest) {
            [[1, 1, 1.6], [4, 0.06, 0.4]].forEach(([mult, level, fade]) => {
                const o = ctx.createOscillator(), g = ctx.createGain();
                o.frequency.value = freq * mult;
                g.gain.setValueAtTime(0.0001, t);
                g.gain.exponentialRampToValueAtTime(volume * level, t + 0.008);
                g.gain.exponentialRampToValueAtTime(0.0001, t + fade);
                o.connect(g); g.connect(dest);
                o.start(t); o.stop(t + fade + 0.05);
            });
        }
        // Warm pad: two slightly detuned triangles through a low-pass filter, slow in and out
        function pad(freq, t, length, volume) {
            const g = ctx.createGain(), f = ctx.createBiquadFilter();
            f.type = 'lowpass'; f.frequency.value = 900;
            g.gain.setValueAtTime(0.0001, t);
            g.gain.linearRampToValueAtTime(volume, t + 0.5);
            g.gain.setValueAtTime(volume, t + length - 0.4);
            g.gain.linearRampToValueAtTime(0.0001, t + length + 0.3);
            [-4, 4].forEach(cents => {
                const o = ctx.createOscillator();
                o.type = 'triangle';
                o.frequency.value = freq;
                o.detune.value = cents;
                o.connect(f);
                o.start(t); o.stop(t + length + 0.4);
            });
            f.connect(g); g.connect(music);
        }
        function play() {
            const start = ctx.currentTime + 0.2;
            let t = start;
            MELODY.forEach(([note, eighths]) => { celesta(hz(note), t, 0.32, music); t += eighths * EIGHTH; });
            BARS.forEach((chord, bar) => CHORDS[chord].forEach(n => pad(hz(n), start + bar * 6 * EIGHTH, 6 * EIGHTH, 0.035)));
            timer = setTimeout(() => { if (musicOn) play(); }, (t - ctx.currentTime + 3) * 1000);
        }
        // Santa's laugh: a recording, read once the sound is on
        let laugh = null, laughAsked = false;
        function readLaugh() {
            if (laughAsked || !root.dataset.hoho) return;
            laughAsked = true;
            fetch(root.dataset.hoho).then(r => (r.ok ? r.arrayBuffer() : Promise.reject(new Error('sound'))))
                .then(data => ctx.decodeAudioData(data)).then(buffer => { laugh = buffer; }).catch(() => { laughAsked = false; });
        }
        const SCALE = [523, 587, 659, 784, 880, 1047];  // C major pentatonic: in tune with the song
        return {
            get musicOn() { return musicOn; },
            get ready() { return !!ctx && ctx.state === 'running'; },
            // Browsers only let a page play audio after a first click or key: called then
            // Opening the sound of the computer takes a moment: done ahead, silent until the first click
            ready() { try { bus(); } catch (e) {} },
            wake() { bus(); if (ctx.state !== 'running') ctx.resume(); readLaugh(); },
            startMusic() {
                bus(); ctx.resume();
                if (musicOn) return;
                musicOn = true;
                music = channel();
                play();
            },
            stopMusic() {
                musicOn = false;
                clearTimeout(timer);
                if (music) { const m = music; m.gain.setTargetAtTime(0, ctx.currentTime, 0.15); setTimeout(() => m.disconnect(), 800); music = null; }
            },
            wants: play_,
            hoho() {
                if (!heard('gift') || !laugh) return;
                const voice = ctx.createBufferSource(), g = ctx.createGain();
                voice.buffer = laugh;
                g.gain.value = 1;
                voice.connect(g); g.connect(ctx.destination);  // straight out: the recording has its own room
                voice.start();
            },
            // Wrapping paper: short bursts of filtered noise
            rustle() {
                if (!heard('gift')) return;
                if (!sfx) sfx = channel();
                [0, 0.14, 0.26, 0.36, 0.45, 0.53].forEach((at, i) => {
                    const t = ctx.currentTime + at, length = 0.09, buffer = ctx.createBuffer(1, ctx.sampleRate * length, ctx.sampleRate);
                    const data = buffer.getChannelData(0);
                    for (let n = 0; n < data.length; n++) data[n] = (Math.random() * 2 - 1) * (Math.random() < 0.3 ? 1 : 0.25) * (1 - n / data.length);
                    const s = ctx.createBufferSource(), f = ctx.createBiquadFilter(), g = ctx.createGain();
                    s.buffer = buffer;
                    f.type = 'highpass'; f.frequency.value = 1800 + i * 350;
                    g.gain.value = 0.3 + i * 0.07;
                    s.connect(f); f.connect(g); g.connect(sfx);
                    s.start(t);
                });
            },
            // A big kiss: the lips part with a short pop
            smack() {
                if (!heard('gift')) return;
                if (!sfx) sfx = channel();
                [[0, 260, 1500, 0.09], [0.1, 900, 300, 0.12]].forEach(([at, from, to, length]) => {
                    const t = ctx.currentTime + at, o = ctx.createOscillator(), g = ctx.createGain();
                    o.frequency.setValueAtTime(from, t);
                    o.frequency.exponentialRampToValueAtTime(to, t + length);
                    g.gain.setValueAtTime(0.7, t);
                    g.gain.exponentialRampToValueAtTime(0.0001, t + length + 0.03);
                    o.connect(g); g.connect(sfx);
                    o.start(t); o.stop(t + length + 0.05);
                });
            },
            // The lid pops off, then a small tune: longer for the rare gifts
            unwrap(rare) {
                if (!heard('gift')) return;
                if (!sfx) sfx = channel();
                const t = ctx.currentTime, o = ctx.createOscillator(), g = ctx.createGain();
                o.frequency.setValueAtTime(180, t);
                o.frequency.exponentialRampToValueAtTime(720, t + 0.12);
                g.gain.setValueAtTime(0.6, t);
                g.gain.exponentialRampToValueAtTime(0.0001, t + 0.18);
                o.connect(g); g.connect(sfx);
                o.start(t); o.stop(t + 0.2);
                (rare ? [523, 659, 784, 1047, 784, 1047, 1319, 1568] : [659, 784, 1047, 1319]).forEach((f, i) => celesta(f, t + 0.1 + i * 0.1, 0.16, sfx));
            },
            ping(freq, volume, gift) {
                if (!heard(gift && 'gift')) return;
                if (!sfx) sfx = channel();
                const f = freq || SCALE[Math.floor(Math.random() * SCALE.length)];
                celesta(f, ctx.currentTime, volume || 0.1, sfx);
            },
            // A firework far away: a low, soft thud, then a few faint crackles. One every ten seconds for half an hour: barely there
            boom() {
                if (!heard('fires') || document.hidden) return;
                const now = ctx.currentTime, loud = 0.25, rustle = (seconds, shape) => {
                    const buffer = ctx.createBuffer(1, ctx.sampleRate * seconds, ctx.sampleRate), data = buffer.getChannelData(0), s = ctx.createBufferSource();
                    for (let n = 0; n < data.length; n++) data[n] = (Math.random() * 2 - 1) * shape(n / data.length);
                    s.buffer = buffer;
                    return s;
                };
                const through = (s, type, frequency, volume, at) => {
                    const f = ctx.createBiquadFilter(), g = ctx.createGain();
                    f.type = type; f.frequency.value = frequency; g.gain.value = volume * loud;
                    s.connect(f); f.connect(g); g.connect(ctx.destination);
                    s.start(at);
                    return f;
                };
                const thud = through(rustle(1.1, k => Math.min(1, k * 40) * (1 - k) ** 3.2), 'lowpass', 520, 0.55, now);
                thud.frequency.setValueAtTime(520, now); thud.frequency.exponentialRampToValueAtTime(110, now + 0.9);
                const o = ctx.createOscillator(), g = ctx.createGain();
                o.frequency.setValueAtTime(125, now); o.frequency.exponentialRampToValueAtTime(55, now + 0.35);
                g.gain.setValueAtTime(0.0001, now); g.gain.exponentialRampToValueAtTime(0.09 * loud, now + 0.015); g.gain.exponentialRampToValueAtTime(0.0001, now + 0.5);
                o.connect(g); g.connect(ctx.destination);
                o.start(now); o.stop(now + 0.55);
                through(rustle(1, k => (Math.random() < 0.004 * (1 - k) ? 1 : 0)), 'bandpass', 2600, 0.12, now + 0.25);
            },
        };
    })();
    // The menu of the gear: music, sounds of the game, of the gifts, of the fireworks, potato mode. All the sounds are on by
    // default (the choices are kept); the music starts at the first click or key on the page, since browsers block audio before
    const stored = key => { try { return localStorage.getItem(key); } catch (e) { return null; } };
    const keep = (key, value) => { try { localStorage.setItem(key, value ? '1' : '0'); } catch (e) {} };
    let musicWanted = stored('hgXmasMusic') !== '0';
    // Sounds cut before the three switches: all of them stay cut
    const SOUNDS = { on: 'hgXmasSfx', gift: 'hgXmasGifts', fires: 'hgXmasFires' };
    Object.entries(SOUNDS).forEach(([kind, key]) => { Sound.wants[kind] = (stored(key) ?? stored(SOUNDS.on)) !== '0'; });
    const musicButton = document.getElementById('xmMusic'), liteButton = document.getElementById('xmLite'), allButton = document.getElementById('xmMute');
    const soundButtons = [...document.querySelectorAll('[data-sound]')];
    const silent = () => !musicWanted && !Object.values(Sound.wants).some(Boolean);
    const showAll = () => {
        [[musicButton, musicWanted], [liteButton, lite], ...soundButtons.map(b => [b, Sound.wants[b.dataset.sound]])].forEach(([btn, on]) => btn?.setAttribute('aria-checked', String(on)));
        if (allButton) allButton.textContent = silent() ? T('Tout activer', 'Turn all on') : T('Tout couper', 'Mute all');
    };
    const setMusic = on => {
        musicWanted = on;
        keep('hgXmasMusic', on);
        Sound.wake();
        if (!on) Sound.stopMusic(); else if (!Sound.musicOn) Sound.startMusic();
    };
    const setSound = (kind, on) => { Sound.wants[kind] = on; Object.entries(SOUNDS).forEach(([k, key]) => keep(key, Sound.wants[k])); };
    musicButton?.addEventListener('click', () => { setMusic(!musicWanted); showAll(); });
    soundButtons.forEach(b => b.addEventListener('click', () => {
        const kind = b.dataset.sound;
        setSound(kind, !Sound.wants[kind]);
        Sound.wake();
        showAll();
        // How it sounds, when it comes back
        if (kind === 'fires') Sound.boom(); else Sound.ping(kind === 'gift' ? 1568 : 1047, 0.08, kind === 'gift');
    }));
    if (!silent()) setTimeout(() => (window.requestIdleCallback || setTimeout)(() => Sound.ready()), 2500);
    allButton?.addEventListener('click', () => {
        const on = silent();
        setMusic(on);
        Object.keys(SOUNDS).forEach(kind => setSound(kind, on));
        showAll();
    });
    liteButton?.addEventListener('click', () => {
        lite = !lite;
        keep('hgXmasLite', lite);
        root.classList.toggle('is-lite', lite);
        showAll();
    });
    (function options() {
        const open = document.getElementById('xmOptions'), box = document.getElementById('xmOptionsBox');
        if (!open || !box) return;
        const show = on => { box.hidden = !on; open.setAttribute('aria-expanded', String(on)); open.classList.toggle('is-on', on); };
        open.addEventListener('click', () => show(box.hidden));
        document.addEventListener('pointerdown', e => { if (!box.hidden && !box.contains(e.target) && !open.contains(e.target)) show(false); });
        document.addEventListener('keydown', e => { if (e.key === 'Escape' && !box.hidden) { show(false); open.focus(); } });
    })();
    if (musicButton) {
        const firstTouch = e => {
            if (e.target.closest && e.target.closest('#xmMusic, #xmMute')) return;  // that click sets the music itself
            Sound.wake();
            if (musicWanted && !Sound.musicOn) Sound.startMusic();
            ['pointerdown', 'keydown'].forEach(t => document.removeEventListener(t, firstTouch, true));
        };
        ['pointerdown', 'keydown'].forEach(t => document.addEventListener(t, firstTouch, true));
    }
    showAll();

    // ---- The game (open, signed in) ----
    const stateNode = document.getElementById('xmState');
    const button = document.getElementById('xmClick');
    // Reminder of the short forms under the badges, written by the same formatter as the figures of the game
    const unitsBox = document.getElementById('xmUnits');
    if (unitsBox) {
        const SUP = { 9: '⁹', 12: '¹²', 15: '¹⁵', 18: '¹⁸' };
        const NAMES = { 1e3: 'mille', 1e6: 'million', 1e9: 'milliard', 1e12: 'mille milliards', 1e15: 'million de milliards', 1e18: 'milliard de milliards' };
        unitsBox.innerHTML = [1e3, 1e6, 1e9, 1e12, 1e15, 1e18].map(v => `<div><dt>${HG.esc(short(v).replace(/^1\s?/, '') || short(v))}</dt>`
            + `<dd>${french ? `<b>${HG.esc(NAMES[v])}</b> · ` : ''}${v < 1e9 ? HG.esc(fmt.format(v)) : '10' + SUP[Math.log10(v)]}</dd></div>`).join('');
    }
    // The shared tooltip (upgrades and explanations); set up before the game part, which only runs for a player
    const tip = document.createElement('div');
    tip.className = 'xm-tip';
    tip.hidden = true;
    tip.setAttribute('role', 'tooltip');
    tip.dataset.cutSkip = '';  // rewritten often: corners.js leaves it alone
    document.body.appendChild(tip);
    // The explanations: a "?" next to a title, its text in the same tooltip (a tap opens / closes it on a phone)
    document.querySelectorAll('[data-info]').forEach(info => {
        info.addEventListener('mouseenter', () => tipShow(info));
        info.addEventListener('mouseleave', tipHide);
        info.addEventListener('focus', () => tipShow(info));
        info.addEventListener('blur', tipHide);
        info.addEventListener('click', e => {
            e.stopPropagation();
            if (tipItem === info && e.pointerType !== 'mouse') tipHide();
            else { tipShow(info); info.classList.add('is-open'); }
        });
    });
    document.addEventListener('click', () => { if (tipItem?.dataset.info || tipItem?.dataset.player) tipHide(); });
    window.addEventListener('scroll', () => { if (tipItem?.dataset.info || tipItem?.dataset.player) tipHide(); }, { passive: true });
    if (!stateNode || !button) return;
    let game = JSON.parse(stateNode.textContent);
    let pending = 0;        // clicks not sent yet
    let honeyPlan = () => {}, sledPlan = () => {};   // the honey rush, the New Year sled (after the bear)
    let letterPlan = () => {};  // the letter from Santa (end of the file)
    let predicted = 0;      // snowflakes added here since the last answer of the server
    let lastSync = performance.now();
    const el = id => document.getElementById(id);
    const items = [...document.querySelectorAll('.xm-item')];
    const hint = el('xmHint');

    // Shop tabs: upgrades up to level 100, bonuses bought once (a green dot when the other tab has something to buy)
    const shopTabs = [...document.querySelectorAll('[data-shop-tab]')];
    let shopTab = 'levels';
    shopTabs.forEach(btn => btn.addEventListener('click', () => {
        shopTab = btn.dataset.shopTab;
        shopTabs.forEach(b => { b.classList.toggle('is-active', b === btn); b.setAttribute('aria-selected', b === btn ? 'true' : 'false'); });
        items.forEach(item => { item.hidden = item.dataset.tab !== shopTab; });
        if (el('xmDuos')) el('xmDuos').hidden = shopTab !== 'duos';
    }));
    function shopDots() {
        shopTabs.forEach(btn => btn.classList.toggle('has-ready', items.some(i => i.dataset.tab === btn.dataset.shopTab && !i.disabled)));
    }

    function shown() {
        const seconds = frozen ? 0 : (performance.now() - lastSync) / 1000;
        return { flakes: game.flakes + predicted + game.per_second * seconds, total: game.total + predicted + game.per_second * seconds };
    }
    // Five times a second: only the figures that changed are written (no work for the browser otherwise)
    const setText = (node, text) => { if (node && node.textContent !== text) node.textContent = text; };
    // The shop is only worked out while it is on screen (on a phone it is often scrolled away); back in view, it catches up
    const shopList = document.querySelector('.xm-shop-list');
    let shopSeen = true;
    let shopDrawn = -Infinity;  // last time the shop was worked out
    if (shopList && 'IntersectionObserver' in window) {
        new IntersectionObserver(entries => {
            const seen = entries[0].isIntersecting;
            shopList.classList.toggle('is-off', !seen);
            if (seen && !shopSeen) { shopSeen = true; render(); }
            shopSeen = seen;
        }).observe(shopList);
    }
    const parts = items.map(item => ({ cost: item.querySelector('[data-cost]'), level: item.querySelector('[data-level]'), once: item.classList.contains('is-once'),
        what: item.querySelector('.xm-item-what'), total: item.querySelector('.xm-item-total'),
        ready: null, closed: performance.now() }));  // since when it can, or cannot, be bought
    // What the next purchase really adds (its levels, the tier growth and the multipliers owned), instead of the base value
    function gainText(key, kind, levels, n, base) {
        const next = ratesOf({ ...levels, [key]: (levels[key] || 0) + n });
        const click = kind === 'click' || kind === 'click_rate';
        const gain = click ? next.click - base.click : next.second - base.second;
        const shown = gain >= 10 ? big(gain) : fmtRate.format(gain);
        if (kind === 'click_rate') return T('+{n} par clic', '+{n} per click', { n: fmtPercent.format(upgOf(key).value * n) });
        return click ? T('+{n} par clic', '+{n} per click', { n: shown }) : T('+{n} /s', '+{n} /s', { n: shown });
    }
    // What the upgrade makes in all, as in its tooltip ("Makes now")
    function totalText(key, kind, levels, base) {
        if (!levels[key]) return T('Pas encore achetée', 'Not bought yet');
        if (kind === 'click_rate') return T('+{n} par clic', '+{n} per click', { n: fmtPercent.format(upgOf(key).value * levels[key]) }).replace('+', '');
        const without = ratesOf({ ...levels, [key]: 0 });
        const total = kind === 'click' ? base.click - without.click : base.second - without.second;
        const shown = total >= 10 ? big(total) : fmtRate.format(total);
        const text = kind === 'click' ? (total < 2 ? T('+{n} flocon par clic', '+{n} snowflake per click', { n: shown }) : T('+{n} flocons par clic', '+{n} snowflakes per click', { n: shown }))
            : total < 2 ? T('+{n} flocon/s', '+{n} snowflake/s', { n: shown }) : T('+{n} flocons/s', '+{n} snowflakes/s', { n: shown });
        return text.replace('+', '');  // a total, not a gain
    }
    // Buy one level, ten (all must be affordable), or as many as the snowflakes pay for
    const GROWTH = parseFloat(root.dataset.growth) || 1.14;
    const MAX_LEVEL = parseInt(root.dataset.maxLevel, 10) || 100;
    let buyMode = '1';
    try { buyMode = localStorage.getItem('hgXmasBuy') || '1'; } catch (e) {}
    const modeButtons = [...document.querySelectorAll('[data-buy-mode]')];
    function showMode() {
        modeButtons.forEach(b => { const on = b.dataset.buyMode === buyMode; b.classList.toggle('is-active', on); b.setAttribute('aria-pressed', on ? 'true' : 'false'); });
    }
    modeButtons.forEach(b => b.addEventListener('click', () => {
        buyMode = b.dataset.buyMode;
        try { localStorage.setItem('hgXmasBuy', buyMode); } catch (e) {}
        showMode();
        shopDrawn = -Infinity;  // another price: nobody waited for it
        render();
    }));
    showMode();
    const upgOf = key => UPG.find(u => u.key === key) || {};
    // Each upgrade has its price growth (the comet climbs much faster than the others)
    const maxOf = key => upgOf(key).max || MAX_LEVEL;
    // Some upgrades open with the level of another one, whatever the snowflakes (same rule as the server)
    const needMet = key => {
        const need = upgOf(key).need;
        return !need || (game.levels[key] || 0) > 0 || (game.levels[need[0]] || 0) >= need[1];
    };
    const costAt = (key, level) => {
        if (level >= maxOf(key)) return null;
        const { base, growth, soft } = upgOf(key), steep = soft ? Math.min(level, soft[0] - 1) : level;
        return Math.ceil(base * Math.pow(growth || GROWTH, steep) * Math.pow(soft ? soft[1] : 1, level - steep));
    };
    // { n levels, price } for the chosen mode
    function plan(key, level, price, flakes, once) {
        if (price == null || once || buyMode === '1') return { n: 1, price };
        let n = 0, total = 0;
        const top = maxOf(key), most = buyMode === '10' ? 10 : top;
        while (n < most && level + n < top) {
            const p = n === 0 ? price : costAt(key, level + n);
            if (buyMode === 'max' && n > 0 && total + p > flakes) break;
            total += p;
            n += 1;
            if (buyMode === 'max' && total > flakes) break;
        }
        return { n, price: total };
    }
    function render() {
        const now = shown();
        milestone(now.total);
        setNum(el('xmFlakes'), big(now.flakes), now.flakes);
        setNum(el('xmTotal'), big(now.total), now.total);
        // Play time goes on while the page is shown (the server counts the same between two syncs)
        if (game.play_seconds != null) {
            const played = game.play_seconds + (document.hidden || frozen ? 0 : Math.min(45, (performance.now() - lastSync) / 1000));
            setText(el('xmPlayTime'), played >= 60 ? playTime(played) : T('{m} min', '{m} min', { m: 0 }));
        }
        setNum(el('xmPerClick'), rate(game.per_click), game.per_click);
        setNum(el('xmPerSecond'), rate(game.per_second), game.per_second);
        if (!shopSeen) return;
        const base = ratesOf(game.levels), drawnAt = performance.now();
        const watched = drawnAt - shopDrawn < 1500;  // the shop was on screen just before: what opens now opens for real
        shopDrawn = drawnAt;
        items.forEach((item, index) => {
            const key = item.dataset.key;
            const price = game.costs[key];
            const level = game.levels[key] || 0;
            const part = parts[index];
            const want = plan(key, level, price, now.flakes, part.once);
            if (!part.once) {
                setText(part.total, totalText(key, item.dataset.kind, game.levels, base));
                if (price == null) setText(part.what, T('Niveau max', 'Max level'));
                else if (want.n) setText(part.what, gainText(key, item.dataset.kind, game.levels, want.n, base));
            }
            if (price == null) setNum(part.cost, part.once ? T('Acquis', 'Owned') : T('Max', 'Max'), 0);
            else setNum(part.cost, big(want.price), want.price);
            const open = needMet(key);
            // An upgrade far out of reach stays wrapped in garlands until the member gets close to it (the first three are always shown)
            const far = index > 2 && price != null && level === 0 && (upgOf(key).need ? !open : now.total < price * 0.25);
            // The level, the one after the purchase (x10, Max), and always the highest one of the upgrade
            setText(part.level, part.once || far ? '' : T('niv. {n}', 'lvl {n}', { n: level + (price != null && want.n > 1 ? '→' + (level + want.n) : '') + '/' + maxOf(key) }));
            item.classList.toggle('is-owned', price == null);
            const off = frozen || price == null || !open || now.flakes < want.price;
            if (item.disabled !== off) {
                item.disabled = off;
                // Since when it can be bought, only after a real wait (not one level after the other)
                part.ready = !off && watched && drawnAt - part.closed > 5000 ? drawnAt : null;
                if (off) part.closed = drawnAt;
            }
            item.classList.toggle('is-far', far);
        });
        shopDots();
    }
    // ---- The village: what the member bought, drawn as colored pixel sprites that move and produce ----
    // One copy per level (capped), elves walk, the sleigh crosses the sky, chimneys smoke, and every producer
    // shows the snowflakes it makes ("+N" rising from it).
    const PAL = { W: '#f4f8ff', w: '#c9dcf2', K: '#1b1b24', O: '#f97316', R: '#e5483a', r: '#a8322a', G: '#2fae62',
        g: '#1f7a45', Y: '#f5c542', y: '#c99a2e', B: '#7a4a2a', b: '#a8683c', S: '#f2c39b', L: '#6fb6ff', P: '#ff8ad8',
        C: '#9fe7ff', F: '#ffd27a', D: '#3b2a1a', N: '#26324d', M: '#e8eefc', m: '#b9c6e2', H: '#e5483a', h: '#a8322a', U: '#59617a', u: '#8f9ab8' };
    const SPRITES = {
        snowman: ['...KKKKK...', '...KKKKK...', '..RRRRRRR..', '...WWWWW...', '..WWKWKWW..', '..WWWOOWW..', '..WWWWWWW..',
            '.RRRRRRRRr.', '..WWWrWWW..', '.WWWWKWWWW.', 'WWWWWWWWWWW', 'WWWWWKWWWWW', '.WWWWWWWWW.', '..wwwwwww..'],
        elf: ['......YY.', '.....RR..', '....RRRR.', '...RRRRRR', '..SSSSSS.', '..SKSSKS.', '..SSSSSS.', '...GGGG..',
            '..GGYGGG.', '.SGGGGGGS', '...GGGG..', '...g..g..', '..KK..KK.'],
        fir_tree: ['......Y......', '.....YYY.....', '......G......', '.....GGG.....', '....GRGLG....', '.....GGG.....',
            '....GGGGG....', '...GGYGGPG...', '....GGGGG....', '...GGGGGGG...', '..GLGGGRGGG..', '.GGGGGGGGGGG.',
            '..GGYGGGLGG..', '.GGGGGGGGGGG.', 'GGGPGGGGGYGGG', '.....BBB.....', '.....BBB.....'],
        workshop: ['..........BB...', '.....WWWWWBBW..', '...WWWWWWWWWWW.', '..WWWWWWWWWWWWW', '.WWWWWWWWWWWWWW',
            '..bbbbbbbbbbbb.', '..bYYbbbbbbYYb.', '..bYYbbbbbbYYb.', '..bbbbbRRbbbbb.', '..bbbbbRRbbbbb.', '..bbbbbRRbbbbb.'],
        sleigh: ['R.............R', 'RR...........RR', '.RRRRRRRRRRRRR.', '.RRYRRRRRRRYRR.', '..RRRRRRRRRRR..', '...Y.......Y...',
            '.YYYYYYYYYYYYYY', 'Y..............'],
        fireplace: ['....R....', '...RFR...', '..RFFFR..', '..RFYFR..', '.RFYYYFR.', '.RFYWYFR.', '..RFFFR..', '.BBBBBBB.',
            'BB.BB.BBB'],
        hot_chocolate: ['.w.w.w..', '........', 'RRRRRR..', 'RWRWRRRR', 'RRRRRR.R', 'RRRRRRRR', 'RRRRRR..', '.rrrr...'],
        sky_hourglass: ['YYYYYYYYY', '.yCCCCCy.', '..yCCCy..', '...yFy...', '....y....', '...yWy...', '..yWWWy..', '.yWWWWWy.', 'YYYYYYYYY'],
        santa_gloves: ['.RRRR..', 'RRRRRR.', 'RRRRYRR', 'RRRYYYR', 'RRRRYR.', 'RRRRRR.', 'WWWWWW.', 'WWWWWW.'],
        winter_heart: ['..YYY.YYY..', '.YCCCYCCCY.', 'YCWWCCCCCLY', 'YCWCCWCCCLY', 'YCCCWWWCCLY', '.YCCCWCCLY.', '..YCCCCLY..', '...YCCLY...', '....YLY....', '.....Y.....'],
        bear: ['........WW........', '......HHHHH.......', '.....HHHHHHHH.....', '....WWWWWWWWWW....', '...bbbbbbbbbbbb...', '..bBbbbbbbbbbbBb..', '...bbbKbbbbKbbb...',
            '...bbbbSSSSbbbb...', '...bbbbSKKSbbbb...', '....bbbbSSbbbb....', '....HHHHHHHHHH....', '...bbbbbbbbbHHb...', '..bbbbSSSSSSHHbb..', '..bbbSSSSSSSSbbb..',
            '..bbbSSSSSSSSbbb..', '..bbbSSSSSSSSbbb..', '...bbbSSSSSSbbb...', '..bbbbb....bbbbb..', '..BBBBB....BBBBB..'],
        // Sitting on a heap of snow, with a halo
        divine_elf: ['.....YYYYYYYYY.....', '....Y.........Y....', '.....YYYYYYYYY.....', '.........Y.........', '........GGG........', '.......GGGGG.......', '......GGGGGGG......',
            '.....FFFFFFFFF.....', '..SS.SSSSSSSSS.SS..', '...SSSKKSSSKKSSS...', '.....SSSSSSSSS.....', '.....PSSKKKSSP.....', '......WWWWWWW......', '....GGGWWWWWGGG....',
            '...GGGGGWWWGGGGG...', '...GG.GGGWGGG.GG...', '...SS.YYYFYYY.SS...', '...WWGGGGGGGGGWW...', '.WWWWGGGWWWGGGWWWW.', 'WWWWWGGGWWWGGGWWWWW', 'WWWWWKKKWWWKKKWWWWW', 'wwwwKKKKwwwKKKKwwww'],
        divine_snowman: ['......YYYYYYYYY......', '.....Y.........Y.....', '......YYYYYYYYY......', '..........Y..........', '.......KKKKKKK.......',
            '.......KKKKKKK.......', '.......RRRRRRR.......', '.....KKKKKKKKKKK.....', '......WWWWWWWWW......', '......WWKWWWKWW......',
            '......WWWOOOWWW......', '......WKWWWWWKW......', '......WWKKKKKWW......', '.....RRRRRRRRRRR.....', '....WWWWRRWWWWWWW....',
            '.BBBWWWWRrWKWWWWWBBB.', 'B..WWWWWRRWWWWWWWW..B', '...WWWWWWWWKWWWWWW...', '..WWWWWWWWWWWWWWWWW..', '..WWWWWWWWWKWWWWWWW..',
            '..WWWWWWWWWWWWWWWWW..', '...wwwwwwwwwwwwwww...'],
        reindeer: ['..........D..D..D..', '..........DD.D.DD..', '...........DDDDD...', '..........bbbbbb...', '.........bbbbKbbb..',
            '.........bbbbbbbbR.', '..b......bbbbbbbb..', '.Wb.bbbbbbbGGG.....', '..bbbbbbbbbGYG.....', '..bbbbbbbbbbbb.....',
            '..bbbbbbbbbbbb.....', '..bbbSSSSSSbbb.....', '..bb.b....b.bb.....', '..b..b....b..b.....', '..D..D....D..D.....'],
        ice_queen: ['.....C..C..C.......', '.....CC.C.CC.......', '.....CCCCCCC....C..', '....wWWWWWWWw..CWC.', '....WWSSSSSWW...C..', '....WSSSSSSSW...y..',
            '....WSKSSSKSW...y..', '....WSSSSSSSW...y..', '....WWSSRSSWW...y..', '....WW.SSS.WW...y..', '...WWLLCCCLLWW..y..', '...WLLCCCCCLLSSSS..',
            '...WSLLCCCLLW...y..', '...WSLLLLLLLW...y..', '....SYYYYYYY....y..', '.....CLLLLLC....y..', '....CCLLLLLCC...y..', '....CLLLCLLLC...y..',
            '...CCLLLCLLLCC..y..', '...CLLLCCCLLLC..y..', '..CCLLLCCCLLLCC.y..', '..CLLLLCCCLLLLC.y..', '.WWWWWWWWWWWWWWWWW.', 'wwwwwwwwwwwwwwwwwww'],
        ice_king: ['....C..C..C.....L..', '....CC.C.CC....LWL.', '....CCCCCCC....LWL.', '....WWWWWWW....LWL.', '....WSSSSSW....LWL.', '....SKSSSKS....LWL.',
            '....SSSSSSS....LWL.', '....WWSRSWW....LWL.', '....WWWWWWW....LWL.', '..NNWWWWWWWNN..LWL.', '.NNLLWWWWWLLNN.LWL.', '.NLLLLWWWLLLLSYYYYY',
            '.NLLLLLWLLLLLSSSyy.', '.NSLLLLLLLLLNN..y..', '.NSYYYYYYYYYNN..Y..', '.NNLLLLLLLLLNN.....', '.NNLLLLLLLLLNN.....', '.NNNLLLNLLLNNN.....',
            '.NNNLLLNLLLNNN.....', '.NNNLLLNLLLNNN.....', '.NNNKKKNKKKNNN.....', 'NNNNKKKNKKKNNN.....', '.WWWWWWWWWWWWWWWWW.', 'wwwwwwwwwwwwwwwwwww'],
        cosmic_hourglass: ['..P.....C..', '.YYYYYYYYY.', '..yPPPPPy..', 'C..yPPPy..P', '....yFy....', 'P....y.....', '....yCy...C',
            '...yCWCy...', 'C.yCCWCCy.P', '.YYYYYYYYY.', '..C.....P..'],
        comet: ['..........CCC..', '.......CCCWWWC.', '...CCCLLLWWWWWC', 'LLLLLLLLLWWWWWC', '...CCCLLLWWWWWC', '.......CCCWWWC.', '..........CCC..'],
        north_star: ['....Y....', '....Y....', '...YYY...', 'YYYYFYYYY', '.YYYYYYY.', '..YYYYY..', '..YY.YY..', '.YY...YY.',
            '.Y.....Y.'],
        bells: ['...GRG...', '....y....', '...YYY...', '..YYYYY..', '..YYFYY..', '..YYYYY..', '.YYYYYYY.', 'YYYYYYYYY', '....r....'],
        mittens: ['.RRRR..', 'RRRRRR.', 'RRRRRRR', 'RRRRRRR', 'RRRRRR.', 'RRRRRR.', 'WWWWWW.', 'WWWWWW.'],
        scarf: ['RRRR', 'WWWW', 'RRRR', 'WWWW', 'RRRR', 'WWWW', 'RRRR', 'R.R.'],
        frost_gloves: ['.CCCC..', 'CCCCCC.', 'CCLCCCC', 'CCCCCCC', 'CCCCCC.', 'CCCCCC.', 'LLLLLL.', 'LLLLLL.'],
    };
    // Tiers of a repeatable upgrade (levels 25, 50, 75, 100 = max): a new color in the village and the shop, an
    // effect that grows (glow, sparkles, rainbow) and its production doubled by the server at each one.
    const TIER_AT = [25, 50, 75, 100];
    const TIERS = [null,
        { name: T('Améthyste', 'Amethyst'), main: '#b07cff', dark: '#7a4fd0' },
        { name: T('Or', 'Gold'), main: '#f5c542', dark: '#c99a2e' },
        { name: T('Diamant', 'Diamond'), main: '#6fb6ff', dark: '#3f86d6' },
        { name: T('Mythique', 'Mythic'), main: '#ff8ad8', dark: '#c95fae' }];
    // In % of its highest level for an upgrade that stops before level 100
    const tierLevels = key => TIER_AT.map(t => Math.ceil(t * (key ? maxOf(key) : 100) / 100));
    const tierOf = (level, key) => tierLevels(key).filter(t => level >= t).length;
    // Output of a level: x2 every 25 levels, spread over each level (same rule as the server)
    const boostOf = level => Math.pow(2, Math.min(level, 100) / 25);
    // Glow of each tier around the village sprites (color, blur in sprite pixels)
    const GLOW = [null, ['#b07cff', 1.2], ['#f5c542', 1.4], ['#6fb6ff', 1.6], ['#ff8ad8', 1.6]];
    // Letters of each sprite that take the tier color (main, dark)
    const ACCENT = { mittens: ['R', 'r'], snowman: ['R', 'r'], elf: ['G', 'g'], fir_tree: ['G', 'g'], workshop: ['b', 'B'],
        sleigh: ['R', 'r'], north_star: ['Y', 'y'], comet: ['L', 'C'], sky_hourglass: ['Y', 'y'],
        santa_gloves: ['R', 'r'], cosmic_hourglass: ['Y', 'y'], winter_heart: ['Y', 'y'], divine_elf: ['G', 'g'],
        divine_snowman: ['R', 'r'], reindeer: ['G', 'g'], ice_queen: ['Y', 'y'], ice_king: ['Y', 'y'] };
    // Second picture of the others: the snowman waves, the reindeer gallops, the staff of the queen and the sword of the king shine
    const SECOND = {
        divine_snowman: SPRITES.divine_snowman.map((row, y) => ({ 12: 'B.....WWKKKKKWW.....B', 13: '.B...RRRRRRRRRRR...B.', 14: '..BBWWWWRRWWWWWWWBB..', 15: '....WWWWRrWKWWWWW....', 16: '...WWWWWRRWWWWWWWW...' }[y] || row)),
        ice_queen: ['.....C..C..C....C..', '.....CC.C.CC..C.C.C', '.....CCCCCCC...CWC.', '....wWWWWWWWw.CWWWC', '....WWSSSSSWW..CWC.', '....WSSSSSSSW.C.C.C', '....WSKSSSKSW...C..', ...SPRITES.ice_queen.slice(7)],
        ice_king: ['....C..C..C...C.C.C', '....CC.C.CC....LCL.', '....CCCCCCC....LCL.', '....WWWWWWW....LCL.', '....WSSSSSW....LCL.', '....SKSSSKS....LCL.',
            '....SSSSSSS....LCL.', '....WWSRSWW....LCL.', '....WWWWWWW....LCL.', '..NNWWWWWWWNN..LCL.', '.NNLLWWWWWLLNN.LCL.', ...SPRITES.ice_king.slice(11)],
        reindeer: [...SPRITES.reindeer.slice(0, 12), '..bbbb....bbbb.....', '...bb......bb......', '...DD......DD......'],
    };
    function sprite(rows, px, key, level, shadow) {
        const width = Math.max(...rows.map(r => r.length));
        const t = TIERS[tierOf(level || 0, key)];
        const accent = t && ACCENT[key];
        const color = ch => (accent && ch === accent[0] ? t.main : accent && ch === accent[1] ? t.dark : PAL[ch]);
        const paths = {};
        const under = [];
        rows.forEach((row, y) => [...row].forEach((ch, x) => {
            if (!PAL[ch]) return;
            (paths[ch] = paths[ch] || []).push(`M${x} ${y}h1v1h-1z`);
            if (shadow) under.push(`M${x} ${y + 1}h1v1h-1z`);
        }));
        const body = Object.entries(paths).map(([ch, d]) => `<path fill="${color(ch)}" d="${d.join('')}"/>`).join('');
        if (!shadow) {
            return `<svg width="${width * px}" height="${rows.length * px}" viewBox="0 0 ${width} ${rows.length}" shape-rendering="crispEdges" aria-hidden="true">${body}</svg>`;
        }
        // Village sprites: the shadow and the glow of the tier are drawn in the picture, once (a CSS filter on
        // hundreds of moving sprites would be computed again at every frame)
        const m = 2;
        const glow = GLOW[tierOf(level || 0, key)];
        const halo = glow ? `<filter id="g" x="-50%" y="-50%" width="200%" height="200%"><feDropShadow dx="0" dy="0" stdDeviation="${glow[1]}" flood-color="${glow[0]}" flood-opacity="0.9"/></filter>` : '';
        return `<svg width="${(width + 2 * m) * px}" height="${(rows.length + 1 + 2 * m) * px}" viewBox="${-m} ${-m} ${width + 2 * m} ${rows.length + 1 + 2 * m}" aria-hidden="true">`
            + halo + `<path fill="#000" fill-opacity="0.3" d="${under.join('')}" shape-rendering="crispEdges"/>`
            + `<g shape-rendering="crispEdges"${glow ? ' filter="url(#g)"' : ''}>${body}</g></svg>`;
    }
    // Village copies: each sprite is drawn once as an image and shared by all its copies (hundreds of copies cost
    // one picture each instead of a whole SVG tree each)
    const spriteCache = new Map();
    function spriteImg(rows, px, key, level, variant) {
        const id = key + ':' + px + ':' + tierOf(level || 0, key) + ':' + (variant || '');
        let tag = spriteCache.get(id);
        if (!tag) {
            const svg = sprite(rows, px, key, level, true).replace('<svg ', '<svg xmlns="http://www.w3.org/2000/svg" ');
            const width = Math.max(...rows.map(r => r.length)) * px;
            tag = `<img class="xm-px" src="data:image/svg+xml,${encodeURIComponent(svg)}" width="${width + 4 * px}" height="${(rows.length + 5) * px}" alt="" draggable="false" decoding="async">`;
            spriteCache.set(id, tag);
        }
        return tag;
    }
    // Shop only: the two upgrades the village shows as effects (lights, northern lights)
    const SHOP_ONLY = {
        garlands: ['ggg.....ggg', '..gg...gg..', '....ggg....', '.R...Y...L.', 'RRR.YYY.LLL', '.R...Y...L.'],
        aurora: ['...........', '....CCC....', '..CCGGGPP..', '.CGG...PPL.', 'CG.......LL', 'G.........L'],
    };
    function spriteFit(rows, size, key, level) {
        const width = Math.max(...rows.map(r => r.length));
        return sprite(rows, size / Math.max(width, rows.length), key, level);
    }
    // Shop icons follow the tier of their upgrade, told beside its name
    function drawShopIcons() {
        document.querySelectorAll('.xm-item').forEach(item => {
            const key = item.dataset.key;
            const rows = SPRITES[key] || SHOP_ONLY[key];
            const level = game.levels[key] || 0;
            const tier = tierOf(level, key);
            if (rows && item.dataset.tierDrawn !== String(tier)) {
                item.querySelector('.xm-item-icon').innerHTML = spriteFit(rows, 30, key, level);
                item.dataset.tierDrawn = String(tier);
                item.className = item.className.replace(/\bt-\d\b/g, '').trim() + (tier ? ' t-' + tier : '');
            }
            const name = item.querySelector('[data-tier]');
            if (name) name.textContent = tier ? TIERS[tier].name : '';
        });
    }

    // How the village fills: one copy every `step` levels (up to `max`), on three rows of depth
    const LAYOUT = {
        // Up to 100 levels: nearly one copy a level, so a finished village is packed
        fir_tree: { step: 1, max: 70, layer: 'ground', px: 3, anim: 'twinkle' },
        workshop: { step: 2, max: 45, layer: 'ground', px: 3, anim: 'smoke' },
        snowman: { step: 1, max: 70, layer: 'ground', px: 3, anim: 'wobble' },
        elf: { step: 1, max: 90, layer: 'walk', px: 3, anim: 'walk' },
        sleigh: { step: 8, max: 12, layer: 'fly', px: 3, anim: 'fly' },
        mittens: { step: 25, max: 4, layer: 'line', px: 3, anim: 'swing', x: 5 },
        north_star: { step: 4, max: 25, layer: 'sky', px: 3, anim: 'twinkle' },
        comet: { step: 3, max: 14, layer: 'sky', px: 2, anim: 'twinkle' },
        sky_hourglass: { step: 4, max: 8, layer: 'sky', px: 2, anim: 'twinkle' },
        santa_gloves: { step: 3, max: 4, layer: 'line', px: 3, anim: 'swing', x: 82 },
        cosmic_hourglass: { step: 1, max: 5, layer: 'sky', px: 4, anim: 'twinkle' },
        winter_heart: { step: 1, max: 5, layer: 'sky', px: 4, anim: 'twinkle' },
        divine_elf: { step: 1, max: 1, layer: 'throne', px: 6, anim: 'breath', x: 17 },
        divine_snowman: { step: 1, max: 1, layer: 'throne', px: 6, anim: 'two', x: 83 },
        reindeer: { step: 1, max: 5, layer: 'herd', px: 4, anim: 'two' },
        ice_queen: { step: 1, max: 1, layer: 'throne', px: 6, anim: 'two', x: 43 },
        ice_king: { step: 1, max: 1, layer: 'throne', px: 6, anim: 'two', x: 58 },
        // Bonuses (bought once): big pieces of the scene, the scarf and the frost go on the hourglass itself
        fireplace: { step: 1, max: 1, layer: 'big', px: 6, anim: 'flicker', x: 80 },
        hot_chocolate: { step: 1, max: 1, layer: 'big', px: 6, anim: 'steam', x: 24 },
        bells: { copies: 6, layer: 'bell', px: 3, anim: 'swing' },
    };
    const UPG = JSON.parse((document.getElementById('xmUpgrades') || { textContent: '[]' }).textContent);
    const VALUE = Object.fromEntries(UPG.map(u => [u.key, u]));
    const scene = el('xmScene');
    // Stable pseudo-random spots (the same at each visit), spread over the whole width
    const rand = (key, i, salt) => {
        let h = 2166136261;
        for (const c of key + ':' + i + ':' + salt) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
        return ((h >>> 0) % 10000) / 10000;
    };
    // Five rows of depth on the snowy ground: the further back, the smaller
    // Bottoms in fractions of the snowy ground (its height follows the screen, see --xm-ground)
    const DEPTH = [{ bottom: 0.854, scale: 0.6, z: 1 }, { bottom: 0.677, scale: 0.72, z: 2 }, { bottom: 0.492, scale: 0.84, z: 3 },
        { bottom: 0.3, scale: 0.94, z: 4 }, { bottom: 0.1, scale: 1.05, z: 5 }];
    const onGround = (f, minus) => `calc(var(--xm-ground, 260px) * ${f}${minus ? ' - ' + minus + 'px' : ''})`;
    // Each kind keeps to its own band of rows (firs at the back, then houses, snowmen, elves in front), and inside
    // a row the order is the same: a fir never covers a house, a house never covers an elf
    const ROWS = { fir_tree: [0, 1, 2], workshop: [1, 2, 3], snowman: [2, 3, 4], elf: [2, 3, 4] };
    const ORDER = { fir_tree: 1, workshop: 2, snowman: 3, elf: 4 };
    const rowOf = (key, i, salt) => {
        const rows = ROWS[key] || [0, 1, 2, 3, 4];
        const n = rows[Math.floor(rand(key, i, salt) * rows.length)];
        return { ...DEPTH[n], z: (n + 1) * 10 + (ORDER[key] || 0) };
    };
    // Same thing for any depth of the ground (a sprite the member moved)
    const depthAt = (f, key) => ({ bottom: f, scale: 0.6 + (0.854 - f) * 0.597, z: Math.round(10 + (0.854 - f) * 53) + (ORDER[key] || 0) });
    let moved = {};  // what the member moved: key + number -> [left in %, depth on the ground, or top in % in the sky]
    try { moved = JSON.parse(localStorage.getItem('hgXmasMoved') || '{}') || {}; } catch (e) { /* private mode */ }
    function placeThing(thing, key, i, spot, level) {
        thing.dataset.n = i;
        const tier = tierOf(level, key);
        // Only the first copies of a kind are animated: hundreds of animated sprites would make the page stutter
        thing.className = `xm-thing l-${spot.layer} a-${spot.anim}${tier ? ' t-' + tier : ''}${i >= 10 ? ' is-calm' : ''}${i >= 14 ? ' is-more' : ''}`;
        if (key === 'workshop') {
            if (thing.dataset.lit == null) thing.dataset.lit = Math.random() < litShare() ? '1' : '0';
            thing.innerHTML = spriteImg(windows(thing.dataset.lit === '1'), spot.px, key, level, thing.dataset.lit);
        } else {
            thing.innerHTML = spriteImg(SPRITES[key], spot.px, key, level)
                + (SECOND[key] ? spriteImg(SECOND[key], spot.px, key, level, 'second') : '');
        }
        thing.dataset.tier = String(tier);
        if (spot.layer === 'ground') {
            // Where the member put it, else its own spot
            const put = moved[key + i];
            const row = put ? depthAt(put[1], key) : rowOf(key, i, 'row');
            thing.style.left = (put ? put[0] : 3 + rand(key, i, 'x') * 94) + '%';
            thing.style.bottom = onGround(row.bottom);
            thing.style.zIndex = row.z;
            thing.style.setProperty('--k', row.scale);
        } else if (spot.layer === 'walk') {
            thing.style.setProperty('--dur', (9 + rand(key, i, 'd') * 9) + 's');
            thing.style.animationDelay = (-rand(key, i, 'a') * 12) + 's';
            const lane = rowOf(key, i, 'lane');
            thing.style.bottom = onGround(lane.bottom, 14);
            thing.style.zIndex = lane.z;
            thing.style.setProperty('--k', lane.scale);
            thing.classList.toggle('is-back', i % 2 === 1);
        } else if (spot.layer === 'bell') {
            thing.style.left = [24, 31, 38, 62, 69, 76][i % 6] + '%';  // on both sides of the counter
            thing.style.animationDelay = (-i * 0.4) + 's';
        } else if (spot.layer === 'big') {
            thing.style.left = spot.x + '%';
            thing.style.bottom = '22px';
        } else if (spot.layer === 'throne') {  // at the back of the village, a little bigger at each level
            thing.style.left = spot.x + '%';
            thing.style.setProperty('--grow', 0.9 + level * 0.1);
        } else if (spot.layer === 'herd') {  // flies on its own (section 14): its place is only set once
            if (!thing.style.left) {
                thing.style.left = [22, 74, 38, 88, 10][i % 5] + '%';
                thing.style.top = [40, 34, 24, 48, 30][i % 5] + '%';
            }
            thing.classList.toggle('is-back', thing.dataset.back === '1');
        } else if (spot.layer === 'fly') {
            thing.style.top = (28 + (i * 7) % 30) + '%';
            thing.style.setProperty('--dur', (10 + i * 2.5) + 's');
            thing.style.animationDelay = (-i * 4) + 's';
        } else if (spot.layer === 'sky') {
            const x = rand(key, i, 'x') * 100;
            const put = moved[key + i];  // where the member put it, else its own spot
            thing.style.left = (put ? put[0] : x > 36 && x < 64 ? (x < 50 ? x - 16 : x + 16) : x) + '%';
            thing.style.top = (put ? put[1] : 4 + rand(key, i, 'y') * 34) + '%';
            thing.style.setProperty('--k', 0.6 + rand(key, i, 's') * 0.6);
            thing.style.animationDelay = (-rand(key, i, 'a') * 3) + 's';
        } else {
            thing.style.left = (spot.x + i * 4) + '%';
            thing.style.animationDelay = (-(i * 0.7) % 3) + 's';
        }
    }
    function drawScene(fresh) {
        if (!scene) return;
        let any = false;
        Object.entries(game.levels).forEach(([key, level]) => {
            if (!level) return;
            any = true;
            if (key === 'garlands') { scene.classList.add('has-garlands'); return; }
            if (key === 'aurora') {
                scene.classList.add('has-aurora');
                scene.dataset.auroraTier = String(tierOf(level));
                return;
            }
            const spot = LAYOUT[key];
            if (!spot || !SPRITES[key]) return;
            const want = spot.copies || Math.min(spot.max, Math.max(1, Math.ceil(level / spot.step)));
            const things = [...scene.querySelectorAll(`[data-thing="${key}"]`)];
            const tier = String(tierOf(level, key));
            things.forEach((thing, i) => { if (thing.dataset.tier !== tier && !thing.classList.contains('is-held')) placeThing(thing, key, i, spot, level); });
            for (let i = things.length; i < want; i++) {
                const thing = document.createElement('span');
                thing.dataset.thing = key;
                placeThing(thing, key, i, spot, level);
                scene.appendChild(thing);
                if (fresh === key) land(thing, spot);
            }
        });
        scene.classList.toggle('is-empty', !any);
        scene.classList.toggle('has-fireplace', (game.levels.fireplace || 0) > 0);
        root.classList.toggle('has-mittens', (game.levels.mittens || 0) > 0);
        drawHourglass();
        drawCursor();
        drawShopIcons();
    }
    // Scarf and frost gloves: drawn on the hourglass (same 25 x 36 grid as the sprite)
    const SCARF = { R: [[9, 16], [10, 16], [13, 16], [14, 16], [8, 17], [9, 17], [12, 17], [13, 17], [16, 17], [10, 18], [11, 18], [14, 18], [15, 18],
        [15, 20], [16, 21], [15, 23], [16, 24]], W: [[11, 16], [12, 16], [15, 16], [10, 17], [11, 17], [14, 17], [15, 17], [9, 18], [12, 18], [13, 18],
        [16, 18], [15, 19], [16, 20], [15, 21], [15, 22], [16, 23], [15, 24], [16, 25]] };
    const FROST = { C: [[3, 8], [4, 7], [4, 9], [5, 8], [20, 10], [21, 9], [21, 11], [22, 10], [3, 27], [4, 26], [4, 28], [5, 27], [20, 28], [21, 27],
        [21, 29], [22, 28], [8, 21], [17, 22]], W: [[4, 8], [21, 10], [4, 27], [21, 28], [6, 10], [19, 12], [6, 25], [19, 26]] };
    const layer = (cells, cls) => `<svg class="xm-hg-layer ${cls}" viewBox="0 0 25 36" shape-rendering="crispEdges" aria-hidden="true">`
        + Object.entries(cells).map(([ch, list]) => `<path fill="${PAL[ch]}" d="${list.map(([x, y]) => `M${x} ${y}h1v1h-1z`).join('')}"/>`).join('') + '</svg>';
    function drawHourglass() {
        const hg = el('xmHg');
        if (!hg) return;
        [['scarf', SCARF, 'xm-hg-scarf'], ['frost_gloves', FROST, 'xm-hg-frost']].forEach(([key, cells, cls]) => {
            const owned = (game.levels[key] || 0) > 0;
            const node = hg.querySelector('.' + cls);
            if (owned && !node) hg.insertAdjacentHTML('beforeend', layer(cells, cls));
            if (!owned && node) node.remove();
        });
    }
    // The mitten cursor takes the color of the Mittens tier
    let cursorTier = -1;
    function drawCursor() {
        const tier = tierOf(game.levels.mittens || 0);
        if (tier === cursorTier) return;
        cursorTier = tier;
        const t = TIERS[tier];
        const main = t ? t.main : '#e5483a', dark = t ? t.dark : '#5a1712';
        const rows = ['....dddd........', '...drrrrd.......', '..drrrrrrd......', '..drrrrrrd.dd...', '..drrrrrrddrrd..', '..drrrrrrrrrrd..',
            '..drrrrrrrrrd...', '..drrrrrrrrd....', '..drrrrrrrrd....', '..drrrrrrrrd....', '.dwwwwwwwwwwd...', '.dwwwwwwwwwwd...', '..dddddddddd....'];
        const fill = { d: dark, r: main, w: '#f4f8ff' };
        const paths = Object.entries(fill).map(([k, c]) => `<path fill="${c}" d="${rows.flatMap((r, y) => [...r].map((ch, x) => (ch === k ? `M${x} ${y}h1v1h-1z` : ''))).join('')}"/>`).join('');
        const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32" viewBox="0 0 16 16" shape-rendering="crispEdges">${paths}</svg>`;
        root.style.setProperty('--xm-cursor', `url("data:image/svg+xml,${encodeURIComponent(svg)}") 9 3, pointer`);
    }

    // A tier reached: a toast and a burst of its color
    const seenTiers = {};
    function tierCheck() {
        Object.entries(game.levels).forEach(([key, level]) => {
            const tier = tierOf(level, key);
            if (seenTiers[key] != null && tier > seenTiers[key] && VALUE[key]) {
                showToast(T('{name} : palier {tier} !', '{name}: {tier} tier!', { name: VALUE[key].name, tier: TIERS[tier].name }), TIERS[tier].main);
            }
            seenTiers[key] = tier;
        });
    }

    // Production made visible: every 1.2 s a producer sends its share of the snowflakes up ("+N")
    const AUTO_MULT = () => ['bells', 'garlands', 'fireplace'].reduce((m, k) => m * ((game.levels[k] || 0) ? VALUE[k].value : 1), 1) * (game.duo_mult || 1) * (game.pact_x ?? 1);
    // Each producer shows, now and then, the snowflakes it made ("+N" next to it): every elf, every tree…
    const nextPop = new WeakMap();
    let lastBell = 0;
    // The scene is out of view (scrolled to the shop or the ranking): its animations pause and nothing pops
    let sceneSeen = true;
    if (scene && 'IntersectionObserver' in window) {
        new IntersectionObserver(entries => {
            sceneSeen = entries[0].isIntersecting;
            scene.classList.toggle('is-off', !sceneSeen);
        }).observe(scene);
    }
    const replay = (node, frames, ms) => { if (node && node.animate) node.animate(frames, { duration: ms, easing: 'ease-in-out' }); };
    setInterval(() => {
        if (!scene || document.hidden || frozen || covered || !sceneSeen || reduceMotion || !game.per_second) return;
        const now = performance.now();
        const live = scene.getElementsByClassName('xm-made').length;
        if (live > (lite ? 10 : 70)) return;  // enough on screen at once
        // Read phase: which producers pop now, and where they are
        const copies = {};
        const due = [];
        for (const thing of scene.getElementsByClassName('xm-thing')) {
            const key = thing.dataset.thing;
            copies[key] = (copies[key] || 0) + 1;
            const u = VALUE[key];
            if (!u || u.kind !== 'auto' || due.length > 12) continue;
            if (!nextPop.has(thing)) { nextPop.set(thing, now + Math.random() * 4000); continue; }
            if (now < nextPop.get(thing)) continue;
            const every = 3000 + Math.random() * 3000;
            nextPop.set(thing, now + every);
            due.push({ thing, u, every });
        }
        if (!due.length) return;
        const sbox = scene.getBoundingClientRect();
        const mult = AUTO_MULT();
        due.forEach(d => { d.box = d.thing.getBoundingClientRect(); });
        // Write phase
        const frag = document.createDocumentFragment();
        due.forEach(({ thing, u, every, box }) => {
            const level = game.levels[u.key] || 0;
            const share = u.value * level * boostOf(level) * mult * (every / 1000) / (copies[u.key] || 1);
            const pop = document.createElement('span');
            pop.className = 'xm-made';
            pop.textContent = '+' + (share >= 10 ? big(share) : fmtRate.format(share));
            pop.style.left = (box.left - sbox.left + box.width / 2) + 'px';
            pop.style.top = (box.top - sbox.top) + 'px';
            pop.style.fontSize = (0.6 + parseFloat(thing.style.getPropertyValue('--k') || 1) * 0.25) + 'rem';
            pop.addEventListener('animationend', () => pop.remove(), { once: true });
            setTimeout(() => pop.remove(), 1600);  // in case the animation never ran
            frag.appendChild(pop);
        });
        scene.appendChild(frag);
        // Bells ring with the production (a chime at most every 2 s)
        const bells = scene.getElementsByClassName('l-bell');
        if (bells.length) {
            replay(bells[Math.floor(Math.random() * bells.length)].firstElementChild,
                [{ transform: 'rotate(0)' }, { transform: 'rotate(18deg)' }, { transform: 'rotate(-18deg)' }, { transform: 'rotate(0)' }], 500);
            if (now - lastBell > 2000) { Sound.ping(1319, 0.04); lastBell = now; }
        }
    }, 300);
    // North star: shooting stars, more often with more stars
    (function shoot() {
        const stars = scene ? scene.querySelectorAll('[data-thing="north_star"], [data-thing="comet"], [data-thing="sky_hourglass"], [data-thing="cosmic_hourglass"]').length : 0;
        if (stars && !frozen && !root.classList.contains('is-stars') && !document.hidden && !covered && sceneSeen && !reduceMotion && !lite) {
            const s = document.createElement('i');
            s.className = 'xm-shoot';
            s.style.left = (40 + Math.random() * 55) + '%';
            s.style.top = (5 + Math.random() * 25) + '%';
            scene.appendChild(s);
            setTimeout(() => s.remove(), 1200);
        }
        setTimeout(shoot, stars ? 7000 / stars : 4000);
    })();

    // Milestones: a toast when the total passes 100 (the participant badge), 1 000, 10 000…
    const toast = el('xmToast');
    const MILESTONES = [100, 1e3, 1e4, 1e5, 1e6, 1e7, 1e8, 1e9, 1e10];
    let lastTotal = null;
    function showToast(text, color, calm, ms) {
        toast.textContent = text;
        toast.style.background = color || '';
        toast.hidden = false;
        toast.classList.remove('is-in'); void toast.offsetWidth; toast.classList.add('is-in');
        clearTimeout(toast._t);
        toast._t = setTimeout(() => { toast.hidden = true; }, ms || 3500);
        Sound.ping(calm ? 880 : 1568, calm ? 0.08 : 0.14);
        if (!calm) bigBurst();
    }
    // "While you were away": what the village made alone (the server sends it after 5 minutes or more)
    function showAway(away) {
        if (!away || !(away.gained > 0)) return;
        showToast(T('Pendant ton absence ({d}), ton village a récolté {n} flocons !', 'While you were away ({d}), your village collected {n} snowflakes!',
            { d: duration(away.seconds), n: big(away.gained) }), '#2b6cb0', true, 6500);
    }
    // Kept now: the first sync replaces the game before the message shows
    const firstAway = game.away;
    if (firstAway) setTimeout(() => showAway(firstAway), 900);
    function milestone(total) {
        if (lastTotal != null) {
            const passed = MILESTONES.filter(m => lastTotal < m && total >= m).pop();
            if (passed) {
                showToast(passed === 100
                    ? T('Badge « Participant » assuré ! Continue pour le top 5.', 'Participant badge secured! Keep going for the top 5.')
                    : T('{n} flocons récoltés !', '{n} snowflakes collected!', { n: big(passed) }));
            }
        }
        lastTotal = total;
    }

    function apply(data) {
        if (!data || frozen) return;
        if (data.status === 'closed') { freeze(data); return; }
        if (data.flakes == null) return;
        game = data;
        // The server counted everything sent: what stays on top of its answer is the clicks not sent yet
        predicted = data.click_room ? pending * data.per_click : 0;
        goldPlan(data);
        giftPlan(data);
        starPlan(data);
        haloPlan(data);
        ballPlan(data);
        treePlan(data);
        letterPlan(data);
        drawBear();
        honeyPlan(data);
        sledPlan(data);
        if (bellRing) bellRing.plan(data);
        drawDuos();
        if (data.snowball) giantBall(data.snowball);
        if (data.away) showAway(data.away);
        lastSync = performance.now();
        if (data.place != null || data.players != null) {
            el('xmPlace').textContent = data.place ? fmt.format(data.place) : '–';
            el('xmPlayers').textContent = fmt.format(data.players || 0);
        }
        drawScene(apply.fresh);
        haloShow(haloKey);  // after the scene: its new copies wear it too
        tierCheck();
        apply.fresh = null;
        render();
    }
    function post(url, body) {
        return fetch(url, {
            method: 'POST',
            credentials: 'same-origin',
            headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': root.dataset.csrf },
            body: JSON.stringify(body),
        }).then(seeBuild).then(r => {
            if (r.status === 401) { location.reload(); throw new Error('login'); }
            if (!r.ok && r.status !== 400 && r.status !== 409) throw new Error('http ' + r.status);
            return r.json();
        });
    }

    // Clicks: counted at once, sent every 3 seconds (and when the page is left)
    // The requests to the server go one after the other: a purchase never crosses a sync, and the answers are
    // applied in the order they were asked. The clicks of a request that fails are kept for the next one.
    let chain = Promise.resolve();
    let inFlight = 0;
    gameBusy = () => inFlight > 0;
    function queue(task) {
        inFlight += 1;
        const run = chain.then(task);
        chain = run.catch(() => {}).finally(() => { inFlight -= 1; });
        return run;
    }
    // How the clicks of this sending were made, in sums: keyboard, same spot as the one before, pauses between them (ms)
    let hand = null, lastHit = null;
    const made = e => (!e.isTrusted || navigator.webdriver ? 'script' : e.detail === 0 ? 'key' : 'hand');
    function noteHit(e) {
        hand = hand || { n: 0, fake: 0, keys: 0, still: 0, gaps: 0, sum: 0, sq: 0 };
        const by = made(e), gap = lastHit ? e.timeStamp - lastHit.t : 0;
        hand.n += 1;
        if (by === 'script') hand.fake += 1;
        else if (by === 'key') hand.keys += 1;
        else if (lastHit && lastHit.x === e.clientX && lastHit.y === e.clientY) hand.still += 1;
        if (gap > 0 && gap < 1000) { hand.gaps += 1; hand.sum += gap; hand.sq += gap * gap; }
        lastHit = { t: e.timeStamp, x: e.clientX, y: e.clientY };
    }
    // What was caught, how, and how long after it showed up
    const catchOf = (e, shown) => ({ ms: Math.round(performance.now() - shown), by: made(e) });
    function sendClicks() {
        const clicks = pending, how = hand;
        pending = 0;
        hand = null;
        return post('/sablier-enneige/sync', { clicks, potato: lite, hand: how }).then(data => {
            if (!data || data.flakes == null) throw new Error('sync');
            return { data, clicks };
        }).catch(error => { pending += clicks; throw error; });
    }
    function sync(force) {
        if (frozen || inFlight || (!pending && !force)) return;
        queue(() => sendClicks().then(({ data, clicks }) => {
            apply(data);
            // The server keeps at most 10 clicks per second (20 during a bonus), the bear's included
            if (data && data.click_room && data.accepted != null && data.accepted < clicks) {
                hint.hidden = false;
                hint.textContent = T('Doucement ! Au-delà de 10 clics par seconde (20 pendant un bonus), ours compris, les clics ne comptent pas.', 'Easy! Beyond 10 clicks per second (20 during a bonus), the bear’s included, clicks do not count.');
                clearTimeout(hint._t);
                hint._t = setTimeout(() => { hint.hidden = true; }, 4000);
            }
        })).catch(() => {});
    }
    setInterval(() => sync(false), 3000);
    setInterval(() => { if (!document.hidden) sync(true); }, 30000);  // production, place and "online", even without clicking
    // Hidden: the clicks go now. Shown again: a sync right away, so the member is back online in the ranking
    document.addEventListener('visibilitychange', () => sync(!document.hidden));
    window.addEventListener('pagehide', () => {
        if (!pending || frozen) return;
        fetch('/sablier-enneige/sync', {
            method: 'POST', credentials: 'same-origin', keepalive: true,
            headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': root.dataset.csrf },
            body: JSON.stringify({ clicks: pending }),
        });
    });

    // The hourglass squashes under the click (Web Animations: no forced layout, unlike restarting a CSS class)
    const hgSprite = button.querySelector('.xm-sprite');
    function hit() {
        if (reduceMotion || !hgSprite || !hgSprite.animate) return;
        hgSprite.animate([{ transform: 'none' }, { transform: 'scale(0.94) rotate(-2deg)' }, { transform: 'none' }], { duration: 180, easing: 'ease' });
    }
    function burst(x, y, amount) {
        if (reduceMotion) return;
        if (amount) {
            const plus = document.createElement('span');
            plus.className = 'xm-plus';
            plus.textContent = '+' + big(amount);
            plus.style.left = x + 'px';
            plus.style.top = y + 'px';
            button.appendChild(plus);
            setTimeout(() => plus.remove(), 900);
        }
        for (let i = 0; i < 5; i++) {
            const f = document.createElement('i');
            f.className = 'xm-flake c' + (i % 4);
            f.style.left = x + 'px';
            f.style.top = y + 'px';
            f.style.setProperty('--dx', (Math.random() * 120 - 60) + 'px');
            f.style.setProperty('--dy', (-40 - Math.random() * 80) + 'px');
            button.appendChild(f);
            setTimeout(() => f.remove(), 800);
        }
    }
    // Clicking fast shows the clicks of the last second (CPS); every 50 clicks the hourglass spins with a big burst
    const combo = el('xmCombo');
    const recent = [];
    let sessionClicks = 0;
    // Position of the hourglass, measured again only after a scroll or a resize (reading it after each click's
    // changes made the browser lay out the whole page again, which stuttered while scrolling)
    let hgBox = null;
    const hourglassBox = () => hgBox || (hgBox = button.getBoundingClientRect());
    window.addEventListener('scroll', () => { hgBox = null; }, { passive: true });
    window.addEventListener('resize', () => { hgBox = null; });
    function bigBurst() {
        if (reduceMotion) return;
        const box = button.getBoundingClientRect();
        for (let i = 0; i < 16; i++) {
            const f = document.createElement('i');
            f.className = 'xm-flake c' + (i % 4);
            f.style.left = box.width / 2 + 'px';
            f.style.top = box.height / 2 + 'px';
            const angle = (i / 16) * Math.PI * 2;
            f.style.setProperty('--dx', Math.cos(angle) * 150 + 'px');
            f.style.setProperty('--dy', Math.sin(angle) * 150 + 'px');
            button.appendChild(f);
            setTimeout(() => f.remove(), 800);
        }
    }
    button.addEventListener('click', e => {
        if (frozen) return;
        const t = performance.now();
        noteHit(e);
        recent.push(t);
        while (recent.length && t - recent[0] > 1000) recent.shift();
        if (recent.length >= 4) {
            combo.textContent = recent.length + ' CPS';
            combo.classList.add('is-on');
            combo.classList.toggle('is-off', !clicksPay());  // grey: the bear already fills the limit
            combo.style.setProperty('--heat', Math.min(1, recent.length / 15));
            clearTimeout(combo._t);
            combo._t = setTimeout(() => combo.classList.remove('is-on'), 700);
        }
        sessionClicks += 1;
        clickReact(recent.length);
        const mug = scene && scene.querySelector('[data-thing="hot_chocolate"]');
        if (mug) replay(mug.firstElementChild, [{ transform: 'none' }, { transform: 'translateY(-4px) rotate(-6deg)' }, { transform: 'none' }], 250);
        if (sessionClicks % 50 === 0 && !reduceMotion) {
            button.classList.remove('is-spin'); void button.offsetWidth; button.classList.add('is-spin');
            bigBurst();
            Sound.ping(1319, 0.12);
        } else {
            Sound.ping(null, 0.06);
        }
        pending += 1;
        const pays = clicksPay();
        if (pays) predicted += game.per_click;
        else bearHint();
        const box = hourglassBox();
        const x = e.clientX ? e.clientX - box.left : box.width / 2;
        const y = e.clientY ? e.clientY - box.top : box.height / 2;
        burst(x, y, pays ? game.per_click : 0);
        hit();
        render();
    });

    const buying = new Map();  // purchases on their way, by upgrade
    items.forEach((item, index) => item.addEventListener('click', e => {
        if (item.disabled || frozen) return;
        const key = item.dataset.key, once = item.classList.contains('is-once');
        const amount = once ? 1 : buyMode === 'max' ? 'max' : Number(buyMode);
        // The button stays active while the server answers, so that purchases can follow each other: a few wait their
        // turn (a single one for "Max" and for what is bought once)
        const waiting = buying.get(key) || 0;
        if (waiting >= (once || amount === 'max' ? 1 : 4)) return;
        buying.set(key, waiting + 1);
        const ready = parts[index].ready, by = made(e), ms = ready == null ? null : Math.round(performance.now() - ready);
        parts[index].ready = null;
        // Pending clicks first, so the server counts them before the purchase
        queue(() => (pending ? sendClicks().then(({ data }) => apply(data)) : Promise.resolve())
            .then(() => (waiting && plan(key, game.levels[key] || 0, game.costs[key], shown().flakes, once).price > shown().flakes ? null
                : post('/sablier-enneige/buy', { key, amount, by, ms }))))
            .finally(() => { buying.set(key, buying.get(key) - 1); })
            .then(data => {
                if (data) apply.fresh = key;
                apply(data);
                if (tipItem === item) tipShow(item);  // the figures of the next one, at once
                if (data && !data.error) {
                    Sound.ping(1047, 0.12);
                    setTimeout(() => Sound.ping(1568, 0.1), 120);
                    item.classList.remove('is-bought');
                    void item.offsetWidth;
                    item.classList.add('is-bought');
                }
            })
            .catch(() => render());
    }));

    // =============================================================================================================
    // A living village: day and night, lit windows, smoke, snowfall that grows with the production, wind, Santa,
    // snowball fights, purchases that land from the sky, and the golden snowflake.
    // =============================================================================================================
    const play = el('xmPlay');
    const later = (min, max) => min + Math.random() * (max - min);
    const pick = list => list[Math.floor(Math.random() * list.length)];
    const ofKind = key => (scene ? [...scene.querySelectorAll(`[data-thing="${key}"]`)] : []);
    const busy = () => !scene || frozen || covered || document.hidden || !sceneSeen || reduceMotion;
    // Added on top of what the sprite already does (its place, its size, its walk)
    const nudge = (node, frames, ms, easing) => {
        if (!node || !node.animate) return null;
        try { return node.animate(frames, { duration: ms, easing: easing || 'ease-out', composite: 'add' }); } catch (e) { return null; }
    };

    // ---- 1. Day and night, at Paris time: the sky changes, the moon or the sun shows, windows light up at dusk ----
    const SUN = ['...Y.Y...', 'Y..YYY..Y', '.YYFFFYY.', '.YFFFFFY.', 'YYFFFFFYY', '.YFFFFFY.', '.YYFFFYY.', 'Y..YYY..Y', '...Y.Y...'];
    const MOON = ['...MMM...', '..MMMm...', '.MMMm....', 'MMMm.....', 'MMMm.....', 'MMMm.....', '.MMMm....', '..MMMm...', '...MMM...'];
    const sky = document.createElement('span');
    sky.className = 'xm-celestial';
    if (scene) scene.appendChild(sky);
    let phase = '';
    function parisHour() {
        try {
            const parts = new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/Paris', hour: 'numeric', minute: 'numeric', hour12: false }).formatToParts(new Date());
            const get = type => parseInt((parts.find(p => p.type === type) || {}).value || '0', 10);
            return get('hour') % 24 + get('minute') / 60;
        } catch (e) { return new Date().getHours(); }
    }
    function litShare() { return { night: 0.9, dusk: 0.75, dawn: 0.5, day: 0.2 }[phase] ?? 0.8; }
    function windows(lit) { return lit ? SPRITES.workshop : SPRITES.workshop.map(r => r.replace(/Y/g, 'N')); }
    function dayTime() {
        if (!scene) return;
        const h = parisHour();
        const now = h < 6 || h >= 20 ? 'night' : h < 8.5 ? 'dawn' : h < 17 ? 'day' : 'dusk';
        if (now === phase) return;
        phase = now;
        scene.dataset.time = phase;
        sky.innerHTML = sprite(phase === 'day' || phase === 'dawn' ? SUN : MOON, 5, 'sky', 0);
        ofKind('workshop').forEach(house => setLit(house, Math.random() < litShare()));
    }
    function setLit(house, lit) {
        if (house.dataset.lit === (lit ? '1' : '0')) return;
        house.dataset.lit = lit ? '1' : '0';
        house.innerHTML = spriteImg(windows(lit), LAYOUT.workshop.px, 'workshop', game.levels.workshop || 0, house.dataset.lit);
    }
    dayTime();
    setInterval(dayTime, 60000);

    // ---- 2. Windows that go on and off, chimneys that smoke in turns (all the houses, not only the first ten) ----
    setInterval(() => {
        if (busy()) return;
        const houses = ofKind('workshop');
        if (!houses.length || lite) return;
        const house = pick(houses);
        setLit(house, Math.random() < litShare());
        for (let i = 0; i < Math.min(3, houses.length); i++) {
            const h = pick(houses);
            if (h.classList.contains('is-puff')) continue;
            h.classList.add('is-puff');
            setTimeout(() => h.classList.remove('is-puff'), 2400);
        }
    }, 1100);

    // ---- 3. Snowfall that grows with the production (a few flakes at first, a blizzard at the end), and wind ----
    const snowCv = document.createElement('canvas');
    snowCv.className = 'xm-snowfall';
    snowCv.setAttribute('aria-hidden', 'true');
    if (scene) scene.appendChild(snowCv);
    const pen = snowCv.getContext && snowCv.getContext('2d');
    const flakes = [];
    let wind = 0, windTarget = 0, snowRun = false;
    // Toy held with the mouse (section 12). While it is an hourglass of the sky, the snow falls upwards
    let grip = null, flow = 1;
    const HOURGLASSES = ['sky_hourglass', 'cosmic_hourglass'];
    const mouse = { x: 0, y: 0, vx: 0, vy: 0 };  // over the game: it pushes the falling snow (section 13)
    function snowSize() { snowCv.width = scene.clientWidth; snowCv.height = scene.clientHeight; }
    function snowWanted() { return Math.round(Math.min(260, 25 + 30 * Math.log10(1 + (game.per_second || 0)))); }
    function newFlake(top) {
        const size = Math.random() < 0.15 ? 4 : Math.random() < 0.5 ? 3 : 2;
        return { x: Math.random() * snowCv.width, y: top ? -10 : Math.random() * snowCv.height, s: size,
            v: 0.4 + size * 0.25 + Math.random() * 0.4, sway: Math.random() * 6.28, a: 0.45 + Math.random() * 0.5 };
    }
    function snowFrame() {
        if (frozen) { snowRun = false; return; }  // the last flakes stay where they are
        if (busy() || lite || !pen) { snowRun = false; flakes.length = 0; return; }
        const want = snowWanted();
        while (flakes.length < want) flakes.push(newFlake(false));
        if (flakes.length > want) flakes.length = want;
        wind += (windTarget - wind) * 0.03;
        pen.clearRect(0, 0, snowCv.width, snowCv.height);
        pen.fillStyle = '#ffffff';
        mouse.vx *= 0.86;
        mouse.vy *= 0.86;
        const pushes = Math.abs(mouse.vx) + Math.abs(mouse.vy) > 0.5;
        flow += ((grip && grip.toy && HOURGLASSES.includes(grip.toy.key) ? -2 : 1) - flow) * 0.06;
        for (const f of flakes) {
            if (pushes) {
                const near = 1 - Math.hypot(f.x - mouse.x, f.y - mouse.y) / 90;
                if (near > 0) { f.x += mouse.vx * near; f.y += mouse.vy * near; }
            }
            f.sway += 0.02;
            f.y += f.v * flow;
            if (flow < 0 && f.y < -8) f.y = snowCv.height + 4;
            f.x += Math.sin(f.sway) * 0.35 + wind * (0.6 + f.s * 0.2);
            if (f.y > snowCv.height + 6) Object.assign(f, newFlake(true));
            if (f.x > snowCv.width + 8) f.x = -6; else if (f.x < -8) f.x = snowCv.width + 6;
            pen.globalAlpha = f.a;
            pen.fillRect(Math.round(f.x), Math.round(f.y), f.s, f.s);
        }
        pen.globalAlpha = 1;
        requestAnimationFrame(snowFrame);
    }
    // The village is frozen: flakes caught in the air
    function snowStill() {
        if (!pen || lite) return;
        pen.fillStyle = '#ffffff';
        for (let i = 0; i < snowWanted(); i++) {
            const f = newFlake(false);
            pen.globalAlpha = f.a * 0.8;
            pen.fillRect(Math.round(f.x), Math.round(f.y), f.s, f.s);
        }
        pen.globalAlpha = 1;
    }
    function snowGo() { if (!snowRun && !busy() && !lite && pen) { snowRun = true; requestAnimationFrame(snowFrame); } }
    if (scene && pen) {
        snowSize();
        if ('ResizeObserver' in window) new ResizeObserver(() => { snowSize(); if (frozen) snowStill(); }).observe(scene);
        setInterval(snowGo, 1000);
        snowGo();
    }

    // ---- 4. The village answers your clicks: elves hop, firs shiver, a big burst of snowCv on a long combo ----
    let lastWave = 0, lastNod = 0;
    function clickReact(streak) {
        if (busy()) return;
        const elves = ofKind('elf');
        const divine = scene.querySelectorAll('.l-throne');
        if (divine.length && performance.now() - lastNod > 700) {
            lastNod = performance.now();
            divine.forEach(one => nudge(one, [{ transform: 'translateY(0)' }, { transform: 'translateY(5px) rotate(2deg)' }, { transform: 'translateY(0)' }], 420, 'ease-in-out'));
        }
        if (elves.length) nudge(pick(elves), [{ transform: 'translateY(0)' }, { transform: 'translateY(-14px)' }, { transform: 'translateY(0)' }], 360);
        const now = performance.now();
        if (streak >= 8 && now - lastWave > 1500 && !lite) {
            lastWave = now;
            elves.sort(() => Math.random() - 0.5).slice(0, 14).forEach((elf, i) => setTimeout(() =>
                nudge(elf, [{ transform: 'translateY(0)' }, { transform: 'translateY(-20px)' }, { transform: 'translateY(0)' }], 420), i * 40));
            ofKind('fir_tree').sort(() => Math.random() - 0.5).slice(0, 12).forEach(tree =>
                nudge(tree, [{ transform: 'rotate(0)' }, { transform: 'rotate(-5deg)' }, { transform: 'rotate(4deg)' }, { transform: 'rotate(0)' }], 600, 'ease-in-out'));
        }
        if (streak === 10 || streak === 15) {
            bigBurst();
            for (let i = 0; i < 40; i++) {
                const f = newFlake(false);
                f.x = snowCv.width / 2 + (Math.random() - 0.5) * 200;
                f.y = snowCv.height * 0.45 + (Math.random() - 0.5) * 120;
                f.v = 0.6 + Math.random() * 1.6;
                flakes.push(f);
            }
        }
    }

    // ---- 5. What you buy lands from the sky: a parachute, a bounce, a puff of snowCv ----
    function land(thing, spot) {
        if (reduceMotion || !thing.animate) { thing.classList.add('is-new'); setTimeout(() => thing.classList.remove('is-new'), 700); return; }
        if (spot.layer !== 'ground' && spot.layer !== 'walk' && spot.layer !== 'big') {
            thing.classList.add('is-new');
            setTimeout(() => thing.classList.remove('is-new'), 700);
            return;
        }
        const height = scene.clientHeight;
        const chute = document.createElement('i');
        chute.className = 'xm-chute';
        thing.appendChild(chute);
        const fall = nudge(thing, [{ transform: `translateY(${-height * 0.7}px)`, offset: 0 }, { transform: 'translateY(-6px)', offset: 0.82 },
            { transform: 'translateY(4px)', offset: 0.9 }, { transform: 'translateY(0)', offset: 1 }], 1500, 'cubic-bezier(.35,.05,.6,1)');
        const done = () => {
            chute.remove();
            const puff = document.createElement('i');
            puff.className = 'xm-puff';
            puff.style.left = thing.style.left || '50%';
            puff.style.bottom = thing.style.bottom || '30px';
            puff.style.zIndex = '99';
            scene.appendChild(puff);
            setTimeout(() => puff.remove(), 700);
            Sound.ping(784, 0.06);
        };
        if (fall) fall.onfinish = done; else done();
    }

    // ---- 6. Gusts of wind now and then: firs bend together, the snowCv flies sideways ----
    (function gust() {
        setTimeout(() => {
            if (!busy()) {
                const side = Math.random() < 0.5 ? -1 : 1;
                windTarget = 3.2 * side;
                scene.dataset.gust = side > 0 ? 'right' : 'left';
                if (!lite) scene.classList.add('is-gust');
                setTimeout(() => { windTarget = 0; scene.classList.remove('is-gust'); }, 3800);
            }
            gust();
        }, later(35000, 75000));
    })();

    // ---- 7. Santa flies over the village now and then, with his reindeer, and snow falls from his sleigh. He passes
    // in silence, except when he brings a gift (section 10): then he says "Ho ho ho!" ----
    const SLEIGH = ['......WRRR........', '.....RRRRRR.......', '.....WWWWWW.......', '.....SSKSSS.......', '.....WWWWWW.......',
        '..YY.RRRRRRR......', '..YYRRRRRRRR....R.', 'RRRRRRRRRRRRRRRRR.', 'RRYRRRRRRRRRRYRR..', '.RRRRRRRRRRRRRR...', '..Y..........Y....',
        'YYYYYYYYYYYYYYYYYY'];
    const DEER = ['.........D.D.', '..........DD.', '........bbbb.', '........bbbbR', 'bbbbbbbbbbb..', 'bbbbbbbbbb...',
        '.bbbbbbbbb...', '.b.b....b.b..', '.D.D....D.D..'];
    const SANTA = (() => {
        const rows = SLEIGH.map(r => r + '..');
        [0, 1, 2].forEach(n => {
            rows.forEach((row, y) => {
                const d = y - 3 >= 0 && y - 3 < DEER.length ? DEER[y - 3] : '.'.repeat(13);
                rows[y] = row + (y === 6 ? 'yy' : '..') + d;
            });
        });
        return rows;
    })();
    let santaHtml = null;
    let santaFlying = false;
    // letGo: drops the gift when the sleigh is over x (fraction of the scene). On the clock, not on what is drawn:
    // a slow device still gets its gift in time
    function santaFly(letGo, x) {
        if (santaFlying) return false;
        santaFlying = true;
        santaHtml = santaHtml || sprite(SANTA, 4, 'santa', 0);
        const ride = document.createElement('span');
        ride.className = 'xm-santa';
        ride.innerHTML = santaHtml + (letGo ? `<b class="xm-santa-say">${HG.esc(T('Ho ho ho !', 'Ho ho ho!'))}</b>` : '');
        ride.style.top = later(14, 30) + '%';
        scene.appendChild(ride);
        const w = scene.clientWidth;
        const trip = ride.animate([{ transform: `translate(${-260}px, 0)` }, { transform: `translate(${w * 0.25}px, -18px)` },
            { transform: `translate(${w * 0.5}px, 6px)` }, { transform: `translate(${w * 0.75}px, -12px)` },
            { transform: `translate(${w + 60}px, 0)` }], { duration: 9000, easing: 'linear' });
        if (letGo) {
            Sound.hoho();
            const stops = [-260, w * 0.25, w * 0.5, w * 0.75, w + 60], at = x * w - 30;
            const leg = Math.max(0, stops.findIndex((p, i) => at < (stops[i + 1] ?? Infinity)));
            setTimeout(() => letGo((ride.offsetTop + ride.offsetHeight) / scene.clientHeight),
                9000 / 4 * (leg + (at - stops[leg]) / (stops[leg + 1] - stops[leg])));
        }
        setTimeout(() => { santaFlying = false; }, 9500);
        const drop = setInterval(() => {
            const box = ride.getBoundingClientRect(), sbox = scene.getBoundingClientRect();
            for (let i = 0; i < 4; i++) {
                const f = newFlake(false);
                f.x = box.left - sbox.left + 20 + Math.random() * 40;
                f.y = box.bottom - sbox.top;
                flakes.push(f);
            }
        }, 200);
        trip.onfinish = () => { clearInterval(drop); ride.remove(); };
        return true;
    }
    (function santa(first) {
        setTimeout(() => {
            if (!busy() && (game.per_second || 0) > 0) santaFly();
            santa(false);
        }, first ? later(20000, 40000) : later(100000, 200000));
    })(true);

    // ---- 8. Snowball fights between the elves ----
    const front = el('xmFront');
    function smallPuff(x, y, layer) {
        const puff = document.createElement('i');
        puff.className = 'xm-puff is-small';
        puff.style.left = x + 'px';
        puff.style.top = y + 'px';
        (layer || scene).appendChild(puff);
        setTimeout(() => puff.remove(), 600);
    }
    function tossBall(x0, y0, x1, y1, ms, hit) {
        const ball = document.createElement('i');
        ball.className = 'xm-ball';
        ball.style.left = x0 + 'px';
        ball.style.top = y0 + 'px';
        scene.appendChild(ball);
        const lift = 40 + Math.abs(x1 - x0) * 0.25;
        ball.animate([0, 0.25, 0.5, 0.75, 1].map(t => ({ transform: `translate(${(x1 - x0) * t}px, ${(y1 - y0) * t - lift * 4 * t * (1 - t)}px)` })),
            { duration: ms, easing: 'linear' }).onfinish = () => { ball.remove(); smallPuff(x1, y1); hit(); };
    }
    setInterval(() => {
        if (busy()) return;
        const elves = ofKind('elf');
        if (elves.length < 4) return;
        const from = pick(elves), to = pick(elves);
        if (from === to) return;
        const sbox = scene.getBoundingClientRect(), a = from.getBoundingClientRect(), b = to.getBoundingClientRect();
        const x0 = a.left - sbox.left + a.width / 2, y0 = a.top - sbox.top + a.height * 0.3;
        const x1 = b.left - sbox.left + b.width / 2, y1 = b.top - sbox.top + b.height * 0.3;
        if (Math.abs(x1 - x0) < 40 || Math.abs(x1 - x0) > 420) return;
        tossBall(x0, y0, x1, y1, 650, () => {
            nudge(to, [{ transform: 'translateY(0)' }, { transform: 'translateY(-10px) rotate(8deg)' }, { transform: 'translateY(0)' }], 380);
        });
        nudge(from, [{ transform: 'rotate(0)' }, { transform: 'rotate(-10deg)' }, { transform: 'rotate(0)' }], 250);
    }, 1300);

    // ---- 9. The golden snowflake: the server says when it falls; catch it for a minute of production ----
    const ICE_FLAKE = ['....C....', '.C..C..C.', '..C.C.C..', '...CCC...', 'CCCCWCCCC', '...CCC...', '..C.C.C..', '.C..C..C.', '....C....'];
    const GOLD = ['....Y....', '.Y..Y..Y.', '..Y.Y.Y..', '...FFF...', 'YYYFWFYYY', '...FFF...', '..Y.Y.Y..', '.Y..Y..Y.', '....Y....'];
    let goldAt = null, goldWindow = 15, goldNode = null, boostEnd = 0, boostX = 3, clickEnd = 0, clickX = 1, boostSynced = true, ballEnd = 0, haloEnd = 0;
    function goldPlan(data) {
        if (data && data.golden_in != null) {
            goldAt = performance.now() + data.golden_in * 1000;
            goldWindow = data.golden_window || goldWindow;
        }
        if (data && data.boost_left != null) boostEnd = performance.now() + data.boost_left * 1000;
        if (data && data.boost_x) boostX = data.boost_x;
        if (data && data.clicks_left > 0) { clickEnd = performance.now() + data.clicks_left * 1000; clickX = data.click_x; }
    }
    // While the boost lasts: a golden pill with the seconds left, and the whole game glows gold
    const boostPill = el('xmBoost');
    setInterval(() => {
        if (frozen) return;
        const left = Math.ceil((boostEnd - performance.now()) / 1000);
        const clicks = Math.ceil((clickEnd - performance.now()) / 1000);
        const ball = Math.ceil((ballEnd - performance.now()) / 1000);
        const halo = Math.ceil((haloEnd - performance.now()) / 1000);
        root.classList.toggle('is-boost', left > 0 || clicks > 0 || ball > 0);  // a halo only lights its own upgrade
        const on = left > 0 || clicks > 0 || ball > 0 || halo > 0;
        if (!boostPill) return;
        boostPill.hidden = !on;
        if (on) {
            boostSynced = false;
            setText(boostPill.querySelector('b'), [left > 0 ? T('Tout ×{x} pendant {s} s', 'Everything ×{x} for {s} s', { x: boostX, s: left }) : '',
                clicks > 0 ? T('Clics ×{x} pendant {s} s', 'Clicks ×{x} for {s} s', { x: clickX, s: Math.min(game.bonus_seconds || 60, clicks) }) : '',
                ball > 0 ? T('Bal des glaces : production +100 % pendant {s} s', 'Ice ball: production +100% for {s} s', { s: ball }) : '',
                halo > 0 ? T('{name} : production ×2 pendant {s} s', '{name}: production ×2 for {s} s', { name: (VALUE[haloKey] || {}).name, s: halo }) : ''].filter(Boolean).join(' · '));
        } else if (!boostSynced) {
            boostSynced = true;  // the boost is over: the server gives the normal figures back
            sync(true);
        }
    }, 250);
    goldPlan(game);
    function goldDrop() {
        if (!play || frozen || covered || goldNode || goldAt == null || document.hidden) return;
        const now = performance.now();
        const left = goldAt + goldWindow * 1000 - now;
        if (now < goldAt || left < 2500) return;
        goldNode = document.createElement('button');
        goldNode.type = 'button';
        goldNode.className = 'xm-golden';
        goldNode.setAttribute('aria-label', T('Attraper le flocon doré', 'Catch the golden snowflake'));
        goldNode.innerHTML = sprite(GOLD, 5, 'gold', 0);
        goldNode.style.left = later(8, 86) + '%';
        goldNode.style.setProperty('--fall', (left - 800) + 'ms');
        goldNode.style.setProperty('--drop', Math.round(play.clientHeight * 0.72) + 'px');
        play.appendChild(goldNode);
        Sound.ping(1568, 0.1, true);
        setTimeout(() => Sound.ping(2093, 0.08, true), 150);
        const node = goldNode, shown = performance.now();
        const gone = setTimeout(() => { if (goldNode === node) { node.remove(); goldNode = null; } }, left - 600);
        node.addEventListener('click', e => {
            const how = catchOf(e, shown);
            clearTimeout(gone);
            node.disabled = true;
            node.classList.add('is-caught');
            queue(() => sendClicks().then(({ data }) => apply(data))
                .then(() => post('/sablier-enneige/golden', how)))
                .then(data => {
                    if (data && !data.error) {
                        apply(data);
                        if (data.coal) { showToast(T('Du charbon ! Le Père Noël ne donne rien aux méchants lutins.', 'Coal! Santa gives nothing to naughty elves.'), '#b9c6e2', true, 5000); return; }
                        bigBurst();
                        [0, 120, 240, 360].forEach((d, i) => setTimeout(() => Sound.ping([1047, 1319, 1568, 2093][i], 0.1, true), d));
                    } else if (data) {
                        apply(data);
                    }
                })
                .catch(() => {})
                .finally(() => { setTimeout(() => node.remove(), 400); goldNode = null; });
        });
    }
    setInterval(goldDrop, 500);

    // ---- 10. Santa's gift: the server says when he drops it; it falls from the sleigh and waits on the snow ----
    const GIFT = ['..YY...YY..', '.Y..Y.Y..Y.', '..YYYYYYY..', 'RRRRYYYRRRR', 'RRRRYYYRRRR', 'rrrrYYYrrrr', '.RRRYYYRRR.', '.RRRYYYRRR.', '.RRRYYYRRR.', '.rrrYYYrrr.'];
    const RARE_DEER = ['Y.Y....Y.Y', 'YYY....YYY', '..YY..YY..', '...YYYY...', '..YYYYYY..', '.FKYYYYKF.', '..YYYYYY..', '..FFFFFF..', '..FFRRFF..', '...FRRF...'];
    const SANTA_HEAD = ['...RRRRRR..', '..RRRRRRRR.', '.RRRRRRRRRR', '.RRRRRRR.WW', '.WWWWWWWWWW', '.WWWWWWWWW.', '..SSSSSSS..', '..SKSSSKS..', '.WSSSRSSSW.', '.WWWWWWWWW.', '.WWWRRRWWW.', '..WWWWWWW..', '...WWWWW...'];
    let giftAt = null, giftWindow = 75, giftNode = null, giftComing = false;
    function giftPlan(data) {
        if (!data || data.gift_in == null) return;
        giftAt = performance.now() + data.gift_in * 1000;
        giftWindow = data.gift_window || giftWindow;
    }
    giftPlan(game);
    // What a gift holds, told to the member: picture, name, what they get, and what it means
    const PRIZES = [GOLD, SPRITES.mittens, GIFT, RARE_DEER, SPRITES.sky_hourglass];
    const COAL = ['...UUUU...', '..UuuUUUU.', '.UuuUUUKUU', 'UuUUUUuKUU', 'UUUKUuuUUK', 'UKKUUUUUKK', '.KKKUUUKK.', '..KKKKKK..'];
    function prizeOf(g) {
        if (g.kind === 'coal') {
            return { rows: COAL, look: 'ice', name: T('Du charbon', 'Coal'), got: T('Rien du tout', 'Nothing at all'),
                why: T('Le Père Noël n’offre plus rien aux méchants lutins. Relis sa lettre pour signer le pacte.', 'Santa no longer gives anything to naughty elves. Read his letter again to sign the pact.') };
        }
        const got = T('Flocons : +{n}', 'Snowflakes: +{n}', { n: big(g.gained) });
        if (g.kind === 'clicks') {
            return { rows: SPRITES.mittens, look: 'red', name: T('Frénésie', 'Frenzy'), got: T('Clics ×{x} pendant {s} s', 'Clicks ×{x} for {s} s', { x: g.value, s: game.bonus_seconds || 60 }),
                why: T('Clique vite sur le sablier : chaque clic te rapporte {x} fois plus, et {n} s de ta production !', 'Click the hourglass fast: each click gives you {x} times more, and {n} s of your production!', { x: g.value, n: fmt2.format(game.click_worth) }) };
        }
        if (g.kind === 'emoji') {
            return { rows: RARE_DEER, look: 'myth', rare: true, name: T('Renne doré', 'Golden reindeer'), got: T('Émoji rare débloqué', 'Rare emoji unlocked'),
                why: T('Il t’attend dans les émojis de la discussion. On ne le trouve que dans les cadeaux !', 'It is waiting in the chat emoji. It is only found in gifts!') };
        }
        if (g.kind === 'shared') {
            return { rows: GIFT, look: 'green', name: T('Cadeau partagé', 'Shared gift'), got,
                why: T('Tu reçois 1 min de ta production, et chaque joueur en ligne reçoit 1 min de la sienne grâce à toi.', 'You get 1 min of your production, and every player online gets 1 min of theirs thanks to you.') };
        }
        if (g.kind === 'more_gifts') {
            return { rows: GIFT, look: 'green', name: T('Hotte bien remplie', 'A full sack'), got: T('+50 % de cadeaux', '+50% gifts'),
                why: T('Jusqu’à minuit, le Père Noël lâche des cadeaux plus souvent. Ça se cumule avec tes duos !', 'Until midnight, Santa drops gifts more often. It stacks with your duos!') };
        }
        if (g.kind === 'more_golden') {
            return { rows: GOLD, look: 'gold', name: T('Pluie dorée', 'Golden rain'), got: T('+50 % de flocons dorés', '+50% golden snowflakes'),
                why: T('Jusqu’à minuit, les flocons dorés tombent plus souvent. Ouvre l’œil !', 'Until midnight, golden snowflakes fall more often. Keep an eye out!') };
        }
        if (g.kind === 'longer_golden') {
            return { rows: SPRITES.sky_hourglass, look: 'ice', name: T('Magie prolongée', 'Lasting magic'), got: T('Bonus doré +50 % plus long', 'Golden boost 50% longer'),
                why: T('Jusqu’à minuit, l’effet d’un flocon doré dure {s} s au lieu de {t} s.', 'Until midnight, a golden snowflake lasts {s} s instead of {t} s.', { s: Math.round(g.value), t: Math.round(g.value / 1.5) }) };
        }
        if (g.kind === 'kiss') {
            return { rows: LIPS, look: 'red', rare: true, name: T('Gros bisou !', 'A big kiss!'), got: T('Émoji bisou débloqué', 'Kiss emoji unlocked'),
                why: T('Le Père Noël te fait un gros bisou, car tu as été sage cette année !', 'Santa gives you a big kiss, because you have been good this year!') };
        }
        if (g.kind === 'santa') {
            return { rows: SANTA_HEAD, look: 'red', rare: true, name: T('Père Noël', 'Santa Claus'), got: T('Émoji exclusif débloqué', 'Exclusive emoji unlocked'),
                why: T('Il t’attend dans les émojis de la discussion. Il ne se gagne que le 25 décembre !', 'It is waiting in the chat emoji. It can only be won on 25 December!') };
        }
        const jackpot = g.value >= 10;
        return { rows: jackpot ? SPRITES.sky_hourglass : GOLD, look: jackpot ? 'gold' : 'ice', rare: jackpot, got,
            name: jackpot ? T('Jackpot !', 'Jackpot!') : g.value >= 5 ? T('Gros cadeau', 'Big gift') : g.value >= 3 ? T('Beau cadeau', 'Nice gift') : T('Petit cadeau', 'Small gift'),
            why: T('Tu reçois d’un coup ce que ton village produit en {m} min.', 'You get at once what your village makes in {m} min.', { m: g.value }) };
    }
    // The gift opens over the village, the shop and the ranking stay in reach: it shakes, the lid flies off, the prizes roll in the light and stop on the
    // one won, then its name and what it does. answer: promise of the gift the server gave (null: too late)
    // series (the gifts of the tree): no roll, the button opens the next one; { next: its text, late: message when nothing was given }.
    // Resolves to true when the member asked for the next one
    const LIPS = ['..RRR.RRR..', '.RRRRRRRRR.', 'RRRRRRRRRRR', 'RRrrrrrrrRR', '.RRRRRRRRR.', '..RRRRRRR..', '....RRR....'];
    const HEART = ['.RR.RR.', 'RWRRRRR', 'RRRRRRR', '.RRRRR.', '..RRR..', '...R...'];
    const SANTA_BIG = ['.........RRRRRR.........', '.......RRRRRRRRRR.......', '......RRRRRRRRRRRRR.....', '.....RRRRRRRRRRRrrRR....', '....RRRRRRRRRRRRRrrRR...', '....RRRRRRRRRRRRRRrWWW..', '...WWWWWWWWWWWWWWWWWWWW.', '...WWWWWWWWWWWWWWWWWWWW.', '...wwwwwwwwwwwwwwwwwWWW.', '....WSSSSSSSSSSSSSSW....', '....WSWWWSSSSSSWWWSW....', '....WSSSSSSSSSSSSSSW....', '...WWSSKKSSSSSSKKSSWW...', '...WWSSKKSSSSSSKKSSWW...', '...WWSPPSSSRRSSSPPSWW...', '...WWWPPSSRRRRSSPPWWW...', '..WWWWWWWWWRRWWWWWWWWW..', '..WWWWWWWWWWWWWWWWWWWW..', '..WWWWWWwrrrrrrwWWWWWW..', '..WWWWWWWwrrrrwWWWWWWW..', '...WWWWWWWWWWWWWWWWWW...', '...WWWWWWWWWWWWWWWWWW...', '.RRRWWWWWWWWWWWWWWWWRRR.', 'RRRRRWWWWWWWWWWWWWWRRRRR', 'RRRRRRWWWWWWWWWWWWRRRRRR', 'RRRRRRRRwWWWWWWwRRRRRRRR'];
    const SANTA_POUT = SANTA_BIG.map((row, y) => ({ 12: '...WWSSSSSSSSSSSSSSWW...', 13: '...WWSKKKSSSSSSKKKSWW...', 16: '..WWWWWWWWWWWWWWWWWWWW..', 17: '..WWWWWWWWWWWWWWWWWWWW..', 18: '..WWWWWWWWwRRwWWWWWWWW..', 19: '..WWWWWWWWRRRRWWWWWWWW..', 20: '...WWWWWWWRrrRWWWWWWW...', 21: '...WWWWWWWwRRwWWWWWWW...' }[y] || row));
    // The joke of the last gift: Santa comes out of the box, walks up to the screen, closes his eyes and leaves a big
    // kiss on it, with hearts. Everybody sees it, reduced motion too: it is what the gift holds
    async function santaKiss(box) {
        const wait = ms => new Promise(done => setTimeout(done, ms));
        const view = document.createElement('div');
        view.className = 'xm-kiss';
        view.innerHTML = `<span class="xm-kiss-santa">${sprite(SANTA_BIG, 9, 'kiss', 0)}${sprite(SANTA_POUT, 9, 'kiss', 0)}</span><span class="xm-kiss-mark">${sprite(LIPS, 16, 'kiss', 0)}</span><b>${HG.esc(T('SMACK !', 'MWAH!'))}</b>`;
        box.appendChild(view);
        const santa = view.firstElementChild, move = (frames, duration, easing) => santa.animate(frames, { duration, easing: easing || 'linear', fill: 'forwards' });
        Sound.hoho();
        // Six steps, each one closer, swaying from one foot to the other
        const steps = [0.12, 0.2, 0.32, 0.46, 0.62, 0.8, 1];
        move(steps.map((s, i) => ({ transform: `translateY(${i % 2 ? -10 : 0}px) scale(${s}) rotate(${i === 6 ? 0 : i % 2 ? 5 : -5}deg)`, opacity: i ? 1 : 0 })), 2300);
        await wait(2700);
        view.classList.add('is-pout');
        move([{ transform: 'scale(1)' }, { transform: 'scale(0.92) rotate(-4deg)' }], 350, 'ease-out');
        await wait(550);
        move([{ transform: 'scale(0.92) rotate(-4deg)' }, { transform: 'scale(2.5)' }], 260, 'ease-in');
        await wait(260);
        Sound.smack();
        view.classList.add('is-smack');
        for (let i = 0; i < (lite ? 8 : 18); i++) {
            const h = document.createElement('i');
            h.innerHTML = sprite(HEART, pick([3, 4, 6]), 'kiss', 0);
            h.style.setProperty('--dx', later(-260, 260) + 'px');
            h.style.setProperty('--dy', later(-280, -90) + 'px');
            h.style.animationDelay = later(0, 0.5) + 's';
            view.appendChild(h);
        }
        await wait(700);
        view.classList.remove('is-pout');
        view.classList.add('is-back');
        move([{ transform: 'scale(2.5)' }, { transform: 'scale(1)' }], 450, 'ease-out');
        await wait(1300);
        move([{ transform: 'scale(1)', opacity: 1 }, { transform: 'scale(0.75)', opacity: 0 }], 350);
        await wait(350);
        view.classList.add('is-done');
    }
    function openChest(answer, title = T('Cadeau du Père Noël', 'Santa’s gift'), series = null) {
        const box = document.createElement('dialog');
        box.className = 'xm-chest';
        box.innerHTML = `<p class="xm-chest-top">${HG.esc(title)}</p>
            <div class="xm-chest-stage"><i class="xm-chest-rays"></i><span class="xm-chest-prize"></span>
                <span class="xm-chest-box"><span class="xm-chest-lid">${sprite(GIFT.slice(0, 5), 12, 'gift', 0)}</span>${sprite(GIFT.slice(5), 12, 'gift', 0)}</span></div>
            <div class="xm-chest-text" aria-live="polite"><h3></h3><strong></strong><p></p></div>
            <button type="button" class="xm-chest-ok">${HG.esc((series && series.next) || T('Récupérer', 'Collect'))}</button>`;
        play.appendChild(box);
        const prize = box.querySelector('.xm-chest-prize'), ok = box.querySelector('.xm-chest-ok');
        const wait = ms => new Promise(done => setTimeout(done, reduceMotion ? 0 : ms));
        const show = rows => { prize.innerHTML = spriteFit(rows, 84, 'prize', 0); };
        const closed = new Promise(done => box.addEventListener('close', done, { once: true }));
        ok.disabled = true;
        // Only the button (or Escape) closes it, once the prize is shown: a click meant for the hourglass does not
        box.addEventListener('keydown', e => { if (e.key === 'Escape' && !ok.disabled) box.close(); });
        let asked = false;
        ok.addEventListener('click', () => { asked = true; box.close(); });
        box.setAttribute('aria-label', title);
        box.show();
        // On a phone the village may be partly out of the screen: bring the gift back in view
        const seen = [box.querySelector('.xm-chest-top'), ok].map(node => node.getBoundingClientRect());
        if (seen[0].top < 70 || seen[1].bottom > innerHeight) box.scrollIntoView({ block: 'center', behavior: reduceMotion ? 'auto' : 'smooth' });
        Sound.rustle();
        (async () => {
            await wait(series ? 450 : 800);
            box.classList.add('is-rolling');
            Sound.ping(392, 0.14, true);
            const delays = [...Array(12).fill(75), 100, 130, 170, 220, 290, 380];
            for (let i = 0; i < delays.length && !reduceMotion && !series; i++) {
                show(PRIZES[i % PRIZES.length]);
                Sound.ping(523 * Math.pow(2, (i % 12) / 12), 0.06, true);
                await wait(delays[i]);
            }
            const g = await answer;
            if (!g) {
                box.close();
                showToast(series ? series.late : T('Trop tard, le cadeau a disparu. Un autre arrive bientôt !', 'Too late, the gift is gone. Another one is coming soon!'), '#2b6cb0', true, 5000);
                return;
            }
            if (g.kind === 'kiss') await santaKiss(box);
            const won = prizeOf(g);
            show(won.rows);
            box.querySelector('h3').textContent = won.name;
            box.querySelector('strong').textContent = won.got;
            box.querySelector('.xm-chest-text p').textContent = won.why;
            box.dataset.look = won.look;
            box.classList.remove('is-rolling');
            box.classList.add('is-won');
            box.classList.toggle('is-rare', !!won.rare);
            Sound.unwrap(won.rare);
            if (!reduceMotion) {
                for (let i = 0; i < (won.rare ? 44 : 24); i++) {
                    const bit = document.createElement('i');
                    bit.className = 'xm-chest-bit';
                    bit.style.background = pick(SPARK);
                    bit.style.setProperty('--dx', later(-230, 230) + 'px');
                    bit.style.setProperty('--dy', later(-230, -60) + 'px');
                    bit.style.animationDelay = later(0, 0.25) + 's';
                    box.querySelector('.xm-chest-stage').appendChild(bit);
                }
            }
            await wait(series ? 250 : 500);
            ok.disabled = false;
            ok.focus({ preventScroll: true });
            // The frenzy runs: do not keep the member away from the hourglass
            setTimeout(() => { if (box.open) box.close(); }, g.kind === 'clicks' ? 6000 : 20000);
        })();
        return closed.then(() => { box.remove(); return asked; });
    }
    // from: height it falls from, in fraction of the scene (none: already on the snow, the sleigh was not seen)
    function giftLand(x, from) {
        const left = giftAt + giftWindow * 1000 - performance.now() - 1500;
        if (giftNode || left < 2000) return;
        const node = giftNode = document.createElement('button');
        node.type = 'button';
        node.className = 'xm-gift' + (from == null ? '' : ' is-falling');
        node.setAttribute('aria-label', T('Ouvrir le cadeau du Père Noël', 'Open Santa’s gift'));
        node.innerHTML = `<b class="xm-gift-tip">${HG.esc(T('Ouvre-moi !', 'Open me!'))}</b><span class="xm-gift-box">${sprite(GIFT, 5, 'gift', 0)}</span>`;
        node.style.left = x * 100 + '%';
        if (from != null) node.style.setProperty('--drop', Math.round(play.clientHeight * (0.85 - from)) + 'px');
        play.appendChild(node);
        const shown = performance.now();
        const gone = setTimeout(() => { if (giftNode === node) { node.remove(); giftNode = null; } }, left);
        node.addEventListener('click', e => {
            const how = catchOf(e, shown);
            clearTimeout(gone);
            node.disabled = true;
            const answer = queue(() => sendClicks().then(({ data }) => apply(data)).then(() => post('/sablier-enneige/gift', how)))
                .then(data => { apply(data); return data && data.gift; }).catch(() => null);
            node.remove();
            openChest(answer).then(() => { giftNode = null; });
        });
    }
    setInterval(() => {
        if (!play || frozen || covered || giftNode || giftComing || giftAt == null || document.hidden) return;
        const late = performance.now() - giftAt;
        if (late < 0 || late > giftWindow * 1000 - 4000) return;
        const x = later(0.25, 0.72);
        if (late < 4000 && !busy() && santaFly(bottom => { giftComing = false; giftLand(x, bottom); }, x)) {
            giftComing = true;
        } else if (!santaFlying) {
            giftLand(x);
        }
    }, 500);

    // ---- 10 quater. Christmas morning (25 December, from 9:00 to midnight): a big tree in the village, five gifts at its foot,
    // opened one after the other. The server says when it is there and what each gift holds ----
    const TREE = (() => {
        const w = 27, rows = [], put = (y, x, ch) => { rows[y][x] = ch; };
        const blank = () => rows.push(Array(w).fill('.')) - 1;
        ['.............Y.............', '............YYY............', '..........YYYFYYY..........', '...........YYYYY...........', '...........YY.YY...........'].forEach(r => rows.push([...r]));
        // Four layers, each one wider than the one above: snow on the edges, a garland, colored balls
        const balls = 'RYPLR', layers = [[1, 5, 5], [3, 8, 6], [5, 11, 7], [7, 13, 8]];
        layers.forEach(([from, to, high], l) => {
            for (let i = 0; i < high; i++) {
                const y = blank(), half = Math.round(from + (to - from) * i / (high - 1));
                for (let x = -half; x <= half; x++) put(y, 13 + x, x > half * 0.45 ? 'g' : 'G');
                if (i === high - 1) for (let x = -half; x <= half; x++) if ((x + half) % 4 < 2) put(y, 13 + x, 'W');
                if (i === high - 3) for (let x = -half; x <= half; x++) if ((x + 40) % 3) put(y, 13 + x, 'Y');
                if (i % 3 === 1) for (let x = -half + 2, n = 0; x <= half - 1; x += 5, n++) {
                    const ch = balls[(n + l + i) % balls.length];
                    put(y, 13 + x, ch);
                }
            }
        });
        for (let i = 0; i < 4; i++) { const y = blank(); for (let x = -2; x <= 2; x++) put(y, 13 + x, x > 0 ? 'B' : 'b'); }
        return rows.map(r => r.join(''));
    })();
    const TREE_PAPER = [['R', 'Y'], ['L', 'W'], ['P', 'W'], ['G', 'Y'], ['Y', 'R']];  // paper and ribbon of the gifts
    let treeNode = null, treeTimer = null, treeBusy = false;
    function treePlan(data) {
        const tree = data && data.tree;
        clearTimeout(treeTimer);
        if (!tree) { if (treeNode && !treeBusy) { treeNode.remove(); treeNode = null; } return; }
        treeTimer = setTimeout(() => treePlan({}), Math.min(tree.left * 1000, 2 ** 31 - 1));
        if (!treeNode) treeShow();
        treeNode.disabled = tree.opened >= tree.total;
        treeNode.classList.toggle('is-empty', tree.opened >= tree.total);
        if (tree.opened >= tree.total) setText(treeNode.querySelector('.xm-tree-tip b'), T('Bonus actifs jusqu’à minuit', 'Bonuses on until midnight'));
        treeNode.querySelectorAll('.xm-tree-gift').forEach((g, i) => {
            g.classList.toggle('is-open', i < tree.opened);
            g.classList.toggle('is-next', i === tree.opened);
        });
        setText(treeNode.querySelector('.xm-tree-count'), tree.opened >= tree.total ? T('Cadeaux et flocons dorés : +50 %', 'Gifts and golden snowflakes: +50%') : tree.opened ? `${tree.opened} / ${tree.total}` : T('Ouvre tes cadeaux !', 'Open your gifts!'));
        treeNode.setAttribute('aria-label', T('Ouvrir le cadeau {n} sur {total}, au pied du sapin', 'Open gift {n} of {total}, at the foot of the tree', { n: Math.min(tree.total, tree.opened + 1), total: tree.total }));
    }
    function treeShow() {
        treeNode = document.createElement('button');
        treeNode.type = 'button';
        treeNode.className = 'xm-tree';
        const paint = i => { const [paper, ribbon] = TREE_PAPER[i % TREE_PAPER.length]; return GIFT.map(row => row.replace(/[RrY]/g, ch => (ch === 'Y' ? ribbon : paper))); };
        treeNode.innerHTML = `<span class="xm-tree-tip"><b>${HG.esc(T('Le Père Noël est passé !', 'Santa has been here!'))}</b><small class="xm-tree-count"></small></span>`
            + `<span class="xm-tree-fir">${sprite(TREE, 8, 'tree', 0)}${Array.from({ length: 9 }, (_, i) => `<i style="left:${[44, 58, 36, 62, 30, 50, 70, 24, 76][i]}%;top:${[22, 27, 40, 43, 57, 60, 62, 79, 80][i]}%;animation-delay:${-i * 0.37}s"></i>`).join('')}</span>`
            + `<span class="xm-tree-gifts">${Array.from({ length: game.tree.total }, (_, i) => `<span class="xm-tree-gift">${sprite(paint(i), 5, 'gift', 0)}</span>`).join('')}</span>`;
        treeNode.addEventListener('click', treeOpen);
        play.appendChild(treeNode);
        // Told once on each device, after the message of the snowflakes made while away
        if (stored('hgXmasTree') || (game.tree && game.tree.opened)) return;
        setTimeout(() => {
            if (!treeNode) return;
            try { localStorage.setItem('hgXmasTree', '1'); } catch (e) { /* private mode */ }
            showToast(T('Le Père Noël est passé ! Cinq cadeaux t’attendent au pied du sapin, jusqu’à minuit.', 'Santa has been here! Five gifts are waiting for you at the foot of the tree, until midnight.'), '', false, 9000);
            Sound.hoho();
        }, firstAway ? 8000 : 1200);
    }
    async function treeOpen() {
        if (treeBusy || play.querySelector('.xm-chest')) return;
        treeBusy = true;
        toast.hidden = true;  // it may cover the button of the gift on a phone
        const held = !giftNode;  // no gift of the sleigh falls behind the window meanwhile
        if (held) giftNode = treeNode;
        for (let more = true; more && game.tree && game.tree.opened < game.tree.total;) {
            const n = game.tree.opened + 1, total = game.tree.total;
            let over = false;
            const answer = queue(() => sendClicks().then(({ data }) => apply(data)).then(() => post('/sablier-enneige/tree', {})))
                .then(data => { apply(data); over = !!data.error; return data.gift; }).catch(() => null);
            more = await openChest(answer, T('Cadeau {n} sur {total}', 'Gift {n} of {total}', { n, total }), {
                next: n < total ? T('Cadeau suivant', 'Next gift') : T('Merci, Père Noël !', 'Thank you, Santa!'),
                get late() { return over ? T('Trop tard, le sapin a disparu.', 'Too late, the tree is gone.') : T('Ce cadeau ne s’est pas ouvert, réessaie.', 'This gift did not open, try again.'); },
            });
        }
        if (held && giftNode === treeNode) giftNode = null;
        treeBusy = false;
        treePlan(game);
    }
    if (play) treePlan(game);

    // ---- 10 ter. The halo (duo): one upgrade taken at random makes twice as much for a minute; it shines in the shop, and
    // every copy of it in the village wears a halo. The server chooses it and counts it ----
    const HALO = ['..YYYYYYY..', 'YY.......YY', '..YYYYYYY..'];
    let haloTimer = null, haloKey = null;
    function haloShow(key) {
        items.forEach(item => item.classList.toggle('is-halo', item.dataset.key === key));
        if (!scene) return;
        scene.classList.toggle('is-halo-aurora', key === 'aurora');
        scene.querySelectorAll('.xm-halo').forEach(h => { if (h.parentNode.dataset.thing !== key) { h.parentNode.classList.remove('is-haloed'); h.remove(); } });
        if (key) ofKind(key).forEach(t => {
            t.classList.add('is-haloed');  // placeThing rewrites the classes of a copy that changes its look
            if (t.querySelector('.xm-halo')) return;
            const h = document.createElement('i');
            h.className = 'xm-halo';
            h.innerHTML = sprite(HALO, 3, 'halo', 0);
            t.appendChild(h);
        });
    }
    function haloPlan(data) {
        if (!data || data.halo_in == null) return;
        haloEnd = data.halo ? performance.now() + data.halo_left * 1000 : 0;
        clearTimeout(haloTimer);
        if (!data.halo) haloTimer = setTimeout(() => { if (!document.hidden) sync(true); }, data.halo_in * 1000 + 150);  // the chosen one comes with the answer
        if (data.halo && data.halo !== haloKey) [1047, 1319, 1568].forEach((f, i) => setTimeout(() => Sound.ping(f, 0.1), i * 130));
        haloKey = data.halo;
    }
    haloPlan(game);
    haloShow(haloKey);

    // ---- 10 bis. The evening of the stars (duo): from 20:00 to midnight, the sky fills with shooting stars and the
    // village makes more for who is there. The server counts it, the page shows it ----
    let starsEnd = 0;
    function starPlan(data) {
        if (!data || data.stars_left == null) return;
        const was = starsEnd > performance.now();
        starsEnd = performance.now() + data.stars_left * 1000;
        const on = data.stars_left > 0;
        root.classList.toggle('is-stars', on);
        if (el('xmStars')) el('xmStars').hidden = !on;
        if (on && !was) showToast(T('Heure des étoiles : +20 % de production jusqu’à minuit, tant que tu es là !', 'Star time: +20% production until midnight, as long as you are here!'), '#c3b5ff', true, 6000);
    }
    starPlan(game);
    (function starFall() {
        const on = starsEnd > performance.now();
        if (on && !busy()) {
            const s = document.createElement('i');
            s.className = 'xm-shoot is-gold';
            s.style.left = later(20, 110) + '%';
            s.style.top = later(-2, 34) + '%';
            scene.appendChild(s);
            setTimeout(() => s.remove(), 1200);
        }
        setTimeout(starFall, on ? (lite ? 2500 : later(250, 650)) : 5000);
    })();

    // ---- 10 ter. The Christmas bear: sitting on the hourglass, taps it for the member, wearing their best gloves, until it falls
    // asleep; a click wakes it up for 8 hours. Mouse over it: what it makes a second ----
    let ballAt = Infinity;  // when the bear can throw the next giant snowball (duo)
    let honeyPot = null, honeyHtml = () => '', bearFed = () => false, sledPot = null, sledHtml = () => '', chestPot = null, chestHtml = () => '', chestRefresh = () => {}, chestCount = () => {}, letterShow = null, yearShow = null, bellRing = null;
    const POT = ['.WWWWWWWW.', '.wYYYYYYw.', '..YbbbbY..', '.bYbbbbbb.', 'bbbbbbbbbb', 'bbLLLLLLbb', 'bbbbbbbbbb', '.BBBBBBBB.'];
    const ROCKET = ['..R..', '.RRR.', '.WWW.', '.RRR.', '.WWW.', '.RRR.', 'rR.Rr', '..b..', '..b..', '..b..'];
    const STARDUST = ['......Y..', '.....YFY.', '......Y..', '..C......', '.CWC...P.', '..C...PWP', '...Y...P.', '..YFY....', '...Y....C'];
    const STAR = ['....Y....', '....Y....', '...YFY...', 'YYYFFFYYY', '.YFFFFFY.', '..YFFFY..', '..YFYFY..', '.YY...YY.', '.Y.....Y.'];
    const CHEST = ['.BBBBBBBBBB.', 'BbbbbbbbbbbB', 'BbYbbbbbbYbB', 'BbYbbbbbbYbB', 'YYYYYyyYYYYY', 'BbYbbYYbbYbB', 'BbYbbYKbbYbB', 'BbYbbbbbbYbB', 'BBBBBBBBBBBB'];
    const GEAR = ['.....MMM.....', '.MM..MMM..MM.', '.MMMMMMMMMMM.', '..MMMMMMMMM..', '..mmm...mmm..', 'mmmm.....mmmm', 'mmmm.....mmmm', 'mmmm.....mmmm', '..mmm...mmm..', '..uuuuuuuuu..', '.uuuuuuuuuuu.', '.uu..uuu..uu.', '.....uuu.....'];
    const CLOTH = ['..LLLLLLL..', '.LCCCCCCCL.', 'LCWCCCCCCCL', 'LCCCCLCCCCL', 'LCCCLCCCWCL', '.LCCCCCCCL.', '..LLL.LLL..'];
    const ENVELOPE = ['WWWWWWWWWWWW', 'WwWWWWWWWWwW', 'WWwWWWWWWwWW', 'WWWwWWWWwWWW', 'WWWWwRRwWWWW', 'WWWWWRRWWWWW', 'WWWWWWWWWWWW', 'WWWWWWWWWWWW', 'wwwwwwwwwwww'];
    // The one of the last day: blue, closed with a golden seal
    const YEAR_ENVELOPE = ['LLLLLLLLLLLL', 'LNLLLLLLLLNL', 'LLNLLLLLLNLL', 'LLLNLLLLNLLL', 'LLLLNYYNLLLL', 'LLLLYFFYLLLL', 'LLLLYFFYLLLL', 'LLLLLYYLLLLL', 'NNNNNNNNNNNN'];
    const SLED = ['.........YRR........', '........RRRRR.......', '.......RRRRRRR......', 'R.r....WWWWWWW......', 'W.W....SSSKSKS......', 'R.R.Y..SSSSSSS......', 'W.W.G...SRRSS.......', 'b.b.W..GGGGG........',
        '.b..G.GGGGGGSS......', '.b..b.GGgGGG........', 'R...b.gGGGGGKK....RR', 'RRRRRRRRRRRRRRRRRRR.', '.RrrrrrrrrrrrrrrRR..', '..b...b....b...b....', '.YYYYYYYYYYYYYYYYYY.', '..................Y.'];
    let bearNode = null, bearEnd = 0, bearLook = '', bearAsked = false;
    const BEAR_SLEEP = SPRITES.bear.map((row, y) => (y === 6 ? '...bbBBbbbbBBbb...' : row));
    // The paws are drawn over the body: [x, y, rows], in a frame 3 pixels wider on the left
    const bearRows = (body, parts) => {
        const grid = body.map(row => [...('...' + row + '.')]);
        parts.forEach(([x, y, rows]) => rows.forEach((row, dy) => [...row].forEach((ch, dx) => { if (ch !== '.') grid[y + dy][x + dx] = ch; })));
        return grid.map(row => row.join(''));
    };
    function bearGloves() {
        const key = ['santa_gloves', 'frost_gloves', 'mittens'].find(k => (game.levels[k] || 0) > 0);
        const [main, mark, cuff] = { santa_gloves: ['R', 'Y', 'W'], frost_gloves: ['C', 'W', 'L'], mittens: ['R', 'R', 'W'] }[key] || ['b', 'b', 'b'];
        const paint = rows => rows.map(row => row.replace(/X/g, main).replace(/V/g, mark).replace(/c/g, cuff));
        return { key: key || 'bear', up: paint(['.XXX.', 'XXVXX', 'XXXXX', '.ccc.']), down: paint(['.XXX', 'XXVX', 'XXXX', '.ccc']) };
    }
    const bearAwake = () => bearEnd > performance.now();
    const bonusOn = () => Math.max(boostEnd, clickEnd) > performance.now();
    // Awake, the bear fills the limit of clicks alone: the member's only count during a bonus
    function clicksPay() { return !bearAwake() || bonusOn(); }
    let bearHintAt = -1e9;
    function bearHint() {
        if (performance.now() - bearHintAt < 20000) return;
        bearHintAt = performance.now();
        hint.hidden = false;
        hint.textContent = T('L’ours clique déjà à fond pour toi. Reviens cliquer pendant un bonus !', 'The bear already clicks at full speed for you. Come back to click during a bonus!');
        clearTimeout(hint._t);
        hint._t = setTimeout(() => { hint.hidden = true; }, 4000);
    }
    // On top of the hourglass, whatever its size
    const hgEl = el('xmHg');
    function bearPlace() {
        if (!bearNode) return;
        bearNode.style.left = button.offsetLeft + button.offsetWidth / 2 + 'px';
        bearNode.style.top = button.offsetTop + hgEl.offsetTop + hgEl.offsetHeight * 0.11 + 'px';
    }
    // The buttons of the small games, one under the other at the top left of the village; when it is narrow the figures take the
    // whole width: they go under them
    const columns = {};  // left: the small games; right: the treasures
    function gameButton(name, rows, label, openIt, side = 'left') {
        const figures = button.parentNode.querySelector('.xm-figures');
        const placeGames = () => {
            const narrow = button.parentNode.clientWidth < 800, top = narrow ? figures.offsetTop + figures.offsetHeight + 8 + 'px' : '';
            Object.values(columns).forEach(c => { c.style.top = top; });
            // On a phone the chest goes up beside the last line of the figures when that one is short: away from the clock of the bear
            const last = figures.querySelector('.xm-me').lastElementChild.getBoundingClientRect();
            if (columns.right) columns.right.style.marginTop = innerWidth <= 520 && last.right + 6 < columns.right.getBoundingClientRect().left ? '-24px' : '';
            figures.classList.toggle('is-between', !narrow);  // between the two columns, never behind
        };
        if (!columns[side]) {
            columns[side] = document.createElement('div');
            columns[side].className = `xm-games is-${side}`;
            button.parentNode.appendChild(columns[side]);
            const watch = new ResizeObserver(placeGames);
            watch.observe(figures); watch.observe(button.parentNode);
        }
        const node = document.createElement('button');
        node.type = 'button';
        node.className = `xm-honey-pot is-${name}`;
        node.setAttribute('aria-label', label);
        node.innerHTML = sprite(rows, 40 / Math.max(...rows.map(r => r.length)), name, 0) + `<b></b><em class="is-left" hidden>${sprite(UP, 1, 'up', 0)}<i></i></em><em class="is-wait" hidden>${sprite(WATCH, 1, 'watch', 0)}<i></i></em><span></span>`;
        node.addEventListener('pointerenter', e => { if (e.pointerType === 'mouse') tipShow(node); });
        node.addEventListener('pointerleave', () => { if (tipItem === node) tipHide(); });
        node.addEventListener('focus', () => { if (node.matches(':focus-visible')) tipShow(node); });
        node.addEventListener('blur', () => { if (tipItem === node) tipHide(); });
        node.addEventListener('click', e => { e.stopPropagation(); if (tipItem) tipHide(); if (!frozen || side === 'right') openIt(); });
        if (name === 'honey') columns[side].prepend(node); else columns[side].append(node);
        placeGames();
        return node;
    }
    // What the button tells: the bonus running and what is left of it (arrow), then the wait before the next game (clock)
    const UP = ['...F...', '..FFF..', '.FFFFF.', 'FFFFFFF', '..FFF..', '..FFF..', '..FFF..'], WATCH = ['..WWW..', '.W...W.', 'W..W..W', 'W..WW.W', 'W.....W', '.W...W.', '..WWW..'];
    function gameTold(node, percent, left, wait, ready) {
        const [forLeft, forWait] = node.querySelectorAll('em');
        node.classList.toggle('is-ready', wait <= 0);
        node.classList.toggle('is-on', left > 0);
        setText(node.querySelector('b'), left > 0 ? T('+{p} %', '+{p}%', { p: percent }) : '');
        forLeft.hidden = left <= 0;
        if (left > 0) setText(forLeft.lastElementChild, duration(left));
        forWait.hidden = wait <= 0;
        if (wait > 0) setText(forWait.lastElementChild, duration(wait));
        const call = node.querySelector('span');
        call.hidden = wait > 0;
        setText(call, ready);
    }
    // A small game covers the village, which stops moving until its window closes: all that moves without end in the page
    // (the village, the snow behind it, the shop) rests
    let resting = [];
    function coverVillage(on) {
        covered = on;
        if (on) resting = document.getAnimations ? document.getAnimations().filter(a => a.playState === 'running' && a.effect && a.effect.getTiming().iterations === Infinity) : [];
        resting.forEach(a => { if (on) a.pause(); else if (a.playState === 'paused') a.play(); });
        if (!on) resting = [];
        el('xmPlay').classList.toggle('is-honey', on);
        if (!on) render();
    }
    // What the window of a small game asks for, whatever the game
    const smallGame = (path, won) => ({
        ping: (freq, volume) => Sound.ping(freq, volume),
        boom: () => Sound.boom(),
        calm: () => lite || reduceMotion,
        stage: () => el('xmPlay'),
        cover: coverVillage,
        duration,
        snowman: OWNER_TAG,
        top: () => fetch(path, { credentials: 'same-origin' }).then(r => { if (!r.ok) throw new Error(String(r.status)); return r.json(); }),
        start: free => queue(() => post(path, free ? { free } : {})).then(data => { apply(data); return data; }),
        // For the record only (the last day): nothing changes for the village, the ranking of the window and the best score do
        endFree: score => queue(() => post(path, { free: true, score })).then(data => { sync(true); return data; }),
        end: score => queue(() => (pending ? sendClicks().then(({ data }) => apply(data)) : Promise.resolve()).then(() => post(path, { score })))
            .then(data => { apply(data); won(data); loadRanking(); return data; }),
        // The page goes in the middle of a game: it ends there
        leave: free => fetch(path, { method: 'POST', credentials: 'same-origin', keepalive: true,
            headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': root.dataset.csrf }, body: JSON.stringify(free ? { free, score: 0 } : { score: 0 }) }).catch(() => {}),
    });
    let bearWords = null;
    function bearSays(text, ms = 1800) {
        bearWords = text;
        bearNode.classList.add('is-talking');
        bearClock();
        clearTimeout(bearSays.t);
        bearSays.t = setTimeout(() => { bearWords = null; bearNode.classList.remove('is-talking'); bearClock(); }, ms);
    }
    function bearClock() {
        if (!bearNode) return;
        const left = Math.max(0, bearEnd - performance.now()) / 1000, awake = left > 0;
        setText(bearNode.querySelector('.xm-bear-time'), bearWords || (awake ? (bonusOn() ? T('Clique avec moi !', 'Click with me!') : duration(left)) : T('Réveille-moi !', 'Wake me up!')));
        bearNode.classList.toggle('is-asleep', !awake);
        bearNode.classList.toggle('is-bonus', awake && bonusOn());
        setText(bearNode.querySelector('.xm-bear-makes'), awake ? T('+{n} flocons par seconde', '+{n} snowflakes per second', { n: amount(game.bear) })
            : T('Il dort. Réveillé : +{n} flocons par seconde', 'Asleep. Awake: +{n} snowflakes per second', { n: amount(game.bear) }));
    }
    function drawBear() {
        if (!scene || !(game.levels.bear > 0)) return;
        bearEnd = performance.now() + (game.bear_left || 0) * 1000;
        ballAt = game.snowball_in == null ? Infinity : performance.now() + game.snowball_in * 1000 + 300;
        if (!bearNode) {
            bearNode = document.createElement('button');
            bearNode.type = 'button';
            bearNode.className = 'xm-bear';
            bearNode.innerHTML = '<span class="xm-bear-body"></span><span class="xm-bear-time"></span><span class="xm-bear-zzz" aria-hidden="true">Zzz</span>'
                + `<span class="xm-bear-tip"><b>${HG.esc(nameOfBear())}</b><span class="xm-bear-makes"></span><small></small></span>`;
            bearNode.addEventListener('click', wakeBear);
            button.after(bearNode);
            root.classList.add('has-bear');
            bearPlace();
            // The figures above grow during a bonus and push the hourglass down
            const watch = new ResizeObserver(bearPlace);
            [button.parentNode, button, button.parentNode.querySelector('.xm-figures')].forEach(n => watch.observe(n));
        }
        const gloves = bearGloves(), level = game.levels[gloves.key] || 0;
        const look = [bearAwake(), gloves.key, tierOf(level, gloves.key)].join();
        if (look !== bearLook) {
            bearLook = look;
            const right = [18, 12, gloves.down.map(row => [...row].reverse().join(''))];
            const img = (body, arm, name) => spriteImg(bearRows(body, [arm[0], arm[1], right]), 3, gloves.key, level, 'bear-' + name + gloves.key);
            const down = [[4, 11, ['bb', 'bb']], [1, 12, gloves.down]], up = [[3, 10, ['bb.', 'bbb', '.bb']], [0, 6, gloves.up]];
            bearNode.querySelector('.xm-bear-body').innerHTML = bearAwake() ? img(SPRITES.bear, down, 'down') + img(SPRITES.bear, up, 'up') : img(BEAR_SLEEP, down, 'sleep');
            bearNode.querySelector('small').textContent = VALUE[gloves.key] && gloves.key !== 'bear' ? T('Porte : {name}', 'Wears: {name}', { name: VALUE[gloves.key].name }) : '';
        }
        bearClock();
    }
    function nameOfBear() { return (VALUE.bear || {}).name || ''; }
    function wakeBear(e) {
        e.stopPropagation();
        const asleep = !bearAwake();
        if (!asleep && !reduceMotion) nudge(bearNode.firstElementChild, [{ transform: 'scale(1, 1)' }, { transform: 'scale(1.06, 0.92)' }, { transform: 'scale(1, 1)' }], 300);
        // Just woken up: nothing to ask
        if (bearAsked || bearEnd - performance.now() > ((game.bear_seconds || 28800) - 60) * 1000) return;
        bearAsked = true;
        queue(() => sendClicks().then(({ data }) => apply(data)).then(() => post('/sablier-enneige/bear', {}))).then(data => {
            apply(data);
            if (!data || data.error) return;
            const s = scene.getBoundingClientRect(), box = bearNode.getBoundingClientRect(), x = box.left - s.left + box.width / 2, y = box.top - s.top;
            if (!reduceMotion) sparks(x, y + box.height / 2, 14);
            bearSays(asleep ? T('Grrr… au travail !', 'Grrr… back to work!') : T('Reparti pour {d} !', 'Good for {d} more!', { d: duration(game.bear_seconds || 28800) }));
            [0, 110, 220].forEach((ms, i) => setTimeout(() => Sound.ping([196, 262, 392][i], 0.12), ms));
        }).catch(() => {}).finally(() => { bearAsked = false; });
    }
    setInterval(() => {
        if (!bearNode || frozen) return;
        bearClock();
        if (!bearAwake() && bearLook.startsWith('true')) { bearLook = ''; sync(true); return; }  // it just fell asleep
        if (bearAwake() && !document.hidden && performance.now() >= ballAt) { ballAt = Infinity; sync(true); }
        if (busy() || !bearAwake() || lite) return;
        const pop = document.createElement('span');
        pop.className = 'xm-made';
        pop.textContent = '+' + amount(game.bear);
        pop.style.left = '-22%';
        pop.style.top = '30%';
        bearNode.appendChild(pop);
        setTimeout(() => pop.remove(), 1600);
    }, 1000);

    // ---- 10 quater. The honey rush, once an hour (js/pages/event_honey.js): the pot at the top left of the village opens it, counts
    // down to the next game, and tells the bonus running (mouse over it) ----
    (function honey() {
        if (!HG.honey || typeof HTMLDialogElement !== 'function') return;
        let state = null, ends = 0, again = 0;
        // The bear asks for honey as soon as a game is ready, then now and then; back from a game, it tells what it thinks of it
        let asked = 0, wasReady = null, word = '';
        const talk = () => {
            if (!bearNode || bearWords || bonusOn() || document.querySelector('dialog[open]')) return;
            const now = performance.now(), ready = state.until <= now, fresh = ready && wasReady === false;
            wasReady = ready;
            if (word) { bearSays(word, 3500); word = ''; asked = now + 45000; return; }
            if (!ready || (!fresh && now < asked)) return;
            asked = now + 45000;
            bearSays(!bearAwake() ? T('Zzz… miel… zzz…', 'Zzz… honey… zzz…') : fresh ? T('La ruche est pleine !', 'The hive is full!')
                : pick([T('J’aimerais du miel…', 'I would love some honey…'), T('Un petit pot de miel ?', 'A little pot of honey?'), T('J’ai un creux…', 'I am a bit hungry…'),
                    T('Ça sent le miel !', 'I smell honey!'), T('On va voir la ruche ?', 'Shall we go to the hive?')]), 3500);
        };
        const thanks = won => (won.tar ? T('Beurk, du goudron !', 'Yuck, tar!') : won.score >= state.full ? T('Quel festin !', 'What a feast!')
            : won.score >= state.full * 0.4 ? T('Miam, merci !', 'Yum, thank you!') : T('C’est tout ?', 'Is that all?'));
        const show = () => {
            if (!honeyPot || !state) return;
            const wait = (state.until - performance.now()) / 1000, left = (ends - performance.now()) / 1000;
            gameTold(honeyPot, fmt2.format(state.percent), left, wait, T('Du miel !', 'Honey!'));
        };
        const left = () => Math.max(0, ends - performance.now()) / 1000;
        const running = () => (left() ? T('Bonus en cours : {p} % par clic de l’ours, encore {t}', 'Bonus running: {p}% per bear click, {t} left', { p: fmt2.format(state.percent), t: duration(left()) }) : '');
        honeyHtml = () => {
            const wait = (state.until - performance.now()) / 1000;
            const rows = left() ? [[T('Bonus en cours', 'Bonus running'), T('{p} % par clic de l’ours', '{p}% per bear click', { p: fmt2.format(state.percent) }), 'is-up'],
                [T('Il rapporte', 'It makes'), '+' + T('{n} /s', '{n} /s', { n: amount(state.makes) }), 'is-up'], [T('Encore', 'Time left'), duration(left())]]
                : [[T('Bonus en cours', 'Bonus running'), T('aucun', 'none')]];
            rows.push([T('Prochaine partie', 'Next game'), wait > 0 ? duration(wait) : T('maintenant !', 'now!'), wait > 0 ? '' : 'is-up']);
            if (state.best) rows.push([T('Ton record', 'Your best'), fmt.format(state.best)]);
            return `<h4>${HG.esc(T('La ruée vers le miel', 'The honey rush'))}</h4><dl class="is-making">${rows.map(([a, b, kind = '']) => `<dt>${HG.esc(a)}</dt><dd class="${kind}">${HG.esc(b)}</dd>`).join('')}</dl>`
                + `<p>${HG.esc(T('Un mini-jeu toutes les heures. Clique pour les règles et jouer.', 'A small game every hour. Click for the rules and to play.'))}</p>`;
        };
        const game_ = () => ({
            ...smallGame('/sablier-enneige/honey', data => { if (data.honey_won) { word = thanks(data.honey_won); if (data.honey_won.emoji) chestRefresh(); } }),
            running,
            honey: () => state,
            tar: () => !!game.mark && !['nice', 'signed'].includes(game.mark.state),
            bear: { rows: SPRITES.bear, dizzy: SPRITES.bear.map((row, y) => (y === 6 ? '...bbBBbbbbBBbb...' : row)), colors: PAL },
        });
        bearFed = () => left() > 0;
        honeyPlan = data => {
            if (!data.honey) return;
            state = { ...data.honey, until: performance.now() + data.honey.in * 1000 };
            ends = performance.now() + data.honey.left * 1000;
            clearTimeout(again);
            // The bonus stops: the figures of the server at once
            if (data.honey.left > 0) again = setTimeout(() => { word = T('Plus de miel…', 'No more honey…'); show(); sync(true); }, data.honey.left * 1000 + 300);
            if (!honeyPot) {
                honeyPot = gameButton('honey', POT, T('La ruée vers le miel', 'The honey rush'), () => { smallGames.honey = smallGames.honey || HG.honey(game_()); smallGames.honey.open(); });
            }
            show();
        };
        setInterval(() => { if (!document.hidden && !frozen && state) { show(); talk(); } }, 1000);
        asked = performance.now() + 6000;  // time to look at the village first
        honeyPlan(game);
    })();

    // ---- 10 quinquies. The New Year: a bonus for every village, and the sled every 75 minutes (js/pages/event_sled.js), whose
    // fireworks are fired one by one over the village ----
    (function newYear() {
        const chip = el('xmParty');
        let state = null, ends = 0, again = 0, fires = null, known, stock = null;
        const left = () => Math.max(0, ends - performance.now()) / 1000;
        const show = () => {
            gameTold(sledPot, state.percent, left(), (state.until - performance.now()) / 1000, T('En luge !', 'Sled!'));
            // One firework less in the stock: it goes up, if somebody is there to see it
            const now = Math.ceil(left() / state.shot - 0.01);
            if (stock !== null && now < stock && !busy() && !lite) fires.shoot();
            stock = now;
        };
        const running = () => (left() ? T('Bonus en cours : production +{p} %, encore {t}', 'Bonus running: production +{p}%, {t} left', { p: state.percent, t: duration(left()) }) : '');
        sledHtml = () => {
            const wait = (state.until - performance.now()) / 1000;
            const rows = left() ? [[T('Bonus en cours', 'Bonus running'), T('production +{p} %', 'production +{p}%', { p: state.percent }), 'is-up'],
                [T('Il rapporte', 'It makes'), '+' + T('{n} /s', '{n} /s', { n: amount(state.makes) }), 'is-up'], [T('Encore', 'Time left'), duration(left())]]
                : [[T('Bonus en cours', 'Bonus running'), T('aucun', 'none')]];
            rows.push([T('Prochaine partie', 'Next game'), wait > 0 ? duration(wait) : T('maintenant !', 'now!'), wait > 0 ? '' : 'is-up']);
            if (state.best) rows.push([T('Ton record', 'Your best'), fmt.format(state.best)]);
            return `<h4>${HG.esc(T('La luge du Nouvel An', 'The New Year sled'))}</h4><dl class="is-making">${rows.map(([a, b, kind = '']) => `<dt>${HG.esc(a)}</dt><dd class="${kind}">${HG.esc(b)}</dd>`).join('')}</dl>`
                + `<p>${HG.esc(T('Un mini-jeu toutes les 1 h 15. Clique pour les règles et jouer.', 'A small game every 75 minutes. Click for the rules and to play.'))}</p>`;
        };
        sledPlan = data => {
            if (chip) chip.hidden = !data.party;
            if (chip && data.party) setText(chip.querySelector('span'), T('Nouvel An 2027 : +{p} %', 'New Year 2027: +{p}%', { p: data.party }));
            if (known && data.party > known) showToast(T('Dernier jour : le Père Noël passe le bonus du Nouvel An à +{p} %, et les mini-jeux sont ouverts !', 'Last day: Santa takes the New Year bonus to +{p}%, and the small games are open!', { p: data.party }), '#f5c542', true, 7000);
            if (data.party && known === null) showToast(T('Le Nouvel An approche : +{p} % de production pour tous les villages, jusqu’à la fin !', 'The New Year is coming: +{p}% production for every village, until the end!', { p: data.party }), '#f5c542', true, 7000);
            if (data.party && known === null) chestRefresh();  // how dirty the treasures are, now that it counts
            known = data.party;
            if (!data.sled || !HG.sled || typeof HTMLDialogElement !== 'function') return;
            state = { ...data.sled, until: performance.now() + data.sled.in * 1000 };
            ends = performance.now() + data.sled.left * 1000;
            clearTimeout(again);
            // The bonus stops: the figures of the server at once
            if (data.sled.left > 0) again = setTimeout(() => { show(); sync(true); }, data.sled.left * 1000 + 300);
            if (!sledPot) {
                fires = HG.fireworks({ scene, hourglass: el('xmHg'), figures: button.parentNode.querySelector('.xm-figures'), boom: () => Sound.boom(), calm: () => busy() || lite });
                const sled = () => smallGames.sled || (smallGames.sled = HG.sled({ ...smallGame('/sablier-enneige/sled', data => { if (data.sled_won && data.sled_won.emoji) chestRefresh(); }), sled: () => state, running }));
                sledPot = gameButton('sled', SLED, T('La luge du Nouvel An', 'The New Year sled'), () => sled().open());
                // Its pictures are made ahead, a few milliseconds at a time, so that it opens at once
                const idle = window.requestIdleCallback ? fn => requestIdleCallback(fn, { timeout: 4000 }) : fn => setTimeout(fn, 120);
                const ahead = () => { if (sled().warm()) idle(ahead); };
                setTimeout(() => idle(ahead), 1500);
                setInterval(() => { if (!document.hidden && !frozen) show(); }, 1000);
            }
            show();
        };
        sledPlan(game);
    })();

    // ---- 10 sexies. The divine bells: the parcel of Santa, and the bells of everybody around the village (js/pages/event_bell.js) ----
    if (HG.bells && typeof HTMLDialogElement === 'function') {
        bellRing = HG.bells({ play, sprite, spriteFit, sound: Sound, reduce: reduceMotion, calm: () => lite, covered: () => covered,
            post: (path, body) => queue(() => (pending ? sendClicks().then(({ data }) => apply(data)) : Promise.resolve()).then(() => post(path, body))), apply, toast: showToast,
            tipShow: node => tipShow(node), tipHide: () => tipHide(), tipOf: () => tipItem, amount: n => amount(n), chest: () => chestRefresh(), santa: () => sprite(SANTA, 3, 'santa', 0) });
        bellRing.plan(game);
    }

    // ---- 11. Secret duos: the server only gives what the member found ----
    const duoBox = el('xmDuosList');
    let duoSeen = null, duoDrawn = '';
    try { duoSeen = JSON.parse(localStorage.getItem('hgXmasDuos') || '[]'); } catch (e) { /* private mode */ }
    if (!Array.isArray(duoSeen)) duoSeen = [];
    function drawDuos() {
        const list = game.duos;
        if (!duoBox || !list || JSON.stringify(list) === duoDrawn) return;
        duoDrawn = JSON.stringify(list);
        const slot = key => `<span class="xm-duo-slot">${key ? spriteFit(SPRITES[key] || SHOP_ONLY[key], 30, key, 100) : '?'}</span>`;
        duoBox.innerHTML = list.map(d => `<div class="xm-duo${d.found ? ' is-found' : d.have.length ? ' is-half' : ''}">`
            + `<span class="xm-duo-pair">${slot(d.have[0])}<i></i>${slot(d.have[1])}</span>`
            + `<span class="xm-item-text"><span class="xm-item-name">${HG.esc(d.name || '???')}</span>`
            + `<span class="xm-item-what">${HG.esc(d.what || (d.hint ? '« ' + d.hint + ' »' : T('Monte des améliorations très haut pour le trouver.', 'Take upgrades very high to find it.')))}</span></span>`
            + `<span class="xm-item-level">${d.found ? HG.esc(T('Complété', 'Completed')) : d.have.length + '/2'}</span></div>`).join('');
        setText(el('xmDuosCount'), list.filter(d => d.found).length + ' / ' + list.length);
        const fresh = list.filter(d => d.found && !duoSeen.includes(d.key));
        if (!fresh.length) return;
        duoSeen.push(...fresh.map(d => d.key));
        try { localStorage.setItem('hgXmasDuos', JSON.stringify(duoSeen)); } catch (e) { /* private mode */ }
        const wait = game.away ? 7600 : 700;  // after the "while you were away" message
        fresh.forEach((d, i) => setTimeout(() => {
            showToast(T('Duo secret complété : {name} !', 'Secret duo completed: {name}!', { name: d.name }), '#c99a2e', false, 5000);
            [0, 130, 260, 390].forEach((ms, n) => setTimeout(() => Sound.ping([784, 1047, 1319, 1568][n], 0.12), ms));
        }, wait + i * 5200));
    }
    drawDuos();
    // The giant snowball of its duo: thrown on the hourglass, with what it gave
    function giantBall(gained) {
        const box = document.createElement('span');
        box.className = 'xm-giant';
        box.innerHTML = `<i></i><b>+${HG.esc(big(gained))}</b>`;
        button.appendChild(box);
        setTimeout(() => box.remove(), 1500);
        setTimeout(() => Sound.ping(392, 0.14), 380);
    }

    // ---- Clicking a sprite of the village: it reacts (just for fun, it gives nothing) ----
    const SAY = {
        elf: [T('Youpi !', 'Yippee!'), T('Hé !', 'Hey!'), T('Joyeux Noël !', 'Merry Christmas!')],
        snowman: [T('Brrr !', 'Brrr!'), T('J’ai froid au nez !', 'My nose is cold!')],
        fir_tree: [T('Ça chatouille !', 'That tickles!')],
        workshop: [T('Toc toc !', 'Knock knock!')],
        sleigh: [T('Hue !', 'Giddy up!')],
        divine_elf: [T('Ho ! Trop lourd pour toi !', 'Ho! Too heavy for you!'), T('Je te bénis, petit !', 'Bless you, little one!'), T('Quelle belle vue…', 'What a lovely view…')],
        divine_snowman: [T('Admire ma carotte !', 'Admire my carrot!'), T('Avec moi, jamais de dégel !', 'With me, it never thaws!')],
        reindeer: [T('Hue !', 'Giddy up!'), T('On fait la course ?', 'Shall we race?')],
        ice_queen: [T('Un peu de givre ?', 'A little frost?'), T('L’hiver est à moi !', 'Winter is mine!')],
        ice_king: [T('Pour la Reine !', 'For the Queen!'), T('Qui ose approcher ?', 'Who dares come near?')],
    };
    const SPARK = ['#f5c542', '#ff8ad8', '#6fb6ff', '#5fd58d', '#ffffff', '#e5483a'];
    function sparks(x, y, n, colors) {
        const frag = document.createDocumentFragment();
        for (let i = 0; i < n; i++) {
            const p = document.createElement('i');
            p.className = 'xm-spark';
            const angle = (i / n) * Math.PI * 2 + Math.random() * 0.4;
            const dist = 28 + Math.random() * 36;
            p.style.left = x + 'px';
            p.style.top = y + 'px';
            p.style.background = pick(colors || SPARK);
            p.style.setProperty('--dx', Math.cos(angle) * dist + 'px');
            p.style.setProperty('--dy', Math.sin(angle) * dist - 12 + 'px');
            frag.appendChild(p);
            setTimeout(() => p.remove(), 750);
        }
        scene.appendChild(frag);
    }
    function bubble(x, y, text) {
        const b = document.createElement('span');
        b.className = 'xm-say';
        b.textContent = text;
        b.style.left = x + 'px';
        b.style.top = y + 'px';
        front.appendChild(b);
        setTimeout(() => b.remove(), 1300);
    }
    // The snow a shaken fir lets fall
    function shedSnow(x, y, box) {
        for (let i = 0; i < 14; i++) {
            const f = newFlake(false);
            f.x = x + (Math.random() - 0.5) * box.width;
            f.y = y + Math.random() * box.height * 0.6;
            f.v = 0.8 + Math.random();
            flakes.push(f);
        }
    }
    // The ice queen freezes an elf or a snowman for a moment: blue, and it no longer moves
    function queenCast(queen) {
        const s = scene.getBoundingClientRect(), box = queen.getBoundingClientRect();
        const around = [...ofKind('elf'), ...ofKind('snowman')].filter(t => t.offsetWidth && !t.classList.contains('is-held') && !t.classList.contains('is-iced'));
        if (!around.length) return;
        const one = pick(around), it = one.getBoundingClientRect();
        const ice = ['#9fe7ff', '#ffffff', '#6fb6ff'];
        one.classList.add('is-iced');
        setTimeout(() => one.classList.remove('is-iced'), 3000);
        sparks(it.left - s.left + it.width / 2, it.top - s.top + it.height / 2, lite ? 4 : 9, ice);
        if (!lite) sparks(box.left - s.left + box.width * 0.82, box.top - s.top + box.height * 0.2, 8, ice);
        if (Math.random() < 0.4) bubble(it.left - s.left + it.width / 2, it.top - s.top - 6, T('Gla-gla !', 'Brr-brr!'));
    }
    setInterval(() => { const queen = busy() ? null : ofKind('ice_queen')[0]; if (queen && !dancing) queenCast(queen); }, 6500);
    // The ice king strikes the ground with his sword: the villagers around him jump
    function kingStrike(king) {
        const box = king.getBoundingClientRect(), s = scene.getBoundingClientRect(), middle = box.left + box.width / 2;
        setTimeout(() => {
            if (!king.isConnected) return;
            sparks(box.right - s.left - 6, box.bottom - s.top - 14, lite ? 4 : 10, ['#9fe7ff', '#ffffff', '#c9dcf2']);
            [...ofKind('elf'), ...ofKind('snowman')].map(t => [t, t.getBoundingClientRect()])
                .filter(([t, b]) => b.width && !t.classList.contains('is-iced') && Math.abs(b.left + b.width / 2 - middle) < 170).slice(0, lite ? 4 : 14)
                .forEach(([t]) => nudge(t, [{ transform: 'translateY(0)' }, { transform: `translateY(${-later(8, 20)}px)` }, { transform: 'translateY(0)' }], 380));
        }, 380);
        return nudge(king, [{ transform: 'translateY(0) rotate(0)' }, { transform: 'translateY(-12px) rotate(-10deg)', offset: 0.45 }, { transform: 'translateY(2px) rotate(9deg)', offset: 0.65 },
            { transform: 'translateY(0) rotate(0)' }], 650, 'ease-in-out');
    }
    setInterval(() => { const king = busy() ? null : ofKind('ice_king')[0]; if (king && !dancing) kingStrike(king); }, 8300);
    // The ice ball (duo): they waltz around each other in a whirl of snow, and the village makes more meanwhile. The
    // server says when (the same moment for everybody)
    let dancing = false;
    function iceBall(ms) {
        const queen = ofKind('ice_queen')[0], king = ofKind('ice_king')[0];
        if (dancing || !queen || !king) return;
        const s = scene.getBoundingClientRect(), a = queen.getBoundingClientRect(), b = king.getBoundingClientRect(), turns = Math.max(1, Math.round(ms / 2700)), steps = turns * 16;
        const gap = b.left + b.width / 2 - a.left - a.width / 2, x = (a.left + b.right) / 2 - s.left, y = a.bottom - s.top;
        const waltz = side => Array.from({ length: steps + 1 }, (_, i) => {
            const t = i / steps * turns * Math.PI * 2;
            return { transform: `translate(${side * gap / 2 * (1 - Math.cos(t))}px, ${side * 12 * Math.sin(t) - Math.abs(Math.sin(t * 2)) * 7}px) rotate(${Math.sin(t * 2) * 5}deg)` };
        });
        dancing = true;
        nudge(queen, waltz(1), ms, 'linear');
        nudge(king, waltz(-1), ms, 'linear');
        // Snowflakes in a spiral around them
        const count = lite ? 8 : 22;
        for (let n = 0; n < count; n++) {
            const f = document.createElement('i'), from = n / count * Math.PI * 2, wide = gap * (0.95 + (n % 3) * 0.2), high = a.height * (0.2 + (n % 4) * 0.27);
            f.className = 'xm-whirl';
            f.style.left = x + 'px';
            f.style.top = y - high + 'px';
            front.appendChild(f);
            f.animate(Array.from({ length: turns * 12 + 1 }, (_, q) => {
                const t = from + q / 12 * Math.PI * 2;
                return { transform: `translate(${Math.cos(t) * wide}px, ${Math.sin(t) * 24 - q * 0.6}px) scale(${1 + Math.sin(t) * 0.35})`, opacity: q === 0 || q === turns * 12 ? 0 : 1 };
            }), { duration: ms, easing: 'linear', fill: 'both' });
            setTimeout(() => f.remove(), ms);
        }
        setTimeout(() => { dancing = false; }, ms);
    }
    let ballTimer = null;
    function ballPlan(data) {
        if (!data || data.ball_in == null) return;
        ballEnd = performance.now() + data.ball_left * 1000;
        clearTimeout(ballTimer);
        ballTimer = setTimeout(() => { if (!document.hidden) sync(true); }, data.ball_in * 1000 + 150);  // its figures and the dance come with the answer
        if (data.ball_left > 2 && !busy()) iceBall(data.ball_left * 1000);
    }
    ballPlan(game);
    const POKE = {
        // An elf jumps for joy (squash, leap, landing); now and then (1 time in 6) it does a somersault instead
        elf: t => (Math.random() < 1 / 6
            ? nudge(t, [{ transform: 'translateY(0) rotate(0)' }, { transform: 'translateY(-34px) rotate(180deg)' }, { transform: 'translateY(0) rotate(360deg)' }], 600, 'ease-in-out')
            : nudge(t, [{ transform: 'translateY(0) scale(1, 1)', offset: 0 }, { transform: 'translateY(0) scale(1.2, 0.75)', offset: 0.15 },
                { transform: 'translateY(-30px) scale(0.9, 1.15)', offset: 0.45 }, { transform: 'translateY(-34px) scale(1, 1)', offset: 0.55 },
                { transform: 'translateY(0) scale(1.15, 0.85)', offset: 0.85 }, { transform: 'translateY(0) scale(1, 1)', offset: 1 }], 650, 'ease-out')),
        snowman: t => nudge(t, [{ transform: 'scale(1, 1)' }, { transform: 'scale(1.25, 0.7)' }, { transform: 'scale(0.85, 1.25)' }, { transform: 'scale(1.05, 0.95)' }, { transform: 'scale(1, 1)' }], 650, 'ease-out'),
        fir_tree: t => nudge(t, [{ transform: 'rotate(0)' }, { transform: 'rotate(-12deg)' }, { transform: 'rotate(10deg)' }, { transform: 'rotate(-6deg)' }, { transform: 'rotate(3deg)' }, { transform: 'rotate(0)' }], 700, 'ease-out'),
        divine_elf: t => nudge(t, [{ transform: 'scale(1, 1)' }, { transform: 'scale(1.05, 0.93)' }, { transform: 'scale(0.97, 1.05)' }, { transform: 'scale(1.03, 0.96)' }, { transform: 'scale(1, 1)' }], 700, 'ease-in-out'),
        divine_snowman: t => POKE.divine_elf(t),
        ice_king: t => kingStrike(t),
        ice_queen: t => { queenCast(t); return nudge(t, [{ transform: 'translateY(0)' }, { transform: 'translateY(-8px)' }, { transform: 'translateY(0)' }], 500); },
        reindeer: t => nudge(t, [{ transform: 'translateY(0) rotate(0)' }, { transform: 'translateY(-26px) rotate(-14deg)' }, { transform: 'translateY(0) rotate(0)' }], 550),
        workshop: t => {
            setLit(t, t.dataset.lit !== '1');
            t.classList.add('is-puff');
            setTimeout(() => t.classList.remove('is-puff'), 2400);
            return nudge(t, [{ transform: 'translateY(0)' }, { transform: 'translateY(-8px) scale(1.08)' }, { transform: 'translateY(0)' }], 350);
        },
        north_star: t => nudge(t, [{ transform: 'scale(1) rotate(0)' }, { transform: 'scale(1.8) rotate(144deg)' }, { transform: 'scale(1) rotate(360deg)' }], 700, 'ease-in-out'),
        sleigh: t => nudge(t, [{ transform: 'translateY(0) rotate(0)' }, { transform: 'translateY(-18px) rotate(-12deg)' }, { transform: 'translateY(0) rotate(0)' }], 500),
        bells: t => { Sound.ping(1568, 0.1); return nudge(t.firstElementChild, [{ transform: 'rotate(0)' }, { transform: 'rotate(30deg)' }, { transform: 'rotate(-30deg)' }, { transform: 'rotate(15deg)' }, { transform: 'rotate(0)' }], 700); },
        mittens: t => nudge(t, [{ transform: 'rotate(0)' }, { transform: 'rotate(25deg)' }, { transform: 'rotate(-20deg)' }, { transform: 'rotate(0)' }], 700),
        fireplace: t => nudge(t, [{ transform: 'scale(1)' }, { transform: 'scale(1.3, 1.5)' }, { transform: 'scale(1)' }], 500),
        hot_chocolate: t => nudge(t, [{ transform: 'rotate(0)' }, { transform: 'translateY(-10px) rotate(-25deg)' }, { transform: 'rotate(0)' }], 600),
    };
    if (scene) {
        let thrown = 0;
        scene.addEventListener('click', e => {
            if (justDropped) return;
            const thing = e.target.closest('.xm-thing');
            const santa = e.target.closest('.xm-santa');
            if (e.target.closest('.xm-celestial')) { pokeSky(); return; }
            if (!thing && !reduceMotion && thrown < 6) {  // nothing there: a snowball lands on the spot
                const s = scene.getBoundingClientRect();
                // Santa flies on while the ball is in the air: thrown a little ahead of him
                const x = e.clientX - s.left + (santa ? s.width * 0.047 : 0), y = e.clientY - s.top;
                thrown += 1;
                tossBall(s.width * later(0.3, 0.7), s.height, x, y, 420, () => {
                    thrown -= 1;
                    Sound.ping(440, 0.04);
                    if (santa) santaHit(santa);
                    else if (!lite && y < s.height - groundHeight() - 20) firework(x, y);
                });
                return;
            }
            if (!thing || thing.dataset.poked) return;
            const key = thing.dataset.thing;
            thing.dataset.poked = '1';
            setTimeout(() => { delete thing.dataset.poked; }, 650);
            const sbox = scene.getBoundingClientRect(), box = thing.getBoundingClientRect();
            const x = box.left - sbox.left + box.width / 2, y = box.top - sbox.top;
            if (!reduceMotion) {
                (POKE[key] || POKE.elf)(thing);
                sparks(x, y + box.height / 2, key === 'fireplace' ? 14 : 10, key === 'fireplace' ? ['#f5c542', '#f97316', '#e5483a'] : null);
                if (key === 'fir_tree') shedSnow(x, y, box);
            }
            if (SAY[key] && Math.random() < 0.7) bubble(x, y - 6, pick(SAY[key]));
            Sound.ping(null, 0.08);
        });
    }

    // ---- 12. Toys: the elves, the snowmen, the firs and the houses can be picked up, carried, dropped and thrown (just for fun).
    // Mouse: press and move. Touch: hold a moment, so that a swipe still scrolls the page. One loop, running only while
    // something is held or in the air ----
    const TOYS = { elf: 0.5, snowman: 0.3, fir_tree: 0.12, workshop: 0.15 };
    // In the sky, nothing falls: what is thrown glides (drag: how fast it slows down) and stays where it stops; what hangs
    // from a line springs back to its place
    const SKY = { north_star: 1.5, comet: 0.55, sky_hourglass: 2, cosmic_hourglass: 2, winter_heart: 2.2, sleigh: 1.8 };
    const HUNG = ['bells', 'mittens', 'santa_gloves'];
    const TRAIL = { north_star: ['#f5c542', '#fff3c4'], comet: ['#9fe7ff', '#ffffff', '#6fb6ff'], winter_heart: ['#ff8ad8', '#9fe7ff'], sleigh: ['#f5c542', '#ffffff'] };
    const CHIME = { north_star: 1568, comet: 1319, winter_heart: 1047, sleigh: 784, bells: 2093 };  // how much each one bounces
    const GRAB = {
        elf: [T('Hé, pose-moi !', 'Hey, put me down!'), T('Je vole !', 'I’m flying!'), T('Wouhou !', 'Woohoo!')],
        snowman: [T('Doucement !', 'Easy!'), T('J’ai le vertige !', 'I’m dizzy!')],
        fir_tree: [T('Mes racines !', 'My roots!')],
        north_star: [T('Fais un vœu !', 'Make a wish!')],
        comet: [T('Accroche-toi !', 'Hold on!')],
        sky_hourglass: [T('Le temps recule !', 'Time runs backwards!')],
        cosmic_hourglass: [T('Le temps recule !', 'Time runs backwards!')],
        sleigh: [T('Qui conduit ?', 'Who is driving?')],
        workshop: [T('On déménage ?', 'Are we moving?'), T('Ma vaisselle !', 'My dishes!')],
    };
    const LANDED = [T('Encore !', 'Again!'), T('Ouille !', 'Ouch!'), T('Même pas mal !', 'Didn’t hurt!')];
    const toys = new Map();
    let toysAt = 0, justDropped = false, everHeld = false;
    try { everHeld = localStorage.getItem('hgXmasToy') === '1'; } catch (e) { /* private mode */ }
    const between = (n, min, max) => Math.min(max, Math.max(min, n));
    const groundHeight = () => scene.querySelector('.xm-scene-ground').offsetHeight;
    function hold() {
        const { thing, id } = grip, key = thing.dataset.thing;
        // Measured at rest, not in the middle of a jump
        thing.getAnimations().forEach(move => { if (!move.animationName) move.finish(); });
        const s = scene.getBoundingClientRect(), box = thing.getBoundingClientRect();
        // A copy is carried in front of the hourglass, the real one stays hidden in the village until it lands
        const node = thing.cloneNode(true);
        const t = { thing, node, key, px: node.querySelector('.xm-px'), a: 0 };
        t.drag = SKY[key];
        t.hung = HUNG.includes(key);
        t.sky = t.hung || t.drag != null;
        // x: middle, y: height above the bottom of the scene (6: margin of the sprites of the ground)
        Object.assign(t, { x: box.left - s.left + box.width / 2, y: s.bottom - box.bottom + (t.sky ? 0 : 6), vx: 0, vy: 0, held: true, hits: 0, onto: null,
            w: s.width, h: s.height, ground: groundHeight(), tall: box.height });
        t.floor = between(t.y, t.ground * 0.05, t.ground * 0.854);
        t.from = t.floor;
        t.home = [t.x, t.y];
        t.dx = grip.x0 - s.left - t.x;
        t.dy = s.bottom - grip.y0 - t.y;
        grip.toy = t;
        toys.set(thing, t);
        thing.classList.add('is-held');
        node.removeAttribute('data-thing');
        Object.assign(node.style, { left: '0', top: 'auto', bottom: '0', zIndex: 1 });
        front.appendChild(node);
        drawToy(t);
        scene.classList.add('is-holding');
        try { scene.setPointerCapture(id); } catch (e) { /* pointer already gone */ }
        if (!everHeld) { everHeld = true; try { localStorage.setItem('hgXmasToy', '1'); } catch (e) { /* private mode */ } }
        if (GRAB[key] && Math.random() < 0.7) bubble(t.x, t.h - t.y - t.tall, pick(GRAB[key]));
        if (key === 'winter_heart') hearts(t.x, t.h - t.y - t.tall / 2, lite ? 3 : 7);
        Sound.ping(CHIME[key] || 988, 0.06);
        if (!toysAt) { toysAt = performance.now(); requestAnimationFrame(toysFrame); }
    }
    function drawToy(t) {
        t.node.style.translate = `${t.x.toFixed(1)}px ${(-t.y).toFixed(1)}px`;
        if (t.px) t.px.style.rotate = t.a.toFixed(1) + 'deg';
    }
    function toysFrame(now) {
        const dt = between((now - toysAt) / 1000, 0.001, 0.04);
        toysAt = now;
        toys.forEach(t => {
            if (t.held) {
                const s = scene.getBoundingClientRect();
                const x = between(grip.x - s.left - t.dx, 8, t.w - 8), y = between(s.bottom - grip.y - t.dy, t.ground * 0.05, t.h - 20);
                t.vx += ((x - t.x) / dt - t.vx) * 0.35;
                t.vy += ((y - t.y) / dt - t.vy) * 0.35;
                t.x = x;
                t.y = y;
                t.a += (between(t.vx * 0.04, -40, 40) - t.a) * 0.2;
                // Held over the snow: it will stand right there. Let go in the air: it falls back at the depth it came from
                if (t.sky) trail(t, now);
                else if (y <= t.ground * 0.854) {
                    t.floor = y;
                    t.node.style.setProperty('--k', depthAt(y / t.ground, t.key).scale.toFixed(2));
                }
            } else if (t.sky) {
                if (glide(t, dt, now)) { settleSky(t); return; }
            } else {
                t.vy -= 2200 * dt;
                if (t.chute) {  // an elf let go from high up comes down slowly
                    t.vy = Math.max(t.vy, -150);
                    t.vx = Math.sin(now / 420) * 45;
                    t.a = -t.vx * 0.2;
                }
                t.x += t.vx * dt;
                t.y += t.vy * dt;
                if (t.x < 8 || t.x > t.w - 8) { t.x = between(t.x, 8, t.w - 8); t.vx *= -0.6; }
                if (t.y > t.h - 20) { t.y = t.h - 20; t.vy = Math.min(0, t.vy); }
                bump(t);
                if ((t.key === 'elf' || t.key === 'snowman') && !t.chute) t.a += between(t.vx * 0.9, -700, 700) * dt;
                if (t.y <= t.floor && t.vy <= 0) {
                    const hit = -t.vy;
                    t.y = t.floor;
                    if (!t.hits++) landToy(t, hit);
                    t.vy = hit * TOYS[t.key];
                    t.vx *= 0.6;
                    if (t.vy < 140) { settleToy(t); return; }
                }
            }
            drawToy(t);
        });
        if (toys.size) requestAnimationFrame(toysFrame); else toysAt = 0;
    }
    // One step of what floats; true once it has stopped
    function glide(t, dt, now) {
        if (t.hung) {  // on a spring
            t.vx += ((t.home[0] - t.x) * 190 - t.vx * 7) * dt;
            t.vy += ((t.home[1] - t.y) * 190 - t.vy * 7) * dt;
            t.x += t.vx * dt;
            t.y += t.vy * dt;
            t.a = between(t.vx * 0.05, -40, 40);
            return Math.hypot(t.vx, t.vy) < 25 && Math.hypot(t.x - t.home[0], t.y - t.home[1]) < 2;
        }
        const slow = Math.exp(-t.drag * dt), low = t.ground + 24;
        t.vx *= slow;
        t.vy *= slow;
        if (t.y < low) t.vy += 1400 * dt;  // too low: it floats back up to the sky
        t.x += t.vx * dt;
        t.y += t.vy * dt;
        if (t.key === 'comet') {  // goes round: out on one side, back on the other
            if (t.x > t.w + 40) t.x = -40; else if (t.x < -40) t.x = t.w + 40;
        } else {
            if (t.x < 14 || t.x > t.w - 14) { t.x = between(t.x, 14, t.w - 14); t.vx *= -0.7; }
            bump(t);
        }
        if (t.y > t.h - t.tall - 8) { t.y = t.h - t.tall - 8; t.vy *= -0.6; }
        const speed = Math.hypot(t.vx, t.vy);
        if (t.key === 'north_star' && speed > 150) t.a += between(t.vx * 0.9, -700, 700) * dt;
        else if (t.key === 'north_star') t.a += (Math.round(t.a / 360) * 360 - t.a) * Math.min(1, 6 * dt);
        else t.a = between(t.vx * 0.04, -30, 30);
        trail(t, now);
        return speed < 22 && t.y >= low && t.x > 0 && t.x < t.w && Math.abs(t.a - Math.round(t.a / 360) * 360) < 4;
    }
    function trail(t, now) {
        if (lite || !TRAIL[t.key] || now - (t.trailAt || 0) < 28 || Math.hypot(t.vx, t.vy) < 160) return;
        t.trailAt = now;
        const bit = document.createElement('i');
        bit.className = 'xm-trail';
        bit.style.left = t.x + later(-6, 6) + 'px';
        bit.style.top = t.h - t.y - t.tall / 2 + later(-6, 6) + 'px';
        bit.style.setProperty('--c', pick(TRAIL[t.key]));
        front.prepend(bit);
        setTimeout(() => bit.remove(), 700);
    }
    // Back in the sky: it stays there (kept on this device), a sleigh drives on from there, what hangs is home
    function settleSky(t) {
        const { thing, key } = t;
        toys.delete(thing);
        t.node.remove();
        const top = +((t.h - t.y - thing.offsetHeight) / t.h * 100).toFixed(2);
        thing.classList.remove('is-held');
        if (t.hung) return;
        thing.style.top = top + '%';
        if (key === 'sleigh') {  // its ride goes from -15 % to 115 % of the scene
            thing.style.animationDelay = -parseFloat(thing.style.getPropertyValue('--dur')) * ((t.x - thing.offsetWidth / 2) / t.w + 0.15) / 1.3 + 's';
            return;
        }
        const left = +(t.x / t.w * 100).toFixed(2);
        thing.style.left = left + '%';
        moved[key + thing.dataset.n] = [left, top];
        try { localStorage.setItem('hgXmasMoved', JSON.stringify(moved)); } catch (e) { /* private mode */ }
    }
    // Thrown at the hourglass, it bounces off it (nothing is earned: it is not a click)
    function overGlass(t) {
        const y = t.h - t.y - t.tall / 2;
        return t.glass && t.x > t.glass.left && t.x < t.glass.right && y > t.glass.top && y < t.glass.bottom;
    }
    function bump(t) {
        const over = overGlass(t);
        if (over && !t.over && Math.hypot(t.vx, t.vy) > 300) {
            const side = Math.min(Math.abs(t.x - t.glass.left), Math.abs(t.x - t.glass.right));
            const top = Math.abs(t.h - t.y - t.tall / 2 - t.glass.top);
            if (side < top) { t.x = t.vx > 0 ? t.glass.left : t.glass.right; t.vx *= -0.6; } else { t.y += t.vy < 0 ? 6 : -6; t.vy *= -0.5; }
            hit();
            smallPuff(t.x, t.h - t.y - t.tall / 2, front);
            Sound.ping(523, 0.08);
            if (t.key === 'elf' && !t.boing) { t.boing = true; bubble(t.x, t.h - t.y - t.tall, T('Boing !', 'Boing!')); }
            t.over = overGlass(t);
            return;
        }
        t.over = over;
    }
    // First touch of the snow: a puff, the neighbours jump, a snowman thrown too hard breaks and gets back up
    function landToy(t, hit) {
        if (hit < 300) return;
        const top = t.h - t.y;
        smallPuff(t.x, top - 4);
        Sound.ping(hit > 900 ? 262 : 392, 0.08);
        if (t.key === 'snowman' && hit > 1000) {
            t.broken = true;
            [-18, 18].forEach(d => smallPuff(t.x + d, top - 10));
            bubble(t.x, top - 26, T('Ma carotte !', 'My carrot!'));
        } else if (t.key === 'elf' && Math.random() < 0.6) bubble(t.x, top - t.tall, pick(LANDED));
        if (lite || hit < 700) return;
        const s = scene.getBoundingClientRect();
        ofKind('elf').filter(elf => elf !== t.thing && !toys.has(elf)).map(elf => [elf, elf.getBoundingClientRect()])
            .filter(([, b]) => Math.abs(b.left - s.left + b.width / 2 - t.x) < 100 && Math.abs(b.bottom - s.top - top) < 70).slice(0, 6)
            .forEach(([elf]) => nudge(elf, [{ transform: 'translateY(0)' }, { transform: 'translateY(-16px)' }, { transform: 'translateY(0)' }], 360));
        // The snowmen around fall like pins, then get back up
        const pins = ofKind('snowman').filter(man => man !== t.thing && !toys.has(man)).map(man => [man, man.getBoundingClientRect()])
            .map(([man, b]) => [man, b.left - s.left + b.width / 2 - t.x, b.bottom - s.top - top])
            .filter(([, dx, dy]) => Math.abs(dx) < 90 && Math.abs(dy) < 50).slice(0, 8);
        pins.forEach(([man, dx]) => {
            const lie = `rotate(${dx < 0 ? -84 : 84}deg)`;
            nudge(man, [{ transform: 'rotate(0)' }, { transform: lie, offset: 0.18 }, { transform: lie, offset: 0.65 }, { transform: 'rotate(0)' }], 1700, 'ease-in-out');
        });
        if (pins.length >= 3) bubble(t.x, top - 40, T('Strike !', 'Strike!'));
    }
    // Back in the village: a snowman or a fir stays there (kept on this device), an elf walks on from there
    function settleToy(t) {
        const { thing, key } = t, f = between(t.floor / t.ground, 0.05, 0.854), spot = depthAt(f, key);
        const px = thing.querySelector('.xm-px');
        toys.delete(thing);
        t.node.remove();
        thing.classList.remove('is-held');
        thing.style.zIndex = spot.z;
        thing.style.setProperty('--k', spot.scale.toFixed(2));
        if (key === 'elf') {
            thing.style.left = '';
            thing.style.bottom = onGround((f + 14 / t.ground).toFixed(3), 14);
            const way = (t.x / t.w + 0.05) / 1.1;  // the walk goes from -5 % to 105 % of the scene
            thing.style.animationDelay = -parseFloat(thing.style.getPropertyValue('--dur')) * (thing.classList.contains('is-back') ? 1 - way : way) + 's';
        } else {
            const left = +(t.x / t.w * 100).toFixed(2);
            thing.style.left = left + '%';
            thing.style.bottom = onGround(f.toFixed(3));
            moved[key + thing.dataset.n] = [left, +f.toFixed(3)];
            try { localStorage.setItem('hgXmasMoved', JSON.stringify(moved)); } catch (e) { /* private mode */ }
        }
        if (t.broken && px) {
            px.animate([{ scale: '1.5 0.15' }, { scale: '1.5 0.15', offset: 0.55 }, { scale: '0.9 1.15', offset: 0.85 }, { scale: '1 1' }], { duration: 1500, easing: 'ease-out' });
        } else {
            nudge(thing, [{ transform: 'scale(1, 1)' }, { transform: 'scale(1.15, 0.8)' }, { transform: 'scale(1, 1)' }], 220);
        }
        if (t.onto && t.onto.isConnected) meet(t, t.onto);
    }
    // Dropped on something: an elf goes into a house to warm up, enjoys the fire or the chocolate; the rest reacts
    function meet(t, other) {
        const key = other.dataset.thing;
        const s = scene.getBoundingClientRect(), box = other.getBoundingClientRect();
        const x = box.left - s.left + box.width / 2, y = box.top - s.top;
        if (t.key === 'elf' && key === 'workshop') {
            const elf = t.thing;
            elf.classList.add('is-inside');
            setLit(other, true);
            other.classList.add('is-puff');
            bubble(x, y - 4, T('Bien au chaud !', 'Nice and warm!'));
            Sound.ping(659, 0.08);
            setTimeout(() => {
                other.classList.remove('is-puff');
                elf.classList.remove('is-inside');
                POKE.elf(elf);
            }, 2600);
            return;
        }
        if (t.key === 'elf' && key === 'fireplace') bubble(x, y - 4, T('Ahh, il fait bon !', 'Ahh, so cozy!'));
        else if (t.key === 'elf' && key === 'hot_chocolate') bubble(x, y - 4, T('Miam, du chocolat !', 'Yum, chocolate!'));
        (POKE[key] || POKE.elf)(other);
        Sound.ping(null, 0.06);
    }
    function release(dropped) {
        if (!grip) return;
        clearTimeout(grip.timer);
        const t = grip.toy, { x, y } = grip;
        grip = null;
        if (!t) return;
        scene.classList.remove('is-holding');
        t.held = false;
        const s = scene.getBoundingClientRect(), g = hgEl.getBoundingClientRect();
        t.glass = { left: g.left - s.left, right: g.right - s.left, top: g.top - s.top, bottom: g.bottom - s.top };
        t.over = overGlass(t);
        if (!t.sky && t.y > t.ground * 0.854) {
            t.floor = t.from;
            t.node.style.setProperty('--k', depthAt(t.from / t.ground, t.key).scale.toFixed(2));
        }
        t.vx = dropped ? between(t.vx, -1500, 1500) : 0;
        t.vy = dropped ? between(t.vy, -1500, 1500) : 0;
        if (Math.hypot(t.vx, t.vy) < 300) {
            t.vx = t.vy = t.a = 0;
            const at = document.elementsFromPoint(x, y);
            if (dropped && bearNode && at.some(n => bearNode.contains(n))) bearHug(t);
            if (t.key === 'north_star') starOnTree(at, s);
            if (t.key === 'elf' && t.y - t.floor > 200) {
                t.chute = document.createElement('i');
                t.chute.className = 'xm-chute';
                t.node.appendChild(t.chute);
            }
            const under = at.map(n => n.closest('.xm-thing')).filter(n => n && n !== t.thing && !toys.has(n));
            // In a packed village an elf still finds the house, the fire or the chocolate behind the others
            t.onto = (t.key === 'elf' && under.find(n => ['workshop', 'fireplace', 'hot_chocolate'].includes(n.dataset.thing))) || under[0] || null;
        }
        justDropped = true;  // the click that follows is not a click on the village
        setTimeout(() => { justDropped = false; }, 60);
    }
    if (scene && !reduceMotion) {
        scene.addEventListener('pointerdown', e => {
            const thing = e.target.closest('.xm-thing');
            if (e.button || grip || !thing || !(thing.dataset.thing in TOYS || thing.dataset.thing in SKY || HUNG.includes(thing.dataset.thing))) return;
            grip = { thing, id: e.pointerId, x0: e.clientX, y0: e.clientY, x: e.clientX, y: e.clientY, touch: e.pointerType === 'touch' };
            if (grip.touch) grip.timer = setTimeout(hold, 220);
        });
        window.addEventListener('pointermove', e => {
            if (!grip || e.pointerId !== grip.id) return;
            grip.x = e.clientX;
            grip.y = e.clientY;
            if (grip.toy || Math.hypot(grip.x - grip.x0, grip.y - grip.y0) < 6) return;
            if (grip.touch) release(false); else hold();
        });
        window.addEventListener('pointerup', e => { if (grip && e.pointerId === grip.id) release(true); });
        window.addEventListener('pointercancel', e => { if (grip && e.pointerId === grip.id) release(false); });
        // On the whole game, not only the village: the layer of the hourglass is wider than what it shows
        play.addEventListener('touchmove', e => { if (grip && grip.toy && e.cancelable) e.preventDefault(); }, { passive: false });
        scene.addEventListener('contextmenu', e => { if (grip) e.preventDefault(); });
        // Until the member tried it once, an elf asks for it now and then
        setInterval(() => {
            const elves = everHeld || busy() ? [] : ofKind('elf');
            if (!elves.length) return;
            const s = scene.getBoundingClientRect(), box = pick(elves).getBoundingClientRect(), x = box.left - s.left + box.width / 2;
            if (x > 50 && x < s.width - 50) bubble(x, box.top - s.top - 4, T('Attrape-moi !', 'Catch me!'));
        }, 9000);
    }

    // ---- 13. The mouse brings the village to life: the snow swirls around it, the bear likes to be stroked,
    // Santa can be hit by a snowball (just for fun, nothing is earned) ----
    function hearts(x, y, n) {
        for (let i = 0; i < n; i++) {
            const h = document.createElement('i');
            h.className = 'xm-heart';
            h.textContent = '♥';
            h.style.left = x + later(-30, 30) + 'px';
            h.style.top = y + later(-10, 14) + 'px';
            h.style.animationDelay = i * 90 + 'ms';
            h.style.opacity = '0';
            h.style.setProperty('--dx', later(-20, 20) + 'px');
            front.appendChild(h);
            setTimeout(() => h.remove(), 1250 + i * 90);
        }
    }
    function bearHearts() {
        const s = scene.getBoundingClientRect(), b = bearNode.getBoundingClientRect();
        if (!reduceMotion) hearts(b.left - s.left + b.width / 2, b.top - s.top + b.height * 0.3, lite ? 3 : 6);
        Sound.ping(784, 0.08);
    }
    // A villager dropped on the bear
    function bearHug(t) {
        bearHearts();
        bearSays(!bearAwake() ? T('Zzz… doudou…', 'Zzz… cuddly…') : t.key === 'elf' ? T('Câlin !', 'Hug!') : T('Pour moi ?', 'For me?'));
    }
    function santaHit(ride) {
        if (!ride.isConnected) return;
        let say = ride.querySelector('.xm-santa-say');
        if (!say) { say = document.createElement('b'); say.className = 'xm-santa-say'; ride.appendChild(say); }
        say.textContent = pick([T('Bien visé !', 'Nice shot!'), T('Hé ! Qui a lancé ça ?', 'Hey! Who threw that?'), T('Attention à ta liste !', 'Mind your wish list!')]);
        nudge(ride, [{ transform: 'rotate(0)' }, { transform: 'translateY(8px) rotate(5deg)' }, { transform: 'translateY(-4px) rotate(-3deg)' }, { transform: 'rotate(0)' }], 600);
    }
    // A snowball that bursts in the sky: a small firework
    function firework(x, y) {
        const color = pick([['#f5c542', '#fff3c4'], ['#ff8ad8', '#ffffff'], ['#6fb6ff', '#9fe7ff'], ['#5fd58d', '#e5483a']]);
        sparks(x, y, 12, color);
        setTimeout(() => sparks(x, y, 8, color), 130);
        Sound.ping(pick([1047, 1175, 1319, 1568]), 0.05);
    }
    // A star held out to a fir: the fir lights up, the star goes back to the sky
    function starOnTree(at, s) {
        const tree = at.map(n => n.closest('.xm-thing')).find(n => n && n.dataset.thing === 'fir_tree');
        if (!tree) return;
        const b = tree.getBoundingClientRect(), x = b.left - s.left + b.width / 2, y = b.top - s.top;
        POKE.fir_tree(tree);
        sparks(x, y + 6, 16, ['#f5c542', '#fff3c4', '#e5483a', '#5fd58d']);
        bubble(x, y - 6, T('Je brille !', 'I’m shining!'));
        [1047, 1319, 1568].forEach((hz, i) => setTimeout(() => Sound.ping(hz, 0.07), i * 90));
    }
    // The moon or the sun
    function pokeSky() {
        const s = scene.getBoundingClientRect(), b = sky.getBoundingClientRect(), x = b.left - s.left + b.width / 2, y = b.top - s.top;
        const night = phase === 'night' || phase === 'dusk';
        if (!reduceMotion) {
            nudge(sky, night ? [{ transform: 'rotate(0)' }, { transform: 'rotate(-22deg)' }, { transform: 'rotate(16deg)' }, { transform: 'rotate(0)' }]
                : [{ transform: 'rotate(0) scale(1)' }, { transform: 'rotate(90deg) scale(1.25)' }, { transform: 'rotate(180deg) scale(1)' }], 900, 'ease-in-out');
            sparks(x, y + b.height / 2, 12, night ? ['#dfe9ff', '#9fb8ff', '#ffffff'] : ['#f5c542', '#ffe9a8', '#ff9d4d']);
        }
        bubble(x, y - 4, night ? pick([T('Chut, je dors…', 'Shh, I’m sleeping…'), T('Bonne nuit, village !', 'Good night, village!')]) : pick([T('Je chauffe, je chauffe !', 'Warming up!'), T('Attention, la neige fond !', 'Careful, the snow is melting!')]));
        Sound.ping(night ? 523 : 880, 0.07);
    }
    if (scene && !reduceMotion) {
        let sceneBox = null, boxAt = 0, rub = 0, rubX = 0, rubWay = 0, rubAt = 0, purrAt = -1e9;
        window.addEventListener('scroll', () => { sceneBox = null; }, { passive: true });
        play.addEventListener('pointermove', e => {
            if (e.pointerType === 'touch' || lite || busy()) return;
            const now = performance.now();
            if (!sceneBox || now - boxAt > 1000) { sceneBox = scene.getBoundingClientRect(); boxAt = now; }
            mouse.x = e.clientX - sceneBox.left;
            mouse.y = e.clientY - sceneBox.top;
            mouse.vx = between(mouse.vx + e.movementX * 0.12, -9, 9);
            mouse.vy = between(mouse.vy + e.movementY * 0.12, -9, 9);
        }, { passive: true });
        // Stroked: the mouse goes back and forth over the bear
        play.addEventListener('pointermove', e => {
            if (!bearNode || grip || !bearNode.contains(e.target)) return;
            const now = performance.now(), way = Math.sign(e.clientX - rubX);
            if (now - rubAt > 600) { rub = 0; rubX = e.clientX; rubWay = 0; rubAt = now; return; }
            if (Math.abs(e.clientX - rubX) < 8) return;
            if (way !== rubWay) rub += 1;
            rubWay = way;
            rubX = e.clientX;
            rubAt = now;
            if (rub < 4 || now - purrAt < 4000) return;
            rub = 0;
            purrAt = now;
            bearHearts();
            bearSays(bearAwake() ? pick([...(bearFed() ? [T('Miam, encore du miel !', 'Yum, more honey!'), T('J’ai les pattes qui collent !', 'My paws are sticky!')] : []), T('Hihi, ça chatouille !', 'Hee hee, that tickles!'), T('Encore des papouilles !', 'More cuddles!')]) : T('Mmh… encore cinq minutes…', 'Mmh… five more minutes…'));
        }, { passive: true });
    }

    // ---- Tooltip of an upgrade: what it makes now (and its share of the production), what the next purchase adds,
    // how long it takes to pay for itself, and the next tier. Same rules as the server (app/events/christmas.py).
    function ratesOf(levels) {
        let perClick = 1, perSecond = 0, clickMult = 1, autoMult = 1, share = 0, clickRate = 0, unshared = 0, rated = 0, late = 0;
        UPG.forEach(u => {
            const level = levels[u.key] || 0;
            if (!level) return;
            const boost = boostOf(level);
            if (u.kind === 'click') perClick += u.value * level * boost;
            else if (u.kind === 'auto') {
                perSecond += u.value * level * boost;
                if (u.shared === false) unshared += u.value * level * boost;  // the frost gloves leave it out
                if (u.rated) rated += u.value * level * boost;  // the only one Santa's gloves count
            }
            else if (u.kind === 'click_mult') clickMult *= u.value;
            else if (u.kind === 'auto_mult') autoMult *= u.value;
            else if (u.kind === 'click_share') share += u.value;
            else if (u.kind === 'click_rate') clickRate += u.value * level;
            else if (u.kind === 'auto_add') late += u.value * (Math.pow(u.step, level) - 1) / (u.step - 1);  // the production alone, never the clicks
        });
        autoMult *= game.duo_mult || 1;
        perSecond *= autoMult;
        const left = game.pact_x ?? 1;  // the pact with Santa
        return { click: (perClick * clickMult + share * (perSecond - unshared * autoMult) + clickRate * rated * autoMult) * left, second: (perSecond + late * (game.duo_mult || 1)) * left };
    }
    const amount = n => (n >= 10 ? big(n) : fmtRate.format(n));
    function duration(seconds) {
        if (!isFinite(seconds)) return '–';
        if (seconds < 60) return T('{n} s', '{n} s', { n: Math.max(1, Math.round(seconds)) });
        if (seconds < 3600) return T('{n} min', '{n} min', { n: Math.round(seconds / 60) });
        const minutes = Math.round(seconds / 60), h = Math.floor(minutes / 60), m = minutes % 60;
        return h >= 48 ? T('{n} j', '{n} d', { n: Math.round(h / 24) }) : T('{h} h {m} min', '{h} h {m} min', { h, m });
    }
    // The color of a tier in a tooltip: the same for every upgrade (darker on the light theme)
    const tierInk = tier => `--tier:${TIERS[tier].main};--tier-dark:${TIERS[tier].dark}`;
    const wholePercent = new Intl.NumberFormat(HG.locale, { style: 'percent', maximumFractionDigits: 0 });
    function tipHtml(item) {
        if (item.dataset.info) return `<p class="is-info">${HG.esc(item.dataset.info)}</p>`;
        if (item.dataset.player) return makingHtml(item.dataset.player);
        if (item === honeyPot) return honeyHtml();
        if (item === sledPot) return sledHtml();
        if (item.dataset.bell) return bellRing.tip(item);
        if (item === chestPot) return chestHtml();
        const key = item.dataset.key, u = VALUE[key];
        if (!u) return '';
        if (u.kind === 'helper') {
            const makes = game.bear || u.value * ratesOf(game.levels).click;
            return `<h4>${HG.esc(u.name)}</h4><dl><dt>${HG.esc(T('Réveillé, il rapporte', 'Awake, it makes'))}</dt><dd class="is-up">${HG.esc(T('{n} /s', '{n} /s', { n: amount(makes) }))}</dd></dl>`
                + `<p>${HG.esc(T('Réveillé, il clique à la limite : 10 par seconde. Pendant un bonus, elle passe à 20 : clique avec lui !', 'Awake, it clicks at the limit: 10 per second. During a bonus it goes up to 20: click along!'))}</p>`;
        }
        // Still wrapped in garlands: nothing tells what it is, only when it opens
        if (item.classList.contains('is-far')) {
            if (u.need) {
                // Opened by another upgrade: its name stays hidden too while it is itself under the garlands
                const [other, wanted] = u.need, has = game.levels[other] || 0;
                return `<h4>${HG.esc(T('Amélioration verrouillée', 'Locked upgrade'))}</h4><dl>`
                    + `<dt>${HG.esc(T('S’ouvre avec', 'Opens with'))}</dt><dd>${HG.esc(T('{name} niv. {n}', '{name} lvl {n}', { name: has ? VALUE[other].name : '???', n: wanted }))}</dd>`
                    + `<dt>${HG.esc(T('Ton niveau', 'Your level'))}</dt><dd>${has} / ${wanted}</dd></dl>`;
            }
            const open = game.costs[key] * 0.25;
            return `<h4>${HG.esc(T('Amélioration verrouillée', 'Locked upgrade'))}</h4><dl>`
                + `<dt>${HG.esc(T('S’ouvre à', 'Opens at'))}</dt><dd>${HG.esc(T('{n} flocons au total', '{n} snowflakes in total', { n: big(open) }))}</dd>`
                + `<dt>${HG.esc(T('Ton total', 'Your total'))}</dt><dd>${HG.esc(big(shown().total))}</dd></dl>`
                + `<p>${HG.esc(T('Les guirlandes tombent quand tu approches de son prix.', 'The garlands come off when you get close to its price.'))}</p>`;
        }
        const levels = game.levels, level = levels[key] || 0, once = item.classList.contains('is-once');
        const now = ratesOf(levels), without = ratesOf({ ...levels, [key]: 0 });
        const tier = tierOf(level, key);
        const rows = [];
        let share = null;
        const rateLong = (n, flakes, plus = '') => T('{p} par clic ({n} flocons)', '{p} per click ({n} snowflakes)', { p: plus + fmtPercent.format(u.value * n), n: amount(flakes) })
            .replace(/\(.*\)/, x => x.replace(/ /g, '\u00a0'));  // the snowflakes stay on one line
        const clicky = u.kind === 'click' || u.kind === 'click_mult' || u.kind === 'click_share' || u.kind === 'click_rate';
        // What it makes now
        if (!level) {
            rows.push([T('Maintenant', 'Now'), T('Pas encore achetée', 'Not bought yet')]);
        } else if (clicky) {
            const part = now.click - without.click;
            share = [T('Part de tes clics', 'Share of your clicks'), now.click ? part / now.click : 0];
            rows.push([T('Rapporte maintenant', 'Makes now'), u.kind === 'click_rate' ? rateLong(level, part) : T('+{n} par clic', '+{n} per click', { n: amount(part) }).replace('+', '')]);
        } else {
            const part = now.second - without.second;
            share = [T('Part de ta production', 'Share of your production'), now.second ? part / now.second : 0];
            rows.push([T('Rapporte maintenant', 'Makes now'), T('{n} /s', '{n} /s', { n: amount(part) })]);
        }
        if (share) rows.push([share[0], (share[1] > 0 && share[1] < 0.01 ? '< ' : '') + wholePercent.format(share[1] > 0 ? Math.max(0.01, share[1]) : 0)]);
        // What the next purchase adds
        const price = game.costs[key];
        let notes = '';
        if (frozen) {
            // nothing can be bought any more: only what it makes
        } else if (price != null) {
            const want = plan(key, level, price, shown().flakes, once);
            const next = level + want.n;
            const after = ratesOf({ ...levels, [key]: next });
            const plusSecond = after.second - now.second, plusClick = after.click - now.click;
            // Always what the purchase adds, for every upgrade
            rows.push([once ? T('Si tu l’achètes', 'If you buy it') : (want.n > 1 ? T('Niveaux {a} → {b}', 'Levels {a} → {b}', { a: level, b: next }) : T('Niveau suivant', 'Next level')),
                u.kind === 'click_rate' ? rateLong(want.n, plusClick, '+') : [plusSecond > 0 ? T('+{n} /s', '+{n} /s', { n: amount(plusSecond) }) : '', plusClick >= 0.05 && !u.rated ? T('+{n} par clic', '+{n} per click', { n: amount(plusClick) }) : ''].filter(Boolean).map(x => x.replace(/ /g, '\u00a0')).join('\n') || '–', true]);  // one line each
            if (plusSecond > 0) rows.push([T('Rentabilisé en', 'Pays for itself in'), duration(want.price / plusSecond)]);
        } else {
            rows.push(once ? [T('Achat', 'Purchase'), T('Acquis', 'Owned')] : [T('Niveau suivant', 'Next level'), T('Niveau maximum', 'Max level')]);
        }
        if (u.kind === 'click_rate') {
            const text = T('Chaque niveau ajoute à tes clics {p} de la production par seconde du Sablier céleste. Les clics de l’ours en profitent aussi.', 'Each level adds {p} of the Celestial hourglass’s production per second to your clicks. The bear’s clicks get it too.', { p: '|' });
            notes += `<p>${HG.esc(text).replace('|', `<b>${HG.esc(fmtPercent.format(u.value))}</b>`)}</p>`;
        } else if (price == null) {
            // no level left: how a level grows says nothing any more
        } else if (u.step) {
            notes += `<p>${HG.esc(T('Chaque niveau rapporte {n} % de plus que le précédent.', 'Each level makes {n}% more than the one before.', { n: Math.round((u.step - 1) * 100) }))}</p>`;
        } else if (!once) {
            notes += `<p>${HG.esc(T('Chaque niveau augmente aussi sa production de 2,8 %.', 'Each level also raises its output by 2.8%.'))}</p>`;
        }
        const tierName = tier ? `<em style="${tierInk(tier)}">${HG.esc(TIERS[tier].name)}</em>` : '';
        return `<h4>${HG.esc(u.name)}${tierName}</h4><dl>`
            + rows.map(([a, b, up]) => `<dt>${HG.esc(a)}</dt><dd${up ? ' class="is-up"' : ''}>${HG.esc(b)}</dd>`).join('') + `</dl>${notes}`;
    }
    function tipPlace() {
        if (!tipItem) return;
        const box = tipItem.getBoundingClientRect(), w = tip.offsetWidth, h = tip.offsetHeight;
        let left = box.left - w - 10, below = false;
        if (left < 8) left = Math.min(window.innerWidth - w - 8, box.right + 10);
        if (left + w > window.innerWidth - 8 || (tipItem.dataset.player && left < box.right)) { left = Math.max(8, Math.min(box.left, window.innerWidth - w - 8)); below = true; }
        let top = Math.min(Math.max(8, box.top + box.height / 2 - h / 2), window.innerHeight - h - 8);
        if (below) top = box.bottom + 8 + h > window.innerHeight ? box.top - h - 8 : box.bottom + 8;
        tip.style.left = left + 'px';
        tip.style.top = top + 'px';
    }
    function tipShow(item) {
        tipItem = item;
        tip.innerHTML = tipHtml(item);
        tip.hidden = false;
        tipPlace();
    }
    function tipHide() { tipItem?.classList.remove('is-open'); tipItem = null; tip.hidden = true; }
    items.forEach(item => {
        item.addEventListener('mouseenter', () => tipShow(item));
        item.addEventListener('mouseleave', tipHide);
        item.addEventListener('focus', () => tipShow(item));
        // A button that gets disabled (not enough snowflakes left) loses the focus: the mouse is still on it
        item.addEventListener('blur', () => { if (!item.matches(':hover')) tipHide(); });
    });
    document.querySelector('.xm-shop-list')?.addEventListener('scroll', tipHide, { passive: true });
    setInterval(() => {
        // Left while it was disabled: some browsers say nothing
        if (tipItem?.dataset.key && !tipItem.matches(':hover') && document.activeElement !== tipItem) tipHide();
        if (tipItem) { tip.innerHTML = tipHtml(tipItem); tipPlace(); }
    }, 400);

    // ---- 14. The reindeer: they fly over the village, and now and then one dives straight into a fir ----
    const CRASH = [T('Oups !', 'Oops!'), T('Qui a mis ce sapin là ?', 'Who put this fir here?'), T('Ma tête…', 'My head…')];
    const herdRest = new WeakMap();  // when each one sets off again
    function deerCrash(deer, fir, side) {
        const s = scene.getBoundingClientRect(), box = fir.getBoundingClientRect();
        const x = box.left - s.left + box.width / 2, y = box.top - s.top;
        deer.classList.add('is-down');  // sits in the snow for a moment
        POKE.fir_tree(fir);
        nudge(deer, [{ transform: 'translateX(0) rotate(0)' }, { transform: `translateX(${side * 26}px) translateY(-10px) rotate(${side * 14}deg)`, offset: 0.35 },
            { transform: `translateX(${side * 18}px) rotate(${side * -8}deg)`, offset: 0.65 }, { transform: 'translateX(0) rotate(0)' }], 900);
        if (!lite) {
            shedSnow(x, y, box);
            sparks(x + side * box.width * 0.3, y + box.height * 0.6, 8, ['#ffffff', '#c9dcf2', '#f5c542']);
        }
        if (Math.random() < 0.5) bubble(x + side * box.width * 0.5, y + box.height * 0.2, pick(CRASH));
    }
    function deerFly(deer) {
        const s = scene.getBoundingClientRect(), w = deer.offsetWidth, h = deer.offsetHeight;
        const x0 = parseFloat(deer.style.left) / 100 * s.width, y0 = parseFloat(deer.style.top) / 100 * s.height;
        const sky = s.height - groundHeight();
        const firs = Math.random() < 0.3 && !deer.classList.contains('is-down') ? ofKind('fir_tree').filter(t => t.offsetWidth && !t.classList.contains('is-held')) : [];
        let fir = firs.length ? pick(firs) : null, side = 0, x = s.width * later(0.06, 0.94), y = sky * later(0.25, 0.85) - h / 2;
        if (fir) {
            const box = fir.getBoundingClientRect(), middle = box.left - s.left + box.width / 2;
            side = x0 < middle ? -1 : 1;  // the side it comes from
            const at = middle + side * w * 0.4;
            if (Math.abs(at - x0) < 90 || at < 0 || at > s.width) fir = null;
            else { x = at; y = box.bottom - s.top - h * 0.9; }
        }
        const dx = x0 - x, dy = y0 - y;
        deer.dataset.back = x < x0 ? '1' : '0';
        deer.classList.toggle('is-back', x < x0);
        deer.classList.remove('is-down');
        deer.classList.add('is-running');
        Object.assign(deer.style, { left: (x / s.width * 100).toFixed(2) + '%', top: (y / s.height * 100).toFixed(2) + '%' });
        // Leans into its flight: nose down when it dives, up when it climbs
        const lean = between(Math.atan2(-dy, Math.abs(dx)) * 57, -20, 28) * (x < x0 ? -1 : 1);
        const run = deer.animate([{ translate: `${dx}px ${dy}px`, rotate: '0deg' }, { translate: `${dx * 0.75}px ${dy * 0.8 - (fir ? 24 : 0)}px`, rotate: lean.toFixed(1) + 'deg', offset: 0.25 },
            { translate: '0 0', rotate: (fir ? lean : 0).toFixed(1) + 'deg' }],
            { duration: Math.max(900, Math.hypot(dx, dy) / (fir ? 260 : 110) * 1000), easing: fir ? 'ease-in' : 'ease-in-out' });
        run.onfinish = () => {
            deer.classList.remove('is-running');
            const crash = fir && fir.isConnected && !fir.classList.contains('is-held') && !busy();
            herdRest.set(deer, performance.now() + (crash ? later(1600, 2600) : later(200, 2500)));
            if (crash) deerCrash(deer, fir, side);
        };
    }
    setInterval(() => {
        if (busy()) return;
        ofKind('reindeer').forEach(deer => {
            if (!deer.animate || deer.classList.contains('is-running') || performance.now() < (herdRest.get(deer) || 0)) return;
            deerFly(deer);
        });
    }, 600);

    // ---- Chat: messages of the players, with the pixel emoji each one unlocked (:key: and :key.N: for a tier) ----
    (() => {
        const box = el('xmChat');
        if (!box) return;
        const list = el('xmChatList');
        const form = el('xmChatForm');
        const input = el('xmChatInput');
        const picker = el('xmChatPicker');
        const pickBtn = el('xmChatEmoji');
        const note = el('xmChatNote');
        const noteText = '';
        const EXTRA = { flake: ICE_FLAKE,
            duo_snowball: ['..WWWWW..', '.WWWWWWW.', 'WWWWWWWWw', 'WWWWWWWWw', 'WWWWWWWww', 'WWWWWWWww', 'WWWWWWwww', '.WWWwwww.', '..wwwww..'],
            duo_factory: GIFT,
            duo_forest: ['....Y....', '....C....', '...CCC...', '..CCGCC..', '...GGG...', '..GGPGG..', '.GGPPPGG.', '..PPLPP..', '.PPLLLPP.', 'PPLLLLLPP', '....B....'],
            honey_pot: POT,
            firework: ROCKET,
            divine_bell: bellRing ? bellRing.BELL : [],
            rare_deer: RARE_DEER,
            santa: SANTA_HEAD,
            kiss: LIPS,
            duo_stardust: STARDUST,
            duo_time: ['YYYY.....', '.WC......', '..W......', '.CWC.....', 'YYYYPPPPP', '.....FWF.', '......F..', '.....FWF.', '....PPPPP'],
            duo_halo: ['..YYYYY..', '.........', 'CCCCWWWWW', 'CCCCWWWWW', 'CCYCWWYWW', '.CCCWWWW.', '.CCCWWWW.', '..CCWWW..', '....W....'],
            duo_ball: ['C...W...C', 'CC..C..CC', 'C.C.C.C.C', 'C.CCWCC.C', 'CCCCCCCCC', 'CYCCPCCYC', 'CCCCCCCCC', '.........', '.W..W..W.'],
            duo_star: ['....Y....', '....F....', '...YFY...', 'YYYFWFYYY', '.YFFWFFY.', '..YFFFY..', '..YFYFY..', '.YY...YY.', '.Y.....Y.'] };
        const rowsOf = key => SPRITES[key] || SHOP_ONLY[key] || EXTRA[key];
        const CODE = /:([a-z_]+)(?:\.([1-4]))?:/g;
        const clock = new Intl.DateTimeFormat(HG.locale, { hour: '2-digit', minute: '2-digit' });
        const fullDate = new Intl.DateTimeFormat(HG.locale, { dateStyle: 'full', timeStyle: 'short' });
        const dayName = new Intl.DateTimeFormat(HG.locale, { weekday: 'long', day: 'numeric', month: 'long' });
        const nearDay = new Intl.RelativeTimeFormat(HG.locale, { numeric: 'auto' });  // today, yesterday
        const dayOf = ms => new Date(ms).toDateString();
        // A line with the day above the first message of each day (put again after each change of the list)
        let drawnOn = '';
        function drawDays() {
            list.querySelectorAll('.xm-chat-day').forEach(d => d.remove());
            const now = new Date(), today = now.toDateString();
            const yesterday = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1).toDateString();
            drawnOn = today;
            let last = '';
            list.querySelectorAll('.xm-chat-msg').forEach(msg => {
                const at = Number(msg.dataset.at), day = dayOf(at);
                if (day === last) return;
                last = day;
                const text = day === today ? nearDay.format(0, 'day') : day === yesterday ? nearDay.format(-1, 'day') : dayName.format(at);
                const sep = document.createElement('li');
                sep.className = 'xm-chat-day';
                sep.textContent = text.charAt(0).toLocaleUpperCase(HG.locale) + text.slice(1);
                msg.before(sep);
            });
        }
        // Past midnight, "today" becomes "yesterday"
        setInterval(() => { if (drawnOn && drawnOn !== new Date().toDateString()) drawDays(); }, 30000);
        let known = new Set();
        let emoji = [];
        let admin = false;
        let lastId = 0;
        const art = new Map();
        // One emoji: the sprite at this size, in the tier colors for a variant (drawn once per size)
        function emojiTag(key, tier, size) {
            const id = key + '.' + tier + '@' + size;
            if (!art.has(id)) {
                const rows = rowsOf(key);
                art.set(id, rows ? spriteFit(rows, size, key, tier ? tierLevels(key)[tier - 1] : 0) : '');
            }
            return art.get(id);
        }
        const tierName = tier => (tier ? TIERS[tier].name : '');
        const nameOf = key => (key === 'flake' ? T('Flocon', 'Snowflake') : key === 'honey_pot' ? T('Pot de miel (joue à La ruée vers le miel)', 'Honey pot (play The honey rush)') : key === 'firework' ? T('Feu d’artifice (joue à La luge du Nouvel An)', 'Firework (play The New Year sled)') : key === 'divine_bell' ? T('Grelot divin (colis du Père Noël)', 'Divine bell (parcel from Santa)') : key === 'rare_deer' ? T('Renne doré (cadeau rare)', 'Golden reindeer (rare gift)') : key === 'santa' ? T('Père Noël (25 décembre 2026)', 'Santa Claus (25 December 2026)') : key === 'kiss' ? T('Bisou du Père Noël (25 décembre 2026)', 'Santa’s kiss (25 December 2026)') : VALUE[key] ? VALUE[key].name
            : key.startsWith('duo_') ? ((game.duos || []).find(d => d.key === key) || {}).name || T('Duo secret', 'Secret duo') : key);
        const sharedText = T('🎁 a partagé un cadeau : 1 min de production pour tous les joueurs en ligne !', '🎁 shared a gift: 1 min of production for every player online!');
        function bodyHtml(body, shared) {
            if (shared) return { html: HG.esc(sharedText), jumbo: false };
            const parts = [];
            let at = 0, count = 0, text = '';
            body.replace(CODE, (code, key, n, index) => {
                parts.push(HG.esc(body.slice(at, index)));
                text += body.slice(at, index);
                if (known.has(code) && rowsOf(key)) {
                    const tier = n ? Number(n) : 0;
                    parts.push(`<span class="xm-emo${tier ? ' t' + tier : ''}" title="${HG.esc(nameOf(key) + (tier ? ' · ' + tierName(tier) : ''))}">${'\u0000'}${key}.${tier}</span>`);
                    count += 1;
                } else {
                    parts.push(HG.esc(code));
                    text += code;
                }
                at = index + code.length;
                return code;
            });
            parts.push(HG.esc(body.slice(at)));
            text += body.slice(at);
            // Only a few emoji and no text: drawn bigger
            const size = !text.trim() && count && count <= 3 ? 30 : 16;
            return { html: parts.join('').replace(/\u0000([a-z_]+)\.(\d)/g, (m, key, tier) => emojiTag(key, Number(tier), size)), jumbo: size > 16 };
        }
        // Messages of the same player within 5 minutes follow each other without repeating the name and avatar
        const SAME_RUN_MS = 5 * 60 * 1000;
        function line(m, prev) {
            const b = bodyHtml(m.body, m.shared);
            const run = prev && prev.dataset.user === m.user_id && Date.parse(m.at) - Number(prev.dataset.at) < SAME_RUN_MS
                && dayOf(Date.parse(m.at)) === dayOf(Number(prev.dataset.at));
            const del = m.mine || admin ? `<button type="button" class="xm-chat-del" data-del="${m.id}" title="${HG.esc(T('Supprimer le message', 'Delete the message'))}" aria-label="${HG.esc(T('Supprimer le message', 'Delete the message'))}">×</button>` : '';
            const head = run ? '' : `<img src="${HG.esc(m.avatar || '/static/images/base_avatar_big.png')}" alt="" loading="lazy" width="24" height="24" data-fallback="/static/images/base_avatar_big.png">
                <div class="xm-chat-head">${m.profile === false ? `<span>${HG.esc(m.name)}</span>` : `<a href="/profile/${HG.esc(m.user_id)}">${HG.esc(m.name)}</a>`}<time datetime="${HG.esc(m.at)}" title="${HG.esc(fullDate.format(new Date(m.at)))}">${clock.format(new Date(m.at))}</time></div>`;
            return `<li class="xm-chat-msg${m.shared ? ' is-gift' : ''}${m.mine ? ' is-me' : ''}${run ? ' is-run' : ''}" data-id="${m.id}" data-user="${HG.esc(m.user_id)}" data-at="${Date.parse(m.at)}">
                ${head}<p class="xm-chat-body${b.jumbo ? ' is-jumbo' : ''}">${b.html}</p>${del}</li>`;
        }
        // Closed chat: the new messages of the others float over the page for a few seconds, in transparency
        const ghosts = el('xmChatGhosts');
        const unreadBadge = el('xmChatUnread');
        let unread = 0;
        function ghost(m) {
            const b = bodyHtml(m.body, m.shared);
            const node = document.createElement('div');
            node.className = 'xm-chat-ghost';
            node.innerHTML = `<b>${HG.esc(m.name)}</b><span class="xm-chat-body${b.jumbo ? ' is-jumbo' : ''}">${b.html}</span>`;
            ghosts.appendChild(node);
            while (ghosts.children.length > 3) ghosts.firstElementChild.remove();
            setTimeout(() => node.classList.add('is-out'), 6000);
            setTimeout(() => node.remove(), 6600);
        }
        function setUnread(n) {
            unread = n;
            unreadBadge.hidden = !n;
            unreadBadge.textContent = n > 9 ? '9+' : String(n);
        }
        function add(data, first) {
            if (!data) return;
            (data.removed || []).forEach(id => {
                const gone = list.querySelector(`[data-id="${id}"]`);
                if (!gone) return;
                // The next message of the same run gets the name and avatar back
                const next = gone.nextElementSibling;
                gone.remove();
                if (next && next.classList.contains('is-run')) next.outerHTML = next.outerHTML.replace(' is-run', ' is-run-lost');
            });
            const fresh = (data.messages || []).filter(m => m.id > lastId && !list.querySelector(`[data-id="${m.id}"]`));
            if (!fresh.length) { if ((data.removed || []).length) drawDays(); return; }
            const atEnd = list.scrollHeight - list.scrollTop - list.clientHeight < 40;
            list.querySelector('.xm-chat-empty')?.remove();
            fresh.forEach(m => list.insertAdjacentHTML('beforeend', line(m, list.lastElementChild)));
            lastId = Math.max(lastId, ...fresh.map(m => m.id));
            // Keep the last 150 messages on the page
            while (list.children.length > 150) list.firstElementChild.remove();
            drawDays();
            if (atEnd || fresh.some(m => m.mine)) list.scrollTop = list.scrollHeight;
            // Shared by someone else: the snowflakes are already on the server
            if (!first && fresh.some(m => m.shared && !m.mine)) sync(true);
            if (!first && !isOpen()) {
                const others = fresh.filter(m => !m.mine);
                others.slice(-3).forEach(ghost);
                if (others.length) setUnread(unread + others.length);
            }
        }
        // Open / closed, kept from one visit to the next
        const panel = el('xmChatPanel');
        const toggle = el('xmChatToggle');
        const isOpen = () => !panel.hidden;
        function setOpen(open) {
            panel.hidden = !open;
            box.classList.toggle('is-open', open);
            toggle.setAttribute('aria-expanded', String(open));
            try { localStorage.setItem('xmChatOpen', open ? '1' : '0'); } catch (e) { /* private mode */ }
            if (open) {
                setUnread(0);
                ghosts.textContent = '';
                list.scrollTop = list.scrollHeight;
                if (window.matchMedia('(hover: hover)').matches) input.focus();
            } else {
                picker.hidden = true;
                pickBtn.setAttribute('aria-expanded', 'false');
            }
        }
        toggle.addEventListener('click', () => setOpen(!isOpen()));
        el('xmChatClose').addEventListener('click', () => { setOpen(false); toggle.focus(); });
        try { if (localStorage.getItem('xmChatOpen') === '1') setOpen(true); } catch (e) { /* private mode */ }
        function setEmoji(items, dirt) {
            if (dirt) HG.shine.fill(dirt);
            emoji = items || emoji;
            known = new Set(emoji.map(e => e.code));
            drawChest();
        }
        // An upgrade still under its garlands keeps its name and its shape secret here too, like a duo or the rare one not found yet
        function told(e) {
            const what = e.tier
                ? T('{name} · palier {tier} (niveau {n})', '{name} · {tier} tier (level {n})', { name: nameOf(e.key), tier: tierName(e.tier), n: tierLevels(e.key)[e.tier - 1] })
                : nameOf(e.key);
            const secret = !e.open && (VALUE[e.key] ? !needMet(e.key) : !['flake', 'honey_pot', 'firework', 'divine_bell'].includes(e.key));
            return { secret, title: e.open ? what : T('Verrouillé : {what}', 'Locked: {what}', { what: secret ? '???' : what }) };
        }
        function drawPicker() {
            // Grouped by upgrade: the base sprite, then its tier variants (locked ones dimmed, with what unlocks them)
            const groups = [], list = emoji.filter(e => !e.hidden);
            list.forEach(e => {
                let g = groups[groups.length - 1];
                if (!g || g.key !== e.key) groups.push(g = { key: e.key, items: [] });
                g.items.push(e);
            });
            const opened = list.filter(e => e.open).length;
            picker.innerHTML = `<p class="xm-chat-pick-head">${HG.esc(T('{n} / {total} émojis débloqués', '{n} / {total} emoji unlocked', { n: opened, total: list.length }))}</p>`
                + '<div class="xm-chat-pick-grid">' + groups.map(g => `<div class="xm-chat-pick-group">${g.items.map(e => {
                    const { secret, title } = told(e);
                    return `<button type="button" class="xm-chat-pick${e.open ? '' : ' is-locked'}${e.tier ? ' t' + e.tier : ''}" data-code="${HG.esc(e.code)}" title="${HG.esc(title)}" aria-label="${HG.esc(title)}"${e.open ? '' : ' aria-disabled="true"'}>${secret ? '<b>?</b>' : emojiTag(e.key, e.tier, 20)}</button>`;
                }).join('')}</div>`).join('') + '</div>';
        }
        const refresh = () => fetch('/sablier-enneige/chat/emoji', { credentials: 'same-origin' }).then(r => (r.ok ? r.json() : null))
            .then(data => { if (data && data.emoji) { setEmoji(data.emoji, data.dirt); if (!picker.hidden) drawPicker(); } }).catch(() => {});
        chestRefresh = refresh;
        chestCount = () => drawChest();
        // ---- The treasures: all that the member found, in a chest at the top right of the village ----
        const RARE = ['divine_bell', 'firework', 'honey_pot', 'rare_deer', 'santa', 'kiss'];
        let chest = null;
        const LETTERS = {
            letter: { rows: ENVELOPE, name: () => T('Lettre du Père Noël', 'Letter from Santa'), show: () => letterShow() },
            year_letter: { rows: YEAR_ENVELOPE, name: () => T('Lettre de fin d’année', 'New Year’s Eve letter'), show: () => yearShow() },
        };
        const letters = () => [...(letterShow && game.mark && game.mark.state ? ['letter'] : []), ...(yearShow && game.year_letter && game.year_letter.read ? ['year_letter'] : [])];
        const treasures = () => emoji.filter(e => !e.hidden);
        const counted = () => ({ n: treasures().filter(e => e.open).length + letters().length, total: treasures().length + letters().length });
        chestHtml = () => {
            const { n, total } = counted(), h = game.shine;
            const rows = [[T('Trouvés', 'Found'), `${n} / ${total}`], ...(h ? [[T('Propreté', 'Cleanliness'), T('{n} %', '{n}%', { n: h.clean })], [T('Production', 'Production'), T('+{p} %', '+{p}%', { p: fmt2.format(h.percent) }), 'is-up'],
                [T('Ils rapportent', 'They make'), '+' + T('{n} /s', '{n} /s', { n: amount(h.makes) }), 'is-up']] : [])];
            return `<h4>${HG.esc(T('Tes trésors', 'Your treasures'))}</h4><dl class="is-making">${rows.map(([a, b, kind = '']) => `<dt>${HG.esc(a)}</dt><dd class="${kind}">${HG.esc(b)}</dd>`).join('')}</dl>`
                + (h ? `<p>${HG.esc(T('Tous propres, ils rapportent +{p} % de production. Ils se salissent avec le temps : clique pour les nettoyer.', 'All clean, they bring +{p}% production. They get dirty with time: click to clean them.', { p: h.most }))}</p>` : '');
        };
        function drawChest() {
            if (!treasures().length || !(chestPot || game.shine || frozen)) return;  // it comes with the New Year update, at 9:00
            if (!chestPot) {
                chestPot = gameButton('chest', CHEST, T('Tes trésors', 'Your treasures'), openChest, 'right');
                setText(chestPot.querySelector('span'), T('Trésors', 'Treasures'));
            }
            const { n, total } = counted(), count = chestPot.querySelector('em');
            setText(chestPot.querySelector('b'), game.shine ? T('+{p} %', '+{p}%', { p: fmt2.format(game.shine.percent) }) : '');
            count.className = 'is-count';
            count.hidden = false;
            setText(count, `${n} / ${total}`);
            if (chest && chest.open) fillChest();
        }
        function fillChest() {
            const { n, total } = counted(), all = treasures(), focus = chest.contains(document.activeElement) && document.activeElement.dataset.code;
            const mine = [...letters(), ...all.filter(e => e.open).map(e => e.code)];
            const dust = code => { const d = HG.shine.dirt(code); return d > 0 ? `<i style="--d:${Math.max(0.05, d).toFixed(2)}"></i>` : ''; };
            // The spotless ones shine, the others are dull
            const look = code => (HG.shine.dirt(code) > 0 ? ' is-dirty' : ' is-clean');
            const cell = e => {
                const { secret, title } = told(e);
                return `<button type="button" class="xm-treasure${e.open ? look(e.code) : ' is-locked'}${e.tier ? ' t' + e.tier : ''}" data-code="${HG.esc(e.code)}" data-told="${HG.esc(title)}" title="${HG.esc(title)}" aria-label="${HG.esc(title)}">${secret ? '<b>?</b>' : emojiTag(e.key, e.tier, 28)}${e.open ? dust(e.code) : ''}</button>`;
            };
            const letterCell = code => { const name = HG.esc(LETTERS[code].name()); return `<button type="button" class="xm-treasure${look(code)}" data-code="${code}" data-told="${name}" title="${name}" aria-label="${name}">${spriteFit(LETTERS[code].rows, 30, code, 0)}${dust(code)}</button>`; };
            const isRare = e => RARE.includes(e.key), isDuo = e => e.key.startsWith('duo_');
            const part = (name, items, before = []) => `<section><h3>${HG.esc(name)}<small>${items.filter(e => e.open).length + before.length} / ${items.length + before.length}</small></h3><div>${before.map(letterCell).join('')}${items.map(cell).join('')}</div></section>`;
            const shine = Math.round(100 - 100 * mine.reduce((sum, code) => sum + HG.shine.dirt(code), 0) / (mine.length || 1));
            chest.querySelector('.xm-treasures-count').innerHTML = `${n} / ${total}<small>${HG.esc(T('Propreté : {n} %', 'Cleanliness: {n}%', { n: shine }))}</small>${game.shine ? `<em>${HG.esc(T('Production +{p} %', 'Production +{p}%', { p: fmt2.format(game.shine.percent) }))}</em>` : ''}`;
            chest.querySelector('.xm-treasures-list').innerHTML = part(T('Objets rares', 'Rare things'), RARE.flatMap(key => all.filter(e => e.key === key)), letters())
                + part(T('Duos', 'Duos'), all.filter(isDuo)) + part(T('Améliorations', 'Upgrades'), all.filter(e => !isRare(e) && !isDuo(e)));
            if (focus) chest.querySelector(`[data-code="${focus}"]`)?.focus({ preventScroll: true });
        }
        // One treasure, big, to rub it clean (js/pages/event_shine.js); back to the chest with the button or Escape
        let polishing = false, opened = '';
        const mineInOrder = () => [...chest.querySelectorAll('.xm-treasure:not(.is-locked)')].map(cell => cell.dataset.code);
        const ARROW = '<svg width="20" height="28" viewBox="0 0 5 7" shape-rendering="crispEdges" aria-hidden="true"><path fill="currentColor" d="M3 0h1v1H3zM2 1h2v1H2zM1 2h2v1H1zM0 3h2v1H0zM1 4h2v1H1zM2 5h2v1H2zM3 6h1v1H3z"/></svg>';
        function polish(code) {
            const e = emoji.find(x => x.code === code), letter = LETTERS[code], codes = mineInOrder(), at = codes.indexOf(code);
            const rows = letter ? letter.rows : rowsOf(e.key);
            polishing = true;
            opened = code;
            chest.classList.add('is-polishing');
            nextButton();
            chest.querySelector('footer button:last-child').textContent = T('Retour au coffre', 'Back to the chest');
            chest.querySelector('footer p').textContent = (letter ? letter.name() : told(e).title) + ` · ${at + 1} / ${codes.length}`;
            const host = chest.querySelector('.xm-polish');
            HG.polish({ host, art: spriteFit(rows, 32, letter ? code : e.key, letter || !e.tier ? 0 : tierLevels(e.key)[e.tier - 1]), cloth: sprite(CLOTH, 5, 'cloth', 0), code,
                ping: (freq, volume) => Sound.ping(freq, volume), calm: () => lite || reduceMotion,
                changed: left => { fillChest(); nextButton(); queue(() => post('/sablier-enneige/clean', { code, left })).then(data => { apply(data); drawChest(); }).catch(() => {}); } });
            // From one treasure to the next without going back
            host.insertAdjacentHTML('beforeend', [-1, 1].map(step => `<button type="button" class="xm-polish-turn" data-turn="${step}" aria-label="${HG.esc(step < 0 ? T('Trésor précédent', 'Previous treasure') : T('Trésor suivant', 'Next treasure'))}">${ARROW}</button>`).join(''));
            if (letter) {
                host.insertAdjacentHTML('beforeend', `<button type="button" class="xm-polish-read">${HG.esc(T('Lire la lettre', 'Read the letter'))}</button>`);
                host.lastElementChild.addEventListener('click', () => { chest.close(); letter.show(); });
            }
            host.querySelector('canvas').focus({ preventScroll: true });
        }
        const turn = step => { const codes = mineInOrder(); polish(codes[(codes.indexOf(opened) + step + codes.length) % codes.length]); };
        // Straight to the next one that is dirty, after the one on screen; gone when all the others are clean
        const dirtyNext = () => { const codes = mineInOrder(), at = codes.indexOf(opened); return [...codes.slice(at + 1), ...codes.slice(0, Math.max(0, at))].filter(code => HG.shine.dirt(code) > 0); };
        function nextButton() {
            const next = chest.querySelector('.xm-polish-next'), n = polishing ? dirtyNext().length : 0;
            if (!n && next === document.activeElement) chest.querySelector('.xm-polish canvas, footer button:last-child').focus({ preventScroll: true });
            next.hidden = !n;
            next.textContent = T('Suivant à nettoyer ({n})', 'Next to clean ({n})', { n });
        }
        function stopPolish() {
            polishing = false;
            nextButton();
            chest.classList.remove('is-polishing');
            chest.querySelector('.xm-polish').innerHTML = '';
            chest.querySelector('footer button:last-child').textContent = T('Fermer', 'Close');
            chest.querySelector('footer p').textContent = T('Touche un trésor pour le voir en grand et le nettoyer.', 'Touch a treasure to see it big and clean it.');
        }
        function openChest() {
            if (!chest) {
                chest = document.createElement('dialog');
                chest.className = 'xm-treasures';
                chest.setAttribute('aria-label', T('Tes trésors', 'Your treasures'));
                chest.dataset.cutSkip = '';
                chest.innerHTML = `<header>${spriteFit(CHEST, 44, 'chest', 0)}<h2>${HG.esc(T('Tes trésors', 'Your treasures'))}</h2><b class="xm-treasures-count"></b></header><div class="xm-treasures-list"></div><div class="xm-polish"></div>`
                    + `<footer><p aria-live="polite"></p><button type="button" class="xm-polish-next" hidden></button><button type="button">${HG.esc(T('Fermer', 'Close'))}</button></footer>`;
                root.appendChild(chest);
                const line = chest.querySelector('footer p');
                const tell = e => { const t = e.target.closest('.xm-treasure'); if (t) line.textContent = t.dataset.told; };
                chest.addEventListener('pointerover', tell);
                chest.addEventListener('focusin', tell);
                chest.addEventListener('click', e => {
                    if (e.target === chest) { if (!polishing) chest.close(); return; }
                    if (e.target.closest('.xm-polish-next')) { const [code] = dirtyNext(); if (code) polish(code); return; }
                    if (e.target.closest('footer button')) { if (polishing) back(); else chest.close(); return; }
                    const arrow = e.target.closest('[data-turn]'), cell = e.target.closest('.xm-treasure');
                    if (arrow) {
                        turn(Number(arrow.dataset.turn));
                        chest.querySelector(`[data-turn="${arrow.dataset.turn}"]`).focus({ preventScroll: true });
                        return;
                    }
                    if (!cell) return;
                    tell(e);
                    if (!cell.classList.contains('is-locked')) polish(cell.dataset.code);
                });
                const back = () => { stopPolish(); fillChest(); chest.querySelector(`[data-code="${opened}"]`)?.focus({ preventScroll: true }); };
                chest.addEventListener('keydown', e => {
                    if (polishing && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) { e.preventDefault(); turn(e.key === 'ArrowRight' ? 1 : -1); }
                });
                chest.addEventListener('cancel', e => { if (polishing) { e.preventDefault(); back(); } });
                chest.addEventListener('close', () => { if (polishing) stopPolish(); });
            }
            chest.querySelector('footer p').textContent = T('Touche un trésor pour le voir en grand et le nettoyer.', 'Touch a treasure to see it big and clean it.');
            fillChest();
            chest.showModal();
            chest.querySelector('.xm-treasures-list').scrollTop = 0;
            refresh();
        }
        function load() {
            fetch('/sablier-enneige/chat', { credentials: 'same-origin' }).then(r => (r.ok ? r.json() : null)).then(data => {
                if (!data) return;
                admin = !!data.admin;
                setEmoji(data.emoji, data.dirt);
                add(data, true);
                list.scrollTop = list.scrollHeight;
            }).catch(() => {});
        }
        function poll() {
            if (document.hidden || !lastId && !known.size) return;
            fetch('/sablier-enneige/chat?after=' + lastId, { credentials: 'same-origin' }).then(seeBuild).then(r => (r.ok ? r.json() : null)).then(add).catch(() => {});
        }
        const ERRORS = {
            fast: () => T('Doucement : attends quelques secondes entre deux messages.', 'Easy: wait a few seconds between two messages.'),
            same: () => T('Tu viens déjà d’envoyer ce message.', 'You just sent this message.'),
            long: () => T('Message trop long (200 caractères au plus).', 'Message too long (200 characters at most).'),
            emoji: () => T('12 émojis au plus par message.', '12 emoji at most per message.'),
            locked: () => T('Tu n’as pas encore débloqué cet émoji.', 'You have not unlocked this emoji yet.'),
            closed: () => T('La discussion est fermée.', 'The chat is closed.'),
        };
        function warn(text) {
            note.textContent = text;
            note.classList.add('is-error');
            clearTimeout(warn.t);
            warn.t = setTimeout(() => { note.textContent = noteText; note.classList.remove('is-error'); }, 4000);
        }
        let sending = false;
        form.addEventListener('submit', event => {
            event.preventDefault();
            const text = input.value.trim();
            if (!text || sending) return;
            sending = true;
            post('/sablier-enneige/chat', { text }).then(data => {
                if (data.error) { if (ERRORS[data.error]) warn(ERRORS[data.error]()); return; }
                input.value = '';
                picker.hidden = true;
                pickBtn.setAttribute('aria-expanded', 'false');
                poll();
            }).catch(() => warn(T('Message non envoyé, réessaie.', 'Message not sent, try again.'))).finally(() => { sending = false; });
        });
        pickBtn.addEventListener('click', () => {
            const open = picker.hidden;
            picker.hidden = !open;
            pickBtn.setAttribute('aria-expanded', String(open));
            if (!open) return;
            drawPicker();
            // Upgrades bought since: the emoji they unlocked
            refresh();
        });
        picker.addEventListener('click', event => {
            const pick = event.target.closest('.xm-chat-pick');
            if (!pick) return;
            if (pick.classList.contains('is-locked')) { warn(pick.title); return; }
            const code = pick.dataset.code;
            const at = input.selectionStart ?? input.value.length;
            const end = input.selectionEnd ?? at;
            input.value = input.value.slice(0, at) + code + input.value.slice(end);
            input.focus();
            input.setSelectionRange(at + code.length, at + code.length);
        });
        list.addEventListener('click', event => {
            const del = event.target.closest('[data-del]');
            if (!del) return;
            post(`/sablier-enneige/chat/${del.dataset.del}/delete`, {}).then(data => {
                if (data.removed) add({ removed: [Number(del.dataset.del)] });
            }).catch(() => {});
        });
        document.addEventListener('keydown', event => {
            if (event.key !== 'Escape') return;
            if (!picker.hidden) { picker.hidden = true; pickBtn.setAttribute('aria-expanded', 'false'); } else if (isOpen() && box.contains(document.activeElement)) { setOpen(false); toggle.focus(); }
        });
        load();
        setInterval(poll, 5000);
        document.addEventListener('visibilitychange', () => { if (!document.hidden) poll(); });
    })();

    // =============================================================================================================
    // The end: the village freezes. Frost grows from the edges over the game and the shop, a block of ice closes on the
    // hourglass (and the bear), every animation stops where it is. Everything can still be read.
    // =============================================================================================================
    const FROST_CELL = 5;      // pixels of the screen for one pixel of frost
    const FROST_SECONDS = 5;
    // Pixels of frost of a surface, in the order they appear: [moment 0 to 1, x, y, color]. Ferns grow from the edges and
    // branch out; a thin veil follows them. inner: how far the frost reaches, in fraction of the smaller side
    function frostCells(w, h, inner, veil) {
        const cells = new Map(), reach = Math.min(w, h) * inner;
        const add = (at, x, y, strength) => {
            x = Math.round(x); y = Math.round(y);
            if (x < 0 || y < 0 || x >= w || y >= h) return;
            const id = y * w + x, old = cells.get(id);
            if (!old || old[1] < strength) cells.set(id, [old ? Math.min(old[0], at) : at, Math.max(old ? old[1] : 0, strength)]);
        };
        // Soft patches (random values on a coarse grid, blended in between), in flat steps like the rest of the drawing
        const step = 7, wide = Math.ceil(w / step) + 2, grid = Array.from({ length: wide * (Math.ceil(h / step) + 2) }, Math.random);
        const patch = (x, y) => {
            const gx = Math.floor(x / step), gy = Math.floor(y / step), fx = x / step - gx, fy = y / step - gy, at = gy * wide + gx;
            return (grid[at] * (1 - fx) + grid[at + 1] * fx) * (1 - fy) + (grid[at + wide] * (1 - fx) + grid[at + wide + 1] * fx) * fy;
        };
        for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
            const far = Math.min(x, y, w - 1 - x, h - 1 - y) / reach + (patch(x, y) - 0.5) * 0.7;
            const strength = Math.round(Math.max(far < 0.55 ? 0.62 - Math.max(0, far) * 1.05 : 0, veil * (1.2 - far)) * 14) / 14;
            if (strength > 0) add(Math.min(1, Math.max(0, far) * 0.7), x, y, Math.min(0.62, strength));
        }
        const fern = (x, y, angle, length, start, strength, depth) => {
            for (let i = 0; i < length; i++) {
                const at = Math.min(1, start + i / reach * 0.75), fade = strength * (1 - i / length * 0.6);
                x += Math.cos(angle); y += Math.sin(angle);
                add(at, x, y, fade);
                if (depth < 2 && i > 2 && i % 4 === 0) {
                    const side = (length - i) * (depth ? 0.3 : 0.45);
                    fern(x, y, angle + Math.PI / 3, side, at, fade * 0.8, depth + 1);
                    fern(x, y, angle - Math.PI / 3, side, at, fade * 0.8, depth + 1);
                }
            }
        };
        const every = 24;
        for (let i = 0; i < (w + h) * 2 / every; i++) {
            const p = (i + Math.random() * 0.7) * every, long = reach * (0.35 + Math.random() * 0.75), tilt = (Math.random() - 0.5) * 0.7;
            if (p < w) fern(p, 0, Math.PI / 2 + tilt, long, 0, 0.8, 0);
            else if (p < w + h) fern(w - 1, p - w, Math.PI + tilt, long, 0, 0.8, 0);
            else if (p < 2 * w + h) fern(2 * w + h - p, h - 1, -Math.PI / 2 + tilt, long, 0, 0.8, 0);
            else fern(0, 2 * (w + h) - p, tilt, long, 0, 0.8, 0);
        }
        return [...cells].map(([id, [at, strength]]) => [at, id % w, Math.floor(id / w), strength]).sort((a, b) => a[0] - b[0]);
    }
    const ices = [];
    function iceOver(box, name, inner, veil) {
        if (!box) return;
        const cv = document.createElement('canvas');
        cv.className = 'xm-frost ' + name;
        cv.setAttribute('aria-hidden', 'true');
        box.appendChild(cv);
        const ice = { cv, box, cells: [], w: 0, h: 0, drawn: 0,
            size() {
                const w = Math.ceil(box.clientWidth / FROST_CELL), h = Math.ceil(box.clientHeight / FROST_CELL);
                if (!w || !h || w === ice.w && h === ice.h) return false;
                Object.assign(ice, { w, h, drawn: 0, cells: frostCells(w, h, inner, veil) });
                cv.width = w; cv.height = h;
                return true;
            },
            // Everything that appeared since the last time, up to this moment (0 to 1)
            draw(until) {
                const ctx = cv.getContext('2d');
                while (ice.drawn < ice.cells.length && ice.cells[ice.drawn][0] <= until) {
                    const [, x, y, strength] = ice.cells[ice.drawn++];
                    ctx.fillStyle = `rgba(${strength > 0.64 ? '255,255,255' : strength > 0.42 ? '205,234,255' : '140,200,250'},${strength})`;
                    ctx.fillRect(x, y, 1, 1);
                }
            } };
        ices.push(ice);
        return ice;
    }
    // Block of ice in pixels around the hourglass
    function iceBlock() {
        const w = 40, h = 52, rows = [];
        for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
            const cut = Math.max(0, 5 - Math.min(x, w - 1 - x) - Math.min(y, h - 1 - y));  // corners cut
            if (cut) continue;
            const edge = Math.min(x, y, w - 1 - x, h - 1 - y), corner = Math.min(x, w - 1 - x) + Math.min(y, h - 1 - y) === 5;
            const shine = (x + y > 21 && x + y < 26) || (x + y > 28 && x + y < 30), low = x + y > w + h - 22;
            rows.push([x, y, edge === 0 || corner ? '#e9f7ff' : edge === 1 ? '#9fd8ff' : shine ? '#ffffff' : low ? '#5fa8e6' : '#8fcaf7',
                edge === 0 || corner ? 0.95 : edge === 1 ? 0.7 : shine ? 0.42 : 0.26]);
        }
        const by = {};
        rows.forEach(([x, y, color, alpha]) => { (by[color + alpha] = by[color + alpha] || { color, alpha, d: '' }).d += `M${x} ${y}h1v1h-1z`; });
        const crack = 'M9 12h1v3h1v3h2v1h1v3h-1v-2h-2v-1h-1v-3h-1zM14 21h3v1h-3zM30 34h1v3h-1v2h-2v3h-1v-3h1v-2h2zM31 33h2v-2h1v3h-3z';
        return `<svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" shape-rendering="crispEdges">${Object.values(by).map(p => `<path fill="${p.color}" fill-opacity="${p.alpha}" d="${p.d}"/>`).join('')}`
            + `<path fill="#ffffff" fill-opacity=".75" d="${crack}"/></svg>`;
    }
    // The ice on the screen. live: it grows (the end of the event, page open); else it is already there
    function iceShow(live) {
        const grow = live && !reduceMotion && !lite && !document.hidden;
        const game_ = iceOver(play, 'is-game', 0.5, 0.16), shop = iceOver(document.querySelector('.xm-shop'), 'is-shop', 0.35, 0.12);
        const block = document.createElement('span');
        block.className = 'xm-ice' + (grow ? ' is-growing' : '');
        block.setAttribute('aria-hidden', 'true');
        block.innerHTML = iceBlock();
        play.appendChild(block);
        const place = () => {
            const top = button.offsetTop + hgEl.offsetTop, up = bearNode ? bearNode.offsetHeight * 0.62 : 0;
            Object.assign(block.style, { left: button.offsetLeft + button.offsetWidth / 2 + 'px', top: top - up - 10 + 'px',
                width: Math.max(hgEl.offsetWidth * 1.35, 190) + 'px', height: hgEl.offsetHeight + up + 24 + 'px' });
        };
        const start = performance.now();
        const lay = () => { place(); ices.forEach(i => { if (i.size()) i.draw(grow ? (performance.now() - start) / 1000 / FROST_SECONDS : 1); }); };
        lay();
        const watch = new ResizeObserver(lay);
        [play, button, shop && shop.box].forEach(n => n && watch.observe(n));
        if (grow) {
            (function step() {
                const p = (performance.now() - start) / 1000 / FROST_SECONDS;
                ices.forEach(i => i.draw(Math.min(1, p)));
                if (p < 1) requestAnimationFrame(step);
            })();
            [0, 500, 1100, 1700, 2400, 3200, 4100].forEach((ms, i) => setTimeout(() => Sound.ping([2093, 1760, 1568, 1319, 1175, 1047, 784][i], 0.08), ms));
        }
        // The frost takes every click of the village: a chip of ice, and a note
        game_.cv.addEventListener('pointerdown', e => {
            const box = game_.cv.getBoundingClientRect();
            Sound.ping(2093 + Math.random() * 400, 0.06);
            if (reduceMotion) return;
            for (let i = 0; i < 6; i++) {
                const chip = document.createElement('i');
                chip.className = 'xm-flake xm-chip';
                chip.style.left = e.clientX - box.left + 'px';
                chip.style.top = e.clientY - box.top + 'px';
                chip.style.setProperty('--dx', later(-50, 50) + 'px');
                chip.style.setProperty('--dy', later(20, 90) + 'px');
                play.appendChild(chip);
                setTimeout(() => chip.remove(), 800);
            }
        });
    }
    // The server says that the event is over: its last figures, then the ice
    function freeze(data) {
        if (frozen) return;
        frozen = true;
        pending = predicted = 0;
        if (data.flakes != null) game = data;
        [goldNode, giftNode, treeNode].forEach(node => node && node.remove());
        document.querySelectorAll('.xm-update').forEach(bar => bar.remove());
        root.classList.remove('is-boost', 'is-stars');
        if (boostPill) boostPill.hidden = true;
        hint.hidden = true;
        haloShow(null);
        drawScene();
        drawBear();
        drawDuos();
        // Stops every animation where it is, scripted ones included
        play.getAnimations({ subtree: true }).forEach(a => { if (!a.effect?.target?.closest('.xm-made, .xm-plus, .xm-flake')) a.pause(); });
        root.classList.add('is-frozen');
        shopSeen = true;  // even scrolled away, its buttons close now
        render();
        if (game.place) el('xmPlace').textContent = fmt.format(game.place);
        iceShow(true);
        const timer = document.querySelector('.xm-timer');
        if (timer) timer.remove();
        setTimeout(() => {
            const end = el('xmEnd');
            end.hidden = false;
            if (sceneSeen) end.scrollIntoView({ block: 'center', behavior: reduceMotion ? 'auto' : 'smooth' });
        }, reduceMotion || lite ? 500 : FROST_SECONDS * 1000);
        rankSort = 'total';  // nobody produces any more
        rankPage = 1;
        loadRanking();
    }

    // The figures move between two syncs
    setInterval(() => { if (!frozen && !covered) render(); }, 200);
    drawScene();
    drawBear();
    tierCheck();
    render();
    if (frozen) {
        drawDuos();
        el('xmPlace').textContent = game.place ? fmt.format(game.place) : '–';
        el('xmPlayers').textContent = fmt.format(game.players || 0);
        snowStill();
        iceShow(false);
    } else {
        sync(true);
    }
    // The last clicks leave just before the end; then the server is asked until it says that the event is over (the
    // clock of the player may be ahead of it)
    setTimeout(() => sync(false), Math.min(2 ** 31 - 1, Math.max(0, Date.parse(root.dataset.end) - Date.now() - 1500)));
    endReached = () => {
        if (frozen) return;
        sync(true);
        setTimeout(endReached, 1500 + Math.random() * 1500);
    };

    // ---- The letter from Santa. Nice elves: congratulations, and a bonus that starts when it opens. Players marked by the admin of the game: it opens by itself when it comes, and until it is closed the village makes nothing. Then
    // once per visit until it is signed; its button in the header opens it again ----
    (function letter() {
        const box = el('xmLetter'), open = el('xmLetterOpen');
        if (!box || typeof box.showModal !== 'function') return;
        const part = name => box.querySelector(`[data-letter-${name}]`);
        const note = part('note'), signIt = part('sign'), denyIt = part('deny');
        let known, sure = false, year = false;  // year: the letter of the last day is on screen, not the one about the player
        part('santa').innerHTML = sprite(SANTA_BIG, 2, 'letter', 0);
        const fill = () => {
            const m = game.mark, only = state => box.querySelectorAll('[data-letter]').forEach(n => { n.hidden = !n.dataset.letter.split(' ').includes(state); });
            if (year) { only('year'); return; }
            if (!m) return;
            only(m.state);
            part('seen').textContent = m.seen ? T('J’ai compté {n} flocons dorés, cadeaux ou achats pris par un script à ta place.', 'I counted {n} golden snowflakes, gifts or purchases made by a script in your place.', { n: fmt.format(m.seen) })
                : T('Un outil a l’air de jouer à ta place.', 'A tool seems to be playing in your place.');
            part('take').textContent = T('Je prends {p} % de tes flocons : {n} en ce moment.', 'I take {p}% of your snowflakes: {n} right now.', { p: m.take, n: big(shown().total * m.take / 100) });
            part('malus').textContent = T('Ta production baisse de {p} % jusqu’à la fin.', 'Your production drops by {p}% until the end.', { p: m.malus });
            part('signed').textContent = m.forgiven ? T('Tu as tenu parole : je te pardonne ! Ton village tourne à plein régime, et tu retrouves le podium et les badges comme tous les gentils lutins.', 'You kept your word: I forgive you! Your village runs at full speed, and the podium and the badges are yours again, like all the nice elves.')
                : T('Pacte signé : ta production est réduite de {p} % jusqu’à la fin. Bienvenue chez les gentils lutins !', 'Pact signed: your production is cut by {p}% until the end. Welcome among the nice elves!', { p: m.malus });
            part('frozen').hidden = m.read;
            if (m.state === 'nice') {
                const left = Math.max(0, niceEnd - performance.now()) / 1000;
                part('gift').textContent = T('Ton village produit {p} % de plus pendant {h} h, même page fermée.', 'Your village makes {p}% more for {h} h, even with the page closed.', { p: m.bonus, h: m.hours })
                    + (!m.read ? '' : ' ' + (left > 0 ? T('Encore {t}.', '{t} left.', { t: duration(left) }) : T('C’est terminé.', 'It is over.')));
            }
            denyIt.disabled = m.denied;
            signIt.textContent = sure ? T('Oui, je signe pour de bon', 'Yes, I sign for good') : T('Signer le pacte', 'Sign the pact');
        };
        // Naughty: closed, the village starts again. Nice: opened, the bonus starts
        const tellRead = () => {
            if (year || frozen || !game.mark || game.mark.read) return;
            queue(() => post('/sablier-enneige/pact', { answer: 'read' })).then(data => { apply(data); loadRanking(); }).catch(() => {});
        };
        const say = text => { note.textContent = text; note.hidden = !text; };
        // The letter of the last day: a new treasure once opened
        const showYear = () => {
            year = true;
            say('');
            fill();
            if (!box.open) box.showModal();
            box.scrollTop = 0;
            if (frozen || !game.year_letter || game.year_letter.read) return;
            queue(() => post('/sablier-enneige/year-letter', {})).then(data => { apply(data); chestCount(); }).catch(() => {});
        };
        let yearComes = false;
        const planYear = data => {
            yearShow = data.year_letter ? showYear : null;
            if (!data.year_letter || data.year_letter.read || yearComes) return;
            yearComes = true;  // it opens by itself once, after the other letter and never over a window
            (function wait() {
                if (frozen || !game.year_letter || game.year_letter.read) return;
                if (document.hidden || (game.mark && !game.mark.read) || document.querySelector('dialog[open]')) { setTimeout(wait, 1000); return; }
                showYear();
            })();
        };
        const show = () => {
            year = false;
            sure = false;
            say(game.mark && game.mark.denied && game.mark.state === 'naughty' ? T('Ton message est transmis. Rien ne change en attendant la réponse.', 'Your message was passed on. Nothing changes until the answer.') : '');
            fill();
            if (!box.open) box.showModal();
            box.scrollTop = 0;
            if (game.mark && game.mark.state === 'nice') tellRead();
        };
        // The bonus of the nice elves, in the scene as long as it lasts
        const chip = el('xmNice');
        let niceEnd = 0;
        const drawNice = () => {
            const left = (niceEnd - performance.now()) / 1000;
            chip.hidden = left <= 0;
            if (left > 0) setText(chip.querySelector('span'), T('Gentil lutin : +{p} %', 'Nice elf: +{p}%', { p: game.mark ? game.mark.bonus : 20 }));
        };
        setInterval(drawNice, 20000);
        letterPlan = data => {
            planYear(data);
            const state = data.mark ? data.mark.state : null;
            niceEnd = state === 'nice' && data.mark.left > 0 ? performance.now() + data.mark.left * 1000 : 0;
            drawNice();
            letterShow = state ? show : null;
            chestCount();
            if (open) open.hidden = !state || !!chestPot;  // before the chest comes, the letter has its own button
            if (box.open) { if (state || year) fill(); else box.close(); }
            // Forgiven after the pact: the letter tells them, once
            const forgiven = !!(data.mark && data.mark.forgiven);
            let toldIt = true;
            try {
                toldIt = localStorage.getItem('hgXmasForgiven') === '1';
                if (forgiven !== toldIt) localStorage.setItem('hgXmasForgiven', forgiven ? '1' : '0');
            } catch (e) { /* private mode */ }
            if (forgiven && !toldIt) {
                (function wait() {
                    if (frozen || !game.mark || !game.mark.forgiven || (box.open && !year)) return;
                    if (document.hidden || document.querySelector('dialog[open]')) { setTimeout(wait, 1000); return; }
                    show();
                })();
            }
            if (state === known) return;
            const first = known === undefined;
            known = state;
            if (state === 'nice') {
                // Its bonus starts when it opens: only in front of the player, never over another window
                (function wait() {
                    if (frozen || !game.mark || game.mark.state !== 'nice' || game.mark.read || box.open) return;
                    if (document.hidden || document.querySelector('dialog[open]')) { setTimeout(wait, 1000); return; }
                    show();
                })();
            } else if (state && state !== 'signed') {
                const key = 'hgXmasLetter' + state;
                let read = false;
                try { read = first && data.mark.read && sessionStorage.getItem(key) === '1'; sessionStorage.setItem(key, '1'); } catch (e) { /* private mode */ }
                if (!read) show();
            }
        };
        const answer = (button, value, done) => {
            button.disabled = true;
            queue(() => (pending ? sendClicks().then(({ data }) => apply(data)) : Promise.resolve()).then(() => post('/sablier-enneige/pact', { answer: value })))
                .then(data => {
                    apply(data);
                    if (data.error) say(T('Ça n’a pas marché. Recharge la page et réessaie.', 'It did not work. Reload the page and try again.'));
                    else done();
                })
                .catch(() => say(T('Ça n’a pas marché. Recharge la page et réessaie.', 'It did not work. Reload the page and try again.')))
                .finally(() => { button.disabled = value === 'deny' && !!(game.mark && game.mark.denied); });
        };
        signIt.addEventListener('click', () => {
            if (!sure) {  // asked twice: it cannot be undone
                sure = true;
                fill();
                say(T('Sûr ? Un pacte signé ne s’annule pas.', 'Sure? A signed pact cannot be undone.'));
                return;
            }
            answer(signIt, 'sign', () => { sure = false; say(''); fill(); loadRanking(); Sound.hoho(); });
        });
        open?.addEventListener('click', show);
        denyIt.addEventListener('click', () => answer(denyIt, 'deny', show));
        part('close').addEventListener('click', () => box.close());
        box.addEventListener('close', tellRead);
        box.addEventListener('click', e => { if (e.target === box) box.close(); });
        if (!frozen) letterPlan(game);
    })();

    // ---- What is new: the newest update opens once, for the members who already played (a new player has nothing to
    // catch up); the button of the header opens it again. One update at a time, from the oldest (page 1) to the newest (last page) ----
    (function news() {
        const box = el('xmNews');
        if (!box || typeof box.showModal !== 'function') return;
        const updates = [...box.querySelectorAll('section')].reverse();
        const day = new Intl.DateTimeFormat(HG.locale, { day: 'numeric', month: 'long', timeZone: 'UTC' });
        box.querySelectorAll('time').forEach(t => { t.textContent = day.format(new Date(t.dateTime)); });
        box.querySelectorAll('[data-sprite]').forEach(i => { i.innerHTML = spriteFit({ honey_pot: POT, sled: SLED, golden: GOLD, rocket: ROCKET, chest: CHEST, gear: GEAR, parcel: bellRing && bellRing.PARCEL }[i.dataset.sprite] || SPRITES[i.dataset.sprite], 34, i.dataset.sprite, 0); });
        const pager = box.querySelector('.xm-news-pager'), arrows = pager.querySelectorAll('button');
        let page = 0;
        const turn = to => {
            page = Math.max(0, Math.min(updates.length - 1, to));
            updates.forEach((u, i) => { u.classList.toggle('is-off', i !== page); });
            box.setAttribute('aria-label', updates[page].querySelector('h2').textContent);
            pager.querySelector('span').textContent = `${page + 1} / ${updates.length}`;
            arrows[0].disabled = page === 0;
            arrows[1].disabled = page === updates.length - 1;
            updates[page].scrollTop = 0;
        };
        pager.hidden = updates.length < 2;
        arrows.forEach(b => b.addEventListener('click', () => {
            turn(page + Number(b.dataset.step));
            if (b.disabled) box.querySelector('.xm-news-ok').focus({ preventScroll: true });  // keeps the keyboard in the window
        }));
        box.addEventListener('keydown', e => {
            if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') { e.preventDefault(); turn(page + (e.key === 'ArrowRight' ? 1 : -1)); }
        });
        const show = () => {
            turn(updates.length - 1);
            box.showModal();
            updates[page].scrollTop = 0;
        };
        const done = () => { try { localStorage.setItem('hgXmasNews', box.dataset.news); } catch (e) { /* storage full */ } };
        box.querySelector('.xm-news-ok').addEventListener('click', () => box.close());
        box.addEventListener('click', e => { if (e.target === box) box.close(); });
        box.addEventListener('close', done);
        el('xmNewsOpen').addEventListener('click', show);
        let seen = null;
        try { seen = localStorage.getItem('hgXmasNews'); } catch (e) { return; /* private mode: it would open at every visit */ }
        if (frozen || seen === box.dataset.news) return;
        if (!(game.total > 0)) { done(); return; }
        // Never over another window of the site, nor twice when the button was faster
        (function open() {
            if (stored('hgXmasNews') === box.dataset.news) return;
            if (document.hidden || document.querySelector('dialog[open]')) { setTimeout(open, 1000); return; }
            show();
        })();
    })();
})();
