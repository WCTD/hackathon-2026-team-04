// ==========================================
// SCHOLARGO — ZERO-DEPENDENCY CSP-SAFE SVG CHART ENGINE
// Pure SVG + CSS classes (no external CDNs, no inline style attributes)
// ==========================================

(function () {
    "use strict";

    const SVG_NS = "http://www.w3.org/2000/svg";

    const PALETTE = [
        "#5265D9", // Electric Blue
        "#A5A9FF", // Lavender
        "#252B68", // Deep Indigo
        "#F1F2FA", // Off-white
        "#7E8DF2", // Soft Electric Periwinkle
        "#10B981", // Emerald
        "#F59E0B", // Amber
        "#F43F5E", // Rose
        "#34D399", // Mint
        "#8E95BA"  // Muted Lavender Slate
    ];

    function svgEl(tag, attrs = {}, text = null) {
        const el = document.createElementNS(SVG_NS, tag);
        Object.entries(attrs).forEach(([k, v]) => {
            if (v !== null && v !== undefined) {
                el.setAttribute(k, String(v));
            }
        });
        if (text !== null && text !== undefined) {
            el.textContent = String(text);
        }
        return el;
    }

    function createChartShell(container, width, height, ariaLabel) {
        container.replaceChildren();
        const wrap = document.createElement("div");
        wrap.className = "svg-chart-wrap";

        const readout = document.createElement("div");
        readout.className = "chart-live-readout";
        readout.setAttribute("aria-live", "polite");
        readout.textContent = "Hover or focus any chart element to inspect exact values.";

        const svg = svgEl("svg", {
            viewBox: `0 0 ${width} ${height}`,
            class: "impact-svg-canvas",
            role: "img",
            "aria-label": ariaLabel,
            preserveAspectRatio: "xMidYMid meet"
        });

        wrap.append(svg, readout);
        container.appendChild(wrap);
        return { wrap, svg, readout };
    }

    function createSvgTooltip(svg, chartWidth, chartHeight) {
        const g = svgEl("g", { class: "svg-tooltip is-hidden", "pointer-events": "none" });
        const bg = svgEl("rect", {
            class: "svg-tooltip-bg",
            x: 0,
            y: 0,
            width: 196,
            height: 46,
            rx: 8
        });
        const title = svgEl("text", { class: "svg-tooltip-title", x: 10, y: 18 }, "");
        const sub = svgEl("text", { class: "svg-tooltip-sub", x: 10, y: 35 }, "");
        g.append(bg, title, sub);
        svg.appendChild(g);

        function show(px, py, label, detail) {
            title.textContent = String(label || "").slice(0, 32);
            sub.textContent = String(detail || "").slice(0, 34);
            const approxW = Math.max(150, Math.min(250, Math.max(title.textContent.length, sub.textContent.length) * 6.8 + 22));
            bg.setAttribute("width", String(approxW));
            const tx = Math.max(6, Math.min(chartWidth - approxW - 6, px - approxW / 2));
            const ty = Math.max(6, py - 56 < 6 ? py + 14 : py - 56);
            g.setAttribute("transform", `translate(${tx.toFixed(1)}, ${ty.toFixed(1)})`);
            g.classList.remove("is-hidden");
        }

        function hide() {
            g.classList.add("is-hidden");
        }

        return { show, hide };
    }

    function bindInteractive(el, readoutEl, tooltip, px, py, label, detail, onEnterExtra, onLeaveExtra) {
        el.setAttribute("tabindex", "0");
        el.classList.add("chart-interactive-node");
        const enter = () => {
            if (readoutEl) readoutEl.textContent = `${label} — ${detail}`;
            tooltip.show(px, py, label, detail);
            el.classList.add("is-hovered");
            if (onEnterExtra) onEnterExtra();
        };
        const leave = () => {
            tooltip.hide();
            el.classList.remove("is-hovered");
            if (onLeaveExtra) onLeaveExtra();
        };
        el.addEventListener("mouseenter", enter);
        el.addEventListener("focus", enter);
        el.addEventListener("mouseleave", leave);
        el.addEventListener("blur", leave);
    }

    // 1. Horizontal Ranked Bar Chart
    function renderHorizontalBarChart(container, { items = [], ariaLabel = "Horizontal ranked chart", unit = "schemes" }) {
        if (!container) return;
        const rows = items.slice(0, 10);
        const width = 620;
        const rowH = 34;
        const padTop = 18;
        const padLeft = 148;
        const padRight = 56;
        const height = Math.max(220, padTop + rows.length * rowH + 24);
        const { svg, readout } = createChartShell(container, width, height, ariaLabel);
        if (!rows.length) {
            svg.appendChild(svgEl("text", { x: 20, y: 40, class: "chart-empty-label" }, "No data available for selected filter."));
            return;
        }

        const maxVal = Math.max(1, ...rows.map((r) => Number(r.value) || 0));
        const plotW = width - padLeft - padRight;

        // Vertical grid lines
        [0, 0.25, 0.5, 0.75, 1].forEach((ratio) => {
            const gx = padLeft + plotW * ratio;
            svg.appendChild(svgEl("line", {
                x1: gx, y1: padTop - 4, x2: gx, y2: height - 22,
                class: "chart-grid-line"
            }));
            svg.appendChild(svgEl("text", {
                x: gx, y: height - 6, "text-anchor": "middle",
                class: "chart-axis-tick"
            }, Math.round(maxVal * ratio)));
        });

        const barsGroup = svgEl("g");
        svg.appendChild(barsGroup);
        const tooltip = createSvgTooltip(svg, width, height);

        rows.forEach((item, idx) => {
            const val = Number(item.value) || 0;
            const y = padTop + idx * rowH;
            const barW = Math.max(4, (val / maxVal) * plotW);
            const color = item.color || PALETTE[idx % PALETTE.length];

            const rowG = svgEl("g", { class: "chart-bar-row" });
            rowG.appendChild(svgEl("text", {
                x: padLeft - 10, y: y + 17, "text-anchor": "end",
                class: "chart-y-label"
            }, item.label));

            rowG.appendChild(svgEl("rect", {
                x: padLeft, y: y + 4, width: plotW, height: 20, rx: 6,
                class: "chart-bar-track"
            }));

            const bar = svgEl("rect", {
                x: padLeft, y: y + 4, width: barW, height: 20, rx: 6,
                fill: color, class: "chart-bar-fill"
            });

            const valTxt = svgEl("text", {
                x: padLeft + barW + 8, y: y + 18,
                class: "chart-value-label"
            }, val);

            rowG.append(bar, valTxt);
            barsGroup.appendChild(rowG);

            const detail = item.note ? `${val} ${unit} (${item.note})` : `${val} ${unit}`;
            bindInteractive(rowG, readout, tooltip, padLeft + barW / 2, y + 6, item.label, detail);
        });
    }

    // 2. Interactive Donut / Ring Chart with Center KPI Readout
    function renderDonutChart(container, { items = [], centerLabel = "Total Mentions", ariaLabel = "Donut chart" }) {
        if (!container) return;
        const width = 540;
        const height = 290;
        const { wrap, svg, readout } = createChartShell(container, width, height, ariaLabel);
        const total = items.reduce((acc, d) => acc + (Number(d.value) || 0), 0);
        if (!items.length || total <= 0) {
            svg.appendChild(svgEl("text", { x: 20, y: 40, class: "chart-empty-label" }, "No data available."));
            return;
        }

        const cx = 155;
        const cy = 145;
        const r = 92;
        const circumference = 2 * Math.PI * r;

        const ringGroup = svgEl("g");
        svg.appendChild(ringGroup);

        // Background ring
        ringGroup.appendChild(svgEl("circle", {
            cx, cy, r, fill: "none", "stroke-width": 28, class: "chart-donut-track"
        }));

        const centerVal = svgEl("text", {
            x: cx, y: cy + 2, "text-anchor": "middle", class: "chart-donut-kpi"
        }, String(total));
        const centerSub = svgEl("text", {
            x: cx, y: cy + 22, "text-anchor": "middle", class: "chart-donut-sub"
        }, centerLabel);
        svg.append(centerVal, centerSub);

        const legendGroup = svgEl("g");
        svg.appendChild(legendGroup);
        const tooltip = createSvgTooltip(svg, width, height);

        let offset = 0;
        items.forEach((item, idx) => {
            const val = Number(item.value) || 0;
            const frac = val / total;
            const dash = frac * circumference;
            const color = item.color || PALETTE[idx % PALETTE.length];
            const pct = Math.round(frac * 100);

            const arc = svgEl("circle", {
                cx, cy, r,
                fill: "none",
                stroke: color,
                "stroke-width": 28,
                "stroke-dasharray": `${dash.toFixed(2)} ${(circumference - dash).toFixed(2)}`,
                "stroke-dashoffset": `${(-offset).toFixed(2)}`,
                transform: `rotate(-90 ${cx} ${cy})`,
                class: "chart-donut-slice"
            });
            ringGroup.appendChild(arc);

            const midAngle = ((offset + dash / 2) / circumference) * 2 * Math.PI - Math.PI / 2;
            const tx = cx + Math.cos(midAngle) * (r * 0.85);
            const ty = cy + Math.sin(midAngle) * (r * 0.85);

            // Legend item on right
            const ly = 44 + idx * 42;
            const legG = svgEl("g", { class: "chart-legend-row" });
            legG.appendChild(svgEl("rect", { x: 295, y: ly, width: 12, height: 12, rx: 3, fill: color }));
            legG.appendChild(svgEl("text", { x: 315, y: ly + 11, class: "chart-legend-label" }, item.label));
            legG.appendChild(svgEl("text", { x: 525, y: ly + 11, "text-anchor": "end", class: "chart-value-label" }, `${val} (${pct}%)`));
            legendGroup.appendChild(legG);

            const onEnter = () => {
                centerVal.textContent = `${pct}%`;
                centerSub.textContent = `${item.label.slice(0, 18)} (${val})`;
                arc.setAttribute("stroke-width", "33");
            };
            const onLeave = () => {
                centerVal.textContent = String(total);
                centerSub.textContent = centerLabel;
                arc.setAttribute("stroke-width", "28");
            };

            const detail = `${val} schemes (${pct}% share)`;
            bindInteractive(arc, readout, tooltip, tx, ty, item.label, detail, onEnter, onLeave);
            bindInteractive(legG, readout, tooltip, 410, ly, item.label, detail, onEnter, onLeave);

            offset += dash;
        });

        wrap.classList.add("has-legend");
    }

    // 3. Stacked / Segmented Horizontal Bar Chart + Breakdown Bars
    function renderStackedBarChart(container, { segments = [], ariaLabel = "Funding breakdown chart" }) {
        if (!container) return;
        const width = 620;
        const height = 270;
        const { svg, readout } = createChartShell(container, width, height, ariaLabel);
        const total = segments.reduce((s, x) => s + (Number(x.value) || 0), 0);
        if (!segments.length || total <= 0) {
            svg.appendChild(svgEl("text", { x: 20, y: 40, class: "chart-empty-label" }, "No funding records match this filter."));
            return;
        }

        const padX = 24;
        const barW = width - padX * 2;
        const barY = 34;
        const barH = 38;

        svg.appendChild(svgEl("text", { x: padX, y: 20, class: "chart-axis-tick" }, `100% Share Across ${total} Scholarships`));
        svg.appendChild(svgEl("rect", { x: padX, y: barY, width: barW, height: barH, rx: 10, class: "chart-bar-track" }));

        const segGroup = svgEl("g");
        const detailGroup = svgEl("g");
        svg.append(segGroup, detailGroup);
        const tooltip = createSvgTooltip(svg, width, height);

        let curX = padX;
        segments.forEach((seg, idx) => {
            const val = Number(seg.value) || 0;
            const frac = val / total;
            const segW = Math.max(4, frac * barW);
            const pct = Math.round(frac * 100);
            const color = seg.color || PALETTE[idx % PALETTE.length];

            const rect = svgEl("rect", {
                x: curX, y: barY, width: segW, height: barH,
                rx: idx === 0 || idx === segments.length - 1 ? 6 : 2,
                fill: color, class: "chart-bar-fill"
            });
            segGroup.appendChild(rect);

            // Individual comparative sub-bar below for effortless precision reading
            const rowY = 100 + idx * 36;
            const rowG = svgEl("g", { class: "chart-bar-row" });
            rowG.appendChild(svgEl("rect", { x: padX, y: rowY + 4, width: 12, height: 12, rx: 3, fill: color }));
            rowG.appendChild(svgEl("text", { x: padX + 20, y: rowY + 14, class: "chart-legend-label" }, seg.label));

            const miniTrackX = 240;
            const miniTrackW = 285;
            rowG.appendChild(svgEl("rect", { x: miniTrackX, y: rowY + 5, width: miniTrackW, height: 12, rx: 6, class: "chart-bar-track" }));
            rowG.appendChild(svgEl("rect", { x: miniTrackX, y: rowY + 5, width: Math.max(4, frac * miniTrackW), height: 12, rx: 6, fill: color }));
            rowG.appendChild(svgEl("text", { x: width - padX, y: rowY + 15, "text-anchor": "end", class: "chart-value-label" }, `${val} (${pct}%)`));
            detailGroup.appendChild(rowG);

            const detail = `${val} scholarships (${pct}%)`;
            bindInteractive(rect, readout, tooltip, curX + segW / 2, barY, seg.label, detail);
            bindInteractive(rowG, readout, tooltip, miniTrackX + 100, rowY, seg.label, detail);

            curX += segW;
        });
    }

    // 4. Smooth Area / Line Chart (12-Month Deadline Distribution)
    function renderSmoothAreaChart(container, { points = [], ariaLabel = "Monthly distribution area chart" }) {
        if (!container) return;
        const width = 640;
        const height = 270;
        const { svg, readout } = createChartShell(container, width, height, ariaLabel);
        if (!points.length) {
            svg.appendChild(svgEl("text", { x: 20, y: 40, class: "chart-empty-label" }, "No monthly deadline data available."));
            return;
        }

        const padL = 44;
        const padR = 24;
        const padT = 26;
        const padB = 38;
        const plotW = width - padL - padR;
        const plotH = height - padT - padB;
        const maxVal = Math.max(4, ...points.map((p) => Number(p.value) || 0));

        const defs = svgEl("defs");
        const grad = svgEl("linearGradient", { id: "sgAreaGrad", x1: "0", y1: "0", x2: "0", y2: "1" });
        grad.appendChild(svgEl("stop", { offset: "0%", "stop-color": "#5265D9", "stop-opacity": "0.48" }));
        grad.appendChild(svgEl("stop", { offset: "100%", "stop-color": "#252B68", "stop-opacity": "0.04" }));
        defs.appendChild(grad);
        svg.appendChild(defs);

        // Horizontal grid lines
        [0, 0.25, 0.5, 0.75, 1].forEach((r) => {
            const gy = padT + plotH * (1 - r);
            svg.appendChild(svgEl("line", { x1: padL, y1: gy, x2: width - padR, y2: gy, class: "chart-grid-line" }));
            svg.appendChild(svgEl("text", { x: padL - 8, y: gy + 4, "text-anchor": "end", class: "chart-axis-tick" }, Math.round(maxVal * r)));
        });

        const coords = points.map((pt, i) => {
            const x = padL + (points.length > 1 ? (i / (points.length - 1)) * plotW : plotW / 2);
            const y = padT + plotH - ((Number(pt.value) || 0) / maxVal) * plotH;
            return { x, y, label: pt.label, value: Number(pt.value) || 0, note: pt.note || "" };
        });

        // Smooth cubic Bezier path
        let lineD = `M ${coords[0].x.toFixed(1)} ${coords[0].y.toFixed(1)}`;
        for (let i = 0; i < coords.length - 1; i += 1) {
            const p0 = coords[i];
            const p1 = coords[i + 1];
            const mx = (p0.x + p1.x) / 2;
            lineD += ` C ${mx.toFixed(1)} ${p0.y.toFixed(1)}, ${mx.toFixed(1)} ${p1.y.toFixed(1)}, ${p1.x.toFixed(1)} ${p1.y.toFixed(1)}`;
        }
        const areaD = `${lineD} L ${coords[coords.length - 1].x.toFixed(1)} ${(padT + plotH).toFixed(1)} L ${coords[0].x.toFixed(1)} ${(padT + plotH).toFixed(1)} Z`;

        svg.appendChild(svgEl("path", { d: areaD, fill: "url(#sgAreaGrad)", class: "chart-area-fill" }));
        svg.appendChild(svgEl("path", { d: lineD, fill: "none", stroke: "#5265D9", "stroke-width": 3, "stroke-linecap": "round", class: "chart-line-stroke" }));

        const dotsGroup = svgEl("g");
        svg.appendChild(dotsGroup);
        const tooltip = createSvgTooltip(svg, width, height);

        coords.forEach((pt) => {
            svg.appendChild(svgEl("text", {
                x: pt.x, y: height - 14, "text-anchor": "middle", class: "chart-axis-tick"
            }, pt.label));

            const nodeG = svgEl("g");
            const hit = svgEl("circle", { cx: pt.x, cy: pt.y, r: 15, fill: "transparent" });
            const dot = svgEl("circle", { cx: pt.x, cy: pt.y, r: 5, fill: "#A5A9FF", stroke: "#080B19", "stroke-width": 2, class: "chart-point-dot" });
            nodeG.append(hit, dot);
            dotsGroup.appendChild(nodeG);

            const detail = pt.note ? `${pt.value} deadlines (${pt.note})` : `${pt.value} scholarship deadlines`;
            bindInteractive(nodeG, readout, tooltip, pt.x, pt.y, `${pt.label} 2027`, detail,
                () => dot.setAttribute("r", "7.5"),
                () => dot.setAttribute("r", "5"));
        });
    }

    // 5. Lollipop Chart (Academic Field & Stream Coverage)
    function renderLollipopChart(container, { items = [], ariaLabel = "Academic stream coverage chart" }) {
        if (!container) return;
        const rows = items.slice(0, 8);
        const width = 600;
        const rowH = 35;
        const padL = 178;
        const padR = 54;
        const padT = 18;
        const height = Math.max(220, padT + rows.length * rowH + 22);
        const { svg, readout } = createChartShell(container, width, height, ariaLabel);
        if (!rows.length) {
            svg.appendChild(svgEl("text", { x: 20, y: 40, class: "chart-empty-label" }, "No academic field data."));
            return;
        }

        const maxVal = Math.max(1, ...rows.map((r) => Number(r.value) || 0));
        const plotW = width - padL - padR;

        [0, 0.5, 1].forEach((r) => {
            const gx = padL + plotW * r;
            svg.appendChild(svgEl("line", { x1: gx, y1: padT, x2: gx, y2: height - 22, class: "chart-grid-line" }));
            svg.appendChild(svgEl("text", { x: gx, y: height - 6, "text-anchor": "middle", class: "chart-axis-tick" }, Math.round(maxVal * r)));
        });

        const group = svgEl("g");
        svg.appendChild(group);
        const tooltip = createSvgTooltip(svg, width, height);

        rows.forEach((item, idx) => {
            const val = Number(item.value) || 0;
            const y = padT + idx * rowH + 14;
            const cx = padL + Math.max(8, (val / maxVal) * plotW);
            const color = item.color || PALETTE[(idx + 2) % PALETTE.length];

            const g = svgEl("g");
            g.appendChild(svgEl("text", { x: padL - 10, y: y + 4, "text-anchor": "end", class: "chart-y-label" }, item.label));
            g.appendChild(svgEl("line", { x1: padL, y1: y, x2: cx, y2: y, stroke: color, "stroke-width": 4, "stroke-linecap": "round" }));
            const circle = svgEl("circle", { cx, cy: y, r: 8, fill: color, stroke: "#080B19", "stroke-width": 2 });
            g.appendChild(circle);
            g.appendChild(svgEl("text", { x: cx + 14, y: y + 4, class: "chart-value-label" }, val));
            group.appendChild(g);

            bindInteractive(g, readout, tooltip, cx, y, item.label, `${val} eligible schemes`,
                () => circle.setAttribute("r", "10.5"),
                () => circle.setAttribute("r", "8"));
        });
    }

    // 6. Grouped Comparative Bar Chart (UNESCO SDG 4 & 10 Benchmarks vs ScholarGO)
    function renderGroupedBarChart(container, { groups = [], seriesLabels = ["Global Baseline", "ScholarGO Coverage"], ariaLabel = "SDG Equity benchmark comparison" }) {
        if (!container) return;
        const width = 620;
        const height = 285;
        const { svg, readout } = createChartShell(container, width, height, ariaLabel);
        if (!groups.length) return;

        const padL = 44;
        const padR = 20;
        const padT = 36;
        const padB = 56;
        const plotW = width - padL - padR;
        const plotH = height - padT - padB;
        const maxVal = 100;

        // Legend at top
        svg.appendChild(svgEl("rect", { x: padL, y: 10, width: 12, height: 12, rx: 3, fill: "#8E95BA" }));
        svg.appendChild(svgEl("text", { x: padL + 18, y: 20, class: "chart-legend-label" }, seriesLabels[0]));
        svg.appendChild(svgEl("rect", { x: padL + 195, y: 10, width: 12, height: 12, rx: 3, fill: "#5265D9" }));
        svg.appendChild(svgEl("text", { x: padL + 213, y: 20, class: "chart-legend-label" }, seriesLabels[1]));

        [0, 25, 50, 75, 100].forEach((tick) => {
            const gy = padT + plotH - (tick / maxVal) * plotH;
            svg.appendChild(svgEl("line", { x1: padL, y1: gy, x2: width - padR, y2: gy, class: "chart-grid-line" }));
            svg.appendChild(svgEl("text", { x: padL - 8, y: gy + 4, "text-anchor": "end", class: "chart-axis-tick" }, `${tick}%`));
        });

        const barsGroup = svgEl("g");
        svg.appendChild(barsGroup);
        const tooltip = createSvgTooltip(svg, width, height);

        const grpW = plotW / groups.length;
        const barW = Math.min(30, grpW * 0.28);

        groups.forEach((grp, idx) => {
            const centerX = padL + grpW * (idx + 0.5);
            const vA = Math.max(0, Math.min(100, Number(grp.baseline) || 0));
            const vB = Math.max(0, Math.min(100, Number(grp.scholargo) || 0));

            const hA = (vA / maxVal) * plotH;
            const hB = (vB / maxVal) * plotH;
            const yA = padT + plotH - hA;
            const yB = padT + plotH - hB;

            const barA = svgEl("rect", {
                x: centerX - barW - 3, y: yA, width: barW, height: Math.max(4, hA), rx: 5,
                fill: "#8E95BA", class: "chart-bar-fill"
            });
            const barB = svgEl("rect", {
                x: centerX + 3, y: yB, width: barW, height: Math.max(4, hB), rx: 5,
                fill: "#5265D9", class: "chart-bar-fill"
            });

            svg.appendChild(svgEl("text", {
                x: centerX, y: height - 30, "text-anchor": "middle", class: "chart-axis-tick"
            }, grp.label));
            svg.appendChild(svgEl("text", {
                x: centerX, y: height - 15, "text-anchor": "middle", class: "chart-axis-sub"
            }, grp.sublabel || ""));

            barsGroup.append(barA, barB);

            bindInteractive(barA, readout, tooltip, centerX - barW / 2, yA, `${grp.label} (${seriesLabels[0]})`, `${vA}% — ${grp.note || ""}`);
            bindInteractive(barB, readout, tooltip, centerX + barW / 2, yB, `${grp.label} (${seriesLabels[1]})`, `${vB}% — ${grp.note || ""}`);
        });
    }

    // 7. Interactive Student Journey & Readiness Funnel Chart
    function renderFunnelChart(container, { stages = [], ariaLabel = "Student readiness funnel chart" }) {
        if (!container) return;
        const width = 620;
        const stageH = 48;
        const padT = 14;
        const height = Math.max(240, padT + stages.length * (stageH + 10) + 12);
        const { svg, readout } = createChartShell(container, width, height, ariaLabel);
        if (!stages.length) return;

        const maxVal = Math.max(1, ...stages.map((s) => Number(s.value) || 0));
        const maxBarW = 350;
        const centerX = 270;

        const group = svgEl("g");
        svg.appendChild(group);
        const tooltip = createSvgTooltip(svg, width, height);

        stages.forEach((st, idx) => {
            const val = Number(st.value) || 0;
            // Log-scaled fallback width so 147 vs 1 stays visible and visually proportional as a funnel
            const ratio = maxVal > 0 ? Math.max(0.24, 1 - idx * 0.19) : 0.3;
            const stageW = Math.max(96, maxBarW * ratio);
            const nextRatio = maxVal > 0 ? Math.max(0.18, 1 - (idx + 1) * 0.19) : 0.24;
            const nextW = idx === stages.length - 1 ? stageW * 0.86 : Math.max(82, maxBarW * nextRatio);

            const y = padT + idx * (stageH + 10);
            const x1 = centerX - stageW / 2;
            const x2 = centerX + stageW / 2;
            const nx1 = centerX - nextW / 2;
            const nx2 = centerX + nextW / 2;
            const ny = y + stageH;

            const color = st.color || PALETTE[idx % PALETTE.length];
            const poly = svgEl("polygon", {
                points: `${x1},${y} ${x2},${y} ${nx2},${ny} ${nx1},${ny}`,
                fill: color,
                class: "chart-funnel-stage"
            });

            const g = svgEl("g");
            g.appendChild(poly);
            g.appendChild(svgEl("text", {
                x: centerX, y: y + 29, "text-anchor": "middle", class: "chart-funnel-val"
            }, String(val)));

            g.appendChild(svgEl("text", {
                x: centerX + maxBarW / 2 + 22, y: y + 21, class: "chart-legend-label"
            }, st.label));
            g.appendChild(svgEl("text", {
                x: centerX + maxBarW / 2 + 22, y: y + 38, class: "chart-axis-sub"
            }, st.caption || ""));

            group.appendChild(g);
            bindInteractive(g, readout, tooltip, centerX, y + 10, st.label, `${val} — ${st.caption || ""}`);
        });
    }

    window.ScholarGoCharts = {
        renderHorizontalBarChart,
        renderDonutChart,
        renderStackedBarChart,
        renderSmoothAreaChart,
        renderLollipopChart,
        renderGroupedBarChart,
        renderFunnelChart
    };
})();
