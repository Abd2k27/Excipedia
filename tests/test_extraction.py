"""Tests de l'asset jeu_ansm et de son contrôle, sans Internet.

On fabrique un petit zip à la main et un faux Telechargeur qui le renvoie,
puis on matérialise l'asset avec dg.materialize, comme le ferait l'interface.
"""
import hashlib
import io
import json
import zipfile

import dagster as dg
import pytest

from excipedia.assets.extraction import (
    COLONNES_ATTENDUES,
    URL_API_JEU_ANSM,
    choisir_zip,
    dossier_donnees,
    jeu_ansm,
    jeu_ansm_format,
    nom_version,
)
from excipedia.ressources import Telechargeur

URL_ZIP = "https://exemple.test/datapackage.zip"


def fabriquer_zip(sauf_colonne: tuple[str, str] | None = None) -> bytes:
    """Zip minimal : chaque table attendue avec ses colonnes et une ligne. On peut en retirer une colonne."""
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as archive:
        for table, colonnes in COLONNES_ATTENDUES.items():
            noms = sorted(c for c in colonnes if (table, c) != sauf_colonne)
            archive.writestr(f"{table}/data.csv", ",".join(noms) + "\n" + ",".join("x" for _ in noms) + "\n")
    return tampon.getvalue()


def metadonnees_api(contenu_zip: bytes, sha1: str | None = None) -> bytes:
    """Réponse imitant l'API data.gouv : une ressource zip et un CSV à ignorer."""
    return json.dumps({"resources": [
        {"format": "csv", "url": "https://exemple.test/autre.csv"},
        {
            "format": "zip",
            "url": URL_ZIP,
            "last_modified": "2026-11-10T14:44:51.007000+00:00",
            "filesize": len(contenu_zip),
            "checksum": {"type": "sha1", "value": sha1 or hashlib.sha1(contenu_zip).hexdigest()},
        },
    ]}).encode()


# Réponses du faux serveur et URL demandées. Elles vivent hors de la ressource :
# les champs d'une ressource sont de la configuration (texte, nombres…), pas des octets.
REPONSES: dict[str, bytes] = {}
APPELS: list[str] = []


class FauxTelechargeur(Telechargeur):
    """Répond à partir de REPONSES et note chaque URL dans APPELS, sans réseau."""

    def telecharger(self, url: str) -> bytes:
        APPELS.append(url)
        return REPONSES[url]


@pytest.fixture(autouse=True)
def donnees_temporaires(tmp_path, monkeypatch):
    # Les données de test vont dans un dossier jetable, jamais dans le vrai data/.
    monkeypatch.setenv("EXCIPEDIA_DATA", str(tmp_path))
    REPONSES.clear()
    APPELS.clear()


def preparer(contenu_zip: bytes, sha1: str | None = None) -> FauxTelechargeur:
    REPONSES.update({URL_API_JEU_ANSM: metadonnees_api(contenu_zip, sha1), URL_ZIP: contenu_zip})
    return FauxTelechargeur()


def materialiser(telechargeur: Telechargeur, raise_on_error: bool = True) -> dg.ExecuteInProcessResult:
    return dg.materialize(
        [jeu_ansm, jeu_ansm_format], resources={"telechargeur": telechargeur}, raise_on_error=raise_on_error
    )


# --- Fonctions pures ------------------------------------------------------------------------------


def test_choisir_zip_ignore_les_autres_ressources():
    meta = json.loads(metadonnees_api(b"abc"))
    assert choisir_zip(meta)["url"] == URL_ZIP


def test_dossier_donnees_est_absolu(monkeypatch):
    monkeypatch.setenv("EXCIPEDIA_DATA", "data")  # chemin relatif fourni…
    assert dossier_donnees().is_absolute()  # …chemin absolu renvoyé


def test_nom_version_date_et_debut_du_sha1():
    meta = json.loads(metadonnees_api(b"abc", sha1="fcf9fed54a9c5192bcd8b5c8c91dc008675d3178"))
    assert nom_version(choisir_zip(meta)) == "2026-11-10_fcf9fed5"


# --- Asset complet --------------------------------------------------------------------------------


def test_premiere_fois_telecharge_puis_ne_retelecharge_pas(tmp_path):
    contenu = fabriquer_zip()
    faux = preparer(contenu)

    resultat = materialiser(faux)
    dossier = resultat.output_for_node("jeu_ansm")
    assert (tmp_path / "brut" / "ansm").exists() and dossier.startswith(str(tmp_path))
    assert (tmp_path / "brut" / "ansm" / dossier.split("/")[-1] / "extrait" / "document" / "data.csv").exists()
    assert APPELS.count(URL_ZIP) == 1

    # Deuxième lancement, même version : seule l'API est interrogée.
    materialiser(faux)
    assert APPELS.count(URL_ZIP) == 1
    assert APPELS.count(URL_API_JEU_ANSM) == 2


def test_echoue_si_le_sha1_ne_correspond_pas(tmp_path):
    contenu = fabriquer_zip()
    faux = preparer(contenu, sha1="0" * 40)

    resultat = materialiser(faux, raise_on_error=False)
    assert not resultat.success
    assert not any((tmp_path / "brut" / "ansm").glob("*_00000000"))  # aucun dossier laissé derrière


def test_controle_vert_si_format_complet():
    contenu = fabriquer_zip()
    faux = preparer(contenu)

    (controle,) = materialiser(faux).get_asset_check_evaluations()
    assert controle.passed


def test_controle_rouge_si_une_colonne_disparait():
    contenu = fabriquer_zip(sauf_colonne=("document", "sha256"))
    faux = preparer(contenu)

    (controle,) = materialiser(faux).get_asset_check_evaluations()
    assert not controle.passed
    assert "sha256" in controle.metadata["problemes"].value
