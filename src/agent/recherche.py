"""Retrouve les fiches de procédure les plus proches d'une question, avec FAISS.

Tout se passe sur le PC : aucune clé, aucun envoi sur Internet après le téléchargement du modèle.

Usage, depuis la racine du projet : python -m src.agent.recherche "La pression est trop haute"
"""

import hashlib
import json
import re
import sys
from pathlib import Path

import faiss
import numpy as np

RACINE = Path(__file__).resolve().parents[2]
FICHES = RACINE / "docs" / "procedures"
INDEX = RACINE / "index_fiches"
MODELE = "Qwen/Qwen3-Embedding-0.6B-Q"
# Ce modèle attend une consigne devant la question, mais pas devant les fiches.
CONSIGNE = "Instruct: Retrouver la fiche de maintenance qui répond à la question\nQuery:"
# Seuil bas exprès : il écarte les questions sans rapport. Entre les fiches qui restent, le modèle
# de langage choisit celle qui convient, ou refuse (« la machine surchauffe » ressemble à une vraie alerte).
SEUIL = 0.55
# Un ou deux chiffres, avec la lettre O tapée à la place du zéro : 3, 03, O3, 1O.
NUMERO = r"(?:\d[\dO]?|O\d)"
SUITE = rf"P?\s?{NUMERO}\b"


def lire_fiches(dossier=FICHES):
    """Une entrée par fiche : numéro, titre et texte complet."""
    fiches = {}
    for chemin in sorted(Path(dossier).glob("P*.md")):
        texte = chemin.read_text(encoding="utf-8")
        numero, titre = re.match(r"# (P\d+) : (.+)", texte).groups()
        fiches[numero] = {"numero": numero, "titre": titre, "fichier": chemin.name, "texte": texte}
    return fiches


def decouper(fiche):
    """Un passage par partie « ## », précédé du titre pour qu'il se comprenne seul."""
    return [f"{fiche['titre']}\n{partie.strip()}" for partie in re.split(r"^## ", fiche["texte"], flags=re.M)[1:]]


def lire_parties(fiche):
    """Les étapes de la fiche, rangées par partie, sans passer par un modèle de langage."""
    parties = []
    for bloc in re.split(r"^## ", fiche["texte"], flags=re.M)[1:]:
        titre, _, corps = bloc.partition("\n")
        parties.append({"titre": titre.strip(), "etapes": re.findall(r"^(?:\d+\.|-) (.+)$", corps, flags=re.M)})
    return parties


def numeros_cites(question):
    """Les fiches nommées dans la question : « P03 », « p3 », « PO3 », « fiche 3 », « fiches 1 et 2 »."""
    listes = re.findall(rf"\bfiches?\s+(?:n°|no|numéro)?\s*({SUITE}(?:\s*(?:,|et|ou)\s*{SUITE})*)", question, flags=re.I)
    cites = re.findall(rf"\bP\s?({NUMERO})\b", question, flags=re.I)
    for liste in listes:
        cites += re.findall(rf"({NUMERO})\b", liste, flags=re.I)
    return sorted({f"P{int(re.sub('O', '0', n, flags=re.I)):02d}" for n in cites})


def charger_modele():
    from fastembed import TextEmbedding
    modele = TextEmbedding(MODELE)
    return lambda textes: np.array(list(modele.embed(textes)), dtype="float32")


class Recherche:
    def __init__(self, vectoriser=None, dossier=FICHES, index=INDEX):
        self.vectoriser = vectoriser or charger_modele()
        self.fiches = lire_fiches(dossier)
        passages = [(numero, texte) for numero, fiche in self.fiches.items() for texte in decouper(fiche)]
        self.numeros = [numero for numero, _ in passages]
        self.index = self._charger([texte for _, texte in passages], Path(index))

    def _charger(self, textes, dossier):
        """Relit l'index enregistré, ou le recalcule si une fiche ou le modèle a changé."""
        empreinte = hashlib.sha256(json.dumps([MODELE, self.numeros, textes]).encode()).hexdigest()
        fichier, temoin = dossier / "fiches.faiss", dossier / "empreinte.txt"
        if fichier.exists() and temoin.exists() and temoin.read_text() == empreinte:
            return faiss.deserialize_index(np.frombuffer(fichier.read_bytes(), dtype="uint8"))
        vecteurs = self._normaliser(textes)
        index = faiss.IndexFlatIP(vecteurs.shape[1])
        index.add(vecteurs)
        dossier.mkdir(exist_ok=True)
        # Écrit par Python et non par FAISS, qui gère mal les accents dans les chemins Windows.
        fichier.write_bytes(faiss.serialize_index(index).tobytes())
        temoin.write_text(empreinte)
        return index

    def _normaliser(self, textes):
        # Vecteurs de longueur 1 : le produit scalaire devient la ressemblance cosinus.
        vecteurs = self.vectoriser(textes)
        faiss.normalize_L2(vecteurs)
        return vecteurs

    def chercher(self, question, nombre=3, seuil=SEUIL):
        """Les fiches les plus proches, la meilleure d'abord. Liste vide si aucune n'atteint le seuil."""
        # Un numéro n'a pas de sens à comparer : la fiche nommée est lue directement. Si elle n'existe pas,
        # la liste est vide, plutôt que de répondre avec une autre fiche.
        cites = numeros_cites(question)
        if cites:
            return [{**self.fiches[numero], "score": 1.0} for numero in cites if numero in self.fiches]
        scores, positions = self.index.search(self._normaliser([CONSIGNE + question]), len(self.numeros))
        trouvees = {}
        for score, position in zip(scores[0], positions[0]):
            # Le premier passage rencontré est le meilleur de sa fiche.
            if score >= seuil:
                trouvees.setdefault(self.numeros[position], float(score))
        return [{**self.fiches[numero], "score": score} for numero, score in list(trouvees.items())[:nombre]]


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "La pression est trop haute, que faire ?"
    resultats = Recherche().chercher(question)
    print(f"Question : {question}")
    for fiche in resultats:
        print(f"  {fiche['score']:.2f}  {fiche['numero']} : {fiche['titre']}")
    if not resultats:
        print("  Aucune fiche ne correspond.")
