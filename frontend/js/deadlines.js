// ==========================================
// SCHOLARGO — TIMEZONE-AWARE DEADLINES & IN-APP REMINDERS
// ==========================================

document.addEventListener("DOMContentLoaded", () => {
    const tzSelect = document.getElementById("displayTimezoneSelect");
    const typeFilter = document.getElementById("dlTypeFilter");
    const statusFilter = document.getElementById("dlStatusFilter");
    const gridEl = document.getElementById("deadlinesGrid");
    const remindersEl = document.getElementById("remindersContainer");

    const modalBackdrop = document.getElementById("reminderModalBackdrop");
    const modalTitle = document.getElementById("reminderModalTitle");
    const modalClose = document.getElementById("reminderModalClose");
    const reminderForm = document.getElementById("reminderForm");
    const remDateTime = document.getElementById("remDateTimeInput");
    const remTz = document.getElementById("remTzSelect");
    const remNote = document.getElementById("remNoteInput");
    const remStatus = document.getElementById("remFormStatus");

    let allItems = [];
    let activeTarget = null;
    let availableZones = ["Asia/Kolkata", "UTC", "America/New_York", "Europe/London", "Europe/Berlin", "Asia/Singapore", "Australia/Sydney"];

    modalClose?.addEventListener("click", () => { modalBackdrop.hidden = true; });
    modalBackdrop?.addEventListener("click", (e) => {
        if (e.target === modalBackdrop) modalBackdrop.hidden = true;
    });

    function populateTimezones(preferredTz) {
        const detected = Intl.DateTimeFormat().resolvedOptions().timeZone;
        const merged = [...availableZones];
        [detected, preferredTz].forEach((z) => {
            if (z && !merged.includes(z)) merged.unshift(z);
        });

        [tzSelect, remTz].forEach((sel) => {
            if (!sel) return;
            const prev = sel.value;
            sel.replaceChildren();
            merged.forEach((tz) => {
                const opt = document.createElement("option");
                opt.value = tz;
                opt.textContent = tz;
                sel.appendChild(opt);
            });
            if (preferredTz && merged.includes(preferredTz)) {
                sel.value = preferredTz;
            } else if (prev && merged.includes(prev)) {
                sel.value = prev;
            }
        });
    }

    async function loadTimezoneTaxonomy() {
        try {
            const resp = await window.ScholarGoApi.request("/countries");
            const data = await resp.json().catch(() => ({}));
            if (Array.isArray(data.common_timezones) && data.common_timezones.length) {
                availableZones = data.common_timezones;
            }
        } catch {
            // Keep default zone list
        }
        const userTz = window.ScholarGoAuth?.getUser()?.timezone || Intl.DateTimeFormat().resolvedOptions().timeZone || "Asia/Kolkata";
        populateTimezones(userTz);
    }

    function renderDeadlineCards() {
        gridEl.replaceChildren();
        const tVal = typeFilter?.value || "all";
        const sVal = statusFilter?.value || "all";

        const filtered = allItems.filter((item) => {
            if (tVal !== "all" && item.item_type !== tVal) return false;
            if (sVal !== "all" && item.date_status !== sVal) return false;
            return true;
        });

        if (!filtered.length) {
            const p = document.createElement("p");
            p.className = "notice-banner";
            p.textContent = "No deadlines or exam dates match the selected filters.";
            gridEl.appendChild(p);
            return;
        }

        filtered.forEach((item) => {
            const row = document.createElement("article");
            row.className = "timeline-row";

            const railNode = document.createElement("div");
            railNode.className = `timeline-node node-${item.date_status || "upcoming"}`;
            railNode.setAttribute("aria-hidden", "true");

            const content = document.createElement("div");
            content.className = "timeline-row-content";

            const headRow = document.createElement("div");
            headRow.className = "timeline-row-head";

            const titleWrap = document.createElement("div");
            const badges = document.createElement("div");
            badges.className = "badge-row";

            const typeBadge = document.createElement("span");
            typeBadge.className = "badge badge-neutral";
            typeBadge.textContent = item.item_type === "exam" ? "Official Exam" : "Scholarship";
            badges.appendChild(typeBadge);

            const stBadge = document.createElement("span");
            stBadge.className = `badge badge-${item.date_status || "upcoming"}`;
            stBadge.textContent = window.ScholarGoApi?.formatCycleStatusLabel
                ? window.ScholarGoApi.formatCycleStatusLabel(item)
                : `Cycle: ${item.date_status || "Annual"}`;
            badges.appendChild(stBadge);

            const cChip = document.createElement("span");
            cChip.className = "country-chip";
            cChip.textContent = `${item.provider_country || "IN"} • ${item.source_timezone || "Asia/Kolkata"}`;
            badges.appendChild(cChip);

            const h3 = document.createElement("h3");
            h3.className = "timeline-row-title";
            h3.textContent = item.name;

            const prov = document.createElement("div");
            prov.className = "scholarship-meta";
            prov.textContent = `${item.provider}${item.academic_cycle ? ` • Cycle: ${item.academic_cycle}` : ""}`;

            titleWrap.append(badges, h3, prov);

            const dateAside = document.createElement("div");
            dateAside.className = "timeline-date-aside";

            const dateLine = document.createElement("div");
            dateLine.className = "timeline-date-strong";
            if (!item.is_date_verified) {
                dateLine.textContent = window.ScholarGoApi?.formatDeadlineBadge
                    ? window.ScholarGoApi.formatDeadlineBadge(item)
                    : (item.listed_date
                        ? `Listed Deadline ${item.listed_date} (Unverified — Confirm Portal)`
                        : "Date Unverified — Check Official Portal.");
            } else if (item.date_status === "closed") {
                dateLine.textContent = `Closed Cycle (${item.event_date}) • ${item.source_timezone}`;
            } else if (window.ScholarGoApi?.formatDeadlineBadge) {
                dateLine.textContent = `${window.ScholarGoApi.formatDeadlineBadge(item)} (${item.display_timezone})`;
            } else {
                const days = item.days_remaining;
                const dayTxt = days === null || days === undefined ? "" : (days >= 0 ? ` (${days} day${days === 1 ? "" : "s"} remaining in ${item.display_timezone})` : " (Passed)");
                dateLine.textContent = `Cycle Deadline: ${item.event_date}${dayTxt}`;
            }
            const icsBtn = window.ScholarGoApi?.createCalendarExportButton?.(item, { inline: true });
            if (icsBtn) {
                const dlRow = document.createElement("div");
                dlRow.className = "deadline-date-row";
                dlRow.append(dateLine, icsBtn);
                dateAside.appendChild(dlRow);
            } else {
                dateAside.appendChild(dateLine);
            }
            headRow.append(titleWrap, dateAside);

            const convLine = document.createElement("div");
            convLine.className = "scholarship-meta";
            if (item.converted_deadline && item.converted_deadline.note) {
                convLine.textContent = item.converted_deadline.note;
            }

            const verifLine = document.createElement("div");
            verifLine.className = "field-hint";
            const dlCheckLbl = window.ScholarGoApi?.formatCheckDateLabel
                ? window.ScholarGoApi.formatCheckDateLabel(item.last_verified)
                : (/^\d{4}-\d{2}-\d{2}$/.test(String(item.last_verified || "").trim())
                    ? `Information last checked: ${String(item.last_verified).trim()}`
                    : "Information check date not recorded");
            const dlCycleNote = !item.is_date_verified
                ? " Date unverified — confirm exact opening and closing dates on the official provider portal."
                : "";
            verifLine.textContent = `${dlCheckLbl}${item.verification_notes ? ` — ${item.verification_notes}` : ""}.${dlCycleNote}`;

            const actions = document.createElement("div");
            actions.className = "timeline-row-actions";
            let authPromptEl = null;

            if (item.is_date_verified && (item.date_status === "open" || item.date_status === "upcoming")) {
                const remBtn = document.createElement("button");
                remBtn.type = "button";
                remBtn.className = "primary-btn btn-sm";
                remBtn.textContent = "+ In-App Reminder";
                remBtn.addEventListener("click", () => {
                    if (!window.ScholarGoAuth?.getUser()) {
                        if (!authPromptEl) {
                            authPromptEl = document.createElement("p");
                            authPromptEl.className = "notice-banner is-info timeline-auth-notice";
                            authPromptEl.setAttribute("role", "status");
                            const loginLink = document.createElement("a");
                            loginLink.href = "login.html?next=%2Fpages%2Fdeadlines.html";
                            loginLink.textContent = "Sign in";
                            const signupLink = document.createElement("a");
                            signupLink.href = "signup.html?next=%2Fpages%2Fdeadlines.html";
                            signupLink.textContent = "create an account";
                            authPromptEl.append(
                                document.createTextNode("Please "),
                                loginLink,
                                document.createTextNode(" or "),
                                signupLink,
                                document.createTextNode(" to save in-app reminders.")
                            );
                            content.appendChild(authPromptEl);
                        }
                        authPromptEl.querySelector("a")?.focus();
                        return;
                    }
                    activeTarget = item;
                    modalTitle.textContent = `Set In-App Reminder — ${item.name}`;
                    remDateTime.value = `${item.event_date}T09:00`;
                    remTz.value = tzSelect?.value || item.display_timezone || "Asia/Kolkata";
                    remNote.value = "";
                    remStatus.textContent = "";
                    modalBackdrop.hidden = false;
                });
                actions.appendChild(remBtn);
            }

            const appHref = window.ScholarGoApi.safeHttpsUrl(item.official_application_url);
            if (appHref) {
                const a = document.createElement("a");
                a.href = appHref;
                a.target = "_blank";
                a.rel = "noopener noreferrer";
                a.className = "secondary-btn btn-sm";
                a.textContent = "Official Portal ↗";
                actions.appendChild(a);
            }

            const srcHref = window.ScholarGoApi.safeHttpsUrl(item.official_source_url);
            if (srcHref) {
                const a = document.createElement("a");
                a.href = srcHref;
                a.target = "_blank";
                a.rel = "noopener noreferrer";
                a.className = "btn-subtle btn-sm";
                a.textContent = "Source ↗";
                actions.appendChild(a);
            }

            const waBtn = window.ScholarGoApi?.createWhatsAppShareButton?.(item);
            if (waBtn) {
                actions.appendChild(waBtn);
            }

            content.append(headRow);
            if (convLine.textContent) content.appendChild(convLine);
            content.append(verifLine, actions);
            row.append(railNode, content);
            gridEl.appendChild(row);
        });
    }

    async function loadDeadlines() {
        const tz = tzSelect?.value || "Asia/Kolkata";
        try {
            const resp = await window.ScholarGoApi.request(`/deadlines?tz=${encodeURIComponent(tz)}`);
            const data = await resp.json().catch(() => ({}));
            if (!resp.ok) return;
            allItems = Array.isArray(data.items) ? data.items : [];
            const s = data.summary || {};
            document.getElementById("dlTotalCount").textContent = String(s.total_items ?? allItems.length);
            document.getElementById("dlOpenCount").textContent = String(s.verified_open_or_upcoming ?? 0);
            document.getElementById("dlUnverifiedCount").textContent = String(s.unverified_count ?? 0);
            document.getElementById("dlClosedCount").textContent = String(s.closed_count ?? 0);
            renderDeadlineCards();
        } catch {
            gridEl.replaceChildren();
            const err = document.createElement("p");
            err.className = "notice-banner is-err";
            err.textContent = "Unable to connect to deadlines endpoint.";
            gridEl.appendChild(err);
        }
    }

    let isLoadingReminders = false;
    async function loadReminders() {
        if (isLoadingReminders) return;
        isLoadingReminders = true;
        try {
            const user = window.ScholarGoAuth?.getUser();
            remindersEl.replaceChildren();
            if (!user) {
                const p = document.createElement("p");
                p.className = "field-hint";
                p.append(
                    Object.assign(document.createElement("a"), { href: "login.html?next=%2Fpages%2Fdeadlines.html", textContent: "Sign in" }),
                    document.createTextNode(" or "),
                    Object.assign(document.createElement("a"), { href: "signup.html?next=%2Fpages%2Fdeadlines.html", textContent: "create an account" }),
                    document.createTextNode(" to create and view in-app reminders.")
                );
                remindersEl.appendChild(p);
                return;
            }
            const resp = await window.ScholarGoApi.request("/reminders");
            const data = await resp.json().catch(() => ({}));
            const rems = Array.isArray(data.reminders) ? data.reminders : [];
            remindersEl.replaceChildren();
            if (!rems.length) {
                const p = document.createElement("p");
                p.className = "field-hint";
                p.textContent = "No in-app reminders set yet. Use '+ In-App Reminder' on any verified open/upcoming item below.";
                remindersEl.appendChild(p);
                return;
            }

            rems.forEach((r) => {
                const row = document.createElement("div");
                row.className = "checklist-item";

                const info = document.createElement("div");
                const strong = document.createElement("strong");
                strong.textContent = `${r.target_title} (${r.status})`;
                const sub = document.createElement("div");
                sub.className = "field-hint";
                sub.textContent = `Remind at: ${r.remind_at} (${r.timezone}) • Event Date: ${r.target_date}${r.note ? ` • ${r.note}` : ""}`;
                info.append(strong, sub);

                const btns = document.createElement("div");
                btns.className = "inline-form-actions";

                const toggleBtn = document.createElement("button");
                toggleBtn.type = "button";
                toggleBtn.className = "btn-subtle btn-sm";
                toggleBtn.textContent = r.is_dismissed ? "Restore" : "Dismiss";
                toggleBtn.addEventListener("click", async () => {
                    await window.ScholarGoApi.request(`/reminders/${r.id}`, {
                        method: "PUT",
                        body: { is_dismissed: !r.is_dismissed }
                    });
                    loadReminders();
                    window.ScholarGoAuth.refresh();
                });

                const delBtn = document.createElement("button");
                delBtn.type = "button";
                delBtn.className = "btn-danger btn-sm";
                delBtn.textContent = "Delete";
                delBtn.addEventListener("click", async () => {
                    await window.ScholarGoApi.request(`/reminders/${r.id}`, { method: "DELETE" });
                    loadReminders();
                    window.ScholarGoAuth.refresh();
                });

                btns.append(toggleBtn, delBtn);
                row.append(info, btns);
                remindersEl.appendChild(row);
            });
        } catch {
            remindersEl.replaceChildren();
            remindersEl.textContent = "Unable to load reminders.";
        } finally {
            isLoadingReminders = false;
        }
    }

    reminderForm?.addEventListener("submit", async (e) => {
        e.preventDefault();
        if (!activeTarget) return;
        remStatus.textContent = "Saving reminder...";
        try {
            const resp = await window.ScholarGoApi.request("/reminders", {
                method: "POST",
                body: {
                    target_type: activeTarget.item_type,
                    target_id: activeTarget.target_id,
                    remind_at: remDateTime.value.slice(0, 16),
                    timezone: remTz.value,
                    note: remNote.value.trim()
                }
            });
            const data = await resp.json().catch(() => ({}));
            if (resp.ok) {
                modalBackdrop.hidden = true;
                loadReminders();
                window.ScholarGoAuth.refresh();
            } else {
                remStatus.textContent = data.message || "Could not save reminder.";
            }
        } catch {
            remStatus.textContent = "Network error saving reminder.";
        }
    });

    tzSelect?.addEventListener("change", loadDeadlines);
    typeFilter?.addEventListener("change", renderDeadlineCards);
    statusFilter?.addEventListener("change", renderDeadlineCards);

    document.addEventListener("scholargo:auth-changed", () => {
        const userTz = window.ScholarGoAuth?.getUser()?.timezone;
        if (userTz) populateTimezones(userTz);
        loadDeadlines();
        loadReminders();
    });

    loadTimezoneTaxonomy().then(() => {
        loadDeadlines();
        if (window.ScholarGoAuth) {
            window.ScholarGoAuth.ready().then(loadReminders);
        }
    });
});
