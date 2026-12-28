(() => {
  // Installed mobile apps keep a fixed page scale. Some iOS versions ignore
  // touch-action: manipulation for double-tap zoom, so CSS alone is not enough.
  // Ordinary browser tabs and desktop apps retain their scalable viewport.
  const mobileStandalone = navigator.standalone === true
    || window.matchMedia?.("(display-mode: standalone) and (any-pointer: coarse)").matches;
  if (mobileStandalone) {
    const viewport = document.querySelector('meta[name="viewport"]');
    if (viewport) {
      const retained = (viewport.getAttribute("content") || "width=device-width")
        .split(",").map(part => part.trim())
        .filter(part => part && !/^(?:initial-scale|minimum-scale|maximum-scale|user-scalable)\s*=/i.test(part));
      viewport.setAttribute("content", [...retained, "initial-scale=1", "minimum-scale=1", "maximum-scale=1", "user-scalable=no"].join(", "));
    }
  }

  if (!("serviceWorker" in navigator)) return;

  // The worker can take control immediately. Navigation fetches fresh HTML,
  // so an update never needs to restart an open or just-restored document.
  let lastCheck = 0;
  window.addEventListener("load", async () => {
    try {
      const registration = await navigator.serviceWorker.register("/sw.js?v=31", { updateViaCache: "none" });
      const checkForUpdate = () => {
        const now = Date.now();
        if (now - lastCheck < 5 * 60 * 1000) return;
        lastCheck = now;
        registration.update().catch(() => {});
      };
      checkForUpdate();
      document.addEventListener("visibilitychange", () => {
        if (document.visibilityState !== "visible") return;
        checkForUpdate();
      });
      window.addEventListener("pageshow", event => {
        if (event.persisted) checkForUpdate();
      });
    } catch (_) {
      // The site remains fully usable when service workers are unavailable.
    }
  });
})();
