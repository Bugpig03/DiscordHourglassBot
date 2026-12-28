/* Admin console, wiki of the Christmas game: every upgrade level by level, the duos, the events and the rules, from /admin/game/wiki. The figures "in the
   village" are those of the player picked at the top. Uses admin.js (T, renderStats) and admin_game.js (units). */
(() => {
    const $ = id => document.getElementById(id);
    const { big, payText } = window.HGGame;
    let wiki = null, chosen = null, player = null, asked = 0;

    const percent = (n, digits = 0) => `${HG.fmt(n * 100, digits)} %`;
    // Small figures keep their decimals (a snowman makes 0.2 a second)
    const fine = n => (n < 1000 ? HG.fmt(n, n % 1 && n < 100 ? 2 : 0) : big(n));
    const plus = (n, text) => (n > 0 ? `+${text(n)}` : '—');
    // What an upgrade gives, by kind: name of the column and text of a value
    const KINDS = {
        click: [T('Flocons /clic', 'Snowflakes /click'), fine],
        auto: [T('Flocons /s', 'Snowflakes /s'), fine],
        click_mult: [T('Clics', 'Clicks'), n => `×${n}`],
        auto_mult: [T('Production', 'Production'), n => `×${n}`],
        click_share: [T('Production par clic', 'Production per click'), n => percent(n)],
        click_rate: [T('Sablier céleste par clic', 'Celestial hourglass per click'), n => percent(n, 2)],
        auto_add: [T('Flocons /s', 'Snowflakes /s'), fine],
        helper: [T('Clics par seconde', 'Clicks per second'), n => HG.fmt(n)],
    };

    const find = key => wiki.items.find(i => i.key === key) || wiki.pages.find(p => p.key === key);

    function drawList() {
        $('wikiList').querySelectorAll('[data-item]').forEach(b => {
            const item = find(b.dataset.item);
            b.setAttribute('aria-pressed', String(item.key === chosen));
            b.querySelector('b').textContent = item.done ? '✓' : !item.level ? '' : item.max > 1 ? item.level : '✓';
        });
    }

    // Search: every word typed, without accents or capitals, in the name, the category or what it does
    const plain = text => text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/’/g, "'").replace(/œ/gi, 'oe').toLowerCase();
    function search() {
        const words = plain($('wikiSearch').value).split(/\s+/).filter(Boolean);
        let shown = 0;
        $('wikiList').querySelectorAll('[role="group"]').forEach(group => {
            const title = group.querySelector('h3').firstChild.textContent;
            let here = 0;
            group.querySelectorAll('[data-item]').forEach(b => {
                const item = wiki && find(b.dataset.item);
                const text = plain(`${b.querySelector('span').textContent} ${title} ${item ? item.what : ''}`);
                b.hidden = !words.every(w => text.includes(w));
                if (!b.hidden) here++;
            });
            group.hidden = !here;
            group.querySelector('small').textContent = here;
            shown += here;
        });
        $('wikiNone').hidden = shown > 0;
    }

    const link = (key, name) => `<button type="button" class="adm-wiki-link" data-item="${HG.esc(key)}">${HG.esc(name)}</button>`;
    // A value of a page: text, a number, snowflakes, a share, or an upgrade to open
    const cell = v => (v === null || typeof v !== 'object' ? (typeof v === 'number' ? HG.fmt(v) : v)
        : 'flakes' in v ? (v.most ? T('jusqu’à {n}', 'up to {n}', { n: fine(v.flakes) }) : fine(v.flakes)) : percent(v.percent));

    // Duos, events and rules: figures, notes and a table, all told by the server
    function drawPage(page) {
        $('wikiName').textContent = page.name;
        $('wikiWhat').textContent = page.what;
        $('wikiStats').hidden = !page.stats.length;
        renderStats($('wikiStats'), page.stats.map(([label, value, sub]) => [label, cell(value), sub]));
        $('wikiNotes').innerHTML = page.notes.map(([label, value]) => `<li><b>${HG.esc(label)}</b> ${HG.esc(value)}</li>`).join('');
        if (page.table) {
            $('wikiTableTitle').textContent = page.table.title;
            $('wikiLevels').tHead.innerHTML = `<tr>${page.table.head.map((h, i) => `<th scope="col"${i ? '' : ' class="is-name"'}><span>${HG.esc(h)}</span></th>`).join('')}</tr>`;
            $('wikiLevels').tBodies[0].innerHTML = page.table.rows.map(row => `<tr>${row.map((v, i) => `<td${i ? '' : ' class="is-name"'}>${v && v.item ? link(v.item, v.name) : HG.esc(String(cell(v)))}</td>`).join('')}</tr>`).join('');
        }
        if (page.owners) drawOwners(page.owners.map(o => ({ ...o, level: 1 })), 1);
    }

    function drawOwners(owners, max) {
        $('wikiOwnersCount').textContent = `${HG.fmt(owners.length)} / ${HG.fmt(wiki.players.length)}`;
        $('wikiOwners').innerHTML = owners.map(o => `<li${o.level >= max ? ' class="is-max"' : ''}><button type="button" data-player="${HG.esc(o.id)}">${HG.esc(o.name)}${max === 1 ? '' : ` <b>${o.level}</b>`}</button></li>`).join('')
            || `<li>${T('Personne', 'Nobody')}</li>`;
    }

    function drawItem() {
        const item = find(chosen), page = !item.levels;
        $('wikiTableTitle').hidden = $('wikiLevels').parentElement.hidden = page && !item.table;
        $('wikiHint').hidden = page;
        $('wikiOwnersTitle').hidden = $('wikiOwners').hidden = page && !item.owners;
        $('wikiLevels').classList.toggle('is-text', page);
        if (page) { drawPage(item); return; }
        $('wikiStats').hidden = false;
        $('wikiTableTitle').textContent = T('Niveau par niveau', 'Level by level');
        const [unit, text] = KINDS[item.kind], once = item.max === 1;
        const first = item.levels[0], last = item.levels[item.levels.length - 1];
        const who = wiki.players.find(p => p.id === wiki.player);
        $('wikiName').textContent = item.name;
        $('wikiWhat').textContent = item.what + (once ? '' : ` ${item.kind === 'auto_add' ? T('(au niveau 1)', '(at level 1)') : T('(par niveau)', '(per level)')}`);
        renderStats($('wikiStats'), once ? [
            [T('Prix', 'Price'), big(first.price), T('s’achète une seule fois', 'bought once')],
            [T('Rentabilisé en', 'Pays for itself in'), payText(first.payback), T('dans ce village', 'in this village')],
        ] : [
            [T('Niveau 1', 'Level 1'), big(first.price), `${unit} : ${text(first.effect)}`],
            [T('Niveau {n}', 'Level {n}', { n: item.max }), big(last.price), `${unit} : ${text(last.effect)}`],
            [T('Tout acheter', 'Everything'), big(last.spent), T('du niveau 1 au niveau {n}', 'from level 1 to level {n}', { n: item.max })],
            [T('Hausse du prix', 'Price growth'), `×${HG.fmt(item.growth, 2)}`, item.soft ? T('puis ×{x} après le niveau {n}', 'then ×{x} after level {n}', { x: HG.fmt(item.soft.growth, 2), n: item.soft.after }) : T('à chaque niveau', 'at each level')],
        ]);
        const at = x => (x.level > 1 ? T('{name} niveau {n}', '{name} level {n}', { name: x.name, n: x.level }) : x.name);
        const notes = [];
        if (item.needs) notes.push([T('S’ouvre avec', 'Opens with'), at(item.needs)]);
        item.opens.forEach(o => notes.push([T('Ouvre au niveau {n}', 'Opens at level {n}', { n: o.level }), o.name]));
        if (['click', 'auto'].includes(item.kind)) notes.push([T('Force', 'Strength'), T('en plus de s’ajouter, l’effet double tous les 25 niveaux, petit à petit', 'on top of adding up, the effect doubles every 25 levels, little by little')]);
        if (item.kind === 'auto_add') notes.push([T('Force', 'Strength'), T('chaque niveau rapporte 25 % de plus que le précédent ; Grelots, Guirlandes et Feu de cheminée ne la multiplient pas', 'each level makes 25% more than the one before; Sleigh bells, Garlands and Fireplace do not multiply it')]);
        notes.push(...item.notes);
        item.duos.forEach(d => notes.push([T('Duo au niveau {n}', 'Duo at level {n}', { n: d.level }), ` (${T('avec', 'with')} ${d.with.map(at).join(', ')}) : ${d.what}`, d]));
        $('wikiNotes').innerHTML = notes.map(([label, value, duo]) => `<li><b>${HG.esc(label)}</b> ${duo ? link(duo.key, duo.name) : ''}${HG.esc(value)}</li>`).join('');
        $('wikiHint').textContent = (who ? T('Colonnes de droite : dans le village de {name}, avec toutes ses autres améliorations. ', 'Columns on the right: in the village of {name}, with all their other upgrades. ', { name: who.name })
            : T('Colonnes de droite : dans un village vide, sans aucune autre amélioration. ', 'Columns on the right: in an empty village, without any other upgrade. '))
            + T('« Rentabilisé en » compte 10 clics par seconde, le rythme de l’ours, sans bonus temporaire.', '“Pays for itself in” counts 10 clicks a second, the pace of the bear, without temporary bonuses.');

        // [heading, text of a level]; the production or the clicks are left out when no level changes them
        const columns = [[T('Prix', 'Price'), l => big(l.price)], [T('Prix cumulé', 'Total price'), l => big(l.spent)], [unit, l => text(l.effect)]];
        if (!once) columns.push([T('Ajout', 'Added'), l => `+${text(l.more)}`]);
        if (item.levels.some(l => l.rate_more > 0)) columns.push([T('Production', 'Production'), l => `${fine(l.rate)} /s`], [T('Gain /s', 'Gain /s'), l => plus(l.rate_more, fine)]);
        if (item.levels.some(l => l.click_more > 0)) columns.push([T('Par clic', 'Per click'), l => fine(l.click)], [T('Gain /clic', 'Gain /click'), l => plus(l.click_more, fine)]);
        columns.push([T('Rentabilisé en', 'Pays for itself in'), l => payText(l.payback)]);
        const labels = [T('Niveau', 'Level'), ...columns.map(c => c[0])];
        $('wikiLevels').tHead.innerHTML = `<tr>${labels.map((l, i) => `<th scope="col"${i ? '' : ' class="is-name"'}><span>${l}</span></th>`).join('')}</tr>`;
        $('wikiLevels').tBodies[0].innerHTML = item.levels.map(l => {
            const tags = [];
            if (l.level === item.level) tags.push(T('ici', 'here'));
            if (l.tier) tags.push(T('palier {n}', 'tier {n}', { n: l.tier }));
            if (item.duos.some(d => d.level === l.level)) tags.push(T('duo', 'duo'));
            return `<tr${l.level === item.level ? ' class="is-on"' : ''}><td class="is-name">${l.level}${tags.map(t => ` <i class="adm-wiki-tag">${t}</i>`).join('')}</td>${columns.map(c => `<td>${c[1](l)}</td>`).join('')}</tr>`;
        }).join('');
        drawOwners(item.owners, item.max);
    }

    // The level reached by the village in the middle of the table
    function toLevel() {
        const box = $('wikiLevels').parentElement, row = box.querySelector('tr.is-on');
        box.scrollTop = row ? row.offsetTop - box.clientHeight / 2 : 0;
    }

    function draw() {
        if (!find(chosen)) chosen = wiki.items[0].key;
        $('wikiPlayer').innerHTML = `<option value="">${T('Personne (village vide)', 'Nobody (empty village)')}</option>`
            + wiki.players.map(p => `<option value="${HG.esc(p.id)}">${p.owner ? '–' : p.rank + '.'} ${HG.esc(p.name)}</option>`).join('');
        $('wikiPlayer').value = wiki.player;
        search();
        drawList();
        drawItem();
        toLevel();
    }

    // player null: the admin's own village
    function load() {
        const turn = ++asked;
        return fetch('/admin/game/wiki' + (player === null ? '' : `?player=${encodeURIComponent(player)}`), { credentials: 'same-origin' })
            .then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
            .then(json => { if (turn === asked) { wiki = json; player = json.player; draw(); } })
            .catch(err => {
                if (turn !== asked) return;
                console.error('Game wiki failed:', err);
                $('wikiName').textContent = T('Erreur de chargement', 'Loading error');
            });
    }

    function open(key, id) {
        chosen = key;
        player = id;
        $('wikiSearch').value = '';  // the whole list, with this upgrade in it
        switchGraphTab('tab-wiki');
        window.scrollTo(0, 0);
    }

    document.addEventListener('DOMContentLoaded', () => {
        const pick = key => {
            chosen = key;
            drawList();
            drawItem();
            toLevel();
            // On a phone the list is above the page of the upgrade
            if (window.innerWidth < 900) $('wikiName').scrollIntoView({ behavior: 'smooth', block: 'start' });
        };
        // The list, and the names to open in a page (duos, upgrades)
        $('tab-wiki').addEventListener('click', e => {
            const b = e.target.closest('[data-item]');
            if (b && wiki) pick(b.dataset.item);
        });
        $('wikiSearch').addEventListener('input', search);
        $('wikiSearch').addEventListener('keydown', e => {
            const first = e.key === 'Enter' && wiki && $('wikiList').querySelector('[role="group"]:not([hidden]) [data-item]:not([hidden])');
            if (first) pick(first.dataset.item);
        });
        $('wikiPlayer').addEventListener('change', e => { player = e.target.value; load(); });
        $('wikiOwners').addEventListener('click', e => {
            const b = e.target.closest('[data-player]');
            if (b) window.HGGame.open(b.dataset.player);
        });
    });

    window.HGWiki = { show: on => { if (on) load(); }, load, open };
})();
