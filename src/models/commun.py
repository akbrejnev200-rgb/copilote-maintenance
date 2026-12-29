"""Ce que l'entraînement et l'application partagent : les indices, les modèles enregistrés et le calcul du risque.

Sans PyTorch ni MLflow : l'application n'en a pas besoin, et ils alourdiraient l'image Docker.
"""

import json

import numpy as np
import pandas as pd
import xgboost as xgb

from src.features.importer import RACINE

DOSSIER = RACINE / "modeles"
GENERALE = ["panne_24h"]
PIECES = [f"panne_comp{i}_24h" for i in range(1, 5)]
# Jamais dans les indices : l'identité de la machine, la date, et ce que l'on cherche à prédire.
INTERDITES = ["machine_id", "date_heure", "periode", *GENERALE, *PIECES]
# Retirés aussi : dans ces données simulées, ils révèlent un calendrier de pannes tous les 15 jours.
AGES_PIECES = [f"age_comp{i}_jours" for i in range(1, 5)]


def preparer_indices(table):
    """Retire les colonnes interdites et les âges des pièces, puis transforme le modèle de machine en colonnes 0/1."""
    return pd.get_dummies(table.drop(columns=INTERDITES + AGES_PIECES), columns=["modele"], dtype=float)


def predire_arbres(modeles, x):
    """Une colonne de probabilités par modèle."""
    return np.column_stack([m.predict_proba(x)[:, 1] for m in modeles])


def lire_modeles(dossier=DOSSIER):
    """Relit les 4 modèles, dans l'ordre comp1 à comp4."""
    modeles = []
    for cible in PIECES:
        modele = xgb.XGBClassifier()
        modele.load_model(dossier / f"{cible}.json")
        modeles.append(modele)
    return modeles


def lire(dossier=DOSSIER):
    """Les 4 modèles, et les réglages : ordre des colonnes, seuils et repères normaux."""
    return lire_modeles(dossier), json.loads((dossier / "reglages.json").read_text(encoding="utf-8"))
