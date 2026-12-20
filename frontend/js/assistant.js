// ==========================================
// SCHOLARGO — GROUNDED AI SCHOLARSHIP ASSISTANT
// ==========================================

document.addEventListener("DOMContentLoaded", () => {
    const ANON_STORAGE_KEY = "scholargo_anon_id";
    const ANON_CONSENT_KEY = "scholargo_guest_memory_consent";
    const form = document.getElementById("assistantForm");
    const inputEl = document.getElementById("userInput");
    const sendBtn = document.getElementById("sendBtn");
    const chatBox = document.getElementById("chatBox");
    const recContainer = document.getElementById("assistantRecommendations");
    const engineBanner = document.getElementById("assistantEngineBanner");
    const geminiDisclosure = document.getElementById("assistantGeminiDisclosure");
    const consentBanner = document.getElementById("assistantConsentBanner");
    const snapshotEl = document.getElementById("profileSnapshotList");
    const consentWrap = document.getElementById("asstConsentWrap");
    const histConsentWrap = document.getElementById("asstHistoryConsentWrap");
    const guestConsentWrap = document.getElementById("asstGuestConsentWrap");
    const profileConsentBox = document.getElementById("asstProfileConsent");
    const histConsentBox = document.getElementById("asstHistoryConsent");
    const guestConsentBox = document.getElementById("asstGuestConsent");
    const quickForm = document.getElementById("quickProfileForm");
    const assistantStudio = document.getElementById("assistantStudio");
    const orbStage = document.getElementById("aiOrbStage");
    const orbStatusEl = document.getElementById("aiOrbStatusText");
    const toggleDrawerBtn = document.getElementById("toggleProfileDrawerBtn");
    const closeDrawerBtn = document.getElementById("closeProfileDrawerBtn");
    const drawerEl = document.getElementById("assistantProfileDrawer");
    const drawerBackdrop = document.getElementById("profileDrawerBackdrop");
    const clearMemoryFeedback = document.getElementById("clearMemoryFeedback");

    const ORB_STATUS_LABELS = Object.freeze({
        idle: "Ready — grounded deterministic scholarship matching",
        input: "Listening — share education level, citizenship, destination & scores",
        processing: "Analyzing profile & verifying deterministic catalogue rules...",
        responding: "Verified response grounded with official sources",
        error: "Unable to complete query — refine input or check connection"
    });

    let currentOrbState = "idle";
    let orbResetTimer = null;
    let suppressFocusOrbTransition = false;
    let lastDrawerTrigger = null;

    function setOrbState(state, statusLabel) {
        const nextState = ORB_STATUS_LABELS[state] ? state : "idle";
        if (orbResetTimer !== null) {
            window.clearTimeout(orbResetTimer);
            orbResetTimer = null;
        }
        currentOrbState = nextState;
        if (orbStage) {
            orbStage.setAttribute("data-orb-state", nextState);
        }
        if (orbStatusEl) {
            orbStatusEl.textContent = statusLabel || ORB_STATUS_LABELS[nextState];
        }
        if (nextState === "responding") {
            orbResetTimer = window.setTimeout(() => {
                orbResetTimer = null;
                if (currentOrbState === "responding") {
                    const hasTyped = Boolean(inputEl && inputEl.value.trim());
                    setOrbState(hasTyped ? "input" : "idle");
                }
            }, 1800);
        }
    }

    function syncStudioHasMessages(forceHasMessages = null) {
        if (!assistantStudio) return;
        const hasMessages = typeof forceHasMessages === "boolean"
            ? forceHasMessages
            : Boolean(chatBox && chatBox.querySelector(".user-message"));
        assistantStudio.classList.toggle("has-messages", hasMessages);
    }

    function openProfileDrawer() {
        if (!drawerEl || !drawerBackdrop) return;
        lastDrawerTrigger = document.activeElement;
        drawerBackdrop.hidden = false;
        drawerEl.hidden = false;
        toggleDrawerBtn?.setAttribute("aria-expanded", "true");
        document.body.classList.add("is-drawer-open");
        window.requestAnimationFrame(() => {
            (closeDrawerBtn || drawerEl).focus();
        });
    }

    function closeProfileDrawer(restoreFocus = true) {
        if (!drawerEl || !drawerBackdrop) return;
        drawerEl.hidden = true;
        drawerBackdrop.hidden = true;
        toggleDrawerBtn?.setAttribute("aria-expanded", "false");
        document.body.classList.remove("is-drawer-open");
        if (restoreFocus && lastDrawerTrigger && typeof lastDrawerTrigger.focus === "function") {
            lastDrawerTrigger.focus();
        }
    }

    toggleDrawerBtn?.addEventListener("click", () => {
        if (!drawerEl) return;
        if (drawerEl.hidden) {
            openProfileDrawer();
        } else {
            closeProfileDrawer();
        }
    });

    closeDrawerBtn?.addEventListener("click", () => closeProfileDrawer());
    drawerBackdrop?.addEventListener("click", () => closeProfileDrawer());

    document.addEventListener("keydown", (event) => {
        if (!drawerEl || drawerEl.hidden) return;
        if (event.key === "Escape") {
            event.preventDefault();
            closeProfileDrawer();
            return;
        }
        if (event.key === "Tab") {
            const focusables = Array.from(
                drawerEl.querySelectorAll('a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), summary, [tabindex]:not([tabindex="-1"])')
            ).filter((el) => el.offsetParent !== null);
            if (!focusables.length) return;
            const first = focusables[0];
            const last = focusables[focusables.length - 1];
            if (event.shiftKey && document.activeElement === first) {
                event.preventDefault();
                last.focus();
            } else if (!event.shiftKey && document.activeElement === last) {
                event.preventDefault();
                first.focus();
            }
        }
    });

    inputEl?.addEventListener("focus", () => {
        if (suppressFocusOrbTransition) return;
        if (currentOrbState === "idle" || currentOrbState === "error") {
            setOrbState("input");
        }
    });

    inputEl?.addEventListener("input", () => {
        if (currentOrbState === "processing") return;
        const hasText = Boolean(inputEl.value.trim());
        if (hasText) {
            if (currentOrbState !== "input") {
                setOrbState("input");
            }
        } else if (document.activeElement === inputEl) {
            if (currentOrbState === "error") {
                setOrbState("input");
            }
        } else {
            setOrbState("idle");
        }
    });

    inputEl?.addEventListener("blur", () => {
        if (currentOrbState === "input" && !inputEl.value.trim()) {
            setOrbState("idle");
        }
    });

    function getAnonymousId() {
        try {
            return localStorage.getItem(ANON_STORAGE_KEY) || "";
        } catch {
            return "";
        }
    }

    function setAnonymousId(id) {
        try {
            if (id) {
                localStorage.setItem(ANON_STORAGE_KEY, id);
            } else {
                localStorage.removeItem(ANON_STORAGE_KEY);
            }
        } catch {
            // Non-blocking
        }
    }

    function getGuestConsentLocal() {
        try {
            return localStorage.getItem(ANON_CONSENT_KEY) === "1";
        } catch {
            return false;
        }
    }

    function setGuestConsentLocal(enabled) {
        try {
            if (enabled) {
                localStorage.setItem(ANON_CONSENT_KEY, "1");
            } else {
                localStorage.removeItem(ANON_CONSENT_KEY);
            }
        } catch {
            // Non-blocking
        }
    }

    function buildVerificationTraceBar(data) {
        if (!data || typeof data !== "object") return null;

        const details = document.createElement("details");
        details.className = "assistant-trace-bar";
        details.open = true;

        const summary = document.createElement("summary");
        summary.className = "assistant-trace-summary";

        const badge = document.createElement("span");
        badge.className = "assistant-trace-pill";
        badge.textContent = "3-Step Grounded Trace";

        const modeLabel = document.createElement("span");
        modeLabel.className = "assistant-trace-mode";
        modeLabel.textContent = data.assistant_mode === "gemini"
            ? "Gemini extraction + deterministic rules"
            : "Local parser + deterministic rules";

        summary.append(badge, modeLabel);
        details.appendChild(summary);

        const pd = data.profile_detected || {};
        const scaleTags = [];
        if (pd.gpa_provided) scaleTags.push("4.0 GPA");
        if (pd.cgpa_provided) scaleTags.push("10-pt CGPA");
        if (pd.percentage_provided) scaleTags.push("Percentage %");
        if (pd.board_percentile_provided) scaleTags.push("Percentile");
        if (pd.gate_score_provided) scaleTags.push("GATE Score");

        const criteriaBits = [];
        if (pd.education) criteriaBits.push(`Level: ${pd.education}`);
        if (Array.isArray(pd.citizenship_countries) && pd.citizenship_countries.length) {
            criteriaBits.push(`Citizenship: ${pd.citizenship_countries.join(", ")}`);
        } else if (pd.is_non_india_student) {
            criteriaBits.push("Scope: International");
        }
        if (Array.isArray(pd.destination_countries) && pd.destination_countries.length) {
            criteriaBits.push(`Destination: ${pd.destination_countries.join(", ")}`);
        }
        if (scaleTags.length) {
            criteriaBits.push(`Isolated scale: ${scaleTags.join(", ")}`);
        }

        const step1Detail = criteriaBits.length
            ? criteriaBits.join(" • ")
            : "Evaluated query directly without silent grade-scale conversion.";

        const eligibleTotal = Number(data.eligible_total_count ?? 0);
        const openCount = Number(data.open_count ?? 0);
        const upcomingCount = Number(data.upcoming_count ?? 0);
        const recs = Array.isArray(data.recommendations) ? data.recommendations : [];
        const step2Detail = `Matched ${eligibleTotal} eligible catalogue record${eligibleTotal === 1 ? "" : "s"} (${openCount} open, ${upcomingCount} upcoming); returned top ${recs.length}.`;

        const httpsCount = recs.filter((rec) =>
            Boolean(window.ScholarGoApi?.safeHttpsUrl(rec.official_application_url || rec.official_source_url))
        ).length;
        const datedCount = recs.filter((rec) =>
            typeof rec.last_verified === "string" && /^\d{4}-\d{2}-\d{2}$/.test(rec.last_verified.trim())
        ).length;
        const step3Detail = recs.length
            ? `${httpsCount} of ${recs.length} cited scheme(s) attach official https:// portals; ${datedCount} carry ISO verification dates.`
            : "No recommendations attached — grounded guidance returned directly from rule engine.";

        const stepsList = document.createElement("ol");
        stepsList.className = "assistant-trace-steps";

        [
            ["1. Parsed criteria & isolated grading scale", step1Detail],
            ["2. Queried verified scholarship catalogue", step2Detail],
            ["3. Grounded response with official HTTPS sources", step3Detail]
        ].forEach(([title, desc]) => {
            const li = document.createElement("li");
            li.className = "assistant-trace-step";
            const head = document.createElement("strong");
            head.textContent = title;
            const p = document.createElement("span");
            p.className = "assistant-trace-detail";
            p.textContent = desc;
            li.append(head, p);
            stepsList.appendChild(li);
        });

        details.appendChild(stepsList);
        return details;
    }

    function appendMessage(role, text, traceData = null) {
        const div = document.createElement("div");
        div.className = role === "user" ? "message user-message" : "message bot-message assistant-message";

        if (role !== "user" && traceData) {
            const traceEl = buildVerificationTraceBar(traceData);
            if (traceEl) div.appendChild(traceEl);
        }

        if (role === "user") {
            div.textContent = text;
        } else {
            const lines = String(text || "").split("\n");
            lines.forEach((line) => {
                const p = document.createElement("div");
                if (/^[A-Z0-9 ()/%&:-]{4,}$/.test(line.trim())) {
                    p.className = "assistant-section-heading";
                } else if (/^\d+\.\s+/.test(line.trim())) {
                    p.className = "assistant-scholarship-title";
                } else if (line.startsWith("Eligibility result:") || line.startsWith("Application availability:")) {
                    p.className = "assistant-response-line assistant-eligibility";
                } else {
                    p.className = "assistant-response-line";
                }

                const urlMatch = line.match(/(https:\/\/[^\s)]+)/);
                if (urlMatch) {
                    const idx = line.indexOf(urlMatch[1]);
                    const prefix = line.slice(0, idx);
                    const safeHref = window.ScholarGoApi.safeHttpsUrl(urlMatch[1]);
                    const suffix = line.slice(idx + urlMatch[1].length);
                    p.appendChild(document.createTextNode(prefix));
                    if (safeHref) {
                        const a = document.createElement("a");
                        a.href = safeHref;
                        a.target = "_blank";
                        a.rel = "noopener noreferrer";
                        a.textContent = safeHref;
                        p.appendChild(a);
                    } else {
                        p.appendChild(document.createTextNode(urlMatch[1]));
                    }
                    if (suffix) p.appendChild(document.createTextNode(suffix));
                } else {
                    p.textContent = line || "\u00A0";
                }
                div.appendChild(p);
            });
        }

        chatBox.appendChild(div);
        chatBox.scrollTop = chatBox.scrollHeight;
    }

    function renderRecommendations(recs) {
        recContainer.replaceChildren();
        if (!Array.isArray(recs) || !recs.length) return;

        const heading = document.createElement("h3");
        heading.textContent = `Structured Evaluation Cards (${recs.length})`;
        recContainer.appendChild(heading);

        const grid = document.createElement("div");
        grid.className = "scholarships-grid";

        recs.forEach((rec) => {
            const card = document.createElement("article");
            card.className = "scholarship-card";

            const badges = document.createElement("div");
            badges.className = "badge-row";

            const mBadge = document.createElement("span");
            mBadge.className = `badge badge-${rec.match_status || "check_manually"}`;
            mBadge.textContent = rec.status_label || rec.match_status;
            badges.appendChild(mBadge);

            const availBadge = document.createElement("span");
            const appStatus = rec.application_status || "upcoming";
            availBadge.className = `badge badge-${appStatus}`;
            availBadge.textContent = window.ScholarGoApi?.formatAvailabilityText
                ? window.ScholarGoApi.formatAvailabilityText(rec)
                : (rec.availability_label || "Annual Cycle");
            badges.appendChild(availBadge);

            const cChip = document.createElement("span");
            cChip.className = "country-chip";
            cChip.textContent = `${rec.provider_country || "IN"} • ${rec.award_currency || "INR"}`;
            badges.appendChild(cChip);

            const title = document.createElement("h3");
            title.textContent = rec.name;

            const reason = document.createElement("p");
            reason.style.margin = "4px 0";
            reason.textContent = rec.match_reason || "";

            const meta = document.createElement("p");
            meta.className = "field-hint";
            const checkLbl = window.ScholarGoApi?.formatCheckDateLabel
                ? window.ScholarGoApi.formatCheckDateLabel(rec.last_verified)
                : (/^\d{4}-\d{2}-\d{2}$/.test(String(rec.last_verified || "").trim())
                    ? `Information last checked: ${String(rec.last_verified).trim()}`
                    : "Information check date not recorded");
            const dlTxt = window.ScholarGoApi?.formatDeadlineBadge
                ? window.ScholarGoApi.formatDeadlineBadge(rec)
                : (rec.application_deadline ? `Deadline ${rec.application_deadline}` : "Annual Cycle: Check Portal");
            const dlSpan = document.createElement("span");
            dlSpan.className = "signal-deadline";
            dlSpan.textContent = `${dlTxt} (${rec.deadline_timezone || "Asia/Kolkata"})`;
            const icsBtn = window.ScholarGoApi?.createCalendarExportButton?.(rec, { inline: true });
            if (icsBtn) {
                const dlRow = document.createElement("span");
                dlRow.className = "deadline-date-row";
                dlRow.append(dlSpan, icsBtn);
                meta.append(dlRow, document.createTextNode(` | ${checkLbl}.`));
            } else {
                meta.append(dlSpan, document.createTextNode(` | ${checkLbl}.`));
            }

            const statusMsg = document.createElement("div");
            statusMsg.className = "field-hint";

            const actions = document.createElement("div");
            actions.className = "card-actions";

            const saveBtn = document.createElement("button");
            saveBtn.type = "button";
            saveBtn.className = "secondary-btn btn-sm";
            saveBtn.textContent = "Save";
            saveBtn.addEventListener("click", async () => {
                if (!window.ScholarGoAuth?.getUser()) {
                    statusMsg.replaceChildren(
                        Object.assign(document.createElement("a"), { href: "login.html?next=%2Fpages%2Fassistant.html", textContent: "Sign in" }),
                        document.createTextNode(" or "),
                        Object.assign(document.createElement("a"), { href: "signup.html?next=%2Fpages%2Fassistant.html", textContent: "sign up" }),
                        document.createTextNode(" to save.")
                    );
                    return;
                }
                const r = await window.ScholarGoApi.request("/saved-scholarships", {
                    method: "POST",
                    body: { scholarship_id: rec.id }
                });
                const d = await r.json().catch(() => ({}));
                statusMsg.textContent = d.message || (r.ok ? "Saved." : "Unable to save.");
            });

            const cmpBtn = document.createElement("button");
            cmpBtn.type = "button";
            cmpBtn.className = "btn-subtle btn-sm";
            cmpBtn.textContent = "Compare";
            cmpBtn.addEventListener("click", () => {
                const res = window.ScholarGoApi.toggleCompareId(rec.id);
                cmpBtn.textContent = res.added ? "In Compare ✓" : "Compare";
                statusMsg.textContent = res.limitReached ? "Compare tray full (max 4)." : (res.added ? "Added to Compare." : "Removed from Compare.");
            });

            actions.append(saveBtn, cmpBtn);
            const waBtn = window.ScholarGoApi?.createWhatsAppShareButton?.(rec);
            if (waBtn) {
                actions.appendChild(waBtn);
            }
            const appUrl = window.ScholarGoApi.safeHttpsUrl(rec.official_application_url);
            if (appUrl) {
                const a = document.createElement("a");
                a.href = appUrl;
                a.target = "_blank";
                a.rel = "noopener noreferrer";
                a.className = rec.is_open_actionable ? "primary-btn btn-sm" : "btn-subtle btn-sm";
                if (rec.is_open_actionable) {
                    a.textContent = "Apply on Official Portal ↗";
                } else if (rec.availability_category === "closed") {
                    a.textContent = "Official Portal (Closed) ↗";
                } else if (rec.availability_category === "upcoming") {
                    a.textContent = "Official Info (Upcoming) ↗";
                } else {
                    a.textContent = "Check Official Source ↗";
                }
                actions.appendChild(a);
            }

            card.append(badges, title, reason, meta, statusMsg, actions);
            grid.appendChild(card);
        });

        recContainer.appendChild(grid);
    }

    function renderProfileSnapshot(profile) {
        snapshotEl.replaceChildren();
        if (!profile || typeof profile !== "object") {
            snapshotEl.textContent = "No active profile details stored.";
            return;
        }
        const cits = Array.isArray(profile.citizenship_countries) ? profile.citizenship_countries : [];
        const isNonIndia = (profile.indian_citizen === "no")
            || (cits.length > 0 && !cits.includes("IN") && profile.indian_citizen !== "yes")
            || (Boolean(profile.residence_country) && profile.residence_country !== "IN" && profile.indian_citizen !== "yes");

        const entries = isNonIndia
            ? [
                ["Student Scope", "Outside India (India-only fields skipped)"],
                ["Education", profile.education],
                ["Citizenship", cits.join(", ") || "Non-Indian"],
                ["Residence", profile.residence_country],
                ["Destinations", (profile.destination_countries || []).join(", ")],
                ["GPA (0–4.0)", profile.gpa_value]
            ]
            : [
                ["Education", profile.education],
                ["Citizenship", cits.join(", ") || (profile.indian_citizen === "yes" ? "IN" : null)],
                ["Residence", profile.residence_country],
                ["Destinations", (profile.destination_countries || []).join(", ")],
                ["State (IN)", profile.state],
                ["Course", profile.course],
                ["Percentage (%)", profile.percentage !== null && profile.percentage !== undefined ? `${profile.percentage}%` : null],
                ["Percentile", profile.board_percentile],
                ["CGPA (0–10)", profile.cgpa],
                ["GPA (0–4.0)", profile.gpa_value],
                ["GATE (0–1000)", profile.gate_score],
                ["Income (INR)", profile.income_rupees],
                ["Category", profile.category]
            ];
        const populated = entries.filter(([, v]) => v !== null && v !== undefined && v !== "");
        if (!populated.length) {
            snapshotEl.textContent = "No details saved yet. Enable storage consent if you want ScholarGo to remember your details across turns.";
            return;
        }
        const ul = document.createElement("ul");
        ul.className = "assistant-profile-list";
        populated.forEach(([label, val]) => {
            const li = document.createElement("li");
            const strong = document.createElement("strong");
            strong.textContent = `${label}: `;
            li.append(strong, document.createTextNode(String(val)));
            ul.appendChild(li);
        });
        snapshotEl.appendChild(ul);
    }

    async function loadEngineStatus() {
        try {
            const resp = await window.ScholarGoApi.request("/auth/providers");
            const data = await resp.json().catch(() => ({}));
            if (data.gemini_configured) {
                engineBanner.className = "notice-banner is-ok";
                engineBanner.textContent = "AI Engine: Live Gemini API configured for message extraction + deterministic rules decide eligibility.";
                if (geminiDisclosure) {
                    geminiDisclosure.className = "notice-banner is-warn";
                    geminiDisclosure.textContent = "Third-Party AI Notice: Live Gemini mode is active. Your message text and relevant profile context may be sent to Google's Gemini API for structured interpretation. Do not paste sensitive identity or financial documents.";
                }
            } else {
                engineBanner.className = "notice-banner is-warn";
                engineBanner.textContent = "AI Engine: Deterministic local interpreter active (Gemini API key not configured). All eligibility checks run locally.";
                if (geminiDisclosure) {
                    geminiDisclosure.className = "notice-banner is-info";
                    geminiDisclosure.textContent = "Local Fallback Mode Active: Gemini API is not configured, so your messages are parsed locally on this server without sending data to Google's Gemini service.";
                }
            }
        } catch {
            engineBanner.className = "notice-banner is-err";
            engineBanner.textContent = "Unable to connect to ScholarGo backend API.";
        }
    }

    async function loadCountriesForQuickForm() {
        try {
            const resp = await window.ScholarGoApi.request("/countries");
            const data = await resp.json().catch(() => ({}));
            const countries = Array.isArray(data.countries) ? data.countries : [];
            ["asstCit", "asstRes", "asstDest"].forEach((id) => {
                const sel = document.getElementById(id);
                if (!sel) return;
                countries.forEach((c) => {
                    const opt = document.createElement("option");
                    opt.value = c.code;
                    opt.textContent = `${c.name} (${c.code})`;
                    sel.appendChild(opt);
                });
            });
        } catch {
            // Non-blocking
        }
    }

    async function syncMemoryAndConsent(restoreHistory = true) {
        const user = window.ScholarGoAuth?.getUser();
        const anonId = getAnonymousId();
        const url = !user && anonId ? `/assistant/memory?anonymous_id=${encodeURIComponent(anonId)}` : "/assistant/memory";
        try {
            const resp = await window.ScholarGoApi.request(url);
            const data = await resp.json().catch(() => ({}));
            renderProfileSnapshot(data.profile);

            const hasProfileConsent = Boolean(data.profile_consent ?? data.profile_storage_consent);
            const hasHistoryConsent = Boolean(data.history_consent ?? data.history_storage_consent);
            const hasGuestConsent = Boolean(data.guest_memory_consent);
            const retentionDays = data.retention_days || 30;
            const turns = Array.isArray(data.history) ? data.history : [];

            const extractTurnText = (turn) => {
                if (!turn || typeof turn !== "object") return "";
                return (
                    turn.text
                    || turn.message
                    || turn.reply
                    || turn.response?.reply
                    || turn.payload?.reply
                    || turn.payload?.message
                    || ""
                );
            };

            if (user) {
                consentWrap.hidden = false;
                histConsentWrap.hidden = false;
                if (guestConsentWrap) guestConsentWrap.hidden = true;
                profileConsentBox.checked = hasProfileConsent;
                histConsentBox.checked = hasHistoryConsent;
                consentBanner.className = "notice-banner is-info";
                consentBanner.textContent = hasProfileConsent
                    ? "Account profile storage is ON (opt-in)."
                    : "Account profile storage is OFF (stateless per turn unless you enable consent).";
                if (restoreHistory && hasHistoryConsent && turns.length) {
                    chatBox.replaceChildren();
                    turns.forEach((turn) => {
                        const text = extractTurnText(turn);
                        if (text) appendMessage(turn.role, text);
                    });
                    syncStudioHasMessages(Boolean(chatBox.querySelector(".user-message, .assistant-message")));
                }
            } else {
                consentWrap.hidden = true;
                histConsentWrap.hidden = true;
                if (guestConsentWrap) guestConsentWrap.hidden = false;
                if (hasGuestConsent && data.anonymous_id) {
                    setAnonymousId(data.anonymous_id);
                    setGuestConsentLocal(true);
                } else {
                    setAnonymousId("");
                    setGuestConsentLocal(false);
                }
                if (guestConsentBox) {
                    guestConsentBox.checked = hasGuestConsent;
                }
                consentBanner.className = "notice-banner is-info";
                consentBanner.textContent = hasGuestConsent
                    ? `Guest browser memory is ON (opt-in; retained up to ${retentionDays} days of inactivity under your random browser token; never merged into signed-in accounts).`
                    : `Guest browser memory is OFF (strictly opt-in). Messages are processed for the current turn only and are not saved unless you check the opt-in box below.`;
                if (restoreHistory && hasGuestConsent && turns.length) {
                    chatBox.replaceChildren();
                    turns.forEach((turn) => {
                        const text = extractTurnText(turn);
                        if (text) appendMessage(turn.role, text);
                    });
                    syncStudioHasMessages(Boolean(chatBox.querySelector(".user-message, .assistant-message")));
                }
            }
            if (restoreHistory) {
                syncStudioHasMessages();
            }
        } catch {
            consentBanner.textContent = "Could not load assistant session state.";
        }
    }

    profileConsentBox?.addEventListener("change", async () => {
        const r = await window.ScholarGoApi.request("/assistant/consent", {
            method: "POST",
            body: { consent: profileConsentBox.checked }
        });
        if (r.ok) await syncMemoryAndConsent();
    });

    histConsentBox?.addEventListener("change", async () => {
        const r = await window.ScholarGoApi.request("/assistant/consent", {
            method: "POST",
            body: { history_consent: histConsentBox.checked }
        });
        if (r.ok) await syncMemoryAndConsent();
    });

    guestConsentBox?.addEventListener("change", async () => {
        const enabled = guestConsentBox.checked;
        const r = await window.ScholarGoApi.request("/assistant/guest-consent", {
            method: "POST",
            body: {
                guest_memory_consent: enabled,
                anonymous_id: getAnonymousId() || undefined
            }
        });
        const d = await r.json().catch(() => ({}));
        if (r.ok) {
            if (d.guest_memory_consent && d.anonymous_id) {
                setAnonymousId(d.anonymous_id);
                setGuestConsentLocal(true);
            } else {
                setAnonymousId("");
                setGuestConsentLocal(false);
            }
            await syncMemoryAndConsent(false);
        }
    });

    async function clearChatAndMemory() {
        const user = window.ScholarGoAuth?.getUser();
        const anonId = getAnonymousId();
        if (!user && !anonId) {
            chatBox.replaceChildren();
            appendMessage("assistant", "Chat display cleared. Guest memory is off, so nothing was stored on the server.");
            recContainer.replaceChildren();
            syncStudioHasMessages(false);
            setOrbState("idle", "Chat cleared — share your background to start fresh");
            if (clearMemoryFeedback) clearMemoryFeedback.textContent = "Chat display cleared.";
            return;
        }
        const body = user ? {} : { anonymous_id: anonId };
        const resp = await window.ScholarGoApi.request("/assistant/memory", {
            method: "DELETE",
            body
        });
        if (resp.ok) {
            if (!user) {
                setAnonymousId("");
                setGuestConsentLocal(false);
            }
            chatBox.replaceChildren();
            appendMessage("assistant", "Conversation memory cleared. Share your education level, citizenship/residence, or scores to start fresh.");
            recContainer.replaceChildren();
            syncStudioHasMessages(false);
            setOrbState("idle", "Memory cleared — ready for a fresh scholarship query");
            if (clearMemoryFeedback) clearMemoryFeedback.textContent = "Conversation memory cleared.";
            await syncMemoryAndConsent(false);
        }
    }

    document.getElementById("clearMemoryBtn")?.addEventListener("click", clearChatAndMemory);
    document.querySelectorAll(".js-clear-memory-trigger").forEach((btn) => {
        btn.addEventListener("click", clearChatAndMemory);
    });

    quickForm?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const feedback = document.getElementById("quickProfileFeedback");
        const user = window.ScholarGoAuth?.getUser();
        if (!user) {
            feedback.replaceChildren(
                Object.assign(document.createElement("a"), { href: "login.html?next=%2Fpages%2Fassistant.html", textContent: "Sign in" }),
                document.createTextNode(" and enable profile consent on your Account page to edit permanent profile fields directly, or type your details in the chat.")
            );
            return;
        }
        const payload = {
            education: document.getElementById("asstEdu")?.value || null,
            citizenship_countries: document.getElementById("asstCit")?.value ? [document.getElementById("asstCit").value] : [],
            residence_country: document.getElementById("asstRes")?.value || null,
            destination_countries: document.getElementById("asstDest")?.value ? [document.getElementById("asstDest").value] : [],
            gpa_value: document.getElementById("asstGpa4")?.value ? Number(document.getElementById("asstGpa4").value) : null,
            cgpa: document.getElementById("asstCgpa")?.value ? Number(document.getElementById("asstCgpa").value) : null
        };
        const resp = await window.ScholarGoApi.request("/assistant/profile", {
            method: "PUT",
            body: payload
        });
        const data = await resp.json().catch(() => ({}));
        feedback.textContent = data.message || (resp.ok ? "Saved." : "Failed to save.");
        if (resp.ok) await syncMemoryAndConsent(false);
    });

    async function sendChatMessage(messageText) {
        const clean = messageText.trim();
        if (!clean) return;
        if (clearMemoryFeedback) clearMemoryFeedback.textContent = "";
        syncStudioHasMessages(true);
        appendMessage("user", clean);
        inputEl.value = "";
        sendBtn.disabled = true;
        setOrbState("processing", "Parsing profile & verifying deterministic catalogue rules...");

        const loader = window.ScholarGoMotion?.createContextualLoader
            ? window.ScholarGoMotion.createContextualLoader({
                container: chatBox,
                context: "assistant",
                compact: true
            })
            : null;
        if (chatBox) chatBox.scrollTop = chatBox.scrollHeight;

        try {
            const payload = {
                message: clean
            };
            if (!window.ScholarGoAuth?.getUser()) {
                const optedIn = Boolean(guestConsentBox?.checked) || getGuestConsentLocal();
                payload.guest_memory_consent = optedIn;
                if (optedIn && getAnonymousId()) {
                    payload.anonymous_id = getAnonymousId();
                }
            }
            const resp = await window.ScholarGoApi.request("/assistant", {
                method: "POST",
                body: payload
            });
            const data = await resp.json().catch(() => ({}));
            if (data.guest_memory_consent && data.anonymous_id) {
                setAnonymousId(data.anonymous_id);
                setGuestConsentLocal(true);
            } else if (!window.ScholarGoAuth?.getUser() && !data.guest_memory_consent) {
                setAnonymousId("");
                setGuestConsentLocal(false);
            }
            loader?.stop();
            appendMessage("assistant", data.reply || data.message || "Unable to process request.", resp.ok ? data : null);
            renderRecommendations(data.recommendations || []);
            if (resp.ok) {
                const recLen = Array.isArray(data.recommendations) ? data.recommendations.length : 0;
                setOrbState(
                    "responding",
                    recLen
                        ? `Grounded response ready — ${recLen} verified scheme${recLen === 1 ? "" : "s"} evaluated`
                        : "Grounded response ready"
                );
            } else {
                setOrbState("error", data.message || "Unable to evaluate query — adjust your message and retry");
            }
            if (data.profile_detected && !window.ScholarGoAuth?.getUser() && !data.guest_memory_consent) {
                renderProfileSnapshot({
                    education: data.profile_detected.education,
                    state: data.profile_detected.state,
                    course: data.profile_detected.course,
                    citizenship_countries: data.profile_detected.citizenship_countries,
                    residence_country: data.profile_detected.residence_country,
                    destination_countries: data.profile_detected.destination_countries,
                    indian_citizen: data.profile_detected.is_non_india_student ? "no" : null,
                });
            } else {
                await syncMemoryAndConsent(false);
            }
        } catch {
            loader?.stop();
            appendMessage("assistant", "Unable to reach ScholarGo backend right now.");
            setOrbState("error", "Backend unreachable — verify server connection and retry");
        } finally {
            loader?.stop();
            sendBtn.disabled = false;
            suppressFocusOrbTransition = true;
            inputEl?.focus();
            suppressFocusOrbTransition = false;
        }
    }

    form?.addEventListener("submit", (e) => {
        e.preventDefault();
        sendChatMessage(inputEl.value);
    });

    document.querySelectorAll(".quick-prompt-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
            const text = btn.getAttribute("data-prompt") || "";
            if (text) sendChatMessage(text);
        });
    });

    document.addEventListener("scholargo:auth-changed", () => syncMemoryAndConsent());

    loadEngineStatus();
    loadCountriesForQuickForm();
    const initialQuery = (new URLSearchParams(window.location.search).get("q") || "").trim();
    if (window.ScholarGoAuth) {
        window.ScholarGoAuth.ready()
            .then(() => syncMemoryAndConsent())
            .then(() => {
                if (initialQuery) {
                    if (inputEl) inputEl.value = initialQuery;
                    sendChatMessage(initialQuery);
                }
            });
    } else if (initialQuery) {
        if (inputEl) inputEl.value = initialQuery;
        sendChatMessage(initialQuery);
    }
});
