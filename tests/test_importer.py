"""Vérifie l'import avec de minuscules fichiers inventés, sans les vraies données."""

from datetime import datetime

import duckdb
import pytest

from src.features.importer import importer

FICHIERS = {
    "telemetry": "datetime,machineID,volt,rotate,pressure,vibration\n2015-01-01 06:00:00,1,170.5,420.1,100.2,40.3\n",
    "errors": "datetime,machineID,errorID\n2015-01-03 07:00:00,1,error1\n",
    "maint": "datetime,machineID,comp\n2014-06-01 06:00:00,1,comp2\n",
    "failures": "datetime,machineID,failure\n2015-01-05 06:00:00,1,comp4\n",
    "machines": "machineID,model,age\n1,model3,18\n",
}


@pytest.fixture
def dossier(tmp_path):
    for table, contenu in FICHIERS.items():
        (tmp_path / f"PdM_{table}.csv").write_text(contenu, encoding="utf-8")
    return tmp_path


def test_import_cree_les_5_tables(dossier):
    base = dossier / "test.duckdb"

    assert importer(dossier, base) == {table: 1 for table in FICHIERS}
    with duckdb.connect(str(base)) as connexion:
        panne = connexion.execute("SELECT * FROM failures").fetchone()
    assert panne == (datetime(2015, 1, 5, 6), 1, "comp4")


def test_fichier_absent_est_nomme(dossier):
    (dossier / "PdM_maint.csv").unlink()

    with pytest.raises(FileNotFoundError, match="PdM_maint.csv"):
        importer(dossier, dossier / "test.duckdb")


def test_date_illisible_arrete_l_import(dossier):
    (dossier / "PdM_errors.csv").write_text("datetime,machineID,errorID\nhier,1,error1\n", encoding="utf-8")

    with pytest.raises(duckdb.Error):
        importer(dossier, dossier / "test.duckdb")
