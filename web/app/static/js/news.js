/* News dialog of every page (partials/news_dialog.html), the only place where the news are read: opened in front of
   the page by the header icon and the home page strip ([data-hn-open] = the tab to show, [data-hn-article] = an
   article to show in full) and by the links /news and /news/<slug> (the home page with ?news=...). An article opens
   in place of the list, with a way back. Esc, ✕ or a click on the dimmed page close it. A dot on the openers until
   the visitor has seen the newest article and version. */
(function () {
    const dialog = document.getElementById('hnDialog');
    if (!dialog || typeof dialog.showModal !== 'function') return;
    const dots = document.querySelectorAll('.hn-dot');
    const key = dialog.dataset.key;
    const KEY = 'hg-news-seen';
    let seen = null;
    try { seen = localStorage.getItem(KEY); } catch (e) { /* private mode */ }
    if (key && seen !== key) dots.forEach(d => { d.hidden = false; });

    const list = dialog.querySelector('.hn-list');
    const reads = dialog.querySelectorAll('.hn-read');
    const pane = dialog.querySelector('[data-hn-pane="articles"]');
    const counted = new Set();

    // the list of the news, or one article in full
    const read = slug => {
        let shown = null;
        reads.forEach(r => { const on = r.dataset.hnSlug === slug; r.hidden = !on; if (on) shown = r; });
        if (list) list.hidden = !!shown;
        pane.scrollTop = 0;
        if (shown && !counted.has(slug)) {
            counted.add(slug);
            fetch(`/news/${encodeURIComponent(slug)}/view`, { method: 'POST', credentials: 'same-origin', keepalive: true }).catch(() => {});
        }
        return shown;
    };
    const showTab = name => {
        dialog.querySelectorAll('[data-hn-tab]').forEach(t => { const on = t.dataset.hnTab === name; t.classList.toggle('is-active', on); t.setAttribute('aria-selected', String(on)); });
        dialog.querySelectorAll('[data-hn-pane]').forEach(p => { p.hidden = p.dataset.hnPane !== name; p.scrollTop = 0; });
        read(null);
    };
    let opener = null;
    let downOnBackdrop = false;
    const lock = on => document.documentElement.classList.toggle('hn-locked', on); // the page behind does not scroll

    const open = (tab, slug, from) => {
        opener = from || null;
        showTab(tab);
        const article = slug ? read(slug) : null;
        lock(true);
        dialog.showModal();
        // the focus goes to the open tab, or to "Back" when an article is shown; keyboard and wheel stay in the dialog
        (article ? article.querySelector('.hn-back') : dialog.querySelector('[data-hn-tab].is-active')).focus({ preventScroll: true });
        dots.forEach(d => { d.hidden = true; });
        try { localStorage.setItem(KEY, key); } catch (e) { /* private mode */ }
    };

    document.querySelectorAll('[data-hn-open]').forEach(btn => btn.addEventListener('click', () => {
        // the folded phone menu closes first, so it does not stay open behind the dialog
        const menu = document.getElementById('appNavMenu');
        const toggle = document.getElementById('mobileNavToggle');
        if (menu && toggle && toggle.classList.contains('open') && menu.contains(btn)) toggle.click();
        open(btn.dataset.hnOpen, btn.dataset.hnArticle, btn);
    }));
    // from the keyboard (a click with no mouse: detail 0), the focus follows: "Back" in the article, the article in the list
    dialog.querySelectorAll('[data-hn-read]').forEach(btn => btn.addEventListener('click', e => {
        const article = read(btn.dataset.hnRead);
        if (article && e.detail === 0) article.querySelector('.hn-back').focus({ preventScroll: true });
    }));
    dialog.querySelectorAll('.hn-back').forEach(btn => btn.addEventListener('click', e => {
        const slug = btn.closest('.hn-read').dataset.hnSlug;
        read(null);
        const item = dialog.querySelector(`[data-hn-read="${CSS.escape(slug)}"]`);
        if (!item) return;
        item.scrollIntoView({ block: 'nearest' });
        if (e.detail === 0) item.focus({ preventScroll: true });
    }));
    dialog.addEventListener('close', () => {
        lock(false);
        if (opener && opener.offsetParent !== null) opener.focus({ preventScroll: true });
    });
    dialog.querySelectorAll('[data-hn-tab]').forEach(tab => tab.addEventListener('click', () => showTab(tab.dataset.hnTab)));
    dialog.querySelector('.hn-close').addEventListener('click', () => dialog.close());
    // Closed by a click on the dimmed page only when the press and the release both happen there (a selection
    // dragged out of the dialog does not close it), and that click never reaches the page behind
    dialog.addEventListener('pointerdown', e => { downOnBackdrop = e.target === dialog; });
    dialog.addEventListener('click', e => {
        if (e.target !== dialog) return;
        e.preventDefault();
        e.stopPropagation();
        if (downOnBackdrop) dialog.close();
        downOnBackdrop = false;
    });

    // /news and /news/<slug> lead here with ?news=<slug or nothing>: the dialog opens, then the address is cleaned
    const params = new URLSearchParams(location.search);
    if (params.has('news')) {
        const slug = params.get('news');
        params.delete('news');
        history.replaceState(history.state, '', location.pathname + (params.toString() ? '?' + params : '') + location.hash);
        open('articles', slug || null, null);
    }
})();
