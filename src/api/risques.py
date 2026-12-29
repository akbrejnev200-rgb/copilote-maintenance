"""Les 100 machines d'un matin, classées par risque, avec les causes de chaque alerte."""

import os
from datetime import date, datetime, timedelta
from functools import lru_cache

import duckdb

from src.features.importer import BASE
from src.models.commun import PIECES, lire
from src.models.expliquer import CAPTEURS, calculer_risques, expliquer

# En ligne, l'application lit un petit extrait de la base (src/api/preparer_demo.py).
BASE = os.environ.get("BASE_DONNEES") or BASE
HEURE = "06:00"
# Seulement la période de test : le modèle n'a jamais vu ces matins, ni pour apprendre ni pour ses seuils.
PREMIER_JOUR, DERNIER_JOUR = date(2015, 11, 1), date(2015, 12, 31)

# La fiche écrite pour chaque pièce, et celle qui donne l'ordre quand plusieurs pièces sont en alerte.
FICHES = {"comp1": "P01", "comp2": "P02", "comp3": "P03", "comp4": "P04"}
FICHE_PLUSIEURS = "P07"
JOURS_COURBE = 7

lire_modeles = lru_cache(maxsize=1)(lire)


def classer(table, probas, alertes):
    """Les machines en alerte d'abord, puis par risque décroissant."""
    par_machine = {}
    for alerte in alertes:
        par_machine.setdefault(alerte["machine_id"], []).append(
            {cle: alerte[cle] for cle in ("piece", "nom", "probabilite", "seuil", "causes")})
    machines = []
    for machine_id, ligne in zip(table.machine_id, probas):
        alertes_machine = par_machine.get(int(machine_id), [])
        fiches = [FICHES[a["piece"]] for a in alertes_machine]
        machines.append({
            "machine_id": int(machine_id),
            "en_alerte": int(machine_id) in par_machine,
            # Le risque de la machine est celui de sa pièce la plus menacée.
            "risque": float(ligne.max()),
            "piece": PIECES[ligne.argmax()].split("_")[1],
            "alertes": alertes_machine,
            "fiches": [FICHE_PLUSIEURS, *fiches] if len(fiches) > 1 else fiches,
        })
    # Chaque pièce a son propre seuil : une alerte peut avoir un risque plus bas qu'une machine sans alerte.
    return sorted(machines, key=lambda m: (not m["en_alerte"], -m["risque"], m["machine_id"]))


@lru_cache(maxsize=62)
def machines_du(jour):
    """Le classement d'un matin à 6 h. Gardé en mémoire : les données de 2015 ne changent pas."""
    # Ces colonnes contiennent le futur (panne_24h...) : preparer_indices les retire avant le calcul.
    with duckdb.connect(str(BASE), read_only=True) as connexion:
        table = connexion.execute("SELECT *, '' AS periode FROM entrainement WHERE date_heure = ?::TIMESTAMP",
                                  [f"{jour} {HEURE}"]).df()
    modeles, reglages = lire_modeles()
    return classer(table, calculer_risques(table, modeles, reglages)[1], expliquer(table, modeles, reglages))


def hors_normale_depuis(points, bas, haut):
    """L'heure où la mesure est sortie de la normale sans y revenir. None si elle est normale."""
    debut = None
    for point in reversed(points):
        if bas <= point["valeur"] <= haut:
            break
        debut = point["date_heure"]
    return debut


@lru_cache(maxsize=256)
def historique(machine_id, jour):
    """Les 4 mesures des 7 derniers jours et les codes d'erreur des dernières 24 h, jamais après 6 h."""
    fin = datetime.fromisoformat(f"{jour} {HEURE}")
    # La moyenne sur 24 h : c'est elle que l'alerte compare à la normale.
    colonnes = {capteur: f"{capteur}_moy_24h" for capteur in CAPTEURS}
    with duckdb.connect(str(BASE), read_only=True) as connexion:
        lignes = connexion.execute(
            f"SELECT date_heure, {', '.join(colonnes.values())} FROM variables "
            "WHERE machine_id = ? AND date_heure BETWEEN ? AND ? ORDER BY date_heure",
            [machine_id, fin - timedelta(days=JOURS_COURBE), fin]).fetchall()
        erreurs = connexion.execute(
            "SELECT date_heure, erreur FROM errors WHERE machine_id = ? AND date_heure > ? AND date_heure <= ? "
            "ORDER BY date_heure", [machine_id, fin - timedelta(hours=24), fin]).fetchall()
    reperes, mesures = lire_modeles()[1]["reperes"], []
    for rang, (capteur, colonne) in enumerate(colonnes.items(), 1):
        points = [{"date_heure": ligne[0], "valeur": ligne[rang]} for ligne in lignes]
        bas, haut = reperes[colonne]["bas"], reperes[colonne]["haut"]
        mesures.append({"capteur": capteur, "nom": CAPTEURS[capteur], "bas": bas, "haut": haut, "points": points,
                        "hors_normale_depuis": hors_normale_depuis(points, bas, haut)})
    return {"mesures": mesures, "erreurs": [{"date_heure": quand, "erreur": code} for quand, code in erreurs]}
