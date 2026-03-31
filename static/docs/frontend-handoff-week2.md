# Frontend Handoff — Week 2
## UI/UX Designer → Frontend Engineer

### Components to Implement This Week

#### 1. Notification Priority System
- **File**: templates/index.html — notification container
- **CSS classes**: `.notif-item.danger`, `.notif-item.success`, `.notif-item.info`
- **Order**: danger items MUST appear before success, success before info
- **Badge**: `.danger` items get `PENTING` badge via CSS `::before`
- **API source**: GET /api/alerts or GET /api/screener/signals

#### 2. RSI Gauge Component
- **File**: templates/detail.html — RSI indicator area
- **Implementation**: Set `style="left: {rsi_value}%"` on `.rsi-gauge-marker`
- **Color**: RSI < 30 → `.rsi-oversold`, RSI > 70 → `.rsi-overbought`, else default
- **Data**: Jinja2 `{{ analisa_detail.rsi }}`

#### 3. Signal Confidence Score Bar (Week 3, from Quant Analyst)
- **File**: templates/detail.html — new section below indicators
- **Data**: Will come from Quant Analyst's new scoring endpoint `/api/stocks/<kode>`
- **Classes**: data-score="low|mid|high|great" on `.score-bar-fill`

#### 4. Market Status Badge
- **File**: templates/index.html + detail.html header area
- **Classes**: `.market-status.open|closed|break`
- **Logic**: Use existing Flask market hours detection

#### 5. Commodity Influence Chips
- **File**: templates/detail.html — replace current commodity text display
- **Classes**: `.commodity-chip` with `.commodity-chip-pct.up|down`

#### 6. Data Table
- **File**: templates/screener.html, templates/portofolio.html
- **Feature**: `col-hide-mobile` class to hide non-essential columns on mobile
- **Sortable**: Add `sort-asc`/`sort-desc` class on th click via JS

### Color Reference (use CSS variables, NOT hex):
- Profit/Gain: `var(--color-profit)`
- Loss: `var(--color-loss)`
- Primary action: `var(--color-primary)`
- Warning/Anomali: `var(--color-warning)`

### DO NOT:
- Inline any color hex values
- Use inline `style` for colors
- Add new CSS not in design-tokens.css or components.css
