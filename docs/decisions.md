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

## Étape 2 : explorer les données

### 5. DuckDB et SQL pour préparer les données

- **Choix :** DuckDB et SQL pour préparer les données.
- **Pourquoi :** les données arrivent en 5 fichiers liés entre eux par la machine et la date. Je les range dans des tables que je croise en SQL, un langage fait pour ça. Je peux aussi séparer les données brutes, nettoyées et prêtes pour le modèle, donc retracer chaque étape. Si le volume augmente, DuckDB tiendra plus longtemps que pandas.
- **Écarté :** pandas seul. Il pouvait traiter ces 876 100 lignes, mais les croisements entre tables sont plus lisibles en SQL.

### 6. Des types de colonnes écrits à la main

- **Choix :** types de colonnes écrits à la main à l'import.
- **Pourquoi :** je garde le contrôle sur le nettoyage au lieu de laisser l'outil interpréter les données. Chaque colonne a un type et un format attendus. Si une date est illisible, l'import s'arrête et je corrige le problème tout de suite.
- **Écarté :** la détection automatique, plus rapide à écrire, mais qui peut se tromper sans le signaler.

### 7. Le rappel d'abord pour juger le modèle

- **Choix :** juger le modèle sur le rappel d'abord, puis la précision et l'AUC-PR, jamais sur l'exactitude seule.
- **Pourquoi :** je cherche à prédire les pannes, et rater une panne coûte plus cher qu'un contrôle inutile (hypothèse à chiffrer à l'étape 4). Seuls 1,96 % des relevés sont suivis d'une panne : un modèle qui n'en prédit jamais aurait environ 98 % d'exactitude, sans rien détecter.
- **Écarté :** l'exactitude, une moyenne dominée par les cas sans panne.

## Étape 3 : construire les variables et la cible

### 8. Deux types de cible dans la même table

- **Choix :** une cible pour la machine (une panne dans les 24 heures) et une cible par pièce, de comp1 à comp4. Un modèle général et un modèle par pièce seront comparés à l'étape 4.
- **Pourquoi :** le responsable doit savoir quelle pièce contrôler. On garde ainsi la vision générale et la vision fine.

### 9. Une ligne toutes les 3 heures

- **Choix :** une ligne d'entraînement toutes les 3 heures.
- **Pourquoi :** deux heures voisines partagent presque les mêmes mesures. Garder chaque heure ajouterait surtout des quasi-doublons et rallongerait l'entraînement. Les moyennes utilisent toujours tous les relevés horaires.
- **Écarté :** une ligne par heure, soit 871 400 lignes au lieu de 290 500, pour la même part de pannes (1,93 %).

### 10. Les indices viennent du passé, la cible vient du futur

- **Choix :** deux fichiers SQL séparés. `02_variables.sql` s'arrête à l'heure de la prédiction ; `03_cible.sql` est le seul à regarder les 24 heures suivantes. Pour l'âge d'une pièce, seuls les remplacements déjà faits comptent.
- **Pourquoi :** 743 des 761 composants en panne sont remplacés à l'heure même de la panne. Utiliser ce remplacement avant qu'il ait lieu donnerait la réponse au modèle. Un test le vérifie : pièce remplacée le 4 puis le 10 mars, prédiction le 9 mars, âge attendu 5 jours.
- **Limite :** le test porte sur l'âge des pièces, pas sur les moyennes ni sur les erreurs.

### 11. Les bords de l'année écartés

- **Choix :** garder seulement les lignes qui ont 24 relevés d'historique et 24 heures de futur connu.
- **Pourquoi :** au début, les moyennes sur 24 heures seraient incomplètes. À la fin, on ne sait pas si une panne a suivi.
- **Limite :** 21 composants en panne le 2 janvier ne sont précédés d'aucune ligne. Il en reste 740 sur 761.

## Étape 4 : entraîner et comparer les modèles

### 12. Un découpage par date

- **Choix :** janvier à août pour apprendre, septembre et octobre pour régler (validation), novembre et décembre pour juger (test). Les 24 heures avant chaque coupure sont écartées, car leur cible dépend de pannes de la période suivante.
- **Pourquoi :** l'objectif du modèle est de prédire le futur. Si je mélangeais les dates, il aurait déjà vu, à l'apprentissage, des relevés presque identiques à ceux du test : la même machine, à quelques heures près. Il ressortirait des réponses déjà vues, et je le croirais performant alors qu'il ne l'est pas. En gardant l'ordre du temps, il apprend sur une période, se règle sur la suivante et il est jugé sur une période future qu'il n'a jamais vue.
- **Écarté :** 6, 3 et 3 mois. Le test aurait 28 pannes de comp3 au lieu de 20, mais l'apprentissage 68 au lieu de 91.

### 13. L'âge des pièces retiré des indices

- **Choix :** les modèles ne reçoivent pas les 4 âges de pièces. L'âge de la machine reste, et les colonnes restent dans la table.
- **Pourquoi :** dans une vraie usine, la date de remplacement d'une pièce serait connue, et son âge serait un indice utile. Ici, les données sont simulées : 652 pannes sur 719 tombent exactement 15, 30 ou 45 jours après le dernier remplacement sur la machine. Le modèle peut se baser sur ce calendrier au lieu de l'usure : pour comp2, l'indice le plus utilisé était l'âge de comp1, une autre pièce.
- **Effet mesuré, XGBoost par pièce :** sur la validation, qui a servi à décider, le rappel reste à 100 % et la précision passe de 98,9 % à 98,6 %. Sur le test, le rappel reste à 99,7 % et la précision passe de 97,6 % à 95,7 %.
- **Limite :** les scores du test avaient déjà été vus avant ce retrait. Avec de vraies données, il faudrait remettre ces âges et mesurer leur apport.

### 14. XGBoost par pièce

- **Choix :** quatre modèles XGBoost, un par pièce. La machine est en alerte dès qu'une de ses pièces dépasse son seuil.
- **Pourquoi :** sur le test, il fait aussi bien que le modèle général en rappel (99,7 % tous les deux), avec une précision au moins équivalente (95,7 % contre 93,2 %). Il apporte surtout plus de détail : le responsable sait quelle pièce contrôler, pas seulement quelle machine.
- **Limite :** l'écart de précision est faible. Sur trois tirages au hasard, le modèle par pièce donne 40, 47 et 45 alertes inutiles sur le test, contre 65, 50 et 48 pour le général. Sur la validation : 13, 22 et 21, contre 21, 22 et 22.
- **Écarté :** le réseau PyTorch par pièce. Sur le test, sa précision est presque la même (95,8 %, 39 alertes inutiles contre 40), mais il rate 11 lignes avant panne au lieu de 3. Le rappel passe en premier (décision 7).

### 15. Un seuil d'alerte réglé par le coût des erreurs

- **Choix :** chaque pièce a son seuil, choisi sur la validation pour coûter le moins cher, en comptant 10 pour une panne ratée et 1 pour un contrôle inutile.
- **Pourquoi :** une panne surprise coûtera toujours plus cher qu'une fausse alerte. Une fausse alerte mène juste à une inspection : on constate qu'il n'y a aucun problème et qu'il ne faut rien remplacer. L'alerte doit donc se déclencher facilement.
- **Limite :** le chiffre 10 est une hypothèse, à remplacer par les vrais coûts de l'entreprise. Il pèse peu ici : les seuils sont les mêmes pour les rapports testés de 2 à 100.

## Étape 5 : expliquer les alertes

### 16. Le modèle enregistré avec ses réglages, hors de GitHub

- **Choix :** `enregistrer.py` crée le dossier `modeles/` : les 4 modèles, l'ordre des colonnes, les seuils et les plages habituelles. Il relit ensuite les fichiers et recalcule les scores.
- **Pourquoi :** un modèle seul ne suffit pas. Avec des colonnes dans un autre ordre ou un autre seuil, les alertes seraient fausses. Le modèle relu redonne les scores de l'étape 4 : sur le test, 3 lignes ratées et 40 alertes inutiles. Ces fichiers se recréent avec une commande, donc ils ne sont pas publiés.

### 17. La pièce d'abord, puis trois causes

- **Choix :** chaque alerte nomme la pièce qui risque de tomber en panne, puis donne au plus trois causes, avec la valeur mesurée et un repère normal. Si plusieurs pièces sont en alerte, chacune a sa propre explication.
- **Pourquoi :** j'ai choisi XGBoost pièce par pièce, donc l'alerte doit préciser la pièce. XGBoost la désigne, SHAP explique pourquoi. Une mention comme « model1 » n'est pas explicite : on écrit « la machine 23 est de type 1 ».
- **Repères :** la plage habituelle contient 90 % des relevés de la période d'apprentissage qui ne sont pas suivis d'une panne. Une cause qui pèse moins de 10 % est secondaire.
- **À l'écran (étape 7) :** seules les causes principales sont affichées, dans les mots du contrôleur : « Pression trop élevée depuis samedi 8 h. Code d'erreur 4 signalé ce matin à 6 h. » Les causes secondaires restent disponibles dans l'API.
- **Écarté :** comparer, dans l'alerte, les pannes de ce type de machine à la moyenne du parc. La phrase devenait trop longue.
- **Limite :** SHAP montre les indices utilisés par le modèle, pas la cause physique de la panne. Les alertes inutiles ont des explications aussi convaincantes que les vraies.

### 18. Expliquer chaque alerte avec SHAP

- **Choix :** calculer les causes de chaque alerte avec SHAP, au lieu d'afficher seulement « machine 23 en danger ».
- **Pourquoi :** l'alerte donne le risque de panne, la mesure anormale (par exemple la pression), l'erreur signalée et parfois le type de la machine. Avec ces éléments, un contrôleur sait déjà qu'il y a un problème. Les causes sont calculées pour chaque alerte.
- **Pourquoi SHAP :** il mesure, pour chaque alerte, combien chaque indice fait monter ou baisser le risque calculé. Ces contributions s'additionnent, donc la tension sur 3 heures et sur 24 heures peut être regroupée en une seule cause.
- **Écarté :** l'importance globale des indices de XGBoost. Elle décrit le modèle en général, pas l'alerte d'une machine précise.

## Étape 6 : créer l'agent RAG

### 19. Citer sa fiche, ou dire qu'on n'a rien trouvé

- **Choix :** chaque réponse cite la fiche utilisée. Si aucune ne correspond, l'agent dit qu'il n'a rien trouvé.
- **Pourquoi citer :** pour la traçabilité. La personne qui contrôle la pièce peut aller vérifier directement dans la fiche.
- **Pourquoi refuser :** le vrai danger serait que l'agent fabrique une réponse à une question qu'il ne connaît pas. Elle pourrait conduire à une mauvaise manipulation. Il faut donc le cadrer pour qu'il dise « je ne sais pas » au lieu d'halluciner.
- **Limite :** refuser réduit le risque d'invention, mais ne prouve pas que l'agent n'invente jamais. L'évaluation sur une quarantaine de questions est prévue en version 2.

### 20. Une recherche locale avec FAISS

- **Choix :** les 11 fiches sont découpées par partie, puis transformées en vecteurs sur le PC par Qwen3-Embedding-0.6B. FAISS retrouve les trois fiches les plus proches de la question.
- **Pourquoi :** c'est gratuit et sans clé. Les mots de la question n'ont pas besoin d'être ceux de la fiche. Parmi les quatre modèles essayés, c'est celui qui a le mieux retrouvé les fiches sur 15 questions d'essai.
- **Pourquoi trois fiches :** sur 15 nouvelles questions, la bonne fiche était en tête 9 fois, mais toujours dans les trois premières. Le modèle de langage choisit ensuite la bonne, ou refuse.
- **Ajout à l'étape 7 :** une fiche nommée dans la question est lue directement, sans passer par FAISS (décision 26).
- **Limite :** questions écrites pour l'essai, peu nombreuses, et le seuil a été réglé après les avoir vues. Avec 11 fiches, une recherche plus simple suffirait ; FAISS sert si leur nombre augmente. Le modèle pèse 1,12 Go, à prendre en compte pour la mise en ligne.

### 21. LangGraph pour organiser l'agent

- **Choix :** quatre étapes : chercher, rédiger, vérifier la citation, refuser.
- **Pourquoi :** le chemin est écrit dans le code, pas décidé par le modèle de langage. Sans fiche assez proche, il n'est même pas appelé. Chaque étape se teste séparément, avec un faux modèle.
- **Limite :** le code vérifie que la fiche citée a bien été fournie, pas que chaque phrase lui est fidèle.

### 22. Un modèle gratuit sur OpenRouter

- **Choix :** Nemotron 3.5 Super VL, de NVIDIA, dans sa version gratuite. Son nom est un réglage dans `.env`.
- **Pourquoi :** j'utilise déjà OpenRouter, et on peut changer de modèle sans toucher au code. Pour éviter une dépense, le code refuse tout modèle dont le nom ne finit pas par `:free`. Une même demande n'est envoyée qu'une fois, car les réponses sont gardées en cache.
- **Mesuré sur 8 questions d'essai :** 5 bonnes fiches citées sur 5 et 3 refus sur 3, en 3 à 28 secondes. C'est trop peu pour conclure.
- **Mesuré à nouveau à l'étape 7, avec une consigne plus précise :** sur 9 questions, 6 bonnes fiches sur 6 et 3 refus sur 3, en 4 à 130 secondes. Avec deux pièces en alerte, une réponse a pris 181 secondes. L'écran attend donc jusqu'à 5 minutes.
- **Limite :** 50 demandes gratuites par jour. Gemma 4, GLM 5.3 et INTELLECT-4 étaient saturés pendant l'essai : leur qualité n'a pas été comparée.

## Étape 7 : créer l'API et l'interface

### 23. Les calculs dans l'API, l'affichage dans l'écran

- **Choix :** deux programmes séparés. FastAPI calcule les risques et interroge l'agent. Streamlit affiche le résultat et ne calcule aucun risque.
- **Pourquoi :** si tout était mélangé, une modification de l'interface pourrait toucher aux calculs et donner de faux résultats. Et pour passer du web au téléphone, il suffirait d'une autre interface : elle appellerait la même API, sans refaire les calculs.
- **Vérifié pendant l'étape :** l'écran a été refait plusieurs fois sans changer le modèle ni ses seuils.
- **Limite :** il faut lancer deux programmes au lieu d'un. Si l'API est arrêtée, l'écran affiche « Données indisponibles », et non « Aucune machine à contrôler ».

### 24. Un écran de salle de contrôle, dans les mots du métier

- **Choix :** les 100 machines sur une grille sombre, celles à contrôler en orange, et la courbe des 7 derniers jours de la machine choisie. Aucun mot de data : on lit « régulateur de pression » et « code d'erreur 4 », pas comp3 ni error4.
- **Pourquoi :** en usine, le temps compte beaucoup, ainsi que la simplicité. Un contrôleur ne sait pas ce qu'est un modèle : il lui faut le langage du métier. Le design compte aussi, car on doit prendre plaisir à lire ce que l'on voit.
- **Écarté :** deux autres maquettes, un poste de pilotage clair et une fiche d'action machine par machine. Les premiers écrans aussi : trop de texte, et la même information donnée deux fois.
- **Limite :** les noms des pièces sont inventés, et aucun vrai contrôleur n'a essayé l'écran. Le calendrier va du 1er novembre au 31 décembre 2015, la période de test : avant, le modèle connaîtrait déjà les réponses.

### 25. La procédure sans l'assistant

- **Choix :** les étapes affichées viennent directement de la fiche liée à la pièce. L'assistant n'est appelé qu'au clic, pour une explication ou une question. La procédure est repliée, sous un titre qui annonce la mise en sécurité.
- **Pourquoi :** le but est que la personne se retrouve le plus vite possible. La fiche s'ouvre tout de suite, alors que l'assistant peut mettre plusieurs minutes. Les consignes de sécurité ne dépendent pas d'un texte généré, et les 50 demandes gratuites par jour sont économisées.
- **Limite :** le lien entre une pièce et sa fiche est écrit dans le code. Une nouvelle pièce demanderait de l'ajouter.

### 26. Deux recherches : par le sens et par le numéro

- **Choix :** si la question nomme une fiche (P03, p3, « fiche 3 », ou PO3 avec la lettre O), le code la lit directement. Sinon, FAISS cherche par le sens. Une fiche qui n'existe pas donne un refus.
- **Pourquoi :** en testant « quand utiliser la fiche PO3 », j'ai obtenu un refus. P03 avait une ressemblance de 0,475, sous le seuil de 0,55 ; bien écrite, elle atteignait 0,60, de justesse. La recherche par le sens convient pour décrire un problème, pas pour retrouver un numéro.
- **Limite :** quand une fiche est nommée, seule cette fiche est donnée à l'assistant, même si la question parle aussi d'un autre problème.

### 27. L'alerte sur la pièce suffit pour ouvrir sa fiche

- **Choix :** les fiches P01 à P04 s'utilisent dès que l'alerte désigne la pièce, ou quand la fiche P06 y renvoie. La mesure anormale et le code d'erreur confirment l'alerte, mais ne sont pas obligatoires.
- **Pourquoi :** le problème peut être là sans que tous les signes soient réunis. Exiger les trois ferait passer à côté, et contredirait la fiche P06, prévue pour une mesure anormale sans code d'erreur.
- **Mesuré :** à 6 h, sur les matins de novembre et décembre 2015, les 114 alertes ont toutes les deux signes. La règle sert donc aux cas que ces données simulées ne montrent pas.
- **Écarté :** « le code d'erreur est souvent signalé », écrit d'abord dans les fiches. Dans ces alertes, il l'est presque toujours une seule fois.
