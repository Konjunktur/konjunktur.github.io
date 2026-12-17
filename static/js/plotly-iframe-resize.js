(function () {
  "use strict";

  var MAX_RETRIES = 40;
  var RETRY_MS = 150;

  function resizeFrame(iframe) {
    var win;
    var doc;
    try {
      win = iframe.contentWindow;
      doc = win && win.document;
    } catch (e) {
      return false;
    }
    if (!win || !doc || !win.Plotly || !win.Plotly.Plots) return false;

    var graphs = doc.querySelectorAll(".plotly-graph-div");
    if (!graphs.length) return false;

    Array.prototype.forEach.call(graphs, function (gd) {
      try {
        win.Plotly.Plots.resize(gd);
      } catch (e) {
      }
    });
    return true;
  }

  function retry(iframe, remaining) {
    if (resizeFrame(iframe) || remaining <= 0) return;
    setTimeout(function () {
      retry(iframe, remaining - 1);
    }, RETRY_MS);
  }

  function register(iframe) {
    if (iframe.dataset.plotlyResizeReady === "1") return;
    iframe.dataset.plotlyResizeReady = "1";
    iframe.addEventListener("load", function () {
      retry(iframe, MAX_RETRIES);
    });
    retry(iframe, MAX_RETRIES);
  }

  function applyHeight(event) {
    var data = event.data;
    if (!data || data.type !== "chart-resize" || typeof data.height !== "number") return;
    var frames = document.querySelectorAll("iframe.plotly-chart");
    for (var i = 0; i < frames.length; i += 1) {
      var frame = frames[i];
      try {
        if (frame.contentWindow === event.source) {
          frame.style.height = Math.ceil(data.height) + "px";
          break;
        }
      } catch (e) {}
    }
  }

  function init() {
    var frames = document.querySelectorAll("iframe.plotly-chart");
    Array.prototype.forEach.call(frames, register);

    window.addEventListener("resize", function () {
      Array.prototype.forEach.call(document.querySelectorAll("iframe.plotly-chart"), resizeFrame);
    });
    if (!window.__plotlyChartResizeListener) {
      window.__plotlyChartResizeListener = true;
      window.addEventListener("message", applyHeight);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
