"""L'écran Streamlit, avec une fausse API."""

import re

import httpx
import pytest
from streamlit.testing.v1 import AppTest

ALERTE = {"piece": "comp3", "nom": "régulateur de pression", "probabilite": 0.999, "seuil": 0.1,
          "causes": [{"indice": "pressure", "part": 1.0, "secondaire": False, "titre": "Pression trop élevée",
                      "detail": "120 en moyenne", "mesure": {"valeur": 120.0, "bas": 97.0, "haut": 105.0}}]}
MACHINES = [{"machine_id": 23, "en_alerte": True, "risque": 0.999, "piece": "comp3", "alertes": [ALERTE]},
            {"machine_id": 7, "en_alerte": False, "risque": 0.6, "piece": "comp2", "alertes": []}]
FICHE = {"numero": "P03", "titre": "comp3, pression trop haute", "texte": "**Fiche fictive**"}


def lancer(monkeypatch, agent):
    """Ouvre l'écran. « agent » est la réponse de l'API quand on appelle l'agent."""
    appels = []

    def requete(methode, adresse, **options):
        appels.append((methode, adresse))
        if methode == "POST":
            return agent
        return httpx.Response(200, json=FICHE if "/fiches/" in adresse else MACHINES)
    monkeypatch.setattr(httpx, "request", requete)
    return AppTest.from_file("../app/interface.py", default_timeout=30).run(), appels


def html(ecran):
    return "".join(bloc.proto.body for bloc in ecran.get("html"))


def test_la_machine_a_controler_est_en_tete(monkeypatch):
    ecran, appels = lancer(monkeypatch, None)
    assert not ecran.exception
    assert ecran.radio[0].options == ["**Machine 23**"]
    assert list(ecran.dataframe[0].value["Machine"]) == ["7"]
    assert "1 machine à contrôler aujourd'hui" in html(ecran)
    assert "régulateur de pression" in html(ecran) and "&gt; 99 %" in html(ecran)
    assert "Pression trop élevée" in html(ecran) and "120 en moyenne" in html(ecran)


def test_l_ecran_parle_le_langage_de_la_maintenance(monkeypatch):
    ecran, _ = lancer(monkeypatch, None)
    visible = re.sub(r"<[^>]+>", " ", html(ecran).split("/* Complète le thème")[0])
    for mot in ("modèle", "prédiction", "indice", "error", "probabilité"):
        assert mot not in visible.lower()


def test_l_agent_attend_un_clic(monkeypatch):
    _, appels = lancer(monkeypatch, None)
    assert not [a for a in appels if a[0] == "POST"]


def test_le_bouton_affiche_la_reponse_et_sa_fiche(monkeypatch):
    ecran, _ = lancer(monkeypatch, httpx.Response(200, json={"reponse": "Arrêter la machine.", "fiches": ["P03"],
                                                          "a_suivre": ["P10"]}))
    ecran.button[0].click().run()
    assert any("Arrêter la machine." in texte.value for texte in ecran.markdown)
    assert [e.label[:9] for e in ecran.expander[1:]] == ["Fiche P03", "Fiche P10"]


@pytest.mark.parametrize("reponse, attendu", [
    (httpx.Response(503, json={"detail": "limite atteinte"}), "limite atteinte"),
    (httpx.Response(500, text="Internal Server Error"), "erreur 500"),
])
def test_une_panne_de_l_agent_est_affichee(monkeypatch, reponse, attendu):
    ecran, _ = lancer(monkeypatch, reponse)
    ecran.button[0].click().run()
    assert not ecran.exception
    assert attendu in [erreur.value for erreur in ecran.error]


def test_un_refus_est_affiche_comme_tel(monkeypatch):
    ecran, _ = lancer(monkeypatch, httpx.Response(200, json={
        "question": "La machine surchauffe ?", "reponse": "Aucune fiche.", "fiches": [], "a_suivre": []}))
    ecran.text_input[0].set_value("La machine surchauffe ?")
    ecran.button[1].click().run()
    assert ecran.warning[0].value == "Aucune fiche."


def test_une_journee_sans_alerte(monkeypatch):
    monkeypatch.setitem(MACHINES[0], "en_alerte", False)
    monkeypatch.setitem(MACHINES[0], "alertes", [])
    ecran, _ = lancer(monkeypatch, None)
    assert not ecran.exception
    assert "Aucune machine à contrôler" in html(ecran)
