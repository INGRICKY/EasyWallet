document.addEventListener("DOMContentLoaded", function () {
    const body = document.body;
    const toggleButtons = document.querySelectorAll("[data-sidebar-toggle]");
    const sidebar = document.querySelector(".page-sidebar");
    const backdrop = document.querySelector(".sidebar-backdrop");
    const mainContent = document.querySelector("#main-content");
    const topbar = document.querySelector(".page-topbar");
    const desktopKey = "easywallet-sidebar-collapsed";
    const mobileMedia = window.matchMedia("(max-width: 991.98px)");
    const urlParams = new URLSearchParams(window.location.search);

    if (!sidebar || !toggleButtons.length) {
        return;
    }

    const syncToggleState = function () {
        const expanded =
            body.classList.contains("mobile-sidebar-open") ||
            !body.classList.contains("desktop-sidebar-collapsed");

        toggleButtons.forEach(function (button) {
            button.setAttribute("aria-expanded", expanded ? "true" : "false");
        });
    };

    const closeMobileSidebar = function () {
        body.classList.remove("mobile-sidebar-open");
        syncToggleState();
    };

    const syncTopbarOffset = function () {
        const topbarHeight = topbar ? topbar.offsetHeight : 0;
        body.style.setProperty("--app-topbar-offset", `${topbarHeight}px`);
    };

    const applyDesktopSidebar = function (collapsed) {
        sidebar.classList.toggle("collapseit", collapsed);
        body.classList.toggle("desktop-sidebar-collapsed", collapsed);

        if (mainContent) {
            mainContent.classList.toggle("sidebar_shift", collapsed);
        }

        syncToggleState();
    };

    if (urlParams.get("reset_display") === "1") {
        window.localStorage.removeItem(desktopKey);
        urlParams.delete("reset_display");
        const cleanQuery = urlParams.toString();
        window.history.replaceState({}, "", `${window.location.pathname}${cleanQuery ? `?${cleanQuery}` : ""}${window.location.hash}`);
    }

    if (!mobileMedia.matches) {
        applyDesktopSidebar(window.localStorage.getItem(desktopKey) === "true");
    } else {
        applyDesktopSidebar(false);
    }

    syncTopbarOffset();

    toggleButtons.forEach(function (button) {
        button.addEventListener("click", function (event) {
            event.preventDefault();

            if (mobileMedia.matches) {
                body.classList.toggle("mobile-sidebar-open");
                syncToggleState();
                return;
            }

            const collapsed = !body.classList.contains("desktop-sidebar-collapsed");
            applyDesktopSidebar(collapsed);
            window.localStorage.setItem(desktopKey, collapsed ? "true" : "false");
        });
    });

    if (backdrop) {
        backdrop.addEventListener("click", closeMobileSidebar);
    }

    sidebar.querySelectorAll("a").forEach(function (link) {
        link.addEventListener("click", function () {
            if (mobileMedia.matches) {
                closeMobileSidebar();
            }
        });
    });

    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape") {
            closeMobileSidebar();
        }
    });

    window.addEventListener("resize", function () {
        syncTopbarOffset();

        if (mobileMedia.matches) {
            applyDesktopSidebar(false);
            return;
        }

        closeMobileSidebar();
        applyDesktopSidebar(window.localStorage.getItem(desktopKey) === "true");
    });

    window.addEventListener("load", syncTopbarOffset);

    syncToggleState();
});
