// Dark mode toggle with localStorage persistence
(function () {
    const toggle = document.getElementById("theme-toggle");
    const html = document.documentElement;

    // Load saved preference
    const saved = localStorage.getItem("ai-teaching-theme");
    if (saved === "dark") {
        html.setAttribute("data-theme", "dark");
    } else if (saved === "light") {
        html.setAttribute("data-theme", "light");
    }

    if (toggle) {
        toggle.addEventListener("click", function () {
            const current = html.getAttribute("data-theme");
            const next = current === "dark" ? "light" : "dark";
            html.setAttribute("data-theme", next);
            localStorage.setItem("ai-teaching-theme", next);
        });
    }
})();
