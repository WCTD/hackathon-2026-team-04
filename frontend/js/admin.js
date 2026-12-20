// ==========================================
// SCHOLARGO — ADMIN CATALOGUE, REPORTS & MODERATION
// ==========================================

document.addEventListener("DOMContentLoaded", () => {
    const accessBanner = document.getElementById("adminAccessBanner");
    const workspace = document.getElementById("adminWorkspace");

    const form = document.getElementById("adminScholarshipForm");
    const formHeading = document.getElementById("adminFormHeading");
    const formFeedback = document.getElementById("admFormFeedback");

    const catList = document.getElementById("admCatalogueList");
    const searchInput = document.getElementById("admSearchInput");
    const reportsList = document.getElementById("admReportsList");
    const reportFilter = document.getElementById("admReportFilter");
    const reviewsList = document.getElementById("admReviewsList");
    const reviewFilter = document.getElementById("admReviewFilter");
    const auditList = document.getElementById("admAuditList");

    const modalBackdrop = document.getElementById("admModalBackdrop");
    const modalTitle = document.getElementById("admModalTitle");
    const modalBody = document.getElementById("admModalBody");
    const modalCloseBtn = document.getElementById("admModalClose");
    let lastModalTrigger = null;

    function closeHistoryModal() {
        if (!modalBackdrop || modalBackdrop.hidden) return;
        modalBackdrop.hidden = true;
        if (lastModalTrigger && typeof lastModalTrigger.focus === "function") {
            lastModalTrigger.focus();
        }
        lastModalTrigger = null;
    }

    modalCloseBtn?.addEventListener("click", closeHistoryModal);
    modalBackdrop?.addEventListener("click", (e) => {
        if (e.target === modalBackdrop) closeHistoryModal();
    });
    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape" && modalBackdrop && !modalBackdrop.hidden) {
            e.preventDefault();
            closeHistoryModal();
        }
    });

    // Tab switching
    document.querySelectorAll(".tab-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
            const target = btn.getAttribute("data-tab");
            document.querySelectorAll(".tab-btn").forEach((b) => {
                b.classList.toggle("is-active", b === btn);
                b.setAttribute("aria-selected", String(b === btn));
            });
            document.querySelectorAll(".admin-panel").forEach((panel) => {
                panel.hidden = panel.id !== target;
            });
        });
    });

    function resetScholarshipForm() {
        form?.reset();
        document.getElementById("admEditingId").value = "";
        formHeading.textContent = "Create or Update Scholarship";
        document.getElementById("admProviderCountry").value = "IN";
        document.getElementById("admAwardCurrency").value = "INR";
        document.getElementById("admDeadlineTz").value = "Asia/Kolkata";
        document.getElementById("admRulesJson").value = JSON.stringify([
            { type: "manual", label: "Official review", detail: "Confirm eligibility on official provider portal." }
        ], null, 2);
        formFeedback.textContent = "";
    }

    document.getElementById("admResetFormBtn")?.addEventListener("click", resetScholarshipForm);

    function loadIntoForm(sch) {
        document.getElementById("admEditingId").value = String(sch.id);
        formHeading.textContent = `Editing: ${sch.name} (${sch.scheme_code})`;
        document.getElementById("admSchemeCode").value = sch.scheme_code || "";
        document.getElementById("admName").value = sch.name || "";
        document.getElementById("admProvider").value = sch.provider || "";
        document.getElementById("admProviderCountry").value = sch.provider_country || "IN";
        document.getElementById("admProviderType").value = sch.provider_type || "national_government";
        if (document.getElementById("admFundingType")) document.getElementById("admFundingType").value = sch.funding_type || "varies";
        document.getElementById("admAmount").value = sch.amount || "";
        document.getElementById("admAwardCurrency").value = sch.award_currency || "INR";
        document.getElementById("admGradingScale").value = sch.academic_grading_scale || "percentage_100";
        document.getElementById("admEduLevels").value = (sch.education_levels || []).join(", ");
        document.getElementById("admEligibleStates").value = (sch.eligible_states || []).join(", ");
        document.getElementById("admCitizenshipScope").value = sch.citizenship_scope || "specific";
        document.getElementById("admEligibleCitizenships").value = (sch.eligible_citizenships || []).join(", ");
        document.getElementById("admResidenceScope").value = sch.residence_scope || "specific";
        document.getElementById("admEligibleResidences").value = (sch.eligible_residences || []).join(", ");
        document.getElementById("admDestinationScope").value = sch.destination_scope || "specific";
        document.getElementById("admStudyDestinations").value = (sch.study_destinations || []).join(", ");
        document.getElementById("admCourses").value = sch.eligible_courses || "";
        document.getElementById("admIncomeText").value = sch.income_limit_text || "";
        document.getElementById("admMaxIncome").value = sch.max_family_income ?? "";
        document.getElementById("admAppStatus").value = sch.application_status || "date_unverified";
        document.getElementById("admOpenDate").value = sch.application_open_date || "";
        document.getElementById("admDeadline").value = sch.application_deadline || "";
        document.getElementById("admDeadlineTime").value = sch.deadline_time || "";
        document.getElementById("admDeadlineTz").value = sch.deadline_timezone || "Asia/Kolkata";
        if (document.getElementById("admVerificationLevel")) document.getElementById("admVerificationLevel").value = sch.verification_level || "date_unverified";
        document.getElementById("admLastVerified").value = sch.last_verified || "";
        document.getElementById("admAcademicCycle").value = sch.academic_cycle || "";
        document.getElementById("admAppUrl").value = sch.official_application_url || "";
        document.getElementById("admSourceUrl").value = sch.official_source_url || "";
        document.getElementById("admDescription").value = sch.description || "";
        document.getElementById("admEligibilityRules").value = sch.eligibility_rules || "";
        document.getElementById("admVerificationNotes").value = sch.verification_notes || "";
        document.getElementById("admRulesJson").value = JSON.stringify(sch.rules || [], null, 2);
        form?.scrollIntoView({ behavior: "smooth" });
    }

    async function showHistoryModal(sch) {
        lastModalTrigger = document.activeElement;
        modalTitle.textContent = `Verification History — ${sch.name}`;
        modalBody.replaceChildren();
        modalBody.textContent = "Loading history...";
        modalBackdrop.hidden = false;
        window.requestAnimationFrame(() => {
            modalCloseBtn?.focus();
        });
        const r = await window.ScholarGoApi.request(`/admin/scholarships/${sch.id}/history`);
        const d = await r.json().catch(() => ({}));
        modalBody.replaceChildren();
        const hist = d.verification_history || [];
        if (!hist.length) {
            modalBody.textContent = "No history entries yet.";
            return;
        }
        const ul = document.createElement("ul");
        hist.forEach((h) => {
            const li = document.createElement("li");
            li.textContent = `${h.reviewed_at} — ${h.action} (${h.previous_status} → ${h.new_status}) by ${h.reviewer_name || "Admin"}: ${h.verification_notes || ""}`;
            ul.appendChild(li);
        });
        modalBody.appendChild(ul);
    }

    async function loadCatalogue() {
        const q = (searchInput?.value || "").trim();
        const url = q ? `/admin/scholarships?search=${encodeURIComponent(q)}` : "/admin/scholarships";
        const resp = await window.ScholarGoApi.request(url);
        const data = await resp.json().catch(() => ({}));
        catList.replaceChildren();
        (data.scholarships || []).forEach((sch) => {
            const card = document.createElement("article");
            card.className = "scholarship-card";
            const h3 = document.createElement("h3");
            h3.textContent = `${sch.name}${sch.is_archived ? " [ARCHIVED]" : ""}`;
            const meta = document.createElement("div");
            meta.className = "scholarship-meta";
            const stLabel = window.ScholarGoApi?.formatCycleStatusLabel
                ? window.ScholarGoApi.formatCycleStatusLabel(sch)
                : (sch.record_status || sch.application_status);
            const verLabel = sch.verification_level === "date_unverified"
                ? "Date Unverified"
                : (sch.verification_level || "Date Unverified");
            meta.textContent = `${sch.scheme_code} | ${sch.provider_country || "IN"} • ${sch.award_currency || "INR"} | Status: ${stLabel} (${verLabel}) | Checked: ${sch.last_verified}`;

            const actions = document.createElement("div");
            actions.className = "card-actions";

            const editBtn = document.createElement("button");
            editBtn.type = "button";
            editBtn.className = "secondary-btn btn-sm";
            editBtn.textContent = "Edit";
            editBtn.addEventListener("click", () => loadIntoForm(sch));

            const histBtn = document.createElement("button");
            histBtn.type = "button";
            histBtn.className = "btn-subtle btn-sm";
            histBtn.textContent = "History";
            histBtn.addEventListener("click", () => showHistoryModal(sch));

            const archBtn = document.createElement("button");
            archBtn.type = "button";
            archBtn.className = sch.is_archived ? "primary-btn btn-sm" : "btn-danger btn-sm";
            archBtn.textContent = sch.is_archived ? "Restore" : "Archive";
            archBtn.addEventListener("click", async () => {
                const ep = sch.is_archived ? "restore" : "archive";
                await window.ScholarGoApi.request(`/admin/scholarships/${sch.id}/${ep}`, { method: "POST" });
                loadAllAdminData();
            });

            actions.append(editBtn, histBtn, archBtn);
            card.append(h3, meta, actions);
            catList.appendChild(card);
        });
    }

    async function loadReports() {
        const st = reportFilter?.value || "";
        const url = st ? `/admin/reports?status=${encodeURIComponent(st)}` : "/admin/reports";
        const resp = await window.ScholarGoApi.request(url);
        const data = await resp.json().catch(() => ({}));
        reportsList.replaceChildren();
        const items = data.reports || [];
        if (!items.length) {
            reportsList.textContent = "No user reports match that filter.";
            return;
        }
        items.forEach((rep) => {
            const card = document.createElement("article");
            card.className = "scholarship-card";
            const h3 = document.createElement("h3");
            h3.textContent = `#${rep.id} — ${rep.scholarship_name} (${rep.report_type})`;
            const meta = document.createElement("div");
            meta.className = "scholarship-meta";
            meta.textContent = `Status: ${rep.status} | Reported by: ${rep.reporter_label} on ${rep.created_at}`;
            const body = document.createElement("p");
            body.textContent = rep.details;

            const noteInp = document.createElement("input");
            noteInp.type = "text";
            noteInp.placeholder = "Resolution note...";
            noteInp.value = rep.admin_resolution_note || "";

            const stSel = document.createElement("select");
            ["open", "in_review", "resolved", "dismissed"].forEach((s) => {
                const opt = document.createElement("option");
                opt.value = s;
                opt.textContent = s;
                stSel.appendChild(opt);
            });
            stSel.value = rep.status;

            const saveBtn = document.createElement("button");
            saveBtn.type = "button";
            saveBtn.className = "primary-btn btn-sm";
            saveBtn.textContent = "Update Report";
            saveBtn.addEventListener("click", async () => {
                await window.ScholarGoApi.request(`/admin/reports/${rep.id}`, {
                    method: "PUT",
                    body: { status: stSel.value, admin_resolution_note: noteInp.value.trim() }
                });
                loadAllAdminData();
            });

            card.append(h3, meta, body, noteInp, stSel, saveBtn);
            reportsList.appendChild(card);
        });
    }

    async function loadReviews() {
        const st = reviewFilter?.value || "";
        const url = st ? `/admin/reviews?status=${encodeURIComponent(st)}` : "/admin/reviews";
        const resp = await window.ScholarGoApi.request(url);
        const data = await resp.json().catch(() => ({}));
        reviewsList.replaceChildren();
        const items = data.reviews || [];
        if (!items.length) {
            reviewsList.textContent = "No reviewer feedback entries match that filter.";
            return;
        }
        items.forEach((rev) => {
            const card = document.createElement("article");
            card.className = "scholarship-card";
            const h3 = document.createElement("h3");
            h3.textContent = `${rev.author_name}${rev.author_role ? ` (${rev.author_role})` : ""}`;
            const meta = document.createElement("div");
            meta.className = "scholarship-meta";
            meta.textContent = `Status: ${rev.moderation_status} | Publish consent: ${rev.consent_to_publish ? "YES" : "NO"}`;
            const body = document.createElement("p");
            body.textContent = rev.comment_text;

            const actions = document.createElement("div");
            actions.className = "card-actions";
            [["approve", "Approve", "primary-btn"], ["hide", "Hide", "btn-subtle"], ["reject", "Reject", "btn-danger"]].forEach(([act, lbl, cls]) => {
                const b = document.createElement("button");
                b.type = "button";
                b.className = `${cls} btn-sm`;
                b.textContent = lbl;
                b.addEventListener("click", async () => {
                    await window.ScholarGoApi.request(`/admin/reviews/${rev.id}/moderate`, {
                        method: "POST",
                        body: { action: act }
                    });
                    loadAllAdminData();
                });
                actions.appendChild(b);
            });

            const delBtn = document.createElement("button");
            delBtn.type = "button";
            delBtn.className = "btn-danger btn-sm";
            delBtn.textContent = "Delete";
            delBtn.addEventListener("click", async () => {
                await window.ScholarGoApi.request(`/admin/reviews/${rev.id}`, { method: "DELETE" });
                loadAllAdminData();
            });
            actions.appendChild(delBtn);

            card.append(h3, meta, body, actions);
            reviewsList.appendChild(card);
        });
    }

    async function loadAuditLogs() {
        const resp = await window.ScholarGoApi.request("/admin/audit-logs");
        const data = await resp.json().catch(() => ({}));
        auditList.replaceChildren();
        const logs = data.logs || [];
        if (!logs.length) {
            auditList.textContent = "No audit logs recorded.";
            return;
        }
        const table = document.createElement("table");
        table.className = "admin-table";
        const thead = document.createElement("thead");
        const hr = document.createElement("tr");
        ["Timestamp", "Type & Action", "Scheme", "Reviewer", "Summary"].forEach((col) => {
            const th = document.createElement("th");
            th.scope = "col";
            th.textContent = col;
            hr.appendChild(th);
        });
        thead.appendChild(hr);
        const tbody = document.createElement("tbody");
        logs.forEach((log) => {
            const tr = document.createElement("tr");
            [
                log.created_at || "",
                `${log.record_type}:${log.action}`,
                log.scheme_code || "—",
                log.admin_name || "Admin",
                log.change_summary || ""
            ].forEach((val) => {
                const td = document.createElement("td");
                td.textContent = String(val);
                tr.appendChild(td);
            });
            tbody.appendChild(tr);
        });
        table.append(thead, tbody);
        auditList.appendChild(table);
    }

    async function loadAllAdminData() {
        await Promise.all([loadCatalogue(), loadReports(), loadReviews(), loadAuditLogs()]);
    }

    form?.addEventListener("submit", async (e) => {
        e.preventDefault();
        formFeedback.textContent = "Validating and saving...";
        const editingId = document.getElementById("admEditingId").value;
        const maxIncRaw = document.getElementById("admMaxIncome").value.trim();

        const payload = {
            scheme_code: document.getElementById("admSchemeCode").value.trim(),
            name: document.getElementById("admName").value.trim(),
            provider: document.getElementById("admProvider").value.trim(),
            provider_country: document.getElementById("admProviderCountry").value.trim(),
            provider_type: document.getElementById("admProviderType").value,
            funding_type: document.getElementById("admFundingType")?.value || "varies",
            amount: document.getElementById("admAmount").value.trim(),
            award_currency: document.getElementById("admAwardCurrency").value.trim(),
            academic_grading_scale: document.getElementById("admGradingScale").value,
            education_levels: document.getElementById("admEduLevels").value.split(",").map((x) => x.trim()).filter(Boolean),
            eligible_states: document.getElementById("admEligibleStates").value.split(",").map((x) => x.trim()).filter(Boolean),
            citizenship_scope: document.getElementById("admCitizenshipScope").value,
            eligible_citizenships: document.getElementById("admEligibleCitizenships").value.split(",").map((x) => x.trim()).filter(Boolean),
            residence_scope: document.getElementById("admResidenceScope").value,
            eligible_residences: document.getElementById("admEligibleResidences").value.split(",").map((x) => x.trim()).filter(Boolean),
            destination_scope: document.getElementById("admDestinationScope").value,
            study_destinations: document.getElementById("admStudyDestinations").value.split(",").map((x) => x.trim()).filter(Boolean),
            eligible_courses: document.getElementById("admCourses").value.trim(),
            income_limit_text: document.getElementById("admIncomeText").value.trim(),
            max_family_income: maxIncRaw === "" ? null : Number(maxIncRaw),
            application_status: document.getElementById("admAppStatus").value,
            application_open_date: document.getElementById("admOpenDate").value || null,
            application_deadline: document.getElementById("admDeadline").value || null,
            deadline_time: document.getElementById("admDeadlineTime").value.trim() || null,
            deadline_timezone: document.getElementById("admDeadlineTz").value.trim() || "Asia/Kolkata",
            verification_level: document.getElementById("admVerificationLevel")?.value || "date_unverified",
            last_verified: document.getElementById("admLastVerified").value.trim(),
            academic_cycle: document.getElementById("admAcademicCycle").value.trim(),
            official_application_url: document.getElementById("admAppUrl").value.trim(),
            official_source_url: document.getElementById("admSourceUrl").value.trim(),
            description: document.getElementById("admDescription").value.trim(),
            eligibility_rules: document.getElementById("admEligibilityRules").value.trim(),
            verification_notes: document.getElementById("admVerificationNotes").value.trim(),
            rules_json: document.getElementById("admRulesJson").value.trim()
        };

        const path = editingId ? `/admin/scholarships/${editingId}` : "/admin/scholarships";
        const method = editingId ? "PUT" : "POST";
        const resp = await window.ScholarGoApi.request(path, { method, body: payload });
        const data = await resp.json().catch(() => ({}));
        if (resp.ok) {
            formFeedback.textContent = data.message || "Saved.";
            resetScholarshipForm();
            loadAllAdminData();
        } else {
            const errs = Array.isArray(data.errors) ? ` (${data.errors.join("; ")})` : "";
            formFeedback.textContent = `${data.message || "Save failed."}${errs}`;
        }
    });

    searchInput?.addEventListener("input", loadCatalogue);
    reportFilter?.addEventListener("change", loadReports);
    reviewFilter?.addEventListener("change", loadReviews);

    function handleAuth(user) {
        if (!user) {
            workspace.hidden = true;
            accessBanner.className = "notice-banner is-warn";
            accessBanner.textContent = "Sign in with an administrator account to access this console.";
            return;
        }
        if (user.role !== "admin") {
            workspace.hidden = true;
            accessBanner.className = "notice-banner is-err";
            accessBanner.textContent = "403 Forbidden — Administrator role required.";
            return;
        }
        accessBanner.className = "notice-banner is-ok";
        accessBanner.textContent = `Signed in as Administrator: ${user.full_name}`;
        workspace.hidden = false;
        loadAllAdminData();
    }

    document.addEventListener("scholargo:auth-changed", (e) => handleAuth(e.detail?.user || null));
    if (window.ScholarGoAuth) {
        window.ScholarGoAuth.ready().then((s) => handleAuth(s?.user || null));
    }
});
