// ==========================================
// SCHOLARGO — DEDICATED AUTHENTICATION & MULTI-PROVIDER SOCIAL PORTAL
// Shared by pages/login.html and pages/signup.html
// ==========================================

(function () {
    "use strict";

    const SVG_NS = "http://www.w3.org/2000/svg";

    const FALLBACK_PROVIDERS = [
        { id: "google", name: "Google", enabled: false, configured_hint: "GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET" },
        { id: "github", name: "GitHub", enabled: false, configured_hint: "GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET" },
        { id: "discord", name: "Discord", enabled: false, configured_hint: "DISCORD_CLIENT_ID and DISCORD_CLIENT_SECRET" }
    ];

    const PROVIDER_ICONS = {
        google: [
            { tag: "path", d: "M21.8 12.2c0-.7-.1-1.4-.2-2H12v3.8h5.5a4.7 4.7 0 0 1-2 3.1v2.6h3.3c1.9-1.8 3-4.4 3-7.5z", fill: "#A5A9FF" },
            { tag: "path", d: "M12 22c2.7 0 5-.9 6.7-2.4l-3.3-2.6c-.9.6-2.1 1-3.4 1-2.6 0-4.9-1.8-5.7-4.2H2.9v2.7A10 10 0 0 0 12 22z", fill: "#F1F2FA" },
            { tag: "path", d: "M6.3 13.8a6 6 0 0 1 0-3.6V7.5H2.9a10 10 0 0 0 0 9l3.4-2.7z", fill: "#5265D9" },
            { tag: "path", d: "M12 6c1.5 0 2.8.5 3.8 1.5l2.9-2.9A10 10 0 0 0 2.9 7.5l3.4 2.7C7.1 7.8 9.4 6 12 6z", fill: "#C8CCE6" }
        ],
        github: [
            { tag: "path", d: "M12 2a10 10 0 0 0-3.2 19.5c.5.1.7-.2.7-.5v-1.7c-2.8.6-3.4-1.2-3.4-1.2-.5-1.1-1.1-1.4-1.1-1.4-.9-.6.1-.6.1-.6 1 .1 1.5 1 1.5 1 .9 1.5 2.3 1.1 2.9.8.1-.7.4-1.1.7-1.4-2.2-.2-4.6-1.1-4.6-5a3.9 3.9 0 0 1 1-2.7 3.6 3.6 0 0 1 .1-2.7s.8-.3 2.8 1a9.5 9.5 0 0 1 5 0c2-1.3 2.8-1 2.8-1 .5 1.3.2 2.2.1 2.7a3.9 3.9 0 0 1 1 2.7c0 3.9-2.4 4.8-4.6 5 .4.3.7.9.7 1.9V21c0 .3.2.6.7.5A10 10 0 0 0 12 2z", fill: "currentColor" }
        ],
        discord: [
            { tag: "path", d: "M19.5 6.4A15.8 15.8 0 0 0 15.6 5l-.2.4a14 14 0 0 1 3.4 1.4 11.4 11.4 0 0 0-13.6 0A14 14 0 0 1 8.6 5.4L8.4 5a15.8 15.8 0 0 0-3.9 1.4C2 10.2 1.3 13.9 1.6 17.5a16 16 0 0 0 4.8 2.4l1-1.6a10 10 0 0 1-1.6-.8l.4-.3a11.3 11.3 0 0 0 11.6 0l.4.3a10 10 0 0 1-1.6.8l1 1.6a16 16 0 0 0 4.8-2.4c.4-4.2-.7-7.9-2.9-11.1zM9.2 15.1c-1 0-1.8-.9-1.8-2s.8-2 1.8-2 1.8.9 1.8 2-.8 2-1.8 2zm5.6 0c-1 0-1.8-.9-1.8-2s.8-2 1.8-2 1.8.9 1.8 2-.8 2-1.8 2z", fill: "currentColor" }
        ]
    };

    function buildProviderIcon(providerId) {
        const svg = document.createElementNS(SVG_NS, "svg");
        svg.setAttribute("viewBox", "0 0 24 24");
        svg.setAttribute("width", "18");
        svg.setAttribute("height", "18");
        svg.setAttribute("aria-hidden", "true");
        svg.classList.add("social-provider-icon");

        const shapes = PROVIDER_ICONS[providerId] || [];
        shapes.forEach((shape) => {
            const el = document.createElementNS(SVG_NS, shape.tag);
            Object.entries(shape).forEach(([k, v]) => {
                if (k !== "tag") el.setAttribute(k, v);
            });
            svg.appendChild(el);
        });
        return svg;
    }

    function safeNextPath(rawNext) {
        const cleaned = typeof rawNext === "string" ? rawNext.trim() : "";
        if (!cleaned.startsWith("/") || cleaned.startsWith("//") || cleaned.includes("\\")) {
            return "/pages/account.html";
        }
        if (/^[a-zA-Z][a-zA-Z0-9+.-]*:/.test(cleaned)) {
            return "/pages/account.html";
        }
        return cleaned;
    }

    function redirectToSafeTarget(nextPath) {
        const target = safeNextPath(nextPath);
        if (target.startsWith("/pages/")) {
            window.location.href = target.replace(/^\/pages\//, "");
            return;
        }
        if (target === "/" || target === "/index.html") {
            window.location.href = "../index.html";
            return;
        }
        window.location.href = target;
    }

    function evaluatePasswordStrength(pw) {
        if (!pw) {
            return { score: 0, label: "Use at least 10 characters with letters, numbers, or symbols.", cls: "" };
        }
        let score = 0;
        if (pw.length >= 10) score += 1;
        if (pw.length >= 14) score += 1;
        if (/[a-z]/.test(pw) && /[A-Z]/.test(pw)) score += 1;
        if (/\d/.test(pw) || /[^A-Za-z0-9]/.test(pw)) score += 1;

        if (pw.length < 10) {
            return { score: 1, label: `Need ${10 - pw.length} more character(s) (minimum 10).`, cls: "is-weak" };
        }
        if (score <= 2) {
            return { score: 2, label: "Fair — add uppercase letters, numbers, or symbols to strengthen.", cls: "is-fair" };
        }
        if (score === 3) {
            return { score: 3, label: "Good password strength.", cls: "is-good" };
        }
        return { score: 4, label: "Strong password.", cls: "is-strong" };
    }

    document.addEventListener("DOMContentLoaded", () => {
        const config = window.ScholarGoConfig;
        const pageKind = document.body.dataset.authPage || "login";
        const params = new URLSearchParams(window.location.search);
        const nextPath = safeNextPath(params.get("next"));

        const globalBanner = document.getElementById("authGlobalStatus");
        const socialGrid = document.getElementById("socialAuthGrid");
        const socialStatus = document.getElementById("socialProviderStatus");
        const oauthLinkCard = document.getElementById("oauthLinkCard");
        const oauthLinkForm = document.getElementById("oauthLinkForm");

        let pendingLinkProvider = null;

        function showBanner(msg, variant = "is-info") {
            if (!globalBanner) return;
            if (!msg) {
                globalBanner.hidden = true;
                return;
            }
            globalBanner.className = `notice-banner ${variant}`;
            globalBanner.textContent = msg;
            globalBanner.hidden = false;
        }

        // Preserve ?next= when toggling between Login and Sign Up
        const toSignup = document.getElementById("switchToSignupLink");
        const toLogin = document.getElementById("switchToLoginLink");
        if (params.get("next")) {
            const q = `?next=${encodeURIComponent(nextPath)}`;
            if (toSignup) toSignup.href = `signup.html${q}`;
            if (toLogin) toLogin.href = `login.html${q}`;
        }

        // Show/hide password toggles
        document.querySelectorAll("[data-toggle-password]").forEach((btn) => {
            btn.addEventListener("click", () => {
                const targetId = btn.getAttribute("data-toggle-password");
                const input = targetId ? document.getElementById(targetId) : null;
                if (!input) return;
                const willShow = input.type === "password";
                input.type = willShow ? "text" : "password";
                btn.textContent = willShow ? "Hide" : "Show";
                btn.setAttribute("aria-pressed", String(willShow));
                btn.setAttribute("aria-label", willShow ? "Hide password" : "Show password");
            });
        });

        // Password strength indicator on Sign Up
        const regPwInput = document.getElementById("registerPassword");
        const strengthFill = document.getElementById("passwordStrengthFill");
        const strengthLabel = document.getElementById("passwordStrengthLabel");
        if (regPwInput && strengthFill && strengthLabel) {
            regPwInput.addEventListener("input", () => {
                const res = evaluatePasswordStrength(regPwInput.value);
                strengthFill.className = `password-strength-fill${res.cls ? ` ${res.cls}` : ""}`;
                strengthFill.style.width = `${res.score * 25}%`;
                strengthLabel.textContent = res.label;
            });
        }

        // Parse redirect notices from OAuth callbacks
        const errCode = params.get("auth_error");
        const errProvider = (params.get("provider") || "").trim();
        if (errCode) {
            const provName = errProvider ? `${errProvider.charAt(0).toUpperCase()}${errProvider.slice(1)}` : "Social";
            if (errCode.endsWith("_unavailable")) {
                if (socialStatus) {
                    socialStatus.textContent = `${provName} sign-in can be enabled with server OAuth credentials in backend/.env.`;
                }
            } else if (errCode.endsWith("_cancelled")) {
                showBanner(`${provName} sign-in was cancelled before completion.`, "is-warn");
            } else if (errCode === "invalid_state") {
                showBanner("Your social sign-in session expired or mismatched. Please try again.", "is-err");
            } else if (errCode === "unverified_email") {
                showBanner(`${provName} account email must be verified before signing in to ScholarGo.`, "is-err");
            } else {
                showBanner(`Sign-in notice: ${errCode}`, "is-err");
            }
        }

        function renderSocialGrid(providers) {
            if (!socialGrid) return;
            socialGrid.replaceChildren();
            const list = Array.isArray(providers) && providers.length ? providers : FALLBACK_PROVIDERS;

            list.forEach((prov) => {
                const btn = document.createElement("button");
                btn.type = "button";
                btn.className = `social-auth-btn${prov.enabled ? " is-configured" : " is-unconfigured"}`;
                btn.dataset.provider = prov.id;
                if (!prov.enabled) {
                    btn.title = `Configure ${prov.configured_hint || prov.name} on backend to enable`;
                }

                const left = document.createElement("span");
                left.className = "social-btn-main";
                left.appendChild(buildProviderIcon(prov.id));

                const nameSpan = document.createElement("span");
                nameSpan.className = "social-btn-label";
                nameSpan.textContent = prov.name;
                left.appendChild(nameSpan);

                btn.appendChild(left);

                if (!prov.enabled) {
                    const badge = document.createElement("span");
                    badge.className = "social-setup-badge";
                    badge.textContent = "Local";
                    btn.appendChild(badge);
                }

                btn.addEventListener("click", () => {
                    if (!prov.enabled) {
                        if (socialStatus) {
                            socialStatus.textContent = `${prov.name} social sign-in can be enabled via ${prov.configured_hint} in backend/.env; email and password sign-in works right away.`;
                        }
                        return;
                    }
                    const origin = pageKind === "signup" ? "signup" : "login";
                    window.location.href = `${config.API_BASE}/auth/${encodeURIComponent(prov.id)}/start?next=${encodeURIComponent(nextPath)}&origin=${origin}`;
                });

                socialGrid.appendChild(btn);
            });
        }

        async function loadAuthProviders() {
            renderSocialGrid(FALLBACK_PROVIDERS);
            try {
                const resp = await window.ScholarGoApi.request(`/auth/providers?next=${encodeURIComponent(nextPath)}`);
                const data = await resp.json().catch(() => ({}));
                if (!resp.ok) return;

                if (Array.isArray(data.providers) && data.providers.length) {
                    renderSocialGrid(data.providers);
                }

                const pendingLink = data.pending_oauth_link || (data.pending_google_link ? {
                    provider: "google",
                    provider_name: "Google",
                    email: data.pending_google_link.email,
                    full_name: data.pending_google_link.full_name
                } : null);

                if (pendingLink && oauthLinkCard) {
                    pendingLinkProvider = pendingLink.provider;
                    const info = document.getElementById("oauthLinkInfo");
                    const heading = document.getElementById("oauthLinkHeading");
                    if (heading) heading.textContent = `Confirm Password to Link ${pendingLink.provider_name}`;
                    if (info) {
                        info.textContent = `An existing ScholarGo account matches ${pendingLink.email}. Enter your ScholarGo password once to securely link ${pendingLink.provider_name}.`;
                    }
                    oauthLinkCard.hidden = false;
                } else if (oauthLinkCard) {
                    oauthLinkCard.hidden = true;
                }

            } catch {
                if (socialStatus) {
                    socialStatus.textContent = "Unable to check social provider configuration right now.";
                }
            }
        }

        // Email + Password Login
        document.getElementById("loginForm")?.addEventListener("submit", async (e) => {
            e.preventDefault();
            const email = (document.getElementById("loginEmail")?.value || "").trim();
            const password = document.getElementById("loginPassword")?.value || "";
            const feedback = document.getElementById("loginFeedback");
            const btn = document.getElementById("loginSubmitBtn");

            if (!email || !password) {
                if (feedback) feedback.textContent = "Enter both your email address and password.";
                return;
            }
            if (btn) btn.disabled = true;
            if (feedback) feedback.textContent = "Signing in...";

            try {
                const resp = await window.ScholarGoApi.request("/login", {
                    method: "POST",
                    body: { email, password }
                });
                const data = await resp.json().catch(() => ({}));
                if (resp.ok) {
                    if (data.csrf_token) window.ScholarGoApi.setCsrfToken(data.csrf_token);
                    if (feedback) feedback.textContent = "Signed in! Redirecting...";
                    await window.ScholarGoAuth?.refresh();
                    redirectToSafeTarget(nextPath);
                } else {
                    if (feedback) feedback.textContent = data.message || "Incorrect email or password.";
                    showBanner(data.message || "Unable to sign in.", "is-err");
                }
            } catch {
                if (feedback) feedback.textContent = "Network error while signing in.";
            } finally {
                if (btn) btn.disabled = false;
            }
        });

        // Email + Password Registration
        document.getElementById("registerForm")?.addEventListener("submit", async (e) => {
            e.preventDefault();
            const full_name = (document.getElementById("registerName")?.value || "").trim();
            const email = (document.getElementById("registerEmail")?.value || "").trim();
            const password = document.getElementById("registerPassword")?.value || "";
            const confirmPw = document.getElementById("registerConfirmPassword")?.value || "";
            const feedback = document.getElementById("registerFeedback");
            const btn = document.getElementById("registerSubmitBtn");

            if (full_name.length < 2) {
                if (feedback) feedback.textContent = "Enter your full name (at least 2 characters).";
                return;
            }
            if (!email.includes("@")) {
                if (feedback) feedback.textContent = "Enter a valid email address.";
                return;
            }
            if (password.length < 10) {
                if (feedback) feedback.textContent = "Password must contain at least 10 characters.";
                return;
            }
            if (password !== confirmPw) {
                if (feedback) feedback.textContent = "Passwords do not match.";
                return;
            }

            if (btn) btn.disabled = true;
            if (feedback) feedback.textContent = "Creating account...";

            try {
                const resp = await window.ScholarGoApi.request("/register", {
                    method: "POST",
                    body: { full_name, email, password }
                });
                const data = await resp.json().catch(() => ({}));
                if (resp.ok) {
                    if (data.csrf_token) window.ScholarGoApi.setCsrfToken(data.csrf_token);
                    if (feedback) feedback.textContent = "Account created! Redirecting...";
                    await window.ScholarGoAuth?.refresh();
                    redirectToSafeTarget(nextPath);
                } else {
                    if (feedback) feedback.textContent = data.message || "Could not create account.";
                    showBanner(data.message || "Could not create account.", "is-err");
                }
            } catch {
                if (feedback) feedback.textContent = "Network error during registration.";
            } finally {
                if (btn) btn.disabled = false;
            }
        });

        // Pending Password-Verified OAuth Linking
        oauthLinkForm?.addEventListener("submit", async (e) => {
            e.preventDefault();
            const password = document.getElementById("oauthLinkPassword")?.value || "";
            const feedback = document.getElementById("oauthLinkFeedback");
            const provider = pendingLinkProvider || params.get("link_provider") || "google";
            if (!password) {
                if (feedback) feedback.textContent = "Enter your existing ScholarGo password.";
                return;
            }
            if (feedback) feedback.textContent = "Verifying password...";
            try {
                const resp = await window.ScholarGoApi.request(`/auth/${encodeURIComponent(provider)}/link`, {
                    method: "POST",
                    body: { password }
                });
                const data = await resp.json().catch(() => ({}));
                if (resp.ok) {
                    if (data.csrf_token) window.ScholarGoApi.setCsrfToken(data.csrf_token);
                    if (oauthLinkCard) oauthLinkCard.hidden = true;
                    showBanner(data.message || "Account linked and signed in.", "is-ok");
                    await window.ScholarGoAuth?.refresh();
                    redirectToSafeTarget(data.next || nextPath);
                } else {
                    if (feedback) feedback.textContent = data.message || "Password verification failed.";
                }
            } catch {
                if (feedback) feedback.textContent = "Network error while linking account.";
            }
        });


        loadAuthProviders();
        if (window.ScholarGoAuth) {
            window.ScholarGoAuth.ready().then((state) => {
                if (state?.user) {
                    redirectToSafeTarget(nextPath);
                }
            });
        }
    });
})();
