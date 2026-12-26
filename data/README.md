# Données

Ce dossier reste vide sur GitHub : seule cette notice est publiée.

Y placer les 5 fichiers du jeu [Microsoft Azure Predictive Maintenance](https://www.kaggle.com/datasets/arnabbiswas1/microsoft-azure-predictive-maintenance), à télécharger sur Kaggle (environ 80 Mo) :

- `PdM_telemetry.csv`
- `PdM_errors.csv`
- `PdM_maint.csv`
- `PdM_failures.csv`
- `PdM_machines.csv`

Ces données sont **simulées** : elles ne proviennent pas de vraies machines.

L'import (`.\.venv\Scripts\python.exe -m src.features.importer`, depuis la racine du projet) crée ici `maintenance.duckdb`, exclu lui aussi de GitHub.
