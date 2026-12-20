// ==========================================
// SCHOLARGO — MOCK-ONLY DONATE DEMO PREVIEW
// Strictly client-side simulation. Never collects or sends payment details.
// ==========================================

document.addEventListener("DOMContentLoaded", () => {
    const form = document.getElementById("mockDonateForm");
    const resultEl = document.getElementById("mockDonateResult");
    if (!form || !resultEl) return;

    const FOCUS_LABELS = {
        verification: "Catalogue Verification Research",
        accessibility: "Accessibility & Localization",
        infrastructure: "Server & Open Data Maintenance"
    };

    function renderMockPreview() {
        const currency = (document.getElementById("mockCurrency")?.value || "INR").trim();
        const frequency = (document.getElementById("mockFrequency")?.value || "one_time").trim();
        const rawAmt = Number(document.getElementById("mockAmount")?.value || 0);
        const focusKey = (document.getElementById("mockFocus")?.value || "verification").trim();
        const note = (document.getElementById("mockNote")?.value || "").trim();

        resultEl.replaceChildren();
        if (!Number.isFinite(rawAmt) || rawAmt <= 0) {
            resultEl.className = "notice-banner is-err mock-donate-result";
            resultEl.textContent = "Enter a positive illustrative amount for the demo preview.";
            resultEl.hidden = false;
            return;
        }

        resultEl.className = "notice-banner is-ok mock-donate-result";
        const heading = document.createElement("strong");
        heading.textContent = "Simulated Demo Receipt (No Real Payment Processed): ";
        const body = document.createElement("span");
        const freqText = frequency === "monthly" ? "monthly example" : "one-time example";
        const focusLabel = FOCUS_LABELS[focusKey] || "Open Access";
        body.textContent = `Simulated ${currency} ${rawAmt.toLocaleString()} (${freqText}) allocated in preview to "${focusLabel}". Zero payment credentials were requested or charged.`;
        resultEl.append(heading, body);

        if (note) {
            const noteLine = document.createElement("p");
            noteLine.className = "donate-preview-note";
            noteLine.textContent = `Preview note: ${note}`;
            resultEl.appendChild(noteLine);
        }
        resultEl.hidden = false;
    }

    document.querySelectorAll(".tier-preview-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
            const cur = btn.getAttribute("data-tier-currency") || "INR";
            const amt = btn.getAttribute("data-tier-amount") || "500";
            const freq = btn.getAttribute("data-tier-frequency") || "monthly";
            const focus = btn.getAttribute("data-tier-focus") || "verification";
            const curEl = document.getElementById("mockCurrency");
            const amtEl = document.getElementById("mockAmount");
            const freqEl = document.getElementById("mockFrequency");
            const focusEl = document.getElementById("mockFocus");
            if (curEl) curEl.value = cur;
            if (amtEl) amtEl.value = amt;
            if (freqEl) freqEl.value = freq;
            if (focusEl) focusEl.value = focus;
            renderMockPreview();
            form.scrollIntoView({ behavior: "smooth", block: "center" });
        });
    });

    form.addEventListener("submit", (event) => {
        event.preventDefault();
        renderMockPreview();
    });
});
