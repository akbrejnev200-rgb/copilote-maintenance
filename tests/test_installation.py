"""Vérifie que l'environnement installé fonctionne."""

import duckdb


def test_duckdb_vers_pandas():
    tableau = duckdb.sql("SELECT 1 AS machine_id, 18 AS age").df()

    assert tableau.to_dict("records") == [{"machine_id": 1, "age": 18}]
