"""Limite le nombre de questions par visiteur et par jour : le lien est public, le quota gratuit est petit."""

import threading
from collections import Counter
from datetime import datetime, timezone


class Limite:
    """Compte en mémoire : rien n'est écrit sur disque, et les compteurs repartent à zéro au redémarrage."""

    def __init__(self, maximum, aujourd_hui=lambda: datetime.now(timezone.utc).date()):
        self.maximum, self.aujourd_hui = maximum, aujourd_hui
        self.jour, self.compteurs, self.verrou = None, Counter(), threading.Lock()

    def autoriser(self, visiteur):
        """True si ce visiteur a encore droit à une question aujourd'hui. Un maximum de 0 veut dire sans limite."""
        if not self.maximum:
            return True
        with self.verrou:
            # Le jour change à minuit UTC, comme le quota d'OpenRouter.
            if self.jour != self.aujourd_hui():
                self.jour = self.aujourd_hui()
                self.compteurs.clear()
            if self.compteurs[visiteur] >= self.maximum:
                return False
            self.compteurs[visiteur] += 1
            return True
