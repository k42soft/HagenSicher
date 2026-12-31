// Lädt die Seite neu, sobald der Updater fertig ist. Fehler sind normal, solange die Anwendung neu startet.
const ende = Date.now() + 45 * 60 * 1000;
const nachsehen = async () => {
  try {
    const antwort = await fetch(location.href, { cache: "no-store" });
    if (antwort.ok) {
      const seite = new DOMParser().parseFromString(await antwort.text(), "text/html");
      const meldung = seite.querySelector("[data-laeuft]");
      if (!meldung) {
        location.reload();
        return;
      }
      document.querySelector("[data-laeuft]").textContent = meldung.textContent;
    }
  } catch {
    // Der nächste Versuch folgt gleich.
  }
  if (Date.now() < ende) setTimeout(nachsehen, 4000);
};
setTimeout(nachsehen, 4000);
