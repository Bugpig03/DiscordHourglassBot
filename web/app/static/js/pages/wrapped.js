/* Hourglass Wrapped (wrapped.html): the countdown before the opening, then the story: slides one at a time with
   progress bars, a tap on the right (or →, space) goes on, on the left (←) goes back, holding pauses, Esc or the ✕
   goes to the recap. Numbers count up and bars grow when their slide shows. The story opens by itself on the first
   visit of the page (not when coming back to #recap); "Replay" opens it again. */
(function () {
    const T = (fr, en, vars) => HG.tr(fr, en, vars);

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

    // ---------------------------------------------------------------- story
    const story = document.getElementById('wrStory');
    if (!story) return;
    const slides = Array.from(story.querySelectorAll('.wr-slide'));
    const bars = story.querySelector('.wr-bars');
    bars.innerHTML = slides.map(() => '<i></i>').join('');
    const barEls = Array.from(bars.children);
    const DURATION = 6500;
    const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
    let index = 0, elapsed = 0, last = 0, frame = 0, paused = false, holding = false;

    const fmt = (v, dec) => new Intl.NumberFormat(HG.locale || undefined, { minimumFractionDigits: dec, maximumFractionDigits: dec }).format(v).replace(/ /g, ' ');
    function countUp(el) {
        const target = Number(el.dataset.count) || 0;
        const dec = Number(el.dataset.dec) || 0;
        if (calm) { el.textContent = fmt(target, dec); return; }
        const t0 = performance.now(), dur = 1300;
        const step = now => {
            const p = Math.min(1, (now - t0) / dur);
            const eased = 1 - Math.pow(1 - p, 3);
            el.textContent = fmt(target * eased, p < 1 ? (dec || 0) : dec);
            if (p < 1 && el.isConnected) requestAnimationFrame(step);
        };
        requestAnimationFrame(step);
    }

    function enter(slide) {
        slide.querySelectorAll('[data-count]').forEach(el => { el.textContent = fmt(0, Number(el.dataset.dec) || 0); setTimeout(() => countUp(el), 250); });
        slide.querySelectorAll('[data-bar]').forEach((el, i) => {
            el.style.height = '0';
            setTimeout(() => { el.style.height = `${Math.max(3, Number(el.dataset.bar) * 100)}%`; }, 400 + i * 50);
        });
        const ring = slide.querySelector('[data-ring]');
        if (ring) {
            const ratio = Number(getComputedStyle(ring).getPropertyValue('--ratio')) || 0;
            const t0 = performance.now();
            const grow = now => {
                const p = calm ? 1 : Math.min(1, (now - t0) / 1400);
                ring.style.setProperty('--p', String(ratio * (1 - Math.pow(1 - p, 3))));
                if (p < 1) requestAnimationFrame(grow);
            };
            requestAnimationFrame(grow);
        }
    }

    function show(i) {
        index = Math.max(0, Math.min(slides.length - 1, i));
        elapsed = 0;
        slides.forEach((s, k) => s.classList.toggle('is-active', k === index));
        barEls.forEach((b, k) => b.style.setProperty('--p', k < index ? '100%' : '0%'));
        enter(slides[index]);
    }

    function loop(now) {
        frame = requestAnimationFrame(loop);
        const dt = last ? now - last : 0;
        last = now;
        if (paused || holding || document.hidden) return;
        elapsed += dt;
        barEls[index].style.setProperty('--p', `${Math.min(100, elapsed / DURATION * 100)}%`);
        if (elapsed >= DURATION) {
            if (index < slides.length - 1) show(index + 1);
            else { elapsed = DURATION; paused = true; story.classList.add('is-paused'); }
        }
    }

    function open() {
        story.hidden = false;
        document.documentElement.classList.add('wr-open');
        paused = false;
        story.classList.remove('is-paused');
        last = 0;
        show(0);
        cancelAnimationFrame(frame);
        frame = requestAnimationFrame(loop);
        story.querySelector('[data-wr-next]').focus({ preventScroll: true });
    }
    function close() {
        story.hidden = true;
        document.documentElement.classList.remove('wr-open');
        cancelAnimationFrame(frame);
        if (location.hash !== '#recap') history.replaceState(null, '', '#recap');
        document.getElementById('recap').scrollIntoView({ block: 'start' });
    }
    const next = () => (index < slides.length - 1 ? show(index + 1) : close());
    const prev = () => show(index - 1);

    story.querySelector('[data-wr-next]').addEventListener('click', next);
    story.querySelector('[data-wr-prev]').addEventListener('click', prev);
    story.querySelectorAll('[data-wr-close]').forEach(b => b.addEventListener('click', e => { e.stopPropagation(); close(); }));
    story.querySelector('[data-wr-pause]').addEventListener('click', e => {
        e.stopPropagation();
        paused = !paused;
        story.classList.toggle('is-paused', paused);
        e.currentTarget.setAttribute('aria-label', paused ? T('Reprendre', 'Resume') : T('Pause', 'Pause'));
    });
    // Holding a finger or the mouse pauses, like the stories
    // (a long press only pauses: the click that ends it does not change the slide)
    let downAt = 0;
    story.addEventListener('pointerdown', e => { if (e.target.closest('.wr-nav')) { holding = true; downAt = Date.now(); } });
    story.addEventListener('pointerup', () => { holding = false; });
    story.addEventListener('pointercancel', () => { holding = false; downAt = 0; });
    story.addEventListener('click', e => {
        const long = downAt && Date.now() - downAt > 450;
        downAt = 0;
        if (long && e.target.closest('.wr-nav')) e.stopImmediatePropagation();
    }, true);
    // Swipe down closes on a phone
    let startY = null;
    story.addEventListener('touchstart', e => { startY = e.touches[0].clientY; }, { passive: true });
    story.addEventListener('touchend', e => { if (startY !== null && e.changedTouches[0].clientY - startY > 110) close(); startY = null; });
    document.addEventListener('keydown', e => {
        if (story.hidden) return;
        if (e.key === 'ArrowRight' || e.key === ' ') { e.preventDefault(); next(); }
        else if (e.key === 'ArrowLeft') { e.preventDefault(); prev(); }
        else if (e.key === 'Escape') close();
    });
    document.querySelectorAll('[data-wr-replay]').forEach(b => b.addEventListener('click', open));

    if (location.hash !== '#recap') open();
})();
