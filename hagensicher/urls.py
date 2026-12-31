from django.urls import path, re_path

from audit import views as audit
from hagensicher.views import farben, zustand
from konten import views as konten
from register import views as register
from verwaltung import views as verwaltung

urlpatterns = [
    path("zustand/", zustand, name="zustand"),
    re_path(
        r"^farben/([0-9A-F]{6})-([0-9A-F]{6})-([0-9A-F]{6})\.css$",
        farben,
        name="farben",
    ),
    re_path(r"^logo/([0-9a-f]{16}\.(?:svg|png))$", verwaltung.logo, name="logo"),
    path("", konten.startseite, name="startseite"),
    path("anmelden/", konten.anmelden, name="anmelden"),
    path("anmelden/code/", konten.anmelden_code, name="anmelden_code"),
    path("abmelden/", konten.abmelden, name="abmelden"),
    path("passwort-vergessen/", konten.passwort_vergessen, name="passwort_vergessen"),
    path("passwort-setzen/<uid>/<token>/", konten.passwort_setzen, name="passwort_setzen"),
    path("konto/", konten.konto, name="konto"),
    path("konto/passwort/", konten.passwort_aendern, name="passwort_aendern"),
    path("konto/zweiter-faktor/", konten.faktor_einrichten, name="faktor_einrichten"),
    re_path(
        r"^konto/zweiter-faktor/(?P<aktion>codes|entfernen)/$",
        konten.faktor_aendern,
        name="faktor_aendern",
    ),
    path("benutzer/", konten.benutzer_liste, name="benutzer_liste"),
    path("benutzer/neu/", konten.benutzer_neu, name="benutzer_neu"),
    path("benutzer/<int:pk>/", konten.benutzer_bearbeiten, name="benutzer_bearbeiten"),
    re_path(
        r"^benutzer/(?P<pk>\d+)/(?P<aktion>sperren|link|faktor)/$",
        konten.benutzer_aktion,
        name="benutzer_aktion",
    ),
    path(
        "benutzer/<int:pk>/ausscheiden/", konten.benutzer_ausscheiden, name="benutzer_ausscheiden"
    ),
    path("abfrage/", register.abfrage, name="abfrage"),
    path("erfassen/", register.erfassen, name="erfassen"),
    path("eintrag/<int:pk>/aendern/", register.aendern, name="eintrag_aendern"),
    path("eintrag/<int:pk>/loeschen/", register.loeschen, name="eintrag_loeschen"),
    path("einstellungen/", verwaltung.einstellungen, name="einstellungen"),
    path("einstellungen/aktualisierung/", verwaltung.aktualisierung, name="aktualisierung"),
    path("einstellungen/logo/", verwaltung.logo_aendern, name="logo_aendern"),
    path(
        "einstellungen/<slug:bereich>/",
        verwaltung.einstellungen_bereich,
        name="einstellungen_bereich",
    ),
    path("audit/", audit.liste, name="audit"),
]

handler403 = "konten.views.zugriff_verweigert"
