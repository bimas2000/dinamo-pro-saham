// DINAMO Pro — Portfolio allocation helper (Week 4)
const PortfolioChart = {
    // Build allocation data array from portfolio table DOM
    buildAllocationData() {
        const rows = document.querySelectorAll('[data-porto-kode]');
        return Array.from(rows).map(row => ({
            kode: row.dataset.portoKode,
            valuasi: parseFloat(row.dataset.portoValuasi || 0),
            pl_pct: parseFloat(row.dataset.portoPl || 0)
        })).filter(r => r.valuasi > 0);
    },

    // Render a simple CSS-only allocation bar
    renderAllocationBar(containerId, data) {
        const el = document.getElementById(containerId);
        if (!el || !data.length) return;
        const total = data.reduce((s, d) => s + d.valuasi, 0);
        const colors = ['#1877f2','#10b981','#f59e0b','#8b5cf6','#ef4444','#06b6d4','#84cc16','#f97316'];
        el.innerHTML = data.map((d, i) => {
            const pct = total > 0 ? (d.valuasi / total * 100).toFixed(1) : 0;
            return `<div title="${d.kode}: ${pct}% (Rp ${d.valuasi.toLocaleString('id-ID')})"
                style="flex:${pct}; background:${colors[i % colors.length]}; height:100%;
                border-radius:${i===0?'4px 0 0 4px':''}${i===data.length-1?'0 4px 4px 0':''}; min-width:2px;">
            </div>`;
        }).join('');
    }
};
