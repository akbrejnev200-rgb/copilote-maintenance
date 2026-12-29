"""L'API : le classement des machines, le détail d'une alerte et les réponses de l'agent.

Usage, depuis la racine du projet : python -m uvicorn src.api.main:app
Documentation : http://127.0.0.1:8000/docs
"""

import os
import re
from datetime import date, datetime
from typing import Annotated

import duckdb
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import AfterValidator, BaseModel, StringConstraints
from xgboost.core import XGBoostError

from src.agent.agent import repondre
from src.agent.modele import ErreurModele
from src.agent.recherche import lire_fiches, lire_parties
from src.api.limites import Limite
from src.api.risques import DERNIER_JOUR, PREMIER_JOUR, historique, machines_du

app = FastAPI(title="Copilote de maintenance prédictive",
              description="Données simulées (Microsoft Azure, 2015) et fiches de procédure fictives.")


class Mesure(BaseModel):
    valeur: float
    bas: float
    haut: float


class Cause(BaseModel):
    indice: str
    part: float
    secondaire: bool
    titre: str
    detail: str
    mesure: Mesure | None  # seulement pour un capteur


class Alerte(BaseModel):
    piece: str
    nom: str
    probabilite: float
    seuil: float
    causes: list[Cause]


class Machine(BaseModel):
    machine_id: int
    en_alerte: bool
    risque: float
    piece: str
    alertes: list[Alerte]
    fiches: list[str]  # à suivre pour cette alerte, dans l'ordre


class Point(BaseModel):
    date_heure: datetime
    valeur: float


class Courbe(BaseModel):
    capteur: str
    nom: str
    bas: float
    haut: float
    hors_normale_depuis: datetime | None
    points: list[Point]


class Erreur(BaseModel):
    date_heure: datetime
    erreur: str


class Historique(BaseModel):
    mesures: list[Courbe]
    erreurs: list[Erreur]


class Question(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


class Reponse(BaseModel):
    question: str
    reponse: str
    fiches: list[str]
    a_suivre: list[str]  # autres fiches auxquelles la réponse renvoie, comme la mise en sécurité


def verifier_jour(jour):
    if not PREMIER_JOUR <= jour <= DERNIER_JOUR:
        raise ValueError(f"choisir un jour entre le {PREMIER_JOUR} et le {DERNIER_JOUR}")
    return jour


Jour = Annotated[date, AfterValidator(verifier_jour)]


def classement(jour: Jour):
    try:
        return machines_du(jour)
    except (duckdb.Error, XGBoostError, FileNotFoundError):
        raise HTTPException(503, "Base ou modèle absent ou illisible : lancer src.features.construire, "
                                 "puis src.models.enregistrer.") from None


Classement = Annotated[list, Depends(classement)]


def trouver(machine_id, machines):
    for machine in machines:
        if machine["machine_id"] == machine_id:
            return machine
    raise HTTPException(404, f"La machine {machine_id} n'existe pas.")


# Sans limite sur le PC. En ligne, elle est fixée dans le Dockerfile.
LIMITE = Limite(int(os.environ.get("QUESTIONS_PAR_JOUR") or 0))


def limiter(x_visiteur: Annotated[str, Header()] = "inconnu"):
    """L'écran transmet l'adresse du visiteur : personne ne peut épuiser seul le quota des autres."""
    if not LIMITE.autoriser(x_visiteur):
        raise HTTPException(429, f"Limite de {LIMITE.maximum} questions par jour et par visiteur atteinte.")


Limiter = Depends(limiter)


def demander_agent(question):
    try:
        resultat = repondre(question)
    except ErreurModele as erreur:
        raise HTTPException(503, str(erreur)) from None
    nommees = sorted(set(re.findall(r"\bP\d{2}\b", resultat["reponse"])) & set(lire_fiches()))
    return {"question": question, **resultat, "a_suivre": [n for n in nommees if n not in resultat["fiches"]]}


def question_alerte(alertes):
    """Transforme l'alerte en question : l'agent reçoit les causes calculées, il ne les devine pas."""
    lignes = []
    for alerte in alertes:
        causes = " ; ".join(f"{c['titre']} : {c['detail']}" for c in alerte["causes"] if not c["secondaire"])
        lignes.append(f"Alerte sur cette pièce : {alerte['nom']}. {causes}.")
    if len(alertes) > 1:
        # Comme dans la fiche P07 : on ne peut plus comparer une vitesse une fois la machine arrêtée.
        lignes.append("Place toutes les comparaisons de mesures avant l'arrêt de la machine, "
                      "et n'écris qu'une fois les étapes communes aux deux fiches. N'oublie aucune consigne, "
                      "y compris faire vérifier le capteur si les mesures sont différentes.")
    return "\n".join([*lignes, "Pourquoi cette alerte, en une phrase simple, et que faut-il faire ?"])


@app.get("/sante")
def sante():
    return {"etat": "ok"}


@app.get("/machines")
def lister_machines(machines: Classement) -> list[Machine]:
    """Les machines à 6 h : celles en alerte d'abord, puis par risque décroissant."""
    return machines


@app.get("/machines/{machine_id}")
def lire_machine(machine_id: int, machines: Classement) -> Machine:
    return trouver(machine_id, machines)


@app.get("/machines/{machine_id}/historique")
def lire_historique(machine_id: int, jour: Jour, machines: Classement) -> Historique:
    """Les mesures des 7 derniers jours, avec leur zone normale, et les codes d'erreur des dernières 24 h."""
    trouver(machine_id, machines)
    return historique(machine_id, jour)


# « def » et non « async def » : l'agent peut être lent, et FastAPI le fait alors tourner à part
# sans bloquer les autres demandes.
@app.post("/machines/{machine_id}/explication", dependencies=[Limiter])
def expliquer_machine(machine_id: int, machines: Classement) -> Reponse:
    """L'agent explique l'alerte et cite sa fiche. Réservé aux machines en alerte."""
    alertes = trouver(machine_id, machines)["alertes"]
    if not alertes:
        raise HTTPException(409, f"La machine {machine_id} n'est pas en alerte : rien à expliquer.")
    return demander_agent(question_alerte(alertes))


@app.post("/questions", dependencies=[Limiter])
def poser_question(corps: Question) -> Reponse:
    """Une question libre. L'agent cite sa fiche, ou dit qu'il n'a rien trouvé."""
    return demander_agent(corps.question)


@app.get("/fiches/{numero}")
def lire_fiche(numero: str):
    """Le texte d'une fiche, pour vérifier ce que l'agent a cité."""
    fiche = lire_fiches().get(numero)
    if not fiche:
        raise HTTPException(404, f"La fiche {numero} n'existe pas.")
    return {**{cle: fiche[cle] for cle in ("numero", "titre", "texte")}, "parties": lire_parties(fiche)}
