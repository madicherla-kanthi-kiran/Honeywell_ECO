'use strict';

/**
 * Lightweight CSP-safe HTML5 Canvas multi-series chart renderer.
 * Zero external CDN dependencies.
 */
class MiniCanvasChart {
    constructor(canvasId, seriesDefs, options = {}) {
        this.canvas = document.getElementById(canvasId);
        this.seriesDefs = seriesDefs;
        this.options = options;
        this.labels = [];
        this.datasets = seriesDefs.map((def) => ({ ...def, data: [] }));
        this._renderLegend();
    }

    _renderLegend() {
        const container = this.canvas ? this.canvas.parentElement : null;
        if (!container) return;
        const card = container.closest('.chart-card');
        if (!card) return;
        let legend = card.querySelector('.chart-legend');
        if (!legend) {
            legend = document.createElement('div');
            legend.className = 'chart-legend';
            container.parentNode.insertBefore(legend, container);
        }
        legend.textContent = '';
        this.seriesDefs.forEach((s) => {
            const item = document.createElement('span');
            item.className = 'legend-item';
            const swatch = document.createElement('span');
            swatch.className = 'legend-swatch';
            swatch.style.backgroundColor = s.color;
            const label = document.createElement('span');
            label.textContent = s.label;
            item.appendChild(swatch);
            item.appendChild(label);
            legend.appendChild(item);
        });
    }

    clear() {
        this.labels = [];
        this.datasets.forEach((ds) => {
            ds.data = [];
        });
        this.update();
    }

    update() {
        if (!this.canvas) return;
        const rect = this.canvas.getBoundingClientRect();
        const width = Math.max(300, Math.floor(rect.width || this.canvas.parentElement.clientWidth || 600));
        const height = Math.max(200, Math.floor(rect.height || 240));
        const dpr = window.devicePixelRatio || 1;

        this.canvas.width = width * dpr;
        this.canvas.height = height * dpr;

        const ctx = this.canvas.getContext('2d');
        if (!ctx) return;
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        ctx.clearRect(0, 0, width, height);

        const pad = { top: 14, right: this.options.dualAxis ? 48 : 16, bottom: 26, left: 46 };
        const plotW = Math.max(40, width - pad.left - pad.right);
        const plotH = Math.max(40, height - pad.top - pad.bottom);

        // Compute Y ranges for left (yAxis 0) and optional right (yAxis 1)
        const calcRange = (axisIdx) => {
            const vals = [];
            this.datasets.forEach((ds) => {
                if ((ds.yAxis || 0) === axisIdx) {
                    ds.data.forEach((v) => {
                        if (typeof v === 'number' && Number.isFinite(v)) vals.push(v);
                    });
                }
            });
            if (vals.length === 0) return { min: 0, max: 1 };
            let min = Math.min(...vals);
            let max = Math.max(...vals);
            if (min === max) {
                min -= 1;
                max += 1;
            }
            const span = max - min;
            return { min: min - span * 0.08, max: max + span * 0.08 };
        };

        const leftRange = calcRange(0);
        const rightRange = this.options.dualAxis ? calcRange(1) : leftRange;

        // Gridlines & left Y ticks
        ctx.strokeStyle = 'rgba(255, 255, 255, 0.06)';
        ctx.fillStyle = '#9ca3af';
        ctx.font = '11px system-ui, sans-serif';
        ctx.lineWidth = 1;

        const gridSteps = 4;
        for (let i = 0; i <= gridSteps; i++) {
            const frac = i / gridSteps;
            const y = pad.top + plotH - frac * plotH;
            ctx.beginPath();
            ctx.moveTo(pad.left, y);
            ctx.lineTo(pad.left + plotW, y);
            ctx.stroke();

            const val = leftRange.min + frac * (leftRange.max - leftRange.min);
            ctx.textAlign = 'right';
            ctx.textBaseline = 'middle';
            ctx.fillText(val.toFixed(1), pad.left - 6, y);

            if (this.options.dualAxis) {
                const rVal = rightRange.min + frac * (rightRange.max - rightRange.min);
                ctx.textAlign = 'left';
                ctx.fillText(rVal.toFixed(0), pad.left + plotW + 6, y);
            }
        }

        const n = this.labels.length;
        if (n === 0) {
            ctx.fillStyle = '#6b7280';
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            ctx.fillText('Awaiting telemetry...', pad.left + plotW / 2, pad.top + plotH / 2);
            return;
        }

        // X-axis labels (up to 8 ticks)
        const tickCount = Math.min(8, n);
        ctx.textAlign = 'center';
        ctx.textBaseline = 'top';
        ctx.fillStyle = '#9ca3af';
        for (let i = 0; i < tickCount; i++) {
            const idx = tickCount === 1 ? 0 : Math.round((i / (tickCount - 1)) * (n - 1));
            const x = n === 1 ? pad.left + plotW / 2 : pad.left + (idx / (n - 1)) * plotW;
            ctx.fillText(this.labels[idx], x, pad.top + plotH + 6);
        }

        // Draw series
        this.datasets.forEach((ds) => {
            if (!ds.data.length) return;
            const range = (ds.yAxis || 0) === 1 && this.options.dualAxis ? rightRange : leftRange;
            const toY = (v) => pad.top + plotH - ((v - range.min) / (range.max - range.min)) * plotH;
            const toX = (i) => (n === 1 ? pad.left + plotW / 2 : pad.left + (i / (n - 1)) * plotW);

            if (ds.type === 'bar') {
                const barW = Math.max(2, (plotW / Math.max(1, n)) * 0.6);
                ctx.fillStyle = ds.fillColor || ds.color;
                ds.data.forEach((v, i) => {
                    if (typeof v !== 'number' || !Number.isFinite(v)) return;
                    const x = toX(i) - barW / 2;
                    const y = toY(v);
                    const base = pad.top + plotH;
                    ctx.fillRect(x, y, barW, Math.max(1, base - y));
                });
                return;
            }

            ctx.save();
            ctx.strokeStyle = ds.color;
            ctx.lineWidth = ds.width || 2;
            if (ds.dash) ctx.setLineDash(ds.dash);
            ctx.beginPath();
            let started = false;
            ds.data.forEach((v, i) => {
                if (typeof v !== 'number' || !Number.isFinite(v)) return;
                const x = toX(i);
                const y = toY(v);
                if (!started) {
                    ctx.moveTo(x, y);
                    started = true;
                } else {
                    ctx.lineTo(x, y);
                }
            });
            ctx.stroke();

            if (ds.fill && started && ds.data.length > 1) {
                ctx.lineTo(toX(ds.data.length - 1), pad.top + plotH);
                ctx.lineTo(toX(0), pad.top + plotH);
                ctx.closePath();
                ctx.fillStyle = ds.fillColor || 'rgba(16, 185, 129, 0.10)';
                ctx.fill();
            }
            ctx.restore();
        });
    }
}

// =============== Chart Instances ===============
const powerChart = new MiniCanvasChart('powerChart', [
    { label: 'Baseline (kW)', color: '#f43f5e', width: 2 },
    { label: 'AI Optimized (kW)', color: '#10b981', width: 2, fill: true, fillColor: 'rgba(16,185,129,0.10)' }
]);

const tempChart = new MiniCanvasChart('tempChart', [
    { label: 'Outdoor °C', color: '#f59e0b', width: 1.5, dash: [4, 4] },
    { label: 'Baseline Zone °C', color: '#f43f5e', width: 2 },
    { label: 'AI Zone °C', color: '#06b6d4', width: 2 },
    { label: 'Cooling Setpoint °C', color: '#10b981', width: 2, dash: [2, 2] }
]);

const pmvChart = new MiniCanvasChart('pmvChart', [
    { label: 'AI PMV', color: '#10b981', width: 2, fill: true, fillColor: 'rgba(16,185,129,0.10)' },
    { label: 'Baseline PMV', color: '#f43f5e', width: 1.5, dash: [3, 3] },
    { label: 'Upper Limit (+0.5)', color: 'rgba(255,255,255,0.35)', width: 1, dash: [4, 4] },
    { label: 'Lower Limit (-0.5)', color: 'rgba(255,255,255,0.35)', width: 1, dash: [4, 4] }
]);

const carbonChart = new MiniCanvasChart('carbonChart', [
    { label: 'Grid Carbon (gCO2/kWh)', color: '#f59e0b', width: 2, yAxis: 0 },
    { label: 'Baseline Cum. Carbon (kg)', color: '#f43f5e', width: 2, yAxis: 1 },
    { label: 'AI Cum. Carbon (kg)', color: '#10b981', width: 2, yAxis: 1 }
], { dualAxis: true });

const co2Chart = new MiniCanvasChart('co2Chart', [
    { label: 'Baseline CO2 (ppm)', color: '#f43f5e', width: 2 },
    { label: 'AI CO2 (ppm)', color: '#10b981', width: 2 },
    { label: 'ASHRAE Limit (800 ppm)', color: 'rgba(244,63,94,0.45)', width: 1, dash: [4, 4] }
]);

const weatherChart = new MiniCanvasChart('weatherChart', [
    { label: 'Outdoor Temp (°C)', color: '#f59e0b', width: 2, yAxis: 0 },
    { label: 'Solar Radiation (W/m²)', color: '#06b6d4', width: 1.5, yAxis: 1 }
], { dualAxis: true });

const occupancyChart = new MiniCanvasChart('occupancyChart', [
    { label: 'Occupants', color: '#8b5cf6', type: 'bar', fillColor: 'rgba(139,92,246,0.45)', yAxis: 0 },
    { label: 'Ventilation Rate (m³/s)', color: '#10b981', width: 2, yAxis: 1 }
], { dualAxis: true });

const allCharts = [powerChart, tempChart, pmvChart, carbonChart, co2Chart, weatherChart, occupancyChart];

function showBanner(message, isError = false) {
    const banner = document.getElementById('status-banner');
    if (!banner) return;
    banner.textContent = message;
    banner.classList.add('visible');
    banner.classList.toggle('error', isError);
}

// =============== Tab Switching ===============
function switchTab(tabName) {
    document.querySelectorAll('.tab-content').forEach((el) => el.classList.remove('active'));
    document.querySelectorAll('.tab-btn').forEach((el) => {
        el.classList.toggle('active', el.dataset.tab === tabName);
    });
    const target = document.getElementById(`tab-${tabName}`);
    if (target) target.classList.add('active');
    updateAllCharts();
}

// =============== Agent Log ===============
function appendLog(hour, ecm, status, reason, llmUsed) {
    const container = document.getElementById('terminal-logs');
    if (!container) return;

    const entry = document.createElement('div');
    entry.className = 'log-entry';

    const timeSpan = document.createElement('span');
    timeSpan.className = 'log-time';
    timeSpan.textContent = `[Hour ${Number(hour).toFixed(2)}] `;

    const toolSpan = document.createElement('span');
    toolSpan.className = 'log-tool';
    toolSpan.textContent = 'MCP::apply_ecm_controls';

    const arrowText = document.createTextNode(' → ');

    const statusBadge = document.createElement('span');
    statusBadge.className = 'badge';
    statusBadge.textContent = String(status || 'OK');

    const spaceText = document.createTextNode(' ');

    const modeBadge = document.createElement('span');
    modeBadge.className = llmUsed ? 'badge llm' : 'badge rules';
    modeBadge.textContent = llmUsed ? 'LLM' : 'Rules';

    const br = document.createElement('br');

    const details = document.createElement('small');
    const cool = ecm && ecm.cooling_setpoint !== undefined ? ecm.cooling_setpoint : '-';
    const heat = ecm && ecm.heating_setpoint !== undefined ? ecm.heating_setpoint : '-';
    const econ = Boolean(ecm && ecm.economizer_active);
    details.textContent = `Cool: ${cool}°C | Heat: ${heat}°C | Econ: ${econ}`;

    const reasonSpan = document.createElement('span');
    reasonSpan.className = 'log-reason';
    reasonSpan.textContent = String(reason || '');

    entry.appendChild(timeSpan);
    entry.appendChild(toolSpan);
    entry.appendChild(arrowText);
    entry.appendChild(statusBadge);
    entry.appendChild(spaceText);
    entry.appendChild(modeBadge);
    entry.appendChild(br);
    entry.appendChild(details);
    entry.appendChild(reasonSpan);

    container.appendChild(entry);
    container.scrollTop = container.scrollHeight;
}

function clearAllCharts() {
    allCharts.forEach((chart) => chart.clear());
}

function updateAllCharts() {
    allCharts.forEach((chart) => chart.update());
}

function pushStepData(tel, log) {
    if (!tel) return;
    const hStr = `H${Number(tel.hour).toFixed(1)}`;

    powerChart.labels.push(hStr);
    powerChart.datasets[0].data.push(tel.baseline.power_kw);
    powerChart.datasets[1].data.push(tel.ai.power_kw);

    tempChart.labels.push(hStr);
    tempChart.datasets[0].data.push(tel.outdoor.temp);
    tempChart.datasets[1].data.push(tel.baseline.temp);
    tempChart.datasets[2].data.push(tel.ai.temp);
    tempChart.datasets[3].data.push(tel.ai.cooling_sp);

    pmvChart.labels.push(hStr);
    pmvChart.datasets[0].data.push(tel.ai.pmv);
    pmvChart.datasets[1].data.push(tel.baseline.pmv);
    pmvChart.datasets[2].data.push(0.5);
    pmvChart.datasets[3].data.push(-0.5);

    carbonChart.labels.push(hStr);
    carbonChart.datasets[0].data.push(tel.outdoor.carbon_intensity_g_kwh);
    carbonChart.datasets[1].data.push(tel.baseline.cum_carbon_kg);
    carbonChart.datasets[2].data.push(tel.ai.cum_carbon_kg);

    co2Chart.labels.push(hStr);
    co2Chart.datasets[0].data.push(tel.baseline.co2);
    co2Chart.datasets[1].data.push(tel.ai.co2);
    co2Chart.datasets[2].data.push(800);

    weatherChart.labels.push(hStr);
    weatherChart.datasets[0].data.push(tel.outdoor.temp);
    weatherChart.datasets[1].data.push(tel.outdoor.solar_w_m2);

    occupancyChart.labels.push(hStr);
    occupancyChart.datasets[0].data.push(tel.occupants || 0);
    const ventRate = (log && log.ecm_applied && log.ecm_applied.ventilation_rate) || tel.ai.vent_rate || 0.6;
    occupancyChart.datasets[1].data.push(ventRate);
}

function updateKPIs(s) {
    if (!s || Object.keys(s).length === 0) return;
    document.getElementById('kpi-kwh-saved').textContent = `${s.kwh_savings_percent}%`;
    document.getElementById('kpi-kwh-detail').textContent = `${s.kwh_saved_total} kWh saved vs Baseline`;
    document.getElementById('kpi-carbon-saved').textContent = `${s.carbon_savings_percent}%`;
    document.getElementById('kpi-carbon-detail').textContent = `${s.carbon_saved_kg} kg CO2e avoided`;
    document.getElementById('kpi-peak-shaved').textContent = `${(s.baseline_peak_kw - s.ai_peak_kw).toFixed(1)} kW`;
    document.getElementById('kpi-peak-detail').textContent = `Baseline: ${s.baseline_peak_kw} kW | AI: ${s.ai_peak_kw} kW`;
    document.getElementById('kpi-pmv-compliance').textContent = `${s.pmv_comfort_compliance_percent}%`;
}

// =============== API Calls ===============
async function postJson(url, payload) {
    const res = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: payload !== undefined ? JSON.stringify(payload) : '{}'
    });
    const data = await res.json();
    if (!res.ok) {
        const msg = (data && data.error && data.error.message) || `Request failed (${res.status})`;
        throw new Error(msg);
    }
    return data;
}

async function stepSimulation() {
    const btn = document.getElementById('btn-step');
    btn.disabled = true;
    try {
        const data = await postJson('/api/simulation/step', { minutes_delta: 15.0 });
        pushStepData(data.telemetry, data.control_log);
        updateAllCharts();
        updateKPIs(data.savings);
        if (data.control_log) {
            appendLog(
                data.telemetry.hour,
                data.control_log.ecm_applied,
                data.control_log.injection_status,
                data.control_log.reasoning,
                data.control_log.llm_used
            );
        }
    } catch (err) {
        showBanner(err.message, true);
    } finally {
        btn.disabled = false;
    }
}

async function runFullDay() {
    const overlay = document.getElementById('loading-overlay');
    const btn = document.getElementById('btn-run');
    const logsEl = document.getElementById('terminal-logs');

    overlay.classList.add('active');
    btn.disabled = true;
    logsEl.textContent = '';

    const initEntry = document.createElement('div');
    initEntry.className = 'log-entry';
    const timeEl = document.createElement('span');
    timeEl.className = 'log-time';
    timeEl.textContent = '[EXECUTING 24H SIMULATION] ';
    initEntry.appendChild(timeEl);
    initEntry.appendChild(document.createTextNode('Running closed-loop feedback reasoning...'));
    logsEl.appendChild(initEntry);

    clearAllCharts();

    try {
        const data = await postJson('/api/simulation/run_full_day', { duration_hours: 24.0, step_minutes: 15.0 });
        data.history.forEach((step, idx) => {
            pushStepData(step.telemetry, step.control_log);
            if (idx % 4 === 0) {
                appendLog(
                    step.telemetry.hour,
                    step.control_log.ecm_applied,
                    step.control_log.injection_status,
                    step.control_log.reasoning,
                    step.control_log.llm_used
                );
            }
        });

        updateAllCharts();
        updateKPIs(data.summary_savings);

        document.getElementById('sim-time-badge').textContent = 'Full 24h Loop Complete';
        document.getElementById('kpi-agent-decisions').textContent = String(data.history.length);
        const llmActive = Array.isArray(data.agent_logs) && data.agent_logs.some((l) => l.llm_used);
        document.getElementById('kpi-agent-mode').textContent = llmActive ? 'LLM + Rules Hybrid' : 'Domain Physics Rules';
        document.getElementById('agent-mode-badge').textContent = llmActive ? 'LLM Active' : 'Rules Engine';
        showBanner(`24h simulation complete (Run ID: ${data.run_id || 'local'}).`, false);
    } catch (err) {
        showBanner(err.message, true);
    } finally {
        overlay.classList.remove('active');
        btn.disabled = false;
    }
}

async function resetSimulation() {
    try {
        await postJson('/api/simulation/reset', {});
        clearAllCharts();
        document.getElementById('sim-time-badge').textContent = 'Hour 00:00';
        document.getElementById('kpi-agent-decisions').textContent = '0';
        showBanner('Simulation reset to hour 00:00.', false);
    } catch (err) {
        showBanner(err.message, true);
    }
}

async function exportResults() {
    try {
        const data = await postJson('/api/mcp/tool/save_results', {});
        if (data.status === 'SAVED') {
            showBanner(`Results exported to ${data.output_path} (${data.rows_written} rows).`, false);
        } else {
            showBanner('No data to export. Run a simulation first.', true);
        }
    } catch (err) {
        showBanner(err.message, true);
    }
}

async function loadBuildingInfo() {
    const infoEl = document.getElementById('building-info');
    try {
        const res = await fetch('/api/building/info');
        const data = await res.json();
        const info = data.building_info || {};
        infoEl.textContent = JSON.stringify(info, null, 2);
    } catch (_err) {
        infoEl.textContent = 'Could not load building model info.';
    }
}

async function loadMcpTools() {
    try {
        const res = await fetch('/api/mcp/tools');
        if (!res.ok) return;
        const data = await res.json();
        const tools = Array.isArray(data.tools) ? data.tools : [];
        document.getElementById('kpi-mcp-tools').textContent = String(tools.length);
        document.getElementById('mcp-count-badge').textContent = `${tools.length} Tools Registered`;
    } catch (_err) {
        // Non-fatal UI enhancement
    }
}

// =============== Live WebSocket Telemetry ===============
function connectTelemetryWebSocket() {
    const statusPill = document.getElementById('mcp-status-pill');
    const statusText = document.getElementById('mcp-status-text');
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/ws/telemetry`;

    let ws;
    try {
        ws = new WebSocket(wsUrl);
    } catch (_err) {
        return;
    }

    ws.addEventListener('open', () => {
        if (statusPill) statusPill.classList.remove('ws-disconnected');
        if (statusText) statusText.textContent = 'MCP + WS Active';
    });

    ws.addEventListener('message', (event) => {
        try {
            const msg = JSON.parse(event.data);
            if (msg.type === 'telemetry' && msg.telemetry) {
                if (msg.savings) updateKPIs(msg.savings);
            } else if (msg.type === 'snapshot' && msg.savings) {
                updateKPIs(msg.savings);
            }
        } catch (_err) {
            // Ignore malformed WS payloads
        }
    });

    ws.addEventListener('close', () => {
        if (statusPill) statusPill.classList.add('ws-disconnected');
        if (statusText) statusText.textContent = 'MCP HTTP Active';
    });
}

// =============== Initialization & Event Binding ===============
window.addEventListener('DOMContentLoaded', () => {
    document.getElementById('btn-reset').addEventListener('click', resetSimulation);
    document.getElementById('btn-step').addEventListener('click', stepSimulation);
    document.getElementById('btn-run').addEventListener('click', runFullDay);
    document.getElementById('btn-export').addEventListener('click', exportResults);

    document.querySelectorAll('.tab-btn').forEach((btn) => {
        btn.addEventListener('click', () => switchTab(btn.dataset.tab));
    });

    window.addEventListener('resize', updateAllCharts);

    loadBuildingInfo();
    loadMcpTools();
    connectTelemetryWebSocket();
    runFullDay();
});
