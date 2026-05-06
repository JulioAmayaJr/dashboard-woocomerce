
const emptyData = () => Array(120).fill(0);  // 120 minutos = 2 horas
const labels = Array.from({ length: 120 }, (_, i) => {
  const minutesAgo = 119 - i;
  const now = new Date();
  now.setMinutes(now.getMinutes() - minutesAgo);
  return now.toTimeString().slice(0, 5); // Muestra formato "HH:MM"
});

const createChart = (ctx, datasets) => {
  return new Chart(ctx, {
    type: "line",
    data: {
      labels: labels,
      datasets: datasets,
    },
    options: {
      animation: false,
      responsive: true,
      scales: {
        y: {
          beginAtZero: true,
        },
      },
    },
  });
};

// Crear las gráficas una sola vez
const cpuChart = createChart(document.getElementById("cpuLineChart").getContext("2d"), [
  {
    label: "CPU (%)",
    data: emptyData(),
    borderColor: "#007bff",
    fill: false,
    tension: 0.3,
  },
]);

const ramChart = createChart(document.getElementById("ramLineChart").getContext("2d"), [
  {
    label: "RAM (%)",
    data: emptyData(),
    borderColor: "#9b59b6",
    fill: false,
    tension: 0.3,
  },
]);

const diskChart = createChart(document.getElementById("diskLineChart").getContext("2d"), [
  {
    label: "Disco (%)",
    data: emptyData(),
    borderColor: "#2ecc71",
    fill: false,
    tension: 0.3,
  },
]);

const netChart = createChart(document.getElementById("netLineChart").getContext("2d"), [
  {
    label: "Enviado (KB/s)",
    data: emptyData(),
    borderColor: "#e67e22",
    fill: false,
    tension: 0.3,
  },
  {
    label: "Recibido (KB/s)",
    data: emptyData(),
    borderColor: "#3498db",
    fill: false,
    tension: 0.3,
  },
]);

// Dirección del backend remoto (ajustable)
const API_URL = "http://5.161.80.186:5002/api/system-stats";

setInterval(async () => {
  try {
    const res = await fetch(API_URL);
    const stats = await res.json();

    const updateChart = (chart, datasetIndex, value) => {
      const dataset = chart.data.datasets[datasetIndex];
      dataset.data.push(value);
      dataset.data.shift();
      chart.update();
    };

    updateChart(cpuChart, 0, stats.cpu);
    updateChart(ramChart, 0, stats.ram_percent);
    updateChart(diskChart, 0, stats.disk_percent);
    updateChart(netChart, 0, parseFloat(stats.net_sent_kbps.toFixed(2)));
    updateChart(netChart, 1, parseFloat(stats.net_recv_kbps.toFixed(2)));
  } catch (error) {
    console.error("Error al obtener datos del servidor remoto:", error);
  }
}, 30000); // 60,000 ms = 1 minuto
