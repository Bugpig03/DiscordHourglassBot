/* Stories: full-screen slides shown one at a time (the Wrapped, and the recap and results of the Christmas event).
   Progress bars at the top; a tap on the right (or →, space) goes on, on the left (←) goes back, holding pauses, Esc,
   the ✕ or a swipe down closes. Markup and look: .wr-story in wrapped.css. In a slide:
   data-seconds  on the slide: how long it stays (6.5 s)
   data-count    number that counts up (data-dec: decimals)      data-flakes   the same, shortened (1,2 Md)
   data-bar      column that grows (0 to 1)                      data-ring     ring that fills up to --ratio
   data-credits  list too long for the slide: it scrolls by itself
   data-when     date of the server (ISO), written in the member's language and time zone (data-when="day": no hour) */
(function () {
    const T = (fr, en, vars) => HG.tr(fr, en, vars);

    // Big numbers: in French, « k, M, Md (milliard), billions » (the browser's « Bn » means a thousand milliards,
    // which few people know); other languages keep their usual short forms
    // After the milliard: billion (10^12), billiard (10^15), trillion (10^18), written in full (no common short form)
    const FR_UNITS = [[1e18, ' trillion', ' trillions'], [1e15, ' billiard', ' billiards'], [1e12, ' billion', ' billions'],
        [1e9, ' Md'], [1e6, ' M'], [1e3, ' k']];
    const french = String(HG.locale || document.documentElement.lang || '').toLowerCase().startsWith('fr');
    const whole = new Intl.NumberFormat(HG.locale, { maximumFractionDigits: 0 });
    const fine = new Intl.NumberFormat(HG.locale, { maximumFractionDigits: 2 });
    const compact = new Intl.NumberFormat(HG.locale, { notation: 'compact', maximumFractionDigits: 2 });
    HG.shortNumber = function (n) {
        if (!french) return compact.format(n);
        for (const [unit, one, many] of FR_UNITS) {
            if (n >= unit) { const v = n / unit; return fine.format(v) + (many && v >= 2 ? many : one); }
        }
        return whole.format(Math.floor(n));
    };

    // The same in pieces, to count up in the unit of the final figure: { value, dec, unit }
    function shortParts(n) {
        const digits = v => (String(Math.round(v * 100) / 100).split('.')[1] || '').length;
        if (n < 1e3) return { value: Math.floor(n), dec: 0, unit: '' };
        if (french) {
            const [size] = FR_UNITS.find(([unit]) => n >= unit);
            const text = HG.shortNumber(n);
            return { value: n / size, dec: digits(n / size), unit: text.slice(text.search(/[a-z]/i) - 1) };
        }
        const parts = compact.formatToParts(n), pick = type => parts.filter(p => p.type === type).map(p => p.value).join('');
        const last = parts.reduce((found, p, i) => (['integer', 'group', 'decimal', 'fraction'].includes(p.type) ? i : found), 0);
        const latin = text => text.replace(/[^0-9]/g, '');
        return { value: Number(`${latin(pick('integer'))}.${latin(pick('fraction')) || 0}`), dec: pick('fraction').length,
            unit: parts.slice(last + 1).map(p => p.value).join('') };
    }

    const DURATION = 6500;
    const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
    const fmt = (v, dec) => new Intl.NumberFormat(HG.locale || undefined, { minimumFractionDigits: dec, maximumFractionDigits: dec }).format(v).replace(/\u202f/g, '\u00a0');
    const flakes = v => (v >= 1e3 ? HG.shortNumber(v) : whole.format(Math.floor(v)));

    // An hour alone reads well in these languages only (« 7 h », "7 AM"); the others write 7:00
    const HOUR = /^(fr|en|de|ja|ko)/.test(String(HG.locale || document.documentElement.lang || '').toLowerCase()) ? {} : { minute: '2-digit' };

    HG.storyDates = function (node) {
        node.querySelectorAll('time[data-when]').forEach(t => {
            const options = t.dataset.when === 'day' ? { day: 'numeric', month: 'long' } : { day: 'numeric', month: 'long', hour: 'numeric', ...HOUR };
            t.textContent = new Intl.DateTimeFormat(HG.locale || undefined, options).format(new Date(t.dateTime));
        });
        node.querySelectorAll('[data-flakes]').forEach(n => { 
            n.textContent = flakes(Number(n.dataset.flakes) || 0);
            // Languages without a short word above 10^12 write long figures ("601.689,87 Bio.")
            n.closest('.wr-big')?.classList.toggle('is-long', !/[a-zà-ÿ]{6}/i.test(n.textContent) && n.textContent.length > 10);
        });
    };

    HG.story = function (story, options = {}) {
        const slides = Array.from(story.querySelectorAll('.wr-slide'));
        const bars = story.querySelector('.wr-bars');
        bars.innerHTML = slides.map(() => '<i></i>').join('');
        const barEls = Array.from(bars.children);
        let index = 0, elapsed = 0, last = 0, frame = 0, paused = false, holding = false, opener = null;
        const lasts = () => (Number(slides[index].dataset.seconds) || 0) * 1000 || DURATION;
        HG.storyDates(story);
        if (HG.storySound) HG.storySound(story);  // music and sounds (js/story_sound.js)

        // Counts up to the figure, in the slide shown now only. The room of the final figure is taken from the start:
        // nothing around it moves while it counts
        function countUp(el, target, dec, turn) {
            if (calm) { el.textContent = fmt(target, dec); return; }
            el.style.cssText = 'display: inline-block; text-align: right; font-variant-numeric: tabular-nums;';
            el.textContent = fmt(target, dec);
            el.style.width = `${(el.offsetWidth + 1) / parseFloat(getComputedStyle(el).fontSize)}em`;
            el.textContent = fmt(0, dec);
            const t0 = performance.now() + 250, dur = 1300;
            const step = now => {
                const p = turn !== shows ? 1 : Math.max(0, Math.min(1, (now - t0) / dur));
                const text = fmt(p < 1 ? target * (1 - Math.pow(1 - p, 3)) : target, dec);
                if (el.textContent !== text) el.textContent = text;
                if (p < 1 && el.isConnected) requestAnimationFrame(step);
            };
            requestAnimationFrame(step);
        }
        let shows = 0;
        function enter(slide) {
            const turn = shows += 1;
            slide.querySelectorAll('[data-count]').forEach(el => {
                countUp(el, Number(el.dataset.count) || 0, Number(el.dataset.dec) || 0, turn);
            });
            slide.querySelectorAll('.wr-big [data-flakes]').forEach(el => {
                // « 210,12 billiards »: only the number counts, its unit stays in place
                const { value, dec, unit } = shortParts(Number(el.dataset.flakes) || 0);
                const number = document.createElement('span');
                el.replaceChildren(number, unit);
                countUp(number, value, dec, turn);
            });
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
            const credits = slide.querySelector('[data-credits]');
            if (credits) {
                const inner = credits.firstElementChild, over = inner.scrollHeight - credits.clientHeight;
                credits.classList.toggle('is-long', over > 0);
                if (over > 0 && !calm) {
                    const seconds = Math.max(6, over / 40);  // 40 pixels a second: names stay readable
                    slide.dataset.seconds = String(seconds + 4);
                    inner.getAnimations().forEach(a => a.cancel());
                    inner.animate([{ transform: 'none' }, { transform: `translateY(${-over}px)` }], { duration: seconds * 1000, delay: 1500, fill: 'forwards' });
                }
            }
            story.dispatchEvent(new CustomEvent('story:slide', { detail: slide }));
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
            const time = lasts();
            barEls[index].style.setProperty('--p', `${Math.min(100, elapsed / time * 100)}%`);
            if (elapsed >= time) {
                if (index < slides.length - 1) show(index + 1);
                else { elapsed = time; pause(true); }
            }
        }
        function pause(on) {
            paused = on;
            story.classList.toggle('is-paused', on);
            story.dispatchEvent(new CustomEvent('story:pause', { detail: on }));
            story.querySelector('[data-wr-pause]').setAttribute('aria-label', on ? T('Reprendre', 'Resume') : T('Pause', 'Pause'));
        }

        function open() {
            opener = document.activeElement;
            story.hidden = false;
            document.documentElement.classList.add('wr-open');
            story.dispatchEvent(new CustomEvent('story:open'));
            pause(false);
            last = 0;
            show(0);
            cancelAnimationFrame(frame);
            frame = requestAnimationFrame(loop);
            story.querySelector('[data-wr-next]').focus({ preventScroll: true });
        }
        function close() {
            shows += 1;
            story.hidden = true;
            document.documentElement.classList.remove('wr-open');
            cancelAnimationFrame(frame);
            story.dispatchEvent(new CustomEvent('story:close'));
            if (options.onClose) options.onClose();
            else if (opener && opener.isConnected) opener.focus({ preventScroll: true });
        }
        const next = () => (index < slides.length - 1 ? show(index + 1) : close());
        const prev = () => show(index - 1);

        story.querySelector('[data-wr-next]').addEventListener('click', next);
        story.querySelector('[data-wr-prev]').addEventListener('click', prev);
        story.querySelectorAll('[data-wr-close]').forEach(b => b.addEventListener('click', e => { e.stopPropagation(); close(); }));
        story.querySelector('[data-wr-pause]').addEventListener('click', e => { e.stopPropagation(); pause(!paused); });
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
        return { open, close };
    };
})();
