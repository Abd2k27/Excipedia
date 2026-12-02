"""Tests du Telechargeur, sans Internet.

On démarre un petit serveur HTTP local (127.0.0.1) qui répond ce qu'on lui dit de répondre.
Le Telechargeur passe ainsi par son vrai code (session, nouvelles tentatives, pause),
mais rien ne sort de la machine.
"""
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
import requests

from excipedia.ressources import USER_AGENT, Telechargeur


class ServeurFactice:
    """Serveur local qui renvoie, dans l'ordre, une liste de réponses (code, contenu) et note chaque requête."""

    def __init__(self):
        self.reponses: list[tuple] = []  # (code, contenu) ou (code, contenu, {en-têtes})
        self.requetes: list[dict] = []  # pour chaque requête reçue : instant d'arrivée et en-têtes
        serveur = self

        class Gestionnaire(BaseHTTPRequestHandler):
            def do_GET(self):
                serveur.requetes.append({"instant": time.monotonic(), "user_agent": self.headers["User-Agent"]})
                # Une fois la liste épuisée, on répète la dernière réponse.
                code, contenu, *en_tetes = serveur.reponses.pop(0) if len(serveur.reponses) > 1 else serveur.reponses[0]
                self.send_response(code)
                for nom, valeur in (en_tetes[0] if en_tetes else {}).items():
                    self.send_header(nom, valeur)
                self.send_header("Content-Length", str(len(contenu)))
                self.end_headers()
                self.wfile.write(contenu)

            def log_message(self, *args):  # silence dans la sortie des tests
                pass

        self._http = ThreadingHTTPServer(("127.0.0.1", 0), Gestionnaire)  # port 0 : le système en choisit un libre
        self.url = f"http://127.0.0.1:{self._http.server_port}/fichier"
        # poll_interval court : l'arrêt du serveur prend 0,05 s au lieu de 0,5 s par défaut.
        threading.Thread(target=self._http.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    def arreter(self):
        self._http.shutdown()
        self._http.server_close()


@pytest.fixture
def serveur():
    s = ServeurFactice()
    yield s
    s.arreter()


def test_renvoie_le_contenu_et_s_identifie(serveur):
    serveur.reponses = [(200, b"bonjour")]
    telechargeur = Telechargeur(pause_secondes=0)

    assert telechargeur.telecharger(serveur.url) == b"bonjour"
    assert serveur.requetes[0]["user_agent"] == USER_AGENT


def test_respecte_la_pause_entre_deux_requetes(serveur):
    serveur.reponses = [(200, b"a")]
    telechargeur = Telechargeur(pause_secondes=0.3)

    telechargeur.telecharger(serveur.url)
    telechargeur.telecharger(serveur.url)

    ecart = serveur.requetes[1]["instant"] - serveur.requetes[0]["instant"]
    assert ecart >= 0.3


def test_retente_apres_une_erreur_passagere(serveur):
    serveur.reponses = [(503, b"indisponible"), (200, b"ok")]
    telechargeur = Telechargeur(pause_secondes=0, facteur_attente=0)

    assert telechargeur.telecharger(serveur.url) == b"ok"
    assert len(serveur.requetes) == 2


def test_abandonne_apres_toutes_les_tentatives(serveur):
    serveur.reponses = [(503, b"indisponible")]
    telechargeur = Telechargeur(pause_secondes=0, tentatives=2, facteur_attente=0)

    with pytest.raises(requests.HTTPError):
        telechargeur.telecharger(serveur.url)
    assert len(serveur.requetes) == 3  # le premier essai + 2 nouvelles tentatives


def test_ne_retente_pas_une_page_absente(serveur):
    # Une erreur 404 ne se corrigera pas en réessayant : on échoue tout de suite.
    serveur.reponses = [(404, b"absent")]
    telechargeur = Telechargeur(pause_secondes=0, facteur_attente=0)

    with pytest.raises(requests.HTTPError):
        telechargeur.telecharger(serveur.url)
    assert len(serveur.requetes) == 1


def test_attend_un_retry_after_decimal(serveur):
    # L'EMA répond 429 avec « Retry-After: 10.000 » : il faut attendre, pas abandonner.
    serveur.reponses = [(429, b"", {"Retry-After": "0.400"}), (200, b"ok")]
    telechargeur = Telechargeur(pause_secondes=0)

    assert telechargeur.telecharger(serveur.url) == b"ok"
    assert serveur.requetes[1]["instant"] - serveur.requetes[0]["instant"] >= 0.35
