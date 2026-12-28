"""Vérifie le choix et la rédaction des causes d'une alerte."""

import pandas as pd
import pytest

from src.models.expliquer import rediger, trois_causes

LIGNE = pd.Series({"volt_moy_3h": 180.0, "volt_moy_24h": 188.0, "rotate_moy_24h": 450.0,
                   "error1_24h": 1.0, "error2_24h": 0.0, "age_machine_annees": 14.0})
REPERES = {
    "volt_moy_3h": {"bas": 156.0, "median": 170.0, "haut": 186.0},
    "volt_moy_24h": {"bas": 165.0, "median": 170.0, "haut": 177.0},
    "rotate_moy_24h": {"bas": 425.0, "median": 449.0, "haut": 466.0},
    "error1_24h": {"bas": 0.0, "median": 0.0, "haut": 0.0},
    "error2_24h": {"bas": 0.0, "median": 0.0, "haut": 0.0},
    "age_machine_annees": {"bas": 1.0, "median": 12.0, "haut": 20.0},
}


def causes(*poids):
    return trois_causes(pd.Series(poids, index=LIGNE.index), LIGNE, REPERES, {})


def test_les_causes_sont_regroupees_et_classees():
    # Tension : 2 + 3 = 5, devant error1 (4). La phrase cite la fenêtre qui pèse le plus.
    resultat = causes(2.0, 3.0, -1.0, 4.0, 0.0, 0.1)
    assert [c["indice"] for c in resultat] == ["volt", "error1", "age"]
    assert resultat[0]["phrase"] == (
        "Tension : 188,0 en moyenne sur 24 h, au-dessus de la plage habituelle (165,0 à 177,0)")
    assert [c["secondaire"] for c in resultat] == [False, False, True]


def test_un_indice_qui_baisse_le_risque_n_est_pas_une_cause():
    assert [c["indice"] for c in causes(0.0, 3.0, -1.0, 0.0, 0.0, -0.5)] == ["volt"]


def test_une_erreur_absente_n_est_pas_une_cause():
    assert "error2" not in [c["indice"] for c in causes(0.0, 3.0, 0.0, 1.0, 2.0, 0.1)]


@pytest.mark.parametrize("ici, constat", [
    (3.0, "environ 3 fois plus de pannes"),
    (1.2, "un peu plus de pannes"),
    (1.0, "à peu près autant de pannes"),
    (0.5, "moins de pannes"),
])
def test_le_type_de_machine_est_compare_au_parc(ici, constat):
    ligne = pd.Series({"modele_model1": 1.0, "modele_model2": 0.0})
    contexte = {"machine_id": 23, "piece": "comp3", "effectifs": {"model1": 16, "model2": 17},
                "frequences": {"model1": ici, "model2": 0.8, "tous": 1.0}}
    phrase = rediger("modele_model1", ligne, {"modele_model1": {}}, contexte)
    assert "la machine 23 est de type 1, comme 15 autres machines du parc" in phrase
    assert f"ont eu {constat} de comp3 que la moyenne du parc" in phrase
