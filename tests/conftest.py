"""Outils partagés par les tests."""

import duckdb
import pytest

from src.features.importer import importer

ENTETES = {
    "telemetry": "datetime,machineID,volt,rotate,pressure,vibration\n",
    "errors": "datetime,machineID,errorID\n",
    "maint": "datetime,machineID,comp\n",
    "failures": "datetime,machineID,failure\n",
    "machines": "machineID,model,age\n",
}


@pytest.fixture
def base_vide(tmp_path):
    """Une base jetable avec les 5 tables vides, à remplir dans chaque test."""
    for table, entete in ENTETES.items():
        (tmp_path / f"PdM_{table}.csv").write_text(entete, encoding="utf-8")
    fichier = tmp_path / "test.duckdb"
    importer(tmp_path, fichier)
    with duckdb.connect(str(fichier)) as connexion:
        yield connexion
