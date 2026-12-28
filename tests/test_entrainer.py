"""Vérifie le choix du seuil et les colonnes données aux modèles."""

import numpy as np
import pandas as pd

from src.models.entrainer import AGES_PIECES, INTERDITES, choisir_seuil, preparer_indices

REEL = np.array([1, 0, 0, 1, 0])
PROBA = np.array([0.9, 0.8, 0.7, 0.6, 0.1])


def test_une_panne_chere_baisse_le_seuil():
    # Trouver la 2e panne coûte 2 contrôles inutiles : rentable à 10 contre 1, pas à 1 contre 1.
    assert choisir_seuil(REEL, PROBA, cout=10) == 0.6
    assert choisir_seuil(REEL, PROBA, cout=1) == 0.9


def test_les_probabilites_egales_restent_ensemble():
    assert choisir_seuil(np.array([1, 0, 1]), np.array([0.5, 0.5, 0.2]), cout=10) == 0.2


def test_aucune_colonne_interdite_dans_les_indices():
    table = pd.DataFrame({c: [0] for c in INTERDITES + AGES_PIECES} | {"volt_moy_3h": [170.0], "modele": ["model1"]})
    assert list(preparer_indices(table)) == ["volt_moy_3h", "modele_model1"]
