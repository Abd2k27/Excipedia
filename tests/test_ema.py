"""Tests des assets documents_ema et rcp_ema, sans Internet.

Même principe que test_rcp.py : un mini jeu ANSM écrit à la main, un faux index EMA
et un faux Telechargeur ; on appelle les assets directement, comme des fonctions.
"""
import json
from pathlib import Path

import dagster as dg
import pytest
import requests

from excipedia.assets.ema import (
    URL_DOCUMENTS_EMA,
    chemin_pdf,
    documents_ema,
    documents_ema_format,
    nom_version_ema,
    problemes_documents,
    rcp_ema,
    rcp_ema_couverture,
    rcp_ema_echecs,
    rcp_fr_par_code,
)
from excipedia.assets.extraction import RcpConfig, lire_csv
from excipedia.ressources import Telechargeur

REPONSES: dict[str, bytes | None] = {}  # None simule une erreur 404
APPELS: list[str] = []

PDF_A = b"%PDF-1.7 produit A"
PDF_B = b"%PDF-1.7 produit B"


class FauxTelechargeur(Telechargeur):
    def telecharger(self, url: str) -> bytes:
        APPELS.append(url)
        if REPONSES[url] is None:
            raise requests.HTTPError("404 Client Error: Not Found")
        return REPONSES[url]


def url_fr(code: str) -> str:
    return f"https://ema.test/fr/{code.replace('/', '-')}_fr.pdf"


def document(code: str, date: str = "2026-10-13T14:23:00Z", fr: bool = True, type_: str = "product-information") -> dict:
    return {
        "ema_product_number": code,
        "type": type_,
        "last_updated_date": date,
        "document_url": f"https://ema.test/en/{code}.pdf",
        "translations": {"fr": url_fr(code)} if fr else {"de": "https://ema.test/de.pdf"},
    }


def index_ema(*docs: dict, horodatage: str = "2026-12-02T06:02:00Z") -> dict:
    return {"meta": {"total_records": len(docs), "timestamp": horodatage}, "data": list(docs)}


def ecrire_table(dossier: Path, table: str, lignes: list[str]) -> None:
    (dossier / table).mkdir(parents=True, exist_ok=True)
    (dossier / table / "data.csv").write_text("\n".join(lignes) + "\n", encoding="utf-8")


def mini_jeu(tmp_path: Path) -> Path:
    """Génériques actifs du jeu ANSM :
    111 : a un RCP ANSM (donc ignoré ici) ;
    201 et 202 : deux dosages du produit EMA A, sans RCP ANSM ;
    301 : produit EMA B ;
    401 : produit EMA C, sans RCP en français à l'EMA ;
    501 : ni RCP ANSM ni code EMA (cas décentralisé).
    """
    jeu = tmp_path / "jeu" / "2026-11-10_abcdef12"
    extrait = jeu / "extrait"
    ecrire_table(extrait, "specialite", [
        "cis,denomination,statut_amm,code_ema",
        "111,X,ACTIVE,", "201,A 10 mg,ACTIVE,EMEA/H/C/000001", "202,A 20 mg,ACTIVE,EMEA/H/C/000001",
        "301,B,ACTIVE,EMEA/H/C/000002", "401,C,ACTIVE,EMEA/H/C/000003", "501,D,ACTIVE,",
    ])
    ecrire_table(extrait, "specialite_groupe_generique", ["code_groupe,cis,role"] + [
        f"1,{cis},GENERIQUE" for cis in ("111", "201", "202", "301", "401", "501")
    ])
    ecrire_table(extrait, "document", ["cis,type,url,sha256", "111,rcp,https://ansm.test/111.html,abc"])
    return jeu


def ecrire_index_ema(tmp_path: Path, contenu: dict) -> Path:
    fichier = tmp_path / "documents.json"
    fichier.write_text(json.dumps(contenu), encoding="utf-8")
    return fichier


@pytest.fixture(autouse=True)
def donnees_temporaires(tmp_path, monkeypatch):
    monkeypatch.setenv("EXCIPEDIA_DATA", str(tmp_path / "data"))
    REPONSES.clear()
    APPELS.clear()
    REPONSES.update({url_fr("EMEA/H/C/000001"): PDF_A, url_fr("EMEA/H/C/000002"): PDF_B})


def lancer(jeu: Path, docs: Path, limite: int | None = None) -> tuple[dict[str, dict], str]:
    """Exécute rcp_ema et renvoie ({cis: ligne de l'index}, chemin de l'index)."""
    resultat = rcp_ema(
        context=dg.build_asset_context(), config=RcpConfig(limite=limite), telechargeur=FauxTelechargeur(),
        jeu_ansm=str(jeu), documents_ema=str(docs),
    )
    return {r["cis"]: r for r in lire_csv(Path(resultat.value))}, resultat.value


def index_standard(tmp_path: Path) -> Path:
    return ecrire_index_ema(tmp_path, index_ema(
        document("EMEA/H/C/000001"), document("EMEA/H/C/000002"), document("EMEA/H/C/000003", fr=False),
        document("EMEA/H/C/000002", type_="overview"),
    ))


# --- Fonctions pures ------------------------------------------------------------------------------


def test_nom_version_ema_tire_de_l_horodatage():
    assert nom_version_ema(index_ema()) == "2026-12-02T06-02"


def test_rcp_fr_garde_le_plus_recent_et_ignore_le_reste():
    rcp = rcp_fr_par_code(index_ema(
        document("A", date="2025-01-01T00:00:00Z"),
        document("A", date="2026-06-01T00:00:00Z"),
        document("B", fr=False),
        document("C", type_="overview"),
    ))
    assert list(rcp) == ["A"] and rcp["A"]["date_maj"].startswith("2026-06-01")


def test_chemin_pdf_sans_barre_oblique(tmp_path):
    assert chemin_pdf(tmp_path, "EMEA/H/C/000546", "2026-10-13T14:23:00Z") == (
        tmp_path / "EMEA-H-C-000546" / "2026-10-13T14-23.pdf"
    )


def test_problemes_documents_signale_un_champ_disparu():
    doc = document("A")
    del doc["translations"]
    assert problemes_documents(index_ema(doc)) == ["champs absents ['translations']"]
    assert problemes_documents(index_ema(document("A"))) == []
    # Comme dans le vrai fichier : le premier document n'est pas traduit, un autre l'est.
    assert problemes_documents(index_ema(doc, document("B"))) == []


# --- documents_ema --------------------------------------------------------------------------------


def test_documents_ema_enregistre_une_seule_fois_par_horodatage(tmp_path):
    REPONSES[URL_DOCUMENTS_EMA] = json.dumps(index_ema(document("A"))).encode()

    for _ in range(2):
        resultat = documents_ema(context=dg.build_asset_context(), telechargeur=FauxTelechargeur())
    assert Path(resultat.value).name == "2026-12-02T06-02.json"
    assert resultat.metadata["statut"] == "déjà à jour"
    assert len(list(Path(resultat.value).parent.iterdir())) == 1
    assert documents_ema_format(resultat.value).passed


# --- rcp_ema --------------------------------------------------------------------------------------


def test_un_pdf_par_produit_partage_par_ses_dosages(tmp_path):
    lignes, _ = lancer(mini_jeu(tmp_path), index_standard(tmp_path))

    assert set(lignes) == {"201", "202", "301", "401", "501"}  # 111 a déjà son RCP ANSM
    assert lignes["201"]["statut"] == lignes["202"]["statut"] == "telecharge"
    assert lignes["201"]["chemin"] == lignes["202"]["chemin"]
    assert APPELS.count(url_fr("EMEA/H/C/000001")) == 1  # un seul téléchargement pour les deux dosages
    assert lignes["401"]["statut"] == "sans_rcp"  # pas de version française
    assert lignes["501"]["statut"] == "sans_rcp"  # pas de code EMA


def test_ne_retelecharge_pas_et_garde_le_sha256(tmp_path):
    jeu, docs = mini_jeu(tmp_path), index_standard(tmp_path)
    premier, _ = lancer(jeu, docs)
    second, _ = lancer(jeu, docs)

    assert second["301"]["statut"] == "present"
    assert second["301"]["sha256"] == premier["301"]["sha256"] != ""
    assert len(APPELS) == 2


def test_une_mise_a_jour_ema_s_ajoute_a_cote(tmp_path):
    jeu = mini_jeu(tmp_path)
    lancer(jeu, index_standard(tmp_path))
    nouvel_index = ecrire_index_ema(tmp_path, index_ema(document("EMEA/H/C/000002", date="2026-11-20T09:00:00Z")))
    lignes, _ = lancer(jeu, nouvel_index)

    assert lignes["301"]["statut"] == "telecharge"
    assert len(list(Path(lignes["301"]["chemin"]).parent.glob("*.pdf"))) == 2


def test_rejette_ce_qui_n_est_pas_un_pdf_et_continue(tmp_path):
    REPONSES[url_fr("EMEA/H/C/000001")] = b"<html>page d'erreur</html>"
    REPONSES[url_fr("EMEA/H/C/000002")] = None  # 404
    lignes, _ = lancer(mini_jeu(tmp_path), index_standard(tmp_path))

    assert lignes["201"]["statut"] == lignes["202"]["statut"] == lignes["301"]["statut"] == "echec"
    assert not list((tmp_path / "data").rglob("*.pdf"))


def test_la_limite_compte_les_pdf_pas_les_cis(tmp_path):
    lignes, _ = lancer(mini_jeu(tmp_path), index_standard(tmp_path), limite=1)
    assert lignes["201"]["statut"] == lignes["202"]["statut"] == "telecharge"
    assert lignes["301"]["statut"] == "reporte"


def test_controles(tmp_path):
    jeu, docs = mini_jeu(tmp_path), index_standard(tmp_path)
    _, index = lancer(jeu, docs)
    # 3 lisibles sur 5 : sous le seuil de couverture ; aucun échec.
    assert not rcp_ema_couverture(index).passed
    assert rcp_ema_echecs(index).passed

    REPONSES[url_fr("EMEA/H/C/000002")] = None
    nouvel_index = ecrire_index_ema(tmp_path, index_ema(
        document("EMEA/H/C/000001"), document("EMEA/H/C/000002", date="2026-11-20T09:00:00Z"),
    ))
    _, index = lancer(jeu, nouvel_index)
    assert not rcp_ema_echecs(index).passed  # 1 échec sur 1 tenté
