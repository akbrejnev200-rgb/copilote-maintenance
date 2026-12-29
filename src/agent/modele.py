"""Appelle un modèle de langage gratuit d'OpenRouter, avec les réponses gardées en cache."""

import hashlib
import json
import os

import httpx
from dotenv import load_dotenv

from src.agent.recherche import RACINE

ADRESSE = "https://openrouter.ai/api/v1/chat/completions"
CACHE = RACINE / "cache_reponses"


class ErreurModele(Exception):
    """Le modèle n'a pas pu répondre : clé absente, limite atteinte ou service en panne."""


def demander(messages, modele=None, cache=CACHE, envoyer=httpx.post):
    """Le texte écrit par le modèle. La même demande n'est envoyée qu'une fois."""
    load_dotenv(RACINE / ".env")
    modele = modele or os.environ.get("OPENROUTER_MODEL", "")
    if not modele.endswith(":free"):
        raise ErreurModele("OPENROUTER_MODEL doit finir par « :free » : le projet n'utilise que des modèles gratuits.")
    empreinte = hashlib.sha256(json.dumps([modele, messages]).encode()).hexdigest()
    fichier = cache / f"{empreinte}.json"
    if fichier.exists():
        return json.loads(fichier.read_text(encoding="utf-8"))["texte"]
    cle = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not cle:
        raise ErreurModele("OPENROUTER_API_KEY est vide dans le fichier .env.")
    try:
        reponse = envoyer(ADRESSE, headers={"Authorization": f"Bearer {cle}"}, timeout=90,
                          json={"model": modele, "messages": messages, "temperature": 0})
    except httpx.HTTPError as erreur:
        raise ErreurModele(f"OpenRouter ne répond pas ({type(erreur).__name__}).") from None
    if reponse.status_code != 200:
        raisons = {401: "clé refusée", 402: "crédit insuffisant",
                   429: "limite de demandes atteinte ou modèle gratuit saturé, réessayer plus tard"}
        raise ErreurModele(f"OpenRouter a refusé la demande : {raisons.get(reponse.status_code, reponse.status_code)}.")
    choix = reponse.json().get("choices") or [{}]
    texte = (choix[0].get("message") or {}).get("content")
    if not texte:
        raise ErreurModele("Le modèle a renvoyé une réponse vide.")
    cache.mkdir(exist_ok=True)
    fichier.write_text(json.dumps({"modele": modele, "texte": texte}, ensure_ascii=False), encoding="utf-8")
    return texte
