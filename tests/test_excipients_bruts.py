"""Tests de l'asset excipients_bruts et de ses contrôles, sur de faux fichiers sections_61 et sections_61_ema."""
from pathlib import Path

import dagster as dg
import pytest

from excipedia.assets.transformation import (
    COLONNES_SECTIONS,
    COLONNES_SECTIONS_EMA,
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


def fausses_sections_ema(tmp_path: Path, textes: dict[str, tuple[str, str]]) -> Path:
    """Fichier comme celui de sections_61_ema : {cis: (méthode, texte)}."""
    fichier = tmp_path / "sections_61_ema_2026-11-10_abcdef12_2026-12-02T05-49.parquet"
    lignes = [{"cis": cis, "code_ema": "EMEA/H/C/000001", "sha256": "x", "version": 1, "methode": m, "texte": t}
              for cis, (m, t) in textes.items()]
    ecrire_parquet(lignes, fichier, COLONNES_SECTIONS_EMA, tri="cis")
    return fichier


VIDE_EMA = "sections_61_ema_2026-11-10_abcdef12_2026-12-02T05-49.parquet"  # écrit vide par lancer()


def lancer(sections: Path, sections_ema: Path | None = None) -> dg.MaterializeResult:
    if sections_ema is None:
        sections_ema = fausses_sections_ema(sections.parent, {})
    return excipients_bruts(context=dg.build_asset_context(), sections_61=str(sections),
                            sections_61_ema=str(sections_ema))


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
    assert excipients_bruts_complets(resultat.value, str(sections), str(sections.parent / VIDE_EMA)).passed
    assert excipients_bruts_suspects(resultat.value).passed


def test_controles_rouges(tmp_path):
    sections = fausses_sections(tmp_path, {"111": "Opadry (hypromellose, talc", "222": "Talc"})
    resultat = lancer(sections)
    assert not excipients_bruts_suspects(resultat.value).passed  # 1 libellé suspect sur 2

    # Un médicament attendu mais absent du résultat.
    (tmp_path / "autre").mkdir()
    autres_sections = fausses_sections(tmp_path / "autre", {"111": "Talc", "999": "Mannitol"})
    controle = excipients_bruts_complets(resultat.value, str(autres_sections), str(tmp_path / VIDE_EMA))
    assert not controle.passed and controle.metadata["exemples"].value == "999"


def test_deux_sources(tmp_path):
    sections = fausses_sections(tmp_path, {"111": "Talc"})
    sections_ema = fausses_sections_ema(tmp_path, {
        "601": ("rcp_unique", "Contenu :\nLactose\nEnveloppe :\nGélatine"),
        "602": ("non_rattache", ""),  # ignoré : on ne sait pas quelle 6.1 est la sienne
    })
    resultat = lancer(sections, sections_ema)
    lignes = lire_parquet(Path(resultat.value))

    assert [(l["cis"], l["source"], l["partie"], l["libelle"]) for l in lignes] == [
        ("111", "ansm", None, "Talc"),
        ("601", "ema", "Contenu", "Lactose"),
        ("601", "ema", "Enveloppe", "Gélatine"),
    ]
    assert resultat.metadata["medicaments_ema"] == 1
    assert excipients_bruts_complets(resultat.value, str(sections), str(sections_ema)).passed


def test_classement_par_medicament(tmp_path):
    from excipedia.assets.transformation import excipients_classes, excipients_classes_a_revoir

    sections = fausses_sections(tmp_path, {
        "111": "Noyau : lactose monohydraté, alcool polyvinylique.\nEncre : gomme laque (contient de la lécithine de soja)",
        "222": "Saccharose.\nPeut contenir des traces de soja.",
        "333": "Aucun.",
    })
    bruts = lancer(sections).value
    assert lire_parquet(Path(bruts))[0]["nom_normalise"] == "lactose monohydraté"

    resultat = excipients_classes(context=dg.build_asset_context(), excipients_bruts=bruts)
    lignes = {(l["cis"], l["categorie"]): l for l in lire_parquet(Path(resultat.value))}
    assert set(lignes) == {("111", "lactose"), ("111", "soja"), ("222", "saccharose"), ("222", "soja")}
    assert lignes[("111", "soja")]["presence"] == "melange"  # seulement dans l'encre
    assert lignes[("111", "soja")]["libelles"] == "lécithine de soja"
    assert lignes[("222", "soja")]["presence"] == "trace"
    assert excipients_classes_a_revoir(resultat.value, bruts).passed


def test_classement_a_revoir(tmp_path):
    from excipedia.assets.transformation import excipients_classes, excipients_classes_a_revoir

    bruts = lancer(fausses_sections(tmp_path, {"111": "Alcool cétéarylique, oxyde de fer rouge (E110)"})).value
    resultat = excipients_classes(context=dg.build_asset_context(), excipients_bruts=bruts)
    controle = excipients_classes_a_revoir(resultat.value, bruts)
    assert not controle.passed and controle.severity == dg.AssetCheckSeverity.WARN
    assert controle.metadata["a_revoir"].value == 2
    assert "racine sans classement" in controle.metadata["exemples"].value
    assert "numéro E seul (E110)" in controle.metadata["exemples"].value
