"""Prépare le dossier demo/, seule source de données de l'image Docker : un extrait de la base et quelques réponses.

L'extrait garde les matins de novembre et décembre 2015, sans les colonnes qui contiennent le futur.
Les réponses sont de vraies réponses de l'assistant, obtenues d'avance pour économiser le quota gratuit.

Usage, depuis la racine du projet : python -m src.api.preparer_demo
"""

import shutil
from datetime import date

import duckdb

from src.agent.agent import construire
from src.agent.modele import CACHE, ErreurModele, demander, fichier_cache
from src.agent.recherche import Recherche
from src.api.main import question_alerte
from src.api.risques import DERNIER_JOUR, HEURE, JOURS_COURBE, PREMIER_JOUR, machines_du
from src.features.importer import BASE, RACINE
from src.models.commun import GENERALE, PIECES
from src.models.expliquer import CAPTEURS

DOSSIER = RACINE / "demo"
# Le matin ouvert par défaut, et la question donnée en exemple à l'écran.
MATIN = date(2015, 11, 15)
QUESTIONS = ["la machine tourne trop lentement"]


def extraire(source=BASE, cible=DOSSIER / "demo.duckdb"):
    """Copie le strict nécessaire à l'écran, et renvoie le nombre de lignes par table."""
    cible.parent.mkdir(exist_ok=True)
    cible.unlink(missing_ok=True)
    debut, fin = f"TIMESTAMP '{PREMIER_JOUR} {HEURE}'", f"TIMESTAMP '{DERNIER_JOUR} {HEURE}'"
    # Les colonnes restent, car le calcul les attend, mais vides : l'application en ligne ignore les vraies pannes.
    futur = ", ".join(f"NULL::INTEGER AS {colonne}" for colonne in GENERALE + PIECES)
    moyennes = ", ".join(f"{capteur}_moy_24h" for capteur in CAPTEURS)
    with duckdb.connect(str(cible)) as connexion:
        connexion.execute(f"ATTACH '{str(source).replace(chr(39), chr(39) * 2)}' AS source (READ_ONLY)")
        connexion.execute(f"""
            CREATE TABLE entrainement AS SELECT * REPLACE ({futur}) FROM source.entrainement
            WHERE date_heure BETWEEN {debut} AND {fin} AND strftime(date_heure, '%H:%M') = '{HEURE}';
            CREATE TABLE variables AS SELECT machine_id, date_heure, {moyennes} FROM source.variables
            WHERE date_heure BETWEEN {debut} - INTERVAL {JOURS_COURBE} DAY AND {fin};
            CREATE TABLE errors AS SELECT machine_id, date_heure, erreur FROM source.errors
            WHERE date_heure BETWEEN {debut} - INTERVAL 1 DAY AND {fin};
            DETACH source""")
        return {t: connexion.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                for t in ("entrainement", "variables", "errors")}


def preparer_reponses(cache=DOSSIER / "cache_reponses"):
    """Pose d'avance les questions les plus probables et copie les réponses, une par fichier."""
    cache.mkdir(parents=True, exist_ok=True)

    def demander_et_copier(messages):
        texte = demander(messages)
        origine = fichier_cache(messages, CACHE)
        shutil.copy2(origine, cache / origine.name)
        return texte

    agent = construire(Recherche(), demander_et_copier)
    alertes = [m["alertes"] for m in machines_du(MATIN) if m["en_alerte"]]
    pretes, questions = 0, [question_alerte(a) for a in alertes] + QUESTIONS
    for question in questions:
        try:
            pretes += bool(agent.invoke({"question": question})["citees"])
        except ErreurModele as erreur:
            print(f"Sans réponse préparée : {question[:60]}... ({erreur})")
    return pretes, len(questions)


if __name__ == "__main__":
    for table, lignes in extraire().items():
        print(f"{table:<13} {lignes:>7} lignes")
    print(f"{(DOSSIER / 'demo.duckdb').stat().st_size / 2**20:.1f} Mo")
    print("Réponses préparées : {} sur {}".format(*preparer_reponses()))
