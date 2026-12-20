// ==========================================
// SCHOLARGO — CENTRALIZED RUNTIME CONFIG
// ==========================================
// Override window.SCHOLARGO_API_BASE or add
// <meta name="scholargo-api-base" content="https://api.example.com">
// when deploying outside local development.

(function () {
    const metaTag = document.querySelector('meta[name="scholargo-api-base"]');
    const hostname = window.location.hostname;
    const isLocalDualDev =
        (hostname === "localhost" || hostname === "127.0.0.1") &&
        window.location.port === "8000";
    const defaultHost = hostname === "127.0.0.1" ? "127.0.0.1" : "localhost";
    const fallbackOrigin = isLocalDualDev
        ? `http://${defaultHost}:5000`
        : window.location.origin;
    const rawOrigin =
        (typeof window.SCHOLARGO_API_BASE === "string" && window.SCHOLARGO_API_BASE.trim()) ||
        (metaTag && metaTag.content && metaTag.content.trim()) ||
        fallbackOrigin;

    const API_ORIGIN = rawOrigin.replace(/\/+$/, "");
    const API_BASE = `${API_ORIGIN}/api`;

    function isSubpage() {
        return window.location.pathname.includes("/pages/");
    }

    function pageHref(filename) {
        if (filename === "index.html") {
            return isSubpage() ? "../index.html" : "index.html";
        }
        return isSubpage() ? filename : `pages/${filename}`;
    }

    window.ScholarGoConfig = Object.freeze({
        API_ORIGIN,
        API_BASE,
        isSubpage,
        pageHref
    });
})();
