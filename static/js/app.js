"use strict";

(function () {
  function formatMoney(amount, currency = "INR", locale = "en-IN") {
    const val = Math.round(Number(amount) || 0);
    try {
      return new Intl.NumberFormat(locale, {
        style: "currency",
        currency,
        maximumFractionDigits: 0,
      }).format(val);
    } catch {
      return `${currency} ${val}`;
    }
  }

  /* 1. Onboarding single-question wizard */
  function initOnboardingWizard() {
    const wizard = document.querySelector("[data-onboarding-wizard]");
    if (!wizard) return;

    const steps = Array.from(wizard.querySelectorAll("[data-step]"));
    const progressEl = wizard.querySelector("[data-wizard-progress]");
    const stepLabel = wizard.querySelector("[data-wizard-label]");
    const summaryEl = wizard.querySelector("[data-wizard-summary]");
    let current = 0;

    function showStep(index, moveFocus = true) {
      current = Math.max(0, Math.min(index, steps.length - 1));
      steps.forEach((step, idx) => {
        const active = idx === current;
        step.hidden = !active;
        if (active && moveFocus) {
          const heading = step.querySelector("h2, h1");
          if (heading) {
            heading.setAttribute("tabindex", "-1");
            heading.focus({ preventScroll: true });
          }
        }
      });
      if (progressEl) {
        progressEl.value = current + 1;
        progressEl.max = steps.length;
      }
      if (stepLabel) {
        stepLabel.textContent = `Step ${current + 1} of ${steps.length}`;
      }
    }

    wizard.addEventListener("click", (event) => {
      const nextBtn = event.target.closest("[data-wizard-next]");
      const prevBtn = event.target.closest("[data-wizard-prev]");
      const skipBtn = event.target.closest("[data-wizard-skip]");
      const chipBtn = event.target.closest("[data-budget-chip]");

      if (chipBtn) {
        const input =
          wizard.querySelector("#onboarding-budget") ||
          wizard.querySelector("#id_monthly_budget");
        if (input) {
          input.value = chipBtn.dataset.budgetChip;
          chipBtn.closest(".chip-group")
            ?.querySelectorAll("[data-budget-chip]")
            .forEach((b) => b.setAttribute("aria-pressed", String(b === chipBtn)));
        }
        return;
      }

      if (nextBtn || skipBtn) {
        if (current === steps.length - 1) {
          if (summaryEl) {
            summaryEl.hidden = false;
            summaryEl.focus?.();
          }
        } else {
          showStep(current + 1);
        }
      } else if (prevBtn) {
        showStep(current - 1);
      }
    });

    showStep(0, false);
  }

  /* 2. Accessible steppers (- / +) */
  function initSteppers() {
    document.addEventListener("click", (event) => {
      const btn = event.target.closest("[data-stepper-delta]");
      if (!btn) return;
      const box = btn.closest("[data-stepper]");
      if (!box) return;

      const valueEl = box.querySelector("[data-stepper-value]");
      const inputEl = box.querySelector("[data-stepper-input]");
      const statusEl = box.parentElement?.querySelector("[data-stepper-status]");
      const min = Number(box.dataset.min ?? 0);
      const max = Number(box.dataset.max ?? 60);
      const promised = Number(box.dataset.promised ?? 0);
      const delta = Number(btn.dataset.stepperDelta || 0);

      const currentVal = Number(valueEl?.textContent || 0);
      const nextVal = Math.max(min, Math.min(max, currentVal + delta));
      if (valueEl) valueEl.textContent = String(nextVal);
      if (inputEl) inputEl.value = String(nextVal);
      if (statusEl && promised > 0) {
        const pct = Math.min(150, Math.round((nextVal / promised) * 100));
        statusEl.textContent = `Updated sample count: ${nextVal} of ${promised} planned days (${pct}%).`;
      }
    });
  }

  /* 3. Commitment detail tap replies & single-question item helper */
  function initDetailInteractions() {
    const replyTarget = document.querySelector("[data-buddy-reply-box]");
    document.addEventListener("click", (event) => {
      const tapBtn = event.target.closest("[data-tap-reply]");
      if (tapBtn && replyTarget) {
        replyTarget.hidden = false;
        replyTarget.textContent = `Got it ("${tapBtn.dataset.tapReply}"). In Phase 3+, this logs directly to your commitment history.`;
      }
    });

    const askForm = document.querySelector("[data-ask-item-form]");
    if (askForm && replyTarget) {
      askForm.addEventListener("submit", (event) => {
        event.preventDefault();
        const input = askForm.querySelector("input[name='question']");
        const q = (input?.value || "").trim();
        if (!q) return;
        replyTarget.hidden = false;
        replyTarget.textContent =
          "Preview answer: This check uses your measured session count and price per use only — never financial advice.";
        if (input) input.value = "";
      });
    }
  }

  /* 4. Live allocation sliders & ratio bar */
  function initAllocationCalculator() {
    const root = document.querySelector("[data-allocation-app]");
    if (!root) return;

    const currency = root.dataset.currency || "INR";
    const locale = root.dataset.locale || "en-IN";
    const budgetInput = root.querySelector("#allocation-budget");
    const sliders = Array.from(root.querySelectorAll("[data-weight-slider]"));
    const totalEl = root.querySelector("[data-allocation-total]");
    const leftoverEl = root.querySelector("[data-allocation-leftover]");
    const ratioBar = root.querySelector("[data-ratio-bar]");

    function recalculate() {
      const budget = Math.max(0, Number(budgetInput?.value || 0));
      const rows = sliders.map((slider) => {
        const card = slider.closest("[data-alloc-item]");
        const p = Number(slider.value || 3);
        const w = Number(slider.dataset.worth || 0.5);
        const cost = Number(slider.dataset.cost || 0);
        const slug = slider.dataset.slug || "";
        const merchant = slider.dataset.merchant || slug;
        const score = p * (0.5 + w);
        slider.setAttribute("aria-valuetext", `${p} out of 5`);
        return { card, slider, p, w, cost, slug, merchant, score };
      });

      const sumScore = rows.reduce((acc, r) => acc + r.score, 0) || 1;
      let allocatedTotal = 0;

      rows.forEach((row) => {
        const uncapped = budget > 0 ? budget * (row.score / sumScore) : 0;
        const share = Math.min(Math.round(uncapped), row.cost);
        const wasCapped = uncapped > row.cost && share === Math.round(row.cost);
        allocatedTotal += share;

        const weightLabel = row.card?.querySelector("[data-weight-display]");
        const shareLabel = row.card?.querySelector("[data-share-display]");
        const pctLabel = row.card?.querySelector("[data-pct-display]");
        const explanationLabel = row.card?.querySelector("[data-explanation-display]");
        if (weightLabel) weightLabel.textContent = `${row.p} / 5`;
        if (shareLabel) shareLabel.textContent = formatMoney(share, currency, locale);
        const pct = budget > 0 ? ((share / budget) * 100).toFixed(1) : "0.0";
        if (pctLabel) pctLabel.textContent = `${pct}% of discretionary budget`;
        if (explanationLabel) {
          if (budget <= 0) {
            explanationLabel.textContent = "Set a discretionary budget above zero to see suggested shares.";
          } else if (wasCapped) {
            explanationLabel.textContent = `Importance ${row.p}/5 × worth ${row.w.toFixed(2)}; capped at this item's actual cost.`;
          } else {
            explanationLabel.textContent = `Importance ${row.p}/5 × worth ${row.w.toFixed(2)} gives a ${pct}% share.`;
          }
        }

        const seg = ratioBar?.querySelector(`[data-seg-slug="${row.slug}"]`);
        if (seg) {
          seg.style.width = `${pct}%`;
          seg.title = `${row.merchant}: ${formatMoney(share, currency, locale)}`;
        }
      });

      const leftover = Math.max(0, budget - allocatedTotal);
      const leftoverPct = budget > 0 ? ((leftover / budget) * 100).toFixed(1) : "0.0";
      const leftoverSeg = ratioBar?.querySelector("[data-seg-leftover]");
      if (leftoverSeg) {
        leftoverSeg.style.width = `${leftoverPct}%`;
        leftoverSeg.title = `Leftover: ${formatMoney(leftover, currency, locale)}`;
      }
      if (totalEl) totalEl.textContent = formatMoney(allocatedTotal, currency, locale);
      if (leftoverEl) leftoverEl.textContent = formatMoney(leftover, currency, locale);
    }

    budgetInput?.addEventListener("input", recalculate);
    sliders.forEach((s) => s.addEventListener("input", recalculate));
    recalculate();
  }

  /* 5. Print report trigger & paste-receipt sample preview */
  function initMiscActions() {
    document.addEventListener("click", (event) => {
      const printBtn = event.target.closest("[data-print-report]");
      if (printBtn) {
        window.print();
        return;
      }

      const demoPasteBtn = event.target.closest("[data-fill-sample-receipt]");
      if (demoPasteBtn) {
        const area = document.querySelector("#paste-receipt-text");
        const feedback = document.querySelector("[data-paste-preview-status]");
        if (area) {
          area.value =
            "Receipt from StreamBox Cinema — ₹649/month billed on Dec 19. Cancel anytime before Dec 18.";
        }
        if (feedback) {
          feedback.hidden = false;
          feedback.textContent =
            "Sample receipt pasted. In Phase 5, clicking Extract sends redacted text through the rules + AI review queue.";
        }
      }
    });
  }

  /* 6. Wired onboarding budget chips (single-screen POST form) */
  function initWiredOnboardingChips() {
    const form = document.querySelector("[data-wired-onboarding]");
    if (!form) return;

    form.addEventListener("click", (event) => {
      const chipBtn = event.target.closest("[data-budget-chip]");
      if (!chipBtn) return;
      const input = form.querySelector("#id_monthly_budget");
      if (input) {
        input.value = chipBtn.dataset.budgetChip;
        chipBtn.closest(".chip-group")
          ?.querySelectorAll("[data-budget-chip]")
          .forEach((b) => b.setAttribute("aria-pressed", String(b === chipBtn)));
      }
    });
  }

  /* 7. Promise monthly-goal quick chips & numeric stepper */
  function initPromiseGoalControls() {
    const form = document.querySelector("[data-promise-form]");
    if (!form) return;

    const input = form.querySelector("#id_promised_uses_per_month");
    const chips = Array.from(form.querySelectorAll("[data-promise-chip]"));

    function syncChips(valueStr) {
      chips.forEach((chip) => {
        chip.setAttribute(
          "aria-pressed",
          String(chip.dataset.promiseChip === String(valueStr))
        );
      });
    }

    form.addEventListener("click", (event) => {
      const chip = event.target.closest("[data-promise-chip]");
      if (chip && input) {
        input.value = chip.dataset.promiseChip || "";
        syncChips(input.value);
        return;
      }

      const deltaBtn = event.target.closest("[data-input-delta]");
      if (deltaBtn && input) {
        const min = Number(input.min || 1);
        const max = Number(input.max || 31);
        const current = Number(input.value || 10);
        const delta = Number(deltaBtn.dataset.inputDelta || 0);
        const nextVal = Math.max(min, Math.min(max, current + delta));
        input.value = String(nextVal);
        syncChips(input.value);
      }
    });

    input?.addEventListener("input", () => syncChips(input.value));
  }

  let supportsDisplayTransition;
  function canTransitionDisplay() {
    if (supportsDisplayTransition !== undefined) return supportsDisplayTransition;
    if (!window.CSS?.supports?.("transition-behavior", "allow-discrete") || !document.body) {
      return false;
    }
    const probe = document.createElement("div");
    probe.style.cssText = "transition: display 1s allow-discrete !important; display: block;";
    document.body.appendChild(probe);
    getComputedStyle(probe).display;
    probe.style.display = "none";
    supportsDisplayTransition = getComputedStyle(probe).display === "block";
    probe.remove();
    return supportsDisplayTransition;
  }

  function supportsTopLayerExit() {
    return Boolean(window.CSS?.supports?.("overlay", "auto") && canTransitionDisplay());
  }

  async function closeTopLayer(dialog) {
    if (!dialog || !dialog.open) return;
    if (!supportsTopLayerExit()) {
      dialog.setAttribute("data-closing", "");
      const animations = typeof dialog.getAnimations === "function"
        ? dialog.getAnimations({ subtree: true })
        : [];
      if (animations.length > 0) {
        await Promise.race([
          Promise.allSettled(animations.map((a) => a.finished)),
          new Promise((resolve) => window.setTimeout(resolve, 400)),
        ]);
      }
      if (!dialog.hasAttribute("data-closing")) return;
      dialog.removeAttribute("data-closing");
    }
    dialog.close();
  }

  /* 8. Modal dialogs: declarative invoker fallback, light-dismiss fallback, & animated exit */
  function initDialogEnhancements() {
    const hasNativeInvoker = "command" in HTMLButtonElement.prototype;
    const hasClosedBy = "closedBy" in HTMLDialogElement.prototype;

    document.addEventListener("click", (event) => {
      const trigger = event.target.closest("button[commandfor][command]");
      if (trigger) {
        const targetId = trigger.getAttribute("commandfor");
        const command = trigger.getAttribute("command");
        const dialog = targetId ? document.getElementById(targetId) : null;
        if (!dialog || typeof dialog.showModal !== "function") return;

        if (command === "show-modal" && !dialog.open && !hasNativeInvoker) {
          dialog.showModal();
        } else if (command === "close" && dialog.open) {
          if (!hasNativeInvoker || !supportsTopLayerExit()) {
            event.preventDefault();
            closeTopLayer(dialog);
          }
        }
        return;
      }

      if (!hasClosedBy) {
        const clickedDialog = event.target instanceof HTMLDialogElement ? event.target : null;
        if (clickedDialog && clickedDialog.open && clickedDialog.getAttribute("closedby") === "any") {
          const rect = clickedDialog.getBoundingClientRect();
          const inside =
            rect.top <= event.clientY &&
            event.clientY <= rect.top + rect.height &&
            rect.left <= event.clientX &&
            event.clientX <= rect.left + rect.width;
          if (!inside) {
            closeTopLayer(clickedDialog);
          }
        }
      }
    });

    document.addEventListener(
      "cancel",
      (event) => {
        const dialog = event.target;
        if (dialog instanceof HTMLDialogElement && !supportsTopLayerExit()) {
          event.preventDefault();
          closeTopLayer(dialog);
        }
      },
      true
    );
  }

  /* 9. Accessible post-interaction aria-invalid synchronization */
  function initAccessibleValidation() {
    document.querySelectorAll("[data-validated-form]").forEach((form) => {
      form.addEventListener(
        "invalid",
        (event) => {
          const target = event.target;
          if (target instanceof HTMLElement) {
            target.setAttribute("aria-invalid", "true");
          }
        },
        true
      );
      form.addEventListener("input", (event) => {
        const target = event.target;
        if (
          target instanceof HTMLInputElement ||
          target instanceof HTMLSelectElement ||
          target instanceof HTMLTextAreaElement
        ) {
          target.setAttribute("aria-invalid", String(!target.validity.valid));
        }
      });
    });
  }

  /* 10. Check-in count stepper (- / + around numeric input, safe across HTMX swaps) */
  function initCountSteppers() {
    document.addEventListener("click", (event) => {
      const btn = event.target.closest("[data-count-step]");
      if (!btn) return;
      const group = btn.closest("[data-count-stepper]");
      const input = group?.querySelector("input[type='number']");
      if (!input) return;

      const min = Number(input.getAttribute("min") ?? 1);
      const max = Number(input.getAttribute("max") ?? 60);
      const step = Number(btn.dataset.countStep || 0);
      const current = Number(input.value || min);
      const base = Number.isFinite(current) ? current : min;
      const next = Math.max(min, Math.min(max, base + step));
      input.value = String(next);
      input.dispatchEvent(new Event("input", { bubbles: true }));
    });
  }

  /* 11. Smooth status banner entry/exit auto-dismiss */
  async function hideBanner(banner) {
    if (!banner || !banner.isConnected || banner.hidden) return;
    if (canTransitionDisplay()) {
      banner.hidden = true;
      banner.setAttribute("aria-hidden", "true");
      return;
    }

    banner.setAttribute("data-closing", "");
    const animations = typeof banner.getAnimations === "function" ? banner.getAnimations() : [];
    if (animations.length > 0) {
      await Promise.race([
        Promise.allSettled(animations.map((a) => a.finished)),
        new Promise((resolve) => window.setTimeout(resolve, 400)),
      ]);
    }
    if (banner.isConnected && banner.hasAttribute("data-closing")) {
      banner.removeAttribute("data-closing");
      banner.hidden = true;
      banner.setAttribute("aria-hidden", "true");
    }
  }

  function scheduleAutoDismissBanners(root) {
    if (!root || !root.querySelectorAll) {
      return;
    }
    root.querySelectorAll("[data-auto-dismiss]").forEach((banner) => {
      if (banner.dataset.dismissScheduled === "1" || banner.hidden) {
        return;
      }
      const parsed = parseInt(banner.dataset.autoDismiss || "4000", 10);
      const delayMs = Number.isFinite(parsed) && parsed > 0 ? parsed : 4000;
      banner.dataset.dismissScheduled = "1";
      window.setTimeout(() => {
        hideBanner(banner);
      }, delayMs);
    });
  }

  function initAutoDismissBanners() {
    scheduleAutoDismissBanners(document);
    if (!document.body || document.body.dataset.autoDismissWired === "1") {
      return;
    }
    document.body.dataset.autoDismissWired = "1";
    document.body.addEventListener("htmx:afterSettle", (event) => {
      scheduleAutoDismissBanners(event.detail && event.detail.elt ? event.detail.elt : document);
    });
    document.body.addEventListener("htmx:oobAfterSwap", () => {
      scheduleAutoDismissBanners(document);
    });
  }

  /* 12. Immediate 0ms click feedback, route progress hairline & smooth HTMX bar updates */
  function initRequestFeedback() {
    const progressEl = document.getElementById("route-progress");
    let progressTimer = null;
    let activeRequests = 0;

    function startProgress() {
      if (!progressEl) return;
      if (progressTimer) {
        window.clearTimeout(progressTimer);
        progressTimer = null;
      }
      progressEl.classList.remove("is-done");
      void progressEl.offsetWidth;
      progressEl.classList.add("is-active");
      progressTimer = window.setTimeout(() => {
        finishProgress();
      }, 4500);
    }

    function finishProgress() {
      if (!progressEl) return;
      if (progressTimer) {
        window.clearTimeout(progressTimer);
        progressTimer = null;
      }
      if (!progressEl.classList.contains("is-active")) return;
      progressEl.classList.remove("is-active");
      progressEl.classList.add("is-done");
      window.setTimeout(() => {
        progressEl.classList.remove("is-done");
      }, 180);
    }

    function clearPending() {
      document.querySelectorAll("[data-pending]").forEach((el) => {
        el.removeAttribute("data-pending");
      });
    }

    window.addEventListener("pageshow", () => {
      activeRequests = 0;
      clearPending();
      finishProgress();
    });

    function clearHtmxErrorBanner() {
      const existing = document.getElementById("htmx-error-banner");
      if (existing) existing.remove();
    }

    function showHtmxErrorBanner(message) {
      clearHtmxErrorBanner();
      const wrap = document.querySelector("#main-content .page-wrap");
      if (!wrap) return;
      const banner = document.createElement("div");
      banner.id = "htmx-error-banner";
      banner.className = "status-banner status-banner-error";
      banner.setAttribute("role", "alert");
      banner.setAttribute("aria-live", "assertive");
      banner.dataset.autoDismiss = "6000";
      banner.textContent = message;
      wrap.prepend(banner);
      scheduleAutoDismissBanners(wrap);
    }

    if (document.body) {
      document.body.addEventListener("htmx:beforeRequest", (event) => {
        activeRequests += 1;
        clearHtmxErrorBanner();
        const cfg = event.detail?.requestConfig;
        const trigger =
          cfg?.triggeringEvent?.submitter || cfg?.elt || event.detail?.elt;
        if (trigger instanceof HTMLElement) {
          trigger.setAttribute("data-pending", "true");
        }
        startProgress();
      });

      const endHtmx = () => {
        activeRequests = Math.max(0, activeRequests - 1);
        clearPending();
        if (activeRequests === 0) finishProgress();
      };
      document.body.addEventListener("htmx:afterRequest", endHtmx);
      document.body.addEventListener("htmx:sendError", () => {
        endHtmx();
        showHtmxErrorBanner("Connection interrupted — check your internet connection and try again.");
      });
      document.body.addEventListener("htmx:responseError", (event) => {
        endHtmx();
        const status = event.detail?.xhr?.status || 0;
        if (status === 429) {
          showHtmxErrorBanner("Too many quick requests — wait a few seconds and try again.");
        } else if (status === 403) {
          showHtmxErrorBanner("Session or security check expired — refresh the page and retry.");
        } else {
          showHtmxErrorBanner("Could not save that update right now. Please refresh or try again.");
        }
      });
    }

    document.addEventListener("click", (event) => {
      const link = event.target.closest("a[href]");
      if (!link) return;
      if (
        event.defaultPrevented ||
        event.button !== 0 ||
        event.metaKey ||
        event.ctrlKey ||
        event.shiftKey ||
        event.altKey
      ) {
        return;
      }
      const targetAttr = link.getAttribute("target");
      const href = link.getAttribute("href") || "";
      if (
        (targetAttr && targetAttr !== "_self") ||
        link.hasAttribute("download") ||
        !href ||
        href.startsWith("#") ||
        href.includes("export=") ||
        href.endsWith(".json") ||
        href.endsWith(".csv")
      ) {
        return;
      }
      try {
        const dest = new URL(link.href, window.location.href);
        if (dest.origin === window.location.origin && dest.href !== window.location.href) {
          link.setAttribute("data-pending", "true");
          startProgress();
        }
      } catch {
        // Ignore malformed links
      }
    });

    document.addEventListener("submit", (event) => {
      const form = event.target;
      if (!(form instanceof HTMLFormElement) || event.defaultPrevented) return;
      if (form.hasAttribute("hx-post") || form.hasAttribute("hx-get")) return;
      if (event.submitter instanceof HTMLElement) {
        event.submitter.setAttribute("data-pending", "true");
      }
      startProgress();
    });
  }

  function initSmoothSwaps() {
    if (!document.body) return;
    const reducedMotion = () =>
      window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;
    const widthMemory = new Map();

    function captureWidth(el) {
      if (reducedMotion() || !(el instanceof HTMLElement) || !el.id) return;
      const fill = el.querySelector(".progress-fill");
      if (fill instanceof HTMLElement && fill.style.inlineSize) {
        widthMemory.set(el.id, fill.style.inlineSize);
      }
    }

    function animateWidth(swapped) {
      if (reducedMotion() || !(swapped instanceof HTMLElement) || !swapped.id) return;
      const oldWidth = widthMemory.get(swapped.id);
      widthMemory.delete(swapped.id);
      if (!oldWidth) return;

      const fill = swapped.querySelector(".progress-fill");
      if (!(fill instanceof HTMLElement) || !fill.style.inlineSize) return;
      const nextWidth = fill.style.inlineSize;
      if (oldWidth === nextWidth) return;

      fill.style.inlineSize = oldWidth;
      void fill.offsetWidth;
      window.requestAnimationFrame(() => {
        if (fill.isConnected) {
          fill.style.inlineSize = nextWidth;
        }
      });
    }

    document.body.addEventListener("htmx:beforeSwap", (event) => {
      captureWidth(event.detail?.target);
    });
    document.body.addEventListener("htmx:oobBeforeSwap", (event) => {
      const target = event.detail?.target;
      if (target instanceof HTMLElement) {
        captureWidth(target);
      } else if (event.detail?.fragment?.firstElementChild?.id) {
        captureWidth(document.getElementById(event.detail.fragment.firstElementChild.id));
      }
    });
    document.body.addEventListener("htmx:afterSwap", (event) => {
      animateWidth(event.detail?.elt);
    });
    document.body.addEventListener("htmx:oobAfterSwap", (event) => {
      animateWidth(event.detail?.elt || event.detail?.target);
    });
  }

  /* 14. Light/dark theme toggle synced with theme.js */
  function initThemeToggle() {
    document.addEventListener("click", (event) => {
      const btn = event.target.closest("[data-theme-toggle]");
      if (!btn || !window.UnRegretTheme) return;
      window.UnRegretTheme.toggle();
    });
    if (window.UnRegretTheme) {
      window.UnRegretTheme.sync();
    }
  }

  /* 15. Accessible show/hide password toggle */
  function initPasswordToggles() {
    document.addEventListener("click", (event) => {
      const btn = event.target.closest("[data-password-toggle]");
      if (!btn) return;
      const targetId = btn.dataset.passwordToggle || btn.getAttribute("aria-controls");
      const input = targetId ? document.getElementById(targetId) : null;
      if (!(input instanceof HTMLInputElement)) return;

      const reveal = input.type === "password";
      input.type = reveal ? "text" : "password";
      btn.setAttribute("aria-pressed", String(reveal));
      btn.setAttribute("aria-label", reveal ? "Hide access code" : "Show access code");
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    initOnboardingWizard();
    initWiredOnboardingChips();
    initSteppers();
    initDetailInteractions();
    initAllocationCalculator();
    initMiscActions();
    initPromiseGoalControls();
    initDialogEnhancements();
    initAccessibleValidation();
    initCountSteppers();
    initAutoDismissBanners();
    initRequestFeedback();
    initSmoothSwaps();
    initThemeToggle();
    initPasswordToggles();
  });
})();
