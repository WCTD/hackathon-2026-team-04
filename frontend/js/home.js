// ==========================================
// SCHOLARGO — HOMEPAGE SNAPSHOT, DASHBOARD, SINGLE ROTATING REVIEW RIBBON & REVIEWS
// ==========================================

const FEATURED_REVIEWERS = Object.freeze([
    {
        id: "reviewer-1",
        portraitWebp: "images/reviews/reviewer-1-portrait.webp",
        portraitFallback: "images/reviews/reviewer-1-portrait.jpg",
        alt: "Portrait of a ScholarGo Reviewer",
        quote: "Website was great, navigable and refined unlike any government platform. The idea is really really revolutionary in a good way. The AI assistant is not just an LLM too.",
        attribution: "ScholarGo Reviewer",
        subtitle: "Featured Review",
        variant: "is-wide"
    },
    {
        id: "reviewer-2",
        portraitWebp: "images/reviews/reviewer-2-portrait.webp",
        portraitFallback: "images/reviews/reviewer-2-portrait.jpg",
        alt: "Portrait of a ScholarGo Reviewer",
        quote: "ScholarGO made finding scholarships so easy. I found options I never would have discovered on my own.",
        attribution: "ScholarGo Reviewer",
        subtitle: "Featured Review",
        variant: "is-compact"
    },
    {
        id: "reviewer-3",
        portraitWebp: "images/reviews/reviewer-3-portrait.webp",
        portraitFallback: "images/reviews/reviewer-3-portrait.jpg",
        alt: "Portrait of a ScholarGo Reviewer",
        quote: "One of the best ideas I've seen by far. It's literally a fabulous site, I matched with more than 3 eligible scholarships under half a minute!",
        attribution: "ScholarGo Reviewer",
        subtitle: "Featured Review",
        variant: ""
    }
]);

document.addEventListener("DOMContentLoaded", () => {
    const reviewsListEl = document.getElementById("approvedReviewsList");
    const reviewForm = document.getElementById("reviewFeedbackForm");
    const reviewStatus = document.getElementById("reviewFormStatus");

    function buildRibbonCard(reviewer, isClone) {
        const card = document.createElement("article");
        card.className = `ribbon-card${reviewer.variant ? ` ${reviewer.variant}` : ""}${isClone ? " ribbon-card-clone" : ""}`;
        if (isClone) {
            card.setAttribute("aria-hidden", "true");
        } else {
            card.setAttribute("tabindex", "0");
        }

        const quoteRow = document.createElement("div");
        quoteRow.className = "ribbon-card-quote-row";

        const mark = document.createElement("span");
        mark.className = "ribbon-quote-mark";
        mark.setAttribute("aria-hidden", "true");
        mark.textContent = "“";

        const quote = document.createElement("p");
        quote.className = "ribbon-quote-body";
        quote.textContent = reviewer.quote;

        quoteRow.append(mark, quote);

        const footer = document.createElement("div");
        footer.className = "ribbon-card-footer";

        if (reviewer.portraitWebp) {
            const picture = document.createElement("picture");
            const webpSrc = document.createElement("source");
            webpSrc.srcset = reviewer.portraitWebp;
            webpSrc.type = "image/webp";

            const img = document.createElement("img");
            img.src = reviewer.portraitFallback;
            img.alt = isClone ? "" : reviewer.alt;
            img.className = "ribbon-avatar";
            img.width = 54;
            img.height = 54;
            img.loading = "eager";
            img.decoding = "async";

            picture.append(webpSrc, img);
            footer.appendChild(picture);
        } else {
            const badge = document.createElement("span");
            badge.className = "ribbon-avatar-monogram";
            badge.setAttribute("aria-hidden", "true");
            badge.textContent = String(reviewer.attribution || "R").trim().charAt(0).toUpperCase();
            footer.appendChild(badge);
        }

        const meta = document.createElement("div");
        meta.className = "ribbon-author-meta";

        const author = document.createElement("span");
        author.className = "ribbon-author-label";
        author.textContent = reviewer.attribution;

        const tag = document.createElement("span");
        tag.className = "ribbon-author-sub";
        tag.textContent = reviewer.subtitle || "Community Review";

        meta.append(author, tag);
        footer.appendChild(meta);
        card.append(quoteRow, footer);
        return card;
    }

    function renderReviewerRibbon(approvedReviews = []) {
        const primaryTrack = document.getElementById("reviewerRibbonTrackPrimary");
        if (!primaryTrack) return;

        primaryTrack.replaceChildren();

        const extraItems = (approvedReviews || [])
            .filter((rev) => rev && rev.comment_text && rev.author_name)
            .map((rev, idx) => ({
                id: `approved-${rev.id || idx}`,
                portraitWebp: null,
                portraitFallback: null,
                alt: "",
                quote: String(rev.comment_text).trim(),
                attribution: String(rev.author_name).trim(),
                subtitle: rev.author_role ? String(rev.author_role).trim() : "Community Review",
                variant: idx % 2 === 0 ? "is-compact" : ""
            }));

        const uniqueReviews = [...FEATURED_REVIEWERS, ...extraItems];
        const durationSec = Math.max(32, uniqueReviews.length * 12);

        // Primary group holds each unique review once; duplicated group provides zero-jump CSS loop
        const groupA = document.createElement("div");
        groupA.className = "ribbon-group";
        uniqueReviews.forEach((rev) => groupA.appendChild(buildRibbonCard(rev, false)));

        const groupB = document.createElement("div");
        groupB.className = "ribbon-group";
        groupB.setAttribute("aria-hidden", "true");
        uniqueReviews.forEach((rev) => groupB.appendChild(buildRibbonCard(rev, true)));

        primaryTrack.style.animationDuration = `${durationSec}s`;
        primaryTrack.append(groupA, groupB);
    }

    let heroMapMounted = false;
    function mountHeroWorldMap(impactData = null) {
        if (heroMapMounted) return;
        const mapMount = document.getElementById("homeWorldMapMount");
        if (!mapMount || !window.ScholarGoWorldMap?.mount) return;
        heroMapMounted = true;
        window.ScholarGoWorldMap.mount(mapMount, {
            impactData: impactData || undefined,
            variant: "hero"
        });
    }

    function applyImpactMetricsToDom(data) {
        if (!data || !data.metrics) return;
        const m = data.metrics;
        const setTxt = (id, val) => {
            const el = document.getElementById(id);
            if (el && val !== undefined && val !== null) el.textContent = String(val);
        };
        const sourceCount = m.catalogue_scholarships_with_source_refs ?? m.catalogue_scholarships_verified_sources;
        const activeCount = m.catalogue_scholarships_active;
        const countriesCount = m.countries_covered_count ?? 1;

        const heroSummaryEl = document.getElementById("heroLiveSummary");
        if (heroSummaryEl && activeCount !== undefined && sourceCount !== undefined) {
            heroSummaryEl.textContent = `${activeCount} active schemes • ${sourceCount} verified HTTPS sources • ${countriesCount} countries covered`;
        }

        setTxt("impactStripActive", activeCount);
        setTxt("impactStripCrossBorder", m.confirmed_cross_border_scholarships);
        setTxt("impactStripCountries", countriesCount);
        setTxt("impactStripSources", sourceCount);
        setTxt("impactStripExams", m.official_exam_schedules);
    }

    async function loadImpactSnapshot() {
        const cached = window.ScholarGoWorldMap?.getCachedSummary?.();
        if (cached && cached.impactData) {
            applyImpactMetricsToDom(cached.impactData);
        }

        try {
            const data = window.ScholarGoWorldMap?.resolveLiveMapData
                ? (await window.ScholarGoWorldMap.resolveLiveMapData()).impactData
                : await window.ScholarGoApi.request("/impact").then((r) => (r.ok ? r.json().catch(() => ({})) : {}));
            if (data && data.metrics) {
                applyImpactMetricsToDom(data);
            }
        } catch {
            // Non-blocking metrics fallback
        }
    }

    async function loadStudentDashboard(user) {
        const section = document.getElementById("studentDashboardSection");
        if (!section) return;
        if (!user) {
            section.hidden = true;
            return;
        }
        try {
            const resp = await window.ScholarGoApi.request("/account/dashboard");
            const data = await resp.json().catch(() => ({}));
            if (!resp.ok || !data.summary) {
                section.hidden = true;
                return;
            }
            const s = data.summary;
            document.getElementById("dashSavedCount").textContent = String(s.saved_count || 0);
            document.getElementById("dashTrackedCount").textContent = String(s.tracked_count || 0);
            document.getElementById("dashChecklistDone").textContent = `${s.checklist_completed || 0} / ${s.checklist_total || 0}`;
            document.getElementById("dashDueReminders").textContent = String(s.due_reminders || 0);
            document.getElementById("dashConsentNote").textContent = s.profile_consent
                ? `Profile storage consent is ON (${s.profile_filled_count || 0} fields saved). Timezone: ${data.user?.timezone || "Asia/Kolkata"}.`
                : "Profile storage consent is OFF (your student profile details are not stored permanently).";
            section.hidden = false;
        } catch {
            section.hidden = true;
        }
    }

    async function loadApprovedReviews() {
        const feedbackSection = document.getElementById("reviewerFeedbackSection");
        const primaryTrack = document.getElementById("reviewerRibbonTrackPrimary");
        if (!reviewsListEl && !primaryTrack) return;
        if (reviewsListEl) reviewsListEl.replaceChildren();
        try {
            const resp = await window.ScholarGoApi.request("/reviews");
            const data = await resp.json().catch(() => ({}));
            const reviews = Array.isArray(data.reviews) ? data.reviews : [];
            if (reviews.length) {
                renderReviewerRibbon(reviews);
            }
            if (!reviewsListEl) return;
            if (!reviews.length) {
                reviewsListEl.hidden = true;
                if (feedbackSection) {
                    feedbackSection.classList.add("is-no-approved-reviews");
                }
                return;
            }

            reviewsListEl.hidden = false;
            if (feedbackSection) {
                feedbackSection.classList.remove("is-no-approved-reviews");
            }

            reviews.forEach((rev) => {
                const card = document.createElement("article");
                card.className = "review-stream-item";

                const quote = document.createElement("p");
                quote.className = "review-quote-text";
                quote.textContent = `"${rev.comment_text}"`;

                const author = document.createElement("p");
                author.className = "review-author-line";
                author.textContent = rev.author_role
                    ? `${rev.author_name} — ${rev.author_role}`
                    : rev.author_name;

                card.append(quote, author);
                reviewsListEl.appendChild(card);
            });
        } catch {
            if (!reviewsListEl) return;
            const err = document.createElement("p");
            err.className = "notice-banner is-warn review-empty-span";
            err.textContent = "Unable to load community feedback right now.";
            reviewsListEl.appendChild(err);
        }
    }

    reviewForm?.addEventListener("submit", async (event) => {
        event.preventDefault();
        const name = (document.getElementById("reviewAuthorName")?.value || "").trim();
        const role = (document.getElementById("reviewAuthorRole")?.value || "").trim();
        const comment = (document.getElementById("reviewCommentText")?.value || "").trim();
        const consent = Boolean(document.getElementById("reviewConsentCheckbox")?.checked);
        const submitBtn = document.getElementById("reviewSubmitBtn");

        if (name.length < 2) {
            reviewStatus.textContent = "Please enter your name (at least 2 characters).";
            return;
        }
        if (comment.length < 10) {
            reviewStatus.textContent = "Please enter at least 10 characters of feedback.";
            return;
        }
        if (!consent) {
            reviewStatus.textContent = "Explicit publication consent is required to submit feedback.";
            return;
        }

        if (submitBtn) submitBtn.disabled = true;
        reviewStatus.textContent = "Submitting feedback...";
        try {
            const resp = await window.ScholarGoApi.request("/reviews", {
                method: "POST",
                body: {
                    author_name: name,
                    author_role: role,
                    comment_text: comment,
                    consent_to_publish: true
                }
            });
            const data = await resp.json().catch(() => ({}));
            if (resp.ok) {
                reviewForm.reset();
                reviewStatus.textContent = data.message || "Feedback submitted for administrator moderation.";
            } else {
                reviewStatus.textContent = data.message || "Could not submit feedback.";
            }
        } catch {
            reviewStatus.textContent = "Network error while submitting feedback.";
        } finally {
            if (submitBtn) submitBtn.disabled = false;
        }
    });

    async function populateQuickMatcherCountries() {
        const citSel = document.getElementById("qmCitizenship");
        const destGroup = document.getElementById("qmDestCountryGroup");
        if (!citSel && !destGroup) return;
        try {
            let countries = [];
            if (window.ScholarGoWorldMap?.getCountries) {
                countries = await window.ScholarGoWorldMap.getCountries();
            } else {
                const resp = await window.ScholarGoApi.request("/countries");
                const data = await resp.json().catch(() => ({}));
                countries = Array.isArray(data.countries) ? data.countries : [];
            }
            if (!countries.length) return;

            if (citSel) {
                const existing = new Set(Array.from(citSel.options).map((o) => o.value));
                const frag = document.createDocumentFragment();
                countries.forEach((c) => {
                    if (existing.has(c.code)) return;
                    const opt = document.createElement("option");
                    opt.value = c.code;
                    opt.textContent = `${c.name} (${c.code})`;
                    frag.appendChild(opt);
                });
                citSel.appendChild(frag);
            }

            if (destGroup) {
                const frag = document.createDocumentFragment();
                countries.forEach((c) => {
                    const opt = document.createElement("option");
                    opt.value = c.code;
                    opt.textContent = `${c.name} (${c.code})`;
                    frag.appendChild(opt);
                });
                destGroup.replaceChildren(frag);
            }
        } catch {
            // Non-blocking fallback retains India & Any options
        }
    }

    function formatQuickFundingLabel(raw) {
        const map = {
            fully_funded: "Fully Funded",
            partially_funded: "Partially Funded",
            tuition_only: "Tuition Only",
            stipend_only: "Stipend Only",
            grant: "Grant",
            varies: "Varies by Award"
        };
        const key = String(raw || "").trim().toLowerCase();
        return map[key] || "Funding Verified";
    }

    function buildQuickMatchCard(sch) {
        const card = document.createElement("article");
        card.className = "qm-card";

        const topMeta = document.createElement("div");
        topMeta.className = "qm-card-meta";

        const matchBadge = document.createElement("span");
        const st = String(sch.match_status || "");
        matchBadge.className = st === "likely_match"
            ? "badge badge-ok"
            : (st === "not_eligible" ? "badge badge-warn" : "badge badge-info");
        matchBadge.textContent = sch.status_label || "Eligibility Check";

        const cycleBadge = document.createElement("span");
        cycleBadge.className = "badge badge-neutral";
        cycleBadge.textContent = window.ScholarGoApi?.formatAvailabilityText
            ? window.ScholarGoApi.formatAvailabilityText(sch)
            : (sch.availability_label || "Annual Cycle");

        topMeta.append(matchBadge, cycleBadge);

        const title = document.createElement("h3");
        title.className = "qm-card-title";
        title.textContent = sch.name || "Scholarship";

        const providerLine = document.createElement("p");
        providerLine.className = "qm-card-provider";
        providerLine.textContent = `${sch.provider || "Official Provider"}${sch.provider_country ? ` • ${sch.provider_country}` : ""}`;

        const awardLine = document.createElement("p");
        awardLine.className = "qm-card-award";
        const amountTxt = sch.amount || "See official award details";
        const fundingTxt = formatQuickFundingLabel(sch.funding_type);
        awardLine.textContent = `${amountTxt} (${fundingTxt})`;

        const xrayStrip = window.ScholarGoApi?.buildEligibilityXrayStrip
            ? window.ScholarGoApi.buildEligibilityXrayStrip(sch, { compact: true })
            : null;

        const actions = document.createElement("div");
        actions.className = "qm-card-actions";

        const inspectLink = document.createElement("a");
        inspectLink.href = `pages/discover.html?search=${encodeURIComponent(sch.name || "")}`;
        inspectLink.className = "secondary-btn btn-sm";
        inspectLink.textContent = "Inspect Details →";
        actions.appendChild(inspectLink);

        const safeUrl = window.ScholarGoApi?.safeHttpsUrl(sch.official_application_url || sch.official_source_url);
        if (safeUrl) {
            const sourceLink = document.createElement("a");
            sourceLink.href = safeUrl;
            sourceLink.target = "_blank";
            sourceLink.rel = "noopener noreferrer";
            sourceLink.className = "qm-source-link";
            sourceLink.textContent = "Official Source ↗";
            actions.appendChild(sourceLink);
        }

        if (xrayStrip) {
            card.append(topMeta, title, providerLine, awardLine, xrayStrip, actions);
        } else {
            card.append(topMeta, title, providerLine, awardLine, actions);
        }
        return card;
    }

    function initHeroQuickMatcher() {
        const qmForm = document.getElementById("heroQuickMatchForm");
        const qmResults = document.getElementById("heroQuickMatchResults");
        const qmLoaderSlot = document.getElementById("heroQuickMatchLoaderSlot");
        const qmBtn = document.getElementById("heroQuickMatchBtn");
        if (!qmForm || !qmResults) return;

        populateQuickMatcherCountries();

        qmForm.addEventListener("submit", async (event) => {
            event.preventDefault();
            const citizenship = (document.getElementById("qmCitizenship")?.value || "").trim().toUpperCase();
            const education = (document.getElementById("qmEducation")?.value || "").trim().toLowerCase();
            const destRaw = (document.getElementById("qmDestinationScope")?.value || "").trim();

            const apiParams = new URLSearchParams();
            const handoffParams = new URLSearchParams();

            if (citizenship) {
                apiParams.set("citizenship", citizenship);
                handoffParams.set("citizenship", citizenship);
            }
            if (education) {
                apiParams.set("education", education);
                handoffParams.set("education", education);
            }
            if (destRaw === "__DOMESTIC__") {
                apiParams.set("destination_scope", "domestic");
                handoffParams.set("destination_scope", "domestic");
                if (citizenship) {
                    apiParams.set("destination", citizenship);
                    handoffParams.set("destination", citizenship);
                }
            } else if (destRaw === "__INTERNATIONAL__") {
                apiParams.set("destination_scope", "international");
                handoffParams.set("destination_scope", "international");
            } else if (destRaw) {
                apiParams.set("destination", destRaw.toUpperCase());
                handoffParams.set("destination", destRaw.toUpperCase());
            }

            apiParams.set("per_page", "3");
            apiParams.set("sort", "relevance");

            if (qmBtn) qmBtn.disabled = true;
            qmResults.hidden = true;
            qmResults.replaceChildren();

            const loader = window.ScholarGoMotion?.createContextualLoader && qmLoaderSlot
                ? window.ScholarGoMotion.createContextualLoader({
                    container: qmLoaderSlot,
                    context: "discover",
                    compact: true,
                    initialQuote: "Matching eligibility criteria against live catalogue..."
                })
                : null;

            try {
                const resp = await window.ScholarGoApi.request(`/scholarships?${apiParams.toString()}`);
                const data = await resp.json().catch(() => ({}));
                qmResults.replaceChildren();
                qmResults.hidden = false;

                if (!resp.ok) {
                    const err = document.createElement("p");
                    err.className = "notice-banner is-err";
                    err.textContent = data.message || "Unable to evaluate matches right now.";
                    qmResults.appendChild(err);
                    return;
                }

                const items = Array.isArray(data.scholarships) ? data.scholarships.slice(0, 3) : [];
                const totalMatched = Number(data.total_matched ?? data.count ?? items.length);
                const eligibleTotal = Number(data.eligible_total_count ?? totalMatched);

                const head = document.createElement("div");
                head.className = "qm-results-head";

                const summary = document.createElement("p");
                summary.className = "qm-results-summary";
                summary.textContent = eligibleTotal > 0
                    ? `Matched ${eligibleTotal} verified scheme${eligibleTotal === 1 ? "" : "s"} — showing top ${items.length}`
                    : "No direct matches with those exact filters — try broadening your study level or destination.";

                const discoverUrl = handoffParams.toString()
                    ? `pages/discover.html?${handoffParams.toString()}`
                    : "pages/discover.html";

                const viewAllLink = document.createElement("a");
                viewAllLink.href = discoverUrl;
                viewAllLink.id = "heroViewAllMatchesLink";
                viewAllLink.className = "primary-btn btn-sm";
                viewAllLink.textContent = eligibleTotal > 0
                    ? `View All ${eligibleTotal} Matches in Discover →`
                    : "Open Discover with All Filters →";

                head.append(summary, viewAllLink);
                qmResults.appendChild(head);

                if (eligibleTotal > 0 && items.length > 0) {
                    const grid = document.createElement("div");
                    grid.className = "qm-cards-grid";
                    items.forEach((sch) => grid.appendChild(buildQuickMatchCard(sch)));
                    qmResults.appendChild(grid);
                } else {
                    const hintBox = document.createElement("div");
                    hintBox.className = "qm-empty-guidance";
                    const p = document.createElement("p");
                    p.textContent = "Switch Study Level to \"Any Study Level\" or Destination Scope to \"Any Destination\" to inspect global schemes, or ask the AI Assistant for tailored guidance.";
                    const a = document.createElement("a");
                    a.href = "pages/assistant.html";
                    a.className = "secondary-btn btn-sm";
                    a.textContent = "Ask AI Assistant →";
                    hintBox.append(p, a);
                    qmResults.appendChild(hintBox);
                }
            } catch {
                qmResults.replaceChildren();
                qmResults.hidden = false;
                const err = document.createElement("p");
                err.className = "notice-banner is-err";
                err.textContent = "Could not connect to ScholarGo matching API. Please retry.";
                qmResults.appendChild(err);
            } finally {
                loader?.stop();
                if (qmBtn) qmBtn.disabled = false;
            }
        });
    }

    document.addEventListener("scholargo:auth-changed", (event) => {
        loadStudentDashboard(event.detail?.user || null);
    });

    renderReviewerRibbon();
    mountHeroWorldMap(null);
    loadImpactSnapshot();
    loadApprovedReviews();
    initHeroQuickMatcher();
    if (window.ScholarGoAuth) {
        window.ScholarGoAuth.ready().then((state) => loadStudentDashboard(state?.user || null));
    }
});
