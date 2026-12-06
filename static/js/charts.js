"use strict";

(function () {
  function readChartPalette() {
    const probe = document.createElement("span");
    probe.className = "visually-hidden";
    probe.setAttribute("aria-hidden", "true");
    document.body.appendChild(probe);

    const pick = (name, fallback) => {
      probe.style.color = "";
      probe.style.color = `var(${name})`;
      const resolved = window.getComputedStyle(probe).color;
      return resolved && !resolved.includes("light-dark") ? resolved : fallback;
    };

    const palette = {
      teal: pick("--color-teal", "#0F5257"),
      green: pick("--color-green", "#6BAE8A"),
      coral: pick("--color-coral", "#F0735A"),
      ink: pick("--color-ink", "#3B3A36"),
      border: pick("--color-border", "#D9CEBC"),
    };
    probe.remove();
    return palette;
  }

  function applyChartTheme(chart, kind, palette) {
    if (!chart) return;
    if (kind === "usage") {
      const count = chart.data.labels ? chart.data.labels.length : 1;
      chart.data.datasets[0].backgroundColor = Array(count).fill(palette.teal);
      chart.data.datasets[1].backgroundColor = Array(count).fill(palette.green);
      if (chart.options.plugins?.legend?.labels) {
        chart.options.plugins.legend.labels.color = palette.ink;
      }
    } else if (kind === "budget") {
      chart.data.datasets[0].backgroundColor = [palette.teal, palette.green, palette.coral];
    }
    if (chart.options.scales?.x?.ticks) {
      chart.options.scales.x.ticks.color = palette.ink;
    }
    if (chart.options.scales?.y?.ticks) {
      chart.options.scales.y.ticks.color = palette.ink;
    }
    if (chart.options.scales?.y?.grid) {
      chart.options.scales.y.grid.color = palette.border;
    }
    chart.update("none");
  }

  function initReportCharts() {
    const dataNode = document.getElementById("report-chart-data");
    if (!dataNode || typeof window.Chart === "undefined") return;

    const payload = JSON.parse(dataNode.textContent || "{}");
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const palette = readChartPalette();
    const commonFont = {
      family: '"DM Sans", system-ui, sans-serif',
      size: 13,
    };
    const activeCharts = [];

    const usageCanvas = document.getElementById("promised-actual-chart");
    if (usageCanvas && payload.usage) {
      const usageChart = new window.Chart(usageCanvas, {
        type: "bar",
        data: {
          labels: payload.usage.labels,
          datasets: [
            {
              label: "Promised days",
              data: payload.usage.promised,
              backgroundColor: palette.teal,
              borderWidth: 0,
            },
            {
              label: "Actual uses",
              data: payload.usage.actual,
              backgroundColor: palette.green,
              borderWidth: 0,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          animation: reducedMotion ? false : undefined,
          plugins: {
            legend: {
              labels: { color: palette.ink, font: commonFont },
            },
          },
          scales: {
            x: { ticks: { color: palette.ink, font: commonFont }, grid: { display: false } },
            y: {
              beginAtZero: true,
              ticks: { color: palette.ink, font: commonFont },
              grid: { color: palette.border },
            },
          },
        },
      });
      activeCharts.push({ chart: usageChart, kind: "usage" });
    }

    const budgetCanvas = document.getElementById("budget-spent-chart");
    if (budgetCanvas && payload.budget) {
      const budgetChart = new window.Chart(budgetCanvas, {
        type: "bar",
        data: {
          labels: payload.budget.labels,
          datasets: [
            {
              label: payload.budget.datasetLabel || "Amount",
              data: payload.budget.values,
              backgroundColor: [palette.teal, palette.green, palette.coral],
              borderWidth: 0,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          animation: reducedMotion ? false : undefined,
          plugins: {
            legend: { display: false },
          },
          scales: {
            x: { ticks: { color: palette.ink, font: commonFont }, grid: { display: false } },
            y: {
              beginAtZero: true,
              ticks: { color: palette.ink, font: commonFont },
              grid: { color: palette.border },
            },
          },
        },
      });
      activeCharts.push({ chart: budgetChart, kind: "budget" });
    }

    if (activeCharts.length > 0) {
      document.addEventListener("unregret:themechange", () => {
        window.requestAnimationFrame(() => {
          const nextPalette = readChartPalette();
          activeCharts.forEach(({ chart, kind }) => applyChartTheme(chart, kind, nextPalette));
        });
      });
    }
  }

  document.addEventListener("DOMContentLoaded", initReportCharts);
})();
