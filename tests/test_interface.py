"""L'écran Streamlit, avec une fausse API."""

import re
from pathlib import Path

import httpx
import pytest
from streamlit.testing.v1 import AppTest

ALERTE = {"piece": "comp3", "nom": "régulateur de pression", "probabilite": 0.999, "seuil": 0.1,
          "causes": [{"indice": "pressure", "part": 1.0, "secondaire": False, "titre": "Pression trop élevée",
                      "detail": "120 en moyenne", "mesure": {"valeur": 120.0, "bas": 97.0, "haut": 105.0}}]}
MACHINES = [{"machine_id": 23, "en_alerte": True, "risque": 0.999, "piece": "comp3", "alertes": [ALERTE],
             "fiches": ["P03"]},
            {"machine_id": 7, "en_alerte": False, "risque": 0.6, "piece": "comp2", "alertes": [], "fiches": []}]
FICHE = {"numero": "P03", "titre": "régulateur de pression, pression trop haute", "texte": "**Fiche fictive**",
         "parties": [{"titre": "Machine en marche", "etapes": ["Comparer la pression."]},
                     {"titre": "Que faire", "etapes": ["**Arrêter** une seule fois."]}]}
POINTS = [{"date_heure": f"2015-11-{jour:02d}T06:00:00", "valeur": 100.0 if jour < 15 else 120.0} for jour in range(8, 16)]
HISTORIQUE = {"erreurs": [], "mesures": [
    {"capteur": "pressure", "nom": "Pression", "bas": 97.0, "haut": 105.0, "points": POINTS,
     "hors_normale_depuis": "2015-11-15T06:00:00"}]}


def lancer(monkeypatch, agent):
    """Ouvre l'écran. « agent » est la réponse de l'API quand on appelle l'agent."""
    appels = []

    def requete(methode, adresse, **options):
        appels.append((methode, adresse))
        if methode == "POST":
            return agent
        if "/historique" in adresse:
            return httpx.Response(200, json=HISTORIQUE)
        return httpx.Response(200, json={**FICHE, "numero": adresse[-3:]} if "/fiches/" in adresse else MACHINES)
    monkeypatch.setattr(httpx, "request", requete)
    return AppTest.from_file("../app/interface.py", default_timeout=30).run(), appels


def html_css():
    return Path("app/style.css").read_text(encoding="utf-8")


def html(ecran):
    return "".join(bloc.proto.body for bloc in ecran.get("html"))


def bouton(ecran, texte):
    return next(b for b in ecran.button if b.label == texte)


def test_la_machine_a_controler_est_en_tete(monkeypatch):
    ecran, appels = lancer(monkeypatch, None)
    assert not ecran.exception
    assert "<b>1 machine</b> à contrôler" in html(ecran)
    assert "Machine 23 : contrôler le régulateur de pression" in html(ecran)
    assert "Pression trop élevée depuis ce matin 6 h." in html(ecran)
    assert "> 99 %" in ecran.button(key="file23").label
    # Les étapes viennent de la fiche : elles sont là sans attendre l'assistant.
    assert "Comparer la pression." in html(ecran)
    # Fermée, la procédure doit quand même annoncer les consignes de sécurité.
    assert "mise en sécurité" in ecran.expander[0].label and not ecran.expander[0].proto.expanded
    assert html(ecran).count("données simulées") == 1 and "15 novembre" not in html(ecran)


def test_les_codes_d_erreur_du_meme_moment_sont_regroupes(monkeypatch):
    codes = [{"indice": f"error{n}", "secondaire": False, "titre": f"Code d'erreur {n}", "detail": "", "mesure": None}
             for n in (3, 2)]
    monkeypatch.setitem(ALERTE, "causes", ALERTE["causes"] + codes)
    monkeypatch.setitem(HISTORIQUE, "erreurs", [{"erreur": c["indice"], "date_heure": "2015-11-15T06:00:00"} for c in codes])
    ecran, _ = lancer(monkeypatch, None)
    assert "Codes d&#x27;erreur 2 et 3 signalés ce matin à 6 h." in html(ecran)


def test_cliquer_sur_une_machine_sans_alerte_montre_ses_mesures(monkeypatch):
    ecran, _ = lancer(monkeypatch, None)
    ecran.button(key="m7").click().run()
    assert not ecran.exception
    assert "Machine 7 : pas d'alerte" in html(ecran)


def test_deux_pieces_commencent_par_l_ordre_des_controles(monkeypatch):
    seconde = {**ALERTE, "piece": "comp2", "nom": "courroie d'entraînement"}
    monkeypatch.setitem(MACHINES[0], "alertes", [ALERTE, seconde])
    monkeypatch.setitem(MACHINES[0], "fiches", ["P07", "P03", "P02"])
    ecran, _ = lancer(monkeypatch, None)
    assert not ecran.exception
    assert "Dans quel ordre" in html(ecran) and "<b>Arrêter</b> une seule fois." in html(ecran)
    assert "Machine 23 : 2 pièces à contrôler" in html(ecran)


def test_api_en_panne_n_annonce_pas_zero_machine(monkeypatch):
    def panne(*args, **options):
        raise httpx.ConnectError("arrêtée")
    monkeypatch.setattr(httpx, "request", panne)
    ecran = AppTest.from_file("../app/interface.py", default_timeout=30).run()
    assert "Données indisponibles" in html(ecran) and "Aucune machine" not in html(ecran)
    assert "ne répond pas" in ecran.error[0].value


def test_l_ecran_parle_le_langage_de_la_maintenance(monkeypatch):
    ecran, _ = lancer(monkeypatch, None)
    visible = re.sub(r"<[^>]+>", " ", html(ecran).replace(html_css(), ""))
    for mot in ("modèle", "prédiction", "indice", "error", "probabilité"):
        assert mot not in visible.lower()


def test_l_agent_attend_un_clic(monkeypatch):
    _, appels = lancer(monkeypatch, None)
    assert not [a for a in appels if a[0] == "POST"]


def test_le_bouton_affiche_la_reponse_et_sa_fiche(monkeypatch):
    ecran, _ = lancer(monkeypatch, httpx.Response(200, json={"reponse": "Arrêter la machine.", "fiches": ["P03"],
                                                          "a_suivre": ["P10"]}))
    bouton(ecran, "Expliquer cette alerte").click().run()
    assert any("Arrêter la machine." in texte.value for texte in ecran.markdown)
    assert [e.label[:9] for e in ecran.expander[1:]] == ["Fiche P03", "Fiche P10"]


@pytest.mark.parametrize("reponse, attendu", [
    (httpx.Response(503, json={"detail": "limite atteinte"}), "limite atteinte"),
    (httpx.Response(500, text="Internal Server Error"), "erreur 500"),
])
def test_une_panne_de_l_agent_est_affichee(monkeypatch, reponse, attendu):
    ecran, _ = lancer(monkeypatch, reponse)
    bouton(ecran, "Expliquer cette alerte").click().run()
    assert not ecran.exception
    assert attendu in [erreur.value for erreur in ecran.error]


def test_un_refus_est_affiche_comme_tel(monkeypatch):
    ecran, _ = lancer(monkeypatch, httpx.Response(200, json={
        "question": "La machine surchauffe ?", "reponse": "Aucune fiche.", "fiches": [], "a_suivre": []}))
    ecran.text_input[0].set_value("La machine surchauffe ?")
    bouton(ecran, "Envoyer").click().run()
    assert ecran.warning[0].value == "Aucune fiche."


def test_une_journee_sans_alerte(monkeypatch):
    monkeypatch.setitem(MACHINES[0], "en_alerte", False)
    monkeypatch.setitem(MACHINES[0], "alertes", [])
    ecran, _ = lancer(monkeypatch, None)
    assert not ecran.exception
    assert "Aucune machine à contrôler" in html(ecran) and "Rien à signaler" in html(ecran)


def test_sans_assistant_l_ecran_reste_utile(monkeypatch):
    ecran, _ = lancer(monkeypatch, httpx.Response(429, json={"detail": "Limite de 8 questions atteinte."}))
    bouton(ecran, "Expliquer cette alerte").click().run()
    assert not ecran.exception
    assert "Limite de 8 questions" in ecran.error[0].value and "procédures" in ecran.info[0].value
    assert "Comparer la pression." in html(ecran)


@pytest.mark.parametrize("entete, attendu", [
    ("1.1.1.1, 8.8.8.8", "8.8.8.8"),  # la première valeur peut être écrite par le visiteur lui-même
    ("8.8.8.8, 10.0.0.3", "8.8.8.8"),  # adresse interne de l'hébergeur
])
def test_le_visiteur_est_reconnu_par_son_adresse(monkeypatch, entete, attendu):
    monkeypatch.setattr("streamlit.runtime.context.ContextProxy.headers", {"X-Forwarded-For": entete})
    recus = []
    ecran, _ = lancer(monkeypatch, None)
    requete = httpx.request

    def noter(methode, adresse, **options):
        if methode == "POST":
            recus.append(options["headers"]["X-Visiteur"])
            return httpx.Response(429, json={"detail": "limite"})
        return requete(methode, adresse, **options)
    monkeypatch.setattr(httpx, "request", noter)
    bouton(ecran, "Expliquer cette alerte").click().run()
    assert recus == [attendu]
