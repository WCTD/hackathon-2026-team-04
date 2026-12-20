// ==========================================
// SCHOLARGO — AGGREGATE PUBLIC IMPACT & INTERACTIVE SVG ANALYTICS
// ==========================================

document.addEventListener("DOMContentLoaded", () => {
    const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    const COUNTRY_NAMES = {
        IN: "India", GB: "United Kingdom", US: "United States", CA: "Canada",
        DE: "Germany", BE: "Belgium", NL: "Netherlands", JP: "Japan",
        KR: "South Korea", CN: "China", AU: "Australia", SE: "Sweden",
        CH: "Switzerland", IT: "Italy", FI: "Finland", FR: "France",
        NZ: "New Zealand", SG: "Singapore", IE: "Ireland", AT: "Austria",
        ZA: "South Africa", DK: "Denmark", PL: "Poland", MX: "Mexico",
        BR: "Brazil", ID: "Indonesia", TH: "Thailand", HK: "Hong Kong",
        TW: "Taiwan", MY: "Malaysia", SA: "Saudi Arabia", AE: "UAE"
    };

    let cachedImpact = null;
    let cachedCatalogue = [];
    let cachedDeadlines = [];
    let activeScope = "all";

    function renderKeyValueList(container, obj) {
        if (!container) return;
        container.replaceChildren();
        const entries = Object.entries(obj || {});
        if (!entries.length) {
            const p = document.createElement("p");
            p.className = "field-hint";
            p.textContent = "No records recorded yet.";
            container.appendChild(p);
            return;
        }
        const ul = document.createElement("ul");
        ul.className = "impact-kv-list";
        entries.forEach(([k, v]) => {
            const li = document.createElement("li");
            const strong = document.createElement("strong");
            const displayKey = k === "date_unverified"
                ? "Date Unverified (Confirm on Portal)"
                : (k === "officially_verified"
                    ? "Officially Verified"
                    : (k === "partially_verified" ? "Partially Verified" : k));
            strong.textContent = `${displayKey}: `;
            li.append(strong, document.createTextNode(String(v)));
            ul.appendChild(li);
        });
        container.appendChild(ul);
    }

    function isDomesticScheme(sch) {
        const cc = String(sch.provider_country || "IN").toUpperCase();
        const cits = Array.isArray(sch.eligible_citizenships) ? sch.eligible_citizenships : [];
        return cc === "IN" && sch.citizenship_scope !== "all" && (cits.length === 0 || (cits.length === 1 && cits[0] === "IN"));
    }

    function filterCatalogueByScope(list, scope) {
        if (scope === "domestic") return list.filter((s) => isDomesticScheme(s));
        if (scope === "international") return list.filter((s) => !isDomesticScheme(s));
        return list;
    }

    function aggregateCountries(list) {
        const counts = {};
        let domesticCnt = 0;
        let intlCnt = 0;
        list.forEach((s) => {
            const cc = String(s.provider_country || "IN").toUpperCase();
            counts[cc] = (counts[cc] || 0) + 1;
            if (isDomesticScheme(s)) domesticCnt += 1;
            else intlCnt += 1;
        });
        const sorted = Object.entries(counts)
            .sort((a, b) => b[1] - a[1])
            .slice(0, 9)
            .map(([cc, val]) => ({
                label: COUNTRY_NAMES[cc] ? `${COUNTRY_NAMES[cc]} (${cc})` : cc,
                value: val,
                note: cc === "IN" ? `${domesticCnt} domestic / ${Math.max(0, val - domesticCnt)} inbound` : "international host"
            }));
        return { sorted, domesticCnt, intlCnt };
    }

    function aggregateEducationLevels(list) {
        let school = 0;
        let ug = 0;
        let pg = 0;
        let phd = 0;
        let diploma = 0;
        list.forEach((s) => {
            const levels = Array.isArray(s.education_levels) ? s.education_levels.map((x) => String(x).toLowerCase()) : [];
            const txt = `${s.name || ""} ${s.description || ""} ${s.eligible_courses || ""}`.toLowerCase();
            if (levels.includes("school")) school += 1;
            if (levels.includes("undergraduate")) ug += 1;
            if (levels.includes("postgraduate")) pg += 1;
            if (levels.includes("diploma")) diploma += 1;
            if (txt.includes("phd") || txt.includes("doctoral") || txt.includes("doctorate") || txt.includes("research fellowship")) {
                phd += 1;
            }
        });
        return [
            { label: "Postgraduate (Master's)", value: pg, color: "#5265D9" },
            { label: "Undergraduate (Bachelor's)", value: ug, color: "#252B68" },
            { label: "PhD / Doctoral Research", value: phd, color: "#A5A9FF" },
            { label: "Vocational / Diploma", value: diploma, color: "#7E8DF2" },
            { label: "High School (Class 1–12)", value: school, color: "#F1F2FA" }
        ].filter((x) => x.value > 0);
    }

    function aggregateFundingCoverage(list) {
        let fullRide = 0;
        let tuitionWaiver = 0;
        let stipend = 0;
        let needBasedPartial = 0;

        list.forEach((s) => {
            const ft = String(s.funding_type || "").toLowerCase();
            const hasNeed = Boolean(s.max_family_income) || /income|need-based|financial aid/i.test(`${s.income_limit_text || ""} ${s.name || ""}`);
            if (ft === "fully_funded") {
                fullRide += 1;
            } else if (ft === "tuition_only") {
                tuitionWaiver += 1;
            } else if (ft === "stipend_only") {
                stipend += 1;
            } else if (hasNeed || ft === "partially_funded" || ft === "grant" || ft === "varies") {
                needBasedPartial += 1;
            }
        });

        return [
            { label: "Full-Ride (Tuition + Living)", value: fullRide, color: "#5265D9" },
            { label: "Tuition Waiver / Fee Relief", value: tuitionWaiver, color: "#252B68" },
            { label: "Stipend / Living Allowance", value: stipend, color: "#A5A9FF" },
            { label: "Partial / Need-Based Grant", value: needBasedPartial, color: "#7E8DF2" }
        ].filter((x) => x.value > 0);
    }

    function aggregateMonthlyDeadlines(list) {
        const counts = new Array(12).fill(0);
        list.forEach((s) => {
            const raw = String(s.application_deadline || "").trim();
            const m = raw.match(/^(\d{4})-(\d{2})-(\d{2})$/);
            if (m && m[1] === "2027") {
                const idx = Number(m[2]) - 1;
                if (idx >= 0 && idx < 12) counts[idx] += 1;
            }
        });
        return MONTHS.map((label, idx) => ({
            label,
            value: counts[idx],
            note: idx <= 2 ? "Winter / Spring intake" : idx <= 5 ? "Mid-year cycle" : idx <= 9 ? "Peak autumn cycle" : "Year-end cycle"
        }));
    }

    function aggregateAcademicFields(list) {
        const buckets = {
            "All / Interdisciplinary": 0,
            "STEM & Engineering": 0,
            "Humanities & Policy": 0,
            "Business & Economics": 0,
            "Medicine & Health": 0,
            "Arts & Design": 0,
            "Social Impact & Law": 0
        };
        list.forEach((s) => {
            const text = `${s.eligible_courses || ""} ${s.description || ""} ${s.name || ""}`.toLowerCase();
            if (/all\s+(regular|eligible|degree|fields|disciplines|subjects|courses|streams)|any\s+field|interdisciplinary/i.test(text)) {
                buckets["All / Interdisciplinary"] += 1;
            }
            if (/engineering|stem|science|computer|ai|technology|math|data|technical|ict|robotics/i.test(text)) {
                buckets["STEM & Engineering"] += 1;
            }
            if (/humanities|arts|literature|history|education|public policy|development|governance|social/i.test(text)) {
                buckets["Humanities & Policy"] += 1;
            }
            if (/business|management|economics|finance|mba|commerce|leadership/i.test(text)) {
                buckets["Business & Economics"] += 1;
            }
            if (/medicine|medical|health|biology|nursing|life science|pharmacy/i.test(text)) {
                buckets["Medicine & Health"] += 1;
            }
            if (/art|design|architecture|music|creative/i.test(text)) {
                buckets["Arts & Design"] += 1;
            }
            if (/law|peace|climate|sustainability|human rights|journalism/i.test(text)) {
                buckets["Social Impact & Law"] += 1;
            }
        });
        return Object.entries(buckets)
            .map(([label, value]) => ({ label, value }))
            .sort((a, b) => b.value - a.value);
    }

    function buildSdgBenchmarks(list, metrics) {
        const total = Math.max(1, list.length);
        const fullOrTuition = list.filter((s) => ["fully_funded", "tuition_only"].includes(String(s.funding_type || "").toLowerCase())).length;
        const needOrEquity = list.filter((s) => Boolean(s.max_family_income) || /need|income|disability|women|girl|sc|st|obc|developing|refugee/i.test(`${s.eligibility_rules || ""} ${s.description || ""} ${s.name || ""}`)).length;
        const crossBorderPct = Math.round(((metrics?.confirmed_cross_border_scholarships || 0) / Math.max(1, metrics?.catalogue_scholarships_active || total)) * 100);
        const sourceBackedPct = Math.round(((metrics?.catalogue_scholarships_with_source_refs || total) / Math.max(1, metrics?.catalogue_scholarships_active || total)) * 100);

        return [
            {
                label: "Full / Tuition Aid",
                sublabel: "SDG 4.3 Access",
                baseline: 31,
                scholargo: Math.round((fullOrTuition / total) * 100),
                note: "UNESCO 2026 global tuition-free policy benchmark vs. ScholarGO full/tuition awards"
            },
            {
                label: "Equity & Need",
                sublabel: "SDG 10 Inclusion",
                baseline: 26,
                scholargo: Math.round((needOrEquity / total) * 100),
                note: "Target equity-focused financial aid availability vs. ScholarGO need/inclusion rules"
            },
            {
                label: "Cross-Border",
                sublabel: "SDG 4.b Mobility",
                baseline: 19,
                scholargo: crossBorderPct,
                note: "Global outbound mobility support ratio vs. confirmed cross-border catalogue share"
            },
            {
                label: "Open Source Data",
                sublabel: "Zero Paywall",
                baseline: 42,
                scholargo: sourceBackedPct,
                note: "Structured HTTPS official source citations accessible free of charge"
            }
        ];
    }

    function buildFunnelStages(metrics) {
        const active = Number(metrics?.catalogue_scholarships_active || cachedCatalogue.length || 0);
        const saved = Number(metrics?.saved_opportunities_total || 0);
        const checklistDone = Number(metrics?.checklist_tasks_completed || 0);
        const checklistTotal = Number(metrics?.checklist_tasks_total || 0);
        const tracked = Number(metrics?.tracked_applications_total || 0);
        const reminders = Number(metrics?.active_reminders_total || 0);
        const readinessValue = checklistTotal > 0 ? checklistDone : reminders;

        return [
            { label: "Active Catalogue", value: active, caption: "Searchable official schemes", color: "#5265D9" },
            { label: "Saved Opportunities", value: saved, caption: "Student bookmarks", color: "#252B68" },
            { label: "Document Readiness", value: readinessValue, caption: `${checklistDone}/${checklistTotal} checklist tasks • ${reminders} reminders`, color: "#A5A9FF" },
            { label: "Tracked / Submitted", value: tracked, caption: "Self-reported applications", color: "#10B981" }
        ];
    }

    function renderAllCharts() {
        if (!window.ScholarGoCharts || !cachedImpact) return;
        const scoped = filterCatalogueByScope(cachedCatalogue, activeScope);
        const metrics = cachedImpact.metrics || {};

        const scopeLabel = activeScope === "domestic"
            ? `Domestic India focus (${scoped.length} schemes)`
            : activeScope === "international"
                ? `International & cross-border focus (${scoped.length} schemes)`
                : `Full active catalogue (${scoped.length} active schemes • ${cachedDeadlines.length} deadline entries)`;

        const scopeSummaryEl = document.getElementById("impactScopeSummary");
        if (scopeSummaryEl) scopeSummaryEl.textContent = scopeLabel;

        // Chart 1
        const reach = aggregateCountries(scoped);
        const reachBadge = document.getElementById("chartReachBadge");
        if (reachBadge) reachBadge.textContent = `${reach.domesticCnt} Domestic • ${reach.intlCnt} Intl`;
        window.ScholarGoCharts.renderHorizontalBarChart(document.getElementById("chartReachSvg"), {
            items: reach.sorted,
            ariaLabel: "Top countries by active scholarship count",
            unit: "scholarships"
        });

        // Chart 2
        const edu = aggregateEducationLevels(scoped);
        const eduBadge = document.getElementById("chartEduBadge");
        if (eduBadge) eduBadge.textContent = `${scoped.length} Schemes`;
        window.ScholarGoCharts.renderDonutChart(document.getElementById("chartEducationSvg"), {
            items: edu,
            centerLabel: "Level Tags",
            ariaLabel: "Education level accessibility breakdown"
        });

        // Chart 3
        const funding = aggregateFundingCoverage(scoped);
        window.ScholarGoCharts.renderStackedBarChart(document.getElementById("chartFundingSvg"), {
            segments: funding,
            ariaLabel: "Funding coverage distribution"
        });

        // Chart 4
        const monthly = aggregateMonthlyDeadlines(scoped);
        const dlBadge = document.getElementById("chartDeadlineBadge");
        const totalDl = monthly.reduce((acc, m) => acc + m.value, 0);
        if (dlBadge) dlBadge.textContent = `${totalDl} Deadlines Mapped`;
        window.ScholarGoCharts.renderSmoothAreaChart(document.getElementById("chartDeadlineSvg"), {
            points: monthly,
            ariaLabel: "12-month 2027 scholarship deadline distribution"
        });

        // Chart 5
        const fields = aggregateAcademicFields(scoped);
        window.ScholarGoCharts.renderLollipopChart(document.getElementById("chartFieldsSvg"), {
            items: fields,
            ariaLabel: "Academic field and stream coverage"
        });

        // Chart 6
        const sdgData = buildSdgBenchmarks(scoped, metrics);
        window.ScholarGoCharts.renderGroupedBarChart(document.getElementById("chartSdgSvg"), {
            groups: sdgData,
            seriesLabels: ["UNESCO / Global Baseline", "ScholarGO Coverage"],
            ariaLabel: "SDG 4 and SDG 10 equity benchmark comparison"
        });

        // Chart 7
        const funnel = buildFunnelStages(metrics);
        window.ScholarGoCharts.renderFunnelChart(document.getElementById("chartFunnelSvg"), {
            stages: funnel,
            ariaLabel: "Student journey and readiness funnel"
        });
    }

    async function fetchFullActiveCatalogue() {
        const p1 = await window.ScholarGoApi.request("/scholarships?per_page=100&page=1");
        const d1 = await p1.json().catch(() => ({}));
        const all = Array.isArray(d1.scholarships) ? [...d1.scholarships] : [];
        const totalPages = Number(d1.total_pages || 1);
        if (totalPages > 1) {
            const restPromises = [];
            for (let pg = 2; pg <= totalPages; pg += 1) {
                restPromises.push(
                    window.ScholarGoApi.request(`/scholarships?per_page=100&page=${pg}`)
                        .then((r) => r.json().catch(() => ({})))
                );
            }
            const pages = await Promise.all(restPromises);
            pages.forEach((pd) => {
                if (Array.isArray(pd.scholarships)) all.push(...pd.scholarships);
            });
        }
        return all;
    }

    async function loadImpact() {
        const privacyBanner = document.getElementById("impactPrivacyBanner");
        const loader = window.ScholarGoMotion?.createContextualLoader && privacyBanner?.parentElement
            ? window.ScholarGoMotion.createContextualLoader({
                container: privacyBanner.parentElement,
                insertBefore: privacyBanner.nextSibling,
                context: "impact",
                compact: true
            })
            : null;
        try {
            const [impactResp, catalogueList, deadlinesResp] = await Promise.all([
                window.ScholarGoApi.request("/impact"),
                fetchFullActiveCatalogue().catch(() => []),
                window.ScholarGoApi.request("/deadlines").catch(() => null)
            ]);

            const data = await impactResp.json().catch(() => ({}));
            if (!impactResp.ok || !data.metrics) {
                privacyBanner.className = "notice-banner is-err";
                privacyBanner.textContent = data.message || "Unable to load aggregate impact metrics.";
                return;
            }

            cachedImpact = data;
            cachedCatalogue = Array.isArray(catalogueList) ? catalogueList : [];
            if (deadlinesResp && deadlinesResp.ok) {
                const dlData = await deadlinesResp.json().catch(() => ({}));
                cachedDeadlines = Array.isArray(dlData.items) ? dlData.items : [];
            }

            const m = data.metrics;
            privacyBanner.textContent = `${data.reporting_period || ""} — ${data.privacy_notice || ""}`;
            document.getElementById("impMethodologyNote").textContent = data.methodology_note || "";

            document.getElementById("impActiveSchemes").textContent = String(m.catalogue_scholarships_active ?? 0);
            document.getElementById("impVerifiedSources").textContent = String(m.catalogue_scholarships_with_source_refs ?? 0);
            if (document.getElementById("impRecordedReview")) {
                document.getElementById("impRecordedReview").textContent = String(m.catalogue_scholarships_recorded_review_metadata ?? 0);
            }
            document.getElementById("impVerifiedOpenDates").textContent = String(m.catalogue_scholarships_verified_active_dates ?? 0);
            if (document.getElementById("impCrossBorder")) {
                document.getElementById("impCrossBorder").textContent = String(m.confirmed_cross_border_scholarships ?? 0);
            }
            if (document.getElementById("impManualCountryCheck")) {
                document.getElementById("impManualCountryCheck").textContent = String(m.manual_country_verification_scholarships ?? 0);
            }
            if (document.getElementById("impArchivedSchemes")) {
                document.getElementById("impArchivedSchemes").textContent = String(m.catalogue_scholarships_archived ?? 0);
            }
            document.getElementById("impCountriesCovered").textContent = `${m.countries_covered_count ?? 0} / ${m.countries_supported_total ?? 197}`;
            document.getElementById("impRegisteredAccounts").textContent = String(m.registered_accounts ?? 0);
            document.getElementById("impSavedTotal").textContent = String(m.saved_opportunities_total ?? 0);
            document.getElementById("impTrackedTotal").textContent = String(m.tracked_applications_total ?? 0);
            document.getElementById("impReportsResolved").textContent = `${m.reports_resolved_total ?? 0} / ${m.reports_submitted_total ?? 0}`;

            const curList = Array.isArray(m.currencies_represented) ? m.currencies_represented.join(", ") : "INR";
            document.getElementById("impCurrenciesLine").textContent = `Currencies represented in catalogue: ${curList || "None"}`;

            document.getElementById("impChecklistLine").textContent =
                `Checklist Tasks Completed: ${m.checklist_tasks_completed ?? 0} of ${m.checklist_tasks_total ?? 0} | Active In-App Reminders: ${m.active_reminders_total ?? 0}`;
            document.getElementById("impApprovedReviewsLine").textContent =
                `Published Admin-Approved Reviewer Comments: ${m.approved_reviewer_comments_count ?? 0}`;

            renderKeyValueList(document.getElementById("impRecordStatusList"), data.scholarships_by_record_status);
            renderKeyValueList(document.getElementById("impVerificationLevelList"), data.scholarships_by_verification_level);
            renderKeyValueList(document.getElementById("impRegionList"), data.scholarships_by_region);
            renderKeyValueList(document.getElementById("impProviderTypeList"), data.scholarships_by_provider_type);
            renderKeyValueList(document.getElementById("impTrackerBreakdownList"), data.tracker_status_breakdown);

            const sdgGrid = document.getElementById("impSdgGrid");
            sdgGrid.replaceChildren();
            (data.sdg_alignment || []).forEach((sdg) => {
                const row = document.createElement("article");
                row.className = "editorial-pillar-item";
                const h3 = document.createElement("h3");
                h3.textContent = sdg.goal;
                const p = document.createElement("p");
                p.className = "impact-sdg-copy";
                p.textContent = sdg.intended_contribution;
                row.append(h3, p);
                sdgGrid.appendChild(row);
            });

            renderAllCharts();
            const mapHost = document.getElementById("impactWorldMapMount");
            if (mapHost && window.ScholarGoWorldMap?.mount) {
                window.ScholarGoWorldMap.mount(mapHost, {
                    impactData: cachedImpact,
                    catalogue: cachedCatalogue
                });
            }
            window.ScholarGoMotion?.observeReveals?.();
        } catch {
            privacyBanner.className = "notice-banner is-err";
            privacyBanner.textContent = "Unable to connect to ScholarGo backend API.";
        } finally {
            loader?.stop();
        }
    }

    document.querySelectorAll("[data-impact-scope]").forEach((btn) => {
        btn.addEventListener("click", () => {
            activeScope = btn.getAttribute("data-impact-scope") || "all";
            document.querySelectorAll("[data-impact-scope]").forEach((tab) => {
                const selected = tab === btn;
                tab.classList.toggle("is-active", selected);
                tab.setAttribute("aria-selected", String(selected));
            });
            renderAllCharts();
        });
    });

    loadImpact();
});
