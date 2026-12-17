function drawCharts() {
  if (!window.Chart) return;
  const style = getComputedStyle(document.documentElement);
  const text = style.getPropertyValue("--muted").trim();
  const border = style.getPropertyValue("--border").trim();
  const palette = ["#57c9b3", "#739df1", "#f6b971", "#b79be6", "#e98298", "#7ccfe6"];
  for (const canvas of document.querySelectorAll("[data-chart]")) {
    Chart.getChart(canvas)?.destroy();
    const type = canvas.dataset.chart;
    const points = JSON.parse(canvas.dataset.points);
    const pie = type === "doughnut";
    new Chart(canvas, {
      type,
      data: {
        labels: Object.keys(points),
        datasets: [{
          data: Object.values(points),
          backgroundColor: pie ? palette : "#57c9b383",
          borderColor: pie ? border : "#57c9b3",
          borderWidth: 2,
          tension: 0.25,
        }],
      },
      options: {
        maintainAspectRatio: false,
        animation: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? false : undefined,
        indexAxis: type === "bar" ? "y" : "x",
        plugins: { legend: { display: pie, position: "bottom", labels: { color: text, boxWidth: 10 } } },
        scales: pie ? {} : {
          x: { ticks: { color: text, precision: 0 }, grid: { color: border }, beginAtZero: type === "bar" },
          y: { ticks: { color: text, precision: 0 }, grid: { color: border }, beginAtZero: type === "line" },
        },
      },
    });
  }
}
drawCharts();
window.addEventListener("scamshield:theme", drawCharts);
