function initAppDrawer() {
    const body = document.body;
    const toggleButtons = document.querySelectorAll("[data-app-drawer-toggle], [data-sidebar-toggle]");
    const sidebar = document.querySelector(".page-sidebar");
    const sidebarScroller = sidebar ? sidebar.querySelector(".page-sidebar-wrapper") : null;
    const backdrop = document.querySelector("[data-app-drawer-backdrop], .sidebar-backdrop");
    const mainContent = document.querySelector("#main-content");
    const topbar = document.querySelector(".page-topbar");
    const desktopKey = "easywallet-sidebar-collapsed";
    const mobileMedia = window.matchMedia("(max-width: 991.98px)");
    const urlParams = new URLSearchParams(window.location.search);
    let resizeFrame = null;
    let sidebarTouchStartY = 0;
    let sidebarTouchStartScrollTop = 0;
    let drawerOpener = null;

    if (!sidebar || !toggleButtons.length) {
        return;
    }

    const syncToggleState = function () {
        const expanded = mobileMedia.matches
            ? body.classList.contains("mobile-sidebar-open")
            : !body.classList.contains("desktop-sidebar-collapsed");

        toggleButtons.forEach(function (button) {
            button.setAttribute("aria-expanded", expanded ? "true" : "false");
        });
    };

    const closeMobileSidebar = function (restoreFocus) {
        body.classList.remove("mobile-sidebar-open");
        syncToggleState();
        if (restoreFocus && drawerOpener) {
            drawerOpener.focus();
        }
        drawerOpener = null;
    };

    const syncTopbarOffset = function () {
        const topbarHeight = topbar ? topbar.offsetHeight : 0;
        body.style.setProperty("--app-topbar-offset", `${topbarHeight}px`);
    };

    const scheduleLayoutSync = function () {
        if (resizeFrame) {
            window.cancelAnimationFrame(resizeFrame);
        }

        resizeFrame = window.requestAnimationFrame(function () {
            syncTopbarOffset();
            resizeFrame = null;
        });
    };

    const applyDesktopSidebar = function (collapsed) {
        sidebar.classList.toggle("collapseit", collapsed && !mobileMedia.matches);
        body.classList.toggle("desktop-sidebar-collapsed", collapsed);

        if (mainContent) {
            mainContent.classList.toggle("sidebar_shift", collapsed);
        }

        syncToggleState();
    };

    const bindMobileSidebarTouchScroll = function () {
        if (!sidebarScroller) {
            return;
        }

        sidebarScroller.addEventListener("touchstart", function (event) {
            if (!mobileMedia.matches || !body.classList.contains("mobile-sidebar-open") || !event.touches.length) {
                return;
            }

            sidebarTouchStartY = event.touches[0].clientY;
            sidebarTouchStartScrollTop = sidebarScroller.scrollTop;
        }, { passive: true });

        sidebarScroller.addEventListener("touchmove", function (event) {
            if (!mobileMedia.matches || !body.classList.contains("mobile-sidebar-open") || !event.touches.length) {
                return;
            }

            const deltaY = sidebarTouchStartY - event.touches[0].clientY;

            if (Math.abs(deltaY) < 2) {
                return;
            }

            sidebarScroller.scrollTop = sidebarTouchStartScrollTop + deltaY;
            event.preventDefault();
        }, { passive: false });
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
        closeMobileSidebar();
    }

    syncTopbarOffset();
    bindMobileSidebarTouchScroll();

    toggleButtons.forEach(function (button) {
        button.addEventListener("click", function (event) {
            event.preventDefault();

            if (mobileMedia.matches) {
                applyDesktopSidebar(false);
                drawerOpener = event.currentTarget;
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
        backdrop.addEventListener("click", function () {
            closeMobileSidebar(true);
        });
    }

    sidebar.querySelectorAll("a").forEach(function (link) {
        link.addEventListener("click", function () {
            if (mobileMedia.matches) {
                closeMobileSidebar();
            }
        });
    });

    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape" && body.classList.contains("mobile-sidebar-open")) {
            closeMobileSidebar(true);
        }
    });

    window.addEventListener("resize", function () {
        scheduleLayoutSync();

        if (mobileMedia.matches) {
            applyDesktopSidebar(false);
            return;
        }

        closeMobileSidebar();
        applyDesktopSidebar(window.localStorage.getItem(desktopKey) === "true");
    });

    window.addEventListener("orientationchange", scheduleLayoutSync);
    window.addEventListener("load", syncTopbarOffset);

    syncToggleState();
}

document.addEventListener("DOMContentLoaded", initAppDrawer);

/* Highlight the current navigation destination without requiring every view to set a flag. */
(function () {
    const normalize = (value) => (value || "/").replace(/\/+$/, "") || "/";
    const current = normalize(window.location.pathname);
    let best = null;
    let bestLength = -1;
    document.querySelectorAll(".page-sidebar .wraplist > li > a[href]").forEach(function (link) {
        try {
            const path = normalize(new URL(link.href, window.location.origin).pathname);
            if (path !== "/" && (current === path || current.startsWith(path + "/")) && path.length > bestLength) {
                best = link.closest("li"); bestLength = path.length;
            }
        } catch (_) {}
    });
    if (best) best.classList.add("ew-active");
})();
