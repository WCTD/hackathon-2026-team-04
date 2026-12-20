// ==========================================
// SCHOLARGO — FLOATING GLASS NAVBAR & RESPONSIVE DRAWER
// ==========================================

document.addEventListener("DOMContentLoaded", () => {
    const header = document.querySelector("body > header");
    const navigation = header?.querySelector("nav");
    const logo = header?.querySelector(".logo");

    if (!header || !navigation || !logo) return;

    // Ensure main landmark has an id and add an accessible skip link
    const mainEl = document.querySelector("main");
    if (mainEl) {
        if (!mainEl.id) mainEl.id = "main-content";
        if (!document.querySelector(".skip-link")) {
            const skip = document.createElement("a");
            skip.href = `#${mainEl.id}`;
            skip.className = "skip-link";
            skip.textContent = "Skip to main content";
            document.body.prepend(skip);
        }
    }

    // Create accessible menu button using safe DOM methods
    const menuButton = document.createElement("button");
    menuButton.type = "button";
    menuButton.className = "nav-toggle";

    const iconSpan = document.createElement("span");
    iconSpan.className = "nav-toggle-icon";
    iconSpan.setAttribute("aria-hidden", "true");
    iconSpan.textContent = "☰";

    const labelSpan = document.createElement("span");
    labelSpan.className = "nav-toggle-label";
    labelSpan.textContent = "Menu";

    menuButton.append(iconSpan, labelSpan);
    menuButton.setAttribute("aria-label", "Open navigation menu");
    menuButton.setAttribute("aria-expanded", "false");
    menuButton.setAttribute("aria-controls", "main-navigation");

    navigation.id = "main-navigation";
    logo.insertAdjacentElement("afterend", menuButton);

    const dropdown = navigation.querySelector("#navWorkspaceDropdown");
    const dropdownTrigger = navigation.querySelector("#navWorkspaceTrigger");
    const dropdownMenu = navigation.querySelector("#navWorkspaceMenu");
    let dropdownOpenMode = ""; // "" | "hover" | "click"
    let hoverCloseTimer = null;

    function getDropdownItems() {
        return dropdownMenu ? Array.from(dropdownMenu.querySelectorAll("a[href]")) : [];
    }

    function setDropdownOpen(shouldOpen, mode = "click", focusTarget = null) {
        if (!dropdown || !dropdownTrigger || !dropdownMenu) return;
        clearTimeout(hoverCloseTimer);
        dropdownOpenMode = shouldOpen ? mode : "";
        dropdown.classList.toggle("is-open", shouldOpen);
        dropdownMenu.hidden = !shouldOpen;
        dropdownTrigger.setAttribute("aria-expanded", String(shouldOpen));

        if (shouldOpen && focusTarget) {
            const items = getDropdownItems();
            if (focusTarget === "first" && items.length) {
                items[0].focus();
            } else if (focusTarget === "last" && items.length) {
                items[items.length - 1].focus();
            }
        }
    }

    function closeMenu() {
        header.classList.remove("nav-menu-open");
        menuButton.setAttribute("aria-expanded", "false");
        menuButton.setAttribute("aria-label", "Open navigation menu");
        iconSpan.textContent = "☰";
        setDropdownOpen(false);
    }

    function updateNavigation() {
        const shouldCollapse = window.innerWidth <= 1060;
        header.classList.toggle("nav-scrolled", shouldCollapse);
        header.classList.toggle("header-deep", window.scrollY > 18);
        if (!shouldCollapse) {
            closeMenu();
        }
    }

    if (dropdown && dropdownTrigger && dropdownMenu) {
        dropdownTrigger.addEventListener("click", (event) => {
            event.stopPropagation();
            const currentlyOpen = !dropdownMenu.hidden;
            if (!currentlyOpen) {
                const viaKeyboard = event.detail === 0;
                setDropdownOpen(true, "click", viaKeyboard ? "first" : null);
                return;
            }
            if (dropdownOpenMode === "hover") {
                setDropdownOpen(true, "click");
            } else {
                setDropdownOpen(false);
            }
        });

        dropdown.addEventListener("mouseenter", () => {
            if (window.innerWidth <= 1060) return;
            clearTimeout(hoverCloseTimer);
            if (dropdownMenu.hidden) {
                setDropdownOpen(true, "hover");
            }
        });

        dropdown.addEventListener("mouseleave", () => {
            if (window.innerWidth <= 1060) return;
            if (dropdownOpenMode === "hover") {
                hoverCloseTimer = setTimeout(() => {
                    if (dropdownOpenMode === "hover") {
                        setDropdownOpen(false);
                    }
                }, 110);
            }
        });

        dropdownTrigger.addEventListener("keydown", (event) => {
            if (event.key === "ArrowDown") {
                event.preventDefault();
                setDropdownOpen(true, "click", "first");
            } else if (event.key === "ArrowUp") {
                event.preventDefault();
                setDropdownOpen(true, "click", "last");
            }
        });

        dropdownMenu.addEventListener("keydown", (event) => {
            const items = getDropdownItems();
            if (!items.length) return;
            const currentIndex = items.indexOf(document.activeElement);
            if (event.key === "ArrowDown") {
                event.preventDefault();
                items[(currentIndex + 1) % items.length].focus();
            } else if (event.key === "ArrowUp") {
                event.preventDefault();
                items[(currentIndex - 1 + items.length) % items.length].focus();
            } else if (event.key === "Home") {
                event.preventDefault();
                items[0].focus();
            } else if (event.key === "End") {
                event.preventDefault();
                items[items.length - 1].focus();
            } else if (event.key === "Escape") {
                event.preventDefault();
                event.stopPropagation();
                setDropdownOpen(false);
                dropdownTrigger.focus();
            }
        });

        dropdown.addEventListener("focusout", (event) => {
            if (window.innerWidth <= 1060) return;
            if (event.relatedTarget && dropdown.contains(event.relatedTarget)) return;
            if (!event.relatedTarget && dropdown.matches(":hover")) return;
            setDropdownOpen(false);
        });
    }

    menuButton.addEventListener("click", () => {
        const isOpen = header.classList.toggle("nav-menu-open");
        menuButton.setAttribute("aria-expanded", String(isOpen));
        menuButton.setAttribute(
            "aria-label",
            isOpen ? "Close navigation menu" : "Open navigation menu"
        );
        iconSpan.textContent = isOpen ? "✕" : "☰";
        if (!isOpen) {
            setDropdownOpen(false);
        }
    });

    navigation.addEventListener("click", (event) => {
        if (event.target.closest("a")) {
            closeMenu();
        }
    });

    document.addEventListener("click", (event) => {
        if (dropdown && dropdownMenu && !dropdownMenu.hidden && !dropdown.contains(event.target)) {
            setDropdownOpen(false);
        }
        if (header.classList.contains("nav-menu-open") && !header.contains(event.target)) {
            closeMenu();
        }
    });

    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape") {
            if (dropdownMenu && !dropdownMenu.hidden) {
                setDropdownOpen(false);
                dropdownTrigger?.focus();
                return;
            }
            if (header.classList.contains("nav-menu-open")) {
                closeMenu();
                menuButton.focus();
            }
        }
    });

    window.addEventListener("scroll", updateNavigation, { passive: true });
    window.addEventListener("resize", updateNavigation, { passive: true });

    updateNavigation();
});
