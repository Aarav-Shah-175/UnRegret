"use strict";

(function () {
  function initReportCharts() {
    const dataNode = document.getElementById("report-chart-data");
    if (!dataNode || typeof window.Chart === "undefined") return;

    const payload = JSON.parse(dataNode.textContent || "{}");
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const commonFont = {
      family: '"DM Sans", system-ui, sans-serif',
      size: 13,
    };

    const usageCanvas = document.getElementById("promised-actual-chart");
    if (usageCanvas && payload.usage) {
      new window.Chart(usageCanvas, {
        type: "bar",
        data: {
          labels: payload.usage.labels,
          datasets: [
            {
              label: "Promised days",
              data: payload.usage.promised,
              backgroundColor: "#0F5257",
              borderWidth: 0,
            },
            {
              label: "Actual uses",
              data: payload.usage.actual,
              backgroundColor: "#6BAE8A",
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
              labels: { color: "#3B3A36", font: commonFont },
            },
          },
          scales: {
            x: { ticks: { color: "#3B3A36", font: commonFont }, grid: { display: false } },
            y: {
              beginAtZero: true,
              ticks: { color: "#3B3A36", font: commonFont },
              grid: { color: "#D9CEBC" },
            },
          },
        },
      });
    }

    const budgetCanvas = document.getElementById("budget-spent-chart");
    if (budgetCanvas && payload.budget) {
      new window.Chart(budgetCanvas, {
        type: "bar",
        data: {
          labels: payload.budget.labels,
          datasets: [
            {
              label: payload.budget.datasetLabel || "Amount",
              data: payload.budget.values,
              backgroundColor: ["#0F5257", "#6BAE8A", "#F0735A"],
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
            x: { ticks: { color: "#3B3A36", font: commonFont }, grid: { display: false } },
            y: {
              beginAtZero: true,
              ticks: { color: "#3B3A36", font: commonFont },
              grid: { color: "#D9CEBC" },
            },
          },
        },
      });
    }
  }

  document.addEventListener("DOMContentLoaded", initReportCharts);
})();
