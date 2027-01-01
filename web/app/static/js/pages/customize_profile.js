/* Profile customization page: tabs, banner picker, showcase slots, live preview ("me" or "a visitor") and the
   unsaved-changes hint. Nothing is saved until "Enregistrer". */
(function () {
    const form = document.getElementById('customizeForm');
    const preview = document.getElementById('profilePreview');
    if (!form || !preview) return;
    const $ = (sel, root) => (root || form).querySelector(sel);
    const $$ = (sel, root) => [...(root || form).querySelectorAll(sel)];

    // ---- Tabs ----
    const layout = form.closest('.cz-layout');
    const tabs = $$('.cz-tab');
    const panels = $$('.cz-panel');
    function showPanel(name) {
        tabs.forEach(t => {
            const on = t.dataset.panel === name;
            t.classList.toggle('active', on);
            t.setAttribute('aria-selected', on ? 'true' : 'false');
        });
        panels.forEach(p => p.classList.toggle('active', p.dataset.panel === name));
        layout.dataset.panel = name;
        try { sessionStorage.setItem('hgCustomizePanel', name); } catch (e) {}
    }
    form.classList.add('cz-js');
    tabs.forEach(t => t.addEventListener('click', () => showPanel(t.dataset.panel)));
    let initial = 'appearance';
    try {
        // The link "Edit my showcase" of the profile asks for its tab (#showcase); otherwise the last one used
        const saved = location.hash.slice(1) || sessionStorage.getItem('hgCustomizePanel');
        if (saved && panels.some(p => p.dataset.panel === saved)) initial = saved;
    } catch (e) {}
    showPanel(initial);

    const checked = name => $(`input[name="${name}"]:checked`);

    // ---- Colors ----
    function hexToRgb(hex) {
        const v = parseInt(hex.slice(1), 16);
        return [(v >> 16) & 255, (v >> 8) & 255, v & 255].join(', ');
    }
    function applyColor() {
        const input = checked('accent_color');
        if (!input) return;
        preview.style.setProperty('--accent', input.dataset.hex);
        preview.style.setProperty('--accent-rgb', hexToRgb(input.dataset.hex));
        preview.classList.toggle('accent-custom', input.value !== 'blurple');
    }
    function applyBackground() {
        const input = checked('background_color');
        const hex = input ? input.dataset.hex : '';
        preview.classList.toggle('has-backdrop', !!hex);
        if (hex) preview.style.setProperty('--backdrop-color', hex);
        else preview.style.removeProperty('--backdrop-color');
    }

    // ---- Banner: current picture, then the picker window ----
    const hero = preview.querySelector('.profile-hero');
    const heroBanner = preview.querySelector('.profile-banner');
    const heroBannerImg = heroBanner.querySelector('img');
    const currentImg = document.getElementById('bannerCurrentImg');
    const currentEmpty = document.getElementById('bannerCurrentEmpty');
    const removeBtn = document.getElementById('bannerRemove');
    const dialog = document.getElementById('bannerDialog');
    const gallery = document.getElementById('bannerGallery');

    function setSrc(img, src) {
        img.hidden = !src;
        if (src && img.getAttribute('src') !== src) {
            delete img.dataset.fallbackDone;
            img.style.display = '';
            img.src = src;
        }
    }
    function applyBanner() {
        const picture = checked('banner_image');
        const src = picture && picture.value ? picture.dataset.full : '';
        const label = picture ? picture.dataset.label : '';
        heroBanner.hidden = !src;
        hero.classList.toggle('has-banner', !!src);
        setSrc(heroBannerImg, src);
        setSrc(currentImg, src);
        currentEmpty.hidden = !!src;
        removeBtn.hidden = !src;
        document.getElementById('bannerName').textContent = label;
        document.getElementById('bannerPick').textContent = label;
    }

    let bannerBefore = null;
    document.getElementById('bannerOpen').addEventListener('click', () => {
        bannerBefore = checked('banner_image');
        dialog.showModal();
        const chosen = checked('banner_image');
        if (chosen) chosen.closest('label').scrollIntoView({ block: 'nearest' });
    });
    function cancelBanner() {
        if (bannerBefore) { bannerBefore.checked = true; applyBanner(); refreshDirty(); }
        bannerBefore = null;
        if (dialog.open) dialog.close();
    }
    $$('[data-dialog-cancel]', dialog).forEach(b => b.addEventListener('click', cancelBanner));
    dialog.addEventListener('cancel', e => { e.preventDefault(); cancelBanner(); });  // Escape
    dialog.addEventListener('click', e => { if (e.target === dialog) cancelBanner(); });  // click on the backdrop
    document.getElementById('bannerConfirm').addEventListener('click', () => { bannerBefore = null; dialog.close(); });
    removeBtn.addEventListener('click', () => {
        $('input[name="banner_image"][value=""]').checked = true;
        applyBanner();
        refreshDirty();
    });
    // Theme filters of the gallery
    const themeButtons = $$('.cz-theme', dialog);
    themeButtons.forEach(btn => btn.addEventListener('click', () => {
        themeButtons.forEach(b => {
            const on = b === btn;
            b.classList.toggle('is-active', on);
            b.setAttribute('aria-pressed', on ? 'true' : 'false');
        });
        $$('.cz-gallery-item', gallery).forEach(item => {
            item.hidden = !!btn.dataset.theme && item.dataset.theme !== btn.dataset.theme && !item.classList.contains('cz-gallery-none');
        });
        gallery.scrollTop = 0;
    }));

    // ---- Favorite server ----
    const favorite = document.getElementById('previewFavorite');
    function applyFavorite() {
        const input = checked('favorite_server_id');
        const on = !!(input && input.value);
        favorite.closest('[data-preview]').hidden = !on;
        if (on) {
            favorite.querySelector('img').src = input.dataset.avatar;
            favorite.querySelector('.profile-vitrine-server-name').textContent = input.dataset.name;
            favorite.querySelector('.profile-vitrine-server-meta').textContent = input.dataset.meta;
        }
    }

    // ---- Showcase slots (badges, records) ----
    // A click on a slot opens the list, a click in the list fills that slot and closes it. Slots can also be dragged
    // onto each other, and things of the list onto a slot. Something already shown elsewhere trades places.
    // Nothing chosen = automatic: the best ones, as on the profile.
    function draggable(box, el, onDrop) {
        let start = null, ghost = null, over = null, timer = 0;
        const at = e => {
            const hit = document.elementFromPoint(e.clientX, e.clientY);
            const slot = hit && hit.closest('.cz-slot');
            return slot && box.contains(slot) && slot !== el ? slot : null;
        };
        const follow = e => { ghost.style.translate = (e.clientX - start.dx) + 'px ' + (e.clientY - start.dy) + 'px'; };
        function lift(e) {
            const r = el.getBoundingClientRect();
            start.dx = start.x - r.left;
            start.dy = start.y - r.top;
            ghost = el.cloneNode(true);
            ghost.classList.add('cz-ghost');
            ghost.style.width = r.width + 'px';
            ghost.style.height = r.height + 'px';
            document.body.appendChild(ghost);
            el.classList.add('is-dragged');
            box.classList.add('is-dragging');
            follow(e);
        }
        function end() {
            clearTimeout(timer);
            document.removeEventListener('pointermove', move);
            document.removeEventListener('pointerup', up);
            document.removeEventListener('pointercancel', end);
            if (ghost) ghost.remove();
            if (over) over.classList.remove('is-over');
            el.classList.remove('is-dragged');
            box.classList.remove('is-dragging');
            start = ghost = over = null;
        }
        function move(e) {
            if (e.pointerId !== start.id) return;
            if (!ghost) {
                if (Math.hypot(e.clientX - start.x, e.clientY - start.y) < 7) return;
                if (e.pointerType === 'touch') { end(); return; }  // moved before the long press: the page scrolls
                lift(e);
            }
            follow(e);
            const slot = at(e);
            if (slot === over) return;
            if (over) over.classList.remove('is-over');
            if (slot) slot.classList.add('is-over');
            over = slot;
        }
        function up(e) {
            if (e.pointerId !== start.id) return;
            const dragged = !!ghost, target = over;
            end();
            if (!dragged) return;
            // The click that follows a drag is not a choice
            const stop = c => { c.stopPropagation(); c.preventDefault(); };
            document.addEventListener('click', stop, { capture: true, once: true });
            setTimeout(() => document.removeEventListener('click', stop, true), 0);
            if (target) onDrop([...target.parentNode.children].indexOf(target));
        }
        el.addEventListener('pointerdown', e => {
            if (e.button || start) return;
            start = { id: e.pointerId, x: e.clientX, y: e.clientY };
            if (e.pointerType === 'touch') timer = setTimeout(() => lift({ clientX: start.x, clientY: start.y }), 280);
            document.addEventListener('pointermove', move);
            document.addEventListener('pointerup', up);
            document.addEventListener('pointercancel', end);
        });
        el.addEventListener('touchmove', e => { if (ghost) e.preventDefault(); }, { passive: false });
        el.addEventListener('contextmenu', e => { if (ghost) e.preventDefault(); });
    }
    function slotPicker(box, previewGrid) {
        if (!box) return null;
        const max = parseInt(box.dataset.max, 10);
        const slots = box.querySelector('[data-slots]');
        const inputs = box.querySelector('[data-inputs]');
        const auto = box.querySelector('[data-auto]');
        const picker = box.querySelector('[data-picker]');
        const options = $$('.cz-option', box);
        const byId = new Map(options.map(o => [o.dataset.id, o]));
        const autoOrder = box.dataset.order.split(',').filter(id => byId.has(id));
        const initialChoice = $$('input', inputs).map(i => i.value);
        let chosen = initialChoice.slice();
        let active = -1;  // the slot being changed (-1: the list is closed)

        const item = id => byId.get(id).querySelector('template[data-item]').content.cloneNode(true);
        const shown = () => chosen.concat(autoOrder.filter(id => !chosen.includes(id))).slice(0, max);

        function render() {
            const show = shown();
            slots.replaceChildren(...show.map((id, i) => {
                const slot = document.createElement('button');
                slot.type = 'button';
                slot.className = 'cz-slot' + (i === active ? ' is-active' : '');
                slot.setAttribute('aria-expanded', i === active ? 'true' : 'false');
                slot.setAttribute('aria-label', box.dataset.slot.replace('{n}', i + 1) + ' : ' + byId.get(id).dataset.name);
                slot.append(item(id), Object.assign(document.createElement('span'), { className: 'cz-slot-num', textContent: i + 1 }));
                slot.addEventListener('click', () => open(active === i ? -1 : i, i));
                draggable(box, slot, to => { if (active >= 0) active = to; put(id, to); });
                return slot;
            }));
            options.forEach(o => {
                const place = show.indexOf(o.dataset.id);
                o.setAttribute('aria-pressed', place >= 0 ? 'true' : 'false');
                o.querySelector('[data-place]').textContent = place >= 0 ? place + 1 : '';
            });
            picker.hidden = active < 0;
            auto.setAttribute('aria-pressed', chosen.length ? 'false' : 'true');
            inputs.replaceChildren(...chosen.map(id => Object.assign(document.createElement('input'), { type: 'hidden', name: box.dataset.name, value: id })));
            previewGrid.replaceChildren(...show.map(item));
        }
        function open(i, focus) {
            active = i;
            render();
            slots.children[focus].focus({ preventScroll: true });
        }
        function put(id, to) {
            const list = shown();
            const at = list.indexOf(id);
            if (at !== to) {
                if (at >= 0) [list[at], list[to]] = [list[to], list[at]];
                else list[to] = id;
                chosen = list;
            }
            render();
            refreshDirty();
        }
        options.forEach(o => {
            o.addEventListener('click', () => {
                const to = active;
                active = -1;
                put(o.dataset.id, to);
                slots.children[to].focus({ preventScroll: true });
            });
            draggable(box, o, to => { active = to; put(o.dataset.id, to); });
        });
        box.addEventListener('keydown', e => { if (e.key === 'Escape' && active >= 0) open(-1, active); });
        auto.addEventListener('click', () => { chosen = []; active = -1; render(); refreshDirty(); });
        render();
        return { reset() { chosen = initialChoice.slice(); active = -1; render(); } };
    }
    const badgeSlots = slotPicker(document.getElementById('badgePicker'), document.getElementById('previewShowcase'));
    const recordSlots = slotPicker(document.getElementById('recordPicker'), document.getElementById('previewRecords'));

    // ---- Visibility: "me" sees every block (hidden ones tagged), "a visitor" sees what visitors see ----
    let asVisitor = false;
    const viewButtons = [...document.querySelectorAll('[data-viewas]')];
    viewButtons.forEach(btn => btn.addEventListener('click', () => {
        asVisitor = btn.dataset.viewas === 'visitor';
        viewButtons.forEach(b => {
            b.classList.toggle('is-active', b === btn);
            b.setAttribute('aria-pressed', b === btn ? 'true' : 'false');
        });
        applyVisibility();
    }));
    const privateBox = document.getElementById('layoutPrivate');
    const others = document.getElementById('layoutOthers');
    const vitrine = document.getElementById('previewVitrine');
    function applyVisibility() {
        const priv = privateBox.checked;
        others.classList.toggle('is-disabled', priv);
        ['badges', 'records'].forEach(part => {
            const key = part === 'badges' ? 'showcase' : 'records';
            const box = $(`input[name="layout_visible"][value="${key}"]`);
            const visible = !priv && (!box || box.checked);
            const el = vitrine.querySelector(`[data-preview="${part}"]`);
            const empty = !el.querySelector('.profile-showcase, .profile-records-grid').children.length;
            el.hidden = empty || (asVisitor && !visible);
            const tag = el.querySelector('.layout-hidden-tag');
            if (tag) tag.hidden = visible;
        });
        vitrine.hidden = $$('[data-preview]', vitrine).every(el => el.hidden);
        document.getElementById('previewPrivate').hidden = !(asVisitor && priv);
    }

    // ---- Unsaved changes ----
    const dirtyHint = document.getElementById('dirtyHint');
    const savedHint = document.getElementById('savedHint');
    const saveButton = document.getElementById('saveButton');
    const cancel = document.getElementById('cancelChanges');
    const snapshot = () => new URLSearchParams(new FormData(form)).toString();
    const initialState = snapshot();
    function refreshDirty() {
        dirtyHint.hidden = snapshot() === initialState;
        cancel.hidden = dirtyHint.hidden;
        savedHint.hidden = !dirtyHint.hidden;
        saveButton.disabled = dirtyHint.hidden;
        applyVisibility();
    }
    let submitting = false;
    form.addEventListener('submit', () => { submitting = true; });
    window.addEventListener('beforeunload', e => {
        if (!submitting && !dirtyHint.hidden) { e.preventDefault(); e.returnValue = ''; }
    });

    // "Current choice" pill next to the colors
    function refreshCurrent() {
        [['accent_color', 'accent_color'], ['background_color', 'background_color']].forEach(([key, name]) => {
            const pill = $(`[data-current="${key}"]`);
            const input = checked(name);
            if (pill && input) pill.textContent = input.dataset.label;
        });
    }

    form.addEventListener('change', e => {
        const name = e.target.name;
        if (name === 'accent_color') applyColor();
        else if (name === 'banner_image') applyBanner();
        else if (name === 'background_color') applyBackground();
        else if (name === 'favorite_server_id') applyFavorite();
        refreshCurrent();
        refreshDirty();
    });

    function applyAll() {
        applyColor();
        applyBanner();
        applyBackground();
        applyFavorite();
        refreshCurrent();
        applyVisibility();
    }

    // "Cancel": back to the saved choices (form.reset restores the inputs the page was rendered with)
    cancel.addEventListener('click', () => {
        form.reset();
        if (badgeSlots) badgeSlots.reset();
        if (recordSlots) recordSlots.reset();
        applyAll();
        refreshDirty();
    });

    applyAll();
    refreshDirty();
})();
