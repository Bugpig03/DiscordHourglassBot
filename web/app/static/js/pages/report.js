/* Report page: activity of the period per hour (daily report) or per day, voice or messages. */
document.addEventListener('DOMContentLoaded', () => {
    const data = JSON.parse(document.getElementById('reportData').textContent);
    const T = (fr, en, vars) => HG.tr(fr, en, vars);
    const COLORS = { hours: '#717cf8', messages: '#3fd1a0' };
    let metric = 'hours';
    const fmtHours = v => (v < 1 ? `${Math.round(v * 60)} min` : `${HG.fmt(v, 1)} h`);

    function render() {
        const c = data.chart;
        const values = c[metric];
        const isVoice = metric === 'hours';
        const peak = Math.max(0, ...values);
        HG.draw('reportChart', {
            grid: HG.grid({ top: 20, bottom: 10 }),
            tooltip: HG.tooltip({
                axisPointer: HG.barPointer,
                formatter: ps => {
                    const i = ps[0].dataIndex;
                    return HG.tipHtml(c.labels[i], [
                        { color: COLORS.hours, name: T('en vocal', 'in voice'), value: fmtHours(c.hours[i]) },
                        { color: COLORS.messages, name: T('messages', 'messages'), value: HG.fmt(c.messages[i]) },
                    ]);
                },
            }),
            xAxis: HG.categoryAxis(c.labels),
            yAxis: HG.valueAxis({ minInterval: isVoice ? 0 : 1, axisLabel: { formatter: v => (isVoice ? (v && v < 1 ? `${Math.round(v * 60)} min` : `${HG.fmt(v)} h`) : HG.fmt(v)) } }),
            series: [{
                type: 'bar', data: values.map(v => ({ value: v, itemStyle: { color: HG.rgba(COLORS[metric], v === peak && v > 0 ? 1 : 0.75) } })),
                barMaxWidth: 34,
                emphasis: { itemStyle: { color: COLORS[metric] } },
            }],
        });
    }

    document.querySelectorAll('[data-rp-metric]').forEach(btn => btn.addEventListener('click', () => {
        metric = btn.dataset.rpMetric;
        document.querySelectorAll('[data-rp-metric]').forEach(b => b.classList.toggle('active', b === btn));
        render();
    }));
    render();
});
