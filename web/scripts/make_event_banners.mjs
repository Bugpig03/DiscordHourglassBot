/* The three profile banners won at the snowy hourglass (3200 x 800: a page of 1600 x 400, twice as fine), made with the drawings of the game itself: its village
   (sprites and style sheet), its sled and its honey rush (their own painting code, with a scene set for a wide picture).
   On a profile only the middle band shows (y 100 to 300), darker towards its foot: the scene stays in it.

       node scripts/make_event_banners.mjs <folder>     from web/, needs Chrome; then make_banners_2027.py turns the PNG into WebP */
import { spawn, execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const OUT = path.resolve(process.argv[2] || '.'), PORT = 9491;
const CHROME = process.env.CHROME || 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const read = f => fs.readFileSync(f, 'utf8').replace(/\r\n/g, '\n');
const swap = (text, pairs) => pairs.reduce((t, [a, b]) => { if (!t.includes(a)) throw new Error('not found: ' + a); return t.replaceAll(a, b); }, text);
const JS = 'app/static/js/pages/';
const game = read(JS + 'event_christmas.js');
const between = (a, b) => { const i = game.indexOf(a); return game.slice(i, game.indexOf(b, i)); };
const hourglass = execFileSync('python', ['-W', 'ignore', '-c', 'import sys; sys.path.insert(0, "."); from app.events.christmas import sprite_svg; sys.stdout.write(str(sprite_svg(5)))'], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] });
const HOOK = ['        function frame(now) {', '        box.inside = code => eval(code);\n        function frame(now) {'];

// ---- The village: [sprite, x, y of the feet, scale, flipped], from the back to the front
const VILLAGE = [
    ['cosmic_hourglass', 560, 172, 0.9], ['north_star', 330, 150, 0.8], ['north_star', 1010, 165, 0.7], ['comet', 455, 196, 0.9], ['winter_heart', 1480, 185, 0.8], ['north_star', 1330, 140, 0.6],
    ...[20, 90, 165, 262, 345, 430, 500, 585, 655, 940, 1012, 1085, 1170, 1250, 1345, 1420, 1500, 1570].map((x, i) => ['fir_tree', x, 236 + (i * 7) % 12, 0.95 + (i % 3) * 0.12]),
    ['workshop', 215, 250, 1.15], ['workshop', 395, 246, 1.05], ['workshop', 545, 254, 1.2], ['workshop', 1060, 252, 1.2], ['workshop', 1215, 246, 1.05], ['workshop', 1460, 252, 1.15],
    ['ice_queen', 640, 264, 0.75], ['ice_king', 715, 264, 0.75], ['divine_elf', 905, 264, 0.72], ['divine_snowman', 1140, 268, 0.72], ['bear', 985, 272, 1.15],
    ['reindeer', 1310, 268, 1], ['reindeer', 1395, 274, 0.95, true], ['snowman', 300, 268, 1.2], ['snowman', 1545, 272, 1.2], ['snowman', 470, 276, 1.25],
    ['elf', 255, 282, 1.15], ['elf', 350, 288, 1.2, true], ['elf', 515, 290, 1.2], ['elf', 590, 284, 1.15, true], ['elf', 760, 290, 1.25], ['elf', 1050, 292, 1.2, true], ['elf', 1235, 288, 1.2], ['elf', 1440, 290, 1.2, true],
    ['fir_tree', 60, 345, 1.5], ['workshop', 180, 360, 1.6], ['snowman', 420, 362, 1.6], ['fir_tree', 640, 366, 1.5], ['elf', 740, 364, 1.6], ['elf', 960, 360, 1.6, true], ['snowman', 1120, 366, 1.6], ['fir_tree', 1270, 360, 1.5], ['workshop', 1430, 364, 1.6], ['fir_tree', 1555, 350, 1.5],
];
const village = `<div class="xm"><div class="xm-play" style="position:static"><div class="xm-scene has-aurora" data-time="night" style="--xm-ground:172px">
    <div class="xm-scene-sky"></div><div class="xm-aurora" style="top:70px"></div><div class="xm-mountains"></div><div class="xm-scene-ground"></div></div></div></div>
    <script>const T = (a, b) => a, maxOf = () => 100;
    ${between('    const PAL = {', '    // Shop only: the two upgrades')}
    ${between('    const SLEIGH = [', '    let santaHtml')}
    ${between('    const MOON = [', '    const sky =')}
    const scene = document.querySelector('.xm-scene'), list = ${JSON.stringify(VILLAGE)};
    const add = (html, x, y, k, flip) => { const s = document.createElement('span'); s.style.cssText = 'position:absolute;left:' + x + 'px;bottom:' + (400 - y) + 'px;transform-origin:bottom center;transform:translateX(-50%) scale(' + (flip ? -k : k) + ',' + k + ')'; s.innerHTML = html; scene.append(s); };
    add(spriteImg(MOON, 5, 'moon', 0), 1235, 176, 0.9);
    add(spriteImg(SANTA, 3, 'santa', 0), 1110, 158, 0.85);
    list.slice(0, 24).forEach(([key, x, y, k, flip]) => add(spriteImg(SPRITES[key], 3, key, 0), x, y + 9 * k, k, flip));
    list.slice(24).filter(t => t[2] < 300).forEach(([key, x, y, k, flip]) => add(spriteImg(SPRITES[key], /divine|ice_|bear/.test(key) ? 5 : 3, key, 0), x, y + 9 * k, k, flip));
    add(${JSON.stringify(hourglass)}, 830, 284, 0.96);
    list.slice(24).filter(t => t[2] > 300).forEach(([key, x, y, k, flip]) => add(spriteImg(SPRITES[key], 3, key, 0), x, y, k, flip));
    </script>`;

// ---- The sled: the slope is gentler (a wide picture), its things are put by hand around the sled
const sledJs = swap(read(JS + 'event_sled.js'), [HOOK, ['0.31', '0.1'], ['LINE = 0.17', 'LINE = 0.05'], ['for (const l of layers)', 'for (const l of layers.slice(2))'], ['(W < H ? 0.14 : 0.22)', '0.44'], ['(H > W ? 0.62 : 0.68)', '0.69'],
    ['S = Math.max(1, Math.round(Math.min(pw / (wide < tall ? 270 : 430), ph / 215)));', 'S = 4;'], ['* 0.1 - 22;', '* 0.1 - 1;'], ['const bx = cx * r.f,', 'if (!n) return; const bx = cx * r.f,']]);
const sled = `<script>${sledJs}</script><script>
    HG.sled({ calm: () => false, boom() {} });
    const box = document.querySelector('dialog');
    box.inside(\`while (warm());
        let seed = 5; w = world(60, () => (seed = (seed * 16807) % 2147483647) / 2147483647);
        fit(); clock = 3.1;
        const at = 1500; w.x = at; w.up = 9; w.vy = 40; w.rockets = 9; w.grow = () => {};
        w.marks = [{ x: at + 210 }];
        w.things = [['snowman', -118], ['fir', -160], ['rock', 30], ['fir', 104], ['log', 138], ['snowman', 186], ['fence', -78]].map(([k, x]) => ({ k, x: at + x, w: KINDS[k][0], h: KINDS[k][1] }));
        w.things.push({ k: 'bird', x: at + 168, w: 16, h: 11, up: 30 });
        w.items = [[36, 27, 0], [54, 29, 1], [72, 26, 2], [90, 20, 3], [122, 9, 4], [-52, 9, 2], [-98, 9, 0]].map(([x, up, c]) => ({ x: at + x, up, c }));
        w.items.push({ x: at + 146, up: 18, gold: true });
        [[50, 42, 0], [100, 44, 1], [222, 42, 2], [274, 46, 3], [344, 43, 4]].forEach(([x, y, i], n) => {
            const from = bits.length, c = [['#e5483a', '#ffb3a8'], ['#f5c542', '#fff3b8'], ['#2fae62', '#a8f0c4'], ['#ff8ad8', '#ffe0f4'], ['#6fb6ff', '#dff0ff']][i];
            burst({ x, y, hue: c });
            bits.slice(from).forEach(b => { const t = 0.3 + (n % 3) * 0.1; b.x += b.vx * t; b.y += b.vy * t + 4 * t; b.life = 1.05; });
        });
        for (let i = 0; i < 70; i++) { const d = 14 + Math.random() * 60; bit({ x: at - d, y: w.height(at - d) - Math.random() * (26 - d * 0.3), c: i % 3 ? '#ffffff' : '#c9dcf2', s: i % 4 ? 1 : 2 }); }
        glow = 0; tilt = -0.04;
        render(0); render(0);\`);
    </script>`;

// ---- The honey: the field is wide, under the branch; no figures on it
const honeyJs = swap(read(JS + 'event_honey.js'), [HOOK, ['const W = 360, H = 440, GROUND = 404', 'const W = 620, H = 245, GROUND = 142'], ['i < GOLDS; i++) { g.globalAlpha', 'i < 0; i++) { g.globalAlpha'],
    ['scale = Math.min(canvas.width / W, canvas.height / H);', 'scale = 1.25;'], ['top = Math.round((canvas.height - H * scale) * 0.5);', 'top = 92;'], ['(k * 53) % 80', '(k * 53) % 50'], ['190 + (k', '110 + (k'],
    ['px = Math.min(o.calm() ? 1 : 2, window.devicePixelRatio || 1, Math.sqrt(1e6 / (wide * tall)))', 'px = 1']]);
const honey = `<script>${honeyJs}</script><script>
    ${between('    const PAL = {', '    // Tiers of a repeatable upgrade')}
    HG.honey({ calm: () => false, bear: { rows: SPRITES.bear, dizzy: SPRITES.bear, colors: PAL }, honey: () => ({}), stage: () => document.body });
    const box = document.querySelector('dialog');
    box.inside(\`paint(); fit();
        w = world(40); w.t = 0.62; w.hive = 240; w.x = 372; w.vx = 180; w.streak = 22; w.times = () => 1; phase = 'show';
        w.falls = [[246, 108, 0], [276, 94, 0], [300, 122, 0], [318, 84, 1], [208, 126, 0], [178, 100, 0], [150, 74, 0], [420, 62, 0], [448, 104, 0]].map(([x, y, gold]) => ({ type: gold ? 'gold' : 'drop', x, y, v: 0 }));
        w.bees = [[500, 60, -1], [556, 104, -1], [88, 92, 1]].map(([x, y, side]) => ({ x, y, side, p: 0.7, to: x }));
        render();\`);
    </script>`;

const CSS = ['app/static/css/arene.css', 'app/static/css/pages/event_christmas.css'].map(f => `<link rel="stylesheet" href="${pathToFileURL(f)}">`).join('');
const FIX = `<style>*, *::before, *::after { animation: none !important; transition: none !important; }
    html, body { margin: 0; padding: 0; width: 1600px; height: 400px; overflow: hidden; background: #0a1533; }
    .xm-play > .xm-scene { position: absolute; inset: 0; width: 1600px; height: 400px; clip-path: none; contain: none; }
    dialog, .xm-honey-stage { display: block !important; position: absolute; inset: 0; margin: 0; padding: 0; border: 0; width: 1600px; height: 400px; max-width: none; max-height: none; clip-path: none !important; }
    .xm, .xm-play { position: static !important; margin: 0 !important; padding: 0 !important; }
    dialog canvas { image-rendering: pixelated; position: absolute; left: 0; top: 0; width: 1600px; height: 400px; }
    .xm-honey-bar, .xm-honey-over, .xm-sled-mult, .xm-sled-note { display: none !important; }</style>`;
const HGJS = '<script>let seed = 11; Math.random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;\n        window.devicePixelRatio = 1; window.HG = { tr: fr => fr, esc: s => s, locale: "fr" };</script>';

const wait = ms => new Promise(r => setTimeout(r, ms));
const home = fs.mkdtempSync(path.join(os.tmpdir(), 'banners-'));
const chrome = spawn(CHROME, ['--headless=new', '--remote-debugging-port=' + PORT, '--user-data-dir=' + home, '--no-first-run', '--allow-file-access-from-files', 'about:blank'], { stdio: 'ignore' });
try {
    let page;
    for (let i = 0; i < 40 && !page; i++) { await wait(250); page = await fetch(`http://127.0.0.1:${PORT}/json`).then(r => r.json()).then(l => l.find(x => x.type === 'page')).catch(() => null); }
    const ws = new WebSocket(page.webSocketDebuggerUrl), waiting = {};
    await new Promise(r => { ws.onopen = r; });
    let n = 0;
    ws.onmessage = m => { const d = JSON.parse(m.data); if (d.method === 'Runtime.exceptionThrown') console.log(d.params.exceptionDetails.exception?.description); waiting[d.id]?.(d.result); };
    const ask = (method, params = {}) => new Promise(r => { waiting[++n] = r; ws.send(JSON.stringify({ id: n, method, params })); });
    await ask('Page.enable'); await ask('Runtime.enable');
    await ask('Emulation.setDeviceMetricsOverride', { width: 1600, height: 400, deviceScaleFactor: 2, mobile: false });
    for (const [name, body] of [['snow_village', village], ['snow_sled', sled], ['snow_honey', honey]]) {
        const file = path.join(home, name + '.html');
        fs.writeFileSync(file, `<!doctype html><html data-theme="dark"><meta charset="utf-8">${CSS}${FIX}<body>${HGJS}${body}</body></html>`);
        await ask('Page.navigate', { url: String(pathToFileURL(file)) });
        await wait(1500);
        fs.writeFileSync(path.join(OUT, name + '.png'), Buffer.from((await ask('Page.captureScreenshot', { format: 'png' })).data, 'base64'));
        console.log('drawn', name);
    }
    ws.close();
} finally { chrome.kill(); }
