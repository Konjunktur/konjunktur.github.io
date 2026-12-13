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

  function init() {
    var frames = document.querySelectorAll("iframe.plotly-chart");
    Array.prototype.forEach.call(frames, register);

    window.addEventListener("resize", function () {
      Array.prototype.forEach.call(document.querySelectorAll("iframe.plotly-chart"), resizeFrame);
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
