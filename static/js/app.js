"use strict";

(function () {
  function formatInr(amount) {
    const val = Math.round(Number(amount) || 0);
    return new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency: "INR",
      maximumFractionDigits: 0,
    }).format(val);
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
        const score = p * (0.5 + w);
        return { card, slider, p, w, cost, slug, score };
      });

      const sumScore = rows.reduce((acc, r) => acc + r.score, 0) || 1;
      let allocatedTotal = 0;

      rows.forEach((row) => {
        const raw = budget * (row.score / sumScore);
        const share = Math.min(Math.round(raw), row.cost);
        allocatedTotal += share;

        const weightLabel = row.card?.querySelector("[data-weight-display]");
        const shareLabel = row.card?.querySelector("[data-share-display]");
        const pctLabel = row.card?.querySelector("[data-pct-display]");
        if (weightLabel) weightLabel.textContent = `${row.p} / 5`;
        if (shareLabel) shareLabel.textContent = formatInr(share);
        const pct = budget > 0 ? ((share / budget) * 100).toFixed(1) : "0.0";
        if (pctLabel) pctLabel.textContent = `${pct}% of discretionary budget`;

        const seg = ratioBar?.querySelector(`[data-seg-slug="${row.slug}"]`);
        if (seg) {
          seg.style.width = `${pct}%`;
          seg.title = `${row.slug}: ${formatInr(share)}`;
        }
      });

      const leftover = Math.max(0, budget - allocatedTotal);
      const leftoverPct = budget > 0 ? ((leftover / budget) * 100).toFixed(1) : "0.0";
      const leftoverSeg = ratioBar?.querySelector("[data-seg-leftover]");
      if (leftoverSeg) {
        leftoverSeg.style.width = `${leftoverPct}%`;
      }
      if (totalEl) totalEl.textContent = formatInr(allocatedTotal);
      if (leftoverEl) leftoverEl.textContent = formatInr(leftover);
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

  document.addEventListener("DOMContentLoaded", () => {
    initOnboardingWizard();
    initWiredOnboardingChips();
    initSteppers();
    initDetailInteractions();
    initAllocationCalculator();
    initMiscActions();
  });
})();
