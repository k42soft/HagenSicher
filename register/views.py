import time

from django.contrib import messages
from django.db import transaction
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.formats import date_format
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods

from audit.models import Eintrag, protokollieren
from konten.ausscheiden import ausgeschiedene_loeschen
from konten.models import Benutzer
from konten.rechte import Rolle, nur_fuer
from register.formulare import AbfrageFormular, AenderungFormular, LoeschFormular, PersonFormular
from register.models import Aenderung, Person
from verwaltung.models import Einstellungen
from verwaltung.sicherung import saeubern_im_hintergrund

Art = Eintrag.Art
nur_benutzer = nur_fuer(Rolle.BENUTZER)
formular_seite = require_http_methods(["GET", "HEAD", "POST"])
TREFFER_FRIST = 15 * 60


@nur_benutzer
@sensitive_post_parameters()
@formular_seite
def erfassen(request):
    formular = PersonFormular(request.POST or None)
    if request.method == "POST" and formular.is_valid():
        with transaction.atomic():
            person = formular.save(commit=False)
            person.erfasst_von = request.user
            person.orgakennziffer = request.user.orgakennziffer
            person.save()
            protokollieren(Art.ERFASSUNG, request.user, eintrag=person.pk)
        # Kein Hinweis auf vorhandene Einträge: Das wäre eine Abfrage ohne Protokoll.
        messages.success(request, "Die Person ist erfasst.")
        return redirect("erfassen")
    return render(request, "register/erfassen.html", {"formular": formular})


def reihenfolge(person, nachname, vorname):
    """Genaue Schreibweise zuerst, dann nach Erfassungsdatum (neueste oben)."""
    genau = person.nachname.casefold() == nachname.casefold() and (
        not vorname or person.vorname.casefold() == vorname.casefold()
    )
    return (not genau, -person.erfasst_am.timestamp())


def suche_ausfuehren(benutzer, daten):
    """Sucht und protokolliert in einer Transaktion.

    Liefert (Treffer, Anzahl) oder None, wenn das Limit erreicht ist.
    """
    einstellungen = Einstellungen.laden()
    with transaction.atomic():
        # Die Sperre verhindert, dass gleichzeitige Abfragen das Limit umgehen.
        Benutzer.objects.select_for_update().get(pk=benutzer.pk)
        letzte_stunde = Eintrag.objects.filter(
            art=Art.ABFRAGE,
            benutzer=benutzer,
            zeitpunkt__gt=timezone.now() - timezone.timedelta(hours=1),
        )
        if letzte_stunde.count() >= einstellungen.abfragen_pro_stunde:
            protokollieren(Art.ABFRAGE_LIMIT, benutzer, grund=daten["grund"])
            return None
        gefunden = Person.objects.suchen(daten["nachname"], daten["vorname"], daten["geburtsdatum"])
        anzahl = gefunden.count()
        treffer = []
        if anzahl <= einstellungen.max_treffer:
            treffer = sorted(
                gefunden.prefetch_related("aenderungen"),
                key=lambda p: reihenfolge(p, daten["nachname"], daten["vorname"]),
            )
        suche = {"nachname": daten["nachname"]}
        if daten["vorname"]:
            suche["vorname"] = daten["vorname"]
        if daten["geburtsdatum"]:
            suche["geburtsdatum"] = daten["geburtsdatum"].isoformat()
        protokollieren(
            Art.ABFRAGE,
            benutzer,
            grund=daten["grund"],
            suche=suche,
            anzahl=anzahl,
            angezeigt=[p.pk for p in treffer],
        )
    return treffer, anzahl


@nur_benutzer
@sensitive_post_parameters()
@formular_seite
def abfrage(request):
    formular = AbfrageFormular(request.POST or None)
    werte = {"formular": formular}
    if request.method == "POST" and formular.is_valid():
        ergebnis = suche_ausfuehren(request.user, formular.cleaned_data)
        if ergebnis is None:
            formular.add_error(
                None, "Du hast die erlaubte Zahl an Abfragen pro Stunde erreicht. Bitte warte."
            )
        else:
            treffer, anzahl = ergebnis
            # Nur diese Einträge darf der Benutzer für kurze Zeit ändern oder löschen.
            request.session["treffer"] = {"ids": [p.pk for p in treffer], "zeit": time.time()}
            werte |= {
                "gesucht": True,
                "treffer": treffer,
                "zu_viele": anzahl > len(treffer),
                "hoechstzahl": Einstellungen.laden().max_treffer,
            }
    return render(request, "register/abfrage.html", werte)


def aus_letzter_abfrage(request, pk):
    erlaubt = request.session.get("treffer", {"ids": [], "zeit": 0})
    if pk not in erlaubt["ids"] or time.time() - erlaubt["zeit"] > TREFFER_FRIST:
        raise Http404
    person = Person.objects.gueltig().select_for_update().filter(pk=pk).first()
    if person is None:
        raise Http404
    return person


def als_text(wert):
    return wert if isinstance(wert, str) else date_format(wert, "d.m.Y")


@nur_benutzer
@sensitive_post_parameters()
@formular_seite
@transaction.atomic
def aendern(request, pk):
    person = aus_letzter_abfrage(request, pk)
    alt = {f: getattr(person, f) for f in PersonFormular.Meta.fields}
    formular = AenderungFormular(
        request.POST or None, instance=person, initial={"fassung": person.fassung}
    )
    if request.method == "POST" and formular.is_valid():
        neu = {f: formular.cleaned_data[f] for f in alt}
        geaendert = [f for f in alt if alt[f] != neu[f]]
        if formular.cleaned_data["fassung"] != Person.objects.values_list("fassung", flat=True).get(
            pk=pk
        ):
            formular.add_error(
                None,
                "Der Eintrag wurde inzwischen geändert. Bitte frage ihn neu ab.",
            )
        elif not geaendert:
            formular.add_error(None, "Du hast nichts geändert.")
        else:
            person = formular.save(commit=False)
            person.fassung += 1
            person.save()
            Aenderung.objects.bulk_create(
                Aenderung(
                    person=person,
                    benutzer=request.user,
                    orgakennziffer=request.user.orgakennziffer,
                    feld=f,
                    alt=als_text(alt[f]),
                    neu=als_text(neu[f]),
                    begruendung=formular.cleaned_data["begruendung"],
                )
                for f in geaendert
            )
            protokollieren(Art.AENDERUNG, request.user, eintrag=pk, felder=geaendert)
            messages.success(request, "Die Änderung ist gespeichert.")
            return redirect("abfrage")
    return render(request, "register/aendern.html", {"formular": formular, "pk": pk})


@nur_benutzer
@sensitive_post_parameters()
@formular_seite
@transaction.atomic
def loeschen(request, pk):
    person = aus_letzter_abfrage(request, pk)
    formular = LoeschFormular(request.POST or None)
    if request.method == "POST" and formular.is_valid():
        person.delete()
        ausgeschiedene_loeschen()
        transaction.on_commit(saeubern_im_hintergrund)
        protokollieren(
            Art.LOESCHUNG, request.user, grund=formular.cleaned_data["begruendung"], eintrag=pk
        )
        messages.success(request, "Der Eintrag ist gelöscht.")
        return redirect("abfrage")
    return render(request, "register/loeschen.html", {"formular": formular, "person": person})
