// ==========================================
// SCHOLARGO — GLOBAL DISCOVERY, PROGRESSIVE FILTERS & DETAIL DRAWER
// ==========================================

document.addEventListener("DOMContentLoaded", () => {
    const form = document.getElementById("scholarshipForm");
    const searchBtn = document.getElementById("searchButton");
    const resetBtn = document.getElementById("resetFiltersBtn");
    const drawerResetBtn = document.getElementById("drawerResetBtn");
    const drawerApplyBtn = document.getElementById("drawerApplyBtn");
    const resultsEl = document.getElementById("results");
    const summaryBanner = document.getElementById("discoverSummaryBanner");
    const portalsEl = document.getElementById("discoveryPortals");
    const prefillBar = document.getElementById("prefillProfileBar");
    const prefillBtn = document.getElementById("prefillProfileBtn");
    const intlModeNotice = document.getElementById("intlModeNotice");
    const toggleIndiaBtn = document.getElementById("toggleIndiaCriteriaBtn");

    const openFiltersBtn = document.getElementById("openFiltersDrawerBtn");
    const closeFiltersBtn = document.getElementById("closeFiltersDrawerBtn");
    const filtersBackdrop = document.getElementById("filtersDrawerBackdrop");
    const filtersDrawer = document.getElementById("advancedCriteriaSection");
    const activeCountBadge = document.getElementById("activeFiltersCountBadge");
    const activeChipsEl = document.getElementById("activeFilterChips");

    const viewGridBtn = document.getElementById("viewGridBtn");
    const viewListBtn = document.getElementById("viewListBtn");

    const trayBar = document.getElementById("compareTrayBar");
    const trayCount = document.getElementById("compareTrayCount");
    const trayClear = document.getElementById("compareTrayClear");

    const detailDrawer = document.getElementById("schDetailDrawer");
    const detailBackdrop = document.getElementById("schDetailDrawerBackdrop");
    const detailCloseBtn = document.getElementById("schDetailCloseBtn");
    const detailBadges = document.getElementById("schDetailBadges");
    const detailTitle = document.getElementById("schDetailTitle");
    const detailSubtitle = document.getElementById("schDetailSubtitle");
    const detailBody = document.getElementById("schDetailBody");
    const detailFooter = document.getElementById("schDetailFooter");

    const modalBackdrop = document.getElementById("detailModalBackdrop");
    const modalTitle = document.getElementById("detailModalTitle");
    const modalBody = document.getElementById("detailModalBody");
    const modalClose = document.getElementById("detailModalClose");

    let savedProfileCache = null;
    let forceShowIndiaCriteria = false;
    let currentPage = 1;
    let activeViewMode = "grid";
    let activeDestinationScope = "";

    const paginationBar = document.getElementById("paginationBar");
    const paginationInfo = document.getElementById("paginationInfo");
    const prevPageBtn = document.getElementById("prevPageBtn");
    const nextPageBtn = document.getElementById("nextPageBtn");

    const FILTER_LABELS = [
        ["search_query", "Keyword"],
        ["level", "Level"],
        ["destination_country", "Destination"],
        ["funding_type_filter", "Funding"],
        ["citizenship_country", "Citizenship"],
        ["residence_country", "Residence"],
        ["indian_citizen", "Indian Citizen"],
        ["region_filter", "Region"],
        ["provider_country", "Provider Country"],
        ["provider_sector", "Sector"],
        ["provider_type", "Provider Type"],
        ["application_status_filter", "Cycle"],
        ["currency_filter", "Currency"],
        ["min_award", "Min Award"],
        ["max_award", "Max Award"],
        ["gpa_value", "4.0 GPA"],
        ["study_mode", "Study Mode"],
        ["gender", "Gender"],
        ["disability_percent", "Disability %"],
        ["special_circumstance", "Circumstance"],
        ["state", "State"],
        ["course", "Course"],
        ["income", "Income (INR)"],
        ["percentage", "Class 12 %"],
        ["board_percentile", "Percentile"],
        ["renewal_percentage", "Renewal %"],
        ["cgpa", "CGPA"],
        ["gate_score", "GATE"],
        ["study_year", "Study Year"],
        ["receives_other_scholarship", "Other Award"],
        ["category", "Category"]
    ];

    function setDrawerOpen(isOpen) {
        if (!filtersDrawer || !filtersBackdrop) return;
        filtersDrawer.hidden = !isOpen;
        filtersBackdrop.hidden = !isOpen;
        if (openFiltersBtn) openFiltersBtn.setAttribute("aria-expanded", String(isOpen));
        if (isOpen) {
            closeFiltersBtn?.focus();
        }
    }

    function openDetailDrawer() {
        if (!detailDrawer || !detailBackdrop) return;
        detailDrawer.hidden = false;
        detailBackdrop.hidden = false;
        detailCloseBtn?.focus();
    }

    function closeDetailDrawer() {
        if (!detailDrawer || !detailBackdrop) return;
        detailDrawer.hidden = true;
        detailBackdrop.hidden = true;
        detailBody?.replaceChildren();
        detailFooter?.replaceChildren();
    }

    openFiltersBtn?.addEventListener("click", () => setDrawerOpen(true));
    closeFiltersBtn?.addEventListener("click", () => setDrawerOpen(false));
    filtersBackdrop?.addEventListener("click", () => setDrawerOpen(false));

    detailCloseBtn?.addEventListener("click", closeDetailDrawer);
    detailBackdrop?.addEventListener("click", closeDetailDrawer);

    drawerApplyBtn?.addEventListener("click", () => {
        setDrawerOpen(false);
        currentPage = 1;
        runSearch();
    });

    function isNonIndiaProfileSelected() {
        const cit = (document.getElementById("citizenship_country")?.value || "").trim().toUpperCase();
        const res = (document.getElementById("residence_country")?.value || "").trim().toUpperCase();
        const ind = (document.getElementById("indian_citizen")?.value || "").trim().toLowerCase();
        if (ind === "no") return true;
        if (cit && cit !== "IN" && ind !== "yes") return true;
        if (res && res !== "IN" && ind !== "yes" && cit !== "IN") return true;
        return false;
    }

    function updateIndiaCriteriaVisibility() {
        const nonIndia = isNonIndiaProfileSelected();
        const hideIndia = nonIndia && !forceShowIndiaCriteria;
        if (intlModeNotice) {
            intlModeNotice.hidden = !nonIndia;
        }
        if (toggleIndiaBtn) {
            toggleIndiaBtn.textContent = hideIndia
                ? "Show India-specific criteria"
                : "Hide India-specific criteria";
        }
        document.querySelectorAll(".india-criterion").forEach((el) => {
            el.hidden = hideIndia;
        });
    }

    toggleIndiaBtn?.addEventListener("click", () => {
        forceShowIndiaCriteria = !forceShowIndiaCriteria;
        updateIndiaCriteriaVisibility();
        renderActiveFilterChips();
    });

    ["citizenship_country", "residence_country", "indian_citizen"].forEach((id) => {
        document.getElementById(id)?.addEventListener("change", () => {
            if (id === "citizenship_country") {
                const citVal = (document.getElementById("citizenship_country")?.value || "").trim().toUpperCase();
                const indEl = document.getElementById("indian_citizen");
                if (indEl && citVal) {
                    indEl.value = citVal === "IN" ? "yes" : "no";
                }
            }
            if (!isNonIndiaProfileSelected()) {
                forceShowIndiaCriteria = false;
            }
            updateIndiaCriteriaVisibility();
            renderActiveFilterChips();
        });
    });

    function renderActiveFilterChips() {
        if (!activeChipsEl) return;
        activeChipsEl.replaceChildren();
        const hideIndia = isNonIndiaProfileSelected() && !forceShowIndiaCriteria;
        const indiaOnlyIds = new Set([
            "state", "course", "income", "percentage", "board_percentile",
            "renewal_percentage", "cgpa", "gate_score", "study_year",
            "receives_other_scholarship", "category"
        ]);

        let activeCount = 0;
        let drawerOnlyCount = 0;
        const quickIds = new Set(["search_query", "level", "destination_country", "funding_type_filter"]);

        FILTER_LABELS.forEach(([id, label]) => {
            if (hideIndia && indiaOnlyIds.has(id)) return;
            const el = document.getElementById(id);
            const rawVal = (el?.value || "").trim();
            if (!rawVal) return;

            activeCount += 1;
            if (!quickIds.has(id)) drawerOnlyCount += 1;

            let displayVal = rawVal;
            if (el && el.tagName === "SELECT" && el.selectedIndex >= 0) {
                displayVal = el.options[el.selectedIndex].textContent.trim();
            }

            const chip = document.createElement("button");
            chip.type = "button";
            chip.className = "filter-chip";
            chip.setAttribute("aria-label", `Remove ${label} filter`);

            const txtSpan = document.createElement("span");
            txtSpan.textContent = `${label}: ${displayVal}`;
            const closeSpan = document.createElement("span");
            closeSpan.className = "filter-chip-x";
            closeSpan.setAttribute("aria-hidden", "true");
            closeSpan.textContent = "✕";

            chip.append(txtSpan, closeSpan);
            chip.addEventListener("click", () => {
                if (el) el.value = "";
                if (id === "citizenship_country" || id === "residence_country" || id === "indian_citizen") {
                    updateIndiaCriteriaVisibility();
                }
                currentPage = 1;
                runSearch();
            });
            activeChipsEl.appendChild(chip);
        });

        if (activeDestinationScope) {
            activeCount += 1;
            const scopeChip = document.createElement("button");
            scopeChip.type = "button";
            scopeChip.className = "filter-chip";
            scopeChip.setAttribute("aria-label", "Remove Destination Scope filter");

            const txtSpan = document.createElement("span");
            txtSpan.textContent = `Scope: ${activeDestinationScope === "international" ? "International" : "Domestic"}`;
            const closeSpan = document.createElement("span");
            closeSpan.className = "filter-chip-x";
            closeSpan.setAttribute("aria-hidden", "true");
            closeSpan.textContent = "✕";

            scopeChip.append(txtSpan, closeSpan);
            scopeChip.addEventListener("click", () => {
                activeDestinationScope = "";
                currentPage = 1;
                runSearch();
            });
            activeChipsEl.appendChild(scopeChip);
        }

        activeChipsEl.hidden = activeCount === 0;
        if (activeCountBadge) {
            activeCountBadge.textContent = String(drawerOnlyCount);
            activeCountBadge.hidden = drawerOnlyCount === 0;
        }
    }

    function openModal(titleText, buildFn) {
        modalTitle.textContent = titleText;
        modalBody.replaceChildren();
        buildFn(modalBody);
        modalBackdrop.hidden = false;
        modalClose?.focus();
    }

    function closeModal() {
        modalBackdrop.hidden = true;
        modalBody.replaceChildren();
    }

    modalClose?.addEventListener("click", closeModal);
    modalBackdrop?.addEventListener("click", (e) => {
        if (e.target === modalBackdrop) closeModal();
    });

    document.addEventListener("keydown", (e) => {
        if (e.key !== "Escape") return;
        if (modalBackdrop && !modalBackdrop.hidden) {
            closeModal();
        } else if (detailDrawer && !detailDrawer.hidden) {
            closeDetailDrawer();
        } else if (filtersDrawer && !filtersDrawer.hidden) {
            setDrawerOpen(false);
        }
    });

    function refreshCompareTray() {
        const ids = window.ScholarGoApi.getCompareIds();
        if (!ids.length) {
            trayBar.hidden = true;
            return;
        }
        trayCount.textContent = `${ids.length} of ${window.ScholarGoApi.maxCompareItems} scholarships selected for comparison`;
        trayBar.hidden = false;
    }

    trayClear?.addEventListener("click", () => {
        window.ScholarGoApi.clearCompareIds();
        refreshCompareTray();
        document.querySelectorAll("[data-compare-id]").forEach((btn) => {
            btn.textContent = "Compare";
            btn.classList.remove("primary-btn");
            btn.classList.add("btn-subtle");
        });
    });

    document.addEventListener("scholargo:compare-changed", refreshCompareTray);

    async function loadCountriesAndCurrencies() {
        try {
            const resp = await window.ScholarGoApi.request("/countries");
            const data = await resp.json().catch(() => ({}));
            const countries = Array.isArray(data.countries) ? data.countries : [];
            const currencies = Array.isArray(data.currencies) ? data.currencies : [];

            ["citizenship_country", "residence_country", "destination_country", "provider_country"].forEach((id) => {
                const select = document.getElementById(id);
                if (!select) return;
                countries.forEach((c) => {
                    const opt = document.createElement("option");
                    opt.value = c.code;
                    opt.textContent = `${c.name} (${c.code})`;
                    select.appendChild(opt);
                });
            });

            const curSelect = document.getElementById("currency_filter");
            if (curSelect) {
                currencies.forEach((c) => {
                    const opt = document.createElement("option");
                    opt.value = c.code;
                    opt.textContent = `${c.code} — ${c.name}`;
                    curSelect.appendChild(opt);
                });
            }
        } catch {
            // Non-blocking taxonomy fallback
        }
    }

    let initialAuthResolved = false;

    async function checkSavedProfilePrefill(authUser = undefined) {
        if (!prefillBar) return;
        let user = authUser;
        if (user === undefined) {
            if (window.ScholarGoAuth?.ready) {
                const state = await window.ScholarGoAuth.ready().catch(() => null);
                user = state?.user || null;
            } else {
                user = window.ScholarGoAuth?.getUser?.() || null;
            }
        }
        if (!user) {
            savedProfileCache = null;
            prefillBar.hidden = true;
            return;
        }
        try {
            const resp = await window.ScholarGoApi.request("/assistant/profile");
            if (!resp.ok) {
                prefillBar.hidden = true;
                return;
            }
            const data = await resp.json().catch(() => ({}));
            if (data.consent === true && data.profile) {
                savedProfileCache = data.profile;
                prefillBar.hidden = false;
            } else {
                prefillBar.hidden = true;
            }
        } catch {
            prefillBar.hidden = true;
        }
    }

    prefillBtn?.addEventListener("click", () => {
        if (!savedProfileCache) return;
        const p = savedProfileCache;
        const setVal = (id, val) => {
            const el = document.getElementById(id);
            if (el && val !== null && val !== undefined && val !== "") {
                el.value = String(val);
            }
        };
        setVal("level", p.education);
        setVal("state", p.state);
        setVal("course", p.course);
        setVal("income", p.income_rupees);
        setVal("percentage", p.percentage);
        setVal("board_percentile", p.board_percentile);
        setVal("renewal_percentage", p.renewal_percentage);
        setVal("indian_citizen", p.indian_citizen);
        setVal("study_year", p.study_year);
        setVal("study_mode", p.study_mode);
        setVal("receives_other_scholarship", p.receives_other_scholarship);
        setVal("category", p.category);
        setVal("gender", p.gender);
        setVal("disability_percent", p.disability_percent);
        setVal("special_circumstance", p.special_circumstance);
        setVal("cgpa", p.cgpa);
        setVal("gpa_value", p.gpa_value);
        setVal("gate_score", p.gate_score);
        setVal("residence_country", p.residence_country);
        if (Array.isArray(p.citizenship_countries) && p.citizenship_countries.length) {
            setVal("citizenship_country", p.citizenship_countries[0]);
        }
        if (Array.isArray(p.destination_countries) && p.destination_countries.length) {
            setVal("destination_country", p.destination_countries[0]);
        }
        updateIndiaCriteriaVisibility();
        currentPage = 1;
        runSearch();
    });

    function buildQueryString() {
        const params = new URLSearchParams();
        const hideIndia = isNonIndiaProfileSelected() && !forceShowIndiaCriteria;
        const indiaOnlyIds = new Set([
            "state", "course", "income", "percentage", "board_percentile",
            "renewal_percentage", "cgpa", "gate_score", "study_year",
            "receives_other_scholarship", "category"
        ]);
        const mappings = [
            ["search", "search_query"],
            ["education", "level"],
            ["citizenship", "citizenship_country"],
            ["residence", "residence_country"],
            ["destination", "destination_country"],
            ["indian_citizen", "indian_citizen"],
            ["state", "state"],
            ["course", "course"],
            ["income", "income"],
            ["percentage", "percentage"],
            ["board_percentile", "board_percentile"],
            ["renewal_percentage", "renewal_percentage"],
            ["cgpa", "cgpa"],
            ["gpa_value", "gpa_value"],
            ["gate_score", "gate_score"],
            ["study_year", "study_year"],
            ["study_mode", "study_mode"],
            ["other_scholarship", "receives_other_scholarship"],
            ["category", "category"],
            ["gender", "gender"],
            ["disability_percent", "disability_percent"],
            ["special_circumstance", "special_circumstance"],
            ["region", "region_filter"],
            ["provider_country", "provider_country"],
            ["provider_sector", "provider_sector"],
            ["provider_type", "provider_type"],
            ["funding_type", "funding_type_filter"],
            ["currency", "currency_filter"],
            ["min_award", "min_award"],
            ["max_award", "max_award"],
            ["application_status", "application_status_filter"],
            ["sort", "sort_select"]
        ];
        mappings.forEach(([paramKey, elementId]) => {
            if (hideIndia && indiaOnlyIds.has(elementId)) return;
            const val = (document.getElementById(elementId)?.value || "").trim();
            if (val) params.set(paramKey, val);
        });
        if (activeDestinationScope) {
            params.set("destination_scope", activeDestinationScope);
        }
        params.set("page", String(currentPage));
        params.set("per_page", "20");
        return params.toString();
    }

    function applyUrlQueryParams() {
        const params = new URLSearchParams(window.location.search);
        const setSelectOrInput = (elementId, rawVal) => {
            const el = document.getElementById(elementId);
            if (!el || !rawVal) return;
            const val = String(rawVal).trim();
            if (el.tagName === "SELECT") {
                const matchOpt = Array.from(el.options).find(
                    (opt) => opt.value.toLowerCase() === val.toLowerCase()
                );
                if (matchOpt) el.value = matchOpt.value;
            } else {
                el.value = val;
            }
        };

        setSelectOrInput("search_query", params.get("search"));
        setSelectOrInput("level", params.get("education") || params.get("level"));
        setSelectOrInput("citizenship_country", params.get("citizenship"));
        setSelectOrInput("residence_country", params.get("residence"));
        setSelectOrInput("destination_country", params.get("destination"));
        setSelectOrInput("region_filter", params.get("region"));
        setSelectOrInput("provider_country", params.get("provider_country"));
        setSelectOrInput("funding_type_filter", params.get("funding_type"));

        const citVal = (document.getElementById("citizenship_country")?.value || "").trim().toUpperCase();
        const indEl = document.getElementById("indian_citizen");
        if (indEl && citVal) {
            indEl.value = citVal === "IN" ? "yes" : "no";
        }

        const rawScope = (params.get("destination_scope") || "").trim().toLowerCase();
        activeDestinationScope = (rawScope === "domestic" || rawScope === "international") ? rawScope : "";
    }

    function computeFitSignal(sch) {
        const sat = Array.isArray(sch.criteria_satisfied) ? sch.criteria_satisfied.length : 0;
        const fail = Array.isArray(sch.criteria_failed) ? sch.criteria_failed.length : 0;
        const miss = Array.isArray(sch.missing_information) ? sch.missing_information.length : 0;
        const total = sat + fail + miss;
        let pct = 50;
        if (sch.match_status === "not_eligible" || fail > 0) {
            pct = total > 0 ? Math.max(12, Math.round((sat / total) * 100)) : 18;
            return { pct, tone: "is-low", label: "Not Eligible" };
        }
        if (sch.match_status === "likely_match") {
            pct = total > 0 ? Math.max(85, Math.round((sat / total) * 100)) : 95;
            return { pct, tone: "is-high", label: `${pct}% Fit` };
        }
        if (sch.match_status === "potential_match") {
            pct = total > 0 ? Math.max(62, Math.min(88, Math.round(((sat + 0.5 * miss) / total) * 100))) : 74;
            return { pct, tone: "is-mid", label: `${pct}% Fit` };
        }
        pct = total > 0 ? Math.max(40, Math.round((sat / total) * 100)) : 55;
        return { pct, tone: "is-info", label: `${pct}% Info` };
    }

    async function showExplainModal(sch) {
        openModal(`AI Grounded Explanation — ${sch.name}`, (container) => {
            const p = document.createElement("p");
            p.textContent = "Evaluating verified catalogue rules against your profile...";
            container.appendChild(p);

            window.ScholarGoApi.request("/assistant/explain", {
                method: "POST",
                body: { scholarship_id: sch.id }
            })
                .then((r) => r.json().then((d) => ({ ok: r.ok, data: d })))
                .then(({ ok, data }) => {
                    container.replaceChildren();
                    if (!ok || data.status !== "success") {
                        const err = document.createElement("p");
                        err.className = "notice-banner is-err";
                        err.textContent = data.message || "Unable to load explanation.";
                        container.appendChild(err);
                        return;
                    }

                    const sourceBadge = document.createElement("div");
                    sourceBadge.className = "notice-banner is-info";
                    sourceBadge.textContent = data.ai_summary_source === "gemini"
                        ? "Generated with configured Gemini API (strictly grounded in verified catalogue facts)."
                        : "Generated locally using ScholarGo's deterministic rule engine (no external AI call).";

                    const summaryBox = document.createElement("pre");
                    summaryBox.className = "modal-summary-pre";
                    summaryBox.textContent = data.ai_summary;

                    const checkNote = document.createElement("p");
                    checkNote.className = "field-hint";
                    const expCheckLbl = window.ScholarGoApi?.formatCheckDateLabel
                        ? window.ScholarGoApi.formatCheckDateLabel(data.verified_facts?.last_verified)
                        : (/^\d{4}-\d{2}-\d{2}$/.test(String(data.verified_facts?.last_verified || "").trim())
                            ? `Information last checked: ${String(data.verified_facts.last_verified).trim()}`
                            : "Information check date not recorded");
                    const expStatusTxt = window.ScholarGoApi?.formatCycleStatusLabel
                        ? window.ScholarGoApi.formatCycleStatusLabel({
                            record_status: data.verified_facts?.record_status,
                            application_status: data.verified_facts?.application_status,
                            verification_level: data.verified_facts?.verification_level,
                            is_date_verified: data.verified_facts?.is_date_verified,
                            application_deadline: data.verified_facts?.application_deadline
                        })
                        : (data.verified_facts?.record_status || "Date Unverified");
                    checkNote.textContent = `${expCheckLbl} | Cycle Status: ${expStatusTxt}`;

                    container.append(sourceBadge, summaryBox, checkNote);
                })
                .catch(() => {
                    container.replaceChildren();
                    const err = document.createElement("p");
                    err.className = "notice-banner is-err";
                    err.textContent = "Network error while generating grounded explanation.";
                    container.appendChild(err);
                });
        });
    }

    async function showDocumentsModal(sch) {
        openModal(`Document Readiness — ${sch.name}`, (container) => {
            const p = document.createElement("p");
            p.textContent = "Loading source-backed document readiness checklist...";
            container.appendChild(p);

            window.ScholarGoApi.request(`/scholarships/${sch.id}/documents`)
                .then((r) => r.json().then((d) => ({ ok: r.ok, data: d })))
                .then(({ ok, data }) => {
                    container.replaceChildren();
                    const dr = data.document_readiness || data.documents;
                    if (!ok || !dr) {
                        const err = document.createElement("p");
                        err.className = "notice-banner is-err";
                        err.textContent = data.message || "Unable to load documents checklist.";
                        container.appendChild(err);
                        return;
                    }
                    const privacy = document.createElement("div");
                    privacy.className = "notice-banner is-warn";
                    privacy.textContent = dr.privacy_notice || "ScholarGo never collects document uploads. Confirm directly with provider.";
                    container.appendChild(privacy);

                    [
                        ["Required Items", dr.required || []],
                        ["Optional / Situational Items", dr.optional || []],
                        ["Check Directly With Provider", dr.check_with_provider || []]
                    ].forEach(([heading, items]) => {
                        const group = document.createElement("div");
                        group.className = "document-group";
                        const h = document.createElement("h4");
                        h.textContent = `${heading} (${items.length})`;
                        group.appendChild(h);
                        if (!items.length) {
                            const empty = document.createElement("p");
                            empty.className = "field-hint";
                            empty.textContent = "None listed in this group.";
                            group.appendChild(empty);
                        } else {
                            const ul = document.createElement("ul");
                            items.forEach((doc) => {
                                const li = document.createElement("li");
                                const strong = document.createElement("strong");
                                strong.textContent = doc.title;
                                li.appendChild(strong);
                                if (doc.guidance) {
                                    li.appendChild(document.createTextNode(` — ${doc.guidance}`));
                                }
                                ul.appendChild(li);
                            });
                            group.appendChild(ul);
                        }
                        container.appendChild(group);
                    });
                })
                .catch(() => {
                    container.replaceChildren();
                    const err = document.createElement("p");
                    err.className = "notice-banner is-err";
                    err.textContent = "Unable to connect to documents endpoint.";
                    container.appendChild(err);
                });
        });
    }

    async function showVerificationHistoryModal(sch) {
        openModal(`Official Sources & History — ${sch.name}`, (container) => {
            const p = document.createElement("p");
            p.textContent = "Loading verification records and official sources...";
            container.appendChild(p);

            window.ScholarGoApi.request(`/scholarships/${sch.id}/verification-history`)
                .then((r) => r.json().then((d) => ({ ok: r.ok, data: d })))
                .then(({ ok, data }) => {
                    container.replaceChildren();
                    if (!ok) {
                        const err = document.createElement("p");
                        err.className = "notice-banner is-err";
                        err.textContent = data.message || "Unable to load verification history.";
                        container.appendChild(err);
                        return;
                    }

                    const statusNote = document.createElement("div");
                    statusNote.className = "notice-banner is-info";
                    const histCheckLbl = window.ScholarGoApi?.formatCheckDateLabel
                        ? window.ScholarGoApi.formatCheckDateLabel(data.last_verified)
                        : (/^\d{4}-\d{2}-\d{2}$/.test(String(data.last_verified || "").trim())
                            ? `Information last checked: ${String(data.last_verified).trim()}`
                            : "Information check date not recorded");
                    const histStatusTxt = window.ScholarGoApi?.formatCycleStatusLabel
                        ? window.ScholarGoApi.formatCycleStatusLabel({
                            record_status: data.record_status,
                            application_status: data.application_status,
                            verification_level: data.verification_level,
                            is_date_verified: data.is_date_verified,
                            academic_cycle: data.academic_cycle
                        })
                        : (data.record_status || data.application_status || "Date Unverified");
                    statusNote.textContent = `Status: ${histStatusTxt} | ${histCheckLbl} | Cycle: ${data.academic_cycle || "Annual"}`;
                    container.appendChild(statusNote);

                    const srcHeading = document.createElement("h3");
                    srcHeading.textContent = "Official Sources";
                    container.appendChild(srcHeading);

                    const sources = Array.isArray(data.sources) ? data.sources : [];
                    if (!sources.length) {
                        const none = document.createElement("p");
                        none.className = "field-hint";
                        none.textContent = "No additional official source links recorded.";
                        container.appendChild(none);
                    } else {
                        const ul = document.createElement("ul");
                        sources.forEach((src) => {
                            const li = document.createElement("li");
                            const safeHref = window.ScholarGoApi.safeHttpsUrl(src.url);
                            if (safeHref) {
                                const a = document.createElement("a");
                                a.href = safeHref;
                                a.target = "_blank";
                                a.rel = "noopener noreferrer";
                                a.textContent = `${src.label || "Official Source"} (${src.type || "official"})`;
                                li.appendChild(a);
                            } else {
                                li.textContent = `${src.label || "Source"}`;
                            }
                            ul.appendChild(li);
                        });
                        container.appendChild(ul);
                    }

                    const histHeading = document.createElement("h3");
                    histHeading.textContent = "Revision History";
                    container.appendChild(histHeading);

                    const hist = Array.isArray(data.history) ? data.history : [];
                    if (!hist.length) {
                        const none = document.createElement("p");
                        none.className = "field-hint";
                        none.textContent = "Initial catalogue record established on base import.";
                        container.appendChild(none);
                    } else {
                        const ul = document.createElement("ul");
                        hist.forEach((entry) => {
                            const li = document.createElement("li");
                            li.textContent = `${entry.reviewed_at || ""} — ${entry.action} (${entry.previous_status || "initial"} → ${entry.new_status || ""}) by ${entry.reviewer_label || "Reviewer"}: ${entry.verification_notes || ""}`;
                            ul.appendChild(li);
                        });
                        container.appendChild(ul);
                    }
                })
                .catch(() => {
                    container.replaceChildren();
                    const err = document.createElement("p");
                    err.className = "notice-banner is-err";
                    err.textContent = "Network error while loading verification history.";
                    container.appendChild(err);
                });
        });
    }

    function showReportModal(sch) {
        openModal(`Report Inaccuracy / Correction — ${sch.name}`, (container) => {
            const formEl = document.createElement("form");
            formEl.className = "form-grid";

            const typeField = document.createElement("div");
            typeField.className = "form-field form-field-full";
            const typeLbl = document.createElement("label");
            typeLbl.setAttribute("for", "reportTypeSelect");
            typeLbl.textContent = "Issue Category";
            const typeSel = document.createElement("select");
            typeSel.id = "reportTypeSelect";
            [
                ["outdated_date", "Outdated Deadline / Application Window"],
                ["incorrect_eligibility", "Incorrect Eligibility Rule / Amount"],
                ["broken_link", "Broken Official URL"],
                ["wrong_amount", "Wrong Award Amount / Currency"],
                ["duplicate", "Duplicate Scheme Listing"],
                ["other", "Other Correction"]
            ].forEach(([val, txt]) => {
                const opt = document.createElement("option");
                opt.value = val;
                opt.textContent = txt;
                typeSel.appendChild(opt);
            });
            typeField.append(typeLbl, typeSel);

            const urlField = document.createElement("div");
            urlField.className = "form-field form-field-full";
            const urlLbl = document.createElement("label");
            urlLbl.setAttribute("for", "reportSuggestedUrl");
            urlLbl.textContent = "Official Reference URL (Optional, https:// only)";
            const urlInp = document.createElement("input");
            urlInp.id = "reportSuggestedUrl";
            urlInp.type = "url";
            urlInp.placeholder = "https://official-provider.example.org/notice";
            urlField.append(urlLbl, urlInp);

            const detField = document.createElement("div");
            detField.className = "form-field form-field-full";
            const detLbl = document.createElement("label");
            detLbl.setAttribute("for", "reportDetailsInput");
            detLbl.textContent = "Details (10 to 1,000 characters)";
            const detTxt = document.createElement("textarea");
            detTxt.id = "reportDetailsInput";
            detTxt.minLength = 10;
            detTxt.maxLength = 1000;
            detTxt.required = true;
            detTxt.placeholder = "Describe what changed or looks inaccurate on the official page...";
            detField.append(detLbl, detTxt);

            const statusP = document.createElement("p");
            statusP.className = "field-hint form-field-full";

            const submitBtn = document.createElement("button");
            submitBtn.type = "submit";
            submitBtn.className = "primary-btn";
            submitBtn.textContent = "Submit Correction Report";

            formEl.append(typeField, urlField, detField, submitBtn, statusP);
            formEl.addEventListener("submit", async (e) => {
                e.preventDefault();
                submitBtn.disabled = true;
                statusP.textContent = "Submitting report...";
                try {
                    const resp = await window.ScholarGoApi.request(`/scholarships/${sch.id}/report`, {
                        method: "POST",
                        body: {
                            report_type: typeSel.value,
                            details: detTxt.value.trim(),
                            source_url_suggested: urlInp.value.trim()
                        }
                    });
                    const data = await resp.json().catch(() => ({}));
                    statusP.textContent = data.message || (resp.ok ? "Report submitted for review." : "Submission failed.");
                    if (resp.ok) {
                        formEl.reset();
                    }
                } catch {
                    statusP.textContent = "Network error while submitting report.";
                } finally {
                    submitBtn.disabled = false;
                }
            });
            container.appendChild(formEl);
        });
    }

    function openScholarshipDetailDrawer(sch) {
        if (!detailDrawer) return;
        detailBadges.replaceChildren();
        detailBody.replaceChildren();
        detailFooter.replaceChildren();

        const matchBadge = document.createElement("span");
        matchBadge.className = `badge badge-${sch.match_status || "check_manually"}`;
        matchBadge.textContent = sch.status_label || sch.match_status || "Check eligibility";

        const statusBadge = document.createElement("span");
        statusBadge.className = `badge badge-${sch.application_status || "upcoming"}`;
        statusBadge.textContent = window.ScholarGoApi?.formatAvailabilityText
            ? window.ScholarGoApi.formatAvailabilityText(sch)
            : "Annual Cycle";

        const curTag = document.createElement("span");
        curTag.className = "currency-tag";
        const fundLabel = sch.funding_type ? ` • ${sch.funding_type.replace(/_/g, " ")}` : "";
        curTag.textContent = `${sch.award_currency || "INR"}${fundLabel}`;

        detailBadges.append(matchBadge, statusBadge, curTag);
        detailTitle.textContent = sch.name;
        detailSubtitle.textContent = `${sch.provider} • ${sch.provider_country || "IN"} (${sch.provider_category_label || sch.provider_type || "Verified Provider"})`;

        const overviewGroup = document.createElement("section");
        overviewGroup.className = "drawer-group";
        const ovTitle = document.createElement("h3");
        ovTitle.className = "drawer-group-title";
        ovTitle.textContent = "Award, Cycle & Scope";

        const kvGrid = document.createElement("div");
        kvGrid.className = "detail-kv-grid";
        const dlText = window.ScholarGoApi?.formatDeadlineBadge
            ? window.ScholarGoApi.formatDeadlineBadge(sch)
            : (sch.application_deadline || "Annual Cycle");
        const citTxt = sch.citizenship_scope === "all"
            ? "Global citizenships"
            : ((sch.eligible_citizenships || []).length ? sch.eligible_citizenships.join(", ") : "Partner countries (verify portal)");
        const destTxt = sch.destination_scope === "all"
            ? "Any destination"
            : ((sch.study_destinations || []).join(", ") || sch.provider_country || "IN");
        const checkLbl = window.ScholarGoApi?.formatCheckDateLabel
            ? window.ScholarGoApi.formatCheckDateLabel(sch.last_verified)
            : (/^\d{4}-\d{2}-\d{2}$/.test(String(sch.last_verified || "").trim())
                ? `Information last checked: ${String(sch.last_verified).trim()}`
                : "Information check date not recorded");

        [
            ["Award Value", sch.amount || "See official guidelines"],
            ["Cycle & Deadline", `${dlText} (${sch.deadline_timezone || "Asia/Kolkata"})`],
            ["Eligible Citizenships", citTxt],
            ["Study Destinations", destTxt],
            ["Education Levels", Array.isArray(sch.education_levels) ? sch.education_levels.join(", ") : "See guidelines"],
            ["Last Checked", checkLbl]
        ].forEach(([k, v]) => {
            const box = document.createElement("div");
            box.className = "detail-kv-item";
            const kEl = document.createElement("span");
            kEl.className = "detail-kv-label";
            kEl.textContent = k;
            const vEl = document.createElement("strong");
            vEl.className = "detail-kv-value";
            vEl.textContent = v;
            if (k === "Cycle & Deadline") {
                const icsBtn = window.ScholarGoApi?.createCalendarExportButton?.(sch, { inline: true });
                if (icsBtn) {
                    const dlRow = document.createElement("div");
                    dlRow.className = "deadline-date-row";
                    dlRow.append(vEl, icsBtn);
                    box.append(kEl, dlRow);
                } else {
                    box.append(kEl, vEl);
                }
            } else {
                box.append(kEl, vEl);
            }
            kvGrid.appendChild(box);
        });

        const descP = document.createElement("p");
        descP.className = "detail-description";
        descP.textContent = sch.description || sch.match_reason || "";
        overviewGroup.append(ovTitle, kvGrid, descP);
        detailBody.appendChild(overviewGroup);

        const eligGroup = document.createElement("section");
        eligGroup.className = "drawer-group";
        const elTitle = document.createElement("h3");
        elTitle.className = "drawer-group-title";
        elTitle.textContent = "Eligibility Breakdown";
        eligGroup.appendChild(elTitle);

        const reasonP = document.createElement("p");
        reasonP.className = "detail-description";
        reasonP.textContent = sch.match_reason || sch.eligibility_rules || "";
        eligGroup.appendChild(reasonP);

        [
            ["Satisfied Criteria", sch.criteria_satisfied],
            ["Not Met", sch.criteria_failed],
            ["Still Needed to Confirm", sch.missing_information],
            ["Manual Verification Notes", sch.manual_verification]
        ].forEach(([heading, items]) => {
            if (!Array.isArray(items) || !items.length) return;
            const sub = document.createElement("div");
            sub.className = "detail-sublist";
            const h4 = document.createElement("h4");
            h4.textContent = heading;
            const ul = document.createElement("ul");
            items.forEach((line) => {
                const li = document.createElement("li");
                li.textContent = line;
                ul.appendChild(li);
            });
            sub.append(h4, ul);
            eligGroup.appendChild(sub);
        });
        detailBody.appendChild(eligGroup);

        const benefitBits = [
            ["Tuition Coverage", sch.tuition_coverage],
            ["Living Allowance", sch.living_allowance],
            ["Travel Allowance", sch.travel_allowance],
            ["Additional Benefits", sch.other_benefits]
        ].filter(([, val]) => Boolean(val));
        if (benefitBits.length) {
            const benGroup = document.createElement("section");
            benGroup.className = "drawer-group";
            const bTitle = document.createElement("h3");
            bTitle.className = "drawer-group-title";
            bTitle.textContent = "Funding & Allowances";
            const ul = document.createElement("ul");
            ul.className = "detail-benefits-list";
            benefitBits.forEach(([k, v]) => {
                const li = document.createElement("li");
                const strong = document.createElement("strong");
                strong.textContent = `${k}: `;
                li.append(strong, document.createTextNode(v));
                ul.appendChild(li);
            });
            benGroup.append(bTitle, ul);
            detailBody.appendChild(benGroup);
        }

        const toolsGroup = document.createElement("section");
        toolsGroup.className = "drawer-group";
        const tTitle = document.createElement("h3");
        tTitle.className = "drawer-group-title";
        tTitle.textContent = "Deep Inspection Tools";
        const toolBtns = document.createElement("div");
        toolBtns.className = "detail-tools-grid";

        const explainBtn = document.createElement("button");
        explainBtn.type = "button";
        explainBtn.className = "secondary-btn btn-sm";
        explainBtn.textContent = "AI Grounded Explain";
        explainBtn.addEventListener("click", () => showExplainModal(sch));

        const docsBtn = document.createElement("button");
        docsBtn.type = "button";
        docsBtn.className = "secondary-btn btn-sm";
        docsBtn.textContent = "Docs Checklist";
        docsBtn.addEventListener("click", () => showDocumentsModal(sch));

        const histBtn = document.createElement("button");
        histBtn.type = "button";
        histBtn.className = "btn-subtle btn-sm";
        histBtn.textContent = "Official Sources";
        histBtn.addEventListener("click", () => showVerificationHistoryModal(sch));

        const reportBtn = document.createElement("button");
        reportBtn.type = "button";
        reportBtn.className = "btn-subtle btn-sm";
        reportBtn.textContent = "Report Issue";
        reportBtn.addEventListener("click", () => showReportModal(sch));

        toolBtns.append(explainBtn, docsBtn, histBtn, reportBtn);
        toolsGroup.append(tTitle, toolBtns);
        detailBody.appendChild(toolsGroup);

        const waDrawerBtn = window.ScholarGoApi?.createWhatsAppShareButton?.(sch, { compact: false });
        if (waDrawerBtn) {
            detailFooter.appendChild(waDrawerBtn);
        }

        const portalHref = window.ScholarGoApi.safeHttpsUrl(sch.official_application_url);
        if (portalHref) {
            const portalLink = document.createElement("a");
            portalLink.href = portalHref;
            portalLink.target = "_blank";
            portalLink.rel = "noopener noreferrer";
            portalLink.className = "primary-btn";
            portalLink.textContent = sch.is_open_actionable ? "Apply on Official Portal ↗" : "Visit Official Portal ↗";
            detailFooter.appendChild(portalLink);
        }

        openDetailDrawer();
    }

    function renderScholarships(scholarships) {
        resultsEl.replaceChildren();
        if (!scholarships.length) {
            const p = document.createElement("p");
            p.className = "notice-banner is-warn";
            p.textContent = "No scholarships match those catalogue filters right now. Try removing a filter chip above.";
            resultsEl.appendChild(p);
            return;
        }

        const comparedIds = new Set(window.ScholarGoApi.getCompareIds());

        scholarships.forEach((sch) => {
            const card = document.createElement("article");
            card.className = "scholarship-card discover-card";

            const topRow = document.createElement("div");
            topRow.className = "discover-card-top";

            const metaChips = document.createElement("div");
            metaChips.className = "badge-row";

            const countryChip = document.createElement("span");
            countryChip.className = "country-chip";
            const regionLabel = sch.provider_region ? `${sch.provider_region} • ` : "";
            countryChip.textContent = `${regionLabel}${sch.provider_country || "IN"}`;
            metaChips.appendChild(countryChip);

            const curTag = document.createElement("span");
            curTag.className = "currency-tag";
            const fundLabel = sch.funding_type ? ` • ${sch.funding_type.replace(/_/g, " ")}` : "";
            curTag.textContent = `${sch.award_currency || "INR"}${fundLabel}`;
            metaChips.appendChild(curTag);

            const statusBadge = document.createElement("span");
            const availVariant = sch.availability_category === "not_eligible"
                ? "not_eligible"
                : (sch.availability_category === "open_now"
                    ? "open"
                    : (sch.application_status || "upcoming"));
            statusBadge.className = `badge badge-${availVariant}`;
            statusBadge.textContent = window.ScholarGoApi?.formatAvailabilityText
                ? window.ScholarGoApi.formatAvailabilityText(sch)
                : (sch.availability_label || "Annual Cycle");
            metaChips.appendChild(statusBadge);

            const fit = computeFitSignal(sch);
            const fitPill = document.createElement("span");
            fitPill.className = `fit-ring-pill ${fit.tone}`;
            fitPill.title = sch.status_label || sch.match_status || "Eligibility signal";
            fitPill.textContent = fit.label;

            topRow.append(metaChips, fitPill);

            const headBlock = document.createElement("div");
            headBlock.className = "discover-card-head";

            const h3 = document.createElement("h3");
            const titleBtn = document.createElement("button");
            titleBtn.type = "button";
            titleBtn.className = "card-title-trigger";
            titleBtn.textContent = sch.name;
            titleBtn.addEventListener("click", () => openScholarshipDetailDrawer(sch));
            h3.appendChild(titleBtn);

            const providerP = document.createElement("div");
            providerP.className = "scholarship-meta discover-provider-line";
            providerP.textContent = `${sch.provider} • ${sch.amount}`;

            headBlock.append(h3, providerP);

            const signalStrip = document.createElement("div");
            signalStrip.className = "discover-signal-strip";

            const destTxt = sch.destination_scope === "all"
                ? "Any destination"
                : `Study in ${(sch.study_destinations || []).join(", ") || sch.provider_country || "IN"}`;
            const destSpan = document.createElement("span");
            destSpan.className = "signal-item";
            destSpan.textContent = destTxt;

            const dlSpan = document.createElement("span");
            dlSpan.className = "signal-item signal-deadline";
            dlSpan.textContent = window.ScholarGoApi?.formatDeadlineBadge
                ? window.ScholarGoApi.formatDeadlineBadge(sch)
                : (sch.application_deadline ? `Deadline ${sch.application_deadline}` : "Annual Cycle");

            const cardIcsBtn = window.ScholarGoApi?.createCalendarExportButton?.(sch, { inline: true });
            if (cardIcsBtn) {
                const dlRow = document.createElement("span");
                dlRow.className = "deadline-date-row";
                dlRow.append(dlSpan, cardIcsBtn);
                signalStrip.append(destSpan, dlRow);
            } else {
                signalStrip.append(destSpan, dlSpan);
            }

            const reasonP = document.createElement("p");
            reasonP.className = "discover-reason-clamp";
            reasonP.textContent = sch.match_reason || sch.description || "";

            const xrayStrip = window.ScholarGoApi?.buildEligibilityXrayStrip
                ? window.ScholarGoApi.buildEligibilityXrayStrip(sch)
                : null;

            const msgLine = document.createElement("div");
            msgLine.className = "field-hint";

            const actions = document.createElement("div");
            actions.className = "card-actions";

            const saveBtn = document.createElement("button");
            saveBtn.type = "button";
            saveBtn.className = "secondary-btn btn-sm";
            saveBtn.textContent = "Save";
            saveBtn.addEventListener("click", async () => {
                if (!window.ScholarGoAuth?.getUser()) {
                    msgLine.replaceChildren(
                        Object.assign(document.createElement("a"), { href: "login.html?next=%2Fpages%2Fdiscover.html", textContent: "Sign in" }),
                        document.createTextNode(" or "),
                        Object.assign(document.createElement("a"), { href: "signup.html?next=%2Fpages%2Fdiscover.html", textContent: "sign up" }),
                        document.createTextNode(" to save scholarships.")
                    );
                    return;
                }
                const resp = await window.ScholarGoApi.request("/saved-scholarships", {
                    method: "POST",
                    body: { scholarship_id: sch.id }
                });
                const d = await resp.json().catch(() => ({}));
                if (resp.ok) saveBtn.textContent = "Saved ✓";
                msgLine.textContent = d.message || (resp.ok ? "Saved to your list." : "Unable to save.");
            });

            const trackBtn = document.createElement("button");
            trackBtn.type = "button";
            trackBtn.className = "secondary-btn btn-sm";
            trackBtn.textContent = "Track";
            trackBtn.addEventListener("click", async () => {
                if (!window.ScholarGoAuth?.getUser()) {
                    msgLine.replaceChildren(
                        Object.assign(document.createElement("a"), { href: "login.html?next=%2Fpages%2Fdiscover.html", textContent: "Sign in" }),
                        document.createTextNode(" or "),
                        Object.assign(document.createElement("a"), { href: "signup.html?next=%2Fpages%2Fdiscover.html", textContent: "sign up" }),
                        document.createTextNode(" to track applications.")
                    );
                    return;
                }
                const resp = await window.ScholarGoApi.request("/application-tracker", {
                    method: "POST",
                    body: { scholarship_id: sch.id }
                });
                const d = await resp.json().catch(() => ({}));
                if (resp.ok) trackBtn.textContent = "Tracked ✓";
                msgLine.textContent = d.message || (resp.ok ? "Added to tracker." : "Unable to track.");
            });

            const cmpBtn = document.createElement("button");
            cmpBtn.type = "button";
            cmpBtn.dataset.compareId = String(sch.id);
            const inCompare = comparedIds.has(Number(sch.id));
            cmpBtn.className = inCompare ? "primary-btn btn-sm" : "btn-subtle btn-sm";
            cmpBtn.textContent = inCompare ? "In Compare ✓" : "Compare";
            cmpBtn.addEventListener("click", () => {
                const res = window.ScholarGoApi.toggleCompareId(sch.id);
                if (res.limitReached) {
                    msgLine.textContent = "Comparison supports up to 4 scholarships. Remove one from Compare first.";
                    return;
                }
                cmpBtn.className = res.added ? "primary-btn btn-sm" : "btn-subtle btn-sm";
                cmpBtn.textContent = res.added ? "In Compare ✓" : "Compare";
                refreshCompareTray();
            });

            const inspectBtn = document.createElement("button");
            inspectBtn.type = "button";
            inspectBtn.className = "btn-subtle btn-sm inspect-details-btn";
            inspectBtn.textContent = "Details & Docs →";
            inspectBtn.addEventListener("click", () => openScholarshipDetailDrawer(sch));

            actions.append(saveBtn, trackBtn, cmpBtn, inspectBtn);

            const waCardBtn = window.ScholarGoApi?.createWhatsAppShareButton?.(sch);
            if (waCardBtn) {
                actions.appendChild(waCardBtn);
            }

            const portalHref = window.ScholarGoApi.safeHttpsUrl(sch.official_application_url);
            if (portalHref) {
                const portalLink = document.createElement("a");
                portalLink.href = portalHref;
                portalLink.target = "_blank";
                portalLink.rel = "noopener noreferrer";
                portalLink.className = sch.is_open_actionable ? "primary-btn btn-sm" : "btn-subtle btn-sm";
                portalLink.textContent = sch.is_open_actionable ? "Apply ↗" : "Portal ↗";
                actions.appendChild(portalLink);
            }

            if (xrayStrip) {
                card.append(topRow, headBlock, signalStrip, reasonP, xrayStrip, msgLine, actions);
            } else {
                card.append(topRow, headBlock, signalStrip, reasonP, msgLine, actions);
            }
            resultsEl.appendChild(card);
        });
    }

    async function runSearch() {
        renderActiveFilterChips();
        if (searchBtn) searchBtn.disabled = true;
        summaryBanner.className = "notice-banner is-info discover-summary-pill";
        summaryBanner.textContent = "Searching verified scholarship catalogue...";

        const loader = window.ScholarGoMotion?.createContextualLoader
            ? window.ScholarGoMotion.createContextualLoader({
                container: resultsEl?.parentElement,
                insertBefore: resultsEl,
                context: "discover",
                compact: true
            })
            : null;

        try {
            const qs = buildQueryString();
            const url = qs ? `/scholarships?${qs}` : "/scholarships";
            const resp = await window.ScholarGoApi.request(url);
            const data = await resp.json().catch(() => ({}));
                       if (!resp.ok) {
                summaryBanner.className = "notice-banner is-err discover-summary-pill";
                summaryBanner.textContent =
                    data.message ||
                    (resp.status === 400
                        ? "Search parameters were rejected."
                        : `Scholarship API unavailable (HTTP ${resp.status}). Please try again shortly.`);
                resultsEl.replaceChildren();
                return;
            }
            }
            summaryBanner.className = data.has_actionable_matches
                ? "notice-banner is-ok discover-summary-pill"
                : "notice-banner is-info discover-summary-pill";
            summaryBanner.textContent = data.result_summary || `Found ${data.count || 0} scholarships.`;
            renderScholarships(Array.isArray(data.scholarships) ? data.scholarships : []);
            if (paginationBar && paginationInfo) {
                const totalPages = Number(data.total_pages || 1);
                const pageNum = Number(data.page || 1);
                const totalMatched = Number(data.total_matched ?? data.count ?? 0);
                paginationBar.hidden = totalMatched === 0;
                paginationInfo.textContent = `Page ${pageNum} of ${totalPages} (${totalMatched} matching record${totalMatched === 1 ? "" : "s"})`;
                if (prevPageBtn) prevPageBtn.disabled = pageNum <= 1;
                if (nextPageBtn) nextPageBtn.disabled = pageNum >= totalPages;
            }
        } catch {
            summaryBanner.className = "notice-banner is-err discover-summary-pill";
            summaryBanner.textContent = "Unable to connect to ScholarGo API while loading scholarships.";
            resultsEl.replaceChildren();
        } finally {
            loader?.stop();
            if (searchBtn) searchBtn.disabled = false;
        }
    }

    async function loadDiscoveryPortals() {
        if (!portalsEl) return;
        try {
            const resp = await window.ScholarGoApi.request("/discovery-portals");
            const data = await resp.json().catch(() => ({}));
            const portals = Array.isArray(data.portals) ? data.portals : [];
            portalsEl.replaceChildren();
            portals.forEach((p) => {
                const card = document.createElement("article");
                card.className = "feature-card";
                const h3 = document.createElement("h3");
                h3.textContent = p.name;
                const desc = document.createElement("p");
                desc.textContent = p.description || "";
                const note = document.createElement("p");
                note.className = "field-hint";
                const portalCheckLbl = window.ScholarGoApi?.formatCheckDateLabel
                    ? window.ScholarGoApi.formatCheckDateLabel(p.last_verified)
                    : (/^\d{4}-\d{2}-\d{2}$/.test(String(p.last_verified || "").trim())
                        ? `Information last checked: ${String(p.last_verified).trim()}`
                        : "Information check date not recorded");
                note.textContent = `${portalCheckLbl} — ${p.note || ""}`;
                card.append(h3, desc, note);

                const safeUrl = window.ScholarGoApi.safeHttpsUrl(p.official_url);
                if (safeUrl) {
                    const link = document.createElement("a");
                    link.href = safeUrl;
                    link.target = "_blank";
                    link.rel = "noopener noreferrer";
                    link.textContent = "Visit Official Directory ↗";
                    card.appendChild(link);
                }
                portalsEl.appendChild(card);
            });
        } catch {
            // Non-blocking
        }
    }

    function setViewMode(mode) {
        activeViewMode = mode === "list" ? "list" : "grid";
        resultsEl?.classList.toggle("is-list-view", activeViewMode === "list");
        if (viewGridBtn) {
            viewGridBtn.classList.toggle("is-active", activeViewMode === "grid");
            viewGridBtn.setAttribute("aria-pressed", String(activeViewMode === "grid"));
        }
        if (viewListBtn) {
            viewListBtn.classList.toggle("is-active", activeViewMode === "list");
            viewListBtn.setAttribute("aria-pressed", String(activeViewMode === "list"));
        }
    }

    viewGridBtn?.addEventListener("click", () => setViewMode("grid"));
    viewListBtn?.addEventListener("click", () => setViewMode("list"));

    ["level", "destination_country", "funding_type_filter", "sort_select"].forEach((id) => {
        document.getElementById(id)?.addEventListener("change", () => {
            currentPage = 1;
            runSearch();
        });
    });

    form?.addEventListener("submit", (e) => {
        e.preventDefault();
        currentPage = 1;
        runSearch();
    });

    function handleResetAll() {
        form?.reset();
        activeDestinationScope = "";
        currentPage = 1;
        forceShowIndiaCriteria = false;
        updateIndiaCriteriaVisibility();
        runSearch();
    }

    resetBtn?.addEventListener("click", handleResetAll);
    drawerResetBtn?.addEventListener("click", handleResetAll);

    prevPageBtn?.addEventListener("click", () => {
        if (currentPage > 1) {
            currentPage -= 1;
            runSearch();
        }
    });

    nextPageBtn?.addEventListener("click", () => {
        currentPage += 1;
        runSearch();
    });

    document.addEventListener("scholargo:auth-changed", (event) => {
        if (!initialAuthResolved) return;
        checkSavedProfilePrefill(event.detail?.user || null);
    });

    async function initDiscoverPage() {
        await loadCountriesAndCurrencies();
        applyUrlQueryParams();
        updateIndiaCriteriaVisibility();
        if (window.ScholarGoAuth?.ready) {
            window.ScholarGoAuth.ready().then((state) => {
                initialAuthResolved = true;
                checkSavedProfilePrefill(state?.user || null);
            }).catch(() => {
                initialAuthResolved = true;
                checkSavedProfilePrefill(null);
            });
        } else {
            initialAuthResolved = true;
            checkSavedProfilePrefill(null);
        }
        loadDiscoveryPortals();
        refreshCompareTray();
        runSearch();
    }

    initDiscoverPage();
});
