// DINAMO Pro — Score Gauge renderer
const ScoreGauge = {
    render(containerId, skor, label, color, bg) {
        const el = document.getElementById(containerId);
        if (!el) return;
        el.innerHTML = `
            <div class="score-widget" style="background:${bg}; border-radius:8px; padding:10px; text-align:center;">
                <div class="score-number" style="font-size:28px; font-weight:800; color:${color};">${skor}</div>
                <div class="score-bar-track" style="background:#e2e8f0; border-radius:4px; height:6px; margin:6px 0;">
                    <div style="width:${skor}%; background:${color}; height:100%; border-radius:4px; transition:width 0.8s ease;"></div>
                </div>
                <div style="font-size:11px; font-weight:700; color:${color};">${label}</div>
            </div>`;
    },
    renderInline(skor, color, bg) {
        return `<span class="score-badge" style="background:${bg}; color:${color}; padding:3px 8px; border-radius:12px; font-weight:800; font-size:12px;">${skor}</span>`;
    }
};
