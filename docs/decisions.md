# Journal des décisions

Chaque entrée note un choix, sa raison et, si besoin, ce qui a été écarté ou ses limites.

## Étape 1 : préparer le dépôt

### 1. Un environnement `.venv` et un script `setup.ps1`

- **Choix :** `setup.ps1` crée un environnement isolé, installe les bibliothèques et lance les tests, en une seule commande.
- **Pourquoi :** un environnement spécifique à ce projet permet de l'exécuter en toute sérénité, sans conflit avec les autres projets du PC.
- **Écarté :** Conda et uv, qui demandent un outil de plus alors que Python fournit déjà `venv` et `pip`.

### 2. Python 3.13 et des versions figées

- **Choix :** une seule version de Python, et des numéros exacts dans `requirements.txt`.
- **Pourquoi :** l'environnement de travail est précisé, pour que le projet puisse fonctionner chez une personne qui le reprendrait.
- **Limite :** seules les bibliothèques installées directement sont figées, pas celles dont elles dépendent.

### 3. Des bibliothèques ajoutées étape par étape

- **Choix :** `requirements.txt` contient seulement ce qui sert à l'étape 2. Chaque étape y ajoute ses bibliothèques.
- **Pourquoi :** le projet est séquencé en plusieurs phases, et chacune a besoin d'outils spécifiques. Le travail est plus lisible : on voit quelles bibliothèques et quels outils sont rattachés à chaque phase.
- **Écarté :** tout installer dès le début, dont PyTorch, qui est lourd et inutile avant l'étape 4.

### 4. Des données et des clés hors de GitHub

- **Choix :** `.gitignore` exclut les fichiers de `data/`, sauf sa notice, et le fichier `.env`.
- **Pourquoi, pour les données :** elles sont déjà disponibles en ligne. Les mettre dans le dépôt l'alourdirait pour rien, alors qu'un simple [lien](../data/README.md) permet de les retrouver très vite.
- **Pourquoi, pour la clé d'API :** elle sera utilisée par l'agent RAG. Si elle était publique, quelqu'un pourrait se servir du modèle d'IA à ma place et lancer autant de requêtes qu'il veut, et c'est moi qui paierais les coûts.
