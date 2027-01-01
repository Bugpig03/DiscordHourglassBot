/* Admin console, "Badges" section of the Christmas game: who gets which badge, before and after they are handed out
   (/admin/game/badges, read again each time it opens). Uses admin.js. */
(() => {
    const $ = id => document.getElementById(id);
    const MARKS = { add: T('à donner', 'to give'), remove: T('à retirer', 'to take back') };
    let data = null, view = 'badge', busy = false;

    const when = v => new Date(v).toLocaleString(HG.locale, { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' });
    const changes = () => data.add + data.remove;
    // Nothing handed out yet: every badge is "to give", no need to say it on each
    const mark = state => (data.handed && MARKS[state] ? `<em>${MARKS[state]}</em>` : '');
    const look = state => (data.handed && state !== 'have' ? ` is-${state}` : '');
    const getting = b => b.players.filter(p => p.state !== 'remove').length;
    const face = p => (p.avatar ? `<img src="${HG.esc(p.avatar)}" alt="" loading="lazy">` : '');
    const profile = p => `/profile/${encodeURIComponent(p.id)}#tab-badges`;
    const icon = b => `<i class="adm-badge-icon" style="color:${HG.esc(b.color)}">${b.icon}</i>`;

    function drawStatus(failed) {
        const fresh = data.handed && !changes();
        const [tone, title, text] = failed ? ['ko', T('L’action a échoué', 'The action failed'), T('Rien n’a été changé. Recharge la page et réessaie.', 'Nothing was changed. Reload the page and try again.')]
            : !data.over ? ['', T('L’événement n’est pas fini', 'The event is not over'), T('Voici qui aurait quoi s’il s’arrêtait maintenant. Tu pourras distribuer après le {d}.', 'This is who would get what if it stopped now. You can hand them out after {d}.', { d: when(data.end) })]
            : !data.handed ? ['warn', T('Pas encore distribués', 'Not handed out yet'), T('Personne n’a ses badges pour le moment. Vérifie la liste ci-dessous, puis distribue.', 'Nobody has their badges yet. Check the list below, then hand them out.')]
            : !fresh ? ['warn', T('À mettre à jour', 'To be updated'), T('Distribués le {d}, mais la liste a changé depuis : {a} à donner, {r} à retirer.', 'Handed out on {d}, but the list changed since: {a} to give, {r} to take back.', { d: when(data.at), a: HG.fmt(data.add), r: HG.fmt(data.remove) })]
            : ['ok', T('Distribués', 'Handed out'), T('Le {d}. Tout le monde a ses badges, il n’y a rien à faire.', 'On {d}. Everybody has their badges, nothing to do.', { d: when(data.at) })];
        $('badgeState').className = `adm-pill ${tone}`;
        $('badgeState').textContent = title;
        $('badgeText').textContent = text;
        $('badgeGive').disabled = !data.over || fresh;
        $('badgeGive').querySelector('span').textContent = !data.handed ? T('Distribuer les badges', 'Hand out the badges') : fresh ? T('Badges à jour', 'Badges up to date') : T('Mettre à jour les badges', 'Update the badges');
        $('badgeResults').href = '/sablier-enneige' + (data.over ? '' : '?preview=1');
        const none = data.players.filter(p => !p.badges.some(b => b.state !== 'remove')).length;
        renderStats($('badgeStats'), [
            [T('Joueurs récompensés', 'Players rewarded'), HG.fmt(data.winners), none ? T('{n} sans badge : moins de {m} flocons', '{n} without a badge: under {m} snowflakes', { n: HG.fmt(none), m: data.least }) : T('tous les joueurs', 'every player')],
            [T('Badges en tout', 'Badges in all'), HG.fmt(data.total), T('{n} badges différents', '{n} different badges', { n: data.badges.length })],
            [T('Déjà sur les profils', 'Already on the profiles'), HG.fmt(data.total - data.add), data.handed ? T('distribués le {d}', 'handed out on {d}', { d: when(data.at) }) : T('rien n’est distribué', 'nothing handed out')],
            [T('Au prochain clic', 'At the next click'), data.remove ? `+${HG.fmt(data.add)} / −${HG.fmt(data.remove)}` : `+${HG.fmt(data.add)}`, changes() ? T('badges à donner ou à retirer', 'badges to give or take back') : T('aucun changement', 'no change'), changes() && data.over ? 'warn' : ''],
        ]);
    }

    function drawList() {
        const people = Object.fromEntries(data.players.map(p => [p.id, p])), looks = Object.fromEntries(data.badges.map(b => [b.key, b]));
        document.querySelectorAll('#badgeView button').forEach(b => { const on = b.dataset.view === view; b.classList.toggle('active', on); b.setAttribute('aria-pressed', String(on)); });
        $('badgeByBadge').hidden = view !== 'badge';
        $('badgeByPlayer').hidden = view !== 'player';
        $('badgeByBadge').innerHTML = data.badges.map(b => `<li>${icon(b)}<div><b>${HG.esc(b.name)}</b><small>${HG.esc(b.rule)}</small></div>
            <div class="adm-badge-who">${getting(b) > 1 ? `<span class="adm-badge-count">${T('{n} joueurs', '{n} players', { n: HG.fmt(getting(b)) })}</span>` : ''}${b.players.map(({ id, state }) => {
            const p = people[id] || { id, name: id };
            return `<a class="adm-badge-chip${look(state)}" href="${profile(p)}" target="_blank" rel="noopener">${face(p)}<span>${HG.esc(p.name)}</span>${mark(state)}</a>`;
        }).join('')}</div></li>`).join('') || `<li>${T('Aucun joueur', 'No player')}</li>`;
        const tag = p => (p.owner ? T('créateur du jeu', 'creator of the game') : p.elf ? T('méchant lutin', 'naughty elf') : p.pact ? T('lutin repenti', 'reformed elf') : p.forgiven ? T('pardonné', 'forgiven') : '');
        $('badgePlayers').innerHTML = `<thead><tr><th class="is-name"><span>${T('Place', 'Place')}</span></th><th class="is-name"><span>${T('Joueur', 'Player')}</span></th><th><span>${T('Flocons', 'Snowflakes')}</span></th><th class="is-name"><span>${T('Badges', 'Badges')}</span></th></tr></thead><tbody>${data.players.map(p => `<tr>
            <td class="is-name">${p.place ? `#${HG.fmt(p.place)}` : '—'}</td>
            <td class="is-name"><a class="adm-user" href="${profile(p)}" target="_blank" rel="noopener">${face(p)}<span class="adm-cut">${HG.esc(p.name)}</span></a>${tag(p) ? `<small class="adm-badge-tag">${tag(p)}</small>` : ''}</td>
            <td>${HG.esc(p.score)}</td>
            <td class="adm-badge-cell"><div class="adm-badge-who">${p.badges.map(({ key, state }) => `<span class="adm-badge-chip${look(state)}">${icon(looks[key])}<span>${HG.esc(looks[key].name)}</span>${mark(state)}</span>`).join('') || `<small class="adm-badge-tag">${T('Aucun : moins de {m} flocons', 'None: under {m} snowflakes', { m: data.least })}</small>`}</div></td></tr>`).join('')}</tbody>`;
    }

    function load() {
        if (busy) return;
        busy = true;
        fetch('/admin/game/badges', { credentials: 'same-origin' })
            .then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
            .then(json => { data = json; drawStatus(); drawList(); })
            .catch(err => { console.error('Badges failed:', err); $('badgeText').textContent = T('Erreur de chargement', 'Loading error'); $('badgeGive').disabled = true; })
            .finally(() => { busy = false; });
    }
    async function give() {
        const ask = data.handed ? T('Mettre à jour les badges ? {a} à donner, {r} à retirer.', 'Update the badges? {a} to give, {r} to take back.', { a: HG.fmt(data.add), r: HG.fmt(data.remove) })
            : T('Distribuer {n} badges à {p} joueurs ? Ils les verront tout de suite sur leur profil.', 'Hand out {n} badges to {p} players? They will see them on their profile at once.', { n: HG.fmt(data.add), p: HG.fmt(data.winners) });
        if (!confirm(ask)) return;
        const body = new FormData();
        body.append('csrf_token', $('watchCsrf').value);
        $('badgeGive').disabled = true;
        let answer = null;
        try {
            const res = await fetch('/admin/game/badges', { method: 'POST', body, credentials: 'same-origin' });
            if (res.ok) answer = await res.json();
        } catch (err) { console.error('Badges not handed out:', err); }
        if (answer) data = answer.badges;
        drawStatus(!(answer && answer.ok));
        drawList();
    }
    document.addEventListener('DOMContentLoaded', () => {
        $('badgeGive').addEventListener('click', give);
        // An avatar that no longer exists on Discord: the default one
        $('tab-badges').addEventListener('error', e => {
            if (e.target.tagName === 'IMG' && !e.target.dataset.lost) { e.target.dataset.lost = '1'; e.target.src = '/static/images/base_avatar_big.png'; }
        }, true);
        document.querySelectorAll('#badgeView button').forEach(b => b.addEventListener('click', () => { view = b.dataset.view; if (data) drawList(); }));
    });
    window.HGBadges = { show: on => { if (on) load(); }, load };
})();
