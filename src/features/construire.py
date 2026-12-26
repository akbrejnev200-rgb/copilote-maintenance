"""Construit les tables variables, cible et entrainement à partir des 5 tables importées.

Usage, depuis la racine du projet : python -m src.features.construire
"""

import duckdb

from src.features.importer import BASE, RACINE

REQUETES = ["02_variables.sql", "03_cible.sql", "04_entrainement.sql"]


def construire(connexion):
    """Exécute les 3 fichiers SQL, dans l'ordre, sur une base déjà importée."""
    for nom in REQUETES:
        connexion.execute((RACINE / "sql" / nom).read_text(encoding="utf-8"))


if __name__ == "__main__":
    if not BASE.exists():
        raise SystemExit("Base absente. Lance d'abord : python -m src.features.importer")
    with duckdb.connect(str(BASE)) as connexion:
        construire(connexion)
        lignes, pannes = connexion.execute("SELECT count(*), sum(panne_24h) FROM entrainement").fetchone()
    print(f"entrainement : {lignes} lignes, dont {pannes} suivies d'une panne dans les 24 heures")
