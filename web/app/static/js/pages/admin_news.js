/* Admin > Actus: the news articles of the home page panel (app/announcements/news.py).
   A list (status, views, Discord), an editor in French and English with a live preview, the cover upload, and the
   Discord channel where the bot posts an article on demand. Loaded the first time the section is opened. */
(function () {
    const app = document.getElementById('newsApp');
    if (!app) return;
    const T = (fr, en, vars) => HG.tr(fr, en, vars);
    const esc = v => HG.esc(v == null ? '' : v);
    const csrf = () => document.getElementById('newsCsrf').value;
    const icons = document.getElementById('newsIcons');
    const icon = name => { const el = icons && icons.content.querySelector(`[data-icon="${name}"]`); return el ? el.innerHTML : ''; };
    const num = n => new Intl.NumberFormat(HG.locale).format(n || 0);
    let data = null, editing = null, lang = 'fr', previewTimer = null;

    const TAGS = {
        announce: T('Annonce', 'Announcement'), event: T('Événement', 'Event'),
        feature: T('Nouveauté', 'New feature'), maintenance: T('Maintenance', 'Maintenance'),
    };
    const ERRORS = {
        title: T('Le titre en français est obligatoire.', 'The French title is required.'),
        url: T('Le lien du bouton doit commencer par https:// ou /.', 'The button link must start with https:// or /.'),
        dates: T('La fin doit venir après la publication.', 'The end must come after the publication.'),
        type: T('Image refusée : PNG, JPEG, WebP ou GIF seulement.', 'Image refused: PNG, JPEG, WebP or GIF only.'),
        size: T('Image trop lourde : 3 Mo au plus.', 'Image too heavy: 3 MB at most.'),
        settings: T('Choisis d’abord le salon Discord des actus.', 'Choose the Discord channel of the news first.'),
        draft: T('Publie l’article avant de le poster sur Discord.', 'Publish the article before posting it on Discord.'),
        wait: T('Un envoi vient d’être demandé : attends une minute.', 'A post was just asked: wait a minute.'),
        server: T('Ce serveur n’est pas (ou plus) un serveur du bot.', 'This server is not (or no longer) one of the bot’s.'),
        channel: T('Ce salon n’existe pas sur ce serveur.', 'This channel does not exist on this server.'),
        error: T('L’opération a échoué.', 'The operation failed.'),
    };

    // ------------------------------------------------------------------ dates: stored in UTC, typed in Paris time
    const utc = iso => (iso ? new Date(iso + 'Z') : null);
    const when = iso => (iso ? utc(iso).toLocaleString(HG.locale, { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Paris' }) : '—');
    function toLocalInput(iso) {
        if (!iso) return '';
        const parts = Object.fromEntries(new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/Paris', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
            .formatToParts(utc(iso)).map(p => [p.type, p.value]));
        return `${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}`;
    }
    function state(a) {
        const now = new Date();
        if (a.status !== 'published') return ['draft', T('Brouillon', 'Draft')];
        if (a.publish_at && utc(a.publish_at) > now) return ['scheduled', T('Programmé', 'Scheduled')];
        if (a.expire_at && utc(a.expire_at) <= now) return ['expired', T('Terminé', 'Ended')];
        return ['live', T('En ligne', 'Live')];
    }
    function discordState(a) {
        if (a.discord_ok === true) return `<span class="adm-pn-tag is-ok" title="${esc(when(a.discord_posted_at))}">${esc(T('Posté', 'Posted'))}</span>`;
        if (a.discord_ok === false) return `<span class="adm-pn-tag is-ko" title="${esc(a.discord_detail)}">${esc(T('Échec', 'Failed'))}</span>`;
        if (a.discord_requested_at) return `<span class="adm-pn-tag is-wait">${esc(T('En attente du bot', 'Waiting for the bot'))}</span>`;
        return '<span class="adm-muted">—</span>';
    }

    async function post(url, body) {
        body.append('csrf_token', csrf());
        const res = await fetch(url, { method: 'POST', body, credentials: 'same-origin' });
        if (res.status === 413) return { ok: false, error: 'size' };
        return res.ok ? res.json() : { ok: false, error: 'error' };
    }
    async function load() {
        const res = await fetch('/admin/news', { credentials: 'same-origin' });
        data = await res.json();
    }

    // ------------------------------------------------------------------ list
    function renderList(message) {
        editing = null;
        const rows = data.articles.map(a => {
            const [key, label] = state(a);
            return `<tr data-id="${a.id}">
                <td><span class="nw-row-title">${a.pinned ? `<i class="nw-pin" title="${esc(T('Épinglé', 'Pinned'))}">${icon('pin', 11)}</i>` : ''}${esc(a.title_fr)}</span>
                    <small class="adm-muted">/news/${esc(a.slug)}${a.title_en ? '' : ' · ' + esc(T('sans anglais', 'no English'))}</small></td>
                <td><span class="nw-tag is-${esc(a.tag)}">${esc(TAGS[a.tag] || a.tag)}</span></td>
                <td><span class="nw-state is-${key}">${esc(label)}</span></td>
                <td class="adm-muted">${esc(when(a.publish_at || a.created_at))}${a.expire_at ? ' → ' + esc(when(a.expire_at)) : ''}</td>
                <td title="${esc(T('Vues', 'Views'))}">${num(a.views)} ${esc(T('vues', 'views'))}</td>
                <td>${discordState(a)}</td>
                <td class="nw-actions">
                    <button type="button" class="adm-btn" data-act="edit">${esc(T('Modifier', 'Edit'))}</button>
                    ${key === 'live' ? `<a class="adm-btn" href="/news/${encodeURIComponent(a.slug)}" target="_blank" rel="noopener">${esc(T('Voir', 'View'))}</a>` : ''}
                    <button type="button" class="adm-btn" data-act="discord"${a.status === 'published' ? '' : ' disabled'}>${esc(T('Discord', 'Discord'))}</button>
                    <button type="button" class="adm-btn nw-danger" data-act="delete">${esc(T('Supprimer', 'Delete'))}</button>
                </td></tr>`;
        }).join('');
        const s = data.settings;
        app.innerHTML = `
            <section class="an-card">
                <div class="an-card-head"><div>
                    <h2 class="an-card-title">${esc(T('Articles', 'Articles'))}</h2>
                    <p class="an-card-desc">${esc(T('Affichés dans le panneau « Actus » de l’accueil et sur leur page /news. Un seul article épinglé à la fois : il s’affiche sous « En direct » sur l’accueil.', 'Shown in the “News” panel of the home page and on their /news page. One pinned article at a time: it shows under “Live” on the home page.'))}</p>
                </div><button type="button" class="adm-btn adm-btn-primary" data-act="new">${icon('plus', 12)} ${esc(T('Nouvel article', 'New article'))}</button></div>
                <p class="adm-pn-status${message ? ' is-ok' : ''}" id="nwStatus" role="status">${esc(message || '')}</p>
                <table class="adm-table nw-list"><tbody>${rows || `<tr><td class="adm-muted">${esc(T('Aucun article pour l’instant.', 'No article yet.'))}</td></tr>`}</tbody></table>
            </section>
            <form class="an-card adm-pn" id="nwSettings" autocomplete="off">
                <div class="an-card-head"><div>
                    <h2 class="an-card-title">${esc(T('Salon Discord des actus', 'Discord channel of the news'))}</h2>
                    <p class="an-card-desc">${esc(T('Le bouton « Discord » d’un article publié le fait poster par le bot dans ce salon (titre, résumé, couverture et lien), dans la minute. Un autre salon que celui des patch notes.', 'The “Discord” button of a published article makes the bot post it in this channel (title, summary, cover and link), within a minute. Another channel than the patch notes one.'))}</p>
                </div></div>
                <div class="adm-pn-grid">
                    <label class="adm-pn-field"><span>${esc(T('Serveur', 'Server'))}</span><select class="adm-select" name="server_id" id="nwServer">
                        <option value="">${esc(T('Aucun (désactivé)', 'None (off)'))}</option>
                        ${data.servers.map(x => `<option value="${esc(x.server_id)}"${x.server_id === s.server_id ? ' selected' : ''}>${esc(x.name)}</option>`).join('')}</select></label>
                    <label class="adm-pn-field"><span>${esc(T('Salon', 'Channel'))}</span><select class="adm-select" name="channel_id" id="nwChannel"></select></label>
                    <label class="adm-pn-field"><span>${esc(T('Rôle à mentionner', 'Role to mention'))}</span><select class="adm-select" name="mention_role_id" id="nwRole"></select></label>
                </div>
                <div class="adm-pn-actions"><button type="submit" class="adm-btn adm-btn-primary">${esc(T('Enregistrer', 'Save'))}</button>
                    <span class="adm-pn-status" id="nwSettingsStatus" role="status"></span></div>
            </form>`;
        fillGuild(data, s.channel_id, s.mention_role_id);
    }

    function fillGuild(guild, chosenChannel, chosenRole) {
        const channel = document.getElementById('nwChannel'), role = document.getElementById('nwRole');
        channel.innerHTML = `<option value="">${esc(T('Choisir un salon…', 'Choose a channel…'))}</option>` + (guild.channels || []).map(c =>
            `<option value="${esc(c.id)}">${c.kind === 'announcement' ? '📢 ' : '#'}${esc(c.name)}${c.can_send ? '' : ' · ' + esc(T('le bot ne peut pas y écrire', 'the bot cannot write there'))}</option>`).join('');
        channel.value = chosenChannel || '';
        role.innerHTML = `<option value="">${esc(T('Personne', 'Nobody'))}</option>` + (guild.roles || []).map(r => `<option value="${esc(r.id)}">@${esc(r.name)}</option>`).join('');
        role.value = chosenRole || '';
    }

    // ------------------------------------------------------------------ editor
    function field(name, label, value, opts = {}) {
        const attrs = `name="${name}" ${opts.max ? `maxlength="${opts.max}"` : ''} ${opts.placeholder ? `placeholder="${esc(opts.placeholder)}"` : ''}`;
        const input = opts.area
            ? `<textarea class="nw-input${opts.tall ? ' is-tall' : ''}" ${attrs} rows="${opts.tall ? 14 : 2}">${esc(value)}</textarea>`
            : `<input class="nw-input" type="${opts.type || 'text'}" ${attrs} value="${esc(value)}">`;
        return `<label class="adm-pn-field${opts.wide ? ' nw-wide' : ''}"><span>${esc(label)}${opts.count ? ` <em class="nw-count" data-count="${name}"></em>` : ''}</span>${input}</label>`;
    }

    function renderEditor(a) {
        editing = a || { id: '', tag: 'announce', status: 'draft', pinned: false };
        const e = editing;
        const langPane = code => `<div class="nw-lang-pane" data-lang="${code}"${code === lang ? '' : ' hidden'}>
            ${field(`title_${code}`, T('Titre', 'Title'), e[`title_${code}`], { max: 160, wide: true, count: true, placeholder: code === 'en' ? T('Vide : le titre français est repris', 'Empty: the French title is used') : '' })}
            ${field(`summary_${code}`, T('Résumé (panneau de l’accueil et Discord)', 'Summary (home panel and Discord)'), e[`summary_${code}`], { max: 300, area: true, wide: true, count: true })}
            <div class="adm-pn-field nw-wide"><span>${esc(T('Texte', 'Text'))}</span>
                <div class="nw-toolbar" data-for="body_${code}">
                    <button type="button" data-md="bold" title="${esc(T('Gras', 'Bold'))}"><b>B</b></button>
                    <button type="button" data-md="italic" title="${esc(T('Italique', 'Italic'))}"><i>I</i></button>
                    <button type="button" data-md="h2" title="${esc(T('Intertitre', 'Heading'))}">H</button>
                    <button type="button" data-md="list" title="${esc(T('Liste', 'List'))}">•</button>
                    <button type="button" data-md="link" title="${esc(T('Lien', 'Link'))}">${esc(T('Lien', 'Link'))}</button>
                    <button type="button" data-md="image" title="${esc(T('Image', 'Image'))}">${icon('image', 12)} ${esc(T('Image', 'Image'))}</button>
                    <span class="adm-muted">${esc(T('**gras**, *italique*, ## intertitre, - liste, [texte](https://…)', '**bold**, *italic*, ## heading, - list, [text](https://…)'))}</span>
                </div>
                <textarea class="nw-input is-tall" name="body_${code}" rows="14" maxlength="20000">${esc(e[`body_${code}`])}</textarea></div>
            ${field(`button_${code}`, T('Texte du bouton', 'Button text'), e[`button_${code}`], { max: 60, placeholder: T('Ex. Découvrir', 'E.g. Discover') })}
        </div>`;
        app.innerHTML = `
            <form class="nw-editor" id="nwForm" autocomplete="off">
                <input type="hidden" name="id" value="${esc(e.id)}">
                <input type="hidden" name="cover_id" value="${esc(e.cover_id || '')}">
                <div class="nw-editor-head">
                    <button type="button" class="adm-btn" data-act="back">← ${esc(T('Articles', 'Articles'))}</button>
                    <h2>${esc(e.id ? T('Modifier l’article', 'Edit the article') : T('Nouvel article', 'New article'))}</h2>
                    <span class="adm-pn-status" id="nwFormStatus" role="status"></span>
                    <button type="submit" class="adm-btn adm-btn-primary">${esc(T('Enregistrer', 'Save'))}</button>
                </div>
                <div class="nw-editor-grid">
                    <div class="nw-col">
                        <section class="an-card">
                            <div class="adm-seg nw-langs" role="tablist">
                                <button type="button" data-lang="fr" class="${lang === 'fr' ? 'active' : ''}">Français</button>
                                <button type="button" data-lang="en" class="${lang === 'en' ? 'active' : ''}">English</button>
                            </div>
                            ${langPane('fr')}${langPane('en')}
                        </section>
                    </div>
                    <div class="nw-col">
                        <section class="an-card">
                            <h3 class="an-card-title">${esc(T('Publication', 'Publishing'))}</h3>
                            <div class="adm-pn-grid nw-grid-2">
                                <label class="adm-pn-field"><span>${esc(T('Statut', 'Status'))}</span><select class="adm-select" name="status">
                                    <option value="draft"${e.status === 'draft' ? ' selected' : ''}>${esc(T('Brouillon', 'Draft'))}</option>
                                    <option value="published"${e.status === 'published' ? ' selected' : ''}>${esc(T('Publié', 'Published'))}</option></select></label>
                                <label class="adm-pn-field"><span>${esc(T('Catégorie', 'Category'))}</span><select class="adm-select" name="tag">
                                    ${data.tags.map(t => `<option value="${t}"${e.tag === t ? ' selected' : ''}>${esc(TAGS[t] || t)}</option>`).join('')}</select></label>
                                ${field('publish_at', T('Publier le (heure de Paris)', 'Publish on (Paris time)'), toLocalInput(e.publish_at), { type: 'datetime-local' })}
                                ${field('expire_at', T('Retirer le (facultatif)', 'Remove on (optional)'), toLocalInput(e.expire_at), { type: 'datetime-local' })}
                            </div>
                            <div class="nw-checks">
                                <label class="adm-toggle"><input type="checkbox" name="pinned" value="1"${e.pinned ? ' checked' : ''}> ${esc(T('Épingler (affichée sous « En direct » sur l’accueil)', 'Pin (shown under “Live” on the home page)'))}</label>
                                ${(() => { const other = data.articles.find(x => x.pinned && String(x.id) !== String(e.id)); return other ? `<p class="nw-note">${esc(T('Épingler celle-ci retire l’épingle de « {t} ».', 'Pinning this one unpins “{t}”.', { t: other.title_fr }))}</p>` : ''; })()}
                            </div>
                            ${e.id ? '' : field('slug', T('Adresse (facultatif)', 'Address (optional)'), '', { max: 80, placeholder: T('tirée du titre', 'taken from the title') })}
                        </section>
                        <section class="an-card">
                            <h3 class="an-card-title">${esc(T('Couverture', 'Cover'))}</h3>
                            <div class="nw-cover" id="nwCover"></div>
                            <div class="nw-cover-actions">
                                <label class="adm-btn">${icon('image', 12)} ${esc(T('Choisir une image', 'Choose an image'))}<input type="file" accept="image/png,image/jpeg,image/webp,image/gif" id="nwCoverFile" hidden></label>
                                <button type="button" class="adm-btn" data-act="nocover">${esc(T('Retirer', 'Remove'))}</button>
                                <span class="adm-muted">${esc(T('16:9 conseillé · 3 Mo max', '16:9 advised · 3 MB max'))}</span>
                            </div>
                        </section>
                        <section class="an-card">
                            <h3 class="an-card-title">${esc(T('Bouton', 'Button'))}</h3>
                            ${field('button_url', T('Lien du bouton (https://… ou /page)', 'Button link (https://… or /page)'), e.button_url, { max: 500, placeholder: '/wrapped/2026' })}
                        </section>
                        <section class="an-card nw-preview-card">
                            <h3 class="an-card-title">${esc(T('Aperçu', 'Preview'))}</h3>
                            <article class="nw-preview" id="nwPreview"></article>
                        </section>
                    </div>
                </div>
            </form>`;
        renderCover();
        updateCounts();
        schedulePreview();
    }

    function renderCover() {
        const id = document.querySelector('#nwForm [name="cover_id"]').value;
        document.getElementById('nwCover').innerHTML = id ? `<img src="/news/image/${encodeURIComponent(id)}" alt="">` : `<span class="adm-muted">${esc(T('Pas de couverture', 'No cover'))}</span>`;
    }
    function updateCounts() {
        document.querySelectorAll('#nwForm [data-count]').forEach(el => {
            const input = document.querySelector(`#nwForm [name="${el.dataset.count}"]`);
            el.textContent = `${input.value.length}/${input.maxLength}`;
        });
    }
    function schedulePreview() {
        clearTimeout(previewTimer);
        previewTimer = setTimeout(renderPreview, 350);
    }
    async function renderPreview() {
        const form = document.getElementById('nwForm');
        if (!form) return;
        const v = name => (form.elements[`${name}_${lang}`].value.trim() || form.elements[`${name}_fr`].value.trim());
        const body = new FormData();
        body.append('text', v('body'));
        const res = await post('/admin/news/preview', body);
        const cover = form.elements.cover_id.value;
        const tag = form.elements.tag.value;
        document.getElementById('nwPreview').innerHTML = `
            ${cover ? `<img class="nw-preview-cover" src="/news/image/${encodeURIComponent(cover)}" alt="">` : ''}
            <span class="nw-tag is-${esc(tag)}">${esc(TAGS[tag] || tag)}</span>
            <h4>${esc(v('title')) || `<span class="adm-muted">${esc(T('Sans titre', 'Untitled'))}</span>`}</h4>
            ${v('summary') ? `<p class="nw-preview-summary">${esc(v('summary'))}</p>` : ''}
            <div class="nw-preview-body">${res.html || ''}</div>
            ${v('button') && form.elements.button_url.value ? `<span class="adm-btn adm-btn-primary">${esc(v('button'))} →</span>` : ''}`;
    }

    function wrapSelection(textarea, kind) {
        const { selectionStart: a, selectionEnd: b, value } = textarea;
        const picked = value.slice(a, b);
        const lineStart = value.lastIndexOf('\n', a - 1) + 1;
        let text, cursor;
        if (kind === 'bold' || kind === 'italic') {
            const mark = kind === 'bold' ? '**' : '*';
            text = value.slice(0, a) + mark + (picked || T('texte', 'text')) + mark + value.slice(b);
            cursor = a + mark.length + (picked || T('texte', 'text')).length + mark.length;
        } else if (kind === 'h2' || kind === 'list') {
            const prefix = kind === 'h2' ? '## ' : '- ';
            text = value.slice(0, lineStart) + prefix + value.slice(lineStart);
            cursor = b + prefix.length;
        } else {
            const url = prompt(T('Adresse du lien (https://…)', 'Link address (https://…)'), 'https://');
            if (!url) return;
            const label = picked || T('lien', 'link');
            text = value.slice(0, a) + `[${label}](${url})` + value.slice(b);
            cursor = a + label.length + url.length + 4;
        }
        textarea.value = text;
        textarea.focus();
        textarea.setSelectionRange(cursor, cursor);
        textarea.dispatchEvent(new Event('input', { bubbles: true }));
    }

    async function upload(file) {
        const body = new FormData();
        body.append('image', file);
        return post('/admin/news/image', body);
    }

    // ------------------------------------------------------------------ events
    app.addEventListener('click', async e => {
        const btn = e.target.closest('[data-act], [data-lang], [data-md]');
        if (!btn) return;
        if (btn.dataset.lang && btn.closest('.nw-langs')) {
            lang = btn.dataset.lang;
            app.querySelectorAll('.nw-langs button').forEach(b => b.classList.toggle('active', b.dataset.lang === lang));
            app.querySelectorAll('.nw-lang-pane').forEach(p => { p.hidden = p.dataset.lang !== lang; });
            schedulePreview();
            return;
        }
        if (btn.dataset.md) {
            const area = app.querySelector(`[name="${btn.closest('.nw-toolbar').dataset.for}"]`);
            if (btn.dataset.md !== 'image') return wrapSelection(area, btn.dataset.md);
            const input = Object.assign(document.createElement('input'), { type: 'file', accept: 'image/png,image/jpeg,image/webp,image/gif' });
            input.addEventListener('change', async () => {
                if (!input.files[0]) return;
                const r = await upload(input.files[0]);
                if (!r.ok) return say('nwFormStatus', ERRORS[r.error] || ERRORS.error, false);
                const at = area.selectionStart;
                area.value = area.value.slice(0, at) + `\n![](${r.url})\n` + area.value.slice(at);
                area.dispatchEvent(new Event('input', { bubbles: true }));
            });
            input.click();
            return;
        }
        const act = btn.dataset.act;
        const row = btn.closest('tr[data-id]');
        const article = row && data.articles.find(a => String(a.id) === row.dataset.id);
        if (act === 'new') renderEditor(null);
        else if (act === 'edit') renderEditor(article);
        else if (act === 'back') { await load(); renderList(); }
        else if (act === 'nocover') { app.querySelector('[name="cover_id"]').value = ''; renderCover(); schedulePreview(); }
        else if (act === 'delete') {
            if (!confirm(T('Supprimer « {t} » ? C’est définitif.', 'Delete “{t}”? This cannot be undone.', { t: article.title_fr }))) return;
            const r = await post(`/admin/news/${article.id}/delete`, new FormData());
            await load();
            renderList(r.ok ? T('Article supprimé.', 'Article deleted.') : '');
        } else if (act === 'discord') {
            btn.disabled = true;
            const r = await post(`/admin/news/${article.id}/discord`, new FormData());
            await load();
            renderList();
            say('nwStatus', r.ok ? T('Demandé : le bot poste dans la minute.', 'Asked: the bot posts within a minute.') : ERRORS[r.error] || ERRORS.error, r.ok);
        }
    });

    app.addEventListener('input', e => {
        if (!e.target.closest('#nwForm')) return;
        updateCounts();
        schedulePreview();
    });

    app.addEventListener('change', async e => {
        if (e.target.id === 'nwCoverFile' && e.target.files[0]) {
            const r = await upload(e.target.files[0]);
            e.target.value = '';
            if (!r.ok) return say('nwFormStatus', ERRORS[r.error] || ERRORS.error, false);
            app.querySelector('[name="cover_id"]').value = r.id;
            renderCover();
            schedulePreview();
        } else if (e.target.id === 'nwServer') {
            const res = await fetch(`/admin/patchnotes/guild?server=${encodeURIComponent(e.target.value)}`, { credentials: 'same-origin' });
            fillGuild(await res.json(), '', '');
        } else if (e.target.closest('#nwForm')) schedulePreview();
    });

    app.addEventListener('submit', async e => {
        e.preventDefault();
        const form = e.target;
        if (form.id === 'nwSettings') {
            const r = await post('/admin/news/settings', new FormData(form));
            say('nwSettingsStatus', r.ok ? T('Enregistré.', 'Saved.') : ERRORS[r.error] || ERRORS.error, r.ok);
            if (r.ok) await load();
            return;
        }
        const r = await post('/admin/news', new FormData(form));
        if (!r.ok) return say('nwFormStatus', ERRORS[r.error] || ERRORS.error, false);
        await load();
        renderEditor(r.article);
        say('nwFormStatus', T('Enregistré.', 'Saved.'), true);
    });

    function say(id, text, ok) {
        const el = document.getElementById(id);
        if (!el) return;
        el.textContent = text;
        el.className = `adm-pn-status ${ok ? 'is-ok' : 'is-ko'}`;
    }

    // Opened from the menu (admin.js): loaded once, then kept (the editor is not reset when coming back)
    window.HGNews = {
        async open() {
            if (data) return;
            try {
                await load();
                renderList();
            } catch (err) {
                app.innerHTML = `<p class="adm-pn-status is-ko">${esc(ERRORS.error)}</p>`;
            }
        },
    };
})();
