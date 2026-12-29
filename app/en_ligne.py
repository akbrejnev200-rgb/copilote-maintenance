"""Point d'entrée pour un hébergement qui ne lance qu'un seul programme, comme Streamlit Community Cloud.

L'API et l'écran gardent leur code séparé : l'API tourne dans un fil à part, et l'écran l'appelle comme d'habitude.

Usage, depuis la racine du projet : streamlit run app/en_ligne.py
"""

import os
import runpy
import sys
import threading
import time
from pathlib import Path

import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

RACINE = Path(__file__).resolve().parents[1]
PORT = 8010


@st.cache_resource(show_spinner="Démarrage de l'application...")
def demarrer_api():
    """Une seule API pour tous les visiteurs. Elle n'écoute que sur la machine : personne ne l'atteint de l'extérieur."""
    sys.path.insert(0, str(RACINE))
    # Les réglages viennent des secrets de la plateforme, jamais du dépôt.
    try:
        for nom in ("OPENROUTER_API_KEY", "OPENROUTER_MODEL"):
            if nom in st.secrets:
                os.environ[nom] = st.secrets[nom]
    except StreamlitSecretNotFoundError:
        pass  # sur le PC, ils sont dans .env
    os.environ.setdefault("BASE_DONNEES", str(RACINE / "demo" / "demo.duckdb"))
    os.environ.setdefault("QUESTIONS_PAR_JOUR", "8")
    os.environ["API_URL"] = f"http://127.0.0.1:{PORT}"

    import uvicorn

    from src.api.main import app
    serveur = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="warning"))
    threading.Thread(target=serveur.run, daemon=True).start()
    limite = time.monotonic() + 30
    while not serveur.started:
        if time.monotonic() > limite:
            raise RuntimeError("L'API n'a pas démarré.")
        time.sleep(0.1)
    return serveur


demarrer_api()
runpy.run_path(str(RACINE / "app" / "interface.py"), run_name="__main__")
