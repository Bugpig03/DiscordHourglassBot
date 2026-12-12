/* Live figures of a page, without reloading it (home, server page, member profile, Analyses).
   The page marks one element with data-live-url (the address of its figures, app/live.py) and
   data-live-sessions (voice sessions open when it was written), then its figures:
     - data-live="key"        a number read again every 30 seconds, sliding to its new value
     - data-live-hours="key"  voice seconds (data-secs) shown in hours with a decimal, growing every second with the
                              open sessions (one second of voice per session and per second); never going back: when
                              people left meanwhile, the figure waits for the real one to catch up. A figure that
                              grows with only some of the sessions names their key in data-live-sessions-key (and
                              their count at the start in data-live-sessions)
   The hover text of an hours figure that starts with the exact time ("1 564 h 47 min 12 s") follows it too.
   Nothing is read while the tab is hidden; it reads again as soon as it comes back. An "hg:live" event on the
   marked element carries each reading, for the figures a page writes itself. */
(function () {
    const HG = (window.HG = window.HG || {});
    const EVERY = 30000;
    const still = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
    const fmt = (v, d = 0) => Number(v || 0).toLocaleString(HG.locale || document.documentElement.lang || 'fr-FR',
        { minimumFractionDigits: d, maximumFractionDigits: d });

    // the exact voice time at the start of a hover text (app/formatting.py ConvertSecondsToTime)
    const EXACT = /^[\d\s.,'\u00a0\u202f]+ h \d+ min \d+ s/;
    const exact = s => `${fmt(Math.floor(s / 3600))} h ${Math.floor(s % 3600 / 60)} min ${Math.floor(s % 60)} s`;
    function retip(host, secs) {
        const tip = host.dataset.tip.replace(EXACT, exact(secs));
        if (tip === host.dataset.tip) return;
        host.dataset.tip = tip;
        // the hover text open on it right now (static/js/ui.js)
        const shown = document.querySelector('.hg-tooltip.visible');
        if (shown && host.matches(':hover, :focus-within')) shown.textContent = tip;
    }

    function slide(el, to) {
        const from = el.dataset.liveNow ? Number(el.dataset.liveNow) : NaN;
        el.dataset.liveNow = String(to);
        if (!isFinite(from) || from === to || still) { el.textContent = fmt(to); return; }
        const start = performance.now();
        const step = t => {
            const k = Math.min(1, (t - start) / 700);
            el.textContent = fmt(Math.round(from + (to - from) * (1 - Math.pow(1 - k, 3))));
            if (k < 1) requestAnimationFrame(step);
        };
        requestAnimationFrame(step);
    }

    HG.liveFigures = function (root) {
        if (!root || root.dataset.liveOn) return;
        root.dataset.liveOn = '1';
        let sessions = Number(root.dataset.liveSessions) || 0;
        let since = performance.now();
        const hours = [...document.querySelectorAll('[data-live-hours]')].map(el => {
            const secs = Number(el.dataset.secs) || 0;
            const own = el.dataset.liveSessionsKey;
            const host = el.closest('[data-tip]');
            return { el, key: el.dataset.liveHours, own, sessions: own ? Number(el.dataset.liveSessions) || 0 : null,
                     base: secs, shown: secs, text: '', tip: host && EXACT.test(host.dataset.tip) ? host : null };
        });
        // the numbers written by the page, as the starting point of their slide
        document.querySelectorAll('[data-live]').forEach(el => { el.dataset.liveNow = el.textContent.replace(/\D/g, ''); });

        const draw = () => {
            const elapsed = (performance.now() - since) / 1000;
            hours.forEach(h => {
                const grown = (h.own ? h.sessions : sessions) * elapsed;
                if (h.base + grown > h.shown) h.shown = h.base + grown;
                const text = fmt(h.shown / 3600, 1) + ' h';
                if (text !== h.text) { h.text = text; h.el.textContent = text; }
                if (h.tip) retip(h.tip, h.shown);
            });
        };
        const read = () => {
            if (document.hidden) return;
            fetch(root.dataset.liveUrl, { credentials: 'same-origin' }).then(r => (r.ok ? r.json() : null)).then(d => {
                if (!d) return;
                sessions = Number(d.in_voice_sessions) || 0;
                since = performance.now();
                hours.forEach(h => {
                    if (typeof d[h.key] === 'number') h.base = d[h.key];
                    if (h.own) h.sessions = Number(d[h.own]) || 0;
                });
                draw();
                document.querySelectorAll('[data-live]').forEach(el => {
                    const v = d[el.dataset.live];
                    if (typeof v === 'number') slide(el, v);
                });
                root.dispatchEvent(new CustomEvent('hg:live', { detail: d }));
            }).catch(() => {});
        };
        draw();
        if (root.dataset.liveReadNow) read(); // figures written from older data: brought up to date at once
        setInterval(() => { if (!document.hidden && (sessions || hours.some(h => h.sessions))) draw(); }, 1000);
        setInterval(read, EVERY);
        document.addEventListener('visibilitychange', read);
    };

    const start = () => document.querySelectorAll('[data-live-url]').forEach(HG.liveFigures);
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
    else start();
})();
