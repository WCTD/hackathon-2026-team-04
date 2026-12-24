// ==========================================
// SCHOLARGO — SHARED NAVIGATION, AUTH, CSRF & GLOBAL STATE
// ==========================================

(function () {
    const defaultHost = window.location.hostname === "127.0.0.1" ? "127.0.0.1" : "localhost";
    const config = window.ScholarGoConfig || {
        API_ORIGIN: `http://${defaultHost}:5000`,
        API_BASE: `http://${defaultHost}:5000/api`,
        isSubpage: () => window.location.pathname.includes("/pages/"),
        pageHref: (file) => (
            window.location.pathname.includes("/pages/")
                ? (file === "index.html" ? "../index.html" : file)
                : (file === "index.html" ? "index.html" : `pages/${file}`)
        )
    };

    function brandLogoSrc() {
        const sub = typeof config.isSubpage === "function"
            ? config.isSubpage()
            : window.location.pathname.includes("/pages/");
        return sub
            ? "../images/brand/scholargo-logo-midnight.png"
            : "images/brand/scholargo-logo-midnight.png";
    }

    const COMPARE_STORAGE_KEY = "scholargo_compare_ids";
    const SESSION_STORAGE_KEY = "scholargo_session_token";
    const SESSION_HEADER_NAME = "X-ScholarGo-Session";
    const SESSION_CLEAR_HEADER_NAME = "X-ScholarGo-Session-Clear";
    const MAX_COMPARE_ITEMS = 4;

    let memorySessionToken = "";

    function getStoredSessionToken() {
        try {
            const stored = window.localStorage.getItem(SESSION_STORAGE_KEY) || "";
            memorySessionToken = stored;
            return stored;
        } catch {
            return memorySessionToken;
        }
    }

    function setStoredSessionToken(token) {
        const clean = typeof token === "string" ? token.trim() : "";
        memorySessionToken = clean;
        try {
            if (clean) {
                window.localStorage.setItem(SESSION_STORAGE_KEY, clean);
            } else {
                window.localStorage.removeItem(SESSION_STORAGE_KEY);
            }
        } catch {
            // Storage blocked in private contexts; memorySessionToken covers this page session
        }
    }

    function syncSessionFromResponse(resp) {
        if (!resp || !resp.headers) return;
        if (resp.headers.get(SESSION_CLEAR_HEADER_NAME) === "1") {
            setStoredSessionToken("");
            return;
        }
        const tok = (resp.headers.get(SESSION_HEADER_NAME) || "").trim();
        if (tok) {
            setStoredSessionToken(tok);
        }
    }

    function attachSessionHeader(headers) {
        const tok = getStoredSessionToken();
        if (tok) {
            headers[SESSION_HEADER_NAME] = tok;
        }
        return headers;
    }

    (function captureOAuthSessionFragment() {
        const rawHash = window.location.hash || "";
        if (!rawHash || !rawHash.includes("sg_session=")) return;
        const params = new URLSearchParams(rawHash.slice(1));
        if (!params.has("sg_session")) return;
        const tok = (params.get("sg_session") || "").trim();
        if (tok) {
            setStoredSessionToken(tok);
        }
        params.delete("sg_session");
        const remaining = params.toString();
        const cleanUrl = `${window.location.pathname}${window.location.search}${remaining ? `#${remaining}` : ""}`;
        try {
            window.history.replaceState(null, "", cleanUrl);
        } catch {
            // Ignore history restrictions
        }
    })();

    const PRIMARY_NAV_ITEMS = [
        { file: "index.html", label: "Home" },
        { file: "discover.html", label: "Discover" },
        { file: "assistant.html", label: "AI Assistant" },
        { file: "compare.html", label: "Compare" },
        { file: "deadlines.html", label: "Deadlines" },
        { file: "impact.html", label: "Impact" }
    ];

    const WORKSPACE_NAV_ITEMS = [
        { file: "saved.html", label: "Saved" },
        { file: "tracker.html", label: "Tracker" }
    ];

    let currentUser = null;
    let authStatus = "loading"; // loading | authenticated | unauthenticated | error
    let authPromise = null;
    let csrfToken = null;
    let csrfPromise = null;
    let cachedDueCount = 0;

    function currentFileName() {
        const parts = window.location.pathname.split("/").filter(Boolean);
        return parts.length ? parts[parts.length - 1].toLowerCase() : "index.html";
    }

    function safeHttpsUrl(rawUrl) {
        if (typeof rawUrl !== "string" || !rawUrl.trim()) return null;
        try {
            const parsed = new URL(rawUrl.trim());
            return parsed.protocol === "https:" ? parsed.toString() : null;
        } catch {
            return null;
        }
    }

    function formatCheckDateLabel(lastVerified) {
        const raw = typeof lastVerified === "string" ? lastVerified.trim() : "";
        if (/^\d{4}-\d{2}-\d{2}$/.test(raw)) {
            return `Information last checked: ${raw}`;
        }
        return "Information check date not recorded";
    }

    function formatApplicationStatusNotice(appStatus) {
        if (String(appStatus || "").trim().toLowerCase() === "date_unverified") {
            return "Annual cycle window — check the official provider portal for exact opening and closing dates.";
        }
        return "";
    }

    function isRollingCycle(item) {
        if (!item || typeof item !== "object") return false;
        const text = `${item.academic_cycle || ""} ${item.date_window_text || ""} ${item.verification_notes || ""}`.toLowerCase();
        return text.includes("rolling") || text.includes("year-round");
    }

    function computeDaysRemaining(isoDateStr) {
        if (typeof isoDateStr !== "string") return null;
        const m = isoDateStr.trim().match(/^(\d{4})-(\d{2})-(\d{2})$/);
        if (!m) return null;
        const targetUtc = Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
        const now = new Date();
        const todayUtc = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
        return Math.round((targetUtc - todayUtc) / 86400000);
    }

    function extractCycleWindow(item) {
        if (!item || typeof item !== "object") return "";
        const winText = String(item.date_window_text || "").trim();
        if (winText && !/not verified|unverified/i.test(winText)) {
            const clean = winText.replace(/\s*\(.*?\)\s*/g, " ").trim();
            if (clean) return clean;
        }
        if (winText) {
            const monthMatch = winText.match(/\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+20\d{2}\b/i);
            if (monthMatch) return monthMatch[0];
        }
        const cyc = String(item.academic_cycle || "").trim();
        if (cyc) return cyc;
        return "";
    }

    function isItemDateVerified(item) {
        if (!item || typeof item !== "object") return false;
        if (typeof item.is_date_verified === "boolean") return item.is_date_verified;
        const verLevel = String(item.verification_level || "").trim().toLowerCase();
        if (verLevel) {
            return verLevel === "officially_verified" || verLevel === "partially_verified" || verLevel === "closed";
        }
        const st = String(
            item.date_status || item.scholarship_application_status || item.application_status || item.record_status || ""
        ).trim().toLowerCase();
        const dl = String(item.event_date || item.application_deadline || item.deadline || "").trim();
        return (st === "open" || st === "upcoming" || st === "closed") && /^\d{4}-\d{2}-\d{2}$/.test(dl);
    }

    function formatCycleStatusLabel(item) {
        const raw = String(
            (typeof item === "string"
                ? item
                : (item?.date_status || item?.scholarship_application_status || item?.application_status || item?.record_status)) || ""
        ).trim().toLowerCase();
        const rolling = typeof item === "object" && isRollingCycle(item);
        const verified = typeof item === "object" ? isItemDateVerified(item) : false;
        if (raw === "closed" || raw === "expired") return "Cycle Closed";
        if (raw === "open" || raw === "verified_open") {
            if (!verified && typeof item === "object") {
                return rolling ? "Listed Open • Rolling (Unverified)" : "Listed Open • Date Unverified";
            }
            return rolling ? "Open Now • Rolling" : "Open Now";
        }
        if (raw === "upcoming") {
            if (!verified && typeof item === "object") {
                return "Listed Upcoming • Date Unverified";
            }
            return "Upcoming Cycle";
        }
        if (rolling) return "Rolling Admissions (Confirm Portal)";
        const win = typeof item === "object" ? extractCycleWindow(item) : "";
        return win ? `Date Unverified (${win})` : "Date Unverified — Check Portal";
    }

    function formatDeadlineBadge(item) {
        if (!item || typeof item !== "object") return "Date Unverified — Check Portal";
        const status = String(
            item.date_status || item.scholarship_application_status || item.application_status || item.record_status || ""
        ).trim().toLowerCase();
        const rolling = isRollingCycle(item);
        const verified = isItemDateVerified(item);
        const deadlineRaw = item.event_date || item.listed_date || item.recorded_deadline || item.application_deadline || item.deadline || "";
        const isoMatch = typeof deadlineRaw === "string" && /^\d{4}-\d{2}-\d{2}$/.test(deadlineRaw.trim());
        const iso = isoMatch ? deadlineRaw.trim() : "";

        if (status === "closed" || status === "expired") {
            return iso ? `Cycle Closed (${iso})` : "Cycle Closed";
        }
        if (!verified || status === "date_unverified" || !iso) {
            if (iso) {
                return `Listed Deadline ${iso} (Unverified — Confirm Portal)`;
            }
            if (rolling) return "Rolling Admissions (Confirm Portal)";
            const win = extractCycleWindow(item);
            return win ? `Date Unverified (${win})` : "Date Unverified — Check Official Portal";
        }
        if (rolling) {
            return `Rolling Admissions • Target ${iso}`;
        }
        const days = typeof item.days_remaining === "number" ? item.days_remaining : computeDaysRemaining(iso);
        if (days !== null && days >= 0) {
            const dayTxt = days === 0 ? "Closes Today" : (days === 1 ? "1 day left" : `${days} days left`);
            return `Deadline ${iso} • ${dayTxt}`;
        }
        return `Verified Deadline: ${iso}`;
    }

    function formatAvailabilityText(sch) {
        if (!sch || typeof sch !== "object") return "Date Unverified";
        const cat = String(sch.availability_category || "").trim().toLowerCase();
        const appSt = String(sch.scholarship_application_status || sch.application_status || "").trim().toLowerCase();
        const recSt = String(sch.scholarship_record_status || sch.record_status || "").trim().toLowerCase();
        const verLvl = String(sch.verification_level || "").trim().toLowerCase();
        const dl = String(sch.application_deadline || "").trim();
        const rolling = isRollingCycle(sch);
        const verified = isItemDateVerified(sch) && verLvl !== "date_unverified";

        if (cat === "not_eligible") return "Not eligible";
        if (cat === "closed" || appSt === "closed" || recSt === "closed") return "Cycle closed";

        const openDays = computeDaysRemaining(sch.application_open_date);
        const dlDays = computeDaysRemaining(dl);
        const isCurrentlyInWindow = verified && openDays !== null && openDays <= 0 && (dlDays === null || dlDays >= 0) && recSt !== "date_unverified";

        if (cat === "open_now" || sch.is_open_actionable || appSt === "open" || recSt === "verified_open" || isCurrentlyInWindow) {
            if (!verified) {
                return dl ? "Listed Open (Dates Unverified)" : "Listed Open • Date Unverified";
            }
            if (rolling) return "Open Now • Rolling";
            return dl ? `Open Now • Closes ${dl}` : "Open Now";
        }
        if (cat === "upcoming" || appSt === "upcoming" || recSt === "upcoming") {
            if (!verified) {
                return "Listed Upcoming • Date Unverified";
            }
            const op = String(sch.application_open_date || "").trim();
            if (/^\d{4}-\d{2}-\d{2}$/.test(op) && (openDays === null || openDays > 0)) {
                return `Upcoming • Opens ${op}`;
            }
            return "Upcoming Cycle";
        }
        if (rolling) return "Rolling Admissions (Confirm Portal)";
        const rawLabel = String(sch.availability_label || "").trim();
        if (rawLabel) return rawLabel;
        const win = extractCycleWindow(sch);
        return win ? `Date Unverified (${win})` : "Date Unverified";
    }

    function getCompareIds() {
        try {
            const raw = JSON.parse(localStorage.getItem(COMPARE_STORAGE_KEY) || "[]");
            if (!Array.isArray(raw)) return [];
            const ids = [];
            raw.forEach((v) => {
                const n = Number(v);
                if (Number.isInteger(n) && n > 0 && !ids.includes(n) && ids.length < MAX_COMPARE_ITEMS) {
                    ids.push(n);
                }
            });
            return ids;
        } catch {
            return [];
        }
    }

    function saveCompareIds(ids) {
        const clean = [];
        (ids || []).forEach((v) => {
            const n = Number(v);
            if (Number.isInteger(n) && n > 0 && !clean.includes(n) && clean.length < MAX_COMPARE_ITEMS) {
                clean.push(n);
            }
        });
        try {
            localStorage.setItem(COMPARE_STORAGE_KEY, JSON.stringify(clean));
        } catch {
            // Non-blocking storage fallback
        }
        updateCompareNavBadge();
        document.dispatchEvent(new CustomEvent("scholargo:compare-changed", { detail: { ids: clean } }));
        return clean;
    }

    function toggleCompareId(id) {
        const n = Number(id);
        if (!Number.isInteger(n) || n <= 0) return { ids: getCompareIds(), added: false, limitReached: false };
        const current = getCompareIds();
        if (current.includes(n)) {
            return { ids: saveCompareIds(current.filter((x) => x !== n)), added: false, limitReached: false };
        }
        if (current.length >= MAX_COMPARE_ITEMS) {
            return { ids: current, added: false, limitReached: true };
        }
        return { ids: saveCompareIds([...current, n]), added: true, limitReached: false };
    }

    async function fetchCsrfToken(force = false) {
        if (!force && csrfToken) return csrfToken;
        if (!force && csrfPromise) return csrfPromise;
        csrfPromise = (async () => {
            try {
                const resp = await fetch(`${config.API_BASE}/csrf-token`, {
                    method: "GET",
                    headers: attachSessionHeader({}),
                    credentials: "include"
                });
                const data = await resp.json().catch(() => ({}));
                syncSessionFromResponse(resp);
                if (resp.ok && data.csrf_token) {
                    csrfToken = data.csrf_token;
                    return csrfToken;
                }
            } catch {
                // Handled by caller on request failure
            } finally {
                csrfPromise = null;
            }
            return csrfToken;
        })();
        return csrfPromise;
    }

    function resolveApiUrl(pathOrUrl) {
        if (/^https?:\/\//i.test(pathOrUrl)) return pathOrUrl;
        if (pathOrUrl.startsWith("/api/")) return `${config.API_ORIGIN}${pathOrUrl}`;
        const cleanPath = pathOrUrl.startsWith("/") ? pathOrUrl : `/${pathOrUrl}`;
        return `${config.API_BASE}${cleanPath}`;
    }

    async function apiRequest(pathOrUrl, options = {}) {
        const url = resolveApiUrl(pathOrUrl);
        const method = String(options.method || "GET").toUpperCase();
        const isMutating = ["POST", "PUT", "PATCH", "DELETE"].includes(method);
        const headers = (typeof Headers !== "undefined" && options.headers instanceof Headers)
            ? Object.fromEntries(options.headers.entries())
            : Object.assign({}, options.headers || {});

        let body = options.body;
        if (body !== undefined && body !== null && typeof body === "object" && !(body instanceof FormData)) {
            body = JSON.stringify(body);
            if (!headers["Content-Type"]) {
                headers["Content-Type"] = "application/json";
            }
        } else if (typeof body === "string" && body.trim() && !headers["Content-Type"]) {
            headers["Content-Type"] = "application/json";
        }

        const buildInit = async (forceRefreshCsrf) => {
            const reqHeaders = Object.assign({}, headers);
            if (isMutating) {
                const tok = await fetchCsrfToken(forceRefreshCsrf);
                if (tok) reqHeaders["X-CSRF-Token"] = tok;
            }
            attachSessionHeader(reqHeaders);
            return Object.assign({}, options, {
                method,
                headers: reqHeaders,
                body,
                credentials: "include"
            });
        };

        let response = await fetch(url, await buildInit(false));
        syncSessionFromResponse(response);
        if (isMutating && response.status === 403) {
            const cloneData = await response.clone().json().catch(() => ({}));
            if (String(cloneData.message || "").toLowerCase().includes("csrf")) {
                response = await fetch(url, await buildInit(true));
                syncSessionFromResponse(response);
            }
        }
        return response;
    }

    function updateCompareNavBadge() {
        const count = getCompareIds().length;
        const link = document.querySelector('body > header nav a[data-nav-file="compare.html"]');
        if (link) {
            link.textContent = count > 0 ? `Compare (${count})` : "Compare";
        }
    }

    function updateDeadlineNavBadge() {
        const link = document.querySelector('body > header nav a[data-nav-file="deadlines.html"]');
        if (link) {
            link.textContent = cachedDueCount > 0 ? `Deadlines (${cachedDueCount})` : "Deadlines";
        }
    }

    function ensureSharedHeaderStructure() {
        const header = document.querySelector("body > header");
        if (!header) return null;

        let logo = header.querySelector(".logo");
        if (!logo) {
            const legacyHeading = header.querySelector("h1, h2");
            logo = document.createElement("div");
            logo.className = "logo";
            if (legacyHeading) {
                legacyHeading.replaceWith(logo);
            } else {
                header.prepend(logo);
            }
        }
        logo.replaceChildren();
        const logoLink = document.createElement("a");
        logoLink.href = config.pageHref("index.html");
        logoLink.className = "logo-link";
        logoLink.setAttribute("aria-label", "ScholarGo Home");

        const logoImg = document.createElement("img");
        logoImg.src = brandLogoSrc();
        logoImg.alt = "ScholarGo";
        logoImg.className = "brand-logo-img";
        logoImg.decoding = "async";
        logoLink.appendChild(logoImg);
        logo.appendChild(logoLink);

        let nav = header.querySelector("nav");
        if (!nav) {
            nav = document.createElement("nav");
            header.appendChild(nav);
        }

        const activeFile = currentFileName();
        nav.replaceChildren();

        PRIMARY_NAV_ITEMS.forEach((item) => {
            const link = document.createElement("a");
            link.href = config.pageHref(item.file);
            link.dataset.navFile = item.file;
            link.textContent = item.label;
            if (activeFile === item.file) {
                link.setAttribute("aria-current", "page");
                link.classList.add("nav-active");
            }
            nav.appendChild(link);
        });

        const workspaceDropdown = document.createElement("div");
        workspaceDropdown.className = "nav-dropdown";
        workspaceDropdown.id = "navWorkspaceDropdown";

        const workspaceTrigger = document.createElement("button");
        workspaceTrigger.type = "button";
        workspaceTrigger.className = "nav-dropdown-trigger";
        workspaceTrigger.id = "navWorkspaceTrigger";
        workspaceTrigger.setAttribute("aria-expanded", "false");
        workspaceTrigger.setAttribute("aria-haspopup", "menu");
        workspaceTrigger.setAttribute("aria-controls", "navWorkspaceMenu");
        workspaceTrigger.append(document.createTextNode("Workspace "));

        const caretSpan = document.createElement("span");
        caretSpan.className = "nav-dropdown-caret";
        caretSpan.setAttribute("aria-hidden", "true");
        caretSpan.textContent = "▾";
        workspaceTrigger.appendChild(caretSpan);

        const isWorkspaceActive = WORKSPACE_NAV_ITEMS.some((item) => item.file === activeFile);
        if (isWorkspaceActive) {
            workspaceTrigger.classList.add("nav-active");
        }

        const workspaceMenu = document.createElement("div");
        workspaceMenu.className = "nav-dropdown-menu";
        workspaceMenu.id = "navWorkspaceMenu";
        workspaceMenu.setAttribute("role", "menu");
        workspaceMenu.setAttribute("aria-labelledby", "navWorkspaceTrigger");
        workspaceMenu.hidden = true;

        WORKSPACE_NAV_ITEMS.forEach((item) => {
            const link = document.createElement("a");
            link.href = config.pageHref(item.file);
            link.dataset.navFile = item.file;
            link.setAttribute("role", "menuitem");
            link.textContent = item.label;
            if (activeFile === item.file) {
                link.setAttribute("aria-current", "page");
                link.classList.add("nav-active");
            }
            workspaceMenu.appendChild(link);
        });

        workspaceDropdown.append(workspaceTrigger, workspaceMenu);
        nav.appendChild(workspaceDropdown);

        const accountSlot = document.createElement("div");
        accountSlot.className = "nav-account-group";
        accountSlot.id = "navAccountGroup";
        nav.appendChild(accountSlot);

        updateCompareNavBadge();
        updateDeadlineNavBadge();

        return accountSlot;
    }

    function renderAccountSlot(accountSlot) {
        if (!accountSlot) return;
        accountSlot.replaceChildren();

        const accountHref = config.pageHref("account.html");

        if (authStatus === "loading") {
            const checking = document.createElement("span");
            checking.className = "nav-auth-status";
            checking.textContent = "Checking account...";
            accountSlot.appendChild(checking);
            return;
        }

        if (authStatus === "authenticated" && currentUser) {
            const accountLink = document.createElement("a");
            accountLink.href = accountHref;
            accountLink.className = "logged-in-user";
            accountLink.textContent = `Welcome, ${currentUser.full_name}`;
            if (currentFileName() === "account.html") {
                accountLink.setAttribute("aria-current", "page");
            }

            const logoutButton = document.createElement("button");
            logoutButton.type = "button";
            logoutButton.className = "logout-btn";
            logoutButton.textContent = "Logout";
            logoutButton.addEventListener("click", async () => {
                logoutButton.disabled = true;
                const ok = await logout();
                if (ok) {
                    window.location.reload();
                } else {
                    logoutButton.disabled = false;
                    logoutButton.textContent = "Logout";
                }
            });

            if (currentUser.role === "admin") {
                const adminLink = document.createElement("a");
                adminLink.href = config.pageHref("admin.html");
                adminLink.textContent = "Admin";
                if (currentFileName() === "admin.html") {
                    adminLink.setAttribute("aria-current", "page");
                    adminLink.classList.add("nav-active");
                }
                accountSlot.append(adminLink, accountLink, logoutButton);
            } else {
                accountSlot.append(accountLink, logoutButton);
            }
            return;
        }

        const loginHref = config.pageHref("login.html");
        const signupHref = config.pageHref("signup.html");
        const activeFile = currentFileName();

        const loginLink = document.createElement("a");
        loginLink.href = loginHref;
        loginLink.className = "nav-login-link";
        loginLink.textContent = "Log In";
        if (activeFile === "login.html") {
            loginLink.setAttribute("aria-current", "page");
            loginLink.classList.add("nav-active");
        }

        const signupLink = document.createElement("a");
        signupLink.href = signupHref;
        signupLink.className = "nav-signup-btn";
        signupLink.textContent = "Sign Up";
        if (activeFile === "signup.html") {
            signupLink.setAttribute("aria-current", "page");
            signupLink.classList.add("nav-active");
        }

        accountSlot.append(loginLink, signupLink);
    }

    async function refreshDueReminderBadge() {
        try {
            const resp = await fetch(`${config.API_BASE}/reminders`, {
                method: "GET",
                headers: attachSessionHeader({}),
                credentials: "include"
            });
            syncSessionFromResponse(resp);
            if (!resp.ok) return;
            const data = await resp.json();
            cachedDueCount = Number(data.due_count || 0);
            updateDeadlineNavBadge();
        } catch {
            // Non-blocking nav indicator
        }
    }

    async function fetchAuthState() {
        authStatus = "loading";
        try {
            const response = await fetch(`${config.API_BASE}/me`, {
                method: "GET",
                headers: attachSessionHeader({}),
                credentials: "include"
            });
            const data = await response.json().catch(() => ({}));
            syncSessionFromResponse(response);
            if (data.csrf_token) {
                csrfToken = data.csrf_token;
            }
            if (response.ok && data.user) {
                currentUser = data.user;
                authStatus = "authenticated";
            } else {
                currentUser = null;
                authStatus = "unauthenticated";
            }
        } catch (error) {
            console.error("Account status check failed:", error);
            currentUser = null;
            authStatus = "error";
        }

        const accountSlot = document.getElementById("navAccountGroup");
        renderAccountSlot(accountSlot);
        if (authStatus === "authenticated") {
            refreshDueReminderBadge();
        } else {
            cachedDueCount = 0;
            updateDeadlineNavBadge();
        }
        document.dispatchEvent(new CustomEvent("scholargo:auth-changed", {
            detail: { status: authStatus, user: currentUser }
        }));
        return { status: authStatus, user: currentUser };
    }

    async function logout() {
        try {
            const response = await apiRequest("/logout", { method: "POST" });
            if (!response.ok) {
                throw new Error("Logout failed.");
            }
            setStoredSessionToken("");
            csrfToken = null;
            currentUser = null;
            authStatus = "unauthenticated";
            cachedDueCount = 0;
            updateDeadlineNavBadge();
            renderAccountSlot(document.getElementById("navAccountGroup"));
            document.dispatchEvent(new CustomEvent("scholargo:auth-changed", {
                detail: { status: authStatus, user: null }
            }));
            return true;
        } catch (error) {
            console.error("Logout error:", error);
            return false;
        }
    }

    function initAuth() {
        if (!authPromise) {
            authPromise = fetchAuthState();
        }
        return authPromise;
    }

    function formatGradingScaleLabel(rawScale) {
        const map = {
            percentage_100: "Scale: Percentage (0–100%)",
            percentile_100: "Scale: Board Percentile",
            cgpa_10: "Scale: 10-pt CGPA",
            gpa_4: "Scale: 4.0 GPA",
            gate_1000: "Scale: GATE (0–1000)",
            other: "Scale: Direct Scale"
        };
        const key = String(rawScale || "").trim().toLowerCase();
        return map[key] || "Scale: Direct Scale";
    }

    function buildEligibilityXrayStrip(sch, opts = {}) {
        const strip = document.createElement("div");
        strip.className = opts.compact ? "eligibility-xray-strip is-compact" : "eligibility-xray-strip";
        strip.setAttribute("aria-label", "Deterministic Eligibility X-Ray signals");

        if (!sch || typeof sch !== "object") return strip;

        const makePill = (text, tone, titleText = "") => {
            const pill = document.createElement("span");
            pill.className = `xray-pill ${tone}`;
            pill.textContent = text;
            if (titleText) pill.title = titleText;
            return pill;
        };

        // 1. Citizenship / Scope verification
        const cScope = String(sch.citizenship_scope || "").toLowerCase();
        const eligCits = Array.isArray(sch.eligible_citizenships) ? sch.eligible_citizenships : [];
        const pCountry = String(sch.provider_country || "IN").toUpperCase();
        let scopeTxt = "Citizenship: Check Portal";
        let scopeTone = "is-lavender";
        if (sch.match_status === "not_eligible") {
            scopeTxt = "Criteria Mismatch";
            scopeTone = "is-warn";
        } else if (cScope === "all") {
            scopeTxt = "Global Citizenships ✓";
            scopeTone = "is-ok";
        } else if (eligCits.length > 1 || (eligCits.length === 1 && eligCits[0] !== pCountry)) {
            scopeTxt = "Cross-Border Eligible ✓";
            scopeTone = "is-ok";
        } else if (sch.match_status === "likely_match") {
            scopeTxt = "Citizenship Match ✓";
            scopeTone = "is-ok";
        } else if (eligCits.length === 1) {
            scopeTxt = `${eligCits[0]} Citizenship`;
            scopeTone = "is-lavender";
        }

        // 2. Grading Scale isolation pill
        const scalePill = makePill(
            formatGradingScaleLabel(sch.academic_grading_scale),
            "is-lavender",
            "ScholarGo keeps percentage, percentile, 10-pt CGPA, and 4.0 GPA strictly separate."
        );

        // 3. Cycle / Timezone deadline pill
        const availCat = String(sch.availability_category || "").toLowerCase();
        const appStatus = String(sch.application_status || "").toLowerCase();
        const dlBase = formatDeadlineBadge(sch);
        const tz = String(sch.deadline_timezone || "").trim();
        const hasAnyDl = Boolean(sch.event_date || sch.listed_date || sch.application_deadline);
        const dlTxt = tz && hasAnyDl ? `${dlBase} (${tz})` : dlBase;
        const dlTone = ((availCat === "open_now" || appStatus === "open") && isItemDateVerified(sch))
            ? "is-ok"
            : (availCat === "closed" || appStatus === "closed" ? "is-warn" : "is-lavender");

        // 4. Official Source HTTPS + last check date pill
        const hasHttps = Boolean(safeHttpsUrl(sch.official_application_url || sch.official_source_url));
        const isoDate = typeof sch.last_verified === "string" && /^\d{4}-\d{2}-\d{2}$/.test(sch.last_verified.trim())
            ? sch.last_verified.trim()
            : "";
        const sourceTxt = hasHttps
            ? (isoDate ? `HTTPS Verified ✓ (${isoDate})` : "HTTPS Verified ✓")
            : "Official Source Check";
        const sourceTone = hasHttps ? "is-ok" : "is-warn";

        strip.append(
            makePill(scopeTxt, scopeTone),
            scalePill,
            makePill(dlTxt, dlTone),
            makePill(sourceTxt, sourceTone, formatCheckDateLabel(sch.last_verified))
        );
        return strip;
    }

    const WHATSAPP_SHARE_FOOTER = "Shared via ScholarGO — Making scholarship opportunities easier to discover and understand.";

    function parseIsoYmd(raw) {
        if (typeof raw !== "string") return null;
        const trimmed = raw.trim();
        const m = trimmed.match(/^(\d{4})-(\d{2})-(\d{2})$/);
        if (!m) return null;
        const y = Number(m[1]);
        const mo = Number(m[2]);
        const d = Number(m[3]);
        const dt = new Date(Date.UTC(y, mo - 1, d));
        if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d) {
            return null;
        }
        return trimmed;
    }

    function extractIsoDeadlineDate(item) {
        if (typeof item === "string") return parseIsoYmd(item);
        if (!item || typeof item !== "object") return null;
        const candidates = [
            item.event_date,
            item.application_deadline,
            item.deadline,
            item.listed_date,
            item.recorded_deadline
        ];
        for (const candidate of candidates) {
            const parsed = parseIsoYmd(candidate);
            if (parsed) return parsed;
        }
        return null;
    }

    function resolveSharePortalUrl(item) {
        const official = safeHttpsUrl(
            item?.official_application_url || item?.official_url || item?.official_source_url
        );
        if (official) return official;
        if (typeof window !== "undefined" && window.location && window.location.href) {
            return window.location.href;
        }
        return "https://scholargo.local";
    }

    function formatShareFundingText(item) {
        const rawAmount = typeof item?.amount === "string"
            ? item.amount.replace(/\s+/g, " ").trim()
            : "";
        if (rawAmount) {
            return rawAmount.length > 220 ? `${rawAmount.slice(0, 217)}...` : rawAmount;
        }
        if (item?.funding_type) {
            return String(item.funding_type).replace(/_/g, " ").trim();
        }
        if (String(item?.item_type || "").toLowerCase() === "exam") {
            return "Official Exam Schedule";
        }
        return "See official portal";
    }

    function formatShareDeadlineText(item) {
        const badge = formatDeadlineBadge(item);
        const isoDl = extractIsoDeadlineDate(item);
        const tz = String(
            item?.display_timezone || item?.deadline_timezone || item?.source_timezone || item?.timezone || ""
        ).trim();
        if (isoDl && tz && !badge.includes(tz)) {
            return `${badge} (${tz})`;
        }
        return badge;
    }

    function buildWhatsAppShareUrl(item) {
        const src = item && typeof item === "object" ? item : {};
        const name = String(src.name || "Scholarship Opportunity").replace(/\s+/g, " ").trim() || "Scholarship Opportunity";
        const provider = String(src.provider || src.conducting_body || "Official Provider").replace(/\s+/g, " ").trim() || "Official Provider";
        const fundingText = formatShareFundingText(src);
        const deadlineText = formatShareDeadlineText(src);
        const portalUrl = resolveSharePortalUrl(src);

        const lines = [
            `*${name}*`,
            `Provider: ${provider}`,
            `Funding: ${fundingText}`,
            `Deadline / Cycle: ${deadlineText}`,
            `Official Portal: ${portalUrl}`,
            "",
            WHATSAPP_SHARE_FOOTER
        ];
        return `https://wa.me/?text=${encodeURIComponent(lines.join("\n"))}`;
    }

    function createWhatsAppIconSvg() {
        const svgNs = "http://www.w3.org/2000/svg";
        const svg = document.createElementNS(svgNs, "svg");
        svg.setAttribute("viewBox", "0 0 24 24");
        svg.setAttribute("width", "15");
        svg.setAttribute("height", "15");
        svg.setAttribute("fill", "currentColor");
        svg.setAttribute("aria-hidden", "true");
        svg.setAttribute("focusable", "false");
        const path = document.createElementNS(svgNs, "path");
        path.setAttribute(
            "d",
            "M12.04 2C6.58 2 2.13 6.45 2.13 11.91c0 1.75.46 3.45 1.32 4.95L2 22l5.26-1.38c1.45.79 3.08 1.21 4.78 1.21 5.46 0 9.91-4.45 9.91-9.91S17.5 2 12.04 2zm5.79 14.08c-.24.67-1.42 1.28-1.97 1.36-.5.08-1.15.11-1.86-.12-.43-.14-.98-.32-1.69-.63-2.98-1.29-4.92-4.29-5.07-4.49-.15-.2-1.21-1.61-1.21-3.07 0-1.46.77-2.18 1.04-2.48.27-.3.59-.38.79-.38h.57c.18 0 .43-.07.67.51.24.59.82 2.04.89 2.19.07.15.12.33.02.53-.1.2-.15.33-.3.5-.15.17-.31.38-.44.51-.15.15-.3.31-.13.61.17.3.77 1.27 1.65 2.06 1.13 1.01 2.09 1.32 2.39 1.47.3.15.47.12.64-.08.17-.2.74-.86.94-1.16.2-.3.4-.25.67-.15.27.1 1.73.82 2.02.97.3.15.5.22.57.34.08.12.08.71-.16 1.38z"
        );
        svg.appendChild(path);
        return svg;
    }

    function createWhatsAppShareButton(item, options = {}) {
        const opts = options && typeof options === "object" ? options : {};
        const link = document.createElement("a");
        link.href = buildWhatsAppShareUrl(item);
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        const compact = opts.compact !== false;
        link.className = compact ? "btn-whatsapp btn-sm" : "btn-whatsapp";
        const itemName = String(item?.name || "scholarship").trim() || "scholarship";
        link.setAttribute("aria-label", `Share ${itemName} on WhatsApp`);
        link.title = `Share ${itemName} on WhatsApp`;
        link.append(createWhatsAppIconSvg(), document.createTextNode(opts.label || "Share on WhatsApp"));
        return link;
    }

    function escapeIcsText(value) {
        return String(value || "")
            .replace(/[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]/g, "")
            .replace(/\\/g, "\\\\")
            .replace(/\r\n|\r|\n/g, "\\n")
            .replace(/;/g, "\\;")
            .replace(/,/g, "\\,");
    }

    function utf8ByteLength(str) {
        if (typeof TextEncoder !== "undefined") {
            return new TextEncoder().encode(str).length;
        }
        return unescape(encodeURIComponent(str)).length;
    }

    function foldIcsLine(line) {
        if (utf8ByteLength(line) <= 75) return line;
        const chunks = [];
        let current = "";
        let currentBytes = 0;
        let maxBytes = 75;
        for (const ch of line) {
            const chBytes = utf8ByteLength(ch);
            if (currentBytes + chBytes > maxBytes && current) {
                chunks.push(current);
                current = ` ${ch}`;
                currentBytes = 1 + chBytes;
                maxBytes = 75;
            } else {
                current += ch;
                currentBytes += chBytes;
            }
        }
        if (current) chunks.push(current);
        return chunks.join("\r\n");
    }

    function formatUtcIcsStamp(dateObj = new Date()) {
        const d = dateObj instanceof Date && !Number.isNaN(dateObj.getTime()) ? dateObj : new Date();
        const pad2 = (n) => String(n).padStart(2, "0");
        return `${d.getUTCFullYear()}${pad2(d.getUTCMonth() + 1)}${pad2(d.getUTCDate())}T${pad2(d.getUTCHours())}${pad2(d.getUTCMinutes())}${pad2(d.getUTCSeconds())}Z`;
    }

    function buildDeadlineIcsContent(item) {
        const isoDate = extractIsoDeadlineDate(item);
        if (!isoDate) return null;

        const [yStr, mStr, dStr] = isoDate.split("-");
        const y = Number(yStr);
        const m = Number(mStr);
        const d = Number(dStr);
        const compactStart = `${yStr}${mStr}${dStr}`;
        const nextDay = new Date(Date.UTC(y, m - 1, d + 1));
        const compactEnd = `${nextDay.getUTCFullYear()}${String(nextDay.getUTCMonth() + 1).padStart(2, "0")}${String(nextDay.getUTCDate()).padStart(2, "0")}`;

        const src = item && typeof item === "object" ? item : {};
        const name = String(src.name || "Scholarship Deadline").trim() || "Scholarship Deadline";
        const provider = String(src.provider || src.conducting_body || "Official Provider").trim() || "Official Provider";
        const isExam = String(src.item_type || "").toLowerCase() === "exam";
        const kind = (String(src.item_type || "scholarship").replace(/[^a-z0-9_-]/gi, "").toLowerCase()) || "scholarship";
        const rawId = src.target_id ?? src.scholarship_id ?? src.id ?? src.code ?? src.scheme_code ?? name;
        const slugId = String(rawId).toLowerCase().replace(/[^a-z0-9._-]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 48) || "item";
        const uid = `scholargo-${kind}-${slugId}-${compactStart}@scholargo.local`;

        const summary = `${name} — ${isExam ? "Exam Date" : "Application Deadline"}`;
        const officialUrl = safeHttpsUrl(src.official_application_url || src.official_url || src.official_source_url);
        const pageFallback = (typeof window !== "undefined" && window.location && /^https?:\/\//i.test(window.location.href))
            ? window.location.href
            : "";
        const eventUrl = officialUrl || pageFallback;

        const descParts = [
            `Provider: ${provider}`,
            `Funding: ${formatShareFundingText(src)}`,
            `Deadline / Cycle: ${formatShareDeadlineText(src)}`
        ];
        if (!isItemDateVerified(src)) {
            descParts.push("Verification Note: Listed date is unverified — confirm exact cutoff on the official provider portal.");
        }
        if (officialUrl) {
            descParts.push(`Official Portal: ${officialUrl}`);
        }
        descParts.push(WHATSAPP_SHARE_FOOTER);

        const lines = [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//ScholarGO//Scholarship Deadlines//EN",
            "CALSCALE:GREGORIAN",
            "METHOD:PUBLISH",
            "BEGIN:VEVENT",
            `UID:${uid}`,
            `DTSTAMP:${formatUtcIcsStamp()}`,
            `DTSTART;VALUE=DATE:${compactStart}`,
            `DTEND;VALUE=DATE:${compactEnd}`,
            `SUMMARY:${escapeIcsText(summary)}`,
            `DESCRIPTION:${escapeIcsText(descParts.join("\n"))}`
        ];
        if (eventUrl) {
            lines.push(`URL:${eventUrl}`);
        }
        lines.push(
            "BEGIN:VALARM",
            "ACTION:DISPLAY",
            `DESCRIPTION:${escapeIcsText(`Reminder (3 days left): ${name}`)}`,
            "TRIGGER:-P3D",
            "END:VALARM",
            "END:VEVENT",
            "END:VCALENDAR"
        );

        return `${lines.map(foldIcsLine).join("\r\n")}\r\n`;
    }

    function downloadDeadlineIcs(item) {
        const content = buildDeadlineIcsContent(item);
        const isoDate = extractIsoDeadlineDate(item);
        if (!content || !isoDate) return false;

        const rawName = (item && typeof item === "object" ? item.name : "") || "scholargo-deadline";
        const slug = String(rawName)
            .toLowerCase()
            .replace(/[^a-z0-9]+/g, "-")
            .replace(/^-+|-+$/g, "")
            .slice(0, 60) || "scholargo-deadline";
        const filename = `${slug}-${isoDate}.ics`;

        const blob = new Blob([content], { type: "text/calendar;charset=utf-8" });
        const blobUrl = URL.createObjectURL(blob);
        const anchor = document.createElement("a");
        anchor.href = blobUrl;
        anchor.download = filename;
        anchor.style.display = "none";
        document.body.appendChild(anchor);
        anchor.click();
        anchor.remove();
        window.setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
        return true;
    }

    function createCalendarExportButton(item, options = {}) {
        const isoDate = extractIsoDeadlineDate(item);
        if (!isoDate) return null;

        const opts = options && typeof options === "object" ? options : {};
        const inline = opts.inline !== false;
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = inline ? "btn-ics btn-ics-inline" : "btn-ics btn-sm";
        const label = opts.label || "+ .ics";
        btn.textContent = label;
        const itemName = String(item?.name || "deadline").trim() || "deadline";
        btn.title = `Download calendar reminder (.ics) for ${isoDate}`;
        btn.setAttribute("aria-label", `Export ${itemName} deadline (${isoDate}) as .ics calendar event`);
        let resetTimer = null;
        btn.addEventListener("click", (e) => {
            e.stopPropagation();
            const ok = downloadDeadlineIcs(item);
            if (ok) {
                if (resetTimer !== null) {
                    window.clearTimeout(resetTimer);
                }
                btn.textContent = ".ics ✓";
                btn.classList.add("is-exported");
                resetTimer = window.setTimeout(() => {
                    resetTimer = null;
                    btn.textContent = label;
                    btn.classList.remove("is-exported");
                }, 1600);
            }
            if (typeof opts.onExport === "function") {
                opts.onExport(ok, item);
            }
        });
        return btn;
    }

    window.ScholarGoApi = {
        request: apiRequest,
        getCsrfToken: fetchCsrfToken,
        setCsrfToken: (token) => { csrfToken = token || null; },
        safeHttpsUrl,
        formatCheckDateLabel,
        formatApplicationStatusNotice,
        formatCycleStatusLabel,
        formatDeadlineBadge,
        formatAvailabilityText,
        formatGradingScaleLabel,
        buildEligibilityXrayStrip,
        isRollingCycle,
        computeDaysRemaining,
        buildWhatsAppShareUrl,
        createWhatsAppShareButton,
        extractIsoDeadlineDate,
        buildDeadlineIcsContent,
        downloadDeadlineIcs,
        createCalendarExportButton,
        getCompareIds,
        saveCompareIds,
        toggleCompareId,
        clearCompareIds: () => saveCompareIds([]),
        maxCompareItems: MAX_COMPARE_ITEMS
    };

    window.ScholarGoAuth = {
        ready: () => initAuth(),
        refresh: () => {
            authPromise = fetchAuthState();
            return authPromise;
        },
        getUser: () => currentUser,
        getStatus: () => authStatus,
        logout
    };

    function ensureSharedFooterLogo() {
        const footerInner = document.querySelector("body > footer .footer-inner");
        if (!footerInner) return;
        if (!footerInner.querySelector(".footer-brand-logo")) {
            const brandWrap = document.createElement("a");
            brandWrap.href = config.pageHref("index.html");
            brandWrap.className = "footer-brand-link";
            brandWrap.setAttribute("aria-label", "ScholarGo Home");

            const img = document.createElement("img");
            img.src = brandLogoSrc();
            img.alt = "ScholarGo";
            img.className = "footer-brand-logo";
            img.loading = "lazy";
            img.decoding = "async";
            brandWrap.appendChild(img);

            const firstChild = footerInner.firstElementChild;
            if (firstChild && firstChild.tagName === "DIV" && !firstChild.classList.contains("footer-links")) {
                firstChild.prepend(brandWrap);
            } else {
                const copyWrap = document.createElement("div");
                copyWrap.className = "footer-brand-block";
                const noteP = footerInner.querySelector("p");
                copyWrap.appendChild(brandWrap);
                if (noteP) {
                    copyWrap.appendChild(noteP);
                }
                footerInner.prepend(copyWrap);
            }
        }
        ensureSharedFooterLinks();
    }

    function ensureSharedFooterLinks() {
        const footerLinks = document.querySelector("body > footer .footer-links");
        if (!footerLinks) return;

        const requiredFooterLinks = [
            { file: "about.html", label: "About & Memorial" },
            { file: "donate.html", label: "Donate (Demo)" }
        ];

        requiredFooterLinks.forEach((item) => {
            const hasLink = Array.from(footerLinks.querySelectorAll("a")).some((a) =>
                String(a.getAttribute("href") || "").toLowerCase().includes(item.file)
            );
            if (!hasLink) {
                const a = document.createElement("a");
                a.href = config.pageHref(item.file);
                a.textContent = item.label;
                footerLinks.appendChild(a);
            }
        });

        const footerInner = document.querySelector("body > footer .footer-inner");
        if (footerInner && !footerInner.querySelector(".footer-contact-link")) {
            const noteP = footerInner.querySelector(".footer-note-primary") || footerInner.querySelector("p");
            if (noteP) {
                const sep = document.createElement("span");
                sep.className = "footer-contact-sep";
                sep.setAttribute("aria-hidden", "true");
                sep.textContent = " • ";

                const wrap = document.createElement("span");
                wrap.className = "footer-contact-inline";
                wrap.appendChild(document.createTextNode("Contact: "));

                const mailLink = document.createElement("a");
                mailLink.href = "https://mail.google.com/mail/?view=cm&fs=1&to=diccis75@gmail.com";
                mailLink.target = "_blank";
                mailLink.rel = "noopener noreferrer";
                mailLink.className = "footer-contact-link";
                mailLink.textContent = "diccis75@gmail.com";

                wrap.appendChild(mailLink);
                noteP.append(sep, wrap);
            }
        }
    }

    document.addEventListener("DOMContentLoaded", () => {
        const accountSlot = ensureSharedHeaderStructure();
        ensureSharedFooterLogo();
        renderAccountSlot(accountSlot);
        initAuth().then(() => {
            if (!csrfToken) {
                fetchCsrfToken();
            }
        });
    });
})();
