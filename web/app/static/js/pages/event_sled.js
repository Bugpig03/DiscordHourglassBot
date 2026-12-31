/* The New Year sled: a small game every 75 minutes (opened by event_christmas.js, rules of the reward in app/events/christmas.py).
   An elf slides down on their own; one button jumps, held down it jumps higher. Things to jump over, fireworks to pick up.
   sledWorld() holds the rules alone, without any drawing; sled() is the window; fireworks() fires over the village what was brought back. */
(function () {
    'use strict';
    window.HG = window.HG || {};
    const T = (fr, en, vars) => HG.tr(fr, en, vars);
    const PAL = { W: '#f4f8ff', w: '#c9dcf2', K: '#1b1b24', O: '#f97316', R: '#e5483a', r: '#a8322a', G: '#2fae62', g: '#1f7a45', Y: '#f5c542', y: '#c99a2e', B: '#7a4a2a', b: '#a8683c',
        S: '#f2c39b', s: '#d79a72', L: '#6fb6ff', P: '#ff8ad8', C: '#9fe7ff', F: '#ffd27a', D: '#3b2a1a', N: '#26324d', U: '#59617a', u: '#8f9ab8' };
    const ART = {
        elf: ['..YY...........', '.YYYRR.........', '..YRRRRR.......', '....RRRRRR.....', '...rRRRRRRR....', '...WWWWWWWWW...', '...SSSSSSSSS...', '..SSSSKSSKSS...', '..sSSSKSSKSSS..', '...SPSSSSSPS...', '....SSSSSSS....', '....WWRRWWR....', '...GGGGGGG.....', '..GGGGGGGGGSS..', '..gGGGYGGGSS...', '..gGGGGGGGGG...', '...ggGGGGGGKKK.', '....ggggGGGKKK.'],
        elfUp: ['..YY...........', '.YYYRR.........', '..YRRRRR.......', '....RRRRRR.....', '...rRRRRRRR..S.', '...WWWWWWWWW.SS', 'SS.SSSSSSSSS.G.', '.GSSSSKSSKSS.G.', '.GsSSSKSSKSSGG.', '.GGSPSSRRSPSG..', '..GGSSSSSSSG...', '....WWRRWWR....', '...GGGGGGG.....', '...GGGGGGGG....', '..gGGGYGGG.....', '..gGGGGGGGGG...', '...ggGGGGGGKKK.', '....ggggGGGKKK.'],
        sled: ['.........................RR.', 'R.......................RR..', 'RR.....................RR...', 'RRRRRRRRRRRRRRRRRRRRRRRRR...', '.RYYRRRRRRYYRRRRRRRYYRRR....', '..rrrrrrrrrrrrrrrrrrrrr....y', '....y........y.......y....yy', 'YYYYYYYYYYYYYYYYYYYYYYYYYYy.'],
        house: ['................BBB.....', '................BBB.....', '......WWWWWWWWWWWWWW....', '.....WWWWWWWWWWWWWWWW...', '....WWWWWWWWWWWWWWWWWW..', '...WWWWWWWWWWWWWWWWWWWW.', '..WWWWWWWWWWWWWWWWWWWWWW', '..w.wwBww.wwBBww.wBwww.w', '...BbbbbbbbbbbbbbbbbbB..', '...BbFFFbbbbbbbbbFFFbB..', '...BbFYFbbbRRRbbbFYFbB..', '...BbFFFbbRrrrRbbFFFbB..', '...BbbbbbbRrrrRbbbbbbB..', '...BbbbbbbRrYrRbbbbbbB..', '...BbbbbbbRrrrRbbbbbbB..', '..WWWWbbbbRrrrRbbbWWWWW.'],
        snowman: ['.....KKKKKK.....', '.....KKKKKK.....', '.....RRRRRR.....', '...KKKKKKKKKK...', '.....WWWWWW.....', '....WWKWWKWW....', '....WWWOOOWW....', '....WWWWWWWw....', '...RRRRRRRRRR...', '...RRRRRRRRRr...', 'B...WWWWrRWW...B', '.B.WWWKWrRWWw.B.', '..BWWWWWWWWWwB..', '..WWWWWKWWWWww..', '..WWWWWWWWWWww..', '..WWWWWKWWWwww..', '...WWWWWWWwww...'],
        rock: ['.........WWWWWW.........', '......wWWWWWWWWWw.......', '.....WWWWWWWwWWWUU......', '....uWWWuuWWuuWUUUUU....', '...uuuWuuuuuuuUUUUUUU...', '..uuuuuuuuUuuuUUUUUUUU..', '..uuuUuuuuuUuuUUUNUUUU..', '.uuuuuUuuuuuuUUUUUNUUUU.', '.uuuuuuUuuuuuUUUUUUNUUU.', '.uuUuuuuuuuuUUUUUUUUUUN.', 'uuuuuuuuuUuuUUUNUUUUUNNN', 'uuuuuUuuuuUUUUUUNUUUNNNN', 'uUuuuuuuUUUUUUUUUUUNNNNN', 'UUUUUUUUUUUUUUUUNNNNNNNN'],
        log: ['....WWWWWWWWWWWWWWWWWWWWW...', '..WWWWWWwWWWWWWWwWWWWWWWWWB.', '.bbbbWWWbbBWWWWbbbbWWWbbBBBB', 'bFFFFbbbbbbbBbbbbbbbbBbbbBBB', 'bFbbFbBbbbbbbbbbbBbbbbbbbBBB', 'bFbFFbbbbbBbbbbbbbbbbbBbbBBB', 'bFFFFbbBbbbbbbbBbbbbbbbbbBBB', '.bbbbBBBBBBBBBBBBBBBBBBBBBB.', '..BBB...BBB......BBB...BBB..'],
        fir: ['........W........', '.......WWG.......', '.......WGg.......', '......WGGGg......', '.....WWGGGgg.....', '.......GGg.......', '.....WGGGGgg.....', '....WGGGGGggg....', '...WWGGGGGGggg...', '.....GGGGGgg.....', '...WWGGGGGGggg...', '..WGGGGGGGGgggg..', '.WWGGGGGGGGggggg.', '.......bBB.......', '.......bBB.......'],
        fence: ['.RR................RR.', 'RRRR..............RRRR', 'WWRRRRWWWWRRRRWWWWRRRR', 'RWWWWRRRRWWWWRRRRWWWWR', 'RRWWWWRRRRWWWWRRRRWWWW', '.RR................WW.', '.WW................RR.', '.RRWWWWRRRRWWWWRRRRWW.', '.WWWRRRRWWWWRRRRWWWRR.', '.WW................WW.', '.RR................RR.'],
        bird: ['.RR..........RR.', '.RrRR......RRrR.', '..RrrRR..RRrrR..', '...RrrrRRrrrR...', '....RrRRRRrR....', '..KRRRRRRRRr....', 'OORKRWWWRRRrrr..', '..RRWWWWWRRrrrrr', '...WWWWWWRrr.rr.', '....WWWWWrr.....', '.....WWWW.......'],
        bird2: ['................', '................', '....RRRR........', '...RRRRRRR......', '..KRRRRRRRr.....', 'OORKRRrrrRRrrr..', '..RRWRrrrrRrrrrr', '...WWWRrrrrr.rr.', '....WWWRrrrR....', '.....WWWRrrR....', '.........RR.....'],
        rocket: ['..R..', '.RRR.', '.WWW.', '.RRR.', '.WWW.', '.RRR.', 'rR.Rr', '..b..', '..b..', '..b..'],
        gold: ['..Y..', '.YYY.', '.FFF.', '.YYY.', '.FFF.', '.YYY.', 'yY.Yy', '..b..', '..b..', '..b..'],
    };
    const COLORS = ['#e5483a', '#2fae62', '#6fb6ff', '#ff8ad8', '#f5c542'];  // of the fireworks to pick up
    const HUES = [['#ffd27a', '#fff3b8'], ['#ff6f7d', '#ffd0d4'], ['#8fe3ff', '#ffffff'], ['#7ff0a8', '#eafff2'], ['#ff8ad8', '#ffe0f6'], ['#b79bff', '#efe8ff']];  // and of their sparks

    // ---- The rules. Unit: one drawn pixel. up: height of the sled above the snow ----
    const MOST = 4, STREAK = 8;       // things passed in a row for one × more, up to ×4
    const GOLD = 3;                   // worth of a golden firework
    const JUMP = 265, HOLD = 0.2, SOFT = 0.42, G = 1080;  // held down, the first HOLD seconds of a jump weigh less
    const KINDS = { rock: [24, 14], log: [28, 9], snowman: [14, 16], fir: [17, 13], fence: [22, 10], bird: [16, 11] };  // width, height
    // The pictures as they are drawn, for what touches what: the sled with its elf around its middle, and each thing
    const cells = (rows, x0, y0) => rows.flatMap((r, y) => [...r].flatMap((c, x) => (c === '.' ? [] : [[x + x0 + 0.5, y + y0 + 0.5]])));
    const [BODY, FLYING] = [ART.elf, ART.elfUp].map(elf => [...cells(elf, -6, -14), ...cells(ART.sled, -14, 1)]);
    const lean = w => (w.up > 0 ? Math.max(-0.22, Math.min(0.2, -w.vy * 0.0009)) : 0);  // nose up, then nose down
    function world(seconds, random = Math.random) {
        const R = (a, b) => a + (b - a) * random(), pick = a => a[Math.floor(random() * a.length)];
        const w = { t: 0, left: seconds, x: 0, up: 0, vy: 0, down: false, held: 0, buffer: 0, slow: 1, safe: 0, rockets: 0, mult: 1, streak: 0, best: 0, crashes: 0,
            things: [], items: [], marks: [], events: [], over: false };
        w.height = x => x * 0.31 + 7 * Math.sin(x * 0.0062) + 4 * Math.sin(x * 0.0157 + 1);
        w.slope = x => Math.atan(0.31 + 0.0434 * Math.cos(x * 0.0062) + 0.0628 * Math.cos(x * 0.0157 + 1));
        // Faster and faster along the way
        const pace = x => Math.min(425, Math.sqrt(225 * 225 + 18 * Math.max(0, x)));
        w.speed = () => pace(w.x) * w.slow;
        let was = false, next = 400, n = 0, town = 3300;
        const rocket = (x, up, gold) => w.items.push({ x, up, gold: !!gold, c: Math.floor(random() * 5) });
        w.grow = () => {
            while (next < w.x + 1200) {
                const v = pace(next), h = Math.min(1, next / 5000);
                n++;
                if (next > town) {  // a village on the way: nothing to jump over
                    town += 3600;
                    w.marks.push({ x: next + 60 });
                    for (let i = 0; i < 5; i++) rocket(next + i * 45, 9);
                    next += 250;
                    continue;
                }
                const kinds = n < 3 ? ['rock'] : ['log', 'rock', 'snowman', 'fir', 'fence'];
                let caught = 0, k = n > 3 && random() < 0.42 && !was ? 'hole' : pick(kinds), wide;
                was = k === 'hole' && random() < 0.7;
                if (n > 4 && k !== 'hole' && random() < 0.28) k = 'bird';
                if (k === 'hole') {
                    wide = v * R(0.38, 0.48 + 0.1 * h);
                    w.things.push({ x: next, w: wide, h: 0, k });
                } else {
                    // A row of them: a long jump. Or a bird just behind: a short one
                    const trap = n > 5 && k !== 'bird' && random() < 0.35, more = n > 5 && k !== 'bird' && k !== 'fence' && !trap && random() < 0.35 + 0.4 * h ? Math.max(1, Math.round(v * R(0.15, 0.33) / 15) - 1) : 0;
                    wide = KINDS[k][0];
                    w.things.push({ x: next, w: wide, h: KINDS[k][1], k, up: k === 'bird' ? 30 : 0 });
                    for (let i = 0; i < more; i++) {
                        const s = i % 2 ? 'fir' : 'snowman';
                        w.things.push({ x: next + wide + 1, w: KINDS[s][0], h: KINDS[s][1], k: s });
                        wide += 1 + KINDS[s][0];
                    }
                    if (trap) caught = next + wide / 2 + v * 0.29 + 9;
                }
                const mid = next + wide / 2, air = random();
                if (caught) w.things.push({ x: caught, w: KINDS.bird[0], h: KINDS.bird[1], k: 'bird', up: 30 });
                if (k !== 'bird' && air < 0.65) {
                    if (air < 0.16) for (let i = -1; i < 2; i++) rocket(mid + i * v * 0.12, 38 - Math.abs(i) * 9);
                    else rocket(mid, 38);
                }
                if (air > 0.86 && !caught) rocket(mid, 56, true);  // a golden one: only a long press goes that high
                const rest = v * (0.67 + 0.1 * (1 - h) + R(0, 0.22));
                if (random() < 0.75) {
                    const c = random() < 0.35 ? 3 : 2, a = next + wide + v * 0.42;
                    for (let i = 0; i < c; i++) if (a + i * 24 < next + wide + rest - v * 0.2) rocket(a + i * 24, 9);
                }
                next += wide + rest;
            }
            const near = o => o.x > w.x - 420;
            for (const l of ['things', 'items', 'marks']) if (w[l].length && !near(w[l][0])) w[l] = w[l].filter(near);
        };
        // The slope and the empty corners of the pictures leave room around a thing: only a picture that touches the other counts
        const touches = o => {
            const rows = ART[o.k], tilt = w.slope(w.x) + lean(w), c = Math.cos(tilt), s = Math.sin(tilt), mid = o.x + o.w / 2;
            const left = mid - rows[0].length / 2, top = w.height(mid) + (o.up ? -o.up : 3) - rows.length, y0 = w.height(w.x) - w.up - 8;
            return (w.up > 0 ? FLYING : BODY).some(([x, y]) => {
                const row = rows[Math.floor(y0 + x * s + y * c - top)], cell = row && row[Math.floor(w.x + x * c - y * s - left)];
                return cell && cell !== '.';
            });
        };
        w.press = () => { w.down = true; w.buffer = 0.13; };
        w.release = () => { w.down = false; };
        const hurt = o => {
            o.hit = true;
            w.crashes++;
            const had = w.mult;  // the streak is lost, never the fireworks
            w.mult = 1; w.streak = 0; w.safe = 1.3; w.slow = 0.6;
            w.events.push({ type: 'hurt', o, had });
        };
        // In a gap: thrown back up, just far enough to land on the other side
        const rescue = o => {
            o.hit = true;
            w.slow = Math.max(w.slow, 0.8);
            const lasts = (o.x + o.w + 14 - w.x) / w.speed();
            w.up = 0.01; w.vy = G * lasts / 2; w.held = 9; w.buffer = 0;
        };
        w.step = dt => {
            if (w.over) return;
            w.t += dt; w.left -= dt;
            if (w.left <= 0) { w.left = 0; w.over = true; return; }
            w.buffer -= dt;
            if (w.safe > 0) w.safe -= dt;
            w.slow = Math.min(1, w.slow + dt * 0.6);
            w.x += w.speed() * dt;
            if (w.up <= 0 && w.buffer > 0) { w.vy = JUMP; w.up = 0.01; w.held = 0; w.buffer = 0; w.events.push({ type: 'jump' }); }
            if (w.up > 0) {
                w.held += dt;
                if (!w.down) w.held = 9;
                w.vy -= G * (w.vy > 0 && w.held < HOLD ? SOFT : 1) * dt;
                w.up += w.vy * dt;
                if (w.up <= 0) { w.up = 0; w.events.push({ type: 'land', hard: -w.vy }); w.vy = 0; }
            }
            // A little kinder than the picture: the sled is touched on 18 pixels, things a little less than their size. A gap only takes
            // a sled that is well over it, and what is reached while the sled blinks never hurts, even if the blinking ends on it
            for (const o of w.things) {
                if (o.done || o.hit) continue;
                const hole = o.k === 'hole', a = o.x + (hole ? 10 : 1), b = o.x + o.w - (hole ? 12 : 1);
                if (w.x + 9 < a) break;
                if (w.x - 9 < b) {
                    if (hole) { if (w.up <= 0 && w.x > a && w.x < b) { if (!(w.safe > 0)) hurt(o); rescue(o); } }
                    else if (w.safe > 0) o.spared = true;
                    else if (!o.spared && (o.up ? w.up + 19 > o.up && w.up < o.up + o.h - 2 : w.up < o.h - 2) && touches(o)) hurt(o);
                } else {
                    o.done = true;
                    w.streak++;
                    w.best = Math.max(w.best, w.streak);
                    if (w.streak % STREAK === 0 && w.mult < MOST) { w.mult++; w.events.push({ type: 'mult' }); }
                }
            }
            for (const i of w.items) {
                if (i.got || Math.abs(i.x - w.x) >= 15 || Math.abs(i.up - w.up - 9) >= 15) continue;
                i.got = true;
                w.rockets += w.mult * (i.gold ? GOLD : 1);
                w.events.push({ type: 'got', i });
            }
            for (const m of w.marks) if (!m.done && w.x > m.x) { m.done = true; w.events.push({ type: 'village' }); }
            w.grow();
        };
        w.grow();
        return w;
    }
    HG.sledWorld = world;

    // ---- Pictures, painted small: one pixel of the art is one pixel here ----
    const paint = (w, h, fn) => { const c = document.createElement('canvas'); c.width = w; c.height = h; fn(c.getContext('2d'), w, h); return c; };
    // The same, pixel by pixel: dot(x, y, '#rrggbb'). Far faster than one rectangle each
    const inks = {};
    const ink = hex => { const n = parseInt(hex.slice(1), 16); return (255 << 24 | (n & 255) << 16 | (n & 0xff00) | n >> 16) >>> 0; };
    const dots = (w, h, fn) => {
        const c = document.createElement('canvas');
        c.width = w; c.height = h;
        const q = c.getContext('2d'), data = q.createImageData(c.width, c.height), px = new Uint32Array(data.data.buffer), W = c.width, H = c.height;
        fn((x, y, hex) => { if (x >= 0 && x < W && y >= 0 && y < H) px[y * W + x] = inks[hex] || (inks[hex] = ink(hex)); });
        q.putImageData(data, 0, 0);
        return c;
    };
    const bake = (rows, swap = {}) => dots(Math.max(...rows.map(r => r.length)), rows.length, dot => rows.forEach((r, y) => [...r].forEach((ch, x) => {
        const color = swap[ch] || PAL[ch];
        if (color) dot(x, y, color);
    })));
    const rockets = () => COLORS.map(c => bake(ART.rocket, { R: c, r: c }));
    const noise = i => { const s = Math.sin(i * 127.1 + 3) * 43758.5453; return s - Math.floor(s); };
    // A dark line around what must be seen
    const edge = i => paint(i.width + 2, i.height + 1, q => {
        for (const [a, b] of [[0, 1], [2, 1], [1, 0]]) q.drawImage(i, a, b);
        q.globalCompositeOperation = 'source-in'; q.fillStyle = '#1b2447'; q.fillRect(0, 0, 99, 99);
        q.globalCompositeOperation = 'source-over'; q.drawImage(i, 1, 1);
    });
    const dim = (i, a) => paint(i.width, i.height, q => { q.drawImage(i, 0, 0); q.globalCompositeOperation = 'source-atop'; q.globalAlpha = a; q.fillStyle = '#22335f'; q.fillRect(0, 0, 99, 99); });
    // Mountains with a lit face, a face in the shade and a cap of snow; the picture repeats sideways
    const range = (W, H, peaks, col, seed) => dots(W, H, dot => {
        const list = [];
        for (let i = 0; i < peaks; i++) list.push({ x: (i + 0.2 + 0.6 * noise(seed + i)) * W / peaks, h: H * (0.5 + 0.48 * noise(seed + i + 40)), k: 0.72 + 0.5 * noise(seed + i + 80), s: seed + i * 17 });
        list.sort((a, b) => b.h - a.h);
        for (const p of list) for (let y = 0; y < p.h; y++) {
            const half = Math.round(y * p.k + noise(p.s + y >> 2) * 2), top = Math.round(H - p.h + y), ridge = Math.round(Math.sin(y * 0.16 + p.s) * 2.5 + (noise(p.s + (y >> 2)) - 0.5) * 5 - y * 0.1);
            for (let x = -half; x <= half; x++) {
                const lit = x < ridge, cap = p.h * 0.3 + 7 * Math.abs(((x + p.s * 3) % 12 + 12) % 12 - 6) / 3 - (lit ? 0 : 4);
                const snow = y < cap || (lit && y < p.h * 0.72 && noise(p.s + (x >> 1) * 7 + (y >> 1) * 13) > 0.9);
                dot(((Math.round(p.x) + x) % W + W) % W, top, snow ? (lit ? col[0] : col[1]) : (lit ? col[2] : col[3]));
            }
        }
        // Haze at the foot
        for (let y = 0; y < H * 0.5; y++) for (let x = 0; x < W; x++) {
            const t = y / (H * 0.5);
            if (t * t > ((x & 1) * 2 + (y & 1) * 3 + ((x >> 1 & 1) + (y >> 1 & 1)) * 0.5) / 6.5 + 0.06) dot(x, Math.round(H * 0.5) + y, col[4]);
        }
    });
    const pines = (W, H, col, seed) => dots(W, H, dot => {
        for (let i = 0; i < W / 7; i++) {
            const x = i * 7 + noise(seed + i) * 5 | 0, tall = 20 + noise(seed + i + 9) * 26 | 0, y0 = H - 12 - tall + 6 * Math.sin(i * 0.35) | 0;
            for (let y = 0; y < tall + 20; y++) {
                const half = y < tall ? Math.min(8, 1 + ((y % 8) * 0.55 + y * 0.13) | 0) : 0;
                for (let d = -half; d <= half; d++) dot(((x + d) % W + W) % W, y0 + y, y % 8 === 7 && d <= -half + 2 && half > 2 ? col[2] : d > half * 0.3 ? col[1] : col[0]);
            }
        }
        for (let y = H - 13; y < H; y++) for (let x = 0; x < W; x++) dot(x, y, col[0]);
    });
    const SNOW = [[0, '#ffffff'], [3, '#eef4fc'], [13, '#d7e4f4'], [30, '#b7cdea'], [56, '#8facd8'], [92, '#6a86bd'], [140, '#4b639c'], [200, '#374b80']];
    // The forest behind: its own slope, gentler than the track, tops of every height. Painted once in long pieces, then only slid
    const LINE = 0.17, LONG = 420, EDGE = 24, PIECE = 64;
    const ROWS = [{ f: 0.3, up: 20, col: ['#30457a', '#283b6b', '#7f97c9'], tall: [20, 30], seed: 3 }, { f: 0.5, up: 0, col: ['#1f3160', '#182750', '#8ea6d2'], tall: [16, 40], seed: 31 }];
    const rough = (x, s) => {  // flat steps and short banks, the same at both ends
        const v = k => noise(((k % 14) + 14) % 14 + s * 9) * 15, k = Math.floor(x / 30), t = x / 30 - k;
        return v(k) + (v(k + 1) - v(k)) * Math.min(1, Math.max(0, (t - 0.3) * 2.5));
    };
    const forest = (r, kind, houses) => paint(LONG + EDGE * 2, Math.ceil(LONG * LINE) + 240, q => {
        const y = x => Math.round(64 + x * LINE + rough(x, r.seed));
        for (let x = 0; x < LONG; x++) {
            const a = y(x);
            q.fillStyle = r.col[2]; q.globalAlpha = 0.35; q.fillRect(x + EDGE, a, 1, 1);
            q.globalAlpha = 1; q.fillStyle = r.col[1]; q.fillRect(x + EDGE, a + 1, 1, 400);
        }
        for (let x = 4, i = 0; x < LONG; i++) {
            const n = noise(r.seed + i + kind * 50), t = r.tall[0] + (r.tall[1] - r.tall[0]) * n * n * 1.15 | 0, Y = y(x) + 3;
            if (!(houses && x > 120 && x < 300) && noise(i * 3 + kind + r.seed) > 0.12) for (let k = 0; k < t; k++) {
                const half = Math.min(9, 1 + ((k % 7) * 0.5 + k * 0.15) | 0);
                const X = EDGE + (x | 0), dark = Math.floor(half * 0.3) + 1, cap = k % 7 === 6 && half > 2 ? 3 : 0;  // lit side, dark side, snow
                if (cap) { q.globalAlpha = 0.6; q.fillStyle = r.col[2]; q.fillRect(X - half, Y - t + k, cap, 1); q.globalAlpha = 1; }
                q.fillStyle = r.col[0]; q.fillRect(X - half + cap, Y - t + k, dark + half - cap, 1);
                q.fillStyle = r.col[1]; q.fillRect(X + dark, Y - t + k, half + 1 - dark, 1);
            }
            x += 5 + noise(i + r.seed * 2 + kind) * 13;
        }
        q.globalAlpha = 1;
        if (houses) [140, 178, 214, 256, 286].forEach((x, i) => {
            const im = houses[i % 2], X = EDGE + x, Y = y(x) + 3;
            q.fillStyle = '#ffd27a'; q.globalAlpha = 0.09;
            for (let k = -15; k <= 15; k++) { const m = Math.sqrt(228 - k * k) | 0; q.fillRect(X - m, Y - 7 + k, m * 2, 1); }
            q.globalAlpha = 1; q.drawImage(im, X - (im.width >> 1), Y - im.height);
        });
    });

    // o: what the page of the game gives (sounds, server, where to draw): see event_christmas.js
    HG.sled = function (o) {
        const esc = HG.esc, fmt = new Intl.NumberFormat(HG.locale || document.documentElement.lang || 'fr');
        const box = document.createElement('dialog');
        box.className = 'xm-honey xm-sled';
        box.setAttribute('aria-label', T('La luge du Nouvel An', 'The New Year sled'));
        box.dataset.cutSkip = '';
        box.innerHTML = `<div class="xm-honey-bar"><b class="xm-honey-time"></b><span class="xm-honey-goal"><i></i><em></em></span><b class="xm-honey-score"></b></div>
            <div class="xm-honey-stage"><canvas></canvas><b class="xm-sled-mult" hidden></b><b class="xm-sled-note" aria-live="polite"></b><div class="xm-honey-over"></div></div>`;
        document.body.appendChild(box);
        const find = s => box.querySelector(s), canvas = find('canvas'), screenG = canvas.getContext('2d', { alpha: false }), over = find('.xm-honey-over'), field = find('.xm-honey-stage');
        const low = document.createElement('canvas'), lowG = low.getContext('2d');
        let g = lowG, IMG = null, woods = null, calm = false;
        let W = 400, H = 240, S = 3, w = null, phase = 'home', cx = 0, cy = 0, clock = 0, poor = false, skyAt = -1, sized = '';
        let shake = 0, tilt = 0, sink = 0, sinkV = 0, hop = 0, glow = 0, glowColor = '#fff', bits = [], shells = [], later = [], flakes = [], trail = [], layers = [], sky = null;
        const pieces = new Map();

        // The pictures, made once, step by step while the page has nothing to do (warm()); at the latest on opening
        const steps = [() => {
            IMG = {};
            for (const k in ART) IMG[k] = bake(ART[k]);
            IMG.rockets = rockets();
            IMG.rock = bake(ART.rock, { u: '#7a7f96', U: '#4d5268', N: '#2b2f42' });
            for (const k of ['rock', 'log', 'fir', 'snowman', 'fence', 'bird', 'bird2']) IMG[k] = edge(IMG[k]);
            const houses = [dim(IMG.house, 0.3), dim(bake(ART.house, { b: '#8a5a7a', B: '#5f3a58', R: '#2fae62', r: '#1f7a45' }), 0.3)];
            woods = ROWS.map(() => []);
            ROWS.forEach((r, n) => [0, 1, 2].forEach(k => steps.push(() => { woods[n][k] = forest(r, k, n && k === 2 ? houses : null); })));
            ['rocket', 'gold', 'bird', 'fir', 'rock'].forEach(name => steps.push(() => icon(name)));
            IMG.halo = paint(22, 22, q => { q.fillStyle = 'rgba(255,210,122,.22)'; for (let k = -10; k <= 10; k += 2) { const m = Math.sqrt(110 - k * k) | 0; q.fillRect(11 - m, 11 + k - 1, m * 2, 2); } });
        }];
        const warm = () => { const step = steps.shift(); if (step) step(); return steps.length > 0; };
        // Drawn small, then enlarged by a whole number: sharp pixels on every screen
        function fit() {
            const wide = field.clientWidth, tall = field.clientHeight;
            if (!wide || !tall) return;
            const d = o.calm() ? 1 : Math.min(3, window.devicePixelRatio || 1), pw = wide * d, ph = tall * d;
            S = Math.max(1, Math.round(Math.min(pw / (wide < tall ? 270 : 430), ph / 215)));
            pieces.clear(); skyAt = -1;
            if (sized === [pw, ph, calm].join()) return;  // the scenery is there already
            sized = [pw, ph, calm].join();
            W = Math.ceil(pw / S); H = Math.ceil(ph / S);
            low.width = W; low.height = H;
            canvas.width = W * S; canvas.height = H * S;
            canvas.style.width = W * S / d + 'px'; canvas.style.height = H * S / d + 'px';
            const high = Math.min(150, H * 0.46 | 0);
            // Every shade of the night, from the top to the horizon: 6 between two colors
            const c = [[10, 14, 38], [16, 24, 60], [28, 40, 92], [52, 62, 122], [92, 84, 146]];
            const night = c.slice(1).map((to, i) => [0, 1, 2, 3, 4, 5].map(m => '#' + c[i].map((v, k) => Math.round(v + (to[k] - v) * m / 5).toString(16).padStart(2, '0')).join('')));
            const dusk = dots(W, H, dot => {
                for (let y = 0; y < H; y += 2) for (let x = 0; x < W; x += 2) {
                    const t = Math.max(0, Math.min(3.99, y / (H * 0.72) * 4 + (((x >> 1) & 1) * 2 + ((y >> 1) & 1)) * 0.13 - 0.2)), i = t | 0, shade = night[i][Math.round((t - i) * 5)];
                    dot(x, y, shade); dot(x + 1, y, shade); dot(x, y + 1, shade); dot(x + 1, y + 1, shade);
                }
            });
            sky = paint(W, H, q => {
                q.drawImage(dusk, 0, 0);
                for (let i = 0; i < W * H / 900; i++) {
                    const x = noise(i) * W | 0, y = noise(i + 500) * H * 0.6 | 0;
                    q.fillStyle = i % 7 ? 'rgba(255,255,255,.55)' : '#ffe9a8'; q.fillRect(x, y, 1, 1);
                    if (i % 23 === 0) { q.fillStyle = 'rgba(255,255,255,.4)'; q.fillRect(x - 1, y, 3, 1); q.fillRect(x, y - 1, 1, 3); }
                }
                const mx = W * 0.8 | 0, my = Math.max(38, H * 0.17) | 0;
                for (let y = -11; y <= 11; y++) for (let x = -11; x <= 11; x++) if (x * x + y * y <= 121 && (x + 6) ** 2 + (y + 3) ** 2 > 95) { q.fillStyle = (x * 7 + y * 3) % 11 === 0 ? '#c9dcf2' : '#f4f8ff'; q.fillRect(mx + x, my + y, 1, 1); }
            });
            layers = [{ img: range(700, high, 6, ['#8f9ad0', '#5f6aa6', '#4a5590', '#39437a', '#4a5492'], 11), f: 0.04, base: 0.72 },
                { img: range(620, Math.round(high * 0.72), 6, ['#c3cdf0', '#7f8cc4', '#46538f', '#2f3a6e', '#33407a'], 77), f: 0.11, base: 0.8 },
                { img: pines(560, 60, ['#1d3358', '#152646', '#8ea6d2'], 5), f: 0.26, base: 0.86 }];
            flakes = [...Array(calm ? 20 : Math.min(90, W * H / 1100 | 0))].map((_, i) => ({ x: noise(i) * W, y: noise(i + 7) * H, z: 0.4 + noise(i + 3) * 1.1 }));
        }
        const keep = (l, f) => { let n = 0; for (let i = 0; i < l.length; i++) if (f(l[i])) l[n++] = l[i]; l.length = n; };
        const bit = b => { if (bits.length < 260) bits.push({ life: 0.5, max: 0.5, s: 1, vx: 0, vy: 0, grav: 300, ...b }); };
        const spray = (x, y, n, c, p = 60) => {
            for (let i = 0; i < (calm ? n / 3 | 0 : n); i++) bit({ x: x + (Math.random() - 0.5) * 8, y, vx: (Math.random() - 0.7) * p, vy: -Math.random() * p * 1.1, c: c || (i % 3 ? '#ffffff' : '#c9dcf2'), s: Math.random() < 0.3 ? 2 : 1, life: 0.35 + Math.random() * 0.3 });
        };
        function burst(s) {
            const n = calm ? 16 : 44, kind = Math.random();
            for (let i = 0; i < n; i++) {
                const a = i / n * 6.283, v = kind < 0.35 ? 52 : kind < 0.6 ? (i % 2 ? 56 : 30) : 16 + 44 * Math.random();
                bits.push({ x: s.x, y: s.y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, life: 1.5, max: 1.5, c: s.hue[0], c2: s.hue[1], sky: true, s: 1 });
            }
            glow = 0.5; glowColor = s.hue[0];
            o.boom();
        }
        const put = (img, x, y) => g.drawImage(img, Math.round(x - img.width / 2), Math.round(y - img.height));
        function camera(x) { cx = x - W * (W < H ? 0.14 : 0.22); cy = w.height(x + 60) - H * (H > W ? 0.62 : 0.68); }
        function second() {
            const y0 = H * (H > W ? 0.62 : 0.68) - (W * (W < H ? 0.14 : 0.22) + 60) * 0.31 - 22;
            ROWS.forEach((r, n) => {
                const bx = cx * r.f, towns = n ? w.marks.map(m => Math.floor((m.x * r.f + W * 0.4) / LONG)) : [];
                for (let k = Math.floor((bx - EDGE) / LONG); k * LONG < bx + W + EDGE; k++) {
                    const im = woods[n][towns.includes(k) ? 2 : ((k % 2) + 2) % 2], x = k * LONG - bx, y = y0 - r.up - 64 + x * LINE;
                    screenG.drawImage(im, Math.round((x - EDGE) * S), Math.round(y * S), im.width * S, im.height * S);
                }
            });
        }
        // The snow of the track, painted once in pieces
        function piece(k) {
            let c = pieces.get(k);
            if (c) return c;
            const x0 = k * PIECE, deep = Math.ceil(H * 0.5) + 100, holes = w.things.filter(t => t.k === 'hole' && t.x < x0 + PIECE && t.x + t.w > x0);
            let top = 1e9;
            for (let i = 0; i < PIECE; i++) top = Math.min(top, Math.round(w.height(x0 + i)));
            c = { top, img: paint(PIECE, deep, q => {
                for (let sx = 0; sx < PIECE; sx++) {
                    const x = x0 + sx, hole = holes.find(t => x >= t.x && x < t.x + t.w), y = Math.round(w.height(x)) - top, k1 = noise(x), k2 = noise(x >> 2);
                    if (hole) {
                        const e = Math.min(x - hole.x, hole.x + hole.w - 1 - x), from = y + 2 + Math.round(Math.min(8, e) * 0.6);
                        q.fillStyle = '#2c3865'; q.fillRect(sx, from, 1, deep);
                        if (e > 1) { q.fillStyle = '#111a3a'; q.fillRect(sx, from + 2, 1, deep); } else { q.fillStyle = '#5a72ab'; q.fillRect(sx, y + 2, 1, deep); }
                        continue;
                    }
                    SNOW.forEach(([down, color], i) => { q.fillStyle = color; q.fillRect(sx, y + down + (i > 1 ? Math.round(k2 * 5 + k1 * 3) : 0), 1, deep); });
                    if (k1 > 0.965) { q.fillStyle = '#ffffff'; q.fillRect(sx, y + 8 + (k2 * 22 | 0), 1, 1); }
                }
            }) };
            pieces.set(k, c);
            if (pieces.size > 24) pieces.delete(pieces.keys().next().value);
            return c;
        }
        function aurora() {
            for (let x = 0; x < W; x += 3) {
                const y = H * 0.12 + Math.abs(((x + clock * 3) * 0.011) % 2 - 1) * H * 0.09 + Math.sin(x * 0.03 + clock * 0.3) * 4, h = H * 0.13 + Math.sin(x * 0.05 - clock * 0.4) * 5;
                const m = Math.max(0, Math.min(1, x / W * 2 - 0.5)), c = [70 + 80 * m | 0, 190 - 80 * m | 0, 160 + 40 * m | 0];
                for (let i = 0; i < 4; i++) { g.fillStyle = `rgba(${c},${[0.10, 0.22, 0.16, 0.07][i]})`; g.fillRect(x, Math.round(y + h * i / 4), 3, Math.ceil(h / 4)); }
            }
        }
        function render(rest) {
            const RX = w.x + rest * w.speed(), UP = w.up > 0 ? Math.max(0, w.up + w.vy * rest) : w.up, b = screenG;
            camera(RX);
            const ox = Math.floor(cx), oy = Math.floor(cy), fx = (cx - ox) * S, fy = (cy - oy) * S;
            if (skyAt < 0 || (!poor && !calm && Math.abs(clock - skyAt) > 0.1)) { skyAt = clock; g = lowG; g.setTransform(1, 0, 0, 1, 0, 0); g.drawImage(sky, 0, 0); aurora(); }
            b.setTransform(1, 0, 0, 1, 0, 0); b.imageSmoothingEnabled = false; b.drawImage(low, 0, 0, W * S, H * S);
            g = b; g.setTransform(S, 0, 0, S, 0, 0);
            bits.forEach(p => {
                if (!p.sky) return;
                const t = p.life / p.max, l = t > 0.5 ? 2 : 1;
                if (t < 0.35 && Math.random() < 0.5) return;
                g.fillStyle = t > 0.75 ? p.c2 : p.c; g.globalAlpha = Math.min(1, t * 1.8); g.fillRect(p.x | 0, p.y | 0, l, l);
                if (t > 0.45) { g.globalAlpha *= 0.4; g.fillRect((p.x - p.vx * 0.07) | 0, (p.y - p.vy * 0.07) | 0, 1, 1); }
            });
            g.globalAlpha = 1;
            shells.forEach(s => { g.fillStyle = '#fff3b8'; g.fillRect(s.x | 0, s.y | 0, 1, 3); g.fillStyle = '#c99a2e'; g.fillRect(s.x | 0, (s.y | 0) + 3, 1, 5); });
            b.setTransform(1, 0, 0, 1, 0, 0);
            for (const l of layers) { const y = Math.round(H * l.base - l.img.height); for (let x = -(cx * l.f % l.img.width); x < W; x += l.img.width) b.drawImage(l.img, Math.round(x * S), y * S, l.img.width * S, l.img.height * S); }
            if (glow > 0) { b.globalAlpha = glow * 0.16; b.fillStyle = glowColor; b.fillRect(0, 0, W * S, H * S); b.globalAlpha = 1; }
            second();
            const sh = shake > 0 && !calm ? Math.sin(shake * 70) * 5 * shake * S : 0, fX = Math.round(fx - sh), fY = Math.round(fy);
            for (let k = Math.floor(ox / PIECE); k * PIECE < ox + W + 2; k++) { const c = piece(k); b.drawImage(c.img, (k * PIECE - ox) * S - fX, (c.top - oy) * S - fY, PIECE * S, c.img.height * S); }
            g.setTransform(S, 0, 0, S, -fX, -fY);
            trail.forEach(p => { g.fillStyle = '#a9c2e4'; g.fillRect(p.x - ox | 0, Math.round(p.y) - oy + 1, 2, 1); });
            w.things.forEach(t => {
                if (t.x > cx + W + 30 || t.x < cx - 40 || t.k === 'hole' || t.hit) return;
                const x = t.x + t.w / 2;
                put(IMG[t.k === 'bird' && Math.floor(clock * 7) % 2 ? 'bird2' : t.k], x - ox, w.height(x) - oy + (t.up ? -t.up + (calm ? 0 : Math.round(Math.sin(clock * 6))) : 3));
            });
            w.items.forEach(i => {
                if (i.got || i.x > cx + W + 12 || i.x < cx - 12) return;
                const x = i.x - ox, y = w.height(i.x) - i.up - oy + (calm ? 0 : Math.round(Math.sin(clock * 5 + i.x * 0.05) * 1.5)), f = Math.floor(clock * 8 + i.x) % 4;
                if (i.gold) put(IMG.halo, x, y + 11);
                g.fillStyle = '#fff3b8';
                if (f < 2) { g.fillRect(x - 4 + f * 8 | 0, y - 7 | 0, 1, 1); g.fillRect(x + 4 - f * 7 | 0, y + 3 | 0, 1, 1); }
                put(i.gold ? IMG.gold : IMG.rockets[i.c], x, y + 5);
            });
            bits.forEach(p => { if (p.sky) return; g.fillStyle = p.c; g.fillRect(p.x - ox | 0, p.y - oy | 0, p.s, p.s); });
            // The sled, its fireworks and the scarf in the wind
            tilt += (lean(w) - tilt) * 0.2;
            g.save();
            g.setTransform(S, 0, 0, S, 0, 0);
            if (w.safe > 0 && Math.floor(clock * 12) % 2) g.globalAlpha = 0.35;
            g.translate(RX - cx + sh / S, w.height(RX) - UP - 8 - cy + sink);
            g.rotate(w.slope(RX) + tilt + (w.safe > 0.8 && !calm ? Math.sin(clock * 26) * 0.22 : 0) + (hop > 0 && !calm ? -(1 - hop / 0.5) * 6.283 : 0));
            for (let i = 0; i < Math.min(4, Math.ceil(w.rockets / 3)); i++) g.drawImage(IMG.rockets[i], -13 + i * 3, -9 - (i % 2) * 2);
            for (let i = 0; i < 7; i++) { g.fillStyle = (i >> 1) % 2 ? '#e5483a' : '#f4f8ff'; g.fillRect(-3 - i, -5 + Math.round(Math.sin(clock * 13 - i * 0.8) * (0.4 + i * 0.22)), 1, 2); }
            g.drawImage(w.up > 0 ? IMG.elfUp : IMG.elf, -6, -14); g.drawImage(IMG.sled, -14, 1);
            g.restore();
            g.setTransform(S, 0, 0, S, 0, 0); g.fillStyle = '#ffffff';
            const fast = w.speed() > 290 && !calm;
            for (let i = poor ? flakes.length * 0.6 | 0 : 0; i < flakes.length; i++) {
                const f = flakes[i], x = ((f.x - cx * f.z * 0.7) % W + W) % W, y = ((f.y - cy * f.z * 0.5) % H + H) % H, l = fast ? Math.round(3 * f.z) : 1;
                g.globalAlpha = f.z > 1 ? 0.85 : 0.45; g.fillRect(x | 0, y | 0, l, f.z > 1.2 && l < 2 ? 2 : 1);
            }
            g.globalAlpha = 1; g.setTransform(1, 0, 0, 1, 0, 0);
        }

        // ---- What happens, seen and heard ----
        const DUST = { log: '#a8683c', fir: '#2fae62', fence: '#e5483a', rock: '#7a7f96', bird: '#e5483a' };
        function say(text) {
            const n = find('.xm-sled-note');
            n.textContent = text;
            n.classList.remove('is-on'); void n.offsetWidth; n.classList.add('is-on');
        }
        function happened(e) {
            if (e.type === 'jump') { spray(w.x - 6, w.height(w.x), 7); o.ping(440, 0.05); }
            if (e.type === 'land') { sinkV += Math.min(60, e.hard * 0.18); spray(w.x, w.height(w.x), 9); }
            if (e.type === 'mult') { say(T('Série ! ×{n}', 'Streak! ×{n}', { n: w.mult })); hop = 0.5; [523, 659, 880].forEach((f, i) => setTimeout(() => o.ping(f, 0.1), i * 70)); }
            if (e.type === 'hurt') {
                const t = e.o;
                shake = 0.4;
                o.ping(147, 0.14);
                if (t.k !== 'hole') spray(t.x + t.w / 2, w.height(t.x) - (t.up || 5), 26, DUST[t.k], 110);
                say(e.had > 1 ? T('Série perdue !', 'Streak lost!') : T('Aïe !', 'Ouch!'));
            }
            if (e.type === 'got') {
                const i = e.i;
                spray(i.x, w.height(i.x) - i.up, i.gold ? 16 : 6, i.gold ? '#f5c542' : COLORS[i.c], 50);
                o.ping(i.gold ? 1319 : [523, 587, 659, 784, 880, 1047][w.rockets % 6], i.gold ? 0.12 : 0.06);
            }
            if (e.type === 'village') for (let i = 0; i < 6; i++) later.push({ at: clock + 0.22 * i, go: () => shells.push({ x: W * (0.25 + 0.65 * Math.random()), y: H * 0.62, from: H * 0.62, to: H * (0.08 + 0.24 * Math.random()), t: 0, hue: HUES[Math.random() * HUES.length | 0] }) });
        }
        function tick(dt) {
            clock += dt;
            sinkV += (-420 * sink - 24 * sinkV) * dt;
            sink = Math.max(-2, Math.min(4, sink + sinkV * dt));
            shake = Math.max(0, shake - dt); glow = Math.max(0, glow - dt * 1.2); hop = Math.max(0, hop - dt);
            w.step(dt);
            w.events.splice(0).forEach(happened);
            if (w.up <= 0) {
                const X = w.x - 11, Y = w.height(X);
                trail.push({ x: X, y: Y });
                if (Math.random() < 0.35) bit({ x: X, y: Y - 1, vx: w.speed() * 0.55, vy: -15 - Math.random() * 45, c: Math.random() < 0.3 ? '#c9dcf2' : '#ffffff', s: Math.random() < 0.3 ? 2 : 1, life: 0.3 + Math.random() * 0.2 });
            }
            keep(trail, p => p.x > cx - 10);
            keep(later, l => l.at > clock || (l.go(), false));
            keep(shells, s => { s.t += dt / 0.8; s.y = s.from + (s.to - s.from) * (1 - (1 - Math.min(1, s.t)) ** 2); if (s.t >= 1) { burst(s); return false; } return true; });
            keep(bits, p => {
                p.life -= dt; p.x += p.vx * dt; p.y += p.vy * dt;
                if (p.sky) { p.vx *= 1 - 1.7 * dt; p.vy = p.vy * (1 - 1.7 * dt) + 20 * dt; } else p.vy += p.grav * dt;
                return p.life > 0;
            });
            flakes.forEach(f => { f.y += f.z * 16 * dt; f.x -= f.z * 5 * dt; });
        }
        const time = s => [s >= 60 ? T('{n} min', '{n} min', { n: Math.floor(s / 60) }) : '', s % 60 || !s ? T('{n} s', '{n} s', { n: s % 60 }) : ''].filter(Boolean).join(' ');
        const lasts = n => time(Math.round(Math.min(o.sled().full, n) * o.sled().shot));
        let shownBar = '', lateAt = 0;
        function bar() {
            const s = Math.ceil(w.left), text = [s, w.rockets, w.mult].join();
            if (text === shownBar) return;
            shownBar = text;
            const h = o.sled(), late = s <= 5 && phase === 'play';
            find('.xm-honey-time').textContent = T('{n} s', '{n} s', { n: s });
            find('.xm-honey-time').classList.toggle('is-late', late);
            if (late && s && s !== lateAt) { lateAt = s; o.ping(784, 0.06); }
            find('.xm-honey-score').textContent = fmt.format(w.rockets);
            find('.xm-sled-mult').textContent = '×' + w.mult;
            find('.xm-sled-mult').dataset.x = w.mult;
            if (free) { freeBar(w.rockets); return; }
            // How long the village would make more, growing with each firework
            find('.xm-honey-goal i').style.width = Math.min(1, w.rockets / h.full) * 100 + '%';
            find('.xm-honey-goal em').textContent = T('+{p} % pendant {t}', '+{p}% for {t}', { p: h.percent, t: lasts(w.rockets) });
            find('.xm-honey-goal').classList.toggle('is-done', w.rockets >= h.full);
        }
        // Steps of the same length whatever the screen; what is left of the last one only moves the picture
        let last = 0, rest = 0, slow = 16, froze = false;
        function frame(now) {
            if (phase !== 'play') return;
            const gap = now - last;
            last = now;
            rest += gap > 150 && !froze ? 0.016 : Math.min(0.1, gap / 1000);  // the page froze once: go on from what was seen, without a leap
            froze = gap > 150;
            if (gap < 200) { slow += (gap - slow) * 0.02; if (slow > 24) poor = true; }
            while (rest >= 1 / 120 && !w.over) { tick(1 / 120); rest -= 1 / 120; }
            render(w.over ? 0 : rest);
            bar();
            if (w.over) finish(w.rockets); else requestAnimationFrame(frame);
        }
        function fresh() {
            calm = o.calm();
            while (warm());
            w = world(o.sled().play);
            pieces.clear();
            bits = []; shells = []; later = []; trail = []; rest = 0; sink = sinkV = shake = glow = hop = tilt = 0; shownBar = ''; lateAt = 0;
            fit(); render(0); bar();
        }

        // ---- The screens over the slope: the same as the ones of the honey rush ----
        const button = (act, text, second_) => `<button type="button" data-act="${act}" class="${second_ ? 'is-second' : ''}">${esc(text)}</button>`;
        // The last day: as often as wanted, for the record only
        let free = false;
        const freeButton = h => (h.free ? button('free', T('Tenter le record', 'Go for the record'), true) : '');
        const freeNote = h => (h.free ? `<p class="xm-honey-free">${esc(T('Dernier jour : tente le record autant de fois que tu veux ! Sans bonus pour le village.', 'Last day: go for the record as many times as you want! No bonus for the village.'))}</p>` : '');
        const freeStop = () => T('Si tu arrêtes maintenant, cette partie ne compte pas.', 'If you stop now, this game does not count.');
        const freeBar = score => {
            const top = o.sled().best;
            find('.xm-honey-goal i').style.width = (top ? Math.min(1, score / top) : 1) * 100 + '%';
            find('.xm-honey-goal em').textContent = score > top ? T('Nouveau record !', 'New best!') : T('Ton record : {n}', 'Your best: {n}', { n: fmt.format(top) });
            find('.xm-honey-goal').classList.toggle('is-done', score > top);
        };
        function freeOver(data) {
            const won = data && data.free_won;
            phase = 'done';
            if (!won) { screen(`<p>${esc(T('Cette partie ne compte pas : elle a duré trop longtemps, ou l’événement est fini.', 'This game does not count: it took too long, or the event is over.'))}</p><div>${button('close', T('Fermer', 'Close'))}</div>`); return; }
            if (won.record) o.sled().best = won.best;
            (won.record ? [523, 659, 784, 1047] : [392]).forEach((f, i) => setTimeout(() => o.ping(f, 0.12), i * 110));
            screen(withTop(`<h2>${esc(won.record ? T('Nouveau record !', 'New best!') : T('Partie terminée', 'Game over'))}</h2>
                ${won.whole ? `<strong class="xm-honey-count">${fmt.format(won.score)}</strong>` : ''}
                ${won.record ? '' : `<p>${esc(T('Ton record : {n}', 'Your best: {n}', { n: fmt.format(won.best) }))}</p>`}
                <div>${button('free', T('Rejouer', 'Play again'))}${button('home', T('Retour', 'Back'), true)}</div>`));
            askTop();
        }
        const icons = {};
        const icon = name => icons[name] || (icons[name] = (c => `<img src="${c.toDataURL()}" width="${c.width * 3}" height="${c.height * 3}" alt="">`)(bake(ART[name])));
        let best = null, shownAt = 0;
        const scores = () => `<h3>${esc(T('Top 10 des records', 'Top 10 best scores'))}</h3>` + (!best ? '<p>…</p>' : !best.length ? `<p>${esc(T('Aucun record pour l’instant : à toi de jouer !', 'No record yet: your turn to play!'))}</p>`
            : `<ol>${best.map(p => `<li class="${p.me ? 'is-me' : ''}${p.rank > 10 ? ' is-apart' : ''}"><b>${p.rank}</b><img src="${esc(p.avatar || '/static/images/base_avatar_big.png')}" alt="" width="24" height="24" data-fallback="/static/images/base_avatar_big.png"><span>${esc(p.name)}</span>${p.owner ? o.snowman : ''}<strong>${fmt.format(p.best)}</strong></li>`).join('')}</ol>`);
        const withTop = html => `<section class="xm-honey-main">${html}</section><aside class="xm-honey-top">${scores()}</aside>`;
        function askTop() {
            o.top().then(data => {
                best = data.top || [];
                const node = find('.xm-honey-top');
                if (node) node.innerHTML = scores();
            }).catch(() => {});  // the list of before stays
        }
        function screen(html) {
            over.classList.remove('is-light');
            over.classList.toggle('has-top', html.includes('xm-honey-top'));
            find('.xm-sled-mult').hidden = !!html;
            over.innerHTML = html;
            over.hidden = !html;
            shownAt = performance.now();
            const b = over.querySelector('button:not(:disabled)');
            if (b) b.focus({ preventScroll: true }); else box.focus({ preventScroll: true });
        }
        const wait = () => (o.sled() ? Math.max(0, o.sled().until - performance.now()) / 1000 : 0);
        function home() {
            phase = 'home';
            const h = o.sled(), soon = wait();
            screen(withTop(`<h2>${esc(T('La luge du Nouvel An', 'The New Year sled'))}</h2>
                <ul><li><span>${icon('rocket')}</span>${esc(T('Saute les obstacles et les ravins, ramasse les feux d’artifice : clic, doigt ou barre espace.', 'Jump over the obstacles and the gaps, pick up the fireworks: click, finger or space bar.'))}</li>
                <li><span>${icon('gold')}</span>${esc(T('Appuie longtemps pour sauter plus haut et attraper les feux dorés, qui en valent 3.', 'Hold to jump higher and catch the golden fireworks, worth 3 each.'))}</li>
                <li><span>${icon('bird')}</span>${esc(T('Un oiseau ? Passe dessous, sans sauter.', 'A bird? Go under it, without jumping.'))}</li>
                <li><span>${icon('fir')}</span>${esc(T('8 obstacles passés de suite : tes feux comptent ×2, puis ×3, jusqu’à ×4.', '8 obstacles passed in a row: your fireworks count ×2, then ×3, up to ×4.'))}</li>
                <li><span>${icon('rock')}</span>${esc(T('Obstacle touché : tu gardes tes feux, mais tu repars à ×1.', 'Obstacle hit: you keep your fireworks, but go back to ×1.'))}</li></ul>
                <p class="xm-honey-gain">${esc(T('À gagner : ton village tire un de tes feux toutes les {s} s. Tant qu’il en reste, il produit {p} % de plus, même page fermée : {n} feux font {t}, le maximum.', 'To win: your village fires one of your fireworks every {s} s. While some are left it produces {p}% more, even with the page closed: {n} fireworks make {t}, the most.', { s: fmt.format(h.shot), p: h.percent, n: h.full, t: lasts(h.full) }))}</p>
                ${h.emoji ? '' : `<p>${esc(T('Ta première partie débloque aussi l’émote feu d’artifice', 'Your first game also unlocks the firework emote'))}</p>`}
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
            screen('<p>…</p>');
            o.start(free).then(data => {
                if (!data || data.error) { home(); return; }
                fresh();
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
            w.release();
            screen(`<h2>${esc(T('Pause', 'Paused'))}</h2><p>${esc(free ? freeStop() : T('Si tu arrêtes maintenant, tu ne ramènes aucun feu.', 'If you stop now, you bring no firework back.'))}</p>
                <div>${button('resume', T('Continuer', 'Resume'))}${button('stop', T('Arrêter', 'Stop'), true)}</div>`);
        }
        let toSend = 0;
        function finish(score) {
            phase = 'sent';
            toSend = score;
            screen('<p>…</p>');
            (free ? o.endFree(score) : o.end(score)).then(data => {
                if (free) { freeOver(data); return; }
                const won = data && data.sled_won;
                phase = 'done';
                if (!won) { screen(`<p>${esc(T('Cette partie a duré trop longtemps : elle ne compte pas.', 'This game took too long: it does not count.'))}</p><div>${button('close', T('Fermer', 'Close'))}</div>`); return; }
                (won.wet ? [196, 165, 131] : won.fired ? [523, 659, 784, 1047] : [392]).forEach((f, i) => setTimeout(() => o.ping(f, 0.12), i * 110));
                screen(withTop(`<h2>${esc(won.wet ? T('Des feux mouillés…', 'Wet fireworks…') : won.fired >= data.sled.full ? T('Descente parfaite !', 'Perfect run!') : won.fired ? T('Feux ramenés !', 'Fireworks brought back!') : T('Partie terminée', 'Game over'))}</h2>
                    ${won.whole ? `<strong class="xm-honey-count">${fmt.format(won.score)}</strong>` : ''}${won.record ? `<p class="xm-honey-record">${esc(T('Nouveau record !', 'New best!'))}</p>` : ''}${won.emoji ? `<p class="xm-honey-record">${esc(T('Émote feu d’artifice débloquée !', 'Firework emote unlocked!'))}</p>` : ''}
                    <p class="xm-honey-gain">${esc(won.wet ? T('Pas de feux pour les méchants lutins. Le Père Noël attend toujours ta signature.', 'No fireworks for the naughty elves. Santa is still waiting for your signature.')
                        : won.fired ? T('Ton village produit {p} % de plus pendant {t}, même page fermée', 'Your village produces {p}% more for {t}, even with the page closed', { p: data.sled.percent, t: lasts(won.fired) }) : T('Aucun feu ramené cette fois', 'No firework brought back this time'))}</p>
                    ${won.whole ? `<p>${esc(T('Obstacles touchés : {n}. Meilleure série : {m}', 'Obstacles hit: {n}. Best streak: {m}', { n: w.crashes, m: w.best }))}</p>` : ''}
                    <div>${button('close', T('Fermer', 'Close'))}</div>`));
                askTop();
            }).catch(() => { phase = 'done'; failed('again'); });
        }
        over.addEventListener('click', e => {
            const act = e.target.closest('[data-act]')?.dataset.act;
            if (!act || (phase === 'done' && performance.now() - shownAt < 600)) return;  // the last jump is not a click on the window
            if (act === 'play') begin();
            if (act === 'free') begin(true);
            if (act === 'home') home();
            if (act === 'close') box.close();
            if (act === 'resume') count(2);
            if (act === 'stop') finish(0);
            if (act === 'again') finish(toSend);
        });
        const JUMPS = ['Space', 'ArrowUp', 'KeyW'];
        box.tabIndex = -1;
        box.addEventListener('pointerdown', e => { if (phase === 'play' && e.button === 0) { e.preventDefault(); w.press(); } });
        ['pointerup', 'pointercancel'].forEach(n => window.addEventListener(n, () => { if (w) w.release(); }));
        box.addEventListener('contextmenu', e => { if (phase === 'play') e.preventDefault(); });
        box.addEventListener('keydown', e => { if (JUMPS.includes(e.code) && phase === 'play') { e.preventDefault(); if (!e.repeat) w.press(); } });
        box.addEventListener('keyup', e => { if (JUMPS.includes(e.code) && w) { w.release(); if (phase === 'play') e.preventDefault(); } });
        const playing = () => ['ask', 'count', 'play', 'pause', 'sent'].includes(phase);
        box.addEventListener('cancel', e => { if (playing()) { e.preventDefault(); pause(); } });
        box.addEventListener('click', e => { if (e.target === box && !playing()) box.close(); });
        box.addEventListener('close', () => {  // some browsers close it at the second Escape, whatever the page says
            o.cover(false);
            if (phase === 'pause') finish(0);
            else if (!playing()) phase = 'home';
        });
        document.addEventListener('visibilitychange', () => { if (document.hidden) pause(); });
        window.addEventListener('blur', () => { if (w) w.release(); });
        window.addEventListener('pagehide', () => { if (['count', 'play', 'pause'].includes(phase)) { phase = 'done'; o.leave(free); } });
        function place() {
            const r = o.stage().getBoundingClientRect(), y = Math.max(0, r.top), tall = Math.min(innerHeight, r.bottom) - y, enough = tall >= Math.min(420, innerHeight);
            Object.assign(box.style, { left: r.left + 'px', width: r.width + 'px', top: (enough ? y : 0) + 'px', height: (enough ? tall : innerHeight) + 'px' });
        }
        window.addEventListener('resize', () => { if (box.open && w) { place(); fit(); render(0); } });
        window.addEventListener('scroll', () => { if (box.open) box.style.top = Math.max(0, o.stage().getBoundingClientRect().top) + 'px'; }, { passive: true });
        // The page behind stays where it is
        box.addEventListener('wheel', e => { if (over.hidden || over.scrollHeight <= over.clientHeight) e.preventDefault(); }, { passive: false });
        return {
            open() {
                if (box.open || !o.sled()) return;
                const stage = o.stage(), r = stage.getBoundingClientRect();
                if (r.top < 0 || r.bottom > innerHeight) stage.scrollIntoView({ behavior: 'instant', block: r.height > innerHeight ? 'start' : 'nearest' });
                place();
                o.cover(true);
                box.showModal();
                if (phase === 'sent') return;  // closed while the answer was on its way
                fresh();
                home();
            },
            playing,
            warm,
            world: () => w,
        };
    };

    // ---- Over the village: a firework leaves from the bottom of the screen and bursts around the hourglass. Nothing runs between two of them ----
    HG.fireworks = function (o) {
        const canvas = document.createElement('canvas'), g = canvas.getContext('2d'), flash = document.createElement('div');
        canvas.className = 'xm-fireworks'; flash.className = 'xm-fireworks-flash';
        const BALLS = rockets();
        let W = 0, H = 0, P = 3, shells = [], bits = [], running = false, last = 0, n = 0;
        function shoot() {
            if (!canvas.parentNode) o.scene.append(flash, canvas);
            const s = o.scene.getBoundingClientRect(), b = o.hourglass.getBoundingClientRect(), f = o.figures.getBoundingClientRect(), small = s.width < 700;
            P = small ? 2 : 3;
            const wide = Math.ceil(s.width / P), tall = Math.ceil(s.height / P);
            if (wide !== W || tall !== H) { W = canvas.width = wide; H = canvas.height = tall; }
            const gw = b.width / P, x1 = (b.x + b.width / 2 - s.x) / P + (n % 2 ? 1 : -1) * gw * (0.25 + 0.45 * Math.random()), x0 = x1 + (Math.random() - 0.5) * gw * 0.5;
            shells.push({ x0, x1, y0: H + 4, y1: Math.max((f.bottom - s.y) / P + (small ? 14 : 30), (b.y - s.y) / P + (small ? 10 : 22) + Math.random() * (small ? 26 : 34)), x: x0, y: H + 4, t: 0, n });
            n++;
            if (!running) { running = true; last = performance.now(); requestAnimationFrame(frame); }
        }
        function burst(s) {
            o.boom();
            const hue = HUES[s.n % HUES.length], kind = s.n % 3, count = kind ? 90 : 120, k = P < 3 ? 0.8 : 1;
            for (let i = 0; i < count; i++) {
                const a = i / count * 6.283, v = (kind === 0 ? (i % 3 ? 128 : 68) : kind === 1 ? (i % 2 ? 122 : 112) : 24 + 110 * Math.random()) * k;
                bits.push({ x: s.x, y: s.y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, l: 2.5 - Math.random() * 0.5, hue });
            }
            flash.style.background = `radial-gradient(circle at ${s.x * P}px ${s.y * P}px,${hue[0]}99,transparent 46%)`;
            if (flash.animate) flash.animate([{ opacity: 0.75 }, { opacity: 0 }], { duration: 1100, easing: 'ease-out' });
        }
        function frame(now) {
            const dt = Math.min(0.2, Math.max(0, now - last) / 1000);
            last = now;
            g.clearRect(0, 0, W, H);
            if (!o.calm()) {
                shells = shells.filter(s => {
                    s.t += dt / 1.5;
                    const e = 1 - (1 - Math.min(1, s.t)) ** 2;
                    s.x = s.x0 + (s.x1 - s.x0) * e; s.y = s.y0 + (s.y1 - s.y0) * e;
                    g.drawImage(BALLS[s.n % BALLS.length], s.x - 2 | 0, s.y | 0);
                    g.fillStyle = '#ffd27a'; g.fillRect(s.x | 0, (s.y | 0) + 11, 1, 3 + Math.random() * 4);
                    bits.push({ x: s.x, y: s.y + 12, vx: (Math.random() - 0.5) * 8, vy: 14, l: 0.5, hue: ['#ffb14a', '#fff3b8'], s: 1 });
                    if (s.t >= 1) { burst(s); return false; }
                    return true;
                });
                bits = bits.filter(p => {
                    p.l -= dt; p.x += p.vx * dt; p.y += p.vy * dt; p.vx *= 1 - 2.4 * dt; p.vy = p.vy * (1 - 2.4 * dt) + 17 * dt;
                    if (p.l <= 0) return false;
                    if (p.l < 0.5 && Math.random() < 0.4) return true;
                    const k = p.s || (p.l > 0.55 ? 2 : 1);
                    g.globalAlpha = Math.min(1, p.l * 1.6); g.fillStyle = p.l > 1.9 ? p.hue[1] : p.hue[0]; g.fillRect(p.x | 0, p.y | 0, k, k);
                    if (!p.s && p.l > 0.8) { g.globalAlpha *= 0.35; g.fillRect(p.x - p.vx * 0.09 | 0, p.y - p.vy * 0.09 | 0, 1, 1); g.fillRect(p.x - p.vx * 0.16 | 0, p.y - p.vy * 0.16 | 0, 1, 1); }
                    return true;
                });
                g.globalAlpha = 1;
            } else shells = bits = [];
            running = shells.length + bits.length > 0;
            if (running) requestAnimationFrame(frame); else { g.clearRect(0, 0, W, H); shells = []; bits = []; }
        }
        return { shoot, running: () => running };
    };
})();
