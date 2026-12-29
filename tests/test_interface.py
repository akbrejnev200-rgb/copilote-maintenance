"""L'écran Streamlit, avec une fausse API."""

import httpx
import pytest
from streamlit.testing.v1 import AppTest

ALERTE = {"piece": "comp3", "probabilite": 0.999, "seuil": 0.1,
          "causes": [{"indice": "pressure", "part": 1.0, "secondaire": False, "phrase": "Pression : 120,0"}]}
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


def test_l_alerte_s_affiche_sans_appeler_l_agent(monkeypatch):
    ecran, appels = lancer(monkeypatch, None)
    assert not ecran.exception
    assert list(ecran.dataframe[0].value["Machine"]) == ["23", "7"]
    assert "1 machine à contrôler en priorité" in html(ecran)
    assert "Prédiction du modèle pour les 24 heures" in html(ecran)
    assert "pièce menacée : comp3" in html(ecran) and "&gt; 99 %" in html(ecran)
    assert "<td>Pression</td><td>120,0</td>" in html(ecran)
    assert not [a for a in appels if a[0] == "POST"]


def test_le_bouton_affiche_la_reponse_et_sa_fiche(monkeypatch):
    ecran, _ = lancer(monkeypatch, httpx.Response(200, json={"reponse": "Arrêter la machine.", "fiches": ["P03"]}))
    ecran.button[0].click().run()
    assert any("Arrêter la machine." in texte.value for texte in ecran.markdown)
    assert "P03" in ecran.expander[0].label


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
        "question": "La machine surchauffe ?", "reponse": "Aucune fiche.", "fiches": []}))
    ecran.text_input[0].set_value("La machine surchauffe ?")
    ecran.button[1].click().run()
    assert ecran.warning[0].value == "Aucune fiche."


def test_une_journee_sans_alerte(monkeypatch):
    monkeypatch.setitem(MACHINES[0], "en_alerte", False)
    monkeypatch.setitem(MACHINES[0], "alertes", [])
    ecran, _ = lancer(monkeypatch, None)
    assert not ecran.exception
    assert "Aucune machine en alerte" in html(ecran)
