"""La recherche de fiches, avec un faux modèle : aucun téléchargement pendant les tests."""

import numpy as np
import pytest

from src.agent.recherche import FICHES, Recherche, decouper, lire_fiches, numeros_cites

MOTS = ["tension", "rotation", "pression", "vibration"]


def compter_mots(textes):
    return np.array([[t.lower().count(mot) for mot in MOTS] for t in textes], dtype="float32")


def test_chaque_fiche_est_marquee_fictive():
    fiches = lire_fiches(FICHES)
    assert len(fiches) == 11
    assert all("**Fiche fictive**" in fiche["texte"] for fiche in fiches.values())


def test_les_fiches_parlent_le_langage_du_controleur():
    import re
    assert not [n for n, fiche in lire_fiches(FICHES).items() if re.search(r"comp\d|error\d", fiche["texte"])]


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


@pytest.mark.parametrize("question, attendu", [
    ("quand utiliser la fiche PO3", ["P03"]),
    ("Que dit la P03 ?", ["P03"]),
    ("que dit p3", ["P03"]),
    ("la fiche 3", ["P03"]),
    ("la fiche n° 3", ["P03"]),
    ("la fiche P1O", ["P10"]),
    ("les fiches 1 et 2", ["P01", "P02"]),
    ("la fiche P25", ["P25"]),
    ("La machine 3 tourne à 356 depuis 24 h, comp3 en alerte, quelle fiche ?", []),
    ("Quelle fiche pour 2 pièces en alerte ?", []),
])
def test_les_numeros_de_fiche_sont_reconnus(question, attendu):
    assert numeros_cites(question) == attendu


def test_une_fiche_nommee_est_lue_directement(tmp_path):
    recherche = Recherche(compter_mots, index=tmp_path)
    assert [f["numero"] for f in recherche.chercher("quand utiliser la fiche PO3")] == ["P03"]
    # Même avec un mot connu, une fiche qui n'existe pas ne doit pas être remplacée par une autre.
    assert recherche.chercher("vibration, fiche P25") == []


def test_l_index_est_relu_sans_recalcul(tmp_path):
    Recherche(compter_mots, index=tmp_path)
    appels = []
    Recherche(lambda textes: appels.append(textes) or compter_mots(textes), index=tmp_path)
    assert appels == []
