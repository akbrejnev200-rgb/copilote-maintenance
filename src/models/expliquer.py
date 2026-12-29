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
# Les données ne disent pas ce que sont les pièces : ces noms sont inventés, comme dans les fiches.
NOMS_PIECES = {"comp1": "bloc d'alimentation", "comp2": "courroie d'entraînement",
               "comp3": "régulateur de pression", "comp4": "roulement"}
# Sous 10 % de tout ce qui fait monter le risque, une cause est annoncée comme secondaire.
PART_SECONDAIRE = 0.10


def famille(colonne):
    """Regroupe les colonnes qui parlent de la même chose : tension sur 3 h et sur 24 h = tension."""
    return "modele" if colonne.startswith("modele_") else colonne.split("_")[0]


def arrondir(valeur, bas, haut):
    """Les trois nombres sans décimale, sauf si l'arrondi cachait que la valeur sort de la normale."""
    nombres = (valeur, bas, haut)
    entiers = [round(n) for n in nombres]
    hors_normale = not bas <= valeur <= haut
    if hors_normale and entiers[1] <= entiers[0] <= entiers[2]:
        return [f"{n:.1f}".replace(".", ",") for n in nombres]
    return [str(n) for n in entiers]


def rediger(colonne, ligne, reperes, machine_id):
    """Une cause dans les mots de l'atelier : un titre court, puis la mesure et la normale."""
    valeur, repere = ligne[colonne], reperes[colonne]
    if colonne.startswith("modele_"):
        nom = next(c for c in ligne.index if c.startswith("modele_") and ligne[c] == 1)
        # Type 1 et non « model1 » : le mot modèle se confondrait avec le modèle XGBoost.
        return "Type de machine", f"la machine {machine_id} est de type {nom.removeprefix('modele_model')}"
    if colonne == "age_machine_annees":
        return "Âge de la machine", f"{valeur:.0f} ans (la moitié des machines ont {repere['median']:.0f} ans ou moins)"
    if colonne.startswith("error"):
        habitude = f"{repere['median']:.0f} fois" if repere["median"] else "jamais"
        return (f"Code d'erreur {famille(colonne).removeprefix('error')}",
                f"signalé {valeur:.0f} fois dans les dernières 24 h (d'habitude : {habitude})")
    capteur, heures = CAPTEURS[famille(colonne)], colonne.split("_")[-1].removesuffix("h")
    etat = ("trop élevée" if valeur > repere["haut"] else "trop basse" if valeur < repere["bas"] else "normale")
    mesure, bas, haut = arrondir(valeur, repere["bas"], repere["haut"])
    return f"{capteur} {etat}", f"{mesure} en moyenne sur {heures} h, la normale va de {bas} à {haut}"


def trois_causes(contributions, ligne, reperes, machine_id):
    """Les familles d'indices qui font le plus monter le risque, trois au maximum."""
    # Les contributions SHAP s'additionnent : on peut donc les regrouper par famille.
    familles = contributions.groupby(famille).sum()
    # Une erreur absente peut peser un tout petit peu : la citer comme cause n'aiderait personne.
    absentes = [f for f in familles.index if f.startswith("error") and ligne[f"{f}_24h"] == 0]
    hausses = familles.drop(absentes)
    hausses = hausses[hausses > 0].sort_values(ascending=False)
    causes = []
    for nom, poids in hausses.head(3).items():
        colonnes = contributions[[c for c in contributions.index if famille(c) == nom]]
        part, colonne = poids / hausses.sum(), colonnes.idxmax()
        titre, detail = rediger(colonne, ligne, reperes, machine_id)
        cause = {"indice": nom, "part": float(part), "secondaire": bool(part < PART_SECONDAIRE),
                 "titre": titre, "detail": detail, "mesure": None}
        if nom in CAPTEURS:
            # Les nombres de la phrase, pour dessiner la mesure à côté de la normale.
            cause["mesure"] = {"valeur": float(ligne[colonne]), "bas": reperes[colonne]["bas"],
                               "haut": reperes[colonne]["haut"]}
        causes.append(cause)
    return causes


def calculer_risques(table, modeles, reglages):
    """Les indices et, pour chaque ligne, une probabilité de panne par pièce."""
    # Une journée peut ne pas contenir tous les types de machine : on remet les colonnes de l'apprentissage.
    indices = preparer_indices(table).reindex(columns=reglages["colonnes"], fill_value=0.0)
    return indices, predire_arbres(modeles, indices)


def expliquer(table, modeles, reglages):
    """Une explication par pièce en alerte, la probabilité la plus haute d'abord."""
    indices, probas = calculer_risques(table, modeles, reglages)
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
            machine_id = int(table.machine_id[position])
            alertes.append({
                "machine_id": machine_id, "date_heure": table.date_heure[position],
                "piece": piece, "nom": NOMS_PIECES[piece], "probabilite": float(proba), "seuil": seuil,
                "causes": trois_causes(valeurs.loc[position], lignes.loc[position], reglages["reperes"], machine_id),
            })
    return sorted(alertes, key=lambda a: -a["probabilite"])


def afficher(alerte):
    print(f"\nMachine {alerte['machine_id']} : risque de panne dans les 24 h")
    print(f"Pièce qui risque de tomber en panne : {alerte['nom']} ({alerte['piece']})")
    print("Pourquoi cette alerte :")
    for rang, cause in enumerate(alerte["causes"], 1):
        print(f"  {rang}. {cause['titre']} : {cause['detail']}{' [indice secondaire]' if cause['secondaire'] else ''}")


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
