"""Tests de l'asset rcp_bruts et de ses contrôles, sans Internet.

On écrit à la main un mini jeu ANSM (trois tables) et un faux Telechargeur,
puis on appelle l'asset directement, comme une fonction.
"""
import hashlib
from pathlib import Path

import dagster as dg
import pytest
import requests

from excipedia.assets.extraction import (
    RcpConfig,
    lire_csv,
    rcp_a_avoir,
    rcp_bruts,
    rcp_bruts_couverture,
    rcp_bruts_echecs,
)
from excipedia.ressources import Telechargeur

# Contenu servi par le faux serveur, par URL. Une valeur None simule une erreur 404.
REPONSES: dict[str, bytes | None] = {}
APPELS: list[str] = []


class FauxTelechargeur(Telechargeur):
    def telecharger(self, url: str) -> bytes:
        APPELS.append(url)
        if REPONSES[url] is None:
            raise requests.HTTPError("404 Client Error: Not Found")
        return REPONSES[url]


def sha(contenu: bytes) -> str:
    return hashlib.sha256(contenu).hexdigest()


def ecrire_table(dossier: Path, table: str, lignes: list[str]) -> None:
    (dossier / table).mkdir(parents=True, exist_ok=True)
    (dossier / table / "data.csv").write_text("\n".join(lignes) + "\n", encoding="utf-8")


def mini_jeu(tmp_path: Path, rcp: dict[str, bytes]) -> Path:
    """Quatre médicaments :
    111 et 222 : actifs, dans un groupe, avec un RCP ;
    333 : actif, dans un groupe, sans RCP ;
    444 : dans un groupe mais archivé (à ignorer) ;
    555 : actif mais hors groupe (à ignorer).
    """
    jeu = tmp_path / "jeu" / "2026-11-10_abcdef12"
    extrait = jeu / "extrait"
    ecrire_table(extrait, "specialite", [
        "cis,denomination,statut_amm",
        "111,A,ACTIVE", "222,B,ACTIVE", "333,C,ACTIVE", "444,D,ARCHIVEE", "555,E,ACTIVE",
    ])
    ecrire_table(extrait, "specialite_groupe_generique", [
        "code_groupe,cis,role", "1,111,REFERENCE", "1,222,GENERIQUE", "1,333,GENERIQUE", "1,444,GENERIQUE",
    ])
    ecrire_table(extrait, "document", ["cis,type,url,sha256"] + [
        f"{cis},rcp,https://exemple.test/rcp/{cis}.html,{sha(contenu)}" for cis, contenu in rcp.items()
    ] + ["111,notice,https://exemple.test/notice/111.html,xyz"])
    for cis, contenu in rcp.items():
        REPONSES[f"https://exemple.test/rcp/{cis}.html"] = contenu
    return jeu


@pytest.fixture(autouse=True)
def donnees_temporaires(tmp_path, monkeypatch):
    monkeypatch.setenv("EXCIPEDIA_DATA", str(tmp_path / "data"))
    REPONSES.clear()
    APPELS.clear()


def lancer(jeu: Path, limite: int | None = None) -> tuple[dict[str, str], str]:
    """Exécute l'asset et renvoie ({cis: statut} lu dans l'index produit, chemin de l'index)."""
    resultat = rcp_bruts(
        context=dg.build_asset_context(), config=RcpConfig(limite=limite), telechargeur=FauxTelechargeur(), jeu_ansm=str(jeu)
    )
    return {r["cis"]: r["statut"] for r in lire_csv(Path(resultat.value))}, resultat.value


# --- Sélection des médicaments --------------------------------------------------------------------


def test_garde_seulement_les_generiques_actifs(tmp_path):
    jeu = mini_jeu(tmp_path, {"111": b"<p>A</p>", "222": b"<p>B</p>"})
    lignes = rcp_a_avoir(jeu / "extrait")
    assert [r["cis"] for r in lignes] == ["111", "222", "333"]
    assert lignes[2]["url"] == ""  # 333 n'a pas de RCP ; la notice de 111 est ignorée


# --- Téléchargement -------------------------------------------------------------------------------


def test_telecharge_puis_ne_retelecharge_pas(tmp_path):
    jeu = mini_jeu(tmp_path, {"111": b"<p>A</p>", "222": b"<p>B</p>"})

    statuts, _ = lancer(jeu)
    assert statuts == {"111": "telecharge", "222": "telecharge", "333": "sans_rcp"}
    assert len(APPELS) == 2

    statuts, _ = lancer(jeu)
    assert statuts == {"111": "present", "222": "present", "333": "sans_rcp"}
    assert len(APPELS) == 2  # aucun nouvel appel


def test_rejette_un_fichier_au_mauvais_sha256(tmp_path):
    jeu = mini_jeu(tmp_path, {"111": b"<p>A</p>", "222": b"<p>B</p>"})
    REPONSES["https://exemple.test/rcp/222.html"] = b"<p>contenu abime</p>"

    statuts, _ = lancer(jeu)
    assert statuts["222"] == "echec"
    assert not (tmp_path / "data" / "brut" / "rcp" / "222").exists()  # rien d'écrit


def test_une_erreur_404_n_arrete_pas_les_autres(tmp_path):
    jeu = mini_jeu(tmp_path, {"111": b"<p>A</p>", "222": b"<p>B</p>"})
    REPONSES["https://exemple.test/rcp/111.html"] = None

    statuts, _ = lancer(jeu)
    assert statuts["111"] == "echec" and statuts["222"] == "telecharge"


def test_la_limite_reporte_le_reste(tmp_path):
    jeu = mini_jeu(tmp_path, {"111": b"<p>A</p>", "222": b"<p>B</p>"})

    statuts, _ = lancer(jeu, limite=1)
    assert statuts["111"] == "telecharge" and statuts["222"] == "reporte"

    statuts, _ = lancer(jeu)  # le lancement suivant reprend où le premier s'est arrêté
    assert statuts["111"] == "present" and statuts["222"] == "telecharge"


def test_une_nouvelle_version_s_ajoute_a_cote_de_l_ancienne(tmp_path):
    lancer(mini_jeu(tmp_path, {"111": b"<p>v1</p>"}))
    lancer(mini_jeu(tmp_path, {"111": b"<p>v2 : nouvel excipient</p>"}))
    assert len(list((tmp_path / "data" / "brut" / "rcp" / "111").glob("*.html"))) == 2


# --- Contrôles ------------------------------------------------------------------------------------


def test_controles_verts_quand_tout_va_bien(tmp_path):
    # 2 RCP sur 2 : couverture 100 %, aucun échec.
    jeu = mini_jeu(tmp_path, {"111": b"<p>A</p>", "222": b"<p>B</p>"})
    (tmp_path / "jeu" / "2026-11-10_abcdef12" / "extrait" / "specialite_groupe_generique" / "data.csv").write_text(
        "code_groupe,cis,role\n1,111,REFERENCE\n1,222,GENERIQUE\n", encoding="utf-8"
    )
    _, index = lancer(jeu)
    assert rcp_bruts_couverture(index).passed
    assert rcp_bruts_echecs(index).passed


def test_controles_rouges_quand_trop_de_trous(tmp_path):
    # 1 échec sur 2 tentés, et 1 seul RCP lisible sur 3 génériques actifs.
    jeu = mini_jeu(tmp_path, {"111": b"<p>A</p>", "222": b"<p>B</p>"})
    REPONSES["https://exemple.test/rcp/111.html"] = None
    _, index = lancer(jeu)
    assert not rcp_bruts_couverture(index).passed
    assert not rcp_bruts_echecs(index).passed
