// ==========================================
// SCHOLARGO — SIDE-BY-SIDE SCHOLARSHIP COMPARISON
// ==========================================

document.addEventListener("DOMContentLoaded", () => {
    const pickerEl = document.getElementById("comparePickerSelect");
    const addBtn = document.getElementById("addCompareBtn");
    const clearBtn = document.getElementById("clearCompareBtn");
    const statusBanner = document.getElementById("compareStatusBanner");
    const emptyState = document.getElementById("compareEmptyState");
    const tableWrap = document.getElementById("compareTableWrap");
    const headEl = document.getElementById("compareHead");
    const bodyEl = document.getElementById("compareBody");

    function showBanner(text, variant = "is-info") {
        if (!text) {
            statusBanner.hidden = true;
            return;
        }
        statusBanner.className = `notice-banner ${variant}`;
        statusBanner.textContent = text;
        statusBanner.hidden = false;
    }

    function readUrlIds() {
        const params = new URLSearchParams(window.location.search);
        const raw = (params.get("ids") || "").trim();
        if (!raw) return null;
        const parsed = raw
            .split(",")
            .map((v) => Number(v.trim()))
            .filter((n) => Number.isInteger(n) && n > 0);
        return parsed.slice(0, 4);
    }

    function formatList(items, fallback = "Not specified") {
        if (!Array.isArray(items) || !items.length) return fallback;
        return items.join(", ");
    }

    function formatScope(scope, codes) {
        if (scope === "all") return "Open globally (all countries unless excluded)";
        if (Array.isArray(codes) && codes.length) return `Specific: ${codes.join(", ")}`;
        return "See official guidelines";
    }

    function formatDocsSummary(readiness) {
        const req = (readiness?.required || []).length;
        const opt = (readiness?.optional || []).length;
        const chk = (readiness?.check_with_provider || []).length;
        const topTitles = (readiness?.required || []).slice(0, 3).map((d) => d.title).join("; ");
        return `Required: ${req} | Optional: ${opt} | Check provider: ${chk}${topTitles ? ` (${topTitles})` : ""}`;
    }

    async function loadPickerOptions() {
        if (!pickerEl) return;
        try {
            const resp = await window.ScholarGoApi.request("/scholarships");
            const data = await resp.json().catch(() => ({}));
            const items = Array.isArray(data.scholarships) ? data.scholarships : [];
            pickerEl.replaceChildren();
            const blank = document.createElement("option");
            blank.value = "";
            blank.textContent = "-- Select a scholarship to add --";
            pickerEl.appendChild(blank);

            items.forEach((sch) => {
                const opt = document.createElement("option");
                opt.value = String(sch.id);
                opt.textContent = `${sch.name} (${sch.provider_country || "IN"} — ${sch.award_currency || "INR"})`;
                pickerEl.appendChild(opt);
            });
        } catch {
            pickerEl.replaceChildren();
            const errOpt = document.createElement("option");
            errOpt.value = "";
            errOpt.textContent = "Unable to load catalogue list";
            pickerEl.appendChild(errOpt);
        }
    }

    async function renderComparison() {
        const ids = window.ScholarGoApi.getCompareIds();
        if (!ids.length) {
            tableWrap.hidden = true;
            emptyState.hidden = false;
            headEl.replaceChildren();
            bodyEl.replaceChildren();
            return;
        }

        emptyState.hidden = true;
        showBanner("Loading side-by-side comparison...", "is-info");

        const loader = window.ScholarGoMotion?.createContextualLoader && tableWrap?.parentElement
            ? window.ScholarGoMotion.createContextualLoader({
                container: tableWrap.parentElement,
                insertBefore: tableWrap,
                context: "compare",
                compact: true
            })
            : null;

        try {
            const resp = await window.ScholarGoApi.request(`/scholarships/compare?ids=${encodeURIComponent(ids.join(","))}`);
            const data = await resp.json().catch(() => ({}));
            if (!resp.ok || !Array.isArray(data.scholarships) || !data.scholarships.length) {
                tableWrap.hidden = true;
                emptyState.hidden = false;
                showBanner(data.message || "Could not load selected scholarships.", "is-err");
                return;
            }

            showBanner("", "is-info");
            const schemes = data.scholarships;

            // Header row
            headEl.replaceChildren();
            const hr = document.createElement("tr");
            const corner = document.createElement("th");
            corner.scope = "col";
            corner.textContent = "Comparison Field";
            hr.appendChild(corner);

            schemes.forEach((sch) => {
                const th = document.createElement("th");
                th.scope = "col";
                const title = document.createElement("div");
                title.className = "compare-col-title";
                title.textContent = sch.name;

                const sub = document.createElement("div");
                sub.className = "field-hint";
                sub.textContent = `${sch.provider} (${sch.provider_country || "IN"})`;

                const removeBtn = document.createElement("button");
                removeBtn.type = "button";
                removeBtn.className = "btn-subtle btn-sm compare-col-remove";
                removeBtn.textContent = "Remove";
                removeBtn.addEventListener("click", () => {
                    const remaining = window.ScholarGoApi.getCompareIds().filter((x) => x !== Number(sch.id));
                    window.ScholarGoApi.saveCompareIds(remaining);
                    renderComparison();
                });

                th.append(title, sub, removeBtn);
                hr.appendChild(th);
            });
            headEl.appendChild(hr);

            const rows = [
                {
                    label: "Eligibility X-Ray",
                    renderElement: (s) => (
                        window.ScholarGoApi?.buildEligibilityXrayStrip
                            ? window.ScholarGoApi.buildEligibilityXrayStrip(s, { compact: true })
                            : document.createTextNode(s.academic_grading_scale || "Direct scale")
                    )
                },
                {
                    label: "Verification & Status",
                    render: (s) => {
                        const stLabel = window.ScholarGoApi?.formatCycleStatusLabel
                            ? window.ScholarGoApi.formatCycleStatusLabel(s)
                            : (s.record_status || s.application_status || "Annual Cycle");
                        const chk = window.ScholarGoApi?.formatCheckDateLabel
                            ? window.ScholarGoApi.formatCheckDateLabel(s.last_verified)
                            : (/^\d{4}-\d{2}-\d{2}$/.test(String(s.last_verified || "").trim())
                                ? `Information last checked: ${String(s.last_verified).trim()}`
                                : "Information check date not recorded");
                        return `${stLabel} (${chk})`;
                    }
                },
                {
                    label: "Provider Country & Type",
                    render: (s) => `${s.provider_country || "IN"} | ${s.provider_type || "government"}`
                },
                {
                    label: "Eligible Citizenships",
                    render: (s) => formatScope(s.citizenship_scope, s.eligible_citizenships)
                },
                {
                    label: "Eligible Residences",
                    render: (s) => formatScope(s.residence_scope, s.eligible_residences)
                },
                {
                    label: "Study Destinations",
                    render: (s) => formatScope(s.destination_scope, s.study_destinations)
                },
                {
                    label: "Education Levels",
                    render: (s) => formatList(s.education_levels)
                },
                {
                    label: "Eligible Courses",
                    render: (s) => s.eligible_courses || "Not specified"
                },
                {
                    label: "Award & Original Currency",
                    render: (s) => `${s.amount || "Not specified"} [${s.award_currency || "INR"} / ${s.award_period || "per_year"}] (Not currency-converted)`
                },
                {
                    label: "Financial Need Criteria",
                    render: (s) => `${s.income_limit_text || "Not specified"} (${s.financial_currency || s.award_currency || "INR"})`
                },
                {
                    label: "Academic Grading Scale",
                    render: (s) => s.academic_grading_scale || "percentage_100"
                },
                {
                    label: "Deadline & Source Timezone",
                    render: (s) => {
                        if (window.ScholarGoApi?.formatDeadlineBadge && (!s.application_deadline || s.application_status === "date_unverified")) {
                            return `${window.ScholarGoApi.formatDeadlineBadge(s)} — ${s.deadline_timezone || "Asia/Kolkata"}`;
                        }
                        if (!s.application_deadline) return `Annual Cycle: Check Portal (${s.deadline_timezone || "Asia/Kolkata"})`;
                        const timeTxt = s.deadline_time ? ` at ${s.deadline_time}` : " (date only — time not specified by source)";
                        const badgeTxt = window.ScholarGoApi?.formatDeadlineBadge ? window.ScholarGoApi.formatDeadlineBadge(s) : s.application_deadline;
                        return `${badgeTxt}${timeTxt} — ${s.deadline_timezone || "Asia/Kolkata"}`;
                    }
                },
                {
                    label: "Document Readiness",
                    render: (s) => formatDocsSummary(s.document_readiness)
                },
                {
                    label: "Eligibility Summary",
                    render: (s) => s.eligibility_rules || "See official source"
                },
                {
                    label: "Exceptions & Notes",
                    render: (s) => [s.exceptions, s.verification_notes].filter(Boolean).join(" | ") || "None recorded"
                }
            ];

            bodyEl.replaceChildren();
            rows.forEach((rowDef) => {
                const tr = document.createElement("tr");
                const th = document.createElement("th");
                th.scope = "row";
                th.textContent = rowDef.label;
                tr.appendChild(th);

                schemes.forEach((sch) => {
                    const td = document.createElement("td");
                    if (typeof rowDef.renderElement === "function") {
                        td.appendChild(rowDef.renderElement(sch));
                    } else {
                        td.textContent = rowDef.render(sch);
                    }
                    tr.appendChild(td);
                });
                bodyEl.appendChild(tr);
            });

            // Actions row (safe links + save/track)
            const actionTr = document.createElement("tr");
            const actionTh = document.createElement("th");
            actionTh.scope = "row";
            actionTh.textContent = "Official Links & Actions";
            actionTr.appendChild(actionTh);

            schemes.forEach((sch) => {
                const td = document.createElement("td");
                const wrap = document.createElement("div");
                wrap.className = "compare-cell-actions";

                const appUrl = window.ScholarGoApi.safeHttpsUrl(sch.official_application_url);
                if (appUrl) {
                    const a = document.createElement("a");
                    a.href = appUrl;
                    a.target = "_blank";
                    a.rel = "noopener noreferrer";
                    a.className = "secondary-btn btn-sm";
                    a.textContent = "Official Portal";
                    wrap.appendChild(a);
                }

                const srcUrl = window.ScholarGoApi.safeHttpsUrl(sch.official_source_url);
                if (srcUrl) {
                    const a = document.createElement("a");
                    a.href = srcUrl;
                    a.target = "_blank";
                    a.rel = "noopener noreferrer";
                    a.className = "btn-subtle btn-sm";
                    a.textContent = "Official Source";
                    wrap.appendChild(a);
                }

                const trackBtn = document.createElement("button");
                trackBtn.type = "button";
                trackBtn.className = "primary-btn btn-sm";
                trackBtn.textContent = "Add to Tracker";
                trackBtn.addEventListener("click", async () => {
                    const user = window.ScholarGoAuth?.getUser();
                    if (!user) {
                        showBanner("Sign in or create an account via Log In / Sign Up in the navigation bar to track applications.", "is-warn");
                        return;
                    }
                    const r = await window.ScholarGoApi.request("/application-tracker", {
                        method: "POST",
                        body: { scholarship_id: sch.id }
                    });
                    const d = await r.json().catch(() => ({}));
                    showBanner(d.message || "Added to tracker.", r.ok ? "is-ok" : "is-err");
                });
                wrap.appendChild(trackBtn);

                td.appendChild(wrap);
                actionTr.appendChild(td);
            });
            bodyEl.appendChild(actionTr);

            tableWrap.hidden = false;
        } catch {
            showBanner("Unable to connect to ScholarGo backend for comparison.", "is-err");
        } finally {
            loader?.stop();
        }
    }

    const urlIds = readUrlIds();
    if (urlIds && urlIds.length) {
        window.ScholarGoApi.saveCompareIds(urlIds);
    }

    addBtn?.addEventListener("click", () => {
        const val = Number(pickerEl?.value || 0);
        if (!val) {
            showBanner("Select a scholarship first.", "is-warn");
            return;
        }
        const current = window.ScholarGoApi.getCompareIds();
        if (current.includes(val)) {
            showBanner("That scholarship is already in your comparison.", "is-info");
            return;
        }
        if (current.length >= 4) {
            showBanner("You can compare at most 4 scholarships at a time. Remove one first.", "is-warn");
            return;
        }
        window.ScholarGoApi.saveCompareIds([...current, val]);
        renderComparison();
    });

    clearBtn?.addEventListener("click", () => {
        window.ScholarGoApi.clearCompareIds();
        showBanner("Comparison cleared.", "is-info");
        renderComparison();
    });

    loadPickerOptions();
    renderComparison();
});
