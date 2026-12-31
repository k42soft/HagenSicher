import datetime
import re

import pytest
from django.utils import timezone
from freezegun import freeze_time

from audit.models import Eintrag
from register.models import Aenderung, Person
from register.schreibweise import suchformen
from verwaltung.models import Einstellungen

pytestmark = pytest.mark.django_db
Art = Eintrag.Art
ANNA = {
    "vorname": "Anna-Lena",
    "nachname": "Müller",
    "geburtsdatum": "1990-05-17",
    "grund": "Fundsache",
}


def gleich(a, b):
    return bool(set(suchformen(a)) & set(suchformen(b)))


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("René", "Rene"),
        ("René", "Rene\u0301"),
        ("Müller", "Mueller"),
        ("Müller", "Muller"),
        ("MÜLLER", "mu\u0308ller"),
        ("Groß", "Gross"),
        ("GROSS", "Groß"),
        ("Anna-Lena", "Anna Lena"),
        ("Anna-Lena", "Annalena"),
        ("O'Neill", "O’Neill"),
        ("O'Neill", "ONeill"),
        ("Łukasz", "Lukasz"),
        ("Jørgensen", "Joergensen"),
        ("Jørgensen", "Jorgensen"),
        ("Yılmaz", "Yilmaz"),
        ("İbrahim", "Ibrahim"),
        ("Nguyễn", "Nguyen"),
    ],
)
def test_gleiche_namen(a, b):
    assert gleich(a, b)


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("Meier", "Mayer"),
        ("Schmidt", "Schmitt"),
        ("Anna", "Anne"),
        ("Mueller", "Muller"),
        ("Anna", "Anna-Lena"),
    ],
)
def test_verschiedene_namen(a, b):
    assert not gleich(a, b)


# ------------------------------------------------------------------ Erfassen


def test_erfassen(als):
    c = als()
    assert c.post("/erfassen/", ANNA).status_code == 302
    person = Person.objects.get()
    assert (person.erfasst_von, person.orgakennziffer) == (c.benutzer, c.benutzer.orgakennziffer)
    eintrag = Eintrag.objects.get(art=Art.ERFASSUNG)
    assert eintrag.angaben == {"eintrag": person.pk}


def test_erfassen_verraet_keine_dublette(als):
    c = als()
    seiten = []
    for _ in range(2):
        antwort = c.post("/erfassen/", ANNA, follow=True)
        seiten.append(re.sub(r'csrfmiddlewaretoken" value="\w+"', "", antwort.text))
    assert seiten[0] == seiten[1]
    assert Person.objects.count() == 2


@pytest.mark.parametrize(
    "falsch",
    [
        {"geburtsdatum": (timezone.localdate() + datetime.timedelta(days=2)).isoformat()},
        {"geburtsdatum": "1899-12-31"},
        {"geburtsdatum": "31.02.1990"},
        {"vorname": "%"},
        {"nachname": "M*"},
        {"nachname": "-"},
        {"nachname": ""},
        {"grund": "  "},
        {"grund": "x" * 501},
    ],
)
def test_ungueltige_angaben(als, falsch):
    assert als().post("/erfassen/", {**ANNA, **falsch}).status_code == 200
    assert not Person.objects.exists()


@pytest.mark.parametrize("rolle", ["auditor", "admin"])
def test_nur_benutzer_haben_zugriff_auf_das_register(als, rolle):
    c = als(rolle)
    for pfad in ("/erfassen/", "/abfrage/", "/eintrag/1/aendern/", "/eintrag/1/loeschen/"):
        assert c.get(pfad).status_code == 403
        assert c.post(pfad, ANNA).status_code == 403


# ------------------------------------------------------------------- Abfragen


@pytest.fixture
def person(konto):
    def anlegen(**werte):
        wer = konto()
        werte = {
            **ANNA,
            "geburtsdatum": datetime.date(1990, 5, 17),
            "erfasst_von": wer,
            "orgakennziffer": wer.orgakennziffer,
            **werte,
        }
        return Person.objects.create(**werte)

    return anlegen


def frage(c, **werte):
    return c.post("/abfrage/", {"nachname": "Mueller", "grund": "Prüfung", **werte})


def test_abfrage_findet_schreibvariante(als, person):
    p = person()
    c = als()
    text = frage(c, vorname="anna lena").text
    for erwartet in ("Anna-Lena Müller", "17.05.1990", "Fundsache", p.orgakennziffer):
        assert erwartet in text
    eintrag = Eintrag.objects.get(art=Art.ABFRAGE)
    assert eintrag.grund == "Prüfung"
    assert eintrag.angaben == {
        "suche": {"nachname": "Mueller", "vorname": "anna lena"},
        "anzahl": 1,
        "angezeigt": [p.pk],
    }


def test_geburtsdatum_muss_genau_stimmen(als, person):
    person()
    c = als()
    assert "1 Treffer" in frage(c, geburtsdatum="1990-05-17").text
    assert "Kein Treffer" in frage(c, geburtsdatum="1990-05-18").text
    assert "Kein Treffer" in frage(c, vorname="Anna", geburtsdatum="1990-05-17").text
    assert Eintrag.objects.filter(art=Art.ABFRAGE).count() == 3


def test_nachname_allein_genuegt_nicht(als, person):
    person()
    text = frage(als()).text
    assert "Vorname oder Geburtsdatum" in text
    assert "Anna-Lena" not in text
    assert not Eintrag.objects.filter(art=Art.ABFRAGE).exists()


def test_ohne_grund_keine_abfrage(als, person):
    person()
    assert "Anna-Lena" not in frage(als(), geburtsdatum="1990-05-17", grund="").text


def test_zu_viele_treffer_zeigen_keinen(als, person):
    for _ in range(11):
        person()
    text = frage(als(), geburtsdatum="1990-05-17").text
    assert "Zu viele Treffer" in text
    assert "Anna-Lena" not in text
    angaben = Eintrag.objects.get(art=Art.ABFRAGE).angaben
    assert (angaben["anzahl"], angaben["angezeigt"]) == (11, [])


def test_genaue_schreibweise_steht_oben(als, person):
    person(nachname="Mueller")
    person(nachname="Müller")
    text = frage(als(), geburtsdatum="1990-05-17").text
    assert text.index("Lena Mueller") < text.index("Lena Müller")


def test_ohne_audit_kein_ergebnis(als, person, monkeypatch):
    person()
    c = als()
    c.raise_request_exception = False

    def kaputt(*args, **kwargs):
        raise RuntimeError

    monkeypatch.setattr("register.views.protokollieren", kaputt)
    antwort = frage(c, geburtsdatum="1990-05-17")
    assert antwort.status_code == 500
    assert "Anna-Lena" not in antwort.text


def test_limit_pro_stunde(als, person):
    person()
    Einstellungen.laden()
    Einstellungen.objects.update(abfragen_pro_stunde=2)
    c = als()
    with freeze_time(timezone.now()) as uhr:
        for _ in range(2):
            assert "1 Treffer" in frage(c, geburtsdatum="1990-05-17").text
        assert "Anna-Lena" not in frage(c, geburtsdatum="1990-05-17").text
        assert Eintrag.objects.filter(art=Art.ABFRAGE_LIMIT).count() == 1
        uhr.tick(3601)
        c = als(c.benutzer)
        assert "1 Treffer" in frage(c, geburtsdatum="1990-05-17").text


def test_abgelaufene_eintraege_sind_unsichtbar(als, person):
    p = person()
    Person.objects.filter(pk=p.pk).update(erfasst_am=timezone.now() - timezone.timedelta(days=366))
    assert "Kein Treffer" in frage(als(), geburtsdatum="1990-05-17").text


# --------------------------------------------------------- Ändern und Löschen

NEU = {**ANNA, "nachname": "Schulze", "begruendung": "Heirat", "fassung": 1}


def test_zugriff_nur_ueber_eigene_abfrage(als, person):
    p, fremd = person(), person(nachname="Anders")
    c = als()
    assert c.get(f"/eintrag/{p.pk}/aendern/").status_code == 404
    frage(c, geburtsdatum="1990-05-17")
    assert c.get(f"/eintrag/{p.pk}/aendern/").status_code == 200
    assert c.post(f"/eintrag/{fremd.pk}/loeschen/", {"begruendung": "x"}).status_code == 404
    assert als().get(f"/eintrag/{p.pk}/aendern/").status_code == 404
    with freeze_time(timezone.now() + timezone.timedelta(minutes=16)):
        assert c.get(f"/eintrag/{p.pk}/aendern/").status_code == 404


def test_aendern_mit_verlauf(als, person):
    p = person()
    c = als()
    frage(c, geburtsdatum="1990-05-17")
    assert c.post(f"/eintrag/{p.pk}/aendern/", {**NEU, "begruendung": ""}).status_code == 200
    assert not Aenderung.objects.exists()
    assert c.post(f"/eintrag/{p.pk}/aendern/", NEU).status_code == 302
    assert "Kein Treffer" in frage(c, geburtsdatum="1990-05-17").text
    text = frage(als(), nachname="schulze", geburtsdatum="1990-05-17").text
    for erwartet in ("<del>Müller</del> → Schulze", "Heirat", c.benutzer.orgakennziffer):
        assert erwartet in text
    alt, p = p, Person.objects.get()
    assert p.erfasst_am == alt.erfasst_am
    assert Eintrag.objects.get(art=Art.AENDERUNG).angaben == {
        "eintrag": p.pk,
        "felder": ["nachname"],
    }


def test_gleichzeitige_aenderung_wird_erkannt(als, person):
    p = person()
    a, b = als(), als()
    for c in (a, b):
        frage(c, geburtsdatum="1990-05-17")
    a.post(f"/eintrag/{p.pk}/aendern/", NEU)
    antwort = b.post(f"/eintrag/{p.pk}/aendern/", {**NEU, "nachname": "Falsch"})
    assert "inzwischen geändert" in antwort.text
    assert Person.objects.get().nachname == "Schulze"


def test_loeschen_entfernt_alles(als, person):
    p = person()
    c = als()
    frage(c, geburtsdatum="1990-05-17")
    c.post(f"/eintrag/{p.pk}/aendern/", {**NEU, "nachname": "Mueller"})
    assert c.post(f"/eintrag/{p.pk}/loeschen/").status_code == 200
    assert c.post(f"/eintrag/{p.pk}/loeschen/", {"begruendung": "Antrag"}).status_code == 302
    assert not Person.objects.exists()
    assert not Aenderung.objects.exists()
    eintrag = Eintrag.objects.get(art=Art.LOESCHUNG)
    assert (eintrag.grund, eintrag.angaben) == ("Antrag", {"eintrag": p.pk})


# --------------------------------------------------------------------- Audit


def test_auditor_sieht_abfragen(als, person):
    person()
    c = als()
    frage(c, geburtsdatum="1990-05-17", grund="Aktenzeichen 7")
    auditor = als("auditor")
    text = auditor.get("/audit/").text
    for erwartet in ("Mueller", "17.05.1990", "Aktenzeichen 7", str(c.benutzer)):
        assert erwartet in text
    passend = {"art": "abfrage", "benutzer": c.benutzer.pk, "von": timezone.localdate()}
    assert "Aktenzeichen 7" in auditor.get("/audit/", passend).text
    for daneben in (
        {"kennziffer": "gibt-es-nicht"},
        {"bis": "2020-01-01"},
        {"art": "loeschung"},
        {"von": "unsinn"},
    ):
        assert "Aktenzeichen 7" not in auditor.get("/audit/", daneben).text


@pytest.mark.parametrize("rolle", ["benutzer", "admin"])
def test_audit_nur_fuer_auditoren(als, rolle):
    assert als(rolle).get("/audit/").status_code == 403


def test_abfrage_nennt_noetige_angaben(als):
    seite = als().get("/abfrage/").text
    assert "freiwillig" not in seite
    assert seite.count("(Vorname oder Geburtsdatum ist nötig)") == 2
