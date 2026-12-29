"""Ce que l'image Docker contient, vérifié sans Docker."""

import subprocess
import sys
from pathlib import Path

import duckdb

from src.api.preparer_demo import assembler, extraire

RACINE = Path(__file__).resolve().parents[1]


def lire_versions(fichier):
    lignes = (RACINE / fichier).read_text(encoding="utf-8").splitlines()
    return dict(ligne.split("==") for ligne in lignes if "==" in ligne)


def test_memes_versions_que_sur_le_pc():
    pc, image = lire_versions("requirements.txt"), lire_versions("requirements-docker.txt")
    image["xgboost"] = image.pop("xgboost-cpu")
    assert {nom: pc.get(nom) for nom in image} == image


def test_l_api_n_a_pas_besoin_des_outils_d_entrainement():
    code = "import sys, src.api.main; print([m for m in ('torch', 'mlflow') if m in sys.modules])"
    sortie = subprocess.run([sys.executable, "-c", code], cwd=RACINE, capture_output=True, text=True, check=True)
    assert sortie.stdout.strip() == "[]"


def test_tout_est_exclu_de_l_image_sauf_la_liste():
    lignes = [l for l in (RACINE / ".dockerignore").read_text(encoding="utf-8").splitlines() if l and l[0] != "#"]
    assert lignes[0] == "*" and all(l.startswith("!") for l in lignes[1:])
    assert not [l for l in lignes if ".env" in l or "data/" in l]


def test_l_extrait_ne_contient_pas_les_pannes(tmp_path):
    source, cible = tmp_path / "source.duckdb", tmp_path / "demo.duckdb"
    capteurs = ", ".join(f"1.0 AS {c}_moy_24h" for c in ("volt", "rotate", "pressure", "vibration"))
    pannes = ", ".join(f"1 AS {c}" for c in ["panne_24h"] + [f"panne_comp{i}_24h" for i in range(1, 5)])
    with duckdb.connect(str(source)) as connexion:
        connexion.execute(f"""
            CREATE TABLE heures AS SELECT unnest(generate_series(
                TIMESTAMP '2015-10-01', TIMESTAMP '2016-01-01', INTERVAL 3 HOUR)) AS date_heure;
            CREATE TABLE entrainement AS SELECT 1 AS machine_id, date_heure, {pannes} FROM heures;
            CREATE TABLE variables AS SELECT 1 AS machine_id, date_heure, {capteurs} FROM heures;
            CREATE TABLE errors AS SELECT 1 AS machine_id, date_heure, 'error1' AS erreur FROM heures""")
    assert extraire(source, cible)["entrainement"] == 61
    with duckdb.connect(str(cible), read_only=True) as connexion:
        assert connexion.execute("SELECT count(panne_24h), count(panne_comp4_24h) FROM entrainement").fetchone() == (0, 0)
        # Sept jours de courbe avant le premier matin, et rien après le dernier.
        assert connexion.execute("SELECT min(date_heure)::VARCHAR, max(date_heure)::VARCHAR FROM variables").fetchone() == (
            "2015-10-25 06:00:00", "2015-12-31 06:00:00")


def test_le_paquet_en_ligne_ne_contient_ni_cle_ni_base_complete(tmp_path):
    projet, paquet = tmp_path / "projet", tmp_path / "paquet"
    for nom in (".env", "data/maintenance.duckdb", "data/PdM_errors.csv", "app/en_ligne.py", "src/api/main.py",
                "demo/demo.duckdb", "requirements-docker.txt", "mlflow.db"):
        (projet / nom).parent.mkdir(parents=True, exist_ok=True)
        (projet / nom).write_text("x")
    assembler(paquet, projet)
    assert sorted(f.relative_to(paquet).as_posix() for f in paquet.rglob("*") if f.is_file()) == [
        "app/en_ligne.py", "demo/demo.duckdb", "requirements.txt", "src/api/main.py"]
