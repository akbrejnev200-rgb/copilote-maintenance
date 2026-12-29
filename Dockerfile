# L'application complète : l'API et l'écran, dans un seul conteneur.
# Avant de construire l'image : python -m src.api.preparer_demo
FROM python:3.13-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    FASTEMBED_CACHE_PATH=/opt/modele_recherche

# Du plus stable au plus changeant : Docker réutilise les étapes qui n'ont pas changé.
COPY requirements-docker.txt .
RUN pip install --no-cache-dir -r requirements-docker.txt

# Le modèle de recherche est mis dans l'image : rien à télécharger au démarrage.
RUN python -c "from fastembed import TextEmbedding; TextEmbedding('Qwen/Qwen3-Embedding-0.6B-Q')"

COPY .streamlit .streamlit
COPY docs/procedures docs/procedures
COPY src src
# Hors ligne : si le modèle préparé n'est pas celui du code, la construction échoue ici, pas chez le visiteur.
ENV HF_HUB_OFFLINE=1
RUN python -c "from src.agent.recherche import Recherche; Recherche()"

COPY app app
COPY docker/demarrer.py docker/demarrer.py
COPY modeles modeles
COPY demo/demo.duckdb demo/demo.duckdb
COPY demo/cache_reponses cache_reponses

# Un compte sans droits d'administration. Il écrit seulement dans le cache des réponses.
RUN useradd --create-home visiteur && chown -R visiteur cache_reponses
USER visiteur

# La clé n'est pas ici : elle est donnée au lancement (.env en local, Secret Manager en ligne).
ENV BASE_DONNEES=/app/demo/demo.duckdb \
    QUESTIONS_PAR_JOUR=8 \
    PORT=8080
EXPOSE 8080
CMD ["python", "docker/demarrer.py"]
