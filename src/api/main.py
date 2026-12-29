"""L'API : le classement des machines, le détail d'une alerte et les réponses de l'agent.

Usage, depuis la racine du projet : python -m uvicorn src.api.main:app
Documentation : http://127.0.0.1:8000/docs
"""

from datetime import date
from typing import Annotated

import duckdb
from fastapi import Depends, FastAPI, HTTPException
from pydantic import AfterValidator, BaseModel, StringConstraints
from xgboost.core import XGBoostError

from src.agent.agent import repondre
from src.agent.modele import ErreurModele
from src.agent.recherche import lire_fiches
from src.api.risques import DERNIER_JOUR, PREMIER_JOUR, machines_du

app = FastAPI(title="Copilote de maintenance prédictive",
              description="Données simulées (Microsoft Azure, 2015) et fiches de procédure fictives.")


class Cause(BaseModel):
    indice: str
    part: float
    secondaire: bool
    phrase: str


class Alerte(BaseModel):
    piece: str
    probabilite: float
    seuil: float
    causes: list[Cause]


class Machine(BaseModel):
    machine_id: int
    en_alerte: bool
    risque: float
    piece: str
    alertes: list[Alerte]


class Question(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


class Reponse(BaseModel):
    question: str
    reponse: str
    fiches: list[str]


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


def demander_agent(question):
    try:
        return {"question": question, **repondre(question)}
    except ErreurModele as erreur:
        raise HTTPException(503, str(erreur)) from None


def question_alerte(alertes):
    """Transforme l'alerte en question : l'agent reçoit les causes calculées, il ne les devine pas."""
    lignes = [f"Alerte sur {a['piece']}. {' ; '.join(c['phrase'] for c in a['causes'] if not c['secondaire'])}."
              for a in alertes]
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


# « def » et non « async def » : l'agent peut être lent, et FastAPI le fait alors tourner à part
# sans bloquer les autres demandes.
@app.post("/machines/{machine_id}/explication")
def expliquer_machine(machine_id: int, machines: Classement) -> Reponse:
    """L'agent explique l'alerte et cite sa fiche. Réservé aux machines en alerte."""
    alertes = trouver(machine_id, machines)["alertes"]
    if not alertes:
        raise HTTPException(409, f"La machine {machine_id} n'est pas en alerte : rien à expliquer.")
    return demander_agent(question_alerte(alertes))


@app.post("/questions")
def poser_question(corps: Question) -> Reponse:
    """Une question libre. L'agent cite sa fiche, ou dit qu'il n'a rien trouvé."""
    return demander_agent(corps.question)


@app.get("/fiches/{numero}")
def lire_fiche(numero: str):
    """Le texte d'une fiche, pour vérifier ce que l'agent a cité."""
    fiche = lire_fiches().get(numero)
    if not fiche:
        raise HTTPException(404, f"La fiche {numero} n'existe pas.")
    return {cle: fiche[cle] for cle in ("numero", "titre", "texte")}
