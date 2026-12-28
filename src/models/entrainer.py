"""Entraîne et compare XGBoost et un petit réseau PyTorch, en version générale et par pièce.

Usage, depuis la racine du projet : python -m src.models.entrainer
Suivi : mlflow ui --backend-store-uri sqlite:///mlflow.db
"""

import argparse
import copy

import duckdb
import mlflow
import numpy as np
import pandas as pd
import torch
import xgboost as xgb
from sklearn.metrics import average_precision_score

from src.features.importer import BASE, RACINE
from src.models.decoupage import PERIODE

GENERALE = ["panne_24h"]
PIECES = [f"panne_comp{i}_24h" for i in range(1, 5)]
# Jamais dans les indices : l'identité de la machine, la date, et ce que l'on cherche à prédire.
INTERDITES = ["machine_id", "date_heure", "periode", *GENERALE, *PIECES]
# Retirés aussi : dans ces données simulées, ils révèlent un calendrier de pannes tous les 15 jours.
AGES_PIECES = [f"age_comp{i}_jours" for i in range(1, 5)]

# Une panne ratée coûte plus cher qu'un contrôle inutile. Le chiffre 10 est une hypothèse.
COUT_PANNE_RATEE = 10


def charger():
    """La table découpée par période, et les indices prêts pour les modèles."""
    with duckdb.connect(str(BASE), read_only=True) as connexion:
        table = connexion.execute(f"SELECT *, {PERIODE} AS periode FROM entrainement").df()
    return table, preparer_indices(table)


def preparer_indices(table):
    """Retire les colonnes interdites et les âges des pièces, puis transforme le modèle de machine en colonnes 0/1."""
    return pd.get_dummies(table.drop(columns=INTERDITES + AGES_PIECES), columns=["modele"], dtype=float)


def entrainer_arbres(x_app, y_app, x_val, y_val, graine):
    """Renvoie la liste des modèles XGBoost, un par cible."""
    modeles = []
    for cible in y_app.columns:
        modele = xgb.XGBClassifier(
            n_estimators=1000, learning_rate=0.05, max_depth=5, subsample=0.8, colsample_bytree=0.8,
            # Arrêt sur l'erreur de probabilité : l'AUC-PR, déjà proche de 1, stoppait après 5 arbres.
            eval_metric="logloss", early_stopping_rounds=50, random_state=graine,
            n_jobs=4,  # fixe, car le nombre de cœurs change légèrement les arbres
        )
        modele.fit(x_app, y_app[cible], eval_set=[(x_val, y_val[cible])], verbose=False)
        modeles.append(modele)
    return modeles


def predire_arbres(modeles, x):
    """Une colonne de probabilités par modèle."""
    return np.column_stack([m.predict_proba(x)[:, 1] for m in modeles])


def entrainer_xgboost(*donnees):
    """Un modèle par cible. Renvoie une fonction qui donne une probabilité par cible."""
    modeles = entrainer_arbres(*donnees)
    return lambda x: predire_arbres(modeles, x)


def entrainer_reseau(x_app, y_app, x_val, y_val, graine):
    """Un seul réseau, avec une sortie par cible. S'arrête quand la validation ne progresse plus."""
    torch.manual_seed(graine)
    # Moyenne et écart-type viennent de l'apprentissage seul, sinon le test influencerait le modèle.
    moyenne, ecart = x_app.mean(), x_app.std()

    def tenseur(x):
        return torch.tensor(((x - moyenne) / ecart).to_numpy(), dtype=torch.float32)

    torch.set_num_threads(4)
    entrees, sorties = tenseur(x_app), torch.tensor(y_app.to_numpy(), dtype=torch.float32)
    reseau = torch.nn.Sequential(
        torch.nn.Linear(entrees.shape[1], 64), torch.nn.ReLU(),
        torch.nn.Linear(64, 32), torch.nn.ReLU(),
        torch.nn.Linear(32, sorties.shape[1]),
    )
    optimiseur = torch.optim.Adam(reseau.parameters(), lr=1e-3)
    perte = torch.nn.BCEWithLogitsLoss()

    def predire(x):
        with torch.no_grad():
            return torch.sigmoid(reseau(tenseur(x))).numpy()

    reel_val = torch.tensor(y_val.to_numpy(), dtype=torch.float32)
    meilleur, poids, attente = float("inf"), None, 0
    for _ in range(40):
        for lot in torch.randperm(len(entrees)).split(1024):
            optimiseur.zero_grad()
            perte(reseau(entrees[lot]), sorties[lot]).backward()
            optimiseur.step()
        with torch.no_grad():
            erreur = perte(reseau(tenseur(x_val)), reel_val).item()
        if erreur < meilleur:
            meilleur, poids, attente = erreur, copy.deepcopy(reseau.state_dict()), 0
        else:
            attente += 1
            if attente == 6:
                break
    reseau.load_state_dict(poids)
    return predire


def choisir_seuil(reel, proba, cout=COUT_PANNE_RATEE):
    """Le seuil le moins cher : cout x pannes ratées + contrôles inutiles. À égalité, le plus bas."""
    ordre = np.argsort(-proba, kind="stable")
    reel, proba = np.asarray(reel)[ordre], proba[ordre]
    trouvees = np.cumsum(reel)
    total = cout * (reel.sum() - trouvees) + np.cumsum(1 - reel)
    # Deux lignes de même probabilité sont alertées ensemble : on ne coupe pas entre elles.
    total = np.where(np.append(proba[1:] != proba[:-1], True), total, np.inf)
    return float(proba[len(total) - 1 - np.argmin(total[::-1])])


def mesurer(reel, alerte, score):
    """Rappel, précision et AUC-PR, avec le détail des erreurs."""
    reel, alerte = np.asarray(reel) == 1, np.asarray(alerte)
    bonnes = int((reel & alerte).sum())
    return {
        "rappel": bonnes / reel.sum(), "precision": bonnes / max(alerte.sum(), 1),
        "auc_pr": average_precision_score(reel, score),
        "ratees": int(reel.sum()) - bonnes, "inutiles": int(alerte.sum()) - bonnes,
    }


def evaluer(table, indices, entrainer, cibles, graine=42, cout=COUT_PANNE_RATEE):
    """Entraîne, choisit les seuils sur la validation, puis mesure sur la validation et le test."""
    parties = {p: table.periode == p for p in ("entrainement", "validation", "test")}
    app, val = parties["entrainement"], parties["validation"]
    predire = entrainer(indices[app], table.loc[app, cibles], indices[val], table.loc[val, cibles], graine)
    probas = {p: predire(indices[parties[p]]) for p in ("validation", "test")}
    seuils = [choisir_seuil(table.loc[val, c], probas["validation"][:, i], cout) for i, c in enumerate(cibles)]

    mesures = []
    for periode, proba in probas.items():
        reel, alertes = table[parties[periode]], proba >= seuils
        # La machine est en alerte dès qu'une de ses pièces l'est.
        mesures.append({"periode": periode, "cible": "machine",
                        **mesurer(reel.panne_24h, alertes.any(axis=1), proba.max(axis=1))})
        if len(cibles) > 1:
            mesures += [{"periode": periode, "cible": c, **mesurer(reel[c], alertes[:, i], proba[:, i])}
                        for i, c in enumerate(cibles)]
    return pd.DataFrame(mesures), dict(zip(cibles, seuils)), probas


ESSAIS = {
    "XGBoost général": (entrainer_xgboost, GENERALE),
    "XGBoost par pièce": (entrainer_xgboost, PIECES),
    "PyTorch général": (entrainer_reseau, GENERALE),
    "PyTorch par pièce": (entrainer_reseau, PIECES),
}


if __name__ == "__main__":
    options = argparse.ArgumentParser()
    options.add_argument("--graine", type=int, default=42)
    graine = options.parse_args().graine
    mlflow.set_tracking_uri(f"sqlite:///{(RACINE / 'mlflow.db').as_posix()}")
    mlflow.set_experiment("etape-4-modeles")
    table, indices = charger()
    for nom, (entrainer, cibles) in ESSAIS.items():
        with mlflow.start_run(run_name=nom):
            mesures, seuils, _ = evaluer(table, indices, entrainer, cibles, graine)
            mlflow.log_params({"graine": graine, "cout_panne_ratee": COUT_PANNE_RATEE, "indices": len(indices.columns)})
            mlflow.log_metrics({f"seuil_{c}": s for c, s in seuils.items()})
            for m in mesures.to_dict("records"):
                mlflow.log_metrics({f"{m['periode']}_{m['cible']}_{k}": m[k]
                                    for k in ("rappel", "precision", "auc_pr", "ratees", "inutiles")})
        print(f"\n{nom}, seuils : { {c: round(s, 3) for c, s in seuils.items()} }")
        print(mesures.round(4).to_string(index=False))
