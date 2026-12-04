/* Light / dark theme (the choice is applied before drawing by an inline script in <head>): the menu of the
   header saves it, applies it at once, follows the device when "system" is chosen, and tells the charts. */
(function () {
    const root = document.documentElement;
    const media = window.matchMedia ? window.matchMedia('(prefers-color-scheme: light)') : null;
    const resolve = pick => (pick === 'light' || (pick === 'system' && media && media.matches) ? 'light' : 'dark');

    function apply(pick, save) {
        const before = root.dataset.theme;
        root.dataset.themePick = pick;
        root.dataset.theme = resolve(pick);
        if (save) { try { localStorage.setItem('hgTheme', pick); } catch (e) {} }
        document.querySelectorAll('[data-theme-pick]').forEach(b => {
            const on = b.dataset.themePick === pick;
            b.classList.toggle('active', on);
            b.setAttribute('aria-checked', String(on));
        });
        if (before !== root.dataset.theme) document.dispatchEvent(new CustomEvent('hg:theme', { detail: { theme: root.dataset.theme } }));
    }

    document.addEventListener('click', e => {
        const b = e.target.closest('[data-theme-pick]');
        if (!b) return;
        apply(b.dataset.themePick, true);
        // The menu of the header closes once a theme is picked
        const menu = b.closest('.nav-dropdown');
        if (menu) {
            menu.classList.remove('open');
            const toggle = menu.querySelector('.nav-dropdown-toggle');
            if (toggle) toggle.setAttribute('aria-expanded', 'false');
        }
    });
    if (media && media.addEventListener) media.addEventListener('change', () => { if (root.dataset.themePick === 'system') apply('system', false); });
    apply(root.dataset.themePick || 'dark', false);
})();
