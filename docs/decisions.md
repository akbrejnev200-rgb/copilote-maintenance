# Journal des décisions

Chaque entrée note un choix, sa raison et ce qui a été écarté.
La ligne « Avec mes mots » est à compléter avant de fusionner la pull request.

## Étape 1 : préparer le dépôt

### 1. Un environnement `.venv` et un script `setup.ps1`

- **Choix :** `setup.ps1` crée un environnement isolé, installe les bibliothèques et lance les tests.
- **Raison :** le projet a ses propres versions, sans conflit avec les autres projets du PC. Une seule commande suffit, et le test final prouve que l'installation fonctionne.
- **Écarté :** Conda et uv, qui demandent un outil de plus alors que Python fournit déjà `venv` et `pip`.
- **Avec mes mots :** j'ai créé un environnement spécifique pour ce projet, pour pouvoir l'exécuter en toute sérénité.

### 2. Python 3.13 et des versions figées

- **Choix :** une seule version de Python, et des numéros exacts dans `requirements.txt`.
- **Raison :** le projet doit se comporter de la même façon sur mon PC et, plus tard, dans Docker. Les bibliothèques prévues pour la version 1 (dont PyTorch, FAISS et SHAP) existent toutes pour Python 3.13 sous Windows et Linux.
- **Limite :** seules les bibliothèques installées directement sont figées, pas celles dont elles dépendent.
- **Avec mes mots :** j'ai précisé l'environnement sur lequel j'ai travaillé, donc Python 3.13, pour que le projet puisse fonctionner chez une personne qui le reprendrait.

### 3. Des bibliothèques ajoutées étape par étape

- **Choix :** `requirements.txt` contient seulement ce qui sert à l'étape 2.
- **Raison :** l'installation reste rapide, et chaque pull request montre pourquoi une bibliothèque arrive.
- **Écarté :** tout installer dès maintenant, dont PyTorch, qui est lourd et inutile avant l'étape 4.
- **Avec mes mots :** le projet est séquencé en plusieurs phases, et chaque phase a besoin d'outils spécifiques pour pouvoir tourner. Ça ne sert à rien d'installer tous les outils depuis le début : à chaque phase correspond son outil, qu'on installe à ce moment-là. Le travail est aussi beaucoup plus lisible : on voit, à chaque phase, quelles bibliothèques et quels outils y sont rattachés.

### 4. Des données et des clés hors de GitHub

- **Choix :** `.gitignore` exclut les fichiers de `data/`, sauf sa notice, et le fichier `.env`.
- **Raison :** le dépôt est public. Les données se téléchargent à la source, et une clé d'API publiée pourrait être utilisée par n'importe qui.
- **Avec mes mots, les données :** elles sont déjà disponibles en ligne. Les mettre dans le dépôt ne ferait que l'alourdir pour rien, alors qu'avec un simple lien on retrouve très vite le jeu de données.
- **Avec mes mots, la clé :** la clé d'API sera utilisée au niveau du RAG. Si je la laisse en public, quelqu'un pourrait se servir du modèle d'IA à ma place, lancer plein de requêtes avec autant de tokens qu'il veut, et c'est moi qui paierais les coûts.
