/* Music and sounds of the stories (js/story.js), made in the browser: no file to load. data-music on the story:
     wrapped   the Wrapped of the year: a small lo-fi loop written for it
     recap     "We Wish You a Merry Christmas" (traditional, 16th century), as a music box
     results   "Deck the Halls" (traditional, 16th century), with sleigh bells
   Browsers only play a sound after a first click or key: when the story opens by itself, the music starts with it.
   One switch for everything (data-wr-sound), kept from one visit to the next. */
(function () {
    const KEY = 'hgStorySound';
    const STEPS = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 };
    const hz = n => 440 * Math.pow(2, (STEPS[n[0]] + (n[1] === '#' ? 1 : 0) + (parseInt(n.slice(-1), 10) - 4) * 12 - 9) / 12);
    const read = key => { try { return localStorage.getItem(key); } catch (e) { return null; } };  // private mode
    // Music cut in the game: the stories start silent too, until their own switch is used
    let wanted = (read(KEY) ?? read('hgXmasMusic')) !== '0';

    /* ---------------------------------------------------------------- Tunes: { bpm, beats: length of the loop, notes: [beat, voice, note, volume, length] } */
    const CHORDS = { C: ['C3', 'G3', 'E4'], D: ['D3', 'A3', 'F#4'], Dm: ['D3', 'A3', 'F4'], Em: ['E3', 'B3', 'G4'], F: ['F2', 'C3', 'A3'], G: ['G2', 'D3', 'B3'], G7: ['G2', 'F3', 'B3'], Am: ['A2', 'E3', 'C4'], A7: ['A2', 'G3', 'C#4'], B7: ['B2', 'A3', 'D#4'] };
    // "G4 E4:2 -:1": notes with their length in beats (1 when not said), "-" is a silence
    function tune(text, voice, volume, start = 0) {
        let at = start;
        return text.trim().split(/\s+/).map(word => {
            const [note, length] = word.split(':'), beats = Number(length || 1), out = [at, voice, note, volume, beats];
            at += beats;
            return note === '-' ? null : out;
        }).filter(Boolean);
    }

    function carol() {
        const verse = 'G4 G4:.5 A4:.5 G4:.5 F#4:.5 E4 E4 E4 A4 A4:.5 B4:.5 A4:.5 G4:.5 F#4 D4 D4 B4 B4:.5 C5:.5 B4:.5 A4:.5 G4 E4 D4:.5 D4:.5 E4 A4 F#4 G4:2 D4';
        const middle = 'G4 G4 G4 F#4:2 F#4 G4 F#4 E4 D4:2 A4 B4 A4 G4 D5 D4 D4:.5 D4:.5 E4 A4 F#4 G4:2 -';
        const bars = ['G', 'C', 'A7', 'D', 'B7', 'Em', 'D', 'G', 'G', 'D', 'Em', 'D', 'G', 'D', 'D', 'G'];
        const notes = [...tune(verse, 'box', 0.3), ...tune(middle, 'box', 0.3, 24)];
        bars.forEach((chord, bar) => {  // a waltz: the bass, then two light chords
            const [low, mid, high] = CHORDS[chord], at = bar * 3;
            notes.push([at, 'soft', low, 0.26, 2.6], [at + 1, 'soft', mid, 0.1, 0.8], [at + 1, 'soft', high, 0.1, 0.8], [at + 2, 'soft', mid, 0.08, 0.8], [at + 2, 'soft', high, 0.08, 0.8]);
        });
        return { bpm: 118, beats: 48, notes };
    }

    function halls() {
        const line = 'G4:1.5 F4:.5 E4 D4 C4 D4 E4 C4 D4:.5 E4:.5 F4:.5 D4:.5 E4:1.5 D4:.5 C4 B3 C4:2';
        const middle = 'D4:1.5 E4:.5 F4 D4 E4:1.5 F4:.5 G4 D4 E4:.5 F#4:.5 G4 A4:.5 B4:.5 C5 B4 A4 G4:2';
        const last = 'G4:1.5 F4:.5 E4 D4 C4 D4 E4 C4 A4:.5 A4:.5 A4:.5 A4:.5 G4:1.5 F4:.5 E4 D4 C4:2';
        const notes = [...tune(line, 'box', 0.28), ...tune(line, 'box', 0.28, 16), ...tune(middle, 'box', 0.28, 32), ...tune(last, 'box', 0.28, 48)];
        // Two chords a bar
        'C C C C G C G C C C C C G C G C G G C G Em G D G C C C C F C G C'.split(' ').forEach((chord, half) => {
            const [low, mid, high] = CHORDS[chord], at = half * 2;
            notes.push([at, 'bass', low, 0.24, 1], [at + 1, 'soft', mid, 0.1, 0.7], [at + 1, 'soft', high, 0.1, 0.7]);
        });
        for (let beat = 0; beat < 64; beat++) notes.push([beat, 'bells', '', beat % 2 ? 0.05 : 0.09, 0], [beat + 0.5, 'bells', '', 0.035, 0]);
        return { bpm: 138, beats: 64, notes };
    }

    function lofi() {
        const bars = ['F', 'G', 'Em', 'Am', 'F', 'G', 'C', 'C'], notes = [];
        const top = { F: 'A4 C5 E5 C5', G: 'B4 D5 G5 D5', Em: 'G4 B4 D5 B4', Am: 'A4 C5 G5 E5', C: 'G4 C5 E5 D5' };
        for (let bar = 0; bar < 16; bar++) {
            const chord = bars[bar % 8], [low, mid, high] = CHORDS[chord], at = bar * 4, picks = top[chord].split(' ');
            [low, mid, high].forEach(n => notes.push([at, 'pad', n, 0.045, 4]));
            notes.push([at, 'bass', low, 0.3, 1.4], [at + 2.5, 'bass', low, 0.22, 1]);
            [0, 0.5, 1.5, 2, 2.5, 3.5].forEach((beat, i) => notes.push([at + beat, 'pluck', picks[i % 4], i % 3 ? 0.075 : 0.11, 0.5]));
            notes.push([at, 'kick', '', 0.5, 0], [at + 2.5, 'kick', '', 0.38, 0], [at + 1, 'snap', '', 0.12, 0], [at + 3, 'snap', '', 0.12, 0]);
            for (let beat = 0.5; beat < 4; beat += 1) notes.push([at + beat, 'hat', '', 0.035, 0]);
        }
        // The melody comes in the second time round
        notes.push(...tune('E5:2 C5 D5 D5:1.5 B4:.5 G4:2 B4 D5 G5:2 E5:3 - C5 D5 E5 G5 D5:2 B4:2 C5:3 E5 C5:2 -:2', 'box', 0.16, 32));
        return { bpm: 92, beats: 64, notes };
    }
    const TUNES = { wrapped: lofi, recap: carol, results: halls };

    /* ---------------------------------------------------------------- Instruments */
    let ctx = null, out = null, noise = null;
    function wake() {
        if (!ctx) {
            const Audio = window.AudioContext || window.webkitAudioContext;
            if (!Audio) return false;
            ctx = new Audio();
            // Everything goes through one soft room
            out = ctx.createGain();
            const tone = ctx.createBiquadFilter(), dry = ctx.createGain(), wet = ctx.createGain(), room = ctx.createConvolver();
            const length = Math.floor(ctx.sampleRate * 1.8), ir = ctx.createBuffer(2, length, ctx.sampleRate);
            for (let c = 0; c < 2; c++) {
                const d = ir.getChannelData(c);
                for (let i = 0; i < length; i++) d[i] = (Math.random() * 2 - 1) * (1 - i / length) ** 3;
            }
            room.buffer = ir;
            out.gain.value = 0.3; dry.gain.value = 0.8; wet.gain.value = 0.25;
            tone.type = 'lowpass'; tone.frequency.value = 6500;
            out.connect(tone); tone.connect(dry); tone.connect(room); room.connect(wet);
            dry.connect(ctx.destination); wet.connect(ctx.destination);
            noise = ctx.createBuffer(1, ctx.sampleRate, ctx.sampleRate);
            const d = noise.getChannelData(0);
            for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
        }
        return true;
    }
    const channel = volume => { const g = ctx.createGain(); g.gain.value = volume; g.connect(out); return g; };
    // One oscillator with a quick attack and a natural fade
    function strike(type, freq, t, volume, fade, dest, cutoff) {
        const o = ctx.createOscillator(), g = ctx.createGain();
        o.type = type; o.frequency.value = freq;
        g.gain.setValueAtTime(0.0001, t);
        g.gain.exponentialRampToValueAtTime(volume, t + 0.008);
        g.gain.exponentialRampToValueAtTime(0.0001, t + fade);
        if (cutoff) { const f = ctx.createBiquadFilter(); f.type = 'lowpass'; f.frequency.value = cutoff; o.connect(f); f.connect(g); } else o.connect(g);
        g.connect(dest);
        o.start(t); o.stop(t + fade + 0.05);
        return o;
    }
    function hiss(t, volume, fade, type, freq, dest) {
        const s = ctx.createBufferSource(), f = ctx.createBiquadFilter(), g = ctx.createGain();
        s.buffer = noise; f.type = type; f.frequency.value = freq;
        g.gain.setValueAtTime(volume, t);
        g.gain.exponentialRampToValueAtTime(0.0001, t + fade);
        s.connect(f); f.connect(g); g.connect(dest);
        s.start(t, Math.random() * 0.5); s.stop(t + fade + 0.02);
        return f;
    }
    const VOICES = {
        box: (f, t, v, len, dest) => { strike('sine', f, t, v, 1.4, dest); strike('sine', f * 4, t, v * 0.07, 0.35, dest); },
        soft: (f, t, v, len, dest) => strike('triangle', f, t, v, Math.max(0.35, len), dest, 1400),
        pluck: (f, t, v, len, dest) => strike('triangle', f, t, v, 0.5, dest, 2600),
        bass: (f, t, v, len, dest) => strike('triangle', f, t, v, Math.max(0.5, len), dest, 500),
        pad(f, t, v, len, dest) {
            const g = ctx.createGain(), filter = ctx.createBiquadFilter();
            filter.type = 'lowpass'; filter.frequency.value = 1000;
            g.gain.setValueAtTime(0.0001, t); g.gain.linearRampToValueAtTime(v, t + 0.4);
            g.gain.setValueAtTime(v, t + len - 0.2); g.gain.linearRampToValueAtTime(0.0001, t + len + 0.35);
            [-5, 5].forEach(cents => { const o = ctx.createOscillator(); o.type = 'triangle'; o.frequency.value = f; o.detune.value = cents; o.connect(filter); o.start(t); o.stop(t + len + 0.4); });
            filter.connect(g); g.connect(dest);
        },
        kick(f, t, v, len, dest) { const o = strike('sine', 110, t, v, 0.28, dest); o.frequency.setValueAtTime(110, t); o.frequency.exponentialRampToValueAtTime(45, t + 0.16); },
        snap: (f, t, v, len, dest) => hiss(t, v, 0.13, 'bandpass', 1900, dest),
        hat: (f, t, v, len, dest) => hiss(t, v, 0.05, 'highpass', 7000, dest),
        bells: (f, t, v, len, dest) => hiss(t, v, 0.09, 'bandpass', 5600, dest),
    };

    /* ---------------------------------------------------------------- One story */
    const SCALE = ['C5', 'D5', 'E5', 'G5', 'A5', 'C6'];
    HG.storySound = function (story) {
        const button = story.querySelector('[data-wr-sound]'), make = TUNES[story.dataset.music];
        if (!button || !make) return;
        let song = null, music = null, effects = null, timer = 0, next = 0, startAt = 0, open = false, paused = false, first = true;
        const beat = () => 60 / song.bpm;
        const show = () => button.setAttribute('aria-pressed', String(wanted));
        const live = () => open && wanted && ctx && ctx.state === 'running';
        const chime = (note, after, volume) => { if (live()) VOICES.box(hz(note), ctx.currentTime + after, volume, 1, effects); };

        // The notes of the next half second, again and again: a pause of the sound leaves no hole
        function feed() {
            if (!live()) return;
            for (;;) {
                const turn = Math.floor(next / song.notes.length), [at, voice, note, volume, length] = song.notes[next % song.notes.length];
                const t = startAt + (turn * song.beats + at) * beat();
                if (t > ctx.currentTime + 0.5) return;
                if (t > ctx.currentTime - 0.05) VOICES[voice](note ? hz(note) : 0, Math.max(t, ctx.currentTime), volume, length * beat(), music);
                next += 1;
            }
        }
        function start() {
            if (!open || !wanted || !wake()) return;
            if (!music) {
                song ??= (tuneOf => ({ ...tuneOf, notes: tuneOf.notes.sort((a, b) => a[0] - b[0]) }))(make());
                music = channel(0.0001); effects = channel(0.8);
                next = 0; startAt = ctx.currentTime + 0.15;
                music.gain.setTargetAtTime(0.75, ctx.currentTime, 0.5);
                timer = setInterval(feed, 100);
            }
            settle();
        }
        function stop() {
            clearInterval(timer);
            if (!music) return;
            const ends = [music, effects];
            ends.forEach(g => { g.gain.cancelScheduledValues(ctx.currentTime); g.gain.setTargetAtTime(0, ctx.currentTime, 0.12); });
            music = effects = null;
            setTimeout(() => { ends.forEach(g => g.disconnect()); if (!open && ctx.state === 'running') ctx.suspend(); }, 700);
        }
        // Silent while the story is paused or its tab hidden
        function settle() {
            if (!ctx) return;
            if (open && wanted && !paused && !document.hidden) { ctx.resume().then(feed).catch(() => {}); } else if (open && ctx.state === 'running') ctx.suspend();
        }

        story.addEventListener('story:open', () => { open = true; first = true; paused = false; show(); start(); });
        story.addEventListener('story:close', () => { open = false; stop(); });
        story.addEventListener('story:pause', e => { paused = e.detail; settle(); });
        document.addEventListener('visibilitychange', settle);
        // The first click or key lets the sound out when the story opened by itself
        ['pointerup', 'keydown'].forEach(type => document.addEventListener(type, () => { if (open && wanted && !paused && (!ctx || ctx.state !== 'running')) start(); }, true));
        button.addEventListener('click', e => {
            e.stopPropagation();
            wanted = !wanted;
            try { localStorage.setItem(KEY, wanted ? '1' : '0'); } catch (err) { /* private mode */ }
            show();
            if (wanted) start(); else stop();
        });

        story.addEventListener('story:slide', e => {
            const slide = e.detail, turn = [...story.querySelectorAll('.wr-slide')].indexOf(slide);
            const later = (seconds, play) => setTimeout(() => { if (slide.classList.contains('is-active')) play(); }, seconds * 1000);
            if (!live()) { first = false; return; }
            // The page turns: a breath of air and a note, a little higher each time
            if (!first) {
                const air = hiss(ctx.currentTime, 0.1, 0.32, 'bandpass', 700, effects);
                air.frequency.exponentialRampToValueAtTime(3200, ctx.currentTime + 0.25);
                chime(SCALE[turn % SCALE.length], 0.05, 0.1);
            }
            first = false;
            // A figure that counts up: small ticks, slower and slower, then two notes when it is there
            if (slide.querySelector('.wr-big [data-count], .wr-big [data-flakes], .wr-ring [data-count], .wr-big[data-count]')) {
                for (let i = 0; i < 12; i++) later(0.28 + 1.2 * (i / 12) ** 1.7, () => { if (live()) strike('triangle', 900 + i * 45, ctx.currentTime, 0.035, 0.05, effects); });
                later(1.55, () => { chime('E6', 0, 0.1); chime('G6', 0.09, 0.1); });
            }
            // A note as each place of the top is revealed, higher and higher, then a fanfare for the winner
            const podium = Number(slide.dataset.podium) || 0;
            for (let i = 0; i < podium; i++) later(0.7 + i * 1.5, () => chime((slide.dataset.low != null ? ['E4', 'G4', 'A4', 'B4', 'C5'] : ['C5', 'E5', 'G5', 'C6', 'E6'])[Math.max(0, 5 - podium) + i], 0, 0.22));
            if (slide.dataset.winner != null) later(0.2, () => ['C5', 'E5', 'G5', 'C6', 'G5', 'C6', 'E6'].forEach((note, i) => chime(note, i * 0.13, 0.22)));
        });
    };
})();
