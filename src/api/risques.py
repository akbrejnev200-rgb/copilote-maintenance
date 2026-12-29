"""Les 100 machines d'un matin, classées par risque, avec les causes de chaque alerte."""

from datetime import date
from functools import lru_cache

import duckdb

from src.features.importer import BASE
from src.models.enregistrer import lire
from src.models.entrainer import PIECES
from src.models.expliquer import calculer_risques, expliquer

HEURE = "06:00"
# Seulement la période de test : le modèle n'a jamais vu ces matins, ni pour apprendre ni pour ses seuils.
PREMIER_JOUR, DERNIER_JOUR = date(2015, 11, 1), date(2015, 12, 31)

lire_modeles = lru_cache(maxsize=1)(lire)


def classer(table, probas, alertes):
    """Les machines en alerte d'abord, puis par risque décroissant."""
    par_machine = {}
    for alerte in alertes:
        par_machine.setdefault(alerte["machine_id"], []).append(
            {cle: alerte[cle] for cle in ("piece", "nom", "probabilite", "seuil", "causes")})
    machines = []
    for machine_id, ligne in zip(table.machine_id, probas):
        machines.append({
            "machine_id": int(machine_id),
            "en_alerte": int(machine_id) in par_machine,
            # Le risque de la machine est celui de sa pièce la plus menacée.
            "risque": float(ligne.max()),
            "piece": PIECES[ligne.argmax()].split("_")[1],
            "alertes": par_machine.get(int(machine_id), []),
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
