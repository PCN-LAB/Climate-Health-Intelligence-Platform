class ChartController {
  constructor() {
    this.trendChart = null;
    this.breakdownChart = null;
    this.currentTheme = 'light';
  }

  setTheme(theme) {
    this.currentTheme = theme;
    const textColor = theme === 'light' ? '#0f172a' : '#f8fafc';
    const gridColor = theme === 'light' ? 'rgba(15, 23, 42, 0.08)' : 'rgba(255, 255, 255, 0.05)';

    if (this.trendChart) {
      this.trendChart.options.scales.y.grid.color = gridColor;
      this.trendChart.options.scales.x.ticks.color = textColor;
      this.trendChart.options.scales.y.ticks.color = textColor;
      this.trendChart.update();
    }

    if (this.breakdownChart) {
      this.breakdownChart.options.scales.x.grid.color = gridColor;
      this.breakdownChart.options.scales.x.ticks.color = textColor;
      this.breakdownChart.options.scales.y.ticks.color = textColor;
      this.breakdownChart.update();
    }
  }

  initTrendChart(canvasId) {
    const ctx = document.getElementById(canvasId);
    if (!ctx) return;

    if (this.trendChart) this.trendChart.destroy();

    Chart.defaults.color = '#94a3b8';
    Chart.defaults.font.family = "'Inter', sans-serif";

    this.trendChart = new Chart(ctx, {
      type: 'line',
      data: {
        labels: [],
        datasets: [{
          label: 'Total Cases',
          data: [],
          borderColor: '#38bdf8',
          backgroundColor: 'rgba(56, 189, 248, 0.12)',
          borderWidth: 2,
          pointRadius: 0,
          pointHoverRadius: 5,
          pointHoverBackgroundColor: '#fff',
          pointHoverBorderColor: '#38bdf8',
          pointHoverBorderWidth: 2,
          fill: true,
          tension: 0.35
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            mode: 'index',
            intersect: false,
            backgroundColor: 'rgba(15, 23, 42, 0.9)',
            titleColor: '#f8fafc',
            bodyColor: '#38bdf8',
            borderColor: 'rgba(56, 189, 248, 0.3)',
            borderWidth: 1,
            padding: 10,
            cornerRadius: 8
          }
        },
        scales: {
          x: {
            grid: { display: false, drawBorder: false },
            ticks: {
              maxTicksLimit: 6,
              font: { size: 10 },
              color: this.currentTheme === 'light' ? '#0f172a' : '#f8fafc'
            }
          },
          y: {
            grid: { color: this.currentTheme === 'light' ? 'rgba(15, 23, 42, 0.08)' : 'rgba(255, 255, 255, 0.05)', drawBorder: false },
            ticks: {
              maxTicksLimit: 5,
              font: { size: 10 },
              color: this.currentTheme === 'light' ? '#0f172a' : '#f8fafc',
              callback: val => val >= 1000 ? (val / 1000).toFixed(1) + 'k' : val
            }
          }
        }
      }
    });
  }

  initBreakdownChart(canvasId) {
    const ctx = document.getElementById(canvasId);
    if (!ctx) return;

    if (this.breakdownChart) this.breakdownChart.destroy();

    this.breakdownChart = new Chart(ctx, {
      type: 'bar',
      data: {
        labels: [],
        datasets: [{
          data: [],
          backgroundColor: [
            '#38bdf8', '#818cf8', '#22d3ee', '#10b981', '#f59e0b',
            '#f43f5e', '#ec4899', '#a855f7', '#6366f1', '#14b8a6'
          ],
          borderRadius: 6,
          borderSkipped: false
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        indexAxis: 'y',
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: 'rgba(15, 23, 42, 0.9)',
            titleColor: '#f8fafc',
            bodyColor: '#fff',
            borderColor: 'rgba(255, 255, 255, 0.1)',
            borderWidth: 1,
            padding: 10,
            cornerRadius: 8
          }
        },
        scales: {
          x: {
            grid: { color: this.currentTheme === 'light' ? 'rgba(15, 23, 42, 0.08)' : 'rgba(255, 255, 255, 0.05)', drawBorder: false },
            ticks: {
              maxTicksLimit: 4,
              font: { size: 10 },
              color: this.currentTheme === 'light' ? '#0f172a' : '#f8fafc',
              callback: val => val >= 1000 ? (val / 1000).toFixed(1) + 'k' : val
            }
          },
          y: {
            grid: { display: false, drawBorder: false },
            ticks: {
              font: { size: 11, weight: '500' },
              color: this.currentTheme === 'light' ? '#0f172a' : '#f8fafc',
              callback: function(value) {
                const label = this.getLabelForValue(value);
                return label.length > 16 ? label.substring(0, 16) + '...' : label;
              }
            }
          }
        }
      }
    });
  }

  updateTrend(labels, values) {
    if (!this.trendChart) return;
    this.trendChart.data.labels = labels;
    this.trendChart.data.datasets[0].data = values;
    this.trendChart.update();
  }

  updateBreakdown(breakdownMap) {
    if (!this.breakdownChart) return;

    const sorted = Object.entries(breakdownMap)
      .filter(([_, count]) => count > 0)
      .sort((a, b) => b[1] - a[1]);

    const labels = sorted.map(item => item[0]);
    const values = sorted.map(item => item[1]);

    this.breakdownChart.data.labels = labels;
    this.breakdownChart.data.datasets[0].data = values;
    this.breakdownChart.update();
  }
}

window.chartController = new ChartController();
