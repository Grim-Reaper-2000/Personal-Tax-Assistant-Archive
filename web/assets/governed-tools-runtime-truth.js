(() => {
  "use strict";

  let runtimeKind = null;
  const originalFetch = window.fetch.bind(window);

  function isLiveRuntime() {
    return String(runtimeKind || "").startsWith("live");
  }

  function rewriteText(value) {
    let text = String(value || "")
      .replaceAll(
        "Reading existing ONESOURCE options",
        "Reading existing options through the configured runtime",
      )
      .replaceAll(
        "loaded from ONESOURCE",
        "loaded through the configured runtime",
      );

    if (!runtimeKind || isLiveRuntime()) return text;

    return text
      .replaceAll(
        "I approve this exact live ONESOURCE change.",
        "I approve this exact rehearsal change.",
      )
      .replaceAll(
        "Fresh ONESOURCE readback",
        "Fresh rehearsal-runtime readback",
      )
      .replaceAll(
        "ONESOURCE returned the expected result",
        "The rehearsal runtime returned the expected result",
      );
  }

  function reconcile(root = document.body) {
    if (!root) return;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const changes = [];
    while (walker.nextNode()) {
      const node = walker.currentNode;
      const next = rewriteText(node.nodeValue);
      if (next !== node.nodeValue) changes.push([node, next]);
    }
    changes.forEach(([node, next]) => {
      node.nodeValue = next;
    });
  }

  window.fetch = async (...args) => {
    const response = await originalFetch(...args);
    const input = args[0];
    const url = typeof input === "string" ? input : input?.url || "";
    if (url.includes("/api/tools/governed/")) {
      response.clone().json().then((payload) => {
        if (payload?.runtimeKind) {
          runtimeKind = String(payload.runtimeKind);
          document.documentElement.dataset.governedRuntimeKind = runtimeKind;
          reconcile();
        }
      }).catch(() => {});
    }
    return response;
  };

  const observer = new MutationObserver(() => reconcile());
  document.addEventListener("DOMContentLoaded", () => {
    reconcile();
    observer.observe(document.body, {
      childList: true,
      characterData: true,
      subtree: true,
    });
  });
})();
