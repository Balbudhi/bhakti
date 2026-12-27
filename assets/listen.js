// Counts songs played for the owner's total. It reports only that a song was
// played, never which one or by whom. See docs/OWNER_INTAKE.md, "Songs played".
const LISTENED_SECONDS = 30;

export function attach({ audio }) {
  if (location.hostname !== "bhakti.eeshan.xyz" || navigator.webdriver
      || navigator.globalPrivacyControl === true || navigator.doNotTrack === "1") return;
  let song, heard, counted, last;
  const restart = () => { heard = 0; counted = false; last = null; };
  restart();
  // A seek, including the one that restores a reconnected song, moves the position
  // without playing it, so measuring resumes from wherever it lands.
  audio.addEventListener("seeking", () => { last = null; });
  audio.addEventListener("ended", restart);
  audio.addEventListener("timeupdate", () => {
    if (audio.dataset.songSlug !== song) {
      song = audio.dataset.songSlug;
      restart();
    }
    if (audio.seeking) return;
    const position = audio.currentTime;
    if (last !== null && position > last) heard += position - last;
    last = position;
    const enough = Number.isFinite(audio.duration) ? Math.min(LISTENED_SECONDS, audio.duration / 2) : LISTENED_SECONDS;
    if (counted || !heard || heard < enough) return;
    counted = true;
    // Counting must never affect listening. A retry could count one song twice.
    fetch("https://owner.bhakti.eeshan.xyz/api/listen", {
      method: "POST", mode: "cors", credentials: "omit", referrerPolicy: "no-referrer", cache: "no-store", keepalive: true,
      headers: { "Content-Type": "text/plain" }, body: "{}",
    }).catch(() => {});
  });
}
