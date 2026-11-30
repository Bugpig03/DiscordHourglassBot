/* Server management page: sections in tabs (kept in the address #section), dates shown in the visitor's own time,
   and the member search to choose a manager (owner only). */
(function () {
    const T = (fr, en, vars) => HG.tr(fr, en, vars);
    const esc = v => HG.esc(v);

    // ---------------------------------------------------------------- tabs
    const buttons = Array.from(document.querySelectorAll('[data-sm-tab]'));
    const panes = Array.from(document.querySelectorAll('[data-sm-pane]'));
    function show(key, push) {
        if (!panes.some(p => p.dataset.smPane === key)) key = 'general';
        buttons.forEach(b => {
            const on = b.dataset.smTab === key;
            b.classList.toggle('active', on);
            b.setAttribute('aria-selected', String(on));
        });
        panes.forEach(p => { p.hidden = p.dataset.smPane !== key; });
        if (push) history.replaceState(null, '', `${location.pathname}#${key}`);
    }
    buttons.forEach(b => b.addEventListener('click', () => show(b.dataset.smTab, true)));
    const hash = location.hash.replace('#', '');
    if (hash) show(hash, false);
    // A saved form comes back with ?section=…&notice=…: keep only the section in the address
    if (location.search) {
        const active = (buttons.find(b => b.classList.contains('active')) || {}).dataset;
        history.replaceState(null, '', `${location.pathname}#${(active && active.smTab) || 'general'}`);
    }

    // ---------------------------------------------------------------- dates (stored in UTC)
    document.querySelectorAll('time[data-utc]').forEach(el => {
        const d = new Date(el.dataset.utc);
        if (isNaN(d)) return;
        el.dateTime = d.toISOString();
        el.textContent = d.toLocaleString(HG.locale, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
    });

    // ---------------------------------------------------------------- level-up announcements: live preview
    const levels = document.getElementById('smLevels');
    if (levels) {
        const area = levels.querySelector('textarea[name="message"]');
        const preview = levels.querySelector('[data-preview]');
        const card = levels.querySelector('[data-preview-card]');
        const counter = levels.querySelector('[data-counter]');
        const toggle = levels.querySelector('[data-levels-enabled]');
        const switchLabel = levels.querySelector('.sm-switch-label');
        const body = levels.querySelector('[data-levels-body]');
        const max = Number(area.getAttribute('maxlength')) || 300;

        // Discord-like rendering of the text: **bold**, *italics*, the member as a mention or in bold
        const render = () => {
            const mention = levels.querySelector('input[name="mention"]').checked;
            const name = levels.dataset.user || T('membre', 'member');
            const template = area.value.trim() || levels.dataset.default;
            let html = esc(template)
                .replace(/\*\*(.+?)\*\*/g, '<b>$1</b>')
                .replace(/\*(.+?)\*/g, '<i>$1</i>')
                .replace(/\n/g, '<br>');
            const who = mention ? `<span class="sm-mention">@${esc(name)}</span>` : `<b>${esc(name)}</b>`;
            html = html.replace(/\{(membre|member)\}/g, who).replace(/\{(niveau|level)\}/g, esc(levels.dataset.level || '12'))
                .replace(/\{(serveur|server)\}/g, esc(levels.dataset.server || ''));
            preview.innerHTML = html;
            card.hidden = !levels.querySelector('input[name="with_card"]').checked;
            counter.textContent = `${area.value.length} / ${max}`;
            switchLabel.textContent = toggle.checked ? switchLabel.dataset.on : switchLabel.dataset.off;
            body.classList.toggle('is-off', !toggle.checked);
            body.inert = !toggle.checked; // turned off: nothing to change until it is turned on (values kept)
        };
        levels.addEventListener('input', render);
        levels.addEventListener('change', render);
        // Variables inserted where the cursor is
        levels.querySelectorAll('[data-var]').forEach(btn => btn.addEventListener('click', () => {
            const v = btn.dataset.var;
            const start = area.selectionStart ?? area.value.length, end = area.selectionEnd ?? area.value.length;
            if (area.value.length - (end - start) + v.length > max) return;
            area.value = area.value.slice(0, start) + v + area.value.slice(end);
            area.focus();
            area.selectionStart = area.selectionEnd = start + v.length;
            render();
        }));
        render();
    }

    // ---------------------------------------------------------------- reports: one tab per report
    // Each tab shows its report's state (dot) and schedule; the panel shows the next send, in the server's time zone.
    const reportsForm = document.getElementById('smReports');
    if (reportsForm) {
        const tz = reportsForm.dataset.tz || 'UTC';
        const tabs = Array.from(reportsForm.querySelectorAll('[data-rep-tab]'));
        const repPanels = Array.from(reportsForm.querySelectorAll('[data-report]'));
        const showReport = (kind, focus) => {
            tabs.forEach(t => {
                const on = t.dataset.repTab === kind;
                t.classList.toggle('is-active', on);
                t.setAttribute('aria-selected', String(on));
                t.tabIndex = on ? 0 : -1;
                if (on && focus) t.focus();
            });
            repPanels.forEach(p => { p.hidden = p.dataset.report !== kind; });
            try { sessionStorage.setItem('hgSmReport', kind); } catch (e) {}
        };
        tabs.forEach((t, i) => {
            t.addEventListener('click', () => showReport(t.dataset.repTab));
            t.addEventListener('keydown', e => {
                const step = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
                if (!step) return;
                e.preventDefault();
                showReport(tabs[(i + step + tabs.length) % tabs.length].dataset.repTab, true);
            });
        });
        try {
            const saved = sessionStorage.getItem('hgSmReport');
            if (saved && tabs.some(t => t.dataset.repTab === saved)) showReport(saved);
        } catch (e) {}

        // The server's wall clock now, as a Date read in UTC (no time zone maths afterwards)
        const serverNow = () => {
            const parts = {};
            new Intl.DateTimeFormat('en-US', { timeZone: tz, year: 'numeric', month: 'numeric', day: 'numeric', hour: 'numeric', minute: 'numeric', hourCycle: 'h23' })
                .formatToParts(new Date()).forEach(p => { parts[p.type] = Number(p.value); });
            return new Date(Date.UTC(parts.year, parts.month - 1, parts.day, parts.hour % 24, parts.minute));
        };
        // Next send, as the bot's reportDue: daily at the hour, weekly on the day (0 = Monday) at the hour, monthly the 1st
        const nextSend = (kind, hour, weekday) => {
            const now = serverNow();
            const at = (y, m, d) => new Date(Date.UTC(y, m, d, hour));
            const y = now.getUTCFullYear(), m = now.getUTCMonth(), d = now.getUTCDate();
            if (kind === 'monthly') {
                const due = at(y, m, 1);
                return due > now ? due : at(y, m + 1, 1);
            }
            for (let i = 0; i <= 7; i++) {
                const due = at(y, m, d + i);
                if (due <= now) continue;
                if (kind === 'daily' || (due.getUTCDay() + 6) % 7 === weekday) return due;
            }
            return null;
        };
        const fmtNext = due => {
            const text = due.toLocaleString(HG.locale, { timeZone: 'UTC', weekday: 'long', day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' });
            const mins = Math.round((due - serverNow()) / 60000);
            const d = Math.floor(mins / 1440), h = Math.floor((mins % 1440) / 60), mn = mins % 60;
            const left = d ? T('{d} j {h} h', '{d} d {h} h', { d, h }) : h ? T('{h} h {m} min', '{h} h {m} min', { h, m: mn }) : T('{m} min', '{m} min', { m: mn });
            return { text, left };
        };
        const optionText = sel => (sel && sel.value ? sel.options[sel.selectedIndex].textContent.trim() : '');

        const syncReport = panel => {
            const kind = panel.dataset.report;
            const toggle = panel.querySelector('[data-report-enabled]');
            const label = panel.querySelector('.sm-switch-label');
            const body = panel.querySelector('[data-report-body]');
            const hour = Number(panel.querySelector('[data-rep-hour]').value);
            const weekdaySel = panel.querySelector('[data-rep-weekday]');
            const channel = optionText(panel.querySelector('[data-rep-channel]'));
            const on = toggle.checked;
            label.textContent = on ? label.dataset.on : label.dataset.off;
            body.classList.toggle('is-off', !on);
            body.inert = !on;

            const tab = tabs.find(t => t.dataset.repTab === kind);
            const state = !on ? 'off' : channel ? 'on' : 'warn';
            tab.dataset.state = state;
            const when = kind === 'daily' ? T('Chaque jour', 'Every day')
                : kind === 'weekly' ? optionText(weekdaySel).replace(/^./, c => c.toUpperCase())
                : T('Le 1er', 'The 1st');
            const hh = `${String(hour).padStart(2, '0')}:00`;
            tab.querySelector('[data-rep-sum]').textContent = state === 'off' ? T('Désactivé', 'Off')
                : [when, hh, channel || T('salon à choisir', 'channel to choose')].join(' · ');

            const next = panel.querySelector('[data-rep-next]');
            const due = on && channel ? nextSend(kind, hour, weekdaySel ? Number(weekdaySel.value) : 6) : null;
            if (due) {
                const { text, left } = fmtNext(due);
                next.innerHTML = `<span>${esc(next.dataset.label)}</span> <b>${esc(text)}</b> <small>${esc(T('dans {t}', 'in {t}', { t: left }))}</small>`;
            } else {
                next.innerHTML = on ? `<span class="sm-warn-text">${esc(T('Choisis un salon pour l’activer.', 'Choose a channel to turn it on.'))}</span>` : '';
            }
        };
        repPanels.forEach(syncReport);

        // A test sends the saved settings: after a change, saving comes first
        const onEdit = e => {
            const panel = e.target.closest('[data-report]');
            if (panel) syncReport(panel);
            reportsForm.querySelectorAll('[data-report-test]').forEach(b => { b.disabled = true; });
            reportsForm.querySelectorAll('[data-test-hint]').forEach(h => { h.hidden = false; });
        };
        reportsForm.addEventListener('change', onEdit);
        reportsForm.addEventListener('input', onEdit);
        setInterval(() => repPanels.forEach(syncReport), 60000);
    }
    // Private mode: the switch saves at once
    document.querySelectorAll('form[data-autosubmit]').forEach(f => f.addEventListener('change', () => f.submit()));

    // ---------------------------------------------------------------- automatic roles: events editor
    // An event is a rule of the bot: a trigger (voice hours, messages, level, joining, or several conditions) and its
    // role, or a progression of tiers (10 h -> @Regular, 50 h -> @Veteran) that keeps the highest one or stacks them.
    // The page holds the rules as data (state), draws them as sentences, and sends them back as JSON (rules_json).
    // Events and tiers move by drag and drop on their handle (or the arrow keys on it). The figure of each tier counts
    // the members who would have its role today, from their activity (no names), read like the bot.
    const rolesForm = document.getElementById('smRoles');
    if (rolesForm) {
        const data = JSON.parse(document.getElementById('smRoleData').textContent || '{}');
        const TX = JSON.parse(document.getElementById('smEvText').textContent || '{}');
        const list = rolesForm.querySelector('[data-rules]');
        const empty = rolesForm.querySelector('[data-rules-empty]');
        const addBtn = rolesForm.querySelector('[data-add-rule]');
        const counter = rolesForm.querySelector('[data-rule-count]');
        const dirtyNote = rolesForm.querySelector('[data-roles-dirty]');
        const toggle = rolesForm.querySelector('[data-roles-enabled]');
        const switchLabel = toggle.closest('.sm-switch').querySelector('.sm-switch-label');
        const maxRules = Number(rolesForm.dataset.maxRules) || 10;
        const maxTiers = Number(rolesForm.dataset.maxTiers) || 10;
        const maxTiersTotal = Number(rolesForm.dataset.maxTiersTotal) || 30;
        const maxConds = Number(rolesForm.dataset.maxConditions) || 3;
        const metrics = data.metrics || [];
        const grants = data.grants || {};
        const roleSelectTpl = document.getElementById('smRoleSelect').content.firstElementChild;
        const icons = {};
        document.getElementById('smEvIcons').content.querySelectorAll('[data-icon]').forEach(s => { icons[s.dataset.icon] = s.innerHTML; });
        const fmt = n => new Intl.NumberFormat(HG.locale).format(n);
        const fill = (s, vars) => String(s).replace(/\{(\w+)\}/g, (m, k) => (k in vars ? vars[k] : m));
        const DEFAULT_MIN = { voice: 10, messages: 500, level: 10 };
        const METRIC = Object.fromEntries(TX.metric); // lists in order: JSON objects come back sorted by key

        // ------------------------------------------------ state
        const clone = o => JSON.parse(JSON.stringify(o));
        let rules = clone(data.rules || []).map(r => ({
            keep_highest: r.keep_highest !== false,
            tiers: (r.tiers || []).map(t => ({ role_id: t.role_id || '', match: t.match === 'any' ? 'any' : 'all',
                conditions: (t.conditions || []).map(c => ({ metric: c.metric, scope: c.metric === 'level' ? 'total' : (c.scope || 'total'), min: Number(c.min) || 1 })) })),
        }));
        const totalTiers = () => rules.reduce((n, r) => n + r.tiers.length, 0);
        // Kind of an event, for its name, icon and color
        const kindOf = rule => {
            const conds = rule.tiers.flatMap(t => t.conditions);
            if (!conds.length) return 'join';
            const ms = new Set(conds.map(c => c.metric));
            return ms.size === 1 && rule.tiers.every(t => t.conditions.length <= 1) ? [...ms][0] : 'mixed';
        };

        // Index in a member's row: [voice hours, voice hours 30 d, messages, messages 30 d, level]
        const column = c => c.metric === 'level' ? 4 : (c.metric === 'voice' ? 0 : 2) + (c.scope === '30d' ? 1 : 0);
        const condMet = (c, row) => row[column(c)] >= c.min;
        const tierMet = (t, row) => t.conditions.length === 0 || (t.match === 'any' ? t.conditions.some(c => condMet(c, row)) : t.conditions.every(c => condMet(c, row)));

        let dirty = false;
        const markDirty = () => {
            dirty = true;
            dirtyNote.hidden = false;
            rolesForm.querySelector('[data-roles-actions]').classList.add('is-dirty');
        };

        // ------------------------------------------------ drawing
        const el = (tag, cls, html) => {
            const e = document.createElement(tag);
            if (cls) e.className = cls;
            if (html != null) e.innerHTML = html;
            return e;
        };
        const selectOf = (options, value, attrs) => {
            const s = el('select', 'top-select');
            Object.entries(attrs || {}).forEach(([k, v]) => s.setAttribute(k, v));
            options.forEach(([v, label]) => s.add(new Option(label, v, false, v === value)));
            return s;
        };
        const grip = label => {
            const b = el('button', 'sm-ev-grip', icons.grip);
            b.type = 'button';
            b.dataset.grip = '';
            b.setAttribute('aria-label', label);
            b.dataset.tip = TX.move;
            return b;
        };
        const iconBtn = (icon, label, data) => {
            const b = el('button', 'sm-icon-btn is-danger', icons[icon]);
            b.type = 'button';
            b.setAttribute('aria-label', label);
            b.dataset[data] = '';
            return b;
        };

        // The conditions of a tier as a sentence: "10 h in voice in total and 500 messages over 30 days"
        function drawConditions(box, tier, path, opts) {
            box.innerHTML = '';
            if (!tier.conditions.length) {
                box.append(el('span', 'sm-ev-join', esc(TX.join_when)));
            }
            tier.conditions.forEach((c, ci) => {
                if (ci) {
                    const m = el('button', 'sm-ev-match', esc(tier.match === 'any' ? TX.or : TX.and));
                    m.type = 'button';
                    m.dataset.match = path;
                    m.dataset.tip = TX.match_tip;
                    box.append(m);
                }
                const part = el('span', 'sm-ev-cond');
                part.dataset.cond = `${path}.${ci}`;
                const num = el('input', 'sm-ev-num');
                Object.assign(num, { type: 'number', min: 1, step: 1, value: c.min });
                num.dataset.condMin = '';
                num.setAttribute('aria-label', METRIC[c.metric]);
                const metric = selectOf(TX.metric, c.metric, { 'data-cond-metric': '', 'aria-label': TX.criterion });
                if (c.metric === 'level') part.append(metric, num);
                else part.append(num, metric, selectOf(TX.scope, c.scope, { 'data-cond-scope': '', 'aria-label': TX.period }));
                if (!opts || !opts.fixed) {
                    const x = iconBtn('close', TX.remove_cond, 'condDelete');
                    x.classList.add('sm-ev-x');
                    part.append(x);
                }
                box.append(part);
            });
            if ((!opts || !opts.fixed) && tier.conditions.length && tier.conditions.length < maxConds) {
                const add = el('button', 'sm-ev-addcond', `${icons.plus}<span>${esc(TX.add_cond)}</span>`);
                add.type = 'button';
                add.dataset.condAdd = '';
                box.append(add);
            }
        }

        function drawTier(rule, tier, ri, ti) {
            const li = el('li', 'sm-ev-step');
            li.dataset.tier = ti;
            if (rule.tiers.length > 1) li.append(grip(TX.move));
            const when = el('span', 'sm-ev-when');
            drawConditions(when, tier, `${ri}.${ti}`);
            const role = roleSelectTpl.cloneNode(true);
            role.value = tier.role_id || '';
            const roleWrap = el('span', 'sm-ev-role');
            roleWrap.append(role);
            const flags = el('span', 'sm-ev-flags');
            const count = el('span', 'sm-ev-count');
            count.dataset.tip = TX.count_tip;
            li.append(when, el('span', 'sm-ev-arrow', '→'), roleWrap, flags, count);
            if (rule.tiers.length > 1) {
                const x = iconBtn('close', TX.remove_tier, 'tierDelete');
                li.append(x);
            }
            return li;
        }

        function drawRule(rule, ri) {
            const kind = kindOf(rule);
            const li = el('li', 'sm-ev');
            li.dataset.rule = ri;
            li.dataset.kind = kind;
            const head = el('div', 'sm-ev-head');
            head.append(grip(TX.move), el('span', 'sm-ev-icon', icons[kind]));
            const title = el('div', 'sm-ev-title', `<b>${esc(TX.types[kind])}</b><small data-rule-sub></small>`);
            head.append(title);
            if (rule.tiers.length > 1) {
                const seg = el('div', 'sm-seg');
                seg.setAttribute('role', 'group');
                [['1', TX.mode_high, TX.mode_high_tip], ['0', TX.mode_stack, TX.mode_stack_tip]].forEach(([m, label, tipText]) => {
                    const on = (m === '1') === rule.keep_highest;
                    const b = el('button', on ? 'is-on' : '', esc(label));
                    b.type = 'button';
                    b.dataset.mode = m;
                    b.dataset.tip = tipText;
                    b.setAttribute('aria-pressed', String(on));
                    seg.append(b);
                });
                head.append(seg);
            }
            head.append(iconBtn('close', TX.delete_rule, 'ruleDelete'));
            const steps = el('ol', 'sm-ev-steps');
            rule.tiers.forEach((t, ti) => steps.append(drawTier(rule, t, ri, ti)));
            li.append(head, steps);
            if (kind !== 'join' && rule.tiers.length < maxTiers && totalTiers() < maxTiersTotal) {
                const more = el('button', 'sm-ev-more', `${icons.plus}<span>${esc(TX.next_tier)}</span>`);
                more.type = 'button';
                more.dataset.tierAdd = '';
                li.append(more);
            }
            return li;
        }

        function render(focus) {
            list.innerHTML = '';
            rules.forEach((r, ri) => list.append(drawRule(r, ri)));
            refresh();
            // New selects get their Arène button just after being added (select.js)
            if (focus) setTimeout(() => { const target = list.querySelector(focus); if (target) target.focus(); }, 0);
        }

        // Figures and remarks, without drawing again (typing keeps the focus)
        function refresh() {
            rules.forEach((rule, ri) => {
                const li = list.children[ri];
                if (!li) return;
                const counts = rule.tiers.map(() => 0);
                metrics.forEach(row => {
                    if (rule.keep_highest) {
                        for (let k = rule.tiers.length - 1; k >= 0; k--) if (tierMet(rule.tiers[k], row)) { counts[k]++; break; }
                    } else {
                        rule.tiers.forEach((t, k) => { if (tierMet(t, row)) counts[k]++; });
                    }
                });
                const sub = li.querySelector('[data-rule-sub]');
                sub.textContent = rule.tiers.length > 1 ? fill(TX.tiers, { n: rule.tiers.length }) : TX.one_tier;
                li.querySelectorAll(':scope > .sm-ev-steps > .sm-ev-step').forEach((step, ti) => {
                    const tier = rule.tiers[ti];
                    const role = step.querySelector('[data-tier-role]');
                    const option = role.options[role.selectedIndex];
                    const flags = [];
                    if (option && option.dataset.blocked) flags.push(['is-blocked', 'lock', TX.blocked]);
                    if (option && option.dataset.danger) flags.push(['is-danger', 'alert', tier.conditions.length ? TX.danger : TX.danger_open]);
                    // With "highest only", a tier easier than the one before never shows
                    const prev = rule.tiers[ti - 1];
                    if (rule.keep_highest && prev && prev.conditions.length === 1 && tier.conditions.length === 1) {
                        const a = prev.conditions[0], b = tier.conditions[0];
                        if (a.metric === b.metric && a.scope === b.scope && b.min <= a.min) flags.push(['is-danger', 'order', TX.order]);
                    }
                    step.querySelector('.sm-ev-flags').innerHTML = flags.map(([cls, icon, text]) =>
                        `<span class="sm-flag ${cls}" tabindex="0" role="note" data-tip="${esc(text)}" aria-label="${esc(text)}">${icons[icon]}</span>`).join('');
                    const given = grants[tier.role_id] || 0;
                    step.querySelector('.sm-ev-count').innerHTML = tier.role_id
                        ? `<b>${fmt(counts[ti])}</b> ${esc(TX.members)}${given ? `<small>${esc(fill(TX.given, { n: fmt(given) }))}</small>` : ''}`
                        : '';
                });
            });
            empty.hidden = rules.length > 0;
            list.hidden = rules.length === 0;
            addBtn.hidden = rules.length >= maxRules || totalTiers() >= maxTiersTotal;
            counter.textContent = `${rules.length} / ${maxRules}`;
            switchLabel.textContent = toggle.checked ? switchLabel.dataset.on : switchLabel.dataset.off;
            rolesForm.querySelectorAll('[data-roles-body]').forEach(b => { b.classList.toggle('is-off', !toggle.checked); b.inert = !toggle.checked; });
        }

        // ------------------------------------------------ editing
        const at = node => {
            const ruleLi = node.closest('.sm-ev');
            const stepLi = node.closest('.sm-ev-step');
            const ri = ruleLi ? Number(ruleLi.dataset.rule) : -1;
            const ti = stepLi ? Number(stepLi.dataset.tier) : -1;
            const condEl = node.closest('[data-cond]');
            const ci = condEl ? Number(condEl.dataset.cond.split('.')[2]) : -1;
            return { ri, ti, ci, rule: rules[ri], tier: rules[ri] && rules[ri].tiers[ti] };
        };

        list.addEventListener('input', e => {
            const t = e.target;
            if (!t.matches('[data-cond-min]')) return;
            const { tier, ci } = at(t);
            tier.conditions[ci].min = Math.max(0, Math.floor(Number(t.value) || 0));
            markDirty();
            refresh();
        });
        list.addEventListener('change', e => {
            const t = e.target;
            const { rule, tier, ci, ri, ti } = at(t);
            if (t.matches('[data-tier-role]')) {
                tier.role_id = t.value;
                markDirty();
                refresh();
            } else if (t.matches('[data-cond-metric]')) {
                const c = tier.conditions[ci];
                c.metric = t.value;
                c.min = DEFAULT_MIN[t.value];
                if (c.metric === 'level') c.scope = 'total';
                markDirty();
                render(`[data-rule="${ri}"] [data-tier="${ti}"] [data-cond="${ri}.${ti}.${ci}"] [data-cond-min]`);
            } else if (t.matches('[data-cond-scope]')) {
                tier.conditions[ci].scope = t.value;
                markDirty();
                refresh();
            }
            if (rule) li_kind(ri);
        });
        // The icon and the name follow the kind of the event
        const li_kind = ri => {
            const li = list.children[ri];
            const kind = kindOf(rules[ri]);
            if (li.dataset.kind === kind) return;
            li.dataset.kind = kind;
            li.querySelector('.sm-ev-icon').innerHTML = icons[kind];
            li.querySelector('.sm-ev-title b').textContent = TX.types[kind];
        };

        let undo = null;
        list.addEventListener('click', e => {
            const b = e.target.closest('button');
            if (!b || b.matches('[data-grip]')) return;
            const { ri, ti, ci, rule, tier } = at(b);
            if (b.closest('.sm-seg')) {
                rule.keep_highest = b.dataset.mode === '1';
            } else if (b.matches('[data-match]')) {
                tier.match = tier.match === 'any' ? 'all' : 'any';
            } else if (b.matches('[data-cond-delete]')) {
                tier.conditions.splice(ci, 1);
            } else if (b.matches('[data-cond-add]')) {
                const used = new Set(tier.conditions.map(c => c.metric));
                const metric = ['voice', 'messages', 'level'].find(m => !used.has(m)) || 'voice';
                tier.conditions.push({ metric, scope: 'total', min: DEFAULT_MIN[metric] });
            } else if (b.matches('[data-tier-delete]')) {
                rule.tiers.splice(ti, 1);
            } else if (b.matches('[data-tier-add]')) {
                // The next tier starts from the last one, a step higher: 10 h -> 20 h -> 40 h…
                const last = rule.tiers[rule.tiers.length - 1];
                rule.tiers.push({ role_id: '', match: last.match, conditions: last.conditions.map(c => ({ ...c, min: Math.max(1, c.min * 2) })) });
                markDirty();
                render(`[data-rule="${ri}"] [data-tier="${rule.tiers.length - 1}"] [data-tier-role] + .hg-select-btn`);
                return;
            } else if (b.matches('[data-rule-delete]')) {
                undo = { rule: rules.splice(ri, 1)[0], index: ri };
                showUndo();
            } else {
                return;
            }
            markDirty();
            render();
        });

        // A deleted event can be brought back for a few seconds
        const undoBar = el('div', 'sm-ev-undo');
        undoBar.hidden = true;
        undoBar.setAttribute('role', 'status');
        rolesForm.querySelector('.sm-ev-foot').before(undoBar);
        let undoTimer = 0;
        function showUndo() {
            undoBar.innerHTML = `<span>${esc(TX.deleted)}</span> <button type="button">${esc(TX.undo)}</button>`;
            undoBar.hidden = false;
            clearTimeout(undoTimer);
            undoTimer = setTimeout(() => { undoBar.hidden = true; undo = null; }, 8000);
            undoBar.querySelector('button').addEventListener('click', () => {
                if (!undo) return;
                rules.splice(Math.min(undo.index, rules.length), 0, undo.rule);
                undo = null;
                undoBar.hidden = true;
                render();
            });
        }

        // ------------------------------------------------ drag and drop (pointer: mouse, pen and touch)
        // The handle of an event moves the event; the handle of a tier moves the tier inside its event.
        function moveItem(arr, from, to) {
            const [x] = arr.splice(from, 1);
            arr.splice(to, 0, x);
        }
        let drag = null;
        list.addEventListener('pointerdown', e => {
            const g = e.target.closest('[data-grip]');
            if (!g || e.button > 0) return;
            const item = g.parentElement.classList.contains('sm-ev-head') ? g.closest('.sm-ev') : g.closest('.sm-ev-step');
            e.preventDefault();
            g.setPointerCapture(e.pointerId);
            drag = { g, item, box: item.parentElement, from: Array.from(item.parentElement.children).indexOf(item) };
            item.classList.add('is-dragging');
            rolesForm.classList.add('is-sorting');
        });
        list.addEventListener('pointermove', e => {
            if (!drag) return;
            const others = Array.from(drag.box.children).filter(c => c !== drag.item);
            const before = others.find(c => { const r = c.getBoundingClientRect(); return e.clientY < r.top + r.height / 2; });
            if (before) { if (drag.item.nextElementSibling !== before) drag.box.insertBefore(drag.item, before); }
            else if (drag.box.lastElementChild !== drag.item) drag.box.append(drag.item);
        });
        const endDrag = () => {
            if (!drag) return;
            const to = Array.from(drag.box.children).indexOf(drag.item);
            const { item, from } = drag;
            drag = null;
            item.classList.remove('is-dragging');
            rolesForm.classList.remove('is-sorting');
            if (to === from) return;
            if (item.classList.contains('sm-ev')) moveItem(rules, from, to);
            else moveItem(rules[Number(item.closest('.sm-ev').dataset.rule)].tiers, from, to);
            markDirty();
            render();
        };
        list.addEventListener('pointerup', endDrag);
        list.addEventListener('pointercancel', endDrag);
        // Keyboard: arrows on the handle
        list.addEventListener('keydown', e => {
            const g = e.target.closest('[data-grip]');
            if (!g || (e.key !== 'ArrowUp' && e.key !== 'ArrowDown')) return;
            e.preventDefault();
            const step = e.key === 'ArrowUp' ? -1 : 1;
            const { ri, ti, rule } = at(g);
            const isRule = g.parentElement.classList.contains('sm-ev-head');
            const arr = isRule ? rules : rule.tiers;
            const from = isRule ? ri : ti, to = from + step;
            if (to < 0 || to >= arr.length) return;
            moveItem(arr, from, to);
            markDirty();
            render(isRule ? `[data-rule="${to}"] > .sm-ev-head [data-grip]` : `[data-rule="${ri}"] [data-tier="${to}"] [data-grip]`);
        });

        // ------------------------------------------------ new event: type, then sentence
        const modal = document.getElementById('smEvModal');
        document.body.append(modal); // out of the page's boxes: a transformed parent would hold a fixed overlay
        const sentence = modal.querySelector('[data-modal-sentence]');
        const modalError = modal.querySelector('[data-modal-error]');
        const title = modal.querySelector('[data-modal-title]');
        let draft = null, lastFocus = null;
        const step = n => {
            modal.querySelectorAll('[data-modal-step]').forEach(s => { s.hidden = s.dataset.modalStep !== String(n); });
            title.textContent = n === 1 ? title.dataset.step1 : title.dataset.step2;
        };
        const openModal = () => {
            lastFocus = document.activeElement;
            step(1);
            modal.hidden = false;
            document.body.classList.add('sm-modal-open');
            modal.querySelector('.sm-ev-type').focus();
        };
        const closeModal = () => {
            modal.hidden = true;
            document.body.classList.remove('sm-modal-open');
            if (lastFocus) lastFocus.focus();
        };
        function drawDraft() {
            sentence.innerHTML = '';
            const tier = draft.tiers[0];
            const role = roleSelectTpl.cloneNode(true);
            role.value = tier.role_id;
            role.dataset.draftRole = '';
            // One line per part: the trigger, its conditions, then the role
            sentence.append(el('span', 'sm-ev-new-lead', esc(tier.conditions.length ? TX.new_when : TX.new_join)));
            if (tier.conditions.length) {
                const when = el('span', 'sm-ev-when');
                drawConditions(when, tier, 'draft.0', { fixed: draft.kind !== 'mixed' });
                sentence.append(when);
            }
            const give = el('span', 'sm-ev-give', `<span>${esc(TX.new_give.replace(/^[,、]\s*/, '').replace(/^./, c => c.toUpperCase()))}</span>`);
            give.append(role);
            sentence.append(give);
        }
        modal.addEventListener('click', e => {
            if (e.target === modal || e.target.closest('[data-modal-close]')) return closeModal();
            const type = e.target.closest('[data-type]');
            if (type) {
                const kind = type.dataset.type;
                const conds = kind === 'join' ? [] : kind === 'mixed'
                    ? [{ metric: 'voice', scope: 'total', min: 10 }, { metric: 'messages', scope: 'total', min: 500 }]
                    : [{ metric: kind, scope: 'total', min: DEFAULT_MIN[kind] }];
                draft = { kind, keep_highest: true, tiers: [{ role_id: '', match: 'all', conditions: conds }] };
                modalError.hidden = true;
                drawDraft();
                step(2);
                const first = sentence.querySelector('input, .hg-select-btn');
                if (first) first.focus();
                return;
            }
            if (e.target.closest('[data-modal-back]')) return step(1);
            const tier = draft && draft.tiers[0];
            const b = e.target.closest('button');
            if (b && tier && sentence.contains(b)) {
                const condEl = b.closest('[data-cond]');
                const ci = condEl ? Number(condEl.dataset.cond.split('.')[2]) : -1;
                if (b.matches('[data-match]')) tier.match = tier.match === 'any' ? 'all' : 'any';
                else if (b.matches('[data-cond-delete]')) { if (tier.conditions.length > 1) tier.conditions.splice(ci, 1); }
                else if (b.matches('[data-cond-add]')) {
                    const used = new Set(tier.conditions.map(c => c.metric));
                    const metric = ['voice', 'messages', 'level'].find(m => !used.has(m)) || 'voice';
                    tier.conditions.push({ metric, scope: 'total', min: DEFAULT_MIN[metric] });
                } else return;
                drawDraft();
                return;
            }
            if (e.target.closest('[data-modal-create]')) {
                if (!tier.role_id) { modalError.hidden = false; return; }
                rules.push({ keep_highest: true, tiers: draft.tiers });
                markDirty();
                closeModal();
                render();
                const li = list.lastElementChild;
                li.classList.add('is-new');
                li.scrollIntoView({ block: 'center', behavior: 'smooth' });
            }
        });
        sentence.addEventListener('input', e => {
            if (!e.target.matches('[data-cond-min]')) return;
            const ci = Number(e.target.closest('[data-cond]').dataset.cond.split('.')[2]);
            draft.tiers[0].conditions[ci].min = Math.max(0, Math.floor(Number(e.target.value) || 0));
        });
        sentence.addEventListener('change', e => {
            const t = e.target;
            const tier = draft.tiers[0];
            if (t.matches('[data-draft-role]')) { tier.role_id = t.value; modalError.hidden = true; return; }
            const condEl = t.closest('[data-cond]');
            if (!condEl) return;
            const c = tier.conditions[Number(condEl.dataset.cond.split('.')[2])];
            if (t.matches('[data-cond-scope]')) c.scope = t.value;
            if (t.matches('[data-cond-metric]')) {
                c.metric = t.value;
                c.min = DEFAULT_MIN[t.value];
                if (c.metric === 'level') c.scope = 'total';
                drawDraft();
            }
        });
        document.addEventListener('keydown', e => { if (e.key === 'Escape' && !modal.hidden && !document.querySelector('.hg-select-list')) closeModal(); });
        addBtn.addEventListener('click', openModal);

        // ------------------------------------------------ switches and saving
        toggle.addEventListener('change', () => { markDirty(); refresh(); });
        rolesForm.querySelector('input[name="remove_unmet"]').addEventListener('change', markDirty);
        rolesForm.addEventListener('submit', () => {
            dirty = false;
            rolesForm.querySelector('input[name="rules_json"]').value = JSON.stringify(rules.map(r => ({
                keep_highest: r.keep_highest,
                tiers: r.tiers.map(t => ({ role_id: t.role_id, match: t.match, conditions: t.conditions })),
            })));
        });
        window.addEventListener('beforeunload', e => { if (dirty) { e.preventDefault(); e.returnValue = ''; } });
        render();
    }

    // ---------------------------------------------------------------- choose a manager
    const form = document.getElementById('smAddManager');
    if (!form) return;
    const input = form.querySelector('input[type="search"]');
    const list = form.querySelector('.tl-suggest');
    const hidden = form.querySelector('input[name="user_id"]');
    let found = [], active = -1, timer = 0, call = null;

    function close() { list.hidden = true; list.innerHTML = ''; found = []; active = -1; }
    function render() {
        if (!found.length) {
            list.innerHTML = input.value.trim() ? `<li class="tl-suggest-empty">${esc(T('Aucun membre trouvé', 'No member found'))}</li>` : '';
            list.hidden = !input.value.trim();
            return;
        }
        list.innerHTML = found.map((m, i) => `<li role="option" data-index="${i}" class="${i === active ? 'is-active' : ''}" aria-selected="${i === active}">
            <img src="${esc(m.avatar || '/static/images/base_avatar_big.png')}" alt="" width="22" height="22" loading="lazy">
            <span>@${esc(m.name)}${m.nickname ? ` <small>${esc(m.nickname)}</small>` : ''}</span></li>`).join('');
        list.hidden = false;
    }
    function pick(m) {
        if (!m) return;
        hidden.value = m.id;
        input.value = `@${m.name}`;
        close();
        form.submit();
    }
    input.addEventListener('input', () => {
        clearTimeout(timer);
        const q = input.value.trim();
        if (!q) return close();
        timer = setTimeout(async () => {
            if (call) call.abort();
            call = new AbortController();
            try {
                const res = await fetch(`${input.dataset.membersUrl}?q=${encodeURIComponent(q)}`, { signal: call.signal, credentials: 'same-origin' });
                found = (await res.json()).members || [];
                active = found.length ? 0 : -1;
                render();
            } catch (e) { /* aborted */ }
        }, 180);
    });
    input.addEventListener('keydown', e => {
        if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && found.length) {
            e.preventDefault();
            active = (active + (e.key === 'ArrowDown' ? 1 : -1) + found.length) % found.length;
            render();
        } else if (e.key === 'Enter') {
            e.preventDefault();
            if (active >= 0) pick(found[active]);
        } else if (e.key === 'Escape') {
            close();
        }
    });
    list.addEventListener('mousedown', e => {
        const li = e.target.closest('[data-index]');
        if (li) { e.preventDefault(); pick(found[Number(li.dataset.index)]); }
    });
    input.addEventListener('blur', () => setTimeout(close, 120));
})();
