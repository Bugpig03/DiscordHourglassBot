/* The divine bells of the Christmas game: a parcel from Santa that each player opens once, and all the bells hung around the
   village, in the order the parcels were opened (rules in app/events/christmas.py). HG.bells(o) gives { plan(data), tip(node), BELL, PARCEL }. */
(function () {
    const HG = window.HG = window.HG || {};
    const T = (fr, en, vars) => HG.tr(fr, en, vars);
    const BELL = ['...FFFFFFF...', '.............', '......y......', '.....y.y.....', '.....YYY.....', 'WW..YFYYY..WW', 'WWWYFFYYYyWWW', '.WWYFYYYYyWW.', '..WYYYYYYyW..', '...CCCCCCC...', '...YKKKKKy...', '....YYKyy....', '.....yyy.....'];
    // The cardboard box, without its flaps nor its tape
    const BOX = [
        'BBBBBBBBBBBBBBBBBBBBBB', 'BbbbbbbbbbbbbbbbbbbbbB', 'BbbbbbbbbbbbbbbbbbbbbB', 'BbbbbbbbbbbbbbbbbbbbbB', 'BbWWWWWWWbbbbbbbbbbbbB', 'BbWRRRRWWbbbbbbbbbbbbB', 'BbWWWWWWWbbbbbbbRbRbbB',
        'BbWUUUUUWbbbbbbRRRRRbB', 'BbWWWWWWWbbbbbbRRRRRbB', 'BbWUUUWWWbbbbbbbRRRbbB', 'BbWWWWWWWbbbbbbbbRbbbB', 'BbbbbbbbbbbbbbbbbbbbbB', 'BbbbbbbbbbbbbbbbbbbbbB', 'BBBBBBBBBBBBBBBBBBBBBB'];
    const FLAP = ['BBBBBBBBBBB', 'BbbbbbbbbbB', 'BbbbbbbbbbB', 'BBBBBBBBBBB'];
    const PARCEL = [...FLAP.slice(0, 3).map(r => r + [...r].reverse().join('')), ...BOX].map((r, y) => (y > 0 && y < 9 ? r.slice(0, 9) + 'FFFF' + r.slice(13) : r));
    const CHUTE = ['.......RRRRRRRR.......', '....WWWRRRRRRRRWWW....', '..RRRWWRRRRRRRRWWRRR..', '.RRRWWWRRRRRRRRWWWRRR.', 'RRRRWWWRRRRRRRRWWWRRRR', 'RRRRWWWRRRRRRRRWWWRRRR', 'r..r..w..r..r..w..r..r', '.m....m......m.....m..', '..m...m......m....m...', '...m...m....m....m....', '....m..m....m...m.....'];
    const SLOTS = 24;     // places around the village; closer together only when more bells come

    /* santa(): the picture of the sleigh. o: { play, sprite, spriteFit, sound, reduce, calm(), covered(), post(path, body), apply(data), toast, tipShow, tipHide, tipOf(), amount, chest() } */
    HG.bells = o => {
        let state = null, bells = [], drawn = -1, asking = false, waiting = false, mineComes = false, first = true;
        const ring = document.createElement('div'), chip = document.getElementById('xmBells');
        ring.className = 'xm-bells';
        o.play.appendChild(ring);
        const clock = new Intl.DateTimeFormat(HG.locale, { weekday: 'long', hour: '2-digit', minute: '2-digit' });
        // The bells of the village are sounds of the game (switch "Clicks and purchases"); the parcel being opened is a gift
        const jingle = (notes, gap = 90, volume = 0.07, gift = false) => notes.forEach((f, i) => setTimeout(() => o.sound.ping(f, volume, gift), i * gap));

        // ---- Around the village: clockwise from the top left, away from the bubbles of the small games ----
        function place() {
            const w = o.play.clientWidth, h = o.play.clientHeight;
            if (!w || !h || !bells.length) return;
            const size = w < 700 ? 20 : 26, side = size / 2 + 4, top = size / 2 + 10, from = o.play.getBoundingClientRect(), points = [];
            const busy = [...o.play.querySelectorAll('.xm-games, .xm-flakes > span')].map(n => n.getBoundingClientRect()).map(r => [r.left - from.left - size / 2 - 2, r.top - from.top - size / 2 - 2, r.right - from.left + size / 2 + 2, r.bottom - from.top + size / 2 + 2]);
            const add = (x, y) => { if (!busy.some(b => x > b[0] && x < b[2] && y > b[1] && y < b[3])) points.push([x, y]); };
            for (let x = side; x < w - side; x += 4) add(x, top);
            for (let y = top; y < h - side; y += 4) add(w - side, y);
            for (let x = w - side; x > side; x -= 4) add(x, h - side);
            for (let y = h - side; y > top; y -= 4) add(side, y);
            const slots = Math.max(SLOTS, bells.length);
            [...ring.children].forEach((node, i) => {
                const [x, y] = points[Math.floor((i + 0.5) * points.length / slots)];
                node.style.left = x + 'px';
                node.style.top = y + 'px';
            });
        }
        new ResizeObserver(place).observe(o.play);
        const swing = (node, volume = 0.05) => {
            const hz = 1319 + 90 * (Number(node.dataset.bell) % 9);
            jingle([hz, hz * 1.5], 110, volume);
            if (!o.reduce) node.firstElementChild.animate([0, 24, -20, 14, -8, 0].map(a => ({ transform: `rotate(${a}deg)` })), { duration: 900, easing: 'ease-out' });
        };
        function draw() {
            while (ring.children.length > bells.length) ring.lastChild.remove();
            bells.forEach((b, i) => {
                let node = ring.children[i];
                if (!node) {
                    node = document.createElement('button');
                    node.type = 'button';
                    node.dataset.bell = i;
                    node.innerHTML = `<i>${o.spriteFit(BELL, 26, 'divine_bell', 0)}</i>`;
                    node.addEventListener('pointerenter', e => { if (e.pointerType === 'mouse') { o.tipShow(node); swing(node); } });
                    node.addEventListener('pointerleave', e => { if (e.pointerType === 'mouse' && o.tipOf() === node) o.tipHide(); });
                    node.addEventListener('focus', () => { if (node.matches(':focus-visible')) o.tipShow(node); });
                    node.addEventListener('blur', () => { if (o.tipOf() === node) o.tipHide(); });
                    node.addEventListener('click', e => {
                        e.stopPropagation();
                        swing(node);
                        if (o.tipOf() !== node) o.tipShow(node);
                    });
                    if (!first && !b.me) node.classList.add('is-new');
                    ring.appendChild(node);
                }
                node.classList.toggle('is-mine', b.me);
                node.classList.toggle('is-coming', b.me && mineComes);
                node.setAttribute('aria-label', T('Grelot divin de {name}', 'Divine bell of {name}', { name: b.name }));
            });
            place();
        }
        const load = () => {
            if (asking) return Promise.resolve();
            asking = true;
            return fetch('/sablier-enneige/bells', { credentials: 'same-origin' }).then(r => (r.ok ? r.json() : null)).then(data => {
                if (!data) return;
                const come = first ? [] : data.bells.slice(bells.length).filter(b => !b.me);
                bells = data.bells;
                drawn = state ? state.count : bells.length;
                draw();
                first = false;
                if (!come.length) return;
                jingle([1319, 1568, 2093]);
                const p = state.each * come.length;
                o.toast(come.length === 1 ? T('{name} a ouvert son colis : +{p} % de production pour tout le monde !', '{name} opened their parcel: +{p}% production for everybody!', { name: come[0].name, p })
                    : T('{n} colis de plus ouverts : +{p} % de production pour tout le monde !', '{n} more parcels opened: +{p}% production for everybody!', { n: come.length, p }), '#b8862b', true, 6000);
            }).catch(() => {}).finally(() => { asking = false; });
        };
        const tip = node => {
            const i = Number(node.dataset.bell), b = bells[i];
            if (!b) return '';
            const rows = [[T('Colis ouvert', 'Parcel opened'), clock.format(new Date(b.at))], [T('Colis', 'Parcel'), T('n° {n}', 'no. {n}', { n: i + 1 })],
                ...(state && state.count ? [[T('Il te rapporte', 'It brings you'), '+' + T('{n} /s', '{n} /s', { n: o.amount(state.makes / state.count) }), 'is-up']] : [])];
            return `<h4>${HG.esc(T('Grelot divin de {name}', 'Divine bell of {name}', { name: b.name }))}</h4><dl class="is-making">${rows.map(([a, v, kind = '']) => `<dt>${HG.esc(a)}</dt><dd class="${kind}">${HG.esc(v)}</dd>`).join('')}</dl>`
                + `<p>${HG.esc(T('+{p} % de production pour tous les villages.', '+{p}% production for every village.', { p: state ? state.each : 10 }))}</p>`;
        };

        // ---- The parcel: the sleigh drops it with a parachute, three knocks open it, the bell comes out and flies to its place ----
        function deliver() {
            if (waiting) return;
            waiting = true;
            setTimeout(function wait() {
                if (!state || !state.parcel) { waiting = false; return; }
                if (document.hidden || o.covered() || document.querySelector('dialog[open]')) { setTimeout(wait, 800); return; }
                open();
            }, 1200);  // after the news, when they open by themselves
        }
        function open() {
            const box = document.createElement('dialog'), wait = ms => new Promise(done => setTimeout(done, o.reduce ? 0 : ms));
            box.className = 'xm-chest xm-parcel';
            box.dataset.look = 'gold';
            const flap = (side, rows) => `<span class="xm-parcel-flap is-${side}">${o.sprite(rows, 8, 'parcel', 0)}</span>`;
            box.innerHTML = `<p class="xm-chest-top">${HG.esc(T('Un colis du Père Noël ?', 'A parcel from Santa?'))}</p>
                <div class="xm-chest-stage"><i class="xm-chest-rays"></i><span class="xm-chest-prize">${o.spriteFit(BELL, 120, 'divine_bell', 0)}</span>
                    <div class="xm-parcel-drop"><span class="xm-parcel-chute">${o.sprite(CHUTE, 8, 'chute', 0)}</span><button type="button" class="xm-parcel-box" aria-label="${HG.esc(T('Ouvrir le colis', 'Open the parcel'))}"><i class="xm-parcel-light"></i>${flap('left', FLAP)}${flap('right', FLAP)}
                        <span class="xm-parcel-body">${o.sprite(BOX, 8, 'parcel', 0)}</span><i class="xm-parcel-tape"></i><i class="xm-parcel-tape"></i><i class="xm-parcel-tape"></i></button></div></div>
                <p class="xm-parcel-say" aria-live="polite">${HG.esc(T('Ça tinte à l’intérieur… Clique pour l’ouvrir !', 'Something jingles inside… Click to open it!'))}</p>
                <div class="xm-chest-text" aria-live="polite"><h3>${HG.esc(T('Le grelot divin', 'The divine bell'))}</h3><strong></strong><p></p></div>
                <button type="button" class="xm-chest-ok" disabled>${HG.esc(T('L’accrocher au village', 'Hang it in the village'))}</button><i class="xm-parcel-flash"></i>`;
            o.play.appendChild(box);
            const carton = box.querySelector('.xm-parcel-box'), ok = box.querySelector('.xm-chest-ok'), stage = box.querySelector('.xm-chest-stage'), prize = box.querySelector('.xm-chest-prize'), say = box.querySelector('.xm-parcel-say');
            const drop = box.querySelector('.xm-parcel-drop'), chute = box.querySelector('.xm-parcel-chute'), flash = box.querySelector('.xm-parcel-flash');
            // An animation to wait for (at once for who asked the system for less movement)
            const play = (node, frames, options) => (o.reduce ? Promise.resolve() : node.animate(frames, options).finished.catch(() => {}));
            const bits = (n, colors, y, wide, high) => {
                if (o.reduce) return;
                for (let i = 0; i < n; i++) {
                    const bit = document.createElement('i');
                    bit.className = 'xm-chest-bit';
                    bit.style.cssText = `top:${y}px;background:${colors[i % colors.length]};animation-delay:${Math.random() * 0.12}s`;
                    bit.style.setProperty('--dx', (Math.random() * 2 - 1) * wide + 'px');
                    bit.style.setProperty('--dy', -(0.25 + Math.random() * 0.75) * high + 'px');
                    bit.addEventListener('animationend', () => bit.remove());
                    stage.appendChild(bit);
                }
            };
            box.addEventListener('keydown', e => { if (e.key === 'Escape' && !ok.disabled) box.close(); });
            box.setAttribute('aria-label', T('Un colis du Père Noël ?', 'A parcel from Santa?'));
            box.show();
            const seen = [box.querySelector('.xm-chest-top'), ok].map(n => n.getBoundingClientRect());
            if (seen[0].top < 70 || seen[1].bottom > innerHeight) box.scrollIntoView({ block: 'center', behavior: o.reduce ? 'auto' : 'smooth' });
            let knocks = 0, ready = false, shaking = 0;
            const shake = (big = 1) => { if (!o.reduce) carton.animate([0, -5, 6, -4, 3, 0].map(a => ({ transform: `rotate(${a * big}deg) scale(${a ? 1 + 0.03 * big : 1})` })), { duration: 420, easing: 'ease-out' }); };
            (async () => {
                // The sleigh crosses the sky and lets the parcel go in the middle; it swings under its parachute
                drop.style.visibility = 'hidden';
                const floor = stage.getBoundingClientRect().top - box.getBoundingClientRect().top, sky = Math.max(6, floor - 120);  // in sight on a phone too
                o.sound.hoho();
                if (!o.reduce) {
                    const ride = document.createElement('span'), w = box.clientWidth;
                    ride.className = 'xm-parcel-santa';
                    ride.innerHTML = o.santa();
                    ride.style.top = sky + 'px';
                    box.appendChild(ride);
                    play(ride, [{ transform: 'translate(-210px, 14px) rotate(-3deg)' }, { transform: `translate(${w * 0.5 - 100}px, 0) rotate(0deg)`, offset: 0.5 }, { transform: `translate(${w + 20}px, -34px) rotate(-6deg)` }], { duration: 2800, easing: 'linear' }).then(() => ride.remove());
                    await wait(1400);
                }
                if (!box.open) return;
                drop.style.visibility = '';
                o.sound.rustle();
                const high = sky - floor - 10;
                await play(drop, [0, 0.12, 0.34, 0.56, 0.78, 1].map((t, i) => ({ offset: t, transform: `translateY(${high * (1 - t)}px) rotate(${[0, 9, -8, 6, -4, 0][i]}deg) scale(${0.35 + 0.65 * Math.min(1, t * 2.2)})`, easing: 'ease-in-out' })), { duration: 2100 });
                // It lands: the snow flies, the parachute falls beside it
                o.sound.ping(98, 0.3, true); o.sound.ping(147, 0.2, true);
                bits(26, ['#f4f8ff', '#c9dcf2', '#ffffff'], 250, 210, 80);
                play(carton, [{ transform: 'scale(1.16, 0.78)' }, { transform: 'translateY(-16px) scale(0.95, 1.06)', offset: 0.45 }, { transform: 'none' }], { duration: 420, easing: 'ease-out' });
                play(chute, [{ transform: 'none', opacity: 1 }, { transform: 'translate(70px, 90px) rotate(38deg) scale(1, 0.7)', opacity: 1, offset: 0.6 }, { transform: 'translate(120px, 190px) rotate(70deg) scale(0.9, 0.35)', opacity: 0 }], { duration: 1100, easing: 'ease-in', fill: 'forwards' }).then(() => chute.remove());
                await wait(420);
                box.classList.add('is-landed');
                ready = true;
                carton.focus({ preventScroll: true });
                shaking = setInterval(() => { if (!document.hidden) { shake(0.6); jingle([2093, 2637, 2349], 70, 0.03, true); } }, 2600);
            })();
            const reveal = async () => {
                box.classList.add('is-open');
                o.sound.rustle();
                play(flash, [{ opacity: 0.8 }, { opacity: 0 }], { duration: 700, easing: 'ease-out' });
                play(stage, [[0, 0], [-7, 4], [6, -5], [-4, 3], [2, -1], [0, 0]].map(([x, y]) => ({ transform: `translate(${x}px, ${y}px)` })), { duration: 380 });
                bits(20, ['#a8683c', '#7a4a2a', '#ffd27a'], 130, 260, 190);
                await wait(180);
                box.classList.add('is-won', 'is-rare');
                o.sound.unwrap(true);
                bits(o.calm() ? 16 : 60, ['#f5c542', '#ffe9b0', '#9fe7ff', '#ffffff'], 110, 300, 250);
                // It rings: waves leave it, with its two notes
                const ring = () => {
                    if (!box.open) return;
                    if (!document.hidden) {
                        jingle([1568, 2349], 130, 0.05, true);
                        if (!o.calm()) for (let i = 0; i < 2; i++) {
                            const wave = document.createElement('i');
                            wave.className = 'xm-parcel-wave';
                            stage.appendChild(wave);
                            play(wave, [{ transform: 'scale(0.3)', opacity: 0.9 }, { transform: 'scale(2.6)', opacity: 0 }], { duration: 1500, delay: i * 260, easing: 'ease-out', fill: 'both' }).then(() => wave.remove());
                        }
                    }
                    if (!o.reduce) setTimeout(ring, 2000);
                };
                setTimeout(ring, o.reduce ? 0 : 1150);
                box.querySelector('strong').textContent = T('+{p} % de production pour tous les villages', '+{p}% production for every village', { p: state.each });
                box.querySelector('.xm-chest-text p').textContent = T('Il sonne pour tout le monde, jusqu’à la fin, et rejoint tes trésors. Plus il y a de colis ouverts, plus vous produisez ensemble.', 'It rings for everybody, until the end, and joins your treasures. The more parcels are opened, the more you all produce.');
                await wait(1300);
                ok.disabled = false;
                ok.focus({ preventScroll: true });
            };
            carton.addEventListener('click', () => {
                if (!ready) return;
                knocks += 1;
                clearInterval(shaking);
                if (knocks < 3) {
                    shake(1 + knocks * 0.5);
                    play(carton, [{ translate: '0 0' }, { translate: `0 ${-14 * knocks}px`, offset: 0.4 }, { translate: '0 0' }], { duration: 380, easing: 'ease-out' });
                }
                o.sound.ping([523, 659, 784][Math.min(2, knocks - 1)], 0.12, true);
                bits(7, ['#ffd27a', '#a8683c'], 110, 130, 90);
                box.dataset.knocks = Math.min(3, knocks);
                if (knocks < 3) return;
                ready = false;
                mineComes = true;
                // Something wants to come out: it shakes harder and harder, the light grows, the notes go up
                play(carton, Array.from({ length: 25 }, (_, i) => ({ transform: i === 24 ? 'scale(1.1)' : `rotate(${(i % 2 ? 1 : -1) * i * 0.4}deg) scale(${1 + i * 0.004})` })), { duration: 1300, easing: 'linear' });
                [0, 1, 2, 3, 4, 5, 6, 7, 8].forEach(i => setTimeout(() => o.sound.ping(392 * Math.pow(2, i / 6), 0.05 + i * 0.008, true), o.reduce ? 0 : i * 140));
                Promise.all([o.post('/sablier-enneige/parcel', {}), wait(1300)]).then(async ([data]) => {
                    if (data.error) { mineComes = false; o.apply(data); box.close(); return; }  // already opened, on another screen
                    o.apply(data);
                    await reveal();
                }).catch(() => {
                    mineComes = false;
                    say.textContent = T('Ça n’a pas marché. Recharge la page et réessaie.', 'It did not work. Reload the page and try again.');
                    knocks = 2;
                    box.dataset.knocks = 2;
                    ready = true;
                });
            });
            ok.addEventListener('click', () => box.close());
            box.addEventListener('close', async () => {
                clearInterval(shaking);
                const from = prize.getBoundingClientRect(), flew = mineComes, art = prize.innerHTML;
                box.remove();
                waiting = false;
                if (!flew) return;
                o.chest();
                await load();  // the list, if it did not come yet
                const i = bells.findIndex(b => b.me), node = ring.children[i];
                const land = () => {
                    mineComes = false;
                    draw();
                    jingle([1047, 1319, 1568, 2093, 2637], 80);
                    if (!node || o.reduce) return;
                    // It hangs, and all the others answer one after the other, both ways around the village
                    ring.classList.remove('is-ringing'); void ring.offsetWidth; ring.classList.add('is-ringing');
                    [...ring.children].forEach((other, n) => { const far = Math.abs(n - i); setTimeout(() => swing(other, 0.022), Math.min(far, bells.length - far) * 120); });
                };
                if (!node || o.reduce || document.hidden) { land(); return; }
                const to = node.getBoundingClientRect(), fly = document.createElement('i'), dx = to.left + to.width / 2 - from.left - from.width / 2, dy = to.top + to.height / 2 - from.top - from.height / 2, k = to.width / from.width;
                fly.className = 'xm-bell-fly';
                fly.style.cssText = `left:${from.left}px;top:${from.top}px;width:${from.width}px;height:${from.height}px`;
                fly.innerHTML = art;
                document.body.appendChild(fly);
                fly.animate([{ transform: 'none' }, { transform: `translate(${dx * 0.35}px, ${dy * 0.35 - 70}px) scale(${(1 + k) / 2}) rotate(-25deg)`, offset: 0.45 }, { transform: `translate(${dx}px, ${dy}px) scale(${k}) rotate(360deg)` }],
                    { duration: 1200, easing: 'ease-in-out' }).onfinish = () => { clearInterval(trail); fly.remove(); land(); };
                const trail = setInterval(() => {
                    if (o.calm()) return;
                    const r = fly.getBoundingClientRect(), dust = document.createElement('i');
                    dust.className = 'xm-bell-dust';
                    dust.style.cssText = `left:${r.left + r.width * Math.random()}px;top:${r.top + r.height * Math.random()}px;background:${['#ffd23f', '#ffe9b0', '#9fe7ff'][Math.floor(Math.random() * 3)]}`;
                    document.body.appendChild(dust);
                    dust.animate([{ transform: 'none', opacity: 1 }, { transform: 'translateY(46px) scale(0.2)', opacity: 0 }], { duration: 800, easing: 'ease-in' }).onfinish = () => dust.remove();
                }, 22);
            });
        }

        return {
            BELL, PARCEL, tip,
            plan(data) {
                if (!data.bells) return;
                state = data.bells;
                if (chip) {
                    chip.hidden = !state.count;
                    chip.querySelector('span').textContent = T('Grelots divins : +{p} %', 'Divine bells: +{p}%', { p: state.percent });
                }
                if (state.count !== drawn) load();
                if (state.parcel) deliver();
            },
        };
    };
})();
