"""Vérifie que les cibles d'une période ne débordent pas sur la suivante."""

import duckdb
import pytest

from src.models.decoupage import PERIODE


@pytest.mark.parametrize("date_heure, attendu", [
    ("2015-08-30 21:00:00", "entrainement"),  # regarde jusqu'au 31 août à 21 h
    ("2015-08-31 00:00:00", "ecart"),         # regarde jusqu'au 1er septembre à 0 h
    ("2015-08-31 21:00:00", "ecart"),
    ("2015-09-01 00:00:00", "validation"),
    ("2015-10-30 21:00:00", "validation"),
    ("2015-10-31 00:00:00", "ecart"),
    ("2015-11-01 00:00:00", "test"),
])
def test_periode(date_heure, attendu):
    requete = f"SELECT {PERIODE} FROM (SELECT ?::TIMESTAMP AS date_heure)"
    with duckdb.connect() as connexion:
        assert connexion.execute(requete, [date_heure]).fetchone()[0] == attendu
