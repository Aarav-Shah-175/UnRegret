"use strict";

(function () {
  const STORAGE_KEY = "unregret-color-scheme";
  const DARK_QUERY = "(prefers-color-scheme: dark)";

  function readStoredScheme() {
    try {
      const value = window.localStorage.getItem(STORAGE_KEY);
      return value === "light" || value === "dark" ? value : null;
    } catch {
      return null;
    }
  }

  function writeStoredScheme(value) {
    try {
      if (value === "light" || value === "dark") {
        window.localStorage.setItem(STORAGE_KEY, value);
      } else {
        window.localStorage.removeItem(STORAGE_KEY);
      }
    } catch {
      // Safe no-op when storage is restricted
    }
  }

  function getSystemScheme() {
    return window.matchMedia && window.matchMedia(DARK_QUERY).matches
      ? "dark"
      : "light";
  }

  function getEffectiveScheme(stored) {
    return stored || getSystemScheme();
  }

  function applyScheme(stored, notify) {
    const meta = document.querySelector('meta[name="color-scheme"]');
    const content = stored || "light dark";
    if (meta && meta.content !== content) {
      meta.content = content;
    }

    const root = document.documentElement;
    if (stored === "light" || stored === "dark") {
      root.dataset.theme = stored;
    } else {
      delete root.dataset.theme;
    }

    const effective = getEffectiveScheme(stored);
    document.querySelectorAll("[data-theme-toggle]").forEach((btn) => {
      const nextLabel =
        effective === "dark" ? "Switch to light mode" : "Switch to dark mode";
      btn.setAttribute("aria-label", nextLabel);
      btn.setAttribute("title", nextLabel);
      btn.setAttribute("aria-pressed", String(effective === "dark"));
    });

    if (notify) {
      document.dispatchEvent(
        new CustomEvent("unregret:themechange", {
          detail: { theme: effective, stored: stored },
        })
      );
    }
    return effective;
  }

  function toggleScheme() {
    const root = document.documentElement;
    root.classList.add("is-theme-switching");
    window.setTimeout(() => {
      root.classList.remove("is-theme-switching");
    }, 180);

    const osScheme = getSystemScheme();
    const currentEffective = getEffectiveScheme(readStoredScheme());
    const target = currentEffective === "dark" ? "light" : "dark";
    const nextStored = target === osScheme ? null : target;
    writeStoredScheme(nextStored);
    return applyScheme(nextStored, true);
  }

  // Run immediately before first paint to prevent theme flash under strict CSP
  applyScheme(readStoredScheme(), false);

  document.addEventListener("DOMContentLoaded", () => {
    applyScheme(readStoredScheme(), false);
  });

  window.addEventListener("storage", (event) => {
    if (event.key === STORAGE_KEY) {
      applyScheme(readStoredScheme(), true);
    }
  });

  if (window.matchMedia) {
    window.matchMedia(DARK_QUERY).addEventListener("change", () => {
      applyScheme(readStoredScheme(), true);
    });
  }

  window.UnRegretTheme = {
    toggle: toggleScheme,
    sync: () => applyScheme(readStoredScheme(), false),
    getEffectiveScheme: () => getEffectiveScheme(readStoredScheme()),
  };
})();
