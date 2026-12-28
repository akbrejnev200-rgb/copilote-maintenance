"""Explique les alertes : les trois causes qui pèsent le plus dans le calcul, en français.

SHAP dit quels indices le modèle a utilisés, pas la cause physique de la panne.

Usage, depuis la racine du projet : python -m src.models.expliquer --date "2015-11-15 06:00"
"""

import argparse

import duckdb
import pandas as pd
import shap

from src.features.importer import BASE
from src.models.enregistrer import lire
from src.models.entrainer import PIECES, predire_arbres, preparer_indices

CAPTEURS = {"volt": "Tension", "rotate": "Vitesse de rotation", "pressure": "Pression", "vibration": "Vibration"}
# Sous 10 % de tout ce qui fait monter le risque, une cause est annoncée comme secondaire.
PART_SECONDAIRE = 0.10


def famille(colonne):
    """Regroupe les colonnes qui parlent de la même chose : tension sur 3 h et sur 24 h = tension."""
    return "modele" if colonne.startswith("modele_") else colonne.split("_")[0]


def nombre(valeur):
    return f"{valeur:.1f}".replace(".", ",")


def rediger_type(nom, contexte):
    """Compare les pannes de ce type de machine à la moyenne du parc, de janvier à août."""
    piece, frequences = contexte["piece"], contexte["frequences"]
    ici, parc = frequences[nom], frequences["tous"]
    autres = contexte["effectifs"][nom] - 1
    rapport = ici / parc if parc else 1.0
    if rapport >= 1.5:
        constat = f"ont eu environ {rapport:.0f} fois plus de pannes de {piece} que la moyenne du parc"
    elif rapport > 1.1:
        constat = f"ont eu un peu plus de pannes de {piece} que la moyenne du parc"
    elif rapport >= 0.9:
        constat = f"ont eu à peu près autant de pannes de {piece} que la moyenne du parc"
    else:
        constat = f"ont eu moins de pannes de {piece} que la moyenne du parc"
    # Type 1 et non « model1 » : le mot modèle se confondrait avec le modèle XGBoost.
    return (f"Type de machine : la machine {contexte['machine_id']} est de type {nom.removeprefix('model')}, "
            f"comme {autres} autres machines du parc. De janvier à août, les machines de ce type {constat} "
            f"({nombre(ici)} par machine, contre {nombre(parc)})")


def rediger(colonne, ligne, reperes, contexte):
    """Une cause en une phrase : la valeur mesurée, puis le repère normal."""
    valeur, repere = ligne[colonne], reperes[colonne]
    if colonne.startswith("modele_"):
        nom = next(c for c in ligne.index if c.startswith("modele_") and ligne[c] == 1)
        return rediger_type(nom.removeprefix("modele_"), contexte)
    if colonne == "age_machine_annees":
        return f"Âge de la machine : {valeur:.0f} ans (la moitié des machines ont {repere['median']:.0f} ans ou moins)"
    if colonne.startswith("error"):
        return f"Erreur {famille(colonne)} : signalée {valeur:.0f} fois dans les dernières 24 h (d'habitude : {repere['median']:.0f})"
    capteur, heures = CAPTEURS[famille(colonne)], colonne.split("_")[-1].removesuffix("h")
    position = ("au-dessus de" if valeur > repere["haut"] else
                "en dessous de" if valeur < repere["bas"] else "dans")
    return (f"{capteur} : {nombre(valeur)} en moyenne sur {heures} h, {position} la plage habituelle "
            f"({nombre(repere['bas'])} à {nombre(repere['haut'])})")


def trois_causes(contributions, ligne, reperes, contexte):
    """Les familles d'indices qui font le plus monter le risque, trois au maximum.

    Le contexte (machine, pièce, pannes et nombre de machines par type) sert à la phrase sur le type.
    """
    # Les contributions SHAP s'additionnent : on peut donc les regrouper par famille.
    familles = contributions.groupby(famille).sum()
    # Une erreur absente peut peser un tout petit peu : la citer comme cause n'aiderait personne.
    absentes = [f for f in familles.index if f.startswith("error") and ligne[f"{f}_24h"] == 0]
    hausses = familles.drop(absentes)
    hausses = hausses[hausses > 0].sort_values(ascending=False)
    causes = []
    for nom, poids in hausses.head(3).items():
        colonnes = contributions[[c for c in contributions.index if famille(c) == nom]]
        part = poids / hausses.sum()
        causes.append({"indice": nom, "part": float(part), "secondaire": bool(part < PART_SECONDAIRE),
                       "phrase": rediger(colonnes.idxmax(), ligne, reperes, contexte)})
    return causes


def expliquer(table, modeles, reglages):
    """Une explication par pièce en alerte, la probabilité la plus haute d'abord."""
    # Une journée peut ne pas contenir tous les types de machine : on remet les colonnes de l'apprentissage.
    indices = preparer_indices(table).reindex(columns=reglages["colonnes"], fill_value=0.0)
    probas = predire_arbres(modeles, indices)
    alertes = []
    for i, cible in enumerate(PIECES):
        piece, seuil = cible.split("_")[1], reglages["seuils"][cible]
        en_alerte = probas[:, i] >= seuil
        if not en_alerte.any():
            continue
        lignes = indices[en_alerte]
        valeurs = pd.DataFrame(shap.TreeExplainer(modeles[i]).shap_values(lignes),
                               index=lignes.index, columns=lignes.columns)
        for position, proba in zip(lignes.index, probas[en_alerte, i]):
            contexte = {"machine_id": int(table.machine_id[position]), "piece": piece,
                        "frequences": reglages["pannes_par_type"][piece],
                        "effectifs": reglages["machines_par_type"]}
            alertes.append({
                "machine_id": contexte["machine_id"], "date_heure": table.date_heure[position],
                "piece": piece, "probabilite": float(proba), "seuil": seuil,
                "causes": trois_causes(valeurs.loc[position], lignes.loc[position], reglages["reperes"], contexte),
            })
    return sorted(alertes, key=lambda a: -a["probabilite"])


def afficher(alerte):
    print(f"\nMachine {alerte['machine_id']} : risque de panne dans les 24 h")
    print(f"Pièce qui risque de tomber en panne : {alerte['piece']}")
    print("Pourquoi cette alerte :")
    for rang, cause in enumerate(alerte["causes"], 1):
        print(f"  {rang}. {cause['phrase']}{' [indice secondaire]' if cause['secondaire'] else ''}")


if __name__ == "__main__":
    options = argparse.ArgumentParser()
    options.add_argument("--date", default="2015-11-15 06:00", help="une heure multiple de 3, en 2015")
    date = options.parse_args().date
    with duckdb.connect(str(BASE), read_only=True) as connexion:
        table = connexion.execute(
            "SELECT *, '' AS periode FROM entrainement WHERE date_heure = ?::TIMESTAMP", [date]).df()
    if table.empty:
        raise SystemExit(f"Aucune ligne au {date} : choisis une heure multiple de 3, du 2 janvier au 31 décembre 2015.")
    alertes = expliquer(table, *lire())
    print(f"{date} : {len(alertes)} pièce(s) en alerte, sur {len(table)} machines (données simulées)")
    for alerte in alertes:
        afficher(alerte)
    print("\nCes causes sont les indices utilisés par le modèle, pas un diagnostic de la panne.")
