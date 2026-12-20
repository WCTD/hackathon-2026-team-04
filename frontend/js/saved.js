// ==========================================
// SCHOLARGO — SAVED SCHOLARSHIPS
// ==========================================

document.addEventListener("DOMContentLoaded", () => {
    const bannerEl = document.getElementById("savedStatusBanner");
    const gridEl = document.getElementById("savedGrid");
    const modalBackdrop = document.getElementById("savedModalBackdrop");
    const modalTitle = document.getElementById("savedModalTitle");
    const modalBody = document.getElementById("savedModalBody");
    const modalClose = document.getElementById("savedModalClose");

    modalClose?.addEventListener("click", () => { modalBackdrop.hidden = true; });
    modalBackdrop?.addEventListener("click", (e) => {
        if (e.target === modalBackdrop) modalBackdrop.hidden = true;
    });

    async function showDocuments(sch) {
        modalTitle.textContent = `Document Readiness — ${sch.name}`;
        modalBody.replaceChildren();
        modalBody.textContent = "Loading checklist...";
        modalBackdrop.hidden = false;

        try {
            const r = await window.ScholarGoApi.request(`/scholarships/${sch.id}/documents`);
            const d = await r.json().catch(() => ({}));
            modalBody.replaceChildren();
            const dr = d.document_readiness || d.documents;
            if (!r.ok || !dr) {
                modalBody.textContent = d.message || "Unable to load checklist.";
                return;
            }
            const note = document.createElement("p");
            note.className = "notice-banner is-warn";
            note.textContent = dr.privacy_notice || "";
            modalBody.appendChild(note);

            [["Required", dr.required || []], ["Optional", dr.optional || []], ["Check With Provider", dr.check_with_provider || []]].forEach(([lbl, items]) => {
                const box = document.createElement("div");
                box.className = "document-group";
                const h = document.createElement("h4");
                h.textContent = `${lbl} (${items.length})`;
                box.appendChild(h);
                if (items.length) {
                    const ul = document.createElement("ul");
                    items.forEach((doc) => {
                        const li = document.createElement("li");
                        li.textContent = doc.guidance ? `${doc.title} — ${doc.guidance}` : doc.title;
                        ul.appendChild(li);
                    });
                    box.appendChild(ul);
                }
                modalBody.appendChild(box);
            });
        } catch {
            modalBody.textContent = "Network error while loading checklist.";
        }
    }

    let isLoadingSaved = false;
    async function loadSaved() {
        if (isLoadingSaved) return;
        isLoadingSaved = true;
        try {
            const user = window.ScholarGoAuth?.getUser();
            gridEl.replaceChildren();
            if (!user) {
                bannerEl.className = "notice-banner is-warn";
                bannerEl.replaceChildren(
                    document.createTextNode("Please "),
                    Object.assign(document.createElement("a"), { href: "login.html?next=%2Fpages%2Fsaved.html", textContent: "Sign In" }),
                    document.createTextNode(" or "),
                    Object.assign(document.createElement("a"), { href: "signup.html?next=%2Fpages%2Fsaved.html", textContent: "Create an account" }),
                    document.createTextNode(" to view and manage your saved scholarships.")
                );
                return;
            }

            bannerEl.className = "notice-banner is-info";
            bannerEl.textContent = "Loading saved scholarships...";

            const resp = await window.ScholarGoApi.request("/saved-scholarships");
            const data = await resp.json().catch(() => ({}));
            if (!resp.ok) {
                bannerEl.className = "notice-banner is-err";
                bannerEl.textContent = data.message || "Failed to load saved list.";
                return;
            }

            const items = Array.isArray(data.scholarships) ? data.scholarships : [];
            gridEl.replaceChildren();
            if (!items.length) {
                bannerEl.className = "notice-banner is-info";
                bannerEl.textContent = "You have not saved any scholarships yet. Use Discover to bookmark opportunities.";
                return;
            }

            bannerEl.className = "notice-banner is-ok";
            bannerEl.textContent = `Showing ${items.length} saved scholarship${items.length === 1 ? "" : "s"}.`;

            items.forEach((sch) => {
                const row = document.createElement("article");
                row.className = "saved-strip-row";

                const mainCol = document.createElement("div");
                mainCol.className = "saved-strip-main";

                const badges = document.createElement("div");
                badges.className = "badge-row";

                const st = document.createElement("span");
                st.className = `badge badge-${sch.record_status || sch.application_status || "upcoming"}`;
                st.textContent = window.ScholarGoApi?.formatCycleStatusLabel
                    ? window.ScholarGoApi.formatCycleStatusLabel(sch)
                    : "Annual Cycle";
                badges.appendChild(st);

                const ctry = document.createElement("span");
                ctry.className = "country-chip";
                ctry.textContent = `${sch.provider_country || "IN"} • ${sch.award_currency || "INR"}`;
                badges.appendChild(ctry);

                const h3 = document.createElement("h3");
                h3.className = "timeline-row-title";
                h3.textContent = sch.name;

                const meta = document.createElement("div");
                meta.className = "scholarship-meta";
                const dlTxt = window.ScholarGoApi?.formatDeadlineBadge
                    ? window.ScholarGoApi.formatDeadlineBadge(sch)
                    : (sch.application_deadline ? `Deadline ${sch.application_deadline}` : "Annual Cycle: Check Portal");
                const metaPrefix = document.createElement("span");
                metaPrefix.textContent = `${sch.provider} | Amount: ${sch.amount} | `;
                const dlSpan = document.createElement("span");
                dlSpan.className = "signal-deadline";
                dlSpan.textContent = `${dlTxt} (${sch.deadline_timezone || "Asia/Kolkata"})`;
                const icsBtn = window.ScholarGoApi?.createCalendarExportButton?.(sch, { inline: true });
                if (icsBtn) {
                    const dlRow = document.createElement("span");
                    dlRow.className = "deadline-date-row";
                    dlRow.append(dlSpan, icsBtn);
                    meta.append(metaPrefix, dlRow);
                } else {
                    meta.append(metaPrefix, dlSpan);
                }

                const statusMsg = document.createElement("div");
                statusMsg.className = "field-hint";

                mainCol.append(badges, h3, meta, statusMsg);

                const actions = document.createElement("div");
                actions.className = "saved-strip-actions";

                const trackBtn = document.createElement("button");
                trackBtn.type = "button";
                trackBtn.className = "primary-btn btn-sm";
                trackBtn.textContent = "Track Application";
                trackBtn.addEventListener("click", async () => {
                    const r = await window.ScholarGoApi.request("/application-tracker", {
                        method: "POST",
                        body: { scholarship_id: sch.id }
                    });
                    const d = await r.json().catch(() => ({}));
                    statusMsg.textContent = d.message || (r.ok ? "Added to Application Tracker." : "Unable to add.");
                });

                const cmpBtn = document.createElement("button");
                cmpBtn.type = "button";
                cmpBtn.className = "btn-subtle btn-sm";
                cmpBtn.textContent = "Compare";
                cmpBtn.addEventListener("click", () => {
                    const res = window.ScholarGoApi.toggleCompareId(sch.id);
                    cmpBtn.textContent = res.added ? "In Compare ✓" : "Compare";
                    statusMsg.textContent = res.limitReached ? "Max 4 items in comparison." : (res.added ? "Added to Compare." : "Removed from Compare.");
                });

                const docsBtn = document.createElement("button");
                docsBtn.type = "button";
                docsBtn.className = "btn-subtle btn-sm";
                docsBtn.textContent = "Docs Checklist";
                docsBtn.addEventListener("click", () => showDocuments(sch));

                const rmBtn = document.createElement("button");
                rmBtn.type = "button";
                rmBtn.className = "btn-danger btn-sm";
                rmBtn.textContent = "Remove";
                rmBtn.addEventListener("click", async () => {
                    const r = await window.ScholarGoApi.request(`/saved-scholarships/${sch.id}`, { method: "DELETE" });
                    if (r.ok) loadSaved();
                });

                actions.append(trackBtn, cmpBtn, docsBtn, rmBtn);

                const waBtn = window.ScholarGoApi?.createWhatsAppShareButton?.(sch);
                if (waBtn) {
                    actions.appendChild(waBtn);
                }

                const appUrl = window.ScholarGoApi.safeHttpsUrl(sch.official_application_url);
                if (appUrl) {
                    const link = document.createElement("a");
                    link.href = appUrl;
                    link.target = "_blank";
                    link.rel = "noopener noreferrer";
                    link.className = "secondary-btn btn-sm";
                    link.textContent = "Official Portal ↗";
                    actions.appendChild(link);
                }

                row.append(mainCol, actions);
                gridEl.appendChild(row);
            });
        } catch {
            bannerEl.className = "notice-banner is-err";
            bannerEl.textContent = "Network error while loading saved scholarships.";
        } finally {
            isLoadingSaved = false;
        }
    }

    document.addEventListener("scholargo:auth-changed", loadSaved);
    if (window.ScholarGoAuth) {
        window.ScholarGoAuth.ready().then(loadSaved);
    }
});
