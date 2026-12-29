"""La recherche de fiches, avec un faux modèle : aucun téléchargement pendant les tests."""

import numpy as np

from src.agent.recherche import FICHES, Recherche, decouper, lire_fiches

MOTS = ["tension", "rotation", "pression", "vibration"]


def compter_mots(textes):
    return np.array([[t.lower().count(mot) for mot in MOTS] for t in textes], dtype="float32")


def test_chaque_fiche_est_marquee_fictive():
    fiches = lire_fiches(FICHES)
    assert len(fiches) == 11
    assert all("**Fiche fictive**" in fiche["texte"] for fiche in fiches.values())


def test_les_fiches_citees_existent():
    import re
    fiches = lire_fiches(FICHES)
    for fiche in fiches.values():
        assert set(re.findall(r"\bP\d{2}\b", fiche["texte"])) <= set(fiches)


def test_chaque_passage_porte_le_titre():
    fiche = lire_fiches(FICHES)["P03"]
    assert all(passage.startswith(fiche["titre"]) for passage in decouper(fiche))


def test_la_bonne_fiche_sort_en_premier(tmp_path):
    recherche = Recherche(compter_mots, index=tmp_path)
    assert recherche.chercher("vibration")[0]["numero"] == "P04"


def test_rien_sous_le_seuil(tmp_path):
    recherche = Recherche(compter_mots, index=tmp_path)
    assert recherche.chercher("fuite d'huile") == []


def test_l_index_est_relu_sans_recalcul(tmp_path):
    Recherche(compter_mots, index=tmp_path)
    appels = []
    Recherche(lambda textes: appels.append(textes) or compter_mots(textes), index=tmp_path)
    assert appels == []
