"""Tests de l'asset sections_61_ema et de son contrôle, sur un faux index EMA et de faux « PDF » en texte."""
import csv
from pathlib import Path

import dagster as dg
import pytest

from excipedia.assets.ema import COLONNES_INDEX_EMA
from excipedia.assets.transformation import lire_parquet, sections_61_ema, sections_61_ema_rattaches
from tests.test_parsing_ema import PDF_REVLIMID


@pytest.fixture(autouse=True)
def donnees_temporaires(tmp_path, monkeypatch):
    monkeypatch.setenv("EXCIPEDIA_DATA", str(tmp_path / "data"))


@pytest.fixture
def lectures(monkeypatch) -> list[str]:
    """Remplace la lecture des PDF par celle d'un fichier texte ; garde la liste des fichiers lus."""
    lus = []

    def faux_pdf_en_texte(chemin: Path) -> str:
        lus.append(chemin.name)
        if chemin.name == "abime.pdf":
            raise ValueError("PDF abîmé")
        return chemin.read_text(encoding="utf-8")

    monkeypatch.setattr("excipedia.assets.transformation.pdf_en_texte", faux_pdf_en_texte)
    return lus


def faux_jeu_ansm(tmp_path: Path, denominations: dict[str, str]) -> Path:
    jeu = tmp_path / "2026-11-10_abcdef12"
    (jeu / "extrait" / "specialite").mkdir(parents=True, exist_ok=True)
    with (jeu / "extrait" / "specialite" / "data.csv").open("w", encoding="utf-8", newline="") as f:
        ecrivain = csv.DictWriter(f, fieldnames=["cis", "denomination"])
        ecrivain.writeheader()
        ecrivain.writerows({"cis": c, "denomination": d} for c, d in denominations.items())
    return jeu


def faux_index(tmp_path: Path, lignes: list[tuple[str, str | None, str]], nom="index_2026-11-10_abcdef12_2026-12-02T05-49") -> Path:
    """Index comme celui de rcp_ema : (cis, fichier PDF ou None, sha256)."""
    index = tmp_path / f"{nom}.csv"
    with index.open("w", encoding="utf-8", newline="") as f:
        ecrivain = csv.DictWriter(f, fieldnames=COLONNES_INDEX_EMA)
        ecrivain.writeheader()
        for cis, pdf, sha in lignes:
            ecrivain.writerow({"cis": cis, "code_ema": "EMEA/H/C/000001", "url": "", "date_maj": "", "sha256": sha,
                               "chemin": str(tmp_path / pdf) if pdf else "", "statut": "present" if pdf else "sans_fr"})
    return index


def lancer(index: Path, jeu: Path) -> dg.MaterializeResult:
    return sections_61_ema(context=dg.build_asset_context(), rcp_ema=str(index), jeu_ansm=str(jeu))


def test_un_pdf_pour_plusieurs_cis(tmp_path, lectures):
    (tmp_path / "revlimid.pdf").write_text(PDF_REVLIMID, encoding="utf-8")
    jeu = faux_jeu_ansm(tmp_path, {"1": "REVLIMID 2,5 mg, gélule", "2": "REVLIMID 15 mg, gélule",
                                   "3": "REVLIMID 5 mg, gélule", "4": "AUTRE", "5": "SANS PDF"})
    (tmp_path / "abime.pdf").write_text("", encoding="utf-8")
    resultat = lancer(faux_index(tmp_path, [
        ("1", "revlimid.pdf", "s1"), ("2", "revlimid.pdf", "s1"), ("3", "revlimid.pdf", "s1"),
        ("4", "abime.pdf", "s2"), ("5", None, ""),
    ]), jeu)

    lignes = {l["cis"]: l for l in lire_parquet(Path(resultat.value))}
    assert set(lignes) == {"1", "2", "3", "4"}  # 5 n'a pas de PDF
    assert lignes["2"]["methode"] == "rcp_unique+sous_bloc" and "Carmin indigo (E132)" in lignes["2"]["texte"]
    assert "Carmin indigo (E132)" not in lignes["1"]["texte"]
    assert lignes["3"]["methode"] == "non_rattache" and lignes["3"]["texte"] == ""
    assert lignes["4"]["methode"] == "pdf_illisible"
    assert lectures == ["revlimid.pdf", "abime.pdf"]  # chaque PDF lu une seule fois
    assert resultat.metadata["rattaches"] == 2
    assert Path(resultat.value).name == "sections_61_ema_2026-11-10_abcdef12_2026-12-02T05-49.parquet"


def test_reprend_les_pdf_inchanges_sans_les_relire(tmp_path, lectures, monkeypatch):
    (tmp_path / "revlimid.pdf").write_text(PDF_REVLIMID, encoding="utf-8")
    jeu = faux_jeu_ansm(tmp_path, {"2": "REVLIMID 15 mg, gélule"})
    index = faux_index(tmp_path, [("2", "revlimid.pdf", "s1")])
    lancer(index, jeu)

    resultat = lancer(index, jeu)
    assert resultat.metadata["reutilises"] == 1 and lectures == ["revlimid.pdf"]

    monkeypatch.setattr("excipedia.assets.transformation.VERSION_61_EMA", 999)  # on a amélioré le code
    resultat = lancer(index, jeu)
    assert resultat.metadata["reutilises"] == 0 and lire_parquet(Path(resultat.value))[0]["version"] == 999


def test_controle(tmp_path, lectures):
    (tmp_path / "revlimid.pdf").write_text(PDF_REVLIMID, encoding="utf-8")
    jeu = faux_jeu_ansm(tmp_path, {"2": "REVLIMID 15 mg, gélule", "3": "REVLIMID 5 mg, gélule"})
    assert sections_61_ema_rattaches(lancer(faux_index(tmp_path, [("2", "revlimid.pdf", "s1")]), jeu).value).passed

    controle = sections_61_ema_rattaches(
        lancer(faux_index(tmp_path, [("2", "revlimid.pdf", "s1"), ("3", "revlimid.pdf", "s1")]), jeu).value
    )
    assert not controle.passed  # 1 sur 2
    assert "3 (EMEA/H/C/000001) : non_rattache" in controle.metadata["non_rattaches"].value
