/* Shared ECharts helpers for every Hourglass chart (loaded right after echarts.min.js).

   One look everywhere: the Arène tooltip (values sorted, colored chips, total, notes on unfinished periods),
   a dashed aiming line that follows the pointer, the hovered series in front and the others faded, a zoom
   slider under long time series, the wheel and a drag to zoom and move in the bigger view, and charts that resize
   with their box (tabs shown later, phone rotation). */
(function () {
    const HG = (window.HG = window.HG || {});
    const esc = v => (HG.esc ? HG.esc(v) : String(v ?? ''));
    const T = (fr, en, vars) => HG.tr(fr, en, vars);

    // Locale-aware number formatting, consistent with the server-side `num` Jinja filter
    HG.fmt = function (value, decimals = 0) {
        return Number(value || 0).toLocaleString(HG.locale, {
            minimumFractionDigits: decimals,
            maximumFractionDigits: decimals,
        });
    };

    // Values of the complete, measured periods only (average of the per-period charts)
    HG.measuredValues = function (values, series) {
        const end = series.partial && values.length > 1 ? values.length - 1 : values.length;
        const start = Math.min(series.estimated || 0, end);
        const measured = values.slice(start, end);
        return measured.length ? measured : values.slice(0, end);
    };

    const DARK = {
        text: '#e3e5e8',
        muted: '#a3a6b0',
        faint: '#6b6f78',
        strong: '#fff',
        grid: 'rgba(255, 255, 255, 0.06)',
        axis: 'rgba(255, 255, 255, 0.12)',
        gold: '#fbbf3c',
        panel: '#14161f',
    };
    const LIGHT = {
        text: '#22242e',
        muted: '#5d6170',
        faint: '#868a98',
        strong: '#14151e',
        grid: 'rgba(20, 21, 30, 0.07)',
        axis: 'rgba(20, 21, 30, 0.16)',
        gold: '#b7790a',
        panel: '#ffffff',
    };
    const isLight = () => document.documentElement.dataset.theme === 'light';
    const C = Object.assign({}, isLight() ? LIGHT : DARK);
    HG.chartColors = C;

    /* Light theme (theme.js): the charts are written with the dark colors; every drawing swaps them for their light
       version, and a change of theme draws the charts already on the page again with the other set. */
    const SWAP = [
        ['#e3e5e8', '#22242e'], ['#a3a6b0', '#5d6170'], ['#6b6f78', '#868a98'], ['#f2f3f5', '#14151e'], ['#14161f', '#ffffff'],
        ['#55585f', '#b5b8c2'], ['#fbbf3c', '#b7790a'], ['rgba(10, 11, 19, 0.97)', 'rgba(255, 255, 255, 0.98)'],
        ['#d0d2d8', '#2e313c'], ['#c9ccd3', '#353845'], ['#0b0b13', '#fffffe'], ['#fff', '#14151f'], ['#ffffff', '#14151d'],
    ];
    const WHITE_A = /^rgba\(\s*255\s*,\s*255\s*,\s*255\s*,\s*([\d.]+)\s*\)$/;
    const INK_A = /^rgba\(\s*20\s*,\s*21\s*,\s*30\s*,\s*([\d.]+)\s*\)$/;
    function tintValue(v, light) {
        if (typeof v !== 'string') return v;
        const t = v.trim().toLowerCase();
        for (const [d, l] of SWAP) if (t === (light ? d : l)) return light ? l : d;
        const m = (light ? WHITE_A : INK_A).exec(t);
        if (m) return light ? `rgba(20, 21, 30, ${Math.min(1, Number(m[1]) * 1.15).toFixed(3)})` : `rgba(255, 255, 255, ${(Number(m[1]) / 1.15).toFixed(3)})`;
        return v;
    }
    function tint(o, light, depth = 0) {
        if (depth > 12 || o == null) return o;
        if (Array.isArray(o)) return o.map(x => tint(x, light, depth + 1));
        if (typeof o === 'object') {
            if (o instanceof Date || typeof o.colorStops !== 'undefined' && !Array.isArray(o.colorStops)) return o;
            const out = {};
            for (const k of Object.keys(o)) out[k] = tint(o[k], light, depth + 1);
            return out;
        }
        return tintValue(o, light);
    }
    HG.tint = option => (isLight() ? tint(option, true) : option);
    document.addEventListener('hg:theme', () => {
        const light = isLight();
        Object.assign(C, light ? LIGHT : DARK);
        (HG.allCharts || []).forEach(chart => {
            if (!chart || chart.isDisposed()) return;
            chart.setOption(tint(chart.getOption(), light), true);
        });
    });
    const DISPLAY = "'Chakra Petch', sans-serif";
    const bodyFont = () => getComputedStyle(document.body).fontFamily || 'sans-serif';

    // Heat scales, from quiet to busiest: the site's violet (voice) or green (messages), dark to light
    // Saturated from the first step (no gray-black for the quiet hours), electric at the top
    HG.HEAT = {
        hours: ['#2e2a8c', '#3c33b3', '#4c3fd6', '#5e4ef0', '#7462ff', '#8f74ff', '#ae86ff', '#d39bff'],
        messages: ['#0b4d3a', '#0d6b4f', '#0f8a63', '#13a877', '#1fc78b', '#3fe0a0', '#6ef0bb', '#a8fcd8'],
    };
    // Position of v between the smallest and the largest non-zero value: the scale spans the real spread
    HG.heatColor = function (metric, v, lo, hi) {
        const scale = HG.HEAT[metric] || HG.HEAT.hours;
        if (!(v > 0)) return 'rgba(255, 255, 255, 0.06)';
        const r = hi > lo ? (v - lo) / (hi - lo) : 1;
        return scale[Math.max(0, Math.min(scale.length - 1, Math.floor(r * scale.length - 1e-9)))];
    };

    /* Shares and rankings (doughnuts, leaderboard race): the Arène colors of the site (blurple, mint, amethyst, gold,
       coral…), toned down a little so they stay calm next to each other; the last one, gray, is for "others" */
    HG.RANK_COLORS = ['#717cf8', '#3bb38c', '#9d7ae0', '#d9a043', '#e0675d', '#4aa3cf', '#c76b9f', '#8fae4c', '#d9814a', '#3fa89a', '#6b6f78'];

    HG.rgba = function (hex, alpha) {
        const h = String(hex).replace('#', '');
        if (!/^[0-9a-f]{6}$/i.test(h)) return hex;
        const n = parseInt(h, 16);
        return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${alpha})`;
    };

    // Vertical fill under a line: the color at the top fading out at the bottom
    HG.areaFill = function (color, top = 0.4, bottom = 0.02) {
        return new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: HG.rgba(color, top) },
            { offset: 1, color: HG.rgba(color, bottom) },
        ]);
    };

    /* ----------------------------------------------------------------------
       Instances: a <canvas> left by the templates becomes a <div> (ECharts draws in its own canvas), one
       instance per element, resized whenever its box changes size.
       ---------------------------------------------------------------------- */
    HG.allCharts = HG.allCharts || [];

    HG.chartBox = function (target) {
        let el = typeof target === 'string' ? document.getElementById(target) : target;
        if (!el) return null;
        if (el.tagName === 'CANVAS') {
            const div = document.createElement('div');
            for (const a of Array.from(el.attributes)) {
                if (a.name === 'id' || a.name.startsWith('data-') || a.name.startsWith('aria-')) div.setAttribute(a.name, a.value);
            }
            div.className = ((el.getAttribute('class') || '') + ' hg-ec').trim();
            div.hidden = el.hidden;
            div.style.width = '100%';
            div.style.height = '100%';
            el.replaceWith(div);
            el = div;
        }
        return el;
    };

    HG.chart = function (target) {
        const el = HG.chartBox(target);
        if (!el) return null;
        let chart = echarts.getInstanceByDom(el);
        if (!chart) {
            chart = echarts.init(el, null, { renderer: 'canvas' });
            if (window.ResizeObserver) {
                let frame = 0;
                new ResizeObserver(() => {
                    cancelAnimationFrame(frame);
                    frame = requestAnimationFrame(() => { if (!chart.isDisposed()) chart.resize(); });
                }).observe(el);
            }
            HG.allCharts.push(chart);
            expandable(chart, el);
        }
        return chart;
    };

    /* ----------------------------------------------------------------------
       Bigger view: a click anywhere on the box of a chart (or its ⤢ button) opens that whole box in a large
       window: the box itself is moved there, so its own buttons (Vocal / Messages, period…), its HTML legends
       and lists keep working, and its charts are drawn taller. Esc, the ✕ or a click beside it puts it back.
       Clicks the box uses itself (buttons, links, a legend entry, the zoom slider, a drag) open nothing; on a
       touch screen a tap on the chart shows its tooltip, the rest of the box and the ⤢ button (touch only) open it.
       A chart opts out with data-no-expand on itself or a parent.
       ---------------------------------------------------------------------- */
    const EXPAND_ICON = '<svg width="14" height="14" viewBox="0 0 9 9" fill="currentColor" shape-rendering="crispEdges" aria-hidden="true"><path d="M0 0h4v1h-3v3h-1zM5 0h4v4h-1v-3h-3zM0 5h1v3h3v1h-4zM8 5h1v4h-4v-1h3z"/></svg>';
    const CARD = '.gray-box, .hg-card, section';
    const OWN_CLICK = 'a, button, input, select, textarea, label, summary, details, [role="button"], [role="tab"], [role="slider"], [data-tip], [contenteditable]';
    const fineHover = () => window.matchMedia && window.matchMedia('(hover: hover) and (pointer: fine)').matches;
    let big = null; // { overlay, card, placeholder, sized: [[element, savedStyle]], back }
    let lastUse = 0; // time of the last click a chart used itself (legend, zoom)

    const cardOf = el => el.closest(CARD);

    function closeBig() {
        if (!big) return;
        const { overlay, card, placeholder, sized, back } = big;
        zoomables(card).forEach(chart => roam(chart, false));
        big = null;
        sized.forEach(([node, style]) => node.setAttribute('style', style));
        card.classList.remove('hg-chart-big-card');
        placeholder.replaceWith(card);
        overlay.remove();
        document.documentElement.classList.remove('hg-chart-big-open');
        document.removeEventListener('keydown', onBigKey);
        resizeCharts(card);
        card.dispatchEvent(new CustomEvent('chart:big', { bubbles: true, detail: false }));
        if (back && back.isConnected) back.focus({ preventScroll: true });
    }
    function onBigKey(e) {
        if (e.key === 'Escape' && !document.querySelector('.hg-select-list')) closeBig();
    }
    function resizeCharts(card) {
        requestAnimationFrame(() => card.querySelectorAll('.hg-chart-expandable').forEach(el => {
            const c = echarts.getInstanceByDom(el);
            if (c && !c.isDisposed()) c.resize();
        }));
    }

    HG.openBigChart = function (card) {
        if (big || !card) return;
        const back = document.activeElement;
        // The box leaves a place of its size behind: nothing moves on the page
        const placeholder = document.createElement('div');
        const cs = getComputedStyle(card);
        placeholder.className = 'hg-chart-big-placeholder';
        placeholder.style.cssText = `height:${card.offsetHeight}px;margin:${cs.margin};grid-column:${cs.gridColumn};grid-row:${cs.gridRow}`;
        card.replaceWith(placeholder);

        const overlay = document.createElement('div');
        overlay.className = 'hg-chart-big';
        overlay.innerHTML = `<div class="hg-chart-big-sheet" role="dialog" aria-modal="true">
            <div class="hg-chart-big-bar"><div class="hg-chart-zoom" hidden>
                <button type="button" data-by="0.6" aria-label="${esc(T('Zoomer', 'Zoom in'))}">+</button>
                <button type="button" data-by="1.67" aria-label="${esc(T('Dézoomer', 'Zoom out'))}">−</button>
                <button type="button" data-by="0">${esc(T('Tout voir', 'See everything'))}</button></div><button type="button" class="hg-chart-big-close"><span>${esc(T('Fermer', 'Close'))}</span><kbd>Esc</kbd></button></div></div>`;
        const sheet = overlay.querySelector('.hg-chart-big-sheet');
        const title = card.querySelector('h2, h3, .hg-card-title');
        if (title) sheet.setAttribute('aria-label', title.textContent.trim().replace(/\s*\?\s*$/, ''));
        card.classList.add('hg-chart-big-card');
        sheet.appendChild(card);
        document.body.appendChild(overlay);
        document.documentElement.classList.add('hg-chart-big-open');

        // Taller charts: each chart gets a share of the window, the boxes between it and the card follow it
        const charts = Array.from(card.querySelectorAll('.hg-chart-expandable')).filter(el => el.offsetParent !== null || !el.closest('[hidden]'));
        const sized = [];
        const keep = node => sized.push([node, node.getAttribute('style') || '']);
        const height = Math.max(320, Math.floor((window.innerHeight * 0.66) / Math.max(1, charts.length)));
        charts.forEach(el => {
            for (let node = el.parentElement; node && node !== card; node = node.parentElement) {
                keep(node);
                node.style.height = 'auto';
                node.style.maxHeight = 'none';
                node.style.minHeight = '0';
            }
            keep(el);
            el.style.height = `${height}px`;
            el.style.maxHeight = 'none';
        });
        big = { overlay, card, placeholder, sized, back };
        zoomables(card).forEach(chart => roam(chart, true));
        showZoomBar();
        resizeCharts(card);
        card.dispatchEvent(new CustomEvent('chart:big', { bubbles: true, detail: true }));  // a page may draw it with more detail
        // Anywhere outside the box closes it, as the button does; not a drag on the chart that ends outside
        let inCard = false;
        overlay.addEventListener('pointerdown', e => { inCard = !!e.target.closest('.hg-chart-big-card'); });
        overlay.addEventListener('dblclick', e => {
            const el = e.target.closest('.hg-chart-roam');
            if (el) HG.zoomBy(echarts.getInstanceByDom(el), 0);
        });
        overlay.addEventListener('click', e => {
            const zoom = e.target.closest('.hg-chart-zoom');
            if (zoom) {
                const by = e.target.closest('[data-by]');
                if (by) zoomables(card).forEach(chart => HG.zoomBy(chart, Number(by.dataset.by)));
                return;
            }
            if (inCard && !e.target.closest('.hg-chart-big-card')) { inCard = false; return; }
            if (!e.target.closest('.hg-chart-big-card') || e.target.closest('.hg-chart-big-close')) closeBig();
        });
        document.addEventListener('keydown', onBigKey);
        overlay.querySelector('.hg-chart-big-close').focus({ preventScroll: true });
    };

    /* Zoom of the bigger view: the wheel (or two fingers), a drag to move, the buttons above, a double click to see
       everything again. For charts that go along a date or a long list; nothing in the normal view, where the wheel
       scrolls the page. A page with its own zoom (data-zoom="chart id", or an "inside" one) keeps it. */
    const ROAM = 'hg-roam', ROAM_MIN = 25; // fewer points than that are all readable at once
    const one = v => (Array.isArray(v) ? v[0] : v);
    const inBig = el => !!(big && big.card.contains(el));
    const zoomables = card => Array.from(card.querySelectorAll('.hg-chart-roam')).map(el => echarts.getInstanceByDom(el)).filter(Boolean);

    function withRoam(option, el) {
        const x = one(option.xAxis), y = one(option.yAxis), own = option.dataZoom || [];
        const count = !x ? 0 : x.type === 'category' ? (x.data || []).length
            : x.type === 'time' ? Math.max(0, ...(option.series || []).map(s => (s && s.data ? s.data.length : 0))) : 0;
        const on = count >= ROAM_MIN && y && y.type !== 'category' && !own.some(z => z.type === 'inside')
            && !(el.id && document.querySelector(`[data-zoom="${el.id}"]`));
        el.classList.toggle('hg-chart-roam', !!on);
        if (!on) return option;
        const slider = own[0] || {};
        return Object.assign({}, option, { dataZoom: own.concat({
            type: 'inside', id: ROAM, xAxisIndex: 0, filterMode: slider.filterMode || 'filter', disabled: !inBig(el),
            zoomOnMouseWheel: true, moveOnMouseMove: true, moveOnMouseWheel: false,
            minValueSpan: slider.minValueSpan, minSpan: slider.minValueSpan ? undefined : Math.min(100, 600 / count),
        }) });
    }
    function roam(chart, on) {
        const slider = (chart.getOption().dataZoom || []).some(z => z.type === 'slider');
        if (!on && !slider) HG.zoomBy(chart, 0); // no slider to come back with: the whole chart again
        chart.setOption({ animationDurationUpdate: on || slider ? 0 : 300, dataZoom: [{ type: 'inside', id: ROAM, disabled: !on }] });
    }
    function showZoomBar() {
        if (big) big.overlay.querySelector('.hg-chart-zoom').hidden = !zoomables(big.card).length;
    }
    // Closer (by < 1), further (by > 1) or everything (0), around the middle of what is shown
    HG.zoomBy = function (chart, by) {
        const done = new Set();
        ((chart && chart.getOption().dataZoom) || []).forEach((z, i) => {
            const axis = (z.yAxisIndex != null && z.xAxisIndex == null) || z.orient === 'vertical' ? 'y' : 'x';
            if (done.has(axis)) return; // the slider and the wheel of one axis move together
            done.add(axis);
            const middle = (z.start + z.end) / 2, half = by ? Math.min(50, (z.end - z.start) / 2 * by) : 50;
            const start = Math.max(0, Math.min(100 - half * 2, middle - half));
            chart.dispatchAction({ type: 'dataZoom', dataZoomIndex: i, start, end: Math.min(100, start + half * 2) });
        });
    };

    function expandable(chart, el) {
        if (el.closest('[data-no-expand]')) return;
        const card = cardOf(el);
        if (!card) return;
        el.classList.add('hg-chart-expandable');
        card.classList.add('hg-chart-card');
        if (getComputedStyle(el).position === 'static') el.style.position = 'relative';
        if (fineHover()) return bindCard(chart, card);
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'hg-chart-expand';
        btn.innerHTML = EXPAND_ICON;
        btn.setAttribute('aria-label', T('Agrandir le graphique', 'Enlarge the chart'));
        btn.title = T('Agrandir', 'Enlarge');
        btn.addEventListener('click', e => { e.stopPropagation(); HG.openBigChart(cardOf(el)); });
        el.appendChild(btn);
        bindCard(chart, card);
    }

    function bindCard(chart, card) {
        // Clicks the chart uses itself: a legend entry, its pages, the zoom slider
        const used = () => { lastUse = Date.now(); };
        ['legendselectchanged', 'legendselected', 'legendunselected', 'legendscroll', 'datazoom'].forEach(ev => chart.on(ev, used));
        if (!card.dataset.hgBig) {
            card.dataset.hgBig = '1';
            let down = null;
            card.addEventListener('pointerdown', e => { down = [e.clientX, e.clientY]; });
            card.addEventListener('click', e => {
                if (big && big.card === card) return; // already open: the box works as usual
                if (down && Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4) return; // a drag
                if (e.target.closest(OWN_CLICK)) return;
                if (!fineHover() && e.target.closest('.hg-chart-expandable')) return; // touch: the tap shows the tooltip
                const sel = window.getSelection && String(window.getSelection());
                if (sel) return; // selecting text
                const at = Date.now();
                setTimeout(() => { if (lastUse < at - 5) HG.openBigChart(card); }, 0);
            });
        }
    }

    /* ----------------------------------------------------------------------
       Arène shapes (the site's style: square, corners cut on the slant)
       - vertical bars become square columns with the top right corner cut, like the cards and buttons;
       - points of the curves are diamonds rather than dots.
       Stacked bars and the horizontal race bars stay plain squares.
       ---------------------------------------------------------------------- */
    const CUT = 7;

    function cutBarSeries(s, index, count) {
        const maxWidth = s.barMaxWidth || 34;
        const data = (s.data || []).map((d, i) => (d && typeof d === 'object' && !Array.isArray(d)
            ? Object.assign({}, d, { value: [i, d.value] })
            : { value: [i, d] }));
        const hover = s.emphasis && s.emphasis.itemStyle && s.emphasis.itemStyle.color;
        return {
            type: 'custom',
            name: s.name,
            id: s.id,
            yAxisIndex: s.yAxisIndex || 0,
            xAxisIndex: s.xAxisIndex || 0,
            data,
            encode: { x: 0, y: 1, tooltip: 1 },
            itemStyle: Object.assign({}, s.itemStyle, { borderRadius: 0 }),
            markLine: s.markLine,
            tooltip: s.tooltip,
            z: s.z,
            clip: true,
            renderItem(params, api) {
                const v = api.value(1);
                if (v == null || isNaN(v) || v <= 0) return null;
                const base = api.coord([api.value(0), 0]);
                const top = api.coord([api.value(0), v]);
                const band = api.size([1, 0])[0];
                const gap = count > 1 ? 4 : 0;
                const width = Math.max(2, Math.min(maxWidth, (band * 0.72 - gap * (count - 1)) / count));
                const center = base[0] + (index - (count - 1) / 2) * (width + gap);
                const left = center - width / 2, right = center + width / 2;
                const bottom = base[1], high = Math.min(top[1], bottom);
                const cut = Math.min(CUT, width * 0.45, bottom - high);
                const style = api.style();
                return {
                    type: 'polygon',
                    shape: { points: [[left, bottom], [left, high], [right - cut, high], [right, high + cut], [right, bottom]] },
                    style,
                    emphasis: { style: hover ? { fill: hover } : { shadowBlur: 14, shadowColor: 'rgba(255, 255, 255, 0.25)' } },
                };
            },
        };
    }

    function areneShapes(option) {
        const series = option.series;
        if (!Array.isArray(series)) return option;
        const isVertical = !option.yAxis || (Array.isArray(option.yAxis) ? option.yAxis[0] : option.yAxis).type !== 'category';
        const plain = series.filter(s => s && s.type === 'bar' && !s.stack && !s.realtimeSort && isVertical);
        option.series = series.map(s => {
            if (!s) return s;
            if (s.type === 'bar') {
                if (plain.includes(s)) return cutBarSeries(s, plain.indexOf(s), plain.length);
                return Object.assign({}, s, { itemStyle: Object.assign({}, s.itemStyle, { borderRadius: 0 }) });
            }
            if (s.type === 'line' && !s.symbol) return Object.assign({ symbol: 'diamond' }, s, { symbolSize: (s.symbolSize || 7) + 2 });
            return s;
        });
        return option;
    }

    // Draw (or redraw from scratch) a chart: the shared look is added to the page's option
    HG.draw = function (target, option) {
        const chart = target && typeof target.setOption === 'function' ? target : HG.chart(target);
        if (!chart) return null;
        const sliding = option.dataZoom && option.dataZoom.length;
        option = HG.tint(areneShapes(withRoam(option, chart.getDom())));
        chart.setOption(Object.assign({
            animationDuration: 500,
            animationEasing: 'cubicOut',
            // A chart with a zoom slider redraws at every move of the handles: animating each redraw made the curves
            // lag behind the slider and jump around (the first drawing keeps its animation)
            animationDurationUpdate: sliding || inBig(chart.getDom()) ? 0 : 300,
            textStyle: { fontFamily: bodyFont(), color: C.muted },
        }, option), true);
        showZoomBar();
        return chart;
    };

    /* ----------------------------------------------------------------------
       Axes, grid, legend, zoom
       ---------------------------------------------------------------------- */
    HG.grid = function (extra) {
        return Object.assign({ left: 8, right: 14, top: 24, bottom: 8, containLabel: true }, extra);
    };

    HG.categoryAxis = function (labels, extra) {
        return Object.assign({
            type: 'category',
            data: labels,
            boundaryGap: true,
            axisLine: { lineStyle: { color: C.axis } },
            axisTick: { show: false },
            axisLabel: { color: C.muted, hideOverlap: true },
            splitLine: { show: false },
        }, extra);
    };

    HG.valueAxis = function (extra) {
        const axis = Object.assign({
            type: 'value',
            min: 0,
            axisLabel: { color: C.muted, formatter: v => HG.fmt(v) },
            splitLine: { lineStyle: { color: C.grid } },
            axisLine: { show: false },
            splitNumber: 5,
        }, extra);
        if (extra && extra.axisLabel) axis.axisLabel = Object.assign({ color: C.muted, formatter: v => HG.fmt(v) }, extra.axisLabel);
        return axis;
    };

    /* Lower bound of a value axis fitted to what is shown (zoomed period included): a little under the lowest visible
       value, never below zero. For curves; bars keep their zero base. */
    HG.fitMin = function (value) {
        const span = value.max - value.min;
        if (!(value.min > 0) || !(span > 0)) return 0;
        const lowered = value.min - span * 0.12;
        if (lowered <= 0) return 0;
        const step = Math.pow(10, Math.floor(Math.log10(lowered)));
        return Math.floor(lowered / step) * step;
    };

    // Time axis: "21h" within a day, the date at midnight (ECharts puts its ticks on round hours and days)
    HG.timeAxis = function (extra) {
        return Object.assign({
            type: 'time',
            boundaryGap: false,
            axisLine: { lineStyle: { color: C.axis } },
            axisTick: { show: false },
            splitLine: { show: false },
            axisLabel: {
                color: C.muted,
                hideOverlap: true,
                formatter: v => {
                    const d = new Date(v);
                    if (d.getHours() === 0 && d.getMinutes() === 0) {
                        return `{day|${d.toLocaleDateString(HG.locale, { weekday: 'short', day: 'numeric' })}}`;
                    }
                    return HG.lang === 'fr' ? `${d.getHours()}h${d.getMinutes() ? String(d.getMinutes()).padStart(2, '0') : ''}`
                        : d.toLocaleTimeString(HG.locale, { hour: 'numeric', minute: d.getMinutes() ? '2-digit' : undefined });
                },
                rich: { day: { color: C.text, fontWeight: 600 } },
            },
        }, extra);
    };

    HG.legend = function (extra) {
        // One line, scrolled with arrows when it does not fit (phones), so it never runs into the chart
        return Object.assign({
            type: 'scroll',
            pageIconColor: C.text,
            pageIconInactiveColor: '#55585f',
            pageIconSize: 10,
            pageTextStyle: { color: C.muted },
            top: 0,
            left: 0,
            icon: 'path://M3,0 L12,0 L9,10 L0,10 Z',
            itemWidth: 12,
            itemHeight: 10,
            itemGap: 14,
            textStyle: { color: C.text, fontFamily: bodyFont(), fontSize: 12 },
            inactiveColor: '#55585f',
        }, extra);
    };

    /* Zoom for long series: a slider under the chart showing the whole curve; its handles pick the period and
       dragging its middle moves it. No zoom on the chart itself, except in the bigger view (withRoam): it took the
       mouse wheel (the page stopped scrolling over the chart) and, on phones, the finger. Returns { dataZoom, bottom } (room left for the slider). */
    HG.zoom = function (count, opts = {}) {
        if (count < (opts.min || 40)) return { dataZoom: [], bottom: 8 };
        const fmt = opts.label || (v => (typeof v === 'number' ? new Date(v).toLocaleString(HG.locale, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : v));
        return {
            bottom: 58,
            dataZoom: [
                // Néo Arène: a taller bar and wide handles, easy to grab (with the mouse or a finger)
                { type: 'slider', filterMode: 'filter', height: 30, bottom: 8, borderColor: 'transparent', backgroundColor: 'rgba(255, 255, 255, 0.04)',
                    fillerColor: 'rgba(113, 124, 248, 0.18)', showDetail: !opts.compact,
                    dataBackground: { lineStyle: { color: '#8b80ea', opacity: 0.5 }, areaStyle: { color: 'rgba(139, 128, 234, 0.15)' } },
                    selectedDataBackground: { lineStyle: { color: '#8b80ea' }, areaStyle: { color: 'rgba(139, 128, 234, 0.3)' } },
                    handleIcon: 'path://M4,0 L14,0 L10,30 L0,30 Z', handleSize: '110%',
                    handleStyle: { color: '#717cf8', borderColor: '#717cf8' },
                    // the grip above the bar moves the whole window: thicker, so it is a real target
                    moveHandleSize: 10, moveHandleStyle: { color: 'rgba(113, 124, 248, 0.55)' },
                    emphasis: { handleStyle: { color: '#b1a8f5' }, moveHandleStyle: { color: '#8b93ff' } },
                    textStyle: { color: C.muted, fontSize: 11 }, labelFormatter: v => fmt(v), brushSelect: false,
                    minValueSpan: opts.minSpan },
            ],
        };
    };

    /* ----------------------------------------------------------------------
       Tooltip: one Arène look; tipHtml builds its content
       ---------------------------------------------------------------------- */
    HG.tooltip = function (extra) {
        return Object.assign({
            trigger: 'axis',
            confine: true,
            enterable: false,
            transitionDuration: 0.15,
            backgroundColor: 'rgba(10, 11, 19, 0.97)',
            borderColor: 'rgba(255, 255, 255, 0.1)',
            borderWidth: 1,
            padding: [10, 12],
            textStyle: { color: C.text, fontFamily: bodyFont(), fontSize: 12.5 },
            extraCssText: 'box-shadow: 0 10px 30px rgba(0, 0, 0, 0.45); border-radius: 0; min-width: 170px; '
                + 'clip-path: polygon(9px 0, 100% 0, 100% calc(100% - 9px), calc(100% - 9px) 100%, 0 100%, 0 9px);',
            axisPointer: { type: 'line', lineStyle: { color: 'rgba(255, 255, 255, 0.35)', type: 'dashed' } },
        }, extra);
    };

    // Bars: a soft band behind the hovered category rather than a line
    HG.barPointer = { type: 'shadow', shadowStyle: { color: 'rgba(255, 255, 255, 0.04)' } };

    /* rows: [{color, name, value (text), pct?, big?, dim?}]; opts: {total (text), notes: [text]} */
    HG.tipHtml = function (title, rows, opts = {}) {
        const big = rows.length === 1 && rows[0].big !== false;
        let html = title ? `<div style="font:700 11.5px ${DISPLAY};letter-spacing:.06em;text-transform:uppercase;color:${C.muted};margin-bottom:6px">${esc(title)}</div>` : '';
        html += rows.map(r => big
            ? `<div style="display:flex;align-items:baseline;gap:8px"><i style="width:10px;height:9px;background:${r.color};align-self:center;transform:skewX(-14deg)"></i>`
              + `<span style="font:700 22px ${DISPLAY};color:${C.strong}">${esc(r.value)}</span><span style="color:${C.muted}">${esc(r.name)}</span></div>`
            : `<div style="display:flex;align-items:center;gap:8px;padding:2px 0;${r.dim ? 'opacity:.55;' : ''}">`
              + `<i style="width:10px;height:9px;flex:none;background:${r.color};transform:skewX(-14deg)"></i>`
              + `<span style="color:${C.text};max-width:190px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(r.name)}</span>`
              + `<b style="margin-left:auto;padding-left:14px;font:600 13px ${DISPLAY};color:${C.strong}">${esc(r.value)}</b>`
              + (r.pct != null ? `<span style="color:${C.muted};font-size:11px;width:40px;text-align:right">${esc(r.pct)}</span>` : '')
              + '</div>').join('');
        if (opts.sub) html += `<div style="margin-top:4px;color:${C.muted};font-size:11.5px">${esc(opts.sub)}</div>`;
        if (opts.total != null) {
            html += `<div style="display:flex;border-top:1px solid rgba(255,255,255,.08);margin-top:6px;padding-top:6px;color:${C.text}">`
                + `${esc(T('Total', 'Total'))}<b style="margin-left:auto;font:600 13px ${DISPLAY};color:${C.strong}">${esc(opts.total)}</b>`
                + (opts.pctColumn ? '<span style="width:40px"></span>' : '') + '</div>';
        }
        (opts.notes || []).filter(Boolean).forEach(n => {
            html += `<div style="margin-top:6px;color:#fbbf24;font-size:11.5px;max-width:240px;white-space:normal">${esc(n)}</div>`;
        });
        return html;
    };

    // Rows of an axis tooltip, highest first (series of a stack read best that way)
    HG.sortedRows = function (params, format) {
        return params
            .filter(p => p.value != null && !(Array.isArray(p.value) && p.value[1] == null) && !p.seriesId?.startsWith('hg-hidden'))
            .map(p => ({ color: p.color && p.color.colorStops ? p.color.colorStops[0].color : p.color, name: p.seriesName, raw: Array.isArray(p.value) ? p.value[1] : p.value, p }))
            .sort((a, b) => b.raw - a.raw)
            .map(r => ({ color: r.color, name: r.name, value: format(r.raw, r.p), raw: r.raw }));
    };

    /* ----------------------------------------------------------------------
       Unfinished and estimated periods
       - the last bar of a running month / today: faded with a dashed outline;
       - estimated months (before October 2024 the old bot only kept totals): faded and hatched.
       ---------------------------------------------------------------------- */
    HG.periodBars = function (values, color, series = {}) {
        const last = values.length - 1;
        const estimated = series.estimated || 0;
        return values.map((v, i) => {
            if (series.partial && i === last) {
                return { value: v, itemStyle: { color: HG.rgba(color, 0.3), borderColor: color, borderWidth: 1.5, borderType: 'dashed' } };
            }
            if (i < estimated) {
                return { value: v, itemStyle: { color: HG.rgba(color, 0.35), borderColor: HG.rgba(color, 0.6), borderWidth: 1,
                    decal: { symbol: 'rect', symbolSize: 1, dashArrayX: [1, 0], dashArrayY: [2, 5], rotation: Math.PI / 4, color: HG.rgba(color, 0.35) } } };
            }
            return v;
        });
    };

    HG.periodNote = function (series, index, total) {
        if (index < (series.estimated || 0)) return T('Estimation : avant octobre 2024, le bot ne gardait que les totaux', 'Estimate: before October 2024, the bot only kept totals');
        if (!series.partial || index !== total - 1) return '';
        return series.partial === 'month'
            ? T('Mois en cours : données partielles', 'Current month: data still coming in')
            : T('Aujourd’hui : journée en cours', 'Today: day still in progress');
    };

    /* ----------------------------------------------------------------------
       Shared charts
       ---------------------------------------------------------------------- */
    const metricText = (metric, v) => (metric === 'hours' ? `${HG.fmt(v, 1)} h` : T('{n} messages', '{n} messages', { n: HG.fmt(v) }));
    HG.metricText = metricText;

    /* Activity over time (Analytics page and profiles).
       series: {labels, partial?, estimated?}; values: numbers; mode 'period' (bars + average) or 'cumul' (area) */
    HG.trendOption = function ({ labels, values, series = {}, metric, cumul, color, perLabel }) {
        const zoom = HG.zoom(labels.length, { min: 40, compact: true, label: v => v });
        const axisY = HG.valueAxis({ axisLabel: { formatter: v => (metric === 'hours' ? `${HG.fmt(v)} h` : HG.fmt(v)) } });
        const base = {
            grid: HG.grid({ top: 28, bottom: zoom.bottom }),
            xAxis: HG.categoryAxis(labels, { boundaryGap: !cumul }),
            yAxis: axisY,
            dataZoom: zoom.dataZoom,
        };
        if (cumul) {
            return Object.assign(base, {
                tooltip: HG.tooltip({ formatter: ps => HG.tipHtml(ps[0].name, [{ color, name: T('au total', 'in total'), value: metricText(metric, ps[0].value) }]) }),
                series: [{
                    // One point per month / day, straight segments (hidden past 40 points, shown on hover)
                    type: 'line', name: T('Total cumulé', 'Running total'), data: values, smooth: false,
                    symbol: 'circle', symbolSize: 6, showSymbol: labels.length <= 40,
                    lineStyle: { width: 2, color }, itemStyle: { color, borderColor: '#0b0b13', borderWidth: 2 },
                    areaStyle: { color: HG.areaFill(color, 0.35) },
                }],
            });
        }
        const complete = HG.measuredValues(values, series);
        const avg = complete.reduce((a, b) => a + b, 0) / Math.max(1, complete.length);
        return Object.assign(base, {
            tooltip: HG.tooltip({
                axisPointer: HG.barPointer,
                formatter: ps => {
                    const p = ps[0];
                    const value = values[p.dataIndex] || 0;
                    const delta = avg ? (value - avg) / avg * 100 : 0;
                    const vs = avg ? `${delta >= 0 ? '+' : ''}${HG.fmt(delta, Math.abs(delta) < 10 ? 1 : 0)} % ${T('vs moyenne', 'vs average')}` : null;
                    return HG.tipHtml(p.axisValueLabel || p.name, [
                        { color, name: metric === 'hours' ? T('en vocal', 'in voice') : '', value: metricText(metric, value) },
                    ], { notes: [HG.periodNote(series, p.dataIndex, values.length)], sub: vs });
                },
            }),
            series: [{
                type: 'bar', name: metric === 'hours' ? T('Heures en vocal', 'Voice hours') : T('Messages', 'Messages'),
                data: HG.periodBars(values, color, series), barMaxWidth: 34, itemStyle: { color },
                emphasis: { itemStyle: { color: HG.rgba(color, 0.85) } },
                markLine: avg ? {
                    silent: true, symbol: 'none',
                    lineStyle: { color: '#fbbf24', type: 'dashed', width: 1.5 },
                    label: { position: 'insideStartTop', color: '#fbbf24', fontFamily: DISPLAY, fontWeight: 700,
                        backgroundColor: 'rgba(10, 11, 19, 0.85)', padding: [2, 6],
                        formatter: () => `${T('Moyenne', 'Average')} ${metricText(metric, avg)}${perLabel ? ' / ' + perLabel : ''}` },
                    data: [{ yAxis: Math.round(avg * 10) / 10 }],
                } : undefined,
            }],
        });
    };

    /* Average activity per hour of the day: bars in the heat scale, the busiest hour outlined */
    HG.hourlyOption = function (values, metric) {
        const isVoice = metric === 'hours';
        const max = Math.max(0, ...values);
        const nonZero = values.filter(v => v > 0);
        const lo = nonZero.length ? Math.min(...nonZero) : 0;
        const peak = max > 0 ? values.indexOf(max) : -1;
        const hourLabel = h => (HG.lang === 'fr' ? `${h}h` : `${h}:00`);
        return {
            grid: HG.grid({ top: 16 }),
            xAxis: HG.categoryAxis(values.map((_, h) => hourLabel(h))),
            yAxis: HG.valueAxis({ splitNumber: 4, axisLabel: { formatter: v => HG.fmt(v, Number.isInteger(v) ? 0 : 1) } }),
            tooltip: HG.tooltip({
                axisPointer: HG.barPointer,
                formatter: ps => {
                    const i = ps[0].dataIndex, v = values[i];
                    const pctOfPeak = max ? Math.round(v / max * 100) : 0;
                    return HG.tipHtml(`${hourLabel(i)} – ${hourLabel((i + 1) % 24)}`, [{
                        color: HG.heatColor(metric, v, lo, max),
                        name: isVoice ? T('membre(s) en vocal en moyenne', 'member(s) in voice on average') : T('messages en moyenne', 'messages on average'),
                        value: HG.fmt(v, 1),
                    }], { sub: i === peak ? T('Heure de pointe', 'Peak hour') : (max ? T('{n} % du pic', '{n} % of the peak', { n: pctOfPeak }) : null) });
                },
            }),
            series: [{
                type: 'bar', barCategoryGap: '22%',
                data: values.map((v, i) => ({
                    value: v,
                    itemStyle: { color: HG.heatColor(metric, v, lo, max),
                        borderColor: i === peak ? '#ffffff' : 'transparent', borderWidth: i === peak ? 1.5 : 0 },
                })),
                emphasis: { itemStyle: { shadowBlur: 12, shadowColor: 'rgba(139, 128, 234, 0.5)' } },
            }],
        };
    };

    /* Doughnut: values with their share; hovering a slice brings it out */
    HG.donutOption = function ({ labels, values, colors, format, legend }) {
        const total = values.reduce((a, b) => a + b, 0);
        return {
            tooltip: HG.tooltip({
                trigger: 'item',
                axisPointer: undefined,
                formatter: p => HG.tipHtml(p.name, [{ color: p.color, name: `${HG.fmt(total ? p.value / total * 100 : 0, 1)} %`, value: format(p.value) }]),
            }),
            legend: legend ? HG.legend(legend) : undefined,
            series: [{
                type: 'pie',
                radius: ['56%', '82%'],
                center: legend && legend.orient === 'vertical' ? ['32%', '50%'] : ['50%', legend ? '45%' : '50%'],
                avoidLabelOverlap: true,
                padAngle: 1.5,
                itemStyle: { borderColor: '#0e0f16', borderWidth: 2 },
                label: { show: false },
                labelLine: { show: false },
                // the slice grows on hover; name, value and share are in the tooltip only (no text in the middle)
                emphasis: { scale: true, scaleSize: 8, label: { show: false } },
                data: labels.map((l, i) => ({ name: l, value: values[i], itemStyle: { color: colors[i % colors.length] } })),
            }],
        };
    };

    /* ----------------------------------------------------------------------
       Day x hour heat map. The color bar on the right filters: drag its handles to keep only the busy slots.
       days: [{day_name, day_index, hours: [{hour, voice_hours, messages}]}]
       ---------------------------------------------------------------------- */
    HG.punchOption = function (days, metric) {
        const isVoice = metric === 'hours';
        const val = c => (isVoice ? c.voice_hours : c.messages) || 0;
        const names = days.map(r => (HG.lang === 'fr' ? r.day_name : HG.weekday(r.day_index)));
        const data = [];
        days.forEach((r, d) => (r.hours || []).forEach(c => data.push([c.hour, d, val(c)])));
        const nonZero = data.map(x => x[2]).filter(v => v > 0);
        const lo = nonZero.length ? Math.min(...nonZero) : 0;
        const hi = nonZero.length ? Math.max(...nonZero) : 1;
        return {
            animationDuration: 600,
            grid: { left: 4, right: 8, top: 10, bottom: 4, containLabel: true },
            tooltip: HG.tooltip({
                trigger: 'item',
                axisPointer: undefined,
                formatter: p => {
                    const [h, d, v] = p.value;
                    const hour = x => (HG.lang === 'fr' ? `${x}h` : `${x}:00`);
                    return HG.tipHtml(`${names[d]} · ${hour(h)} – ${hour((h + 1) % 24)}`, [{
                        color: v > 0 ? p.color : '#3a3d46',
                        name: isVoice ? T('de vocal au total', 'of voice in total') : T('messages au total', 'messages in total'),
                        value: isVoice ? `${HG.fmt(v, 1)} h` : HG.fmt(v),
                    }], { sub: v > 0 && hi ? T('{n} % du créneau le plus actif', '{n} % of the busiest slot', { n: Math.round(v / hi * 100) }) : null });
                },
            }),
            xAxis: {
                type: 'category', data: Array.from({ length: 24 }, (_, h) => (h < 10 ? '0' + h : h) + 'h'), position: 'top',
                splitArea: { show: false }, axisLine: { show: false }, axisTick: { show: false },
                axisLabel: { color: C.muted, interval: 2, fontSize: 11, fontWeight: 600 },
            },
            yAxis: {
                type: 'category', data: names, inverse: true, axisLine: { show: false }, axisTick: { show: false },
                axisLabel: { color: C.muted, fontWeight: 600, fontSize: 12 },
            },
            visualMap: {
                // Drawn by HG.punchFilter in HTML (a slider in the site's style): hidden here
                type: 'continuous', min: lo, max: hi, show: false,
                inRange: { color: HG.HEAT[metric] || HG.HEAT.hours },
                outOfRange: { color: 'rgba(255, 255, 255, 0.04)' },
            },
            series: [{
                type: 'heatmap', data,
                itemStyle: { borderColor: '#0e0f16', borderWidth: 3 },
                emphasis: { itemStyle: { borderColor: '#ffffff', borderWidth: 1.5 } },
            }],
        };
    };

    /* The color bar of a heat map, drawn in HTML above the grid (its handles filter the slots); returns the element */
    HG.punchFilter = function (chart, holder, metric) {
        let bar = holder.querySelector('.hg-heat-filter');
        if (!bar) {
            bar = document.createElement('div');
            bar.className = 'hg-heat-filter';
            bar.innerHTML = `<span>${esc(T('Calme', 'Quiet'))}</span><div class="hg-heat-range"><i class="hg-heat-bar"></i>`
                + '<input type="range" min="0" max="100" value="0" step="1" aria-label="' + esc(T('Afficher les créneaux à partir de', 'Show slots from')) + '">'
                + `</div><span>${esc(T('Très actif', 'Busiest'))}</span><output></output>`;
            holder.append(bar);
        }
        const scale = HG.HEAT[metric] || HG.HEAT.hours;
        bar.querySelector('.hg-heat-bar').style.background = `linear-gradient(90deg, ${scale.join(', ')})`;
        const input = bar.querySelector('input');
        const out = bar.querySelector('output');
        const vm = chart.getOption().visualMap[0];
        const apply = () => {
            const pct = Number(input.value);
            const from = vm.min + (vm.max - vm.min) * pct / 100;
            chart.dispatchAction({ type: 'selectDataRange', selected: [from, vm.max] });
            out.textContent = pct ? T('à partir de {n} % du pic', 'from {n} % of the peak', { n: pct }) : '';
        };
        input.value = 0;
        input.oninput = apply;
        apply();
        return bar;
    };

    /* ----------------------------------------------------------------------
       Leaderboard race (Timeline page): the best members by running total, one month per step. It starts on its own
       the first time the card is seen (final standings straight away for visitors who prefer less motion); the
       button pauses, resumes or replays it, and the slider under it picks a month.
       card: [data-race-canvas], [data-race-month], [data-race-play], [data-race-seek]; race: {members, frames}
       opts: {shown: bars on screen (10), unit: 'h' | 'msg', stepMs: () => ms per month, autoplay: true,
              hideZero: no name nor value on rows still at zero, onFrame: i => {}}. Drawing again in the same card stops the previous race.
       ---------------------------------------------------------------------- */
    const ICON = {
        play: '<path d="M2 0h2v9h-2zM4 1h1v7h-1zM5 2h1v5h-1zM6 3h1v3h-1zM7 4h1v1h-1z"/>',
        pause: '<path d="M1 1h3v7h-3zM5 1h3v7h-3z"/>',
        replay: '<path d="M3 0h3v1h-3zM1 1h2v1h-2zM6 1h1v1h-1zM8 1h1v1h-1zM1 2h1v1h-1zM7 2h2v1h-2zM0 3h1v1h-1zM6 3h3v1h-3zM0 4h1v1h-1zM0 5h1v1h-1zM8 5h1v1h-1zM1 6h1v1h-1zM7 6h1v1h-1zM1 7h2v1h-2zM6 7h2v1h-2zM3 8h3v1h-3z"/>',
    };
    const pixelIcon = name => `<svg width="13" height="13" viewBox="0 0 9 9" fill="currentColor" shape-rendering="crispEdges" aria-hidden="true">${ICON[name]}</svg>`;

    HG.memberRace = function (card, race, palette, opts = {}) {
        if (card && card._race) card._race.destroy();
        if (!card || !race || !race.frames || !race.frames.length || !race.members || !race.members.length) {
            if (card) card.hidden = true;
            return null;
        }
        card.hidden = false;
        const box = HG.chartBox(card.querySelector('[data-race-canvas]'));
        const monthEl = card.querySelector('[data-race-month]');
        const playBtn = card.querySelector('[data-race-play]');
        const seek = card.querySelector('[data-race-seek]');
        const shown = Math.max(3, opts.shown || 10);
        const isMsg = opts.unit === 'msg';
        const valueText = v => (isMsg ? HG.fmt(v) : `${HG.fmt(v, 1)} h`);
        const axisText = v => (isMsg ? HG.fmt(v) : `${HG.fmt(v)} h`);
        const stepMs = () => Math.max(150, (opts.stepMs ? opts.stepMs() : 1100));
        // Overtakes and growth play quickly at the start of each month, then the standings hold still until the
        // next one: with many changes at once, slow moves left nothing readable
        const moveMs = () => Math.round(Math.min(420, stepMs() * 0.45));
        const last = race.frames.length - 1;
        const names = race.members.map((m, i) => `${i}`);  // one category per member (two members may share a name)
        const shortName = n => (n.length > 16 ? n.slice(0, 15) + '…' : n);
        const dense = shown > 15;
        const size = dense ? 18 : 22;
        const rich = { name: { color: '#e3e5e8', fontWeight: 600, fontSize: dense ? 11 : 12, padding: [0, 0, 0, 6] } };
        race.members.forEach((m, i) => {
            if (m.avatar) rich['a' + i] = { width: size, height: size, borderRadius: size / 2, backgroundColor: { image: m.avatar.split('?')[0] + '?size=64' } };
        });
        const chart = HG.chart(box);
        let frame = 0, timer = null, seen = null;

        // Each member keeps one color for the whole race (easy to follow when they overtake someone)
        const colors = (palette || HG.RANK_COLORS).slice(0, -1);
        const seriesData = i => race.frames[i].values.map((v, k) => ({
            value: v, name: race.members[k].name,
            itemStyle: { color: colors[k % colors.length] },
        }));
        const monthMark = i => [{
            type: 'text', right: 24, bottom: 28, z: 0, silent: true,
            style: { text: race.frames[i].label, font: "italic 700 40px 'Chakra Petch', sans-serif", fill: 'rgba(255, 255, 255, 0.13)' },
        }];
        const frameNote = i => {
            const f = race.frames[i];
            if (f.partial) return T('Mois en cours : données partielles', 'Current month: data still coming in');
            if (f.estimated) return T('Estimation : avant octobre 2024, le bot ne gardait que les totaux', 'Estimate: before October 2024, the bot only kept totals');
            return '';
        };

        HG.draw(chart, {
            animationDuration: 0,
            animationDurationUpdate: moveMs(),
            animationEasing: 'linear',
            animationEasingUpdate: 'cubicOut',
            grid: { left: 8, right: isMsg ? 84 : 76, top: 8, bottom: 8, containLabel: true },
            xAxis: { type: 'value', max: 'dataMax', splitNumber: 4, axisLabel: { color: C.muted, formatter: axisText },
                splitLine: { lineStyle: { color: C.grid } } },
            yAxis: {
                type: 'category', data: names, inverse: true, max: Math.min(shown, race.members.length) - 1,
                // Names move with their bars (a faster axis left names and bars apart while overtaking)
                animationDuration: 300, animationDurationUpdate: moveMs(), animationEasingUpdate: 'cubicOut',
                axisLine: { show: false }, axisTick: { show: false },
                axisLabel: { formatter: v => (opts.hideZero && !(race.frames[frame].values[Number(v)] > 0) ? ''
                    : (rich['a' + v] ? `{a${v}|}` : '') + `{name|${shortName(race.members[Number(v)].name)}}`), rich },
            },
            tooltip: HG.tooltip({
                trigger: 'item', axisPointer: undefined,
                formatter: p => {
                    const f = race.frames[frame];
                    const gain = f.gains ? f.gains[p.dataIndex] : null;
                    return HG.tipHtml(f.label, [{ color: p.color, name: p.name, value: valueText(p.value) }], {
                        sub: gain ? `+${valueText(gain)} ${T('ce mois-ci', 'this month')}` : '',
                        notes: [frameNote(frame)],
                    });
                },
            }),
            series: [{
                type: 'bar', realtimeSort: true, barCategoryGap: dense ? '18%' : '26%', barMaxWidth: 30, data: seriesData(0),
                label: { show: true, position: 'right', valueAnimation: true, color: '#fff', fontFamily: DISPLAY, fontWeight: 700,
                    fontSize: dense ? 11 : 12, formatter: p => (opts.hideZero && !(p.value > 0) ? '' : valueText(p.value)) },
            }],
            graphic: monthMark(0),
        });

        if (seek) seek.max = String(last);
        function show(i) {
            frame = i;
            if (seek) {
                seek.value = String(i);
                seek.style.setProperty('--seek', `${last ? (i / last) * 100 : 0}%`);
            }
            if (monthEl) monthEl.textContent = race.frames[i].label;
            const ms = moveMs();
            chart.setOption({ animationDurationUpdate: ms, yAxis: { animationDurationUpdate: ms }, series: [{ data: seriesData(i) }], graphic: monthMark(i) });
            if (opts.onFrame) opts.onFrame(i);
        }
        function setButton() {
            if (!playBtn) return;
            const state = timer ? 'pause' : frame >= last ? 'replay' : 'play';
            const label = { pause: T('Pause', 'Pause'), replay: T('Rejouer', 'Replay'), play: T('Lecture', 'Play') }[state];
            playBtn.innerHTML = `${pixelIcon(state)}<span>${esc(label)}</span>`;
            playBtn.setAttribute('aria-label', label);
            playBtn.classList.toggle('is-playing', !!timer);
            playBtn.disabled = last === 0;
        }
        function stop() { clearTimeout(timer); timer = null; setButton(); }
        function tick() {
            if (frame >= last) return stop();
            show(frame + 1);
            timer = setTimeout(tick, stepMs());
        }
        function play() {
            if (last === 0) return;
            if (frame >= last) show(0);
            clearTimeout(timer);
            timer = setTimeout(tick, stepMs());
            setButton();
        }
        if (playBtn) playBtn.onclick = () => (timer ? stop() : play());
        if (seek) seek.oninput = () => { stop(); show(Number(seek.value)); };

        const calm = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        show(calm || last === 0 ? last : 0);
        setButton();
        if (!calm && opts.autoplay !== false && last > 0 && 'IntersectionObserver' in window) {
            seen = new IntersectionObserver(entries => {
                if (entries.some(e => e.isIntersecting)) {
                    seen.disconnect();
                    if (!timer && frame === 0) play();
                }
            }, { threshold: 0.4 });
            seen.observe(card);
        }
        card._race = {
            chart, play, stop, show,
            frame: () => frame,
            destroy() { stop(); if (seen) seen.disconnect(); if (playBtn) playBtn.onclick = null; if (seek) seek.oninput = null; card._race = null; },
        };
        return chart;
    };
})();
