"""Tests de l'asset excipients_bruts et de ses contrôles, sur un faux fichier sections_61."""
from pathlib import Path

import dagster as dg
import pytest

from excipedia.assets.transformation import (
    COLONNES_SECTIONS,
    ecrire_parquet,
    excipients_bruts,
    excipients_bruts_complets,
    excipients_bruts_suspects,
    lire_parquet,
)


@pytest.fixture(autouse=True)
def donnees_temporaires(tmp_path, monkeypatch):
    monkeypatch.setenv("EXCIPEDIA_DATA", str(tmp_path / "data"))


def fausses_sections(tmp_path: Path, textes: dict[str, str | None]) -> Path:
    """Fichier comme celui de sections_61 ; une valeur None = section introuvable."""
    fichier = tmp_path / "sections_61_2026-11-10_abcdef12.parquet"
    lignes = [
        {"cis": cis, "sha256": "x", "version": 2, "methode": "introuvable" if t is None else "reperes",
         "encodage_repare": False, "texte": t or ""}
        for cis, t in textes.items()
    ]
    ecrire_parquet(lignes, fichier, COLONNES_SECTIONS, tri="cis")
    return fichier


def lancer(sections: Path) -> dg.MaterializeResult:
    return excipients_bruts(context=dg.build_asset_context(), sections_61=str(sections))


def test_une_ligne_par_excipient_dans_l_ordre(tmp_path):
    resultat = lancer(fausses_sections(tmp_path, {
        "111": "Noyau : lactose, talc.\nEnveloppe : gélatine, encre (contenant de la lécithine de soja)",
        "222": "Aucun.",
        "333": None,
    }))
    lignes = lire_parquet(Path(resultat.value))

    assert [(l["cis"], l["ordre"], l["partie"], l["libelle"], l["contenu_dans"]) for l in lignes] == [
        ("111", 1, "Noyau", "lactose", None),
        ("111", 2, "Noyau", "talc", None),
        ("111", 3, "Enveloppe", "gélatine", None),
        ("111", 4, "Enveloppe", "encre", None),
        ("111", 5, "Enveloppe", "lécithine de soja", "encre"),
        ("222", 1, None, "", None),
    ]
    assert lignes[-1]["aucun_excipient"]
    assert resultat.metadata["medicaments"] == 2 and resultat.metadata["dans_un_melange"] == 1
    assert Path(resultat.value).name == "excipients_bruts_2026-11-10_abcdef12.parquet"


def test_controles_verts(tmp_path):
    sections = fausses_sections(tmp_path, {"111": "Talc, mannitol.", "222": "Sans objet.", "333": None})
    resultat = lancer(sections)
    assert excipients_bruts_complets(resultat.value, str(sections)).passed
    assert excipients_bruts_suspects(resultat.value).passed


def test_controles_rouges(tmp_path):
    sections = fausses_sections(tmp_path, {"111": "Opadry (hypromellose, talc", "222": "Talc"})
    resultat = lancer(sections)
    assert not excipients_bruts_suspects(resultat.value).passed  # 1 libellé suspect sur 2

    # Un médicament attendu mais absent du résultat.
    (tmp_path / "autre").mkdir()
    autres_sections = fausses_sections(tmp_path / "autre", {"111": "Talc", "999": "Mannitol"})
    controle = excipients_bruts_complets(resultat.value, str(autres_sections))
    assert not controle.passed and controle.metadata["exemples"].value == "999"
