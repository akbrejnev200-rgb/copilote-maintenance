"""Importe les 5 fichiers CSV de data/ dans la base DuckDB data/maintenance.duckdb.

Usage, depuis la racine du projet : python -m src.features.importer
"""

from pathlib import Path

import duckdb

RACINE = Path(__file__).resolve().parents[2]
DOSSIER = RACINE / "data"
BASE = DOSSIER / "maintenance.duckdb"
REQUETE = RACINE / "sql" / "01_import.sql"
TABLES = ["telemetry", "errors", "maint", "failures", "machines"]


def importer(dossier=DOSSIER, base=BASE):
    """Crée les 5 tables et renvoie le nombre de lignes de chacune."""
    dossier = Path(dossier)
    manquants = [f"PdM_{t}.csv" for t in TABLES if not (dossier / f"PdM_{t}.csv").exists()]
    if manquants:
        raise FileNotFoundError(f"Absents de {dossier} : {', '.join(manquants)}. Voir data/README.md.")

    with duckdb.connect(str(base)) as connexion:
        connexion.execute("SET VARIABLE dossier = ?", [dossier.as_posix()])
        connexion.execute(REQUETE.read_text(encoding="utf-8"))
        return {t: connexion.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in TABLES}


if __name__ == "__main__":
    for table, lignes in importer().items():
        print(f"{table:<10} {lignes:>8} lignes")
