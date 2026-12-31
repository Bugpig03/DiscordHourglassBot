/* The honey rush: the small game of the Christmas bear, once an hour (opened by event_christmas.js, rules of the reward in
   app/events/christmas.py). The hive wanders and pours streams of honey, the bear follows the mouse or the finger. Catching
   on and on makes each drop worth more, a bee takes that back to ×1 and nothing else, three golden drops start a frenzy.
   world() holds the rules alone, without any drawing; honey() is the window. */
(function () {
    'use strict';
    window.HG = window.HG || {};
    const W = 360, H = 440, GROUND = 404, EDGE = 30;
    const RAIN = 7;             // the last seconds: it rains honey
    const BEES_FROM = 4;        // seconds of calm first
    const FRENZY = 5, GOLDS = 3;  // seconds of a frenzy, golden drops to start one
    const LEVELS = [0, 7, 16, 28];  // drops caught without a sting for ×1, ×2, ×3, ×4
    const between = (a, b, random) => a + random() * (b - a);
    const times = n => LEVELS.filter(least => n >= least).length;

    function world(seconds, random = Math.random) {
        const w = { t: 0, left: seconds, over: false, x: W / 2, target: W / 2, vx: 0, score: 0, streak: 0, golds: 0, frenzy: 0, safe: 0, hive: W / 2, falls: [], bees: [], events: [] };
        const next = { drop: 0.2, gold: 4, bee: BEES_FROM };
        let stream = null;
        const tell = (type, x, y, n) => w.events.push({ type, x, y, n });
        const inside = x => Math.max(26, Math.min(W - 26, x));
        const fall = (type, x, speed) => w.falls.push({ type, x: inside(x), y: 84, v: speed });
        // A stream: the hive goes somewhere, straight or in waves, pouring on its way. Never faster than the bear can follow
        const pour = () => {
            const from = w.hive, far = between(70, 230, random) * (random() < 0.5 ? -1 : 1);
            const to = inside(from + far < 26 || from + far > W - 26 ? from - far : from + far);
            stream = { from, to, wave: random() < 0.45 ? between(18, 40, random) : 0, t: 0, lasts: Math.max(0.9, Math.abs(to - from) / (155 + 100 * w.t / seconds)), rest: between(0.15, 0.35, random) };
        };
        const worth = () => times(w.streak) * (w.frenzy ? 2 : 1);
        w.times = worth;
        w.step = dt => {
            if (w.over) return;
            w.t += dt;
            w.left = Math.max(0, seconds - w.t);
            const rush = w.t / seconds, rain = w.left <= RAIN;
            w.safe = Math.max(0, w.safe - dt);
            if (w.frenzy) { w.frenzy = Math.max(0, w.frenzy - dt); if (!w.frenzy) tell('calm', w.x, 300); }
            // The hive and what it pours
            if (!stream || stream.t > stream.lasts + stream.rest) pour();
            stream.t += dt;
            const p = Math.min(1, stream.t / stream.lasts);
            w.hive = inside(stream.from + (stream.to - stream.from) * p + stream.wave * Math.sin(p * Math.PI * 4));
            const speed = 215 + 95 * rush;
            if (w.t >= next.drop) {
                if (w.frenzy || rain) { fall('drop', w.frenzy ? between(20, W - 20, random) : w.hive + between(-70, 70, random), speed); next.drop = w.t + (w.frenzy ? 0.14 : 0.21); }
                else { if (p < 1) fall('drop', w.hive, speed); next.drop = w.t + 0.31 - 0.05 * rush; }
            }
            // A golden drop falls away from the stream: go for it, or stay
            if (w.t >= next.gold && !w.frenzy) { fall('gold', w.hive + between(70, 130, random) * (w.hive > W / 2 ? -1 : 1), speed * 0.9); next.gold = w.t + between(2.6, 3.8, random); }
            // A bee dives near the bear; a mark on the ground tells it first
            if (w.t >= next.bee) {
                next.bee = w.t + between(1.8, 2.6, random) * (1 - 0.4 * rush);
                const dive = (to, side) => w.bees.push({ to, side, p: 0, takes: 2.4 - 0.6 * rush, x: to - side * 190, y: 60 });
                if (!w.frenzy) {
                    const side = random() < 0.5 ? -1 : 1, to = inside(w.x + between(-45, 45, random));
                    dive(to, side);
                    // Later on, sometimes two at once: there is always room between them or beside
                    if (rush > 0.5 && random() < 0.3) dive(to > W / 2 ? to - 110 : to + 110, -side);
                }
            }
            // The bear is where the mouse is, but for a hint of weight
            const was = w.x, reach = 1500 * dt;
            w.x = Math.max(EDGE, Math.min(W - EDGE, was + Math.max(-reach, Math.min(reach, (w.target - was) * (1 - Math.exp(-24 * dt))))));
            w.vx += ((w.x - was) / dt - w.vx) * Math.min(1, dt * 14);
            const wide = w.frenzy ? 58 : 36;  // in a frenzy, the honey close by comes to the bear: standing still is not enough
            w.falls = w.falls.filter(d => {
                d.y += d.v * dt;
                if (w.frenzy && d.y > 220 && Math.abs(d.x - w.x) < wide) d.x += (w.x - d.x) * Math.min(1, dt * 9);
                if (d.y >= GROUND - 82 && d.y <= GROUND - 18 && Math.abs(d.x - w.x) < 36) {
                    const before = times(w.streak), gold = d.type === 'gold';
                    w.streak += 1;
                    const made = (gold ? 5 : 1) * worth();
                    w.score += made;
                    tell(d.type, d.x, GROUND - 84, made);
                    if (times(w.streak) > before) tell('level', w.x, GROUND - 130, times(w.streak));
                    if (gold && !w.frenzy && ++w.golds >= GOLDS) { w.golds = 0; w.frenzy = FRENZY; w.bees.forEach(b => { b.gone = true; }); tell('frenzy', W / 2, 190); }
                    return false;
                }
                if (d.y < GROUND) return true;
                tell('splash', d.x, GROUND);
                return false;
            });
            w.bees = w.bees.filter(b => {
                if (b.gone) { b.y -= 300 * dt; b.x += b.side * 230 * dt; return b.y > -30; }
                b.p += dt / b.takes;
                const s = b.p * 2 - 1;  // -1: up there, 0: at the ground, 1: gone
                b.x = b.to + b.side * 190 * s;
                b.y = GROUND - 32 - 310 * Math.abs(s);
                const near = Math.abs(b.x - w.x);
                if (Math.abs(s) < 0.11 && near < 62) {
                    b.close = true;
                    if (near < 32 && !w.safe) { tell('sting', w.x, GROUND - 100, times(w.streak)); w.streak = 0; w.safe = 1.3; b.gone = b.hit = true; return true; }
                }
                if (s > 0.13 && b.close && !b.told) { b.told = true; if (!w.safe) { const made = 3 * worth(); w.score += made; tell('dodge', w.x, GROUND - 104, made); } }
                return b.p < 1;
            });
            if (!w.left) w.over = true;
        };
        return w;
    }
    HG.honeyWorld = world;
    if (typeof document === 'undefined') return;

    const T = (fr, en, vars) => HG.tr(fr, en, vars);
    const COLORS = { K: '#1b1b24', Y: '#ffcf3f', y: '#e09a1c', o: '#b86d12', W: '#f4f8ff', w: '#c9dcf2', L: '#fff3b8', R: '#ff2a1f', B: '#7a4a2a', b: '#a8683c', D: '#4a2c17', C: '#9fe7ff', U: '#59617a', u: '#8f9ab8', T: '#5a4a72', t: '#9a88ba', G: '#2fae62', g: '#1f7a45' };
    const ART = {
        drop: ['..Y..', '..Y..', '.YYY.', '.LYYo', 'YLYYo', 'YYYYo', '.Yoo.'],
        gold: ['...W...', '..LLL..', '.LLWLY.', 'WLWWWLY', '.LLWLY.', '..LYY..', '...W...'],
        bee: ['...ww.ww....', '..wWWwWWw...', '...wwwww....', '..YBYYBDDDD.', 'BYYBYYDDRDRD', 'BYYBYYDDRDRD', '..YBYYBDDDD.', '...B..B..B..'],
        bee2: ['............', '..wwwwww....', '.wWWwWWww...', '..YBYYBDDDD.', 'BYYBYYDDRDRD', 'BYYBYYDDRDRD', '..YBYYBDDDD.', '...B..B..B..'],
        hive: ['......oo......', '....yYYYYy....', '...YYYYYYYY...', '..yyyyyyyyyy..', '.YYYYYYYYYYYY.', '.YYYYYYYYYYYY.', 'yyyyyyyyyyyyyy', 'YYYYYDDDYYYYYY', 'YYYYDDDDDYYYYY', 'yyyyDDDDDyyyyy', '.YYYYDDDYYYYY.', '..yyyyyyyyyy..', '...YYYYYYYY...', '.....yyyy.....'],
        pot: ['.WWWWWWWW.', '.wwwwwwww.', '..CCCCCC..', '.CCCCCCCC.', 'CCCCCCCCCC', 'CCCCCCCCCC', 'CCCCCCCCCC', '.uuuuuuuu.'],
    };
    const TAR = { Y: 'T', y: 'T', o: 'K', L: 't' };  // the honey of the naughty elves
    function bake(rows, px, colors) {
        const c = document.createElement('canvas'), g = c.getContext('2d');
        c.width = Math.max(...rows.map(r => r.length)) * px;
        c.height = rows.length * px;
        rows.forEach((row, y) => [...row].forEach((ch, x) => { if (colors[ch]) { g.fillStyle = colors[ch]; g.fillRect(x * px, y * px, px, px); } }));
        return c;
    }

    /* o: { honey(): the state given by the server, tar(): marked by Santa, bear: {rows, colors}, ping(freq, volume), calm(): few
       effects, start(), end(score), leave(): promises of the game or the last chance when the page goes, duration(seconds),
       running(): the bonus running, in words, top(): promise of the best pots, snowman: picture of the maker of the game, stage(): what the window covers, cover(on): stop what is under it meanwhile } */
    HG.honey = function (o) {
        const esc = HG.esc, fmt = new Intl.NumberFormat(HG.locale || document.documentElement.lang || 'fr');
        const percent = new Intl.NumberFormat(HG.locale || document.documentElement.lang || 'fr', { maximumFractionDigits: 2 });
        const box = document.createElement('dialog');
        box.className = 'xm-honey';
        box.setAttribute('aria-label', T('La ruée vers le miel', 'The honey rush'));
        box.dataset.cutSkip = '';
        box.innerHTML = `<div class="xm-honey-bar"><b class="xm-honey-time"></b><span class="xm-honey-goal"><i></i><em></em></span><b class="xm-honey-score"></b></div>
            <div class="xm-honey-stage"><canvas></canvas><div class="xm-honey-over"></div></div>`;
        document.body.appendChild(box);
        const find = s => box.querySelector(s), canvas = find('canvas'), g = canvas.getContext('2d'), over = find('.xm-honey-over');
        let art = null, w = null, phase = 'home', last = 0, pops = [], keys = 0, tar = false, shake = 0, squash = 0, flash = 0, scale = 1, bigScore = 0;

        const draw = name => (tar && ART[name].some(r => /[YyoL]/.test(r)) && /drop|gold/.test(name) ? ART[name].map(r => r.replace(/[YyoL]/g, c => TAR[c])) : ART[name]);
        function paint() {
            art = {};
            Object.keys(ART).forEach(name => { art[name] = bake(draw(name), { hive: 5, pot: 5 }[name] || 4, COLORS); });
            art.bear = bake(o.bear.rows, 4, o.bear.colors);
            art.asleep = bake(o.bear.dizzy, 4, o.bear.colors);
        }
        // The night, the pines and the snow: drawn once, at the size of the screen. The field keeps its size for everybody (360 × 440): what is left
        // on the sides is a forest, what is left in height goes to the sky and to the snow (room for the finger on phones)
        function backdrop() {
            const back = document.createElement('canvas'), b = back.getContext('2d');
            back.width = canvas.width; back.height = canvas.height;
            b.setTransform(scale, 0, 0, scale, left, top);
            const L = -left / scale, R = L + canvas.width / scale, Y = -top / scale, B = Y + canvas.height / scale;
            const sky = b.createLinearGradient(0, Y, 0, GROUND);
            sky.addColorStop(0, '#0d1533'); sky.addColorStop(1, '#2b3d73');
            b.fillStyle = sky; b.fillRect(L, Y, R - L, B - Y);
            for (let i = 0, n = Math.round(46 * (R - L) / W); i < n; i++) { b.fillStyle = i % 5 ? 'rgba(255,255,255,0.35)' : '#ffe9a8'; b.fillRect(L + (i * 83) % (R - L), Y + (i * 47) % (230 - Y), 2, 2); }
            const pine = (x, tall, color, wide, snow) => {
                for (let y = 0; y < tall; y += 6) {
                    const half = (4 + ((y % 24) + y * 0.35) * 0.55) * wide;
                    b.fillStyle = color; b.fillRect(x - half, GROUND - tall + y, half * 2, 6);
                    if (snow && y % 24 === 18) { b.fillStyle = '#dfeaf8'; b.fillRect(x - half, GROUND - tall + y, half * 0.7, 4); b.fillRect(x + half * 0.45, GROUND - tall + y, half * 0.55, 4); }
                }
            };
            for (let i = Math.floor(L / 46) - 1; i * 46 < R + 46; i++) { const k = Math.abs(i); pine(i * 46 + 12, 90 + (k * 37) % 60, k % 2 ? '#152a45' : '#1a3352', 1); }
            // The edges of the field: tall snowy pines
            for (let k = 0; k * 58 < -L + 40; k++) [-34 - k * 58, W + 34 + k * 58].forEach(x => pine(x, 190 + (k * 53) % 80, k % 2 ? '#1d4a3a' : '#17402f', 0.72, true));
            b.fillStyle = '#e8f1ff'; b.fillRect(L, GROUND, R - L, B - GROUND);
            b.fillStyle = '#c9dcf2'; b.fillRect(L, GROUND + 6, R - L, 3);
            for (let i = 0, n = Math.round((R - L) / 24); B > H && i < n; i++) b.fillRect(L + (i * 97) % (R - L), H + (i * 31) % (B - H), 10, 3);
            // Above the branch, the tree itself (phones: the village is much taller than the field)
            if (Y < 0) {
                b.fillStyle = '#143828'; b.fillRect(L, Y, R - L, 10 - Y);
                for (let y = 0, row = 0; y > Y - 24; y -= 24, row++) for (let x = L - 40 + (row % 2) * 20, i = 0; x < R; x += 40, i++) {
                    b.fillStyle = (i + row) % 3 ? '#1a4533' : '#205440';
                    [[4, 32], [8, 24], [12, 16], [16, 8]].forEach(([dy, wide], k) => b.fillRect(x + (40 - wide) / 2, y - 24 + dy + 4 * k, wide, 8));
                    if ((i * 5 + row * 3) % 4 === 0) { b.fillStyle = '#dfeaf8'; b.fillRect(x + 6, y - 20, 16, 4); b.fillRect(x + 10, y - 16, 8, 3); }
                }
            }
            b.fillStyle = '#4a2c17'; b.fillRect(L, 12, R - L, 8);
            b.fillStyle = '#f4f8ff'; b.fillRect(L, 9, R - L, 4);
            art.back = back;
        }
        let left = 0, top = 0;  // where the field starts in the picture
        function place() {
            const r = o.stage().getBoundingClientRect(), y = Math.max(0, r.top), tall = Math.min(innerHeight, r.bottom) - y;
            const enough = tall >= Math.min(420, innerHeight);
            Object.assign(box.style, { left: r.left + 'px', width: r.width + 'px', top: (enough ? y : 0) + 'px', height: (enough ? tall : innerHeight) + 'px' });
        }
        function fit() {
            const wide = canvas.clientWidth, tall = canvas.clientHeight;
            if (!wide || !tall) return;
            // Never more than a million pixels to paint: a big window stays smooth on a small computer
            const px = Math.min(o.calm() ? 1 : 2, window.devicePixelRatio || 1, Math.sqrt(1e6 / (wide * tall)));
            canvas.width = Math.round(wide * px);
            canvas.height = Math.round(tall * px);
            scale = Math.min(canvas.width / W, canvas.height / H);
            left = Math.round((canvas.width - W * scale) / 2);
            top = Math.round((canvas.height - H * scale) * 0.5);
            backdrop();
        }
        const snap = v => Math.round(v * scale) / scale;  // on the pixels of the screen: smooth, and still sharp
        const put = (img, x, y) => g.drawImage(img, snap(x - img.width / 2), snap(y - img.height));
        const font = getComputedStyle(document.querySelector('.xm') || document.body).getPropertyValue('--ar-display') || 'sans-serif';
        function write(text, x, y, color, size) {
            g.font = `700 ${size || 16}px ${font}`;
            g.textAlign = 'center';
            g.lineWidth = 4; g.strokeStyle = '#0b1026'; g.lineJoin = 'round';
            g.strokeText(text, x, y);
            g.fillStyle = color; g.fillText(text, x, y);
        }
        function render() {
            g.setTransform(1, 0, 0, 1, 0, 0);
            g.imageSmoothingEnabled = false;
            g.drawImage(art.back, 0, 0);
            g.setTransform(scale, 0, 0, scale, left, top);
            const L = -left / scale, Y = -top / scale, wide = canvas.width / scale, tall = canvas.height / scale;
            if (w.frenzy) { g.fillStyle = `rgba(255, 190, 40, ${0.2 + 0.06 * Math.sin(w.t * 12)})`; g.fillRect(L, Y, wide, GROUND - Y); }
            if (shake > 0) g.translate(Math.sin(shake * 90) * 5 * shake * 3, 0);
            put(art.hive, w.hive, 88 + Math.abs(Math.sin(w.t * 9)) * 2);
            // Where the next bee dives: it closes in as the bee comes
            w.bees.forEach(b => {
                if (b.gone || b.p > 0.5) return;
                const half = 46 - 40 * b.p;
                g.fillStyle = `rgba(255, 70, 54, ${0.45 + b.p})`;
                g.fillRect(b.to - half, GROUND + 2, half * 2, 6);
                write('!', b.to, GROUND + 28, '#e5483a', 20);
            });
            w.falls.forEach(d => {
                if (d.type === 'gold') { g.fillStyle = 'rgba(255, 240, 170, 0.28)'; g.beginPath(); g.arc(d.x, d.y - 14, 21 + 3 * Math.sin(w.t * 14), 0, 7); g.fill(); }
                put(art[d.type], d.x, d.y);
            });
            // The bear leans where it goes, and gives a little when it catches
            const up = o.calm() ? 0 : Math.abs(Math.sin(w.t * 15)) * Math.min(4, Math.abs(w.vx) * 0.02), give = squash * 0.16;
            g.save();
            g.translate(w.x, GROUND + 8 - up);
            if (!o.calm()) g.rotate(Math.max(-0.16, Math.min(0.16, w.vx * 0.00035)));
            g.scale(1 + give, 1 - give);
            if (w.safe && Math.floor(w.safe * 12) % 2) g.globalAlpha = 0.45;
            const img = w.safe > 0.7 ? art.asleep : art.bear, pot = art.pot;
            g.drawImage(img, -img.width / 2, -img.height);
            g.drawImage(pot, -pot.width / 2, -img.height - 22);
            // The pot fills up to the next ×
            const level = times(w.streak), from = LEVELS[level - 1], to = LEVELS[level] || from, full = level === LEVELS.length ? 1 : (w.streak - from) / (to - from);
            g.fillStyle = tar ? '#7a68a0' : '#ffcf3f';
            g.fillRect(-20, -img.height + 13 - 20 * full, 40, 20 * full);
            g.restore();
            g.globalAlpha = 1;
            if (w.times() > 1) write('×' + w.times(), Math.max(30, Math.min(W - 30, w.x)), GROUND - 112, w.frenzy ? '#fff3b8' : ['', '', '#ffd23f', '#ffab3d', '#8dffb0'][times(w.streak)], 20 + 2 * w.times() + squash * 5);
            w.bees.forEach(b => {
                const img2 = art[Math.floor(w.t * 14) % 2 ? 'bee' : 'bee2'];
                g.save();
                g.globalAlpha = Math.min(1, b.p * 8);
                g.translate(snap(b.x), snap(b.y));
                if (b.side < 0) g.scale(-1, 1);
                g.drawImage(img2, -img2.width / 2, -img2.height / 2);
                g.restore();
            });
            // The golden drops towards the frenzy
            for (let i = 0; i < GOLDS; i++) { g.globalAlpha = w.frenzy || i < w.golds ? 1 : 0.22; g.drawImage(art.gold, L + 10 + i * 25, 28, 21, 21); }
            g.globalAlpha = 1;
            if (w.frenzy) { g.fillStyle = '#ffd23f'; g.fillRect(L + 10, 54, 71 * w.frenzy / FRENZY, 4); }
            pops.forEach(p => { g.globalAlpha = Math.min(1, p.life * 2); if (p.text) write(p.text, p.x, p.y, p.color, p.size); else { g.fillStyle = p.color; g.fillRect(p.x, p.y, 5, 5); } });
            g.globalAlpha = 1;
            if (flash > 0) { g.fillStyle = `rgba(229, 72, 58, ${flash})`; g.fillRect(L - 10, Y, wide + 20, tall); }
            if (phase === 'play' && w.left <= RAIN && w.left > RAIN - 1.6) write(tar ? T('Pluie de goudron !', 'It rains tar!') : T('Pluie de miel !', 'It rains honey!'), W / 2, 150, '#ffd23f', 28);
        }
        const pop = (text, x, y, color, size, life) => pops.push({ text, x: Math.max(46, Math.min(W - 46, x)), y, vx: 0, vy: -60, life: life || 0.7, color, size });
        function splash(x, y, color, n) { if (!o.calm()) for (let i = 0; i < n; i++) pops.push({ x, y, vx: between(-110, 110, Math.random), vy: between(-190, -50, Math.random), life: 0.5, color, falls: true }); }
        const honeyColor = () => (tar ? '#7a68a0' : '#ffcf3f');
        // The notes climb with the drops caught in a row
        const NOTES = [523, 587, 659, 784, 880, 1047, 1175, 1319, 1568, 1760];
        function happened(e) {
            if (e.type === 'drop') { squash = 1; splash(e.x, e.y, honeyColor(), 4); o.ping(NOTES[w.streak % NOTES.length], 0.06); }
            if (e.type === 'gold') { squash = 1; pop('+' + e.n, e.x, e.y - 62, '#fff3b8', 22); splash(e.x, e.y, '#fff3b8', 12); o.ping(1568, 0.14); }
            if (e.type === 'level') { pop('×' + e.n + ' !', e.x, e.y - 14, '#8dffb0', 30, 0.9); [784, 1047, 1319].forEach((n, i) => setTimeout(() => o.ping(n, 0.12), i * 60)); }
            if (e.type === 'frenzy') { pop(T('Frénésie !', 'Frenzy!'), e.x, e.y, '#fff3b8', 38, 1.4); splash(w.x, GROUND - 80, '#fff3b8', 30); [523, 659, 784, 1047, 1319, 1568].forEach((n, i) => setTimeout(() => o.ping(n, 0.14), i * 55)); }
            if (e.type === 'dodge') { pop(T('Esquivé ! +{n}', 'Dodged! +{n}', { n: e.n }), e.x, e.y - 30, '#9fe7ff', 18); o.ping(1175, 0.1); }
            if (e.type === 'sting') { pop(T('Aïe !', 'Ouch!'), e.x, e.y - 14, '#ff9d8f', 26); splash(e.x, e.y + 20, honeyColor(), 14); shake = o.calm() ? 0 : 0.3; flash = o.calm() ? 0 : 0.3; o.ping(147, 0.16); }
            if (e.type === 'splash') splash(e.x, e.y, honeyColor(), 2);
        }
        let shownBar = '';
        function bar() {
            bigScore += Math.ceil((w.score - bigScore) * 0.25);  // the figure rolls up
            const text = [Math.ceil(w.left), bigScore].join();
            if (text === shownBar) return;
            shownBar = text;
            const h = o.honey(), share = Math.min(1, bigScore / h.full);
            find('.xm-honey-time').textContent = T('{n} s', '{n} s', { n: Math.ceil(w.left) });
            find('.xm-honey-time').classList.toggle('is-late', w.left <= 5 && phase === 'play');
            find('.xm-honey-score').textContent = fmt.format(bigScore);
            if (free) { freeBar(bigScore); return; }
            // The bonus so far, growing with each drop
            find('.xm-honey-goal i').style.width = share * 100 + '%';
            find('.xm-honey-goal em').textContent = T('{p} % par clic de l’ours', '{p}% per bear click', { p: percent.format(h.from + (h.to - h.from) * share) });
            find('.xm-honey-goal').classList.toggle('is-done', share === 1);
        }
        function frame(now) {
            if (phase !== 'play') return;
            const spent = Math.min(0.1, (now - last) / 1000);
            last = now;
            if (keys) w.target = Math.max(EDGE, Math.min(W - EDGE, w.target + keys * 620 * spent));
            for (let dt = spent; dt > 0; dt -= 0.01) w.step(Math.min(dt, 0.01));  // small steps: nothing jumps over the bear on a slow computer
            w.events.splice(0).forEach(happened);
            shake = Math.max(0, shake - spent);
            flash = Math.max(0, flash - spent);
            squash = Math.max(0, squash - spent * 7);
            pops = pops.filter(p => { p.life -= spent; p.x += p.vx * spent; p.y += p.vy * spent; if (p.falls) p.vy += 560 * spent; return p.life > 0; });
            render();
            bar();
            if (w.over) finish(w.score); else requestAnimationFrame(frame);
        }

        // ---- The screens over the stage ----
        const button = (act, text, second) => `<button type="button" data-act="${act}" class="${second ? 'is-second' : ''}">${esc(text)}</button>`;
        // The last day: as often as wanted, for the record only
        let free = false;
        const freeButton = h => (h.free ? button('free', T('Tenter le record', 'Go for the record'), true) : '');
        const freeNote = h => (h.free ? `<p class="xm-honey-free">${esc(T('Dernier jour : tente le record autant de fois que tu veux ! Sans bonus pour le village.', 'Last day: go for the record as many times as you want! No bonus for the village.'))}</p>` : '');
        const freeStop = () => T('Si tu arrêtes maintenant, cette partie ne compte pas.', 'If you stop now, this game does not count.');
        const freeBar = score => {
            const top = o.honey().best;
            find('.xm-honey-goal i').style.width = (top ? Math.min(1, score / top) : 1) * 100 + '%';
            find('.xm-honey-goal em').textContent = score > top ? T('Nouveau record !', 'New best!') : T('Ton record : {n}', 'Your best: {n}', { n: fmt.format(top) });
            find('.xm-honey-goal').classList.toggle('is-done', score > top);
        };
        function freeOver(data) {
            const won = data && data.free_won;
            phase = 'done';
            if (!won) { screen(`<p>${esc(T('Cette partie ne compte pas : elle a duré trop longtemps, ou l’événement est fini.', 'This game does not count: it took too long, or the event is over.'))}</p><div>${button('close', T('Fermer', 'Close'))}</div>`); return; }
            if (won.record) o.honey().best = won.best;
            (won.record ? [523, 659, 784, 1047] : [392]).forEach((f, i) => setTimeout(() => o.ping(f, 0.12), i * 110));
            screen(withTop(`<h2>${esc(won.record ? T('Nouveau record !', 'New best!') : T('Partie terminée', 'Game over'))}</h2>
                ${won.whole ? `<strong class="xm-honey-count">${fmt.format(won.score)}</strong>` : ''}
                ${won.record ? '' : `<p>${esc(T('Ton record : {n}', 'Your best: {n}', { n: fmt.format(won.best) }))}</p>`}
                <div>${button('free', T('Rejouer', 'Play again'))}${button('home', T('Retour', 'Back'), true)}</div>`));
            askTop();
        }
        const icon = name => { const c = bake(ART[name], 3, COLORS); return `<img src="${c.toDataURL()}" width="${c.width}" height="${c.height}" alt="">`; };
        // The best pots of everybody, beside the rules and the result (under them on a phone)
        let best = null;
        const pots = () => `<h3>${esc(T('Top 10 des records', 'Top 10 best scores'))}</h3>` + (!best ? '<p>…</p>' : !best.length ? `<p>${esc(T('Aucun record pour l’instant : à toi de jouer !', 'No record yet: your turn to play!'))}</p>`
            : `<ol>${best.map(p => `<li class="${p.me ? 'is-me' : ''}${p.rank > 10 ? ' is-apart' : ''}"><b>${p.rank}</b><img src="${esc(p.avatar || '/static/images/base_avatar_big.png')}" alt="" width="24" height="24" data-fallback="/static/images/base_avatar_big.png"><span>${esc(p.name)}</span>${p.owner ? o.snowman : ''}<strong>${fmt.format(p.best)}</strong></li>`).join('')}</ol>`);
        const withTop = html => `<section class="xm-honey-main">${html}</section><aside class="xm-honey-top">${pots()}</aside>`;
        function askTop() {
            o.top().then(data => {
                best = data.top || [];
                const node = find('.xm-honey-top');
                if (node) node.innerHTML = pots();
            }).catch(() => {});  // the list of before stays
        }
        function screen(html) { over.classList.remove('is-light'); over.classList.toggle('has-top', html.includes('xm-honey-top')); box.classList.toggle('is-playing', !html); over.innerHTML = html; over.hidden = !html; const b = over.querySelector('button:not(:disabled)'); if (b) b.focus({ preventScroll: true }); }
        function wait() {
            const h = o.honey();
            return h ? Math.max(0, h.until - performance.now()) / 1000 : 0;
        }
        function home() {
            phase = 'home';
            const h = o.honey(), soon = wait();
            screen(withTop(`<h2>${esc(T('La ruée vers le miel', 'The honey rush'))}</h2>
                <ul><li><span>${icon('drop')}</span>${esc(T('Suis la ruche et attrape le miel : souris, doigt ou flèches.', 'Follow the hive and catch the honey: mouse, finger or arrows.'))}</li>
                <li><span>${icon('pot')}</span>${esc(T('Enchaîne sans te faire piquer : chaque goutte vaut jusqu’à ×4.', 'Keep going without a sting: each drop is worth up to ×4.'))}</li>
                <li><span>${icon('gold')}</span>${esc(T('3 gouttes dorées : frénésie ! Le miel tout proche vient à toi et compte double.', '3 golden drops: frenzy! The honey close by comes to you and counts double.'))}</li>
                <li><span>${icon('bee')}</span>${esc(T('Une abeille plonge sur la marque rouge. Piqué, tu repars à ×1. Frôlée, elle te donne un bonus.', 'A bee dives on the red mark. Stung, you are back to ×1. Dodge it closely for a bonus.'))}</li></ul>
                <p class="xm-honey-gain">${esc(T('À gagner : pendant {t}, chaque clic de l’ours rapporte jusqu’à {p} % de ta production par seconde', 'To win: for {t}, each click of the bear makes up to {p}% of your production per second', { p: percent.format(h.to), t: o.duration(h.lasts) }))}</p>
                ${h.emoji ? '' : `<p>${esc(T('Ta première partie débloque aussi l’émoji pot de miel de la discussion', 'Your first game also unlocks the honey pot emoji of the chat'))}</p>`}
                ${o.running() ? `<p class="xm-honey-record">${esc(o.running())}</p>` : ''}
                ${freeNote(h)}
                ${h.best ? `<p>${esc(T('Ton record : {n}', 'Your best: {n}', { n: fmt.format(h.best) }))}</p>` : ''}
                <div>${soon ? `<button type="button" disabled>${esc(T('Prochaine partie dans {t}', 'Next game in {t}', { t: o.duration(soon) }))}</button>` : button('play', T('Jouer', 'Play'))}${freeButton(h)}${button('close', T('Fermer', 'Close'), true)}</div>`));
            askTop();
        }
        const failed = again => screen(`<p>${esc(T('Pas de réponse du serveur.', 'No answer from the server.'))}</p><div>${button(again, T('Réessayer', 'Try again'))}${button('close', T('Fermer', 'Close'), true)}</div>`);
        function begin(record = false) {
            free = record;
            phase = 'ask';
            screen(`<p>…</p>`);
            o.start(free).then(data => {
                if (!data || data.error) { home(); return; }
                tar = o.tar();
                paint();
                w = world(o.honey().play);
                pops = []; keys = 0; shownBar = ''; bigScore = 0; shake = flash = squash = 0;
                fit(); render(); bar();
                count(2);
            }).catch(() => failed(free ? 'free' : 'play'));
        }
        function count(n) {
            phase = 'count';
            if (!n) { screen(''); phase = 'play'; last = performance.now(); requestAnimationFrame(frame); return; }
            screen(`<strong class="xm-honey-count">${n}</strong>`);
            over.classList.add('is-light');
            o.ping(n === 1 ? 784 : 523, 0.12);
            count.t = setTimeout(() => count(n - 1), 650);
        }
        function pause() {
            if (phase !== 'play' && phase !== 'count') return;
            clearTimeout(count.t);
            phase = 'pause';
            screen(`<h2>${esc(T('Pause', 'Paused'))}</h2><p>${esc(free ? freeStop() : T('Si tu arrêtes maintenant, tu gardes seulement le plus petit bonus.', 'If you stop now, you only keep the smallest bonus.'))}</p>
                <div>${button('resume', T('Continuer', 'Resume'))}${button('stop', T('Arrêter', 'Stop'), true)}</div>`);
        }
        let toSend = 0;
        function finish(score) {
            phase = 'sent';
            toSend = score;
            screen('<p>…</p>');
            (free ? o.endFree(score) : o.end(score)).then(data => {
                if (free) { freeOver(data); return; }
                const won = data && data.honey_won;
                phase = 'done';
                if (!won) { screen(`<p>${esc(T('Cette partie a duré trop longtemps : elle ne compte pas.', 'This game took too long: it does not count.'))}</p><div>${button('close', T('Fermer', 'Close'))}</div>`); return; }
                const full = won.score >= data.honey.full;
                (won.tar ? [196, 165, 131] : full ? [523, 659, 784, 1047, 1319] : [523, 659, 784]).forEach((f, i) => setTimeout(() => o.ping(f, 0.14), i * 110));
                screen(withTop(`<h2>${esc(won.tar ? T('Du goudron…', 'Tar…') : full ? T('Pot royal !', 'Royal pot!') : T('Miel ramené !', 'Honey brought back!'))}</h2>
                    ${won.whole ? `<strong class="xm-honey-count">${fmt.format(won.score)}</strong>` : ''}${won.record ? `<p class="xm-honey-record">${esc(T('Nouveau record !', 'New best!'))}</p>` : ''}
                    <p class="xm-honey-gain">${esc(won.tar ? T('Pas de miel pour les méchants lutins. Le Père Noël attend toujours ta signature.', 'No honey for the naughty elves. Santa is still waiting for your signature.')
                        : T('Chaque clic de l’ours rapporte {p} % de ta production par seconde pendant {t}, même page fermée', 'Each click of the bear makes {p}% of your production per second for {t}, even with the page closed', { p: percent.format(won.percent), t: o.duration(data.honey.left) }))}</p>
                    ${won.emoji ? `<p class="xm-honey-record">${esc(T('Émoji pot de miel débloqué dans la discussion !', 'Honey pot emoji unlocked in the chat!'))}</p>` : ''}
                    <div>${button('close', T('Fermer', 'Close'))}</div>`));
                askTop();
            }).catch(() => { phase = 'done'; failed('again'); });
        }
        over.addEventListener('click', e => {
            const act = e.target.closest('[data-act]')?.dataset.act;
            if (act === 'play') begin();
            if (act === 'free') begin(true);
            if (act === 'home') home();
            if (act === 'close') box.close();
            if (act === 'resume') count(2);
            if (act === 'stop') finish(0);
            if (act === 'again') finish(toSend);
        });
        // The bear goes where the mouse or the finger is, or with the arrows
        // The finger points at the place. The mouse pushes the bear: past the edge of the field nothing is stored up, the bear
        // turns back as soon as the mouse does, anywhere on the screen
        let mouseX = null;
        const follow = e => {
            if (!w || (phase !== 'play' && phase !== 'count')) { mouseX = null; return; }
            const r = canvas.getBoundingClientRect(), unit = canvas.width / r.width / scale;
            if (e.pointerType !== 'mouse') { w.target = (e.clientX - r.left) * unit - left / scale; return; }
            const moved = mouseX === null ? 0 : (e.clientX - mouseX) * unit;
            mouseX = e.clientX;
            w.target = e.clientX <= 1 ? EDGE : e.clientX >= innerWidth - 2 ? W - EDGE : Math.max(EDGE, Math.min(W - EDGE, w.target + moved));
        };
        box.addEventListener('pointermove', follow);
        box.addEventListener('pointerdown', follow);
        const side = e => ({ ArrowLeft: -1, KeyA: -1, ArrowRight: 1, KeyD: 1 }[e.code] || 0);
        box.addEventListener('keydown', e => { if (phase === 'play' && side(e)) { keys = side(e); e.preventDefault(); } });
        box.addEventListener('keyup', e => { if (side(e) && side(e) === keys) keys = 0; });
        const playing = () => ['ask', 'count', 'play', 'pause', 'sent'].includes(phase);
        box.addEventListener('cancel', e => { if (playing()) { e.preventDefault(); pause(); } });
        box.addEventListener('click', e => { if (e.target === box && !playing()) box.close(); });
        box.addEventListener('close', () => {  // some browsers close it at the second Escape, whatever the page says
            o.cover(false);
            if (phase === 'pause') finish(0);
            else if (!playing()) phase = 'home';
        });
        document.addEventListener('visibilitychange', () => { if (document.hidden) pause(); });
        window.addEventListener('blur', () => { keys = 0; });
        window.addEventListener('pagehide', () => { if (['count', 'play', 'pause'].includes(phase)) { phase = 'done'; o.leave(free); } });
        window.addEventListener('resize', () => { if (box.open && w) { place(); fit(); render(); } });
        window.addEventListener('scroll', () => { if (box.open) box.style.top = Math.max(0, o.stage().getBoundingClientRect().top) + 'px'; }, { passive: true });
        // The page behind stays where it is
        box.addEventListener('wheel', e => { if (over.hidden || over.scrollHeight <= over.clientHeight) e.preventDefault(); }, { passive: false });
        return {
            open() {
                if (box.open || !o.honey()) return;
                const stage = o.stage(), r = stage.getBoundingClientRect();
                if (r.top < 0 || r.bottom > innerHeight) stage.scrollIntoView({ behavior: 'instant', block: r.height > innerHeight ? 'start' : 'nearest' });
                place();
                o.cover(true);
                box.showModal();
                tar = false;
                paint();
                w = w && !playing() ? world(o.honey().play) : w || world(o.honey().play);
                bigScore = 0; pops = [];
                fit(); render(); shownBar = ''; bar();
                home();
            },
            close() { if (box.open) { phase = 'home'; box.close(); } },
            playing,
        };
    };
})();
