/* Hourglass Wrapped (wrapped.html): the countdown before the opening, then the story (js/story.js), which leads to the
   recap. The story opens by itself on the first visit of the page (not when coming back to #recap); "Replay" opens it
   again. */
(function () {
    // ---------------------------------------------------------------- countdown
    const count = document.querySelector('.wr-count');
    if (count) {
        const opens = new Date(count.dataset.opens).getTime();
        const cells = {};
        count.querySelectorAll('[data-cd]').forEach(b => { cells[b.dataset.cd] = b; });
        const tick = () => {
            let left = Math.max(0, opens - Date.now());
            if (left === 0) { location.reload(); return; }
            const d = Math.floor(left / 86400000); left -= d * 86400000;
            const h = Math.floor(left / 3600000); left -= h * 3600000;
            const m = Math.floor(left / 60000); left -= m * 60000;
            const s = Math.floor(left / 1000);
            cells.d.textContent = d;
            cells.h.textContent = String(h).padStart(2, '0');
            cells.m.textContent = String(m).padStart(2, '0');
            cells.s.textContent = String(s).padStart(2, '0');
        };
        tick();
        setInterval(tick, 1000);
    }

    // ---------------------------------------------------------------- recap: copy the link
    document.querySelectorAll('[data-wr-copy]').forEach(btn => btn.addEventListener('click', async () => {
        const url = btn.dataset.url;
        if (navigator.share && matchMedia('(pointer: coarse)').matches) {
            try { await navigator.share({ title: document.title, url }); return; } catch (e) { /* cancelled */ }
        }
        try { await navigator.clipboard.writeText(url); } catch (e) { window.prompt('', url); return; }
        const label = btn.querySelector('span');
        const before = label.textContent;
        label.textContent = btn.dataset.done;
        setTimeout(() => { label.textContent = before; }, 1800);
    }));

    // ---------------------------------------------------------------- story (js/story.js)
    const node = document.getElementById('wrStory');
    if (!node) return;
    HG.storyDates(document);
    const story = HG.story(node, {
        onClose() {
            if (location.hash !== '#recap') history.replaceState(null, '', '#recap');
            document.getElementById('recap').scrollIntoView({ block: 'start' });
        },
    });
    document.querySelectorAll('[data-wr-replay]').forEach(b => b.addEventListener('click', story.open));

    if (location.hash !== '#recap') story.open();
})();
