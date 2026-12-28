"""Entraîne le modèle retenu, XGBoost par pièce, et l'enregistre dans modeles/ avec ses réglages.

Usage, depuis la racine du projet : python -m src.models.enregistrer
"""

import json

import duckdb
import xgboost as xgb

from src.features.importer import BASE, RACINE
from src.models.decoupage import DEBUT_VALIDATION
from src.models.entrainer import PIECES, charger, entrainer_arbres, evaluer, predire_arbres

DOSSIER = RACINE / "modeles"
GRAINE = 42


def calculer_reperes(indices, normales):
    """Valeur habituelle de chaque indice : médiane, et plage où tombent 90 % des lignes normales."""
    quantiles = indices[normales].quantile([0.05, 0.5, 0.95])
    return {c: dict(zip(("bas", "median", "haut"), quantiles[c].tolist())) for c in indices.columns}


def pannes_par_type(connexion):
    """Pannes par machine pendant l'apprentissage, pour chaque pièce : par type de machine, et pour tous."""
    lignes = connexion.execute(f"""
        WITH pannes AS (SELECT * FROM failures WHERE date_heure < TIMESTAMP '{DEBUT_VALIDATION}')
        SELECT piece, coalesce(m.modele, 'tous') AS type,
               count(p.machine_id) / count(DISTINCT m.machine_id) AS par_machine
        FROM machines m
        CROSS JOIN (SELECT unnest(['comp1', 'comp2', 'comp3', 'comp4']) AS piece)
        LEFT JOIN pannes p ON p.machine_id = m.machine_id AND p.composant = piece
        GROUP BY GROUPING SETS ((piece, m.modele), (piece))
    """).fetchall()
    resultat = {}
    for piece, type_machine, par_machine in lignes:
        resultat.setdefault(piece, {})[type_machine] = par_machine
    return resultat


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


if __name__ == "__main__":
    table, indices = charger()
    app, val = table.periode == "entrainement", table.periode == "validation"
    DOSSIER.mkdir(exist_ok=True)
    for cible, modele in zip(PIECES, entrainer_arbres(
            indices[app], table.loc[app, PIECES], indices[val], table.loc[val, PIECES], GRAINE)):
        modele.save_model(DOSSIER / f"{cible}.json")

    # Seuils et scores sont calculés sur les modèles relus : on juge ce qui est vraiment enregistré.
    relus = lire_modeles()
    mesures, seuils, _ = evaluer(table, indices, lambda *_: lambda x: predire_arbres(relus, x), PIECES)
    with duckdb.connect(str(BASE), read_only=True) as connexion:
        frequences = pannes_par_type(connexion)
        effectifs = dict(connexion.execute("SELECT modele, count(*) FROM machines GROUP BY modele").fetchall())
    reglages = {
        "graine": GRAINE,
        "colonnes": list(indices.columns),
        "seuils": seuils,
        # Apprentissage seulement, sans les lignes suivies d'une panne.
        "pannes_par_type": frequences,
        "machines_par_type": effectifs,
        "reperes": calculer_reperes(indices, app & (table.panne_24h == 0)),
    }
    (DOSSIER / "reglages.json").write_text(json.dumps(reglages, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Seuils :", {c: round(s, 3) for c, s in seuils.items()})
    print(mesures.round(4).to_string(index=False))
