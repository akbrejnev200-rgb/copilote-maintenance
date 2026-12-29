"""L'agent et l'appel au modèle, sans clé ni Internet : la recherche et le modèle sont remplacés par des faux."""

import json

import httpx
import pytest

from src.agent.agent import REFUS, construire
from src.agent.modele import ErreurModele, demander

P03 = {"numero": "P03", "titre": "comp3, pression trop haute", "texte": "texte de la fiche"}


class FausseRecherche:
    def __init__(self, fiches):
        self.fiches = fiches

    def chercher(self, question):
        return self.fiches


def lancer(fiches, brouillon):
    return construire(FausseRecherche(fiches), lambda messages: brouillon).invoke({"question": "?"})


def test_la_reponse_cite_sa_fiche():
    etat = lancer([P03], '```json\n{"fiches": ["P03"], "reponse": "Arrêter la machine."}\n```')
    assert etat["citees"] == ["P03"]
    assert "P03 (comp3, pression trop haute)" in etat["reponse"]


def test_sans_fiche_le_modele_n_est_pas_appele():
    def interdit(messages):
        raise AssertionError("le modèle ne doit pas être appelé")
    assert construire(FausseRecherche([]), interdit).invoke({"question": "?"})["reponse"] == REFUS


@pytest.mark.parametrize("brouillon", [
    '{"fiches": [], "reponse": ""}',
    '{"fiches": [], "reponse": "Refroidir le moteur."}',
    '{"fiches": ["P99"], "reponse": "Fiche inventée."}',
    '{"fiches": ["P03"], "reponse": ""}',
    '{"fiches": [["P03"]], "reponse": "Mauvais format."}',
    "Voici ma réponse sans JSON.",
])
def test_refus_si_la_citation_ne_tient_pas(brouillon):
    assert lancer([P03], brouillon)["reponse"] == REFUS


@pytest.mark.parametrize("question, precisee", [("quand utiliser la fiche PO3", True), ("La pression est trop haute", False)])
def test_la_precision_est_reservee_aux_fiches_nommees(question, precisee):
    recus = []
    construire(FausseRecherche([P03]), lambda messages: recus.append(messages) or "").invoke({"question": question})
    assert ("PRÉCISION" in recus[0][1]["content"]) == precisee


@pytest.fixture
def cle(monkeypatch):
    monkeypatch.setattr("src.agent.modele.load_dotenv", lambda chemin: None)
    monkeypatch.setenv("OPENROUTER_API_KEY", "cle-de-test")


def test_la_meme_demande_part_une_seule_fois(cle, tmp_path):
    envois = []

    def envoyer(adresse, **options):
        envois.append(options)
        return httpx.Response(200, text=json.dumps({"choices": [{"message": {"content": "bonjour"}}]}))
    for _ in range(2):
        assert demander([], "x:free", tmp_path, envoyer) == "bonjour"
    assert len(envois) == 1


def test_un_modele_payant_est_refuse(cle, tmp_path):
    with pytest.raises(ErreurModele, match="gratuits"):
        demander([], "x", tmp_path)


def test_la_limite_atteinte_est_expliquee_et_pas_gardee(cle, tmp_path):
    with pytest.raises(ErreurModele, match="limite"):
        demander([], "x:free", tmp_path, lambda adresse, **options: httpx.Response(429))
    assert not list(tmp_path.iterdir())
