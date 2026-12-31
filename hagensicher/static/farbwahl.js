// Stellt neben jedes HEX-Feld mit data-farbe eine Farbauswahl. Beide halten sich gegenseitig aktuell.
document.querySelectorAll("input[data-farbe]").forEach((feld) => {
  const wahl = document.createElement("input");
  wahl.type = "color";
  wahl.setAttribute("aria-label", `${feld.labels[0].textContent.trim()} auswählen`);
  const uebernehmen = () => {
    if (/^#[0-9a-f]{6}$/i.test(feld.value)) wahl.value = feld.value;
  };
  uebernehmen();
  feld.addEventListener("input", uebernehmen);
  wahl.addEventListener("input", () => { feld.value = wahl.value.toUpperCase(); });
  const zeile = document.createElement("div");
  zeile.className = "farbwahl";
  feld.before(zeile);
  zeile.append(wahl, feld);
});
