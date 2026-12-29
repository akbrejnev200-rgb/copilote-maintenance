"""Les routes de l'API, sans base, sans modèle et sans clé : les calculs sont remplacés par des faux."""

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import src.api.main as api
from src.agent.agent import REFUS
from src.agent.modele import ErreurModele
from src.api.limites import Limite
from src.api.risques import classer, hors_normale_depuis

JOUR = {"jour": "2015-11-15"}
CAUSES = [{"indice": "pressure", "part": 0.9, "secondaire": False, "titre": "Pression trop élevée",
           "detail": "120 en moyenne", "mesure": {"valeur": 120.0, "bas": 97.0, "haut": 105.0}},
          {"indice": "age", "part": 0.05, "secondaire": True, "titre": "Âge de la machine", "detail": "14 ans",
           "mesure": None}]
ALERTE = {"machine_id": 23, "piece": "comp3", "nom": "régulateur de pression", "probabilite": 0.4, "seuil": 0.1, "causes": CAUSES}


@pytest.fixture
def client(monkeypatch):
    # Machine 7 : risque plus haut (0,6), mais sous le seuil de sa pièce.
    probas = np.array([[0.0, 0.6, 0.0, 0.0], [0.0, 0.0, 0.4, 0.0], [0.1, 0.0, 0.0, 0.0]])
    machines = classer(pd.DataFrame({"machine_id": [7, 23, 50]}), probas, [ALERTE])
    monkeypatch.setattr(api, "machines_du", lambda jour: machines)
    monkeypatch.setattr(api, "repondre", lambda question: {"reponse": "Suivre P10, puis P99.", "fiches": ["P03"]})
    return TestClient(api.app)


def test_les_machines_en_alerte_passent_devant(client):
    machines = client.get("/machines", params=JOUR).json()
    assert [m["machine_id"] for m in machines] == [23, 7, 50]
    assert [m["en_alerte"] for m in machines] == [True, False, False]


def test_le_detail_donne_la_piece_et_les_causes(client):
    machine = client.get("/machines/23", params=JOUR).json()
    assert machine["alertes"][0]["piece"] == "comp3"
    assert machine["alertes"][0]["causes"] == CAUSES


def test_l_agent_recoit_les_causes_fortes_de_l_alerte(client):
    reponse = client.post("/machines/23/explication", params=JOUR).json()
    assert reponse["fiches"] == ["P03"]
    assert "régulateur de pression" in reponse["question"] and "Pression trop élevée : 120 en moyenne" in reponse["question"]
    # P10 existe et peut être lue ; P99 n'existe pas.
    assert reponse["a_suivre"] == ["P10"]
    assert "14 ans" not in reponse["question"]


def test_deux_pieces_les_mesures_se_comparent_avant_l_arret():
    assert "avant l'arrêt" not in api.question_alerte([ALERTE])
    assert "avant l'arrêt" in api.question_alerte([ALERTE, ALERTE])


def test_chaque_alerte_donne_ses_fiches():
    probas = np.array([[0.9, 0.0, 0.9, 0.0], [0.0, 0.0, 0.9, 0.0]])
    alertes = [{**ALERTE, "machine_id": 1}, {**ALERTE, "machine_id": 1, "piece": "comp1"}, {**ALERTE, "machine_id": 2}]
    machines = classer(pd.DataFrame({"machine_id": [1, 2]}), probas, alertes)
    # Deux pièces : la fiche qui donne l'ordre des contrôles passe devant.
    assert [m["fiches"] for m in machines] == [["P07", "P03", "P01"], ["P03"]]


def test_hors_normale_depuis_la_derniere_sortie():
    points = [{"date_heure": heure, "valeur": valeur} for heure, valeur in enumerate([110, 100, 106, 120])]
    assert hors_normale_depuis(points, 97, 105) == 2
    assert hors_normale_depuis(points[:2], 97, 105) is None


def test_les_etapes_de_la_fiche_sont_rangees_par_partie(client):
    parties = {p["titre"]: p["etapes"] for p in client.get("/fiches/P03").json()["parties"]}
    assert "Suivre la fiche P10 (mise en sécurité)." in parties["Arrêter la machine"]


def test_sans_alerte_l_agent_n_est_pas_appele(client):
    assert client.post("/machines/7/explication", params=JOUR).status_code == 409


def test_machine_inconnue(client):
    assert client.get("/machines/999", params=JOUR).status_code == 404


@pytest.mark.parametrize("jour", ["2015-10-31", "2016-01-01", "hier"])
def test_un_jour_deja_vu_par_le_modele_ou_illisible_est_refuse(client, jour):
    assert client.get("/machines", params={"jour": jour}).status_code == 422


def test_le_refus_de_l_agent_passe_tel_quel(client, monkeypatch):
    monkeypatch.setattr(api, "repondre", lambda question: {"reponse": REFUS, "fiches": []})
    reponse = client.post("/questions", json={"question": "La machine surchauffe ?"})
    assert reponse.status_code == 200
    assert reponse.json()["reponse"] == REFUS and reponse.json()["fiches"] == []


def test_un_modele_sature_est_signale(client, monkeypatch):
    def sature(question):
        raise ErreurModele("limite de demandes atteinte")
    monkeypatch.setattr(api, "repondre", sature)
    reponse = client.post("/questions", json={"question": "Que faire ?"})
    assert reponse.status_code == 503 and "limite" in reponse.json()["detail"]


@pytest.mark.parametrize("question", ["", "   ", "a" * 501])
def test_question_vide_ou_trop_longue(client, question):
    assert client.post("/questions", json={"question": question}).status_code == 422


def test_la_fiche_citee_peut_etre_lue(client):
    assert "Fiche fictive" in client.get("/fiches/P03").json()["texte"]
    assert client.get("/fiches/P99").status_code == 404


def test_sans_base_le_message_dit_quoi_lancer(client, monkeypatch):
    def absent(jour):
        raise FileNotFoundError
    monkeypatch.setattr(api, "machines_du", absent)
    reponse = client.get("/machines", params=JOUR)
    assert reponse.status_code == 503 and "src.models.enregistrer" in reponse.json()["detail"]


def test_un_visiteur_ne_peut_pas_epuiser_le_quota_des_autres(client, monkeypatch):
    monkeypatch.setattr(api, "LIMITE", Limite(2))

    def demander(visiteur):
        return client.post("/questions", json={"question": "Que faire ?"}, headers={"X-Visiteur": visiteur}).status_code
    assert [demander("a"), demander("a"), demander("a"), demander("b")] == [200, 200, 429, 200]
    # Les alertes et les fiches restent accessibles.
    assert client.get("/machines", params=JOUR).status_code == 200


def test_la_limite_repart_chaque_jour():
    jours = iter([1, 1, 1, 2, 2])
    limite = Limite(1, lambda: next(jours))
    assert [limite.autoriser("a"), limite.autoriser("a"), limite.autoriser("a")] == [True, False, True]
