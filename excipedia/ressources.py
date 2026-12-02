"""Ressources partagées entre les assets.

Une ressource est un outil que plusieurs assets utilisent. Dagster la crée une fois
et la passe aux assets qui la demandent en paramètre (il la reconnaît à son type).
"""
import time

import dagster as dg
import requests
from pydantic import PrivateAttr
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# Identification neutre : le serveur sait qui l'appelle et où trouver le projet,
# sans nom ni adresse e-mail de personne.
USER_AGENT = "Excipedia/0.1 (+https://github.com/Abd2k27/Excipedia)"

# Codes HTTP pour lesquels on retente : trop de requêtes (429) ou erreur passagère du serveur (5xx).
CODES_A_RETENTER = (429, 500, 502, 503, 504)


class RetryTolerant(Retry):
    """Comme Retry, mais accepte un Retry-After décimal (« 10.000 »), que l'EMA envoie.

    urllib3 n'accepte qu'un nombre entier de secondes ou une date : sinon il abandonne au lieu d'attendre.
    """

    def parse_retry_after(self, retry_after: str) -> float:
        try:
            return max(0.0, float(retry_after))
        except ValueError:
            return super().parse_retry_after(retry_after)


class Telechargeur(dg.ConfigurableResource):
    """Télécharge des fichiers poliment : pause entre deux requêtes, nouvelles tentatives, délai maximal.

    Les champs ci-dessous sont réglables depuis l'interface Dagster, sans toucher au code.
    """

    pause_secondes: float = 1.0
    """Attente minimale entre le début de deux requêtes."""

    tentatives: int = 3
    """Nombre de nouvelles tentatives après une erreur 429 ou 5xx (en plus du premier essai)."""

    facteur_attente: float = 1.0
    """Attente croissante entre les tentatives : 0 s, puis 2 s, 4 s… (multipliée par ce facteur)."""

    delai_max_secondes: float = 30.0
    """Abandon si le serveur ne répond pas dans ce délai."""

    # Attributs privés : état interne, invisible dans l'interface et non configurable.
    _session: requests.Session | None = PrivateAttr(default=None)
    _derniere_requete: float | None = PrivateAttr(default=None)

    def _obtenir_session(self) -> requests.Session:
        """Crée la session HTTP au premier appel, puis la réutilise (la connexion reste ouverte)."""
        if self._session is None:
            regle = RetryTolerant(
                total=self.tentatives,
                backoff_factor=self.facteur_attente,
                status_forcelist=CODES_A_RETENTER,
                allowed_methods=["GET"],
                respect_retry_after_header=True,  # si le serveur dit « revenez dans N s », on obéit
                raise_on_status=False,  # après la dernière tentative, on laisse raise_for_status lever l'erreur
            )
            session = requests.Session()
            session.headers["User-Agent"] = USER_AGENT
            adaptateur = HTTPAdapter(max_retries=regle)
            session.mount("https://", adaptateur)
            session.mount("http://", adaptateur)
            self._session = session
        return self._session

    def _attendre_son_tour(self) -> None:
        """Dort le temps qu'il faut pour respecter pause_secondes depuis la requête précédente."""
        maintenant = time.monotonic()  # horloge qui ne recule jamais (contrairement à l'heure système)
        if self._derniere_requete is not None:
            reste = self.pause_secondes - (maintenant - self._derniere_requete)
            if reste > 0:
                time.sleep(reste)
        self._derniere_requete = time.monotonic()

    def telecharger(self, url: str) -> bytes:
        """Renvoie le contenu brut de l'URL. Lève requests.HTTPError si elle échoue après toutes les tentatives."""
        self._attendre_son_tour()
        reponse = self._obtenir_session().get(url, timeout=self.delai_max_secondes)
        reponse.raise_for_status()
        return reponse.content
