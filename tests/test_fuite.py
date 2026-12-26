"""Vérifie qu'aucune information venue du futur n'entre dans les variables."""

from src.features.construire import construire


def test_age_ignore_le_remplacement_futur(base_vide):
    # Préparer : prédiction le 9 mars, pièce remplacée le 4 mars puis le 10 mars
    base_vide.execute("INSERT INTO telemetry VALUES ('2015-03-09 06:00:00', 1, 170, 450, 100, 40)")
    base_vide.execute("INSERT INTO maint VALUES ('2015-03-04 06:00:00', 1, 'comp1')")
    base_vide.execute("INSERT INTO maint VALUES ('2015-03-10 06:00:00', 1, 'comp1')")

    # Lancer
    construire(base_vide)

    # Vérifier : 5 jours depuis le 4 mars, le remplacement du 10 mars est ignoré
    age = base_vide.execute("SELECT age_comp1_jours FROM variables").fetchone()[0]
    assert age == 5
