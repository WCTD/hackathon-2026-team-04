// ==========================================
// SCHOLARGO — APPLICATION TRACKER & DOCUMENT CHECKLISTS
// ==========================================

document.addEventListener("DOMContentLoaded", () => {
    const statusBanner = document.getElementById("trackerStatusBanner");
    const listEl = document.getElementById("trackerList");
    const statusFilter = document.getElementById("statusFilter");
    const sortSelect = document.getElementById("sortApplications");

    let cachedApps = [];

    const STATUS_OPTIONS = [
        ["interested", "Interested"],
        ["preparing", "Preparing"],
        ["submitted", "Submitted"],
        ["under_review", "Under Review"],
        ["awarded", "Awarded"],
        ["not_awarded", "Not Awarded"],
        ["withdrawn", "Withdrawn"]
    ];

    function renderApps() {
        listEl.replaceChildren();
        const filterVal = statusFilter?.value || "";
        const sortVal = sortSelect?.value || "updated";

        let items = cachedApps.filter((a) => !filterVal || a.application_status === filterVal);
        if (sortVal === "name") {
            items = [...items].sort((a, b) => String(a.name || "").localeCompare(String(b.name || "")));
        } else if (sortVal === "deadline") {
            items = [...items].sort((a, b) => {
                const da = a.application_deadline || "9999-12-31";
                const db = b.application_deadline || "9999-12-31";
                return da.localeCompare(db);
            });
        }

        if (!items.length) {
            const p = document.createElement("p");
            p.className = "notice-banner";
            p.textContent = cachedApps.length
                ? "No tracked applications match that status filter."
                : "No applications tracked yet. Add scholarships from Discover, Compare, or Saved.";
            listEl.appendChild(p);
            return;
        }

        items.forEach((app) => {
            const row = document.createElement("article");
            row.className = "tracker-row";

            const nodeDot = document.createElement("div");
            nodeDot.className = `timeline-node node-status-${app.application_status || "interested"}`;
            nodeDot.setAttribute("aria-hidden", "true");

            const content = document.createElement("div");
            content.className = "tracker-row-content";

            const rowHead = document.createElement("div");
            rowHead.className = "timeline-row-head";

            const titleBlock = document.createElement("div");
            const h3 = document.createElement("h3");
            h3.className = "timeline-row-title";
            h3.textContent = app.name;

            const meta = document.createElement("div");
            meta.className = "scholarship-meta";
            const dlTxt = window.ScholarGoApi?.formatDeadlineBadge
                ? window.ScholarGoApi.formatDeadlineBadge(app)
                : (app.application_deadline ? `Deadline ${app.application_deadline}` : "Annual Cycle: Check Portal");
            const metaPrefix = document.createElement("span");
            metaPrefix.textContent = `${app.provider} • Amount: ${app.amount} • `;
            const dlSpan = document.createElement("span");
            dlSpan.className = "signal-deadline";
            dlSpan.textContent = dlTxt;
            const icsBtn = window.ScholarGoApi?.createCalendarExportButton?.(app, { inline: true });
            if (icsBtn) {
                const dlRow = document.createElement("span");
                dlRow.className = "deadline-date-row";
                dlRow.append(dlSpan, icsBtn);
                meta.append(metaPrefix, dlRow);
            } else {
                meta.append(metaPrefix, dlSpan);
            }
            titleBlock.append(h3, meta);

            const progWrap = document.createElement("div");
            progWrap.className = "tracker-progress-pill";
            const doneCount = Number(app.checklist_completed || 0);
            const totalCount = Number(app.checklist_total || 0);
            const pct = totalCount > 0 ? Math.round((doneCount / totalCount) * 100) : 0;
            const progLabel = document.createElement("span");
            progLabel.className = "field-hint";
            progLabel.textContent = `Checklist: ${doneCount} / ${totalCount} (${pct}%)`;
            const progBar = document.createElement("progress");
            progBar.className = "tracker-progress-bar";
            progBar.max = Math.max(1, totalCount);
            progBar.value = doneCount;
            progWrap.append(progLabel, progBar);

            rowHead.append(titleBlock, progWrap);

            const feedback = document.createElement("div");
            feedback.className = "field-hint";

            // Status + Notes Editor
            const editWrap = document.createElement("div");
            editWrap.className = "form-grid tracker-edit-grid";

            const stField = document.createElement("div");
            stField.className = "form-field";
            const stLbl = document.createElement("label");
            stLbl.textContent = "Self-Reported Status";
            const stSel = document.createElement("select");
            STATUS_OPTIONS.forEach(([val, txt]) => {
                const opt = document.createElement("option");
                opt.value = val;
                opt.textContent = txt;
                stSel.appendChild(opt);
            });
            stSel.value = app.application_status || "interested";
            stField.append(stLbl, stSel);

            const noteField = document.createElement("div");
            noteField.className = "form-field form-field-full";
            const noteLbl = document.createElement("label");
            noteLbl.textContent = "Personal Notes";
            const noteInp = document.createElement("textarea");
            noteInp.className = "tracker-notes-input";
            noteInp.value = app.notes || "";
            noteField.append(noteLbl, noteInp);

            const saveRow = document.createElement("div");
            saveRow.className = "inline-form-actions";

            const saveBtn = document.createElement("button");
            saveBtn.type = "button";
            saveBtn.className = "primary-btn btn-sm";
            saveBtn.textContent = "Save Progress";
            saveBtn.addEventListener("click", async () => {
                const r = await window.ScholarGoApi.request(`/application-tracker/${app.tracker_id}`, {
                    method: "PUT",
                    body: { application_status: stSel.value, notes: noteInp.value.trim() }
                });
                const d = await r.json().catch(() => ({}));
                feedback.textContent = d.message || (r.ok ? "Updated." : "Update failed.");
                if (r.ok) loadTracker();
            });

            const removeBtn = document.createElement("button");
            removeBtn.type = "button";
            removeBtn.className = "btn-danger btn-sm";
            removeBtn.textContent = "Delete Tracker Entry";
            removeBtn.addEventListener("click", async () => {
                const r = await window.ScholarGoApi.request(`/application-tracker/${app.tracker_id}`, { method: "DELETE" });
                if (r.ok) loadTracker();
            });

            saveRow.append(saveBtn, removeBtn);
            const waBtn = window.ScholarGoApi?.createWhatsAppShareButton?.(app);
            if (waBtn) {
                saveRow.appendChild(waBtn);
            }
            const appHref = window.ScholarGoApi.safeHttpsUrl(app.official_application_url);
            if (appHref) {
                const portal = document.createElement("a");
                portal.href = appHref;
                portal.target = "_blank";
                portal.rel = "noopener noreferrer";
                portal.className = "secondary-btn btn-sm";
                portal.textContent = "Open Official Portal ↗";
                saveRow.appendChild(portal);
            }

            // Document & Milestone Checklist Section
            const chkHeading = document.createElement("h4");
            chkHeading.className = "tracker-checklist-heading";
            chkHeading.textContent = `Preparation Checklist (${doneCount} / ${totalCount})`;

            const quickChkBtns = document.createElement("div");
            quickChkBtns.className = "inline-form-actions";

            const docChecklistBtn = document.createElement("button");
            docChecklistBtn.type = "button";
            docChecklistBtn.className = "secondary-btn btn-sm";
            docChecklistBtn.textContent = "+ Load Document Readiness Steps";
            docChecklistBtn.addEventListener("click", async () => {
                const r = await window.ScholarGoApi.request(`/application-tracker/${app.tracker_id}/checklist`, {
                    method: "POST",
                    body: { add_scholarship_documents: true }
                });
                if (r.ok) loadTracker();
            });

            const defChecklistBtn = document.createElement("button");
            defChecklistBtn.type = "button";
            defChecklistBtn.className = "btn-subtle btn-sm";
            defChecklistBtn.textContent = "+ Add Generic Steps";
            defChecklistBtn.addEventListener("click", async () => {
                const r = await window.ScholarGoApi.request(`/application-tracker/${app.tracker_id}/checklist`, {
                    method: "POST",
                    body: { add_defaults: true }
                });
                if (r.ok) loadTracker();
            });
            quickChkBtns.append(docChecklistBtn, defChecklistBtn);

            const chkListEl = document.createElement("div");
            chkListEl.className = "tracker-checklist-items";
            (app.checklist || []).forEach((item) => {
                const itemRow = document.createElement("div");
                itemRow.className = `checklist-item${item.is_completed ? " is-done" : ""}`;

                const left = document.createElement("label");
                left.className = "checkbox-row checklist-checkbox-flex";
                const cb = document.createElement("input");
                cb.type = "checkbox";
                cb.checked = Boolean(item.is_completed);
                cb.addEventListener("change", async () => {
                    await window.ScholarGoApi.request(`/application-tracker/${app.tracker_id}/checklist/${item.id}`, {
                        method: "PUT",
                        body: { is_completed: cb.checked }
                    });
                    loadTracker();
                });
                const span = document.createElement("span");
                span.textContent = item.task_title;
                left.append(cb, span);

                const delTask = document.createElement("button");
                delTask.type = "button";
                delTask.className = "btn-subtle btn-sm";
                delTask.textContent = "✕";
                delTask.setAttribute("aria-label", `Delete checklist task ${item.task_title}`);
                delTask.addEventListener("click", async () => {
                    await window.ScholarGoApi.request(`/application-tracker/${app.tracker_id}/checklist/${item.id}`, {
                        method: "DELETE"
                    });
                    loadTracker();
                });

                itemRow.append(left, delTask);
                chkListEl.appendChild(itemRow);
            });

            const addForm = document.createElement("form");
            addForm.className = "tracker-add-task-form";
            const taskInp = document.createElement("input");
            taskInp.type = "text";
            taskInp.maxLength = 140;
            taskInp.placeholder = "Add custom preparation step...";
            const addTaskBtn = document.createElement("button");
            addTaskBtn.type = "submit";
            addTaskBtn.className = "btn-subtle btn-sm";
            addTaskBtn.textContent = "Add";
            addForm.append(taskInp, addTaskBtn);
            addForm.addEventListener("submit", async (e) => {
                e.preventDefault();
                const t = taskInp.value.trim();
                if (!t) return;
                const r = await window.ScholarGoApi.request(`/application-tracker/${app.tracker_id}/checklist`, {
                    method: "POST",
                    body: { task_title: t }
                });
                if (r.ok) loadTracker();
            });

            editWrap.append(stField, noteField);
            content.append(rowHead, editWrap, saveRow, feedback, chkHeading, quickChkBtns, chkListEl, addForm);
            row.append(nodeDot, content);
            listEl.appendChild(row);
        });
    }

    async function loadTracker() {
        const user = window.ScholarGoAuth?.getUser();
        if (!user) {
            cachedApps = [];
            listEl.replaceChildren();
            statusBanner.className = "notice-banner is-warn";
            statusBanner.replaceChildren(
                document.createTextNode("Please "),
                Object.assign(document.createElement("a"), { href: "login.html?next=%2Fpages%2Ftracker.html", textContent: "Sign In" }),
                document.createTextNode(" or "),
                Object.assign(document.createElement("a"), { href: "signup.html?next=%2Fpages%2Ftracker.html", textContent: "Create an account" }),
                document.createTextNode(" to manage your tracked scholarship applications.")
            );
            return;
        }
        statusBanner.className = "notice-banner is-info";
        statusBanner.textContent = "Loading your tracked applications...";

        try {
            const resp = await window.ScholarGoApi.request("/application-tracker");
            const data = await resp.json().catch(() => ({}));
            if (!resp.ok) {
                statusBanner.className = "notice-banner is-err";
                statusBanner.textContent = data.message || "Unable to load applications.";
                return;
            }
            cachedApps = Array.isArray(data.applications) ? data.applications : [];
            statusBanner.className = "notice-banner is-ok";
            statusBanner.textContent = `Tracking ${cachedApps.length} application${cachedApps.length === 1 ? "" : "s"}.`;
            renderApps();
        } catch {
            statusBanner.className = "notice-banner is-err";
            statusBanner.textContent = "Network error loading tracker.";
        }
    }

    statusFilter?.addEventListener("change", renderApps);
    sortSelect?.addEventListener("change", renderApps);
    document.addEventListener("scholargo:auth-changed", loadTracker);
    if (window.ScholarGoAuth) {
        window.ScholarGoAuth.ready().then(loadTracker);
    }
});
