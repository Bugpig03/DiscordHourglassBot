/* Shared chart cards of the member and server profiles (same rules as the Analytics page):
   - HG.trendCard: one chart, voice or messages, monthly or 30 days, per period or cumulative;
   - HG.peakCard: average activity per hour (one metric at a time) + day x hour grid;
   - HG.splitCard: one doughnut + ranked list, switched between several breakdowns.
   Each card is driven by data-* attributes inside its root element. Needs charts.js (HG, ECharts). */
(function () {
    const HG = window.HG = window.HG || {};
    const T = (fr, en, vars) => HG.tr(fr, en, vars);
    const PALETTE = HG.RANK_COLORS;  // Arène colors, toned down; the last (gray) for the rest

    // Charts of the cards, resized when a profile tab is shown (ECharts instances)
    HG.cardCharts = HG.cardCharts || [];
    function keep(chart) {
        if (chart && !HG.cardCharts.includes(chart)) HG.cardCharts.push(chart);
        return chart;
    }

    function bindToggle(root, attr, onChange) {
        const buttons = root.querySelectorAll(`[${attr}]`);
        buttons.forEach(btn => btn.addEventListener('click', () => {
            buttons.forEach(b => b.classList.toggle('active', b === btn));
            onChange(btn.getAttribute(attr));
        }));
    }

    // "2026-10-01" -> "oct. 2026" (month) or "1 oct." (day); other labels are kept
    function dateLabel(label, period) {
        const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(label || '');
        if (!m) return label;
        const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
        return period === 'month'
            ? d.toLocaleDateString(HG.locale, { month: 'short', year: 'numeric' })
            : d.toLocaleDateString(HG.locale, { day: 'numeric', month: 'short' });
    }

    /* sources: {month, day, month_cumul, day_cumul}, each {labels, hours, messages, partial?}
       opts: {colors: {hours, messages}, period: 'month' | 'day'} */
    HG.trendCard = function (root, sources, opts) {
        if (!root) return;
        const state = { metric: 'hours', period: opts.period || 'month', mode: 'period' };
        const box = HG.chartBox(root.querySelector('[data-trend-canvas]'));
        const summary = root.querySelector('[data-trend-summary]');

        root.querySelectorAll('[data-trend-period]').forEach(b => b.classList.toggle('active', b.dataset.trendPeriod === state.period));

        function render() {
            const cumul = state.mode === 'cumul';
            const series = sources[state.period + (cumul ? '_cumul' : '')] || { labels: [] };
            const metric = state.metric;
            const values = series[metric] || [];
            const labels = (series.labels || []).map(l => dateLabel(l, state.period));
            const per = state.period === 'month' ? T('mois', 'month') : T('jour', 'day');
            if (summary) {
                if (cumul) {
                    summary.textContent = `${T('Total', 'Total')} : ${HG.metricText(metric, values[values.length - 1] || 0)}`;
                } else {
                    const complete = HG.measuredValues(values, series);
                    const avg = complete.reduce((a, b) => a + b, 0) / Math.max(1, complete.length);
                    const total = values.reduce((a, b) => a + b, 0);
                    const span = state.period === 'month' ? T('Total sur la période', 'Total over the period') : T('Total sur 30 jours', 'Total over 30 days');
                    summary.textContent = `${span} : ${HG.metricText(metric, total)} · ${T('moyenne', 'average')} ${HG.metricText(metric, avg)} / ${per}`;
                }
            }
            keep(HG.draw(box, HG.trendOption({ labels, values, series, metric, cumul, color: opts.colors[metric], perLabel: per })));
        }

        bindToggle(root, 'data-trend-metric', v => { state.metric = v; render(); });
        bindToggle(root, 'data-trend-period', v => { state.period = v; render(); });
        bindToggle(root, 'data-trend-mode', v => { state.mode = v; render(); });
        render();
    };

    const hourLabel = h => (HG.lang === 'fr' ? `${h}h` : `${h}:00`);

    /* hourly: {voice_hours[24], messages_count[24]}; punchcard: {days: [{day_name, day_index, hours: [{hour, voice_hours, messages}]}]} */
    HG.peakCard = function (root, hourly, punchcard) {
        if (!root || !hourly) return;
        // Demo: one plain view (sentence, 24 bars, cleaned grid) when the card has a [data-rhythm] holder
        const rhythm = root.querySelector('[data-rhythm]');
        if (rhythm) {
            const desc = root.querySelector('[data-peak-desc]');
            const badge = root.querySelector('[data-peak-badge]');
            if (badge) badge.hidden = true;
            let metric = 'hours';
            const draw = () => {
                const text = HG.rhythmView(rhythm, metric === 'hours' ? hourly.voice_hours : hourly.messages_count, punchcard && punchcard.days, metric);
                if (desc) desc.textContent = text;
                // the voice sentence also goes to the "Right now" line of the overview
                if (metric === 'hours') document.querySelectorAll('[data-peak-summary]').forEach(el => { el.textContent = text; });
            };
            bindToggle(root, 'data-peak', v => { metric = v; draw(); });
            draw();
            return;
        }
        const box = HG.chartBox(root.querySelector('[data-peak-canvas]'));
        const badge = root.querySelector('[data-peak-badge]');
        const desc = root.querySelector('[data-peak-desc]');
        const punch = root.querySelector('[data-punch]');
        const punchTitle = root.querySelector('[data-punch-title]');
        let metric = 'hours';

        function renderPunch() {
            if (!punch || !punchcard || !punchcard.days) return;
            const isVoice = metric === 'hours';
            if (punchTitle) punchTitle.textContent = isVoice
                ? T('Détail par jour de la semaine (vocal)', 'Detail per day of the week (voice)')
                : T('Détail par jour de la semaine (messages)', 'Detail per day of the week (messages)');
            const chart = keep(HG.draw(punch, HG.punchOption(punchcard.days, metric)));
            HG.punchFilter(chart, root.querySelector('.hg-punch-head') || punch.parentElement, metric);
        }

        function render() {
            const isVoice = metric === 'hours';
            const values = (isVoice ? hourly.voice_hours : hourly.messages_count) || [];
            const max = Math.max(0, ...values);
            const peak = max > 0 ? values.indexOf(max) : -1;
            if (badge) badge.textContent = peak >= 0
                ? `${T('Pic', 'Peak')} : ${hourLabel(peak)} – ${hourLabel((peak + 1) % 24)}`
                : `${T('Pic', 'Peak')} : --`;
            if (desc) desc.textContent = isVoice
                ? T('Nombre moyen de membres en vocal à chaque heure de la journée.', 'Average number of members in voice at each hour of the day.')
                : T('Nombre moyen de messages envoyés à chaque heure de la journée.', 'Average number of messages sent at each hour of the day.');
            keep(HG.draw(box, HG.hourlyOption(values, metric)));
            renderPunch();
        }

        bindToggle(root, 'data-peak', v => { metric = v; render(); });
        render();
    };

    /* ----------------------------------------------------------------------
       Rhythm of the day (demo): replaces the hourly chart and the day x hour heat map with plain HTML.
       - a sentence with the answer ("Busiest: 18:00 – 19:00, mostly on Sunday");
       - 24 thin bars without axis, the peak hour coloured, the detail on hover;
       - the day x hour grid: empty slots almost invisible, only the slots with activity take the colour.
       holder: element filled; values: 24 numbers (average per hour); days: punchcard days; metric: 'hours' | 'messages'.
       Returns the sentence, for the card's description.
       ---------------------------------------------------------------------- */
    HG.rhythmView = function (holder, values, days, metric) {
        if (!holder) return '';
        const isVoice = metric === 'hours';
        const esc = HG.esc;
        values = (values || []).map(v => Number(v) || 0);
        const max = Math.max(0, ...values);
        const peak = max > 0 ? values.indexOf(max) : -1;
        const span = h => `${hourLabel(h)} – ${hourLabel((h + 1) % 24)}`;

        // day names: short in the grid, full in the sentence and the tooltips
        const dayName = (r, width) => (HG.lang === 'fr' && width !== 'short' ? r.day_name : HG.weekday(r.day_index, width));
        const val = c => (isVoice ? c.voice_hours : c.messages) || 0;
        let hi = 0, bestDay = null, bestTotal = 0;
        (days || []).forEach(r => {
            const total = (r.hours || []).reduce((sum, c) => sum + val(c), 0);
            if (total > bestTotal) { bestTotal = total; bestDay = r; }
            (r.hours || []).forEach(c => { hi = Math.max(hi, val(c)); });
        });

        const barTip = (h, v) => `${span(h)} : ` + (isVoice
            ? T('{n} membre(s) en vocal en moyenne', '{n} member(s) in voice on average', { n: HG.fmt(v, 1) })
            : T('{n} message(s) en moyenne', '{n} message(s) on average', { n: HG.fmt(v, 1) }));
        const bars = values.map((v, h) => `<span class="hg-rb${h === peak ? ' is-peak' : ''}" style="--h:${max ? Math.max(v > 0 ? 6 : 2, v / max * 100) : 2}%" data-tip="${esc(barTip(h, v))}"></span>`).join('');
        const axis = [0, 6, 12, 18, 24].map(h => `<span>${hourLabel(h % 24 === 0 && h ? 24 : h)}</span>`).join('');

        let grid = '';
        if (days && days.length) {
            const head = Array.from({ length: 24 }, (_, h) => `<span>${h % 3 === 0 ? hourLabel(h) : ''}</span>`).join('');
            grid = `<div class="hg-rg"><span></span>${head}` + days.map(r => {
                const cells = Array.from({ length: 24 }, (_, h) => {
                    const c = (r.hours || []).find(x => x.hour === h);
                    const v = c ? val(c) : 0;
                    const tip = `${dayName(r)} · ${span(h)} : ` + (isVoice ? `${HG.fmt(v, 1)} h ${T('de vocal au total', 'of voice in total')}` : `${HG.fmt(v)} ${T('messages au total', 'messages in total')}`);
                    const a = v > 0 && hi ? (0.1 + 0.9 * Math.pow(v / hi, 1.6)).toFixed(2) : 0;  // curved: the busy slots stand out
                    return `<i${v > 0 ? ` class="on" style="--a:${a}"` : ''} data-tip="${esc(tip)}"></i>`;
                }).join('');
                return `<span class="hg-rg-day">${esc(dayName(r, 'short'))}</span>${cells}`;
            }).join('') + '</div>';
        }
        holder.innerHTML = `<div class="hg-rhythm${isVoice ? '' : ' is-msg'}"><div class="hg-rb-bars">${bars}</div><div class="hg-rb-axis">${axis}</div>${grid}</div>`;

        if (peak < 0) return T('Pas encore assez d’activité pour trouver les heures de pointe.', 'Not enough activity yet to find the peak hours.');
        return bestDay
            ? T('Le plus actif : {hour}, surtout le {day}.', 'Busiest: {hour}, mostly on {day}.', { hour: span(peak), day: HG.lang === 'fr' ? dayName(bestDay).toLowerCase() : dayName(bestDay) })
            : T('Le plus actif : {hour}.', 'Busiest: {hour}.', { hour: span(peak) });
    };

    /* sets: {key: {labels, values, metric: 'hours' | 'messages', desc}} switched by [data-split="key"]
       Hovering a line of the list brings its slice out, and the other way round. */
    HG.splitCard = function (root, sets, first) {
        if (!root) return;
        const box = HG.chartBox(root.querySelector('[data-split-canvas]'));
        const list = root.querySelector('[data-split-list]');
        const desc = root.querySelector('[data-split-desc]');
        const empty = root.querySelector('[data-split-empty]');
        let chart = null;

        function render(key) {
            const set = sets[key] || { labels: [], values: [] };
            const total = set.values.reduce((a, b) => a + b, 0);
            if (desc) desc.textContent = set.desc || '';
            const hasData = total > 0;
            const holder = box.parentElement;
            holder.hidden = !hasData;
            if (empty) empty.hidden = hasData;
            if (list) list.innerHTML = hasData ? set.labels.map((l, i) => `
                <li class="hg-split-item" data-split-index="${i}">
                    <i style="background: ${PALETTE[i % PALETTE.length]};"></i>
                    <span class="hg-split-name">${HG.esc(l)}</span>
                    <span class="hg-split-value">${HG.metricText(set.metric, set.values[i])}</span>
                    <span class="hg-split-pct">${HG.fmt((set.values[i] / total) * 100, 1)} %</span>
                </li>`).join('') : '';
            if (!hasData) return;
            chart = keep(HG.draw(box, HG.donutOption({
                labels: set.labels, values: set.values, colors: PALETTE, format: v => HG.metricText(set.metric, v),
            })));
            if (list) {
                list.querySelectorAll('[data-split-index]').forEach(li => {
                    const dataIndex = Number(li.dataset.splitIndex);
                    li.addEventListener('mouseenter', () => {
                        chart.dispatchAction({ type: 'highlight', seriesIndex: 0, dataIndex });
                        chart.dispatchAction({ type: 'showTip', seriesIndex: 0, dataIndex });
                    });
                    li.addEventListener('mouseleave', () => {
                        chart.dispatchAction({ type: 'downplay', seriesIndex: 0, dataIndex });
                        chart.dispatchAction({ type: 'hideTip' });
                    });
                });
                chart.off('mouseover');
                chart.off('mouseout');
                chart.on('mouseover', e => list.querySelectorAll('[data-split-index]').forEach(li => li.classList.toggle('is-hover', Number(li.dataset.splitIndex) === e.dataIndex)));
                chart.on('mouseout', () => list.querySelectorAll('.is-hover').forEach(li => li.classList.remove('is-hover')));
            }
        }

        bindToggle(root, 'data-split', render);
        render(first);
    };
})();
