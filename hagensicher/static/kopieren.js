// Knöpfe mit data-kopiere übernehmen den Text des genannten Feldes in die Zwischenablage.
document.querySelectorAll("[data-kopiere]").forEach((knopf) => {
  const beschriftung = knopf.textContent;
  knopf.addEventListener("click", async () => {
    const feld = document.getElementById(knopf.dataset.kopiere);
    try {
      await navigator.clipboard.writeText(feld.value);
      knopf.textContent = "Kopiert";
    } catch {
      feld.focus();
      feld.setSelectionRange(0, feld.value.length);
      knopf.textContent = "Markiert";
    }
    setTimeout(() => { knopf.textContent = beschriftung; }, 2000);
  });
});
