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


def lire_choix(modeles=None):
    """Le modèle principal, puis ceux de secours, séparés par des virgules. Tous doivent être gratuits."""
    load_dotenv(RACINE / ".env")
    choix = [m.strip() for m in (modeles or os.environ.get("OPENROUTER_MODEL", "")).split(",") if m.strip()]
    if not choix or not all(m.endswith(":free") for m in choix):
        raise ErreurModele("OPENROUTER_MODEL doit finir par « :free » : le projet n'utilise que des modèles gratuits.")
    return choix


def fichier_cache(messages, cache=CACHE, modeles=None):
    """Le nom dépend du modèle principal seulement : ajouter un secours ne périme pas les réponses gardées."""
    empreinte = hashlib.sha256(json.dumps([lire_choix(modeles)[0], messages]).encode()).hexdigest()
    return cache / f"{empreinte}.json"


def demander(messages, modeles=None, cache=CACHE, envoyer=httpx.post):
    """Le texte écrit par le modèle. La même demande n'est envoyée qu'une fois."""
    choix, fichier = lire_choix(modeles), fichier_cache(messages, cache, modeles)
    if fichier.exists():
        return json.loads(fichier.read_text(encoding="utf-8"))["texte"]
    cle = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not cle:
        raise ErreurModele("OPENROUTER_API_KEY est vide dans le fichier .env.")
    try:
        reponse = envoyer(ADRESSE, headers={"Authorization": f"Bearer {cle}"}, timeout=90,
                          # Si le premier modèle est en panne ou saturé, OpenRouter essaie le suivant.
                          json={"models": choix, "messages": messages, "temperature": 0})
    except httpx.HTTPError as erreur:
        raise ErreurModele(f"OpenRouter ne répond pas ({type(erreur).__name__}).") from None
    if reponse.status_code != 200:
        raisons = {401: "clé refusée", 402: "crédit insuffisant",
                   429: "limite de demandes atteinte ou modèle gratuit saturé, réessayer plus tard"}
        raise ErreurModele(f"OpenRouter a refusé la demande : {raisons.get(reponse.status_code, reponse.status_code)}.")
    corps = reponse.json()
    texte = ((corps.get("choices") or [{}])[0].get("message") or {}).get("content")
    if not texte:
        raise ErreurModele("Le modèle a renvoyé une réponse vide.")
    cache.mkdir(exist_ok=True)
    fichier.write_text(json.dumps({"modele": corps.get("model", choix[0]), "texte": texte}, ensure_ascii=False), encoding="utf-8")
    return texte
