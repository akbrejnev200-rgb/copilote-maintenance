# Copilote de maintenance prédictive

Repère les machines qui risquent de tomber en panne dans les 24 heures, explique pourquoi et indique la procédure à suivre. L'utilisateur visé est un responsable de maintenance qui décide, chaque matin, quelles machines contrôler en premier.

> **Données simulées.** Le projet utilise le jeu [Microsoft Azure Predictive Maintenance](https://www.kaggle.com/datasets/arnabbiswas1/microsoft-azure-predictive-maintenance) (100 machines, année 2015), qui est simulé. Les fiches de procédure sont fictives.

## État du projet

Version 1 en construction. Les modèles sont entraînés et comparés, chaque alerte est expliquée et un agent répond à partir des fiches. L'application fonctionne en local ; elle n'est pas encore en ligne.

| Étape | Contenu | État |
|---|---|---|
| 1 | Préparer le dépôt | Fait |
| 2 | Charger et explorer les données (DuckDB) | Fait |
| 3 | Construire les variables et la cible (SQL) | Fait |
| 4 | Entraîner et comparer les modèles (XGBoost, PyTorch, MLflow) | Fait |
| 5 | Expliquer les alertes (SHAP) | Fait |
| 6 | Créer l'agent RAG (LangGraph, FAISS) | Fait |
| 7 | Exposer l'API et l'interface (FastAPI, Streamlit) | Fait |
| 8 | Mettre en ligne (Docker, Cloud Run) | En cours : l'image Docker fonctionne en local |

## Résultats

Mesurés sur novembre et décembre 2015, jamais utilisés pour l'apprentissage ni pour les seuils : 48 300 lignes, dont 894 suivies d'une panne.

| Approche | Rappel | Précision | AUC-PR | Pannes ratées (lignes) | Alertes inutiles (lignes) |
|---|---|---|---|---|---|
| Règle simple : une erreur dans les 24 h | 100 % | 20,4 % | - | 0 | 3 484 |
| XGBoost général | 99,7 % | 93,2 % | 0,994 | 3 | 65 |
| XGBoost par pièce | 99,7 % | 95,7 % | 0,993 | 3 | 40 |
| PyTorch général | 99,1 % | 92,4 % | 0,994 | 8 | 73 |
| PyTorch par pièce | 98,8 % | 95,8 % | 0,995 | 11 | 39 |

Modèle retenu : **XGBoost par pièce**. Il fait au moins aussi bien que le modèle général et indique la pièce à contrôler.

**Ces scores ne se retrouveraient pas en usine.** Dans ces données simulées, chaque panne est précédée d'une erreur, et le capteur lié à la pièce se dérègle environ deux jours avant. L'âge des pièces n'est pas donné aux modèles, car il révélerait le calendrier de la simulation (décision 13 du [journal](docs/decisions.md)).

## Installation (Windows, PowerShell)

Prérequis : Git et Python 3.13 (`winget install --id Python.Python.3.13 -e`).

Récupérer le projet :

```powershell
git clone https://github.com/akbrejnev200-rgb/copilote-maintenance.git
cd copilote-maintenance
```

L'installer, en une seule commande :

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

Cette commande crée l'environnement `.venv`, installe les bibliothèques de `requirements.txt` et lance les tests. Elle se termine par `Installation reussie.`

### Données

Placer les 5 fichiers dans `data/` (voir [data/README.md](data/README.md)), puis créer la base DuckDB :

```powershell
.\.venv\Scripts\python.exe -m src.features.importer
```

Construire ensuite la table d'entraînement :

```powershell
.\.venv\Scripts\python.exe -m src.features.construire
```

Entraîner et comparer les modèles, puis ouvrir le suivi MLflow :

```powershell
.\.venv\Scripts\python.exe -m src.models.entrainer
```

```powershell
.\.venv\Scripts\mlflow.exe ui --backend-store-uri sqlite:///mlflow.db
```

Enregistrer le modèle retenu dans `modeles/` (non publié), puis afficher les alertes expliquées d'une date :

```powershell
.\.venv\Scripts\python.exe -m src.models.enregistrer
```

```powershell
.\.venv\Scripts\python.exe -m src.models.expliquer --date "2015-11-15 06:00"
```

### Agent

L'agent cherche dans les 11 [fiches fictives](docs/procedures/), puis répond en citant sa fiche ou dit qu'il n'a rien trouvé. Il lui faut une clé [OpenRouter](https://openrouter.ai/settings/keys), à coller dans `.env`, un fichier ignoré par Git :

```powershell
Copy-Item .env.example .env
```

```powershell
notepad .env
```

```powershell
.\.venv\Scripts\python.exe -m src.agent.agent "La machine tourne trop lentement, que contrôler ?"
```

La première question télécharge le modèle de recherche (environ 1,1 Go). Seuls les modèles gratuits d'OpenRouter sont acceptés.

### Application

L'application a besoin de la base, du modèle enregistré et, pour l'agent, de la clé (étapes ci-dessus). Lancer l'API dans un premier terminal :

```powershell
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app
```

Puis l'interface dans un second terminal. Elle s'ouvre dans le navigateur, à l'adresse http://localhost:8501 :

```powershell
.\.venv\Scripts\python.exe -m streamlit run app/interface.py
```

Pour arrêter, faire Ctrl+C dans chaque terminal. Les routes de l'API sont décrites sur http://127.0.0.1:8000/docs. L'écran montre les machines à contrôler, la mesure qui a fait monter l'alerte et la procédure, lue dans la fiche. L'assistant ne sert qu'aux questions et aux explications.

Les matins proposés vont du 1er novembre au 31 décembre 2015, une période que le modèle n'a jamais vue. L'assistant met souvent moins d'une minute à répondre, parfois trois, car le modèle de langage est gratuit.

### Docker

L'image contient l'application complète : l'API, l'écran, les modèles et le modèle de recherche. Elle pèse environ 1,1 Go à télécharger et 3,4 Go une fois installée. Préparer d'abord le dossier `demo/`, un extrait des données limité à ce que l'écran affiche, sans les pannes à prédire :

```powershell
.\.venv\Scripts\python.exe -m src.api.preparer_demo
```

```powershell
docker build -t copilote-maintenance .
```

```powershell
docker run --rm --memory 3g --env-file .env -p 127.0.0.1:8080:8080 copilote-maintenance
```

L'application s'ouvre à l'adresse http://localhost:8080. Seul l'écran est accessible, pas l'API. La clé est transmise au lancement, elle n'est jamais dans l'image. Chaque visiteur a droit à 8 questions par jour.

L'image contient un extrait des données simulées : elle n'est pas publiée.

Les constats sont dans [notebooks/01_exploration.ipynb](notebooks/01_exploration.ipynb).

### Environnement testé

L'installation a été vérifiée avec les versions suivantes :

| Outil | Version |
|---|---|
| Windows | 11 Famille, 64 bits |
| PowerShell | 5.1 |
| Python | 3.13.17 |
| Git | 2.53.0 |

Les versions exactes des bibliothèques sont dans [requirements.txt](requirements.txt). `setup.ps1` demande Python 3.13 et s'arrête avec un message s'il est introuvable. L'installation n'a pas été testée sous macOS ni Linux.

## Organisation

| Dossier | Contenu |
|---|---|
| `data/` | Fichiers bruts, non publiés sur GitHub |
| `docs/` | Journal des décisions et fiches de procédure fictives |
| `notebooks/` | Exploration uniquement |
| `sql/` | Variables et cible |
| `src/` | Préparation des données, modèles, agent et API |
| `app/` | Interface Streamlit |
| `docker/` | Lancement de l'application dans son conteneur |
| `tests/` | Tests |

Les choix techniques sont expliqués dans [docs/decisions.md](docs/decisions.md).
