// ==========================================
// SCHOLARGO — ACCOUNT DASHBOARD, CONNECTED PROVIDERS & PREFERENCES
// ==========================================

document.addEventListener("DOMContentLoaded", () => {
    const config = window.ScholarGoConfig;
    const globalBanner = document.getElementById("accountGlobalStatus");
    const authGatewaySection = document.getElementById("authGatewaySection");
    const signedInContainer = document.getElementById("signedInContainer");
    const connectedListEl = document.getElementById("connectedProvidersList");
    const connectedStatusEl = document.getElementById("connectedProvidersStatus");

    const profileConsentToggle = document.getElementById("profileConsentToggle");
    const historyConsentToggle = document.getElementById("historyConsentToggle");
    const consentFeedback = document.getElementById("consentFeedback");
    const editorSection = document.getElementById("savedProfileEditorSection");
    const accountProfileForm = document.getElementById("accountProfileForm");

    let cachedProviders = [];

    function showGlobalBanner(msg, variant = "is-info") {
        if (!globalBanner) return;
        if (!msg) {
            globalBanner.hidden = true;
            return;
        }
        globalBanner.className = `notice-banner ${variant}`;
        globalBanner.textContent = msg;
        globalBanner.hidden = false;
    }

    function handleOAuthRedirectParams() {
        const params = new URLSearchParams(window.location.search);
        const oauthLogin = params.get("oauth_login") || params.get("google_login");
        const linkedProvider = params.get("linked");
        const provParam = (params.get("provider") || "").trim();
        const errCode = params.get("auth_error");
        const provLabel = provParam ? `${provParam.charAt(0).toUpperCase()}${provParam.slice(1)}` : "Social";

        if (linkedProvider) {
            const label = `${linkedProvider.charAt(0).toUpperCase()}${linkedProvider.slice(1)}`;
            showGlobalBanner(`${label} has been connected to your ScholarGo account.`, "is-ok");
        } else if (oauthLogin === "success") {
            showGlobalBanner(`Signed in with ${provLabel} successfully.`, "is-ok");
        } else if (oauthLogin === "linked") {
            showGlobalBanner(`${provLabel} Sign-In has been linked to your ScholarGo account.`, "is-ok");
        } else if (errCode) {
            const msgMap = {
                identity_already_linked: `That ${provLabel} account is already connected to a different ScholarGo account.`,
                invalid_state: "Your social linking session expired or mismatched. Please try again.",
                unverified_email: `${provLabel} account email must be verified to link.`,
                invalid_token: `${provLabel} authentication verification failed.`
            };
            showGlobalBanner(msgMap[errCode] || `Account notice: ${errCode}`, "is-err");
        }
    }

    async function loadCountriesAndTimezones() {
        try {
            const resp = await window.ScholarGoApi.request("/countries");
            const data = await resp.json().catch(() => ({}));
            const countries = Array.isArray(data.countries) ? data.countries : [];
            const currencies = Array.isArray(data.currencies) ? data.currencies : [];
            const timezones = Array.isArray(data.common_timezones) ? data.common_timezones : ["Asia/Kolkata", "UTC"];

            ["profCitizenship", "profResidence", "profDestination"].forEach((id) => {
                const sel = document.getElementById(id);
                if (!sel) return;
                countries.forEach((c) => {
                    const opt = document.createElement("option");
                    opt.value = c.code;
                    opt.textContent = `${c.name} (${c.code})`;
                    sel.appendChild(opt);
                });
            });

            const curSel = document.getElementById("profIncomeCurrency");
            if (curSel) {
                currencies.forEach((c) => {
                    const opt = document.createElement("option");
                    opt.value = c.code;
                    opt.textContent = `${c.code} — ${c.name}`;
                    curSel.appendChild(opt);
                });
            }

            const tzSel = document.getElementById("prefTimezone");
            if (tzSel) {
                tzSel.replaceChildren();
                const detected = Intl.DateTimeFormat().resolvedOptions().timeZone;
                const allZones = detected && !timezones.includes(detected) ? [detected, ...timezones] : timezones;
                allZones.forEach((tz) => {
                    const opt = document.createElement("option");
                    opt.value = tz;
                    opt.textContent = tz;
                    tzSel.appendChild(opt);
                });
            }
        } catch {
            // Non-blocking taxonomy fallback
        }
    }

    async function fetchProvidersMetadata() {
        try {
            const resp = await window.ScholarGoApi.request("/auth/providers");
            const data = await resp.json().catch(() => ({}));
            if (resp.ok && Array.isArray(data.providers)) {
                cachedProviders = data.providers;
            }
        } catch {
            // Non-blocking fallback
        }
    }

    function renderConnectedProviders(user) {
        if (!connectedListEl || !user) return;
        connectedListEl.replaceChildren();

        const providers = cachedProviders.length
            ? cachedProviders
            : [
                { id: "google", name: "Google", enabled: false, configured_hint: "GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET" },
                { id: "github", name: "GitHub", enabled: false, configured_hint: "GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET" },
                { id: "discord", name: "Discord", enabled: false, configured_hint: "DISCORD_CLIENT_ID and DISCORD_CLIENT_SECRET" }
            ];

        const linkedList = Array.isArray(user.linked_providers) ? user.linked_providers : [];
        const hasPassword = Boolean(user.has_password);

        providers.forEach((prov) => {
            const isLinked = linkedList.includes(prov.id);
            const row = document.createElement("div");
            row.className = "connected-provider-row";

            const info = document.createElement("div");
            info.className = "connected-provider-info";

            const nameEl = document.createElement("strong");
            nameEl.textContent = prov.name;

            const badge = document.createElement("span");
            badge.className = isLinked
                ? "badge badge-ok"
                : "badge badge-neutral";
            badge.textContent = isLinked
                ? "Connected"
                : (prov.enabled ? "Not connected" : "Local setup");

            info.append(nameEl, badge);

            const actionWrap = document.createElement("div");
            actionWrap.className = "connected-provider-actions";

            if (isLinked) {
                const otherLinkedCount = linkedList.filter((p) => p !== prov.id).length;
                const isOnlyMethod = !hasPassword && otherLinkedCount === 0;
                const disconnectBtn = document.createElement("button");
                disconnectBtn.type = "button";
                disconnectBtn.className = "btn-danger btn-sm";
                disconnectBtn.textContent = "Disconnect";
                if (isOnlyMethod) {
                    disconnectBtn.title = "Cannot disconnect your only sign-in method.";
                }
                disconnectBtn.addEventListener("click", async () => {
                    disconnectBtn.disabled = true;
                    if (connectedStatusEl) connectedStatusEl.textContent = `Disconnecting ${prov.name}...`;
                    try {
                        const resp = await window.ScholarGoApi.request(`/auth/identities/${encodeURIComponent(prov.id)}`, {
                            method: "DELETE"
                        });
                        const data = await resp.json().catch(() => ({}));
                        if (resp.ok) {
                            if (connectedStatusEl) connectedStatusEl.textContent = data.message || `${prov.name} disconnected.`;
                            await window.ScholarGoAuth.refresh();
                        } else {
                            if (connectedStatusEl) connectedStatusEl.textContent = data.message || `Could not disconnect ${prov.name}.`;
                            disconnectBtn.disabled = false;
                        }
                    } catch {
                        if (connectedStatusEl) connectedStatusEl.textContent = `Network error disconnecting ${prov.name}.`;
                        disconnectBtn.disabled = false;
                    }
                });
                actionWrap.appendChild(disconnectBtn);
            } else {
                const connectBtn = document.createElement("button");
                connectBtn.type = "button";
                connectBtn.className = "secondary-btn btn-sm";
                connectBtn.textContent = "Connect";
                connectBtn.addEventListener("click", () => {
                    if (!prov.enabled) {
                        if (connectedStatusEl) {
                            connectedStatusEl.textContent = `${prov.name} is not configured on this server (requires ${prov.configured_hint}).`;
                        }
                        return;
                    }
                    window.location.href = `${config.API_BASE}/auth/${encodeURIComponent(prov.id)}/start?mode=link&next=${encodeURIComponent("/pages/account.html")}&origin=account`;
                });
                actionWrap.appendChild(connectBtn);
            }

            row.append(info, actionWrap);
            connectedListEl.appendChild(row);
        });
    }

    async function populateSignedInDashboard(user) {
        if (!user) {
            if (authGatewaySection) authGatewaySection.hidden = false;
            if (signedInContainer) signedInContainer.hidden = true;
            return;
        }

        if (authGatewaySection) authGatewaySection.hidden = true;
        if (signedInContainer) signedInContainer.hidden = false;

        document.getElementById("accountWelcomeHeading").textContent = `${user.full_name} (${user.role})`;
        const linkedText = Array.isArray(user.linked_providers) && user.linked_providers.length
            ? `Connected providers: ${user.has_password ? "Email/Password, " : ""}${user.linked_providers.join(", ")}`
            : "Sign-in method: Email / Password";
        document.getElementById("accountIdentityMeta").textContent = `${user.email} • ${linkedText}`;

        renderConnectedProviders(user);

        const tzSel = document.getElementById("prefTimezone");
        if (tzSel && user.timezone) {
            if (!Array.from(tzSel.options).some((o) => o.value === user.timezone)) {
                const opt = document.createElement("option");
                opt.value = user.timezone;
                opt.textContent = user.timezone;
                tzSel.appendChild(opt);
            }
            tzSel.value = user.timezone;
        }

        try {
            const dashResp = await window.ScholarGoApi.request("/account/dashboard");
            const dash = await dashResp.json().catch(() => ({}));
            if (dashResp.ok && dash.summary) {
                const s = dash.summary;
                document.getElementById("acctSavedCount").textContent = String(s.saved_count || 0);
                document.getElementById("acctTrackedCount").textContent = String(s.tracked_count || 0);
                document.getElementById("acctChecklistCount").textContent = `${s.checklist_completed || 0} / ${s.checklist_total || 0}`;
                document.getElementById("acctRemindersCount").textContent = String(s.active_reminders || 0);
                document.getElementById("acctDueCount").textContent = String(s.due_reminders || 0);
            }
        } catch {
            // Non-blocking
        }

        await loadProfileAndConsent();
    }

    async function loadProfileAndConsent() {
        try {
            const resp = await window.ScholarGoApi.request("/assistant/profile");
            const data = await resp.json().catch(() => ({}));
            if (!resp.ok) return;

            profileConsentToggle.checked = Boolean(data.consent);
            historyConsentToggle.checked = Boolean(data.history_consent);
            editorSection.hidden = !data.consent;

            if (data.consent && data.profile) {
                const p = data.profile;
                const setVal = (id, v) => {
                    const el = document.getElementById(id);
                    if (el) el.value = v !== null && v !== undefined ? String(v) : "";
                };
                setVal("profEducation", p.education);
                setVal("profResidence", p.residence_country);
                setVal("profCitizenship", (p.citizenship_countries || [])[0] || "");
                setVal("profDestination", (p.destination_countries || [])[0] || "");
                setVal("profState", p.state);
                setVal("profCourse", p.course);
                setVal("profGradingScale", p.grading_scale);
                setVal("profPercentage", p.percentage);
                setVal("profPercentile", p.board_percentile);
                setVal("profCgpa", p.cgpa);
                setVal("profGpa4", p.gpa_value);
                setVal("profGate", p.gate_score);
                setVal("profIncomeRupees", p.income_rupees);
                setVal("profIncomeAmount", p.income_amount);
                setVal("profIncomeCurrency", p.income_currency);
            }
        } catch {
            // Non-blocking
        }
    }

    document.getElementById("accountLogoutBtn")?.addEventListener("click", async () => {
        await window.ScholarGoAuth.logout();
        showGlobalBanner("Signed out.", "is-info");
    });

    document.getElementById("savePreferencesBtn")?.addEventListener("click", async () => {
        const timezone = document.getElementById("prefTimezone")?.value || "Asia/Kolkata";
        const feedback = document.getElementById("prefSaveFeedback");
        feedback.textContent = "Saving preferences...";
        try {
            const resp = await window.ScholarGoApi.request("/account/preferences", {
                method: "PUT",
                body: { timezone }
            });
            const data = await resp.json().catch(() => ({}));
            if (resp.ok) {
                feedback.textContent = "Preferences saved.";
            } else {
                feedback.textContent = data.message || "Could not save preferences.";
            }
        } catch {
            feedback.textContent = "Network error saving preferences.";
        }
    });

    profileConsentToggle?.addEventListener("change", async () => {
        const enabled = profileConsentToggle.checked;
        if (!enabled && !window.confirm("Turning OFF profile storage will immediately clear your stored eligibility profile fields. Continue?")) {
            profileConsentToggle.checked = true;
            return;
        }
        try {
            const resp = await window.ScholarGoApi.request("/assistant/consent", {
                method: "POST",
                body: { consent: enabled }
            });
            const data = await resp.json().catch(() => ({}));
            consentFeedback.textContent = data.message || "Consent updated.";
            await loadProfileAndConsent();
        } catch {
            consentFeedback.textContent = "Failed to update profile consent.";
        }
    });

    historyConsentToggle?.addEventListener("change", async () => {
        const enabled = historyConsentToggle.checked;
        try {
            const resp = await window.ScholarGoApi.request("/assistant/consent", {
                method: "POST",
                body: { history_consent: enabled }
            });
            const data = await resp.json().catch(() => ({}));
            consentFeedback.textContent = data.message || "History consent updated.";
        } catch {
            consentFeedback.textContent = "Failed to update history consent.";
        }
    });

    document.getElementById("clearHistoryBtn")?.addEventListener("click", async () => {
        try {
            const resp = await window.ScholarGoApi.request("/assistant/memory", { method: "DELETE" });
            const data = await resp.json().catch(() => ({}));
            consentFeedback.textContent = data.message || "Conversation history cleared.";
        } catch {
            consentFeedback.textContent = "Unable to clear history.";
        }
    });

    document.getElementById("deleteProfileBtn")?.addEventListener("click", async () => {
        try {
            const resp = await window.ScholarGoApi.request("/assistant/profile", { method: "DELETE" });
            const data = await resp.json().catch(() => ({}));
            consentFeedback.textContent = data.message || "Profile details cleared.";
            await loadProfileAndConsent();
        } catch {
            consentFeedback.textContent = "Unable to clear profile.";
        }
    });

    accountProfileForm?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const feedback = document.getElementById("profileSaveFeedback");
        feedback.textContent = "Saving profile...";

        const numOrNull = (id) => {
            const v = (document.getElementById(id)?.value || "").trim();
            return v === "" ? null : Number(v);
        };
        const strOrNull = (id) => {
            const v = (document.getElementById(id)?.value || "").trim();
            return v === "" ? null : v;
        };

        const cit = strOrNull("profCitizenship");
        const dest = strOrNull("profDestination");
        const payload = {
            education: strOrNull("profEducation"),
            citizenship_countries: cit ? [cit] : [],
            residence_country: strOrNull("profResidence"),
            destination_countries: dest ? [dest] : [],
            state: strOrNull("profState"),
            course: strOrNull("profCourse"),
            grading_scale: strOrNull("profGradingScale"),
            percentage: numOrNull("profPercentage"),
            board_percentile: numOrNull("profPercentile"),
            cgpa: numOrNull("profCgpa"),
            gpa_value: numOrNull("profGpa4"),
            gate_score: numOrNull("profGate"),
            income_rupees: numOrNull("profIncomeRupees"),
            income_amount: numOrNull("profIncomeAmount"),
            income_currency: strOrNull("profIncomeCurrency")
        };

        try {
            const resp = await window.ScholarGoApi.request("/assistant/profile", {
                method: "PUT",
                body: payload
            });
            const data = await resp.json().catch(() => ({}));
            feedback.textContent = data.message || (resp.ok ? "Profile updated." : "Validation error.");
            if (resp.ok) populateSignedInDashboard(window.ScholarGoAuth.getUser());
        } catch {
            feedback.textContent = "Network error saving profile.";
        }
    });

    document.getElementById("deleteAccountBtn")?.addEventListener("click", async () => {
        const confirmInput = document.getElementById("deleteAccountConfirmInput");
        const feedback = document.getElementById("deleteAccountFeedback");
        const typed = (confirmInput?.value || "").trim().toUpperCase();
        if (typed !== "DELETE") {
            feedback.textContent = "Type DELETE in the confirmation box before deleting your account.";
            return;
        }
        if (!window.confirm("Are you sure you want to permanently delete your ScholarGo account and all saved data? This cannot be undone.")) {
            return;
        }
        feedback.textContent = "Deleting account and user-owned records...";
        try {
            const resp = await window.ScholarGoApi.request("/account", {
                method: "DELETE",
                body: { confirm: "DELETE" }
            });
            const data = await resp.json().catch(() => ({}));
            if (resp.ok) {
                if (confirmInput) confirmInput.value = "";
                showGlobalBanner(data.message || "Your account and data have been permanently deleted.", "is-ok");
                await window.ScholarGoAuth.refresh();
            } else {
                feedback.textContent = data.message || "Unable to delete account.";
            }
        } catch {
            feedback.textContent = "Network error while deleting account.";
        }
    });

    document.addEventListener("scholargo:auth-changed", (event) => {
        populateSignedInDashboard(event.detail?.user || null);
    });

    handleOAuthRedirectParams();
    loadCountriesAndTimezones();
    Promise.all([
        fetchProvidersMetadata(),
        window.ScholarGoAuth ? window.ScholarGoAuth.ready() : Promise.resolve(null)
    ]).then(([, state]) => {
        populateSignedInDashboard(state?.user || null);
    });
});
