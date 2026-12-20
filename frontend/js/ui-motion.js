// ==========================================
// SCHOLARGO — 60FPS INTERACTIVE LAVA LAMP & GPU MOTION SYSTEM
// Interactive 60fps pointer/scroll fluid blobs + reveals + contextual AI orbital loader
// ==========================================

(function () {
    "use strict";

    const QUOTE_SETS = {
        discover: [
            "Searching for scholarships...",
            "Matching eligibility criteria to your profile...",
            "Verifying funding coverage & deadlines...",
            "Ranking highest-fit opportunities..."
        ],
        assistant: [
            "Looking into your budget...",
            "Analyzing tailored recommendations...",
            "Structuring your personalized guidance..."
        ],
        impact: [
            "Crunching global equity metrics...",
            "Comparing funding & deadline timelines...",
            "Aggregating SDG 4 & SDG 10 benchmarks..."
        ],
        compare: [
            "Comparing funding & deadline timelines...",
            "Crunching global equity metrics...",
            "Aligning eligibility criteria side-by-side..."
        ]
    };

    const REVEAL_SELECTOR = [
        "main .editorial-band",
        "main .home-section",
        "main .editorial-feature-row",
        "main .timeline-row",
        "main .tracker-row",
        "main .impact-chart-card",
        "main .saved-strip-row",
        "main .pricing-tier"
    ].join(", ");

    let activeObserver = null;
    let lavaController = null;

    function prefersReducedMotion() {
        return Boolean(
            window.matchMedia &&
            window.matchMedia("(prefers-reduced-motion: reduce)").matches
        );
    }

    function mountInteractiveLavaLamp() {
        if (document.querySelector(".ambient-lava")) return;

        const container = document.createElement("div");
        container.className = "ambient-lava";
        container.setAttribute("aria-hidden", "true");

        let vw = window.innerWidth || 1280;
        let vh = window.innerHeight || 800;
        const size = vw <= 768 ? 240 : 340;

        const el = document.createElement("div");
        el.className = "lava-blob lava-blob-pointer";
        const skin = document.createElement("div");
        skin.className = "lava-blob-skin";
        el.appendChild(skin);
        container.appendChild(el);

        if (document.body.firstChild) {
            document.body.insertBefore(container, document.body.firstChild);
        } else {
            document.body.appendChild(container);
        }

        let pointerX = vw * 0.5;
        let pointerY = vh * 0.38;
        let curX = pointerX;
        let curY = pointerY;
        let curScale = 1;
        let targetScale = 1;
        let pointerActive = false;
        let rafId = null;
        let lastTs = 0;
        let frameCount = 0;

        function paintPointerGlow() {
            const tx = curX - size * 0.5;
            const ty = curY - size * 0.5;
            el.style.transform = `translate3d(${tx.toFixed(1)}px, ${ty.toFixed(1)}px, 0) scale(${curScale.toFixed(3)})`;
        }

        el.style.opacity = "0";
        paintPointerGlow();

        function ensureLoop() {
            if (prefersReducedMotion() || document.hidden || rafId !== null) return;
            lastTs = 0;
            rafId = window.requestAnimationFrame(tick);
        }

        function tick(ts) {
            if (prefersReducedMotion() || document.hidden) {
                rafId = null;
                return;
            }
            if (!lastTs) lastTs = ts;
            const dt = Math.min(0.05, Math.max(0.004, (ts - lastTs) / 1000));
            lastTs = ts;
            frameCount += 1;

            const ease = 1 - Math.exp(-14 * dt);
            curX += (pointerX - curX) * ease;
            curY += (pointerY - curY) * ease;
            targetScale += (1 - targetScale) * (1 - Math.exp(-8 * dt));
            curScale += (targetScale - curScale) * (1 - Math.exp(-12 * dt));

            paintPointerGlow();

            const settled =
                Math.abs(pointerX - curX) < 0.35 &&
                Math.abs(pointerY - curY) < 0.35 &&
                Math.abs(1 - curScale) < 0.003;

            if (settled) {
                curX = pointerX;
                curY = pointerY;
                curScale = 1;
                paintPointerGlow();
                rafId = null;
                return;
            }

            rafId = window.requestAnimationFrame(tick);
        }

        window.addEventListener("resize", () => {
            vw = window.innerWidth || 1280;
            vh = window.innerHeight || 800;
            if (!pointerActive) {
                pointerX = vw * 0.5;
                pointerY = vh * 0.38;
                curX = pointerX;
                curY = pointerY;
                paintPointerGlow();
            }
        }, { passive: true });

        window.addEventListener("pointermove", (e) => {
            pointerX = e.clientX;
            pointerY = e.clientY;
            if (!pointerActive) {
                pointerActive = true;
                el.style.opacity = "0.88";
            }
            if (prefersReducedMotion()) {
                curX = pointerX;
                curY = pointerY;
                paintPointerGlow();
                return;
            }
            ensureLoop();
        }, { passive: true });

        window.addEventListener("pointerleave", () => {
            pointerActive = false;
            el.style.opacity = "0";
        }, { passive: true });

        window.addEventListener("pointerdown", (e) => {
            pointerX = e.clientX;
            pointerY = e.clientY;
            pointerActive = true;
            el.style.opacity = "0.95";
            targetScale = 1.16;
            if (prefersReducedMotion()) {
                curX = pointerX;
                curY = pointerY;
                paintPointerGlow();
                return;
            }
            ensureLoop();
        }, { passive: true });

        document.addEventListener("visibilitychange", () => {
            document.body.classList.toggle("is-page-hidden", document.hidden);
            if (document.hidden && rafId !== null) {
                window.cancelAnimationFrame(rafId);
                rafId = null;
            }
        });

        lavaController = {
            getState: () => ({
                blobCount: 1,
                running: rafId !== null,
                frameCount,
                pointerActive,
                pointerX: Math.round(pointerX),
                pointerY: Math.round(pointerY)
            })
        };
    }

    function revealElement(el, staggerIndex = 0) {
        if (staggerIndex > 0) {
            el.style.transitionDelay = `${Math.min(staggerIndex, 2) * 28}ms`;
        }
        el.classList.remove("sg-reveal-item");
        el.classList.add("is-revealed");
        if (activeObserver) activeObserver.unobserve(el);
    }

    function isNearViewport(el) {
        const rect = el.getBoundingClientRect();
        const vh = window.innerHeight || document.documentElement.clientHeight || 800;
        return rect.top <= vh * 1.35;
    }

    function observeReveals(root) {
        const scope = root && typeof root.querySelectorAll === "function" ? root : document;
        const targets = scope.querySelectorAll(REVEAL_SELECTOR);
        if (!targets.length) return;

        if (prefersReducedMotion() || typeof IntersectionObserver === "undefined") {
            targets.forEach((el) => revealElement(el));
            return;
        }

        if (!activeObserver) {
            activeObserver = new IntersectionObserver(
                (entries) => {
                    let batchIdx = 0;
                    entries.forEach((entry) => {
                        if (entry.isIntersecting || entry.boundingClientRect.top <= window.innerHeight * 1.2) {
                            revealElement(entry.target, batchIdx);
                            batchIdx += 1;
                        }
                    });
                },
                { threshold: 0.01, rootMargin: "0px 0px 120px 0px" }
            );
        }

        targets.forEach((el) => {
            if (el.classList.contains("is-revealed")) return;
            if (isNearViewport(el)) {
                revealElement(el);
            } else {
                el.classList.add("sg-reveal-item");
                activeObserver.observe(el);
            }
        });
    }

    function attachButtonRipples() {
        document.addEventListener("pointerdown", (e) => {
            if (prefersReducedMotion()) return;
            const btn = e.target.closest(".primary-btn, .secondary-btn, .btn-primary, .btn-secondary");
            if (!btn || btn.disabled) return;
            const rect = btn.getBoundingClientRect();
            const size = Math.max(rect.width, rect.height) * 1.4;
            const ripple = document.createElement("span");
            ripple.className = "sg-ripple";
            ripple.style.width = `${size}px`;
            ripple.style.height = `${size}px`;
            ripple.style.left = `${(e.clientX || rect.left + rect.width / 2) - rect.left - size / 2}px`;
            ripple.style.top = `${(e.clientY || rect.top + rect.height / 2) - rect.top - size / 2}px`;
            btn.appendChild(ripple);
            window.setTimeout(() => ripple.remove(), 460);
        }, { passive: true });
    }

    function attachPassiveRevealFallback() {
        let scheduled = false;
        window.addEventListener(
            "scroll",
            () => {
                if (scheduled) return;
                scheduled = true;
                window.requestAnimationFrame(() => {
                    scheduled = false;
                    document.querySelectorAll(".sg-reveal-item").forEach((el) => {
                        if (isNearViewport(el)) {
                            revealElement(el);
                        }
                    });
                });
            },
            { passive: true }
        );
    }

    function createContextualLoader(options) {
        const opts = options || {};
        const container = opts.container || null;
        const contextKey = String(opts.context || "discover").toLowerCase();
        const customQuotes = Array.isArray(opts.quotes) && opts.quotes.length
            ? opts.quotes
            : (QUOTE_SETS[contextKey] || QUOTE_SETS.discover);
        const intervalMs = Number(opts.intervalMs) > 400 ? Number(opts.intervalMs) : 1500;

        const loaderEl = document.createElement("div");
        loaderEl.className = opts.compact ? "sg-ai-loader sg-ai-loader-compact" : "sg-ai-loader";
        loaderEl.setAttribute("role", "status");
        loaderEl.setAttribute("aria-live", "polite");

        const orbital = document.createElement("div");
        orbital.className = "sg-ai-orbital";
        orbital.setAttribute("aria-hidden", "true");

        ["sg-ai-ring sg-ai-ring-1", "sg-ai-ring sg-ai-ring-2", "sg-ai-core"].forEach((cls) => {
            const span = document.createElement("span");
            span.className = cls;
            orbital.appendChild(span);
        });

        const copyWrap = document.createElement("div");
        copyWrap.className = "sg-ai-copy";

        const quoteEl = document.createElement("span");
        quoteEl.className = "sg-ai-quote";
        quoteEl.textContent = opts.initialQuote || customQuotes[0];

        copyWrap.appendChild(quoteEl);
        loaderEl.append(orbital, copyWrap);

        if (container) {
            if (opts.insertBefore && opts.insertBefore.parentNode === container) {
                container.insertBefore(loaderEl, opts.insertBefore);
            } else {
                container.appendChild(loaderEl);
            }
        }

        let stopped = false;
        let idx = 0;
        let fadeTimer = null;
        let rotateTimer = null;

        if (customQuotes.length > 1 && !prefersReducedMotion()) {
            rotateTimer = window.setInterval(() => {
                if (stopped) return;
                quoteEl.classList.add("is-fading");
                fadeTimer = window.setTimeout(() => {
                    if (stopped) return;
                    idx = (idx + 1) % customQuotes.length;
                    quoteEl.textContent = customQuotes[idx];
                    quoteEl.classList.remove("is-fading");
                }, 180);
            }, intervalMs);
        }

        return {
            element: loaderEl,
            setQuote(msg) {
                if (!stopped && msg) {
                    quoteEl.textContent = String(msg);
                }
            },
            stop() {
                if (stopped) return;
                stopped = true;
                if (rotateTimer !== null) {
                    window.clearInterval(rotateTimer);
                    rotateTimer = null;
                }
                if (fadeTimer !== null) {
                    window.clearTimeout(fadeTimer);
                    fadeTimer = null;
                }
                if (loaderEl.parentNode) {
                    loaderEl.parentNode.removeChild(loaderEl);
                }
            }
        };
    }

    function initMotion() {
        mountInteractiveLavaLamp();
        observeReveals(document);
        attachPassiveRevealFallback();
        attachButtonRipples();
    }

    window.ScholarGoMotion = {
        QUOTE_SETS,
        createContextualLoader,
        observeReveals,
        getLavaState: () => (lavaController ? lavaController.getState() : null)
    };

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initMotion);
    } else {
        initMotion();
    }
})();
