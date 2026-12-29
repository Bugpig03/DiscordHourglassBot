/* The treasures of the Christmas game get dirty with time, and are cleaned by rubbing them: the cleaner they are, the more the
   village makes (the server keeps it: clean() in app/events/christmas.py).
   HG.shine: how dirty each treasure is. HG.polish(o): one of them, big, to rub. */
(function () {
    const HG = window.HG = window.HG || {};
    const T = (fr, en, vars) => HG.tr(fr, en, vars);
    // The same number from 0 to 1 for the same words
    const chance = text => {
        let h = 2166136261;
        for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 16777619);
        h = Math.imul(h ^ (h >>> 15), 2246822507); h ^= h >>> 13;
        return (h >>> 0) / 4294967296;
    };

    let dirty = {};  // the treasures that are not spotless, as the server told them
    HG.shine = {
        fill(map) { dirty = { ...map }; },
        // 0: spotless, 1: as dirty as it gets
        dirt: code => dirty[code] || 0,
        set(code, dirt) { dirty[code] = dirt; },
    };

    const STAINS = ['#6b4a2c', '#57391f', '#7f5c3a', '#8a8069'];
    const NOTES = [784, 880, 1047, 1175, 1319];
    /* o: { host, art (the svg of the treasure), cloth (html), code, ping(freq, volume), calm(), changed(dirt left) } */
    HG.polish = o => {
        const [, , cols, rows] = o.art.match(/viewBox="([^"]+)"/)[1].split(' ').map(Number);
        const box = Math.min(260, o.host.clientWidth - 124, Math.max(150, innerHeight - 330));
        const px = Math.max(2, Math.floor(box / Math.max(cols, rows) / 2) * 2), half = px / 2;  // the stains are half as big as the pixels of the picture
        o.host.innerHTML = `<div class="xm-polish-stage">${o.art.replace(/width="[^"]*" height="[^"]*"/, `width="${cols * px}" height="${rows * px}"`)}<canvas width="${cols * px}" height="${rows * px}" tabindex="0" role="button"></canvas><i class="xm-polish-cloth" hidden>${o.cloth}</i></div>`
            + '<div class="xm-polish-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100"><i></i></div><p class="xm-polish-say" aria-live="polite"></p>';
        const stage = o.host.firstElementChild, art = stage.firstElementChild, canvas = stage.querySelector('canvas'), c = canvas.getContext('2d'), cloth = stage.lastElementChild;
        const bar = o.host.querySelector('.xm-polish-bar'), say = o.host.querySelector('.xm-polish-say');
        const dirt = HG.shine.dirt(o.code), spots = [];
        for (const [, x, y] of o.art.matchAll(/M(\d+) (\d+)h1v1h-1z/g)) {
            for (let k = 0; k < 4; k++) {
                const sx = x * 2 + k % 2, sy = y * 2 + (k >> 1);
                // Patches rather than dots
                const at = 0.65 * chance(`${o.code}/${sx >> 2}/${sy >> 2}`) + 0.35 * chance(`${o.code}:${sx}:${sy}`);
                spots.push({ at, x: sx, y: sy, left: 1, color: STAINS[Math.floor(chance(`${sx}-${sy}-${o.code}`) * STAINS.length)] });
            }
        }
        // Always something to rub on a dirty one, even a little: without a stain it would look spotless here and stay dirty
        spots.sort((a, b) => a.at - b.at);
        const few = Math.max(12, Math.round(spots.length * 0.04)), stains = dirt > 0 ? spots.filter((s, i) => i < few || s.at < dirt * 0.72) : [];
        const start = stains.length;
        let done = !start, last = null, rubbed = 0;
        const rest = () => stains.reduce((n, s) => n + s.left, 0) / (start || 1);
        const draw = () => {
            c.clearRect(0, 0, canvas.width, canvas.height);
            stains.forEach(s => { if (s.left > 0) { c.globalAlpha = s.left > 0.66 ? 0.88 : s.left > 0.33 ? 0.55 : 0.28; c.fillStyle = s.color; c.fillRect(s.x * half, s.y * half, half, half); } });
        };
        const show = () => {
            const clean = done ? 100 : Math.min(99, Math.round((1 - dirt * rest()) * 100));
            bar.firstElementChild.style.width = clean + '%';
            bar.classList.toggle('is-full', done);
            bar.setAttribute('aria-valuenow', clean);
            bar.setAttribute('aria-label', T('Propreté : {n} %', 'Cleanliness: {n}%', { n: clean }));
        };
        const sparkle = (n, at) => {
            if (o.calm()) return;
            for (let i = 0; i < n; i++) {
                const s = document.createElement('i'), a = Math.random() * Math.PI * 2, far = 30 + Math.random() * 60;
                s.className = 'xm-polish-star';
                s.style.left = (at ? at.x : canvas.width * Math.random()) + 'px';
                s.style.top = (at ? at.y : canvas.height * Math.random()) + 'px';
                stage.appendChild(s);
                s.animate([{ transform: 'scale(0)', opacity: 1 }, { transform: `translate(${Math.cos(a) * far * 0.6}px, ${Math.sin(a) * far * 0.6}px) scale(1.4)`, opacity: 1, offset: 0.5 }, { transform: `translate(${Math.cos(a) * far}px, ${Math.sin(a) * far}px) scale(0)`, opacity: 0 }],
                    { duration: 500 + Math.random() * 500, easing: 'ease-out' }).onfinish = () => s.remove();
            }
        };
        const hop = () => { if (!o.calm()) art.animate([{ transform: 'none' }, { transform: 'translateY(-14px) rotate(-5deg)' }, { transform: 'rotate(4deg)' }, { transform: 'none' }], { duration: 450, easing: 'ease-out' }); };
        const finish = () => {
            done = true;
            stains.forEach(s => { s.left = 0; });
            HG.shine.set(o.code, 0);
            say.textContent = T('Comme neuf !', 'Good as new!');
            [784, 1047, 1319, 1568].forEach((f, i) => setTimeout(() => o.ping(f, 0.1), i * 90));
            hop();
            sparkle(26);
            o.changed(0);
        };
        // The cloth on a spot of the canvas
        const rub = (x, y, force) => {
            const reach = Math.max(2.6, cols * 0.24);
            let took = 0;
            stains.forEach(s => {
                if (s.left <= 0 || Math.hypot(s.x + 0.5 - x / half, s.y + 0.5 - y / half) > reach) return;
                s.left = Math.max(0, s.left - force);
                took += 1;
            });
            return took;
        };
        const after = (took, at) => {
            if (!took || done) return;
            draw();
            const now = performance.now();
            if (now - rubbed > 130) {
                rubbed = now;
                o.ping(NOTES[Math.floor(Math.random() * NOTES.length)], 0.025);
                sparkle(2, at);
            }
            if (rest() < 0.05) { finish(); draw(); }
            show();
        };
        const point = e => { const b = canvas.getBoundingClientRect(); return { x: (e.clientX - b.left) * canvas.width / b.width, y: (e.clientY - b.top) * canvas.height / b.height }; };
        const wipe = p => { cloth.style.transform = `translate(${p.x}px, ${p.y}px) translate(-50%, -50%) rotate(${Math.sin((p.x + p.y) / 14) * 12}deg)`; };
        const happy = () => { hop(); sparkle(6); o.ping(1319, 0.06); };
        const save = () => { const left = dirt * rest(); if (!done && left < HG.shine.dirt(o.code)) { HG.shine.set(o.code, left); o.changed(left); } };
        canvas.addEventListener('pointerdown', e => {
            if (e.button) return;
            e.preventDefault();
            canvas.focus({ preventScroll: true });
            if (done) { happy(); return; }
            canvas.setPointerCapture(e.pointerId);
            last = point(e);
            cloth.hidden = false;
            wipe(last);
            after(rub(last.x, last.y, 0.3), last);
        });
        canvas.addEventListener('pointermove', e => {
            if (!last) return;
            const p = point(e), far = Math.hypot(p.x - last.x, p.y - last.y), steps = Math.floor(far / half);
            wipe(p);
            if (!steps || done) return;
            let took = 0;
            for (let i = 1; i <= Math.min(steps, 60); i++) took += rub(last.x + (p.x - last.x) * i / Math.min(steps, 60), last.y + (p.y - last.y) * i / Math.min(steps, 60), 0.09);
            last = p;
            after(took, p);
        });
        const stop = () => { if (!last) return; last = null; cloth.hidden = true; save(); };
        ['pointerup', 'pointercancel', 'lostpointercapture'].forEach(t => canvas.addEventListener(t, stop));
        // With the keyboard: each press rubs a spot that is still dirty
        canvas.addEventListener('keydown', e => {
            if (e.key !== 'Enter' && e.key !== ' ') return;
            e.preventDefault();
            if (done) { if (!e.repeat) happy(); return; }
            const s = stains.reduce((a, b) => (b.left > a.left ? b : a)), at = { x: s.x * half, y: s.y * half };
            after(rub(at.x, at.y, 0.6), at);
        });
        ['keyup', 'blur'].forEach(t => canvas.addEventListener(t, save));
        canvas.setAttribute('aria-label', T('Frotter pour nettoyer', 'Rub to clean'));
        say.textContent = done ? T('Il brille ! Il se salira avec le temps.', 'It shines! It will get dirty with time.') : T('Frotte pour le nettoyer', 'Rub it to clean it');
        draw();
        show();
    };
})();
