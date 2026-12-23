/* Admin console, wiki of the Christmas game: every upgrade level by level, from /admin/game/wiki. The figures "in the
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

    function drawList() {
        $('wikiList').querySelectorAll('[data-item]').forEach(b => {
            const item = wiki.items.find(i => i.key === b.dataset.item);
            b.setAttribute('aria-pressed', String(item.key === chosen));
            b.querySelector('b').textContent = !item.level ? '' : item.max > 1 ? item.level : '✓';
        });
    }

    function drawItem() {
        const item = wiki.items.find(i => i.key === chosen) || wiki.items[0];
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
        item.duos.forEach(d => notes.push([T('Duo au niveau {n}', 'Duo at level {n}', { n: d.level }), `${d.name} (${T('avec', 'with')} ${d.with.map(at).join(', ')}) : ${d.what}`]));
        $('wikiNotes').innerHTML = notes.map(([label, value]) => `<li><b>${HG.esc(label)}</b> ${HG.esc(value)}</li>`).join('');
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
        $('wikiOwnersCount').textContent = `${HG.fmt(item.owners.length)} / ${HG.fmt(wiki.players.length)}`;
        $('wikiOwners').innerHTML = item.owners.map(o => `<li${o.level >= item.max ? ' class="is-max"' : ''}><button type="button" data-player="${HG.esc(o.id)}">${HG.esc(o.name)}${once ? '' : ` <b>${o.level}</b>`}</button></li>`).join('')
            || `<li>${T('Personne', 'Nobody')}</li>`;
    }

    // The level reached by the village in the middle of the table
    function toLevel() {
        const box = $('wikiLevels').parentElement, row = box.querySelector('tr.is-on');
        box.scrollTop = row ? row.offsetTop - box.clientHeight / 2 : 0;
    }

    function draw() {
        if (!wiki.items.some(i => i.key === chosen)) chosen = wiki.items[0].key;
        $('wikiPlayer').innerHTML = `<option value="">${T('Personne (village vide)', 'Nobody (empty village)')}</option>`
            + wiki.players.map(p => `<option value="${HG.esc(p.id)}">${p.rank}. ${HG.esc(p.name)}</option>`).join('');
        $('wikiPlayer').value = wiki.player;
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
        switchGraphTab('tab-wiki');
        window.scrollTo(0, 0);
    }

    document.addEventListener('DOMContentLoaded', () => {
        $('wikiList').addEventListener('click', e => {
            const b = e.target.closest('[data-item]');
            if (!b || !wiki) return;
            chosen = b.dataset.item;
            drawList();
            drawItem();
            toLevel();
            // On a phone the list is above the page of the upgrade
            if (window.innerWidth < 900) $('wikiName').scrollIntoView({ behavior: 'smooth', block: 'start' });
        });
        $('wikiPlayer').addEventListener('change', e => { player = e.target.value; load(); });
        $('wikiOwners').addEventListener('click', e => {
            const b = e.target.closest('[data-player]');
            if (b) window.HGGame.open(b.dataset.player);
        });
    });

    window.HGWiki = { show: on => { if (on) load(); }, load, open };
})();
