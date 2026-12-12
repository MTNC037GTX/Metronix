/* Metronix Chart & Layout Helper — fixes squeezed ECharts across all pages */
(function () {
  const trackedCharts = new Map();

  function safeResize(chart, el) {
    if (!chart || chart.isDisposed()) return;
    if (el && el.clientWidth > 0 && el.clientHeight > 0) {
      chart.resize();
    }
  }

  function observeChart(chart, el) {
    if (!chart || !el) return;
    trackedCharts.set(el, chart);

    if (typeof ResizeObserver !== 'undefined') {
      const ro = new ResizeObserver(() => {
        requestAnimationFrame(() => safeResize(chart, el));
      });
      ro.observe(el);
      if (el.parentElement) ro.observe(el.parentElement);
    }

    // Re-measure after Tailwind Play CDN & web fonts finish layout
    requestAnimationFrame(() => safeResize(chart, el));
    setTimeout(() => safeResize(chart, el), 120);
    setTimeout(() => safeResize(chart, el), 400);
    if (document.fonts && document.fonts.ready) {
      document.fonts.ready.then(() => safeResize(chart, el));
    }
  }

  // Wrap echarts.init so every chart on every page automatically gets ResizeObserver
  function patchEcharts() {
    if (typeof window.echarts === 'undefined' || window.echarts.__mxPatched) return;
    const origInit = window.echarts.init.bind(window.echarts);
    window.echarts.init = function (dom, theme, opts) {
      const instance = origInit(dom, theme, opts);
      observeChart(instance, dom);
      return instance;
    };
    window.echarts.__mxPatched = true;
  }

  patchEcharts();
  document.addEventListener('DOMContentLoaded', patchEcharts);

  window.addEventListener('resize', () => {
    trackedCharts.forEach((chart, el) => safeResize(chart, el));
  });

  window.addEventListener('pageshow', () => {
    trackedCharts.forEach((chart, el) => {
      setTimeout(() => safeResize(chart, el), 60);
    });
  });

  // Global show/hide sidebar toggle inside nav bar above Dashboard
  function initSidebarToggle() {
    const sidebar = document.querySelector('aside.bg-bg-sidebar');
    const nav = sidebar && sidebar.querySelector('nav');
    const main = document.querySelector('main.ml-64');
    if (!sidebar || !nav || !main || document.getElementById('mx-sidebar-toggle')) return;

    const row = document.createElement('div');
    row.className = 'mx-sidebar-toggle-row';

    const btn = document.createElement('button');
    btn.id = 'mx-sidebar-toggle';
    btn.type = 'button';
    btn.title = 'Collapse navigation';
    btn.setAttribute('aria-label', 'Toggle navigation');
    btn.innerHTML = '<i class="fas fa-chevron-left"></i>';
    row.appendChild(btn);
    nav.insertBefore(row, nav.firstChild);

    function applyState(collapsed) {
      document.body.classList.toggle('mx-sidebar-collapsed', collapsed);
      btn.setAttribute('aria-expanded', String(!collapsed));
      btn.title = collapsed ? 'Show navigation' : 'Hide navigation';
      btn.innerHTML = collapsed
        ? '<i class="fas fa-chevron-right"></i>'
        : '<i class="fas fa-chevron-left"></i>';
      setTimeout(() => {
        trackedCharts.forEach((chart, el) => safeResize(chart, el));
      }, 210);
    }

    if (localStorage.getItem('mx_sidebar_collapsed') === '1') {
      applyState(true);
    }

    btn.addEventListener('click', () => {
      const next = !document.body.classList.contains('mx-sidebar-collapsed');
      localStorage.setItem('mx_sidebar_collapsed', next ? '1' : '0');
      applyState(next);
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initSidebarToggle);
  } else {
    initSidebarToggle();
  }

  window.MetronixCharts = {
    palette: ['#575AD0', '#00C896', '#22D3EE', '#F59E0B', '#EC4899', '#8B5CF6', '#38BDF8', '#FF5757'],
    tooltipStyle: {
      backgroundColor: 'rgba(10, 8, 30, 0.96)',
      borderColor: 'rgba(117, 121, 245, 0.35)',
      borderWidth: 1,
      textStyle: { color: '#F1F5F9', fontFamily: 'IBM Plex Sans, sans-serif', fontSize: 14 },
    },
    axisStyle: {
      axisLine: { lineStyle: { color: 'rgba(148, 163, 184, 0.2)' } },
      axisTick: { show: false },
      axisLabel: { color: '#94A3B8', fontFamily: 'IBM Plex Mono, monospace', fontSize: 13 },
      splitLine: { lineStyle: { color: 'rgba(148, 163, 184, 0.08)', type: 'dashed' } },
    },
    init: function (idOrEl, option) {
      patchEcharts();
      const el = typeof idOrEl === 'string' ? document.getElementById(idOrEl) : idOrEl;
      if (!el || typeof window.echarts === 'undefined') return null;
      const chart = window.echarts.init(el);
      const merged = Object.assign({ backgroundColor: 'transparent', color: this.palette }, option);
      if (merged.tooltip && !merged.tooltip.backgroundColor) {
        merged.tooltip = Object.assign({}, this.tooltipStyle, merged.tooltip);
      }
      chart.setOption(merged);
      return chart;
    },
  };
})();
