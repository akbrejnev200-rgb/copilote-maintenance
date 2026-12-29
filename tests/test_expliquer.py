"""Vérifie le choix et la rédaction des causes d'une alerte."""

import pandas as pd

from src.models.expliquer import arrondir, rediger, trois_causes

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
    return trois_causes(pd.Series(poids, index=LIGNE.index), LIGNE, REPERES, 23)


def test_les_causes_sont_regroupees_et_classees():
    # Tension : 2 + 3 = 5, devant error1 (4). La phrase cite la fenêtre qui pèse le plus.
    resultat = causes(2.0, 3.0, -1.0, 4.0, 0.0, 0.1)
    assert [c["indice"] for c in resultat] == ["volt", "error1", "age"]
    assert resultat[0]["titre"] == "Tension trop élevée"
    assert resultat[0]["detail"] == "188 en moyenne sur 24 h, la normale va de 165 à 177"
    assert resultat[0]["mesure"] == {"valeur": 188.0, "bas": 165.0, "haut": 177.0}
    assert (resultat[1]["titre"], resultat[1]["detail"], resultat[1]["mesure"]) == (
        "Code d'erreur 1", "signalé 1 fois dans les dernières 24 h (d'habitude : jamais)", None)
    assert [c["secondaire"] for c in resultat] == [False, False, True]


def test_un_indice_qui_baisse_le_risque_n_est_pas_une_cause():
    assert [c["indice"] for c in causes(0.0, 3.0, -1.0, 0.0, 0.0, -0.5)] == ["volt"]


def test_une_erreur_absente_n_est_pas_une_cause():
    assert "error2" not in [c["indice"] for c in causes(0.0, 3.0, 0.0, 1.0, 2.0, 0.1)]


def test_le_type_de_machine_est_ecrit_en_clair():
    ligne = pd.Series({"modele_model1": 1.0, "modele_model2": 0.0})
    assert rediger("modele_model1", ligne, {"modele_model1": {}}, 23) == (
        "Type de machine", "la machine 23 est de type 1")


def test_l_arrondi_ne_cache_pas_un_ecart():
    assert arrondir(127.1, 96.6, 104.7) == ["127", "97", "105"]
    assert arrondir(104.9, 96.6, 104.7) == ["104,9", "96,6", "104,7"]
