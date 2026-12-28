"""Découpe la table d'entraînement par date et mesure la règle simple sur chaque période.

Usage, depuis la racine du projet : python -m src.models.decoupage
"""

import duckdb

from src.features.importer import BASE

# Le modèle apprend sur le passé et il est jugé sur la suite, comme en production.
DEBUT_VALIDATION = "2015-09-01"
DEBUT_TEST = "2015-11-01"

# La cible regarde 24 h plus loin : les dernières 24 h avant chaque coupure sont écartées,
# sinon la fin d'une période connaîtrait déjà des pannes de la suivante.
PERIODE = f"""
CASE WHEN date_heure <  TIMESTAMP '{DEBUT_VALIDATION}' - INTERVAL 24 HOUR THEN 'entrainement'
     WHEN date_heure <  TIMESTAMP '{DEBUT_VALIDATION}'                    THEN 'ecart'
     WHEN date_heure <  TIMESTAMP '{DEBUT_TEST}' - INTERVAL 24 HOUR       THEN 'validation'
     WHEN date_heure <  TIMESTAMP '{DEBUT_TEST}'                          THEN 'ecart'
     ELSE 'test' END
"""

# Règle à battre : alerter dès qu'une erreur a eu lieu dans les 24 dernières heures.
REGLE = "error1_24h + error2_24h + error3_24h + error4_24h + error5_24h > 0"


def lignes_par_periode(connexion):
    """Nombre de lignes par période, et de lignes suivies d'une panne, au total et par pièce."""
    return connexion.execute(f"""
        SELECT {PERIODE} AS periode, count(*) AS lignes, sum(panne_24h)::INTEGER AS avant_panne,
               sum(panne_comp1_24h)::INTEGER AS comp1, sum(panne_comp2_24h)::INTEGER AS comp2,
               sum(panne_comp3_24h)::INTEGER AS comp3, sum(panne_comp4_24h)::INTEGER AS comp4
        FROM entrainement GROUP BY periode ORDER BY min(date_heure)
    """).df()


def pannes_par_periode(connexion):
    """Vraies pannes de composants par période : une panne est précédée d'environ 8 lignes."""
    return connexion.execute(f"""
        SELECT CASE WHEN date_heure < TIMESTAMP '{DEBUT_VALIDATION}' THEN 'entrainement'
                    WHEN date_heure < TIMESTAMP '{DEBUT_TEST}' THEN 'validation'
                    ELSE 'test' END AS periode,
               count(*) AS pannes,
               count(*) FILTER (composant = 'comp1') AS comp1,
               count(*) FILTER (composant = 'comp2') AS comp2,
               count(*) FILTER (composant = 'comp3') AS comp3,
               count(*) FILTER (composant = 'comp4') AS comp4
        FROM failures GROUP BY periode ORDER BY min(date_heure)
    """).df()


def mesurer_regle(connexion):
    """Rappel et précision de la règle simple, par période."""
    return connexion.execute(f"""
        SELECT {PERIODE} AS periode,
               count(*) FILTER ({REGLE}) AS alertes,
               count(*) FILTER ({REGLE} AND panne_24h = 1) AS bonnes_alertes,
               round(100.0 * bonnes_alertes / sum(panne_24h), 1) AS rappel_pct,
               round(100.0 * bonnes_alertes / alertes, 1) AS precision_pct
        FROM entrainement GROUP BY periode HAVING periode <> 'ecart' ORDER BY min(date_heure)
    """).df()


if __name__ == "__main__":
    with duckdb.connect(str(BASE), read_only=True) as connexion:
        print("Pannes de composants\n", pannes_par_periode(connexion).to_string(index=False))
        print("\nLignes de la table\n", lignes_par_periode(connexion).to_string(index=False))
        print("\nRègle simple\n", mesurer_regle(connexion).to_string(index=False))
