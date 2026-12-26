"""Vérifie qu'aucun remplacement futur n'entre dans l'âge d'une pièce."""

from src.features.construire import construire


def test_age_ignore_le_remplacement_futur(base_vide):
    # Préparer
    base_vide.execute("INSERT INTO telemetry VALUES ('2015-03-09 06:00:00', 1, 170, 450, 100, 40)")
    base_vide.execute("INSERT INTO maint VALUES ('2015-03-04 06:00:00', 1, 'comp1')")
    base_vide.execute("INSERT INTO maint VALUES ('2015-03-10 06:00:00', 1, 'comp1')")

    # Lancer
    construire(base_vide)

    # Vérifier
    resultat = base_vide.execute("SELECT age_comp1_jours FROM variables").fetchone()[0]
    assert resultat == 5
