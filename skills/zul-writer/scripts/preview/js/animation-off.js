(() => {
  const off = (H) => {
    try {
      if (!H || H.__zulWriterAnimationOff || typeof H.setOptions !== 'function') return H;
      H.__zulWriterAnimationOff = true;
      // chart.animation covers redraws, plotOptions.series.animation covers the entry
      // animation of each series -- the second is the one that truncates a line chart, and
      // chart-level setAnimation(false) alone does NOT suppress it.
      H.setOptions({chart: {animation: false},
                    plotOptions: {series: {animation: false}}});
    } catch (e) {}
    return H;
  };
  let value = window.Highcharts;
  try {
    Object.defineProperty(window, 'Highcharts', {
      configurable: true,
      enumerable: true,
      get() { return value; },
      set(v) { value = off(v); },
    });
  } catch (e) { return; }
  if (value) off(value);
})()