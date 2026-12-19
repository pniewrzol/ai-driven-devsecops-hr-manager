(() => {
  "use strict";
  const key = "hr-demo-control-theme";
  const root = document.documentElement;
  let stored = null;
  try { stored = localStorage.getItem(key); } catch (_) {}
  const media = window.matchMedia("(prefers-color-scheme: dark)");
  const current = () => root.dataset.theme || (media.matches ? "dark" : "light");
  if (stored === "dark" || stored === "light") root.dataset.theme = stored;
  document.addEventListener("DOMContentLoaded", () => {
    const buttons = document.querySelectorAll("[data-theme-toggle]");
    const labels = () => {
      for (const button of buttons) {
        const label = current() === "dark" ? "Tryb jasny" : "Tryb ciemny";
        button.textContent = label;
        button.setAttribute("aria-label", "Zmień motyw: " + label);
      }
    };
    for (const button of buttons) button.addEventListener("click", () => {
      root.dataset.theme = current() === "dark" ? "light" : "dark";
      try { localStorage.setItem(key, root.dataset.theme); } catch (_) {}
      labels();
    });
    media.addEventListener("change", labels);
    labels();
  });
})();
