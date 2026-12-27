// One visit per visible document. Returning to the same tab is not another visit.
(() => {
  if (location.hostname !== "bhakti.eeshan.xyz") return;
  // Remove the old day receipt without reading it. Storage can be disabled.
  try { localStorage.removeItem("bhakti-visit"); } catch (_) {}
  if (navigator.webdriver || navigator.globalPrivacyControl === true || navigator.doNotTrack === "1") return;

  function count() {
    if (document.visibilityState !== "visible") return;
    document.removeEventListener("visibilitychange", count);
    fetch("https://owner.bhakti.eeshan.xyz/api/visit", {
      method: "POST", mode: "cors", credentials: "omit", referrerPolicy: "no-referrer", cache: "no-store", keepalive: true,
      headers: { "Content-Type": "text/plain" }, body: "{}",
    }).catch(() => {});
  }
  document.addEventListener("visibilitychange", count);
  count();
})();
