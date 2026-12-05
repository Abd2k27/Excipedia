"""Tests de la concordance entre les déclarations de l'ANSM et les catégories lues dans la 6.1."""
from pathlib import Path

import dagster as dg
import pytest

from excipedia.assets.medicaments import COLONNES_EEN, COLONNES_MEDICAMENTS
from excipedia.assets.qualite import comparer, concordance_ansm, concordance_ansm_non_trouves
from excipedia.assets.transformation import COLONNES_CLASSES, ecrire_parquet, lire_parquet


@pytest.fixture(autouse=True)
def donnees_temporaires(tmp_path, monkeypatch):
    monkeypatch.setenv("EXCIPEDIA_DATA", str(tmp_path / "data"))


MEDICAMENTS = [{"cis": "1", "denomination": "UN", "source_composition": "ansm"},
               {"cis": "2", "denomination": "DEUX", "source_composition": "ema"},
               {"cis": "3", "denomination": "TROIS", "source_composition": "incomplete"}]
CLASSES = [{"cis": "1", "categorie": "lactose", "presence": "directe", "libelles": "Lactose monohydraté"},
           {"cis": "1", "categorie": "gelatine", "presence": "directe", "libelles": "Gélatine"},
           {"cis": "2", "categorie": "soja", "presence": "melange", "libelles": "Lécithine de soja"}]
DECLARATIONS = [{"cis": "1", "libelle": "Lactose", "categorie": "lactose"},
                {"cis": "1", "libelle": "Sodium", "categorie": None},
                {"cis": "2", "libelle": "Sorbitol", "categorie": "sorbitol"},
                {"cis": "3", "libelle": "Lactose", "categorie": "lactose"},
                {"cis": "9", "libelle": "Huile de soja", "categorie": "soja"}]


def test_comparer():
    lignes = {(l["cis"], l["categorie"]): l for l in comparer(MEDICAMENTS, CLASSES, DECLARATIONS)}
    assert {k: l["statut"] for k, l in lignes.items()} == {
        ("1", "lactose"): "accord",
        ("2", "soja"): "trouve_non_declare",
        ("2", "sorbitol"): "declare_non_trouve",
    }  # pas la gélatine (l'ANSM ne la déclare jamais), ni le médicament incomplet 3, ni le 9 inconnu
    assert lignes["1", "lactose"]["libelles_ansm"] == "Lactose"
    assert lignes["2", "soja"]["presence"] == "melange" and lignes["2", "sorbitol"]["presence"] is None


def test_asset_et_controle(tmp_path, monkeypatch):
    fichiers = {n: tmp_path / f"{n}_2026-11-10_abcdef12.parquet"
                for n in ("medicaments", "excipients_classes", "excipients_effet_notoire")}
    ecrire_parquet(MEDICAMENTS, fichiers["medicaments"], COLONNES_MEDICAMENTS, tri="cis")
    ecrire_parquet(CLASSES, fichiers["excipients_classes"], COLONNES_CLASSES, tri="cis")
    ecrire_parquet(DECLARATIONS, fichiers["excipients_effet_notoire"], COLONNES_EEN, tri="cis")
    resultat = concordance_ansm(context=dg.build_asset_context(), **{k: str(v) for k, v in fichiers.items()})
    assert Path(resultat.value).name == "concordance_ansm_2026-11-10_abcdef12.parquet"
    assert len(lire_parquet(Path(resultat.value))) == 3

    controle = concordance_ansm_non_trouves(resultat.value, str(fichiers["medicaments"]))
    assert not controle.passed  # 1 déclaration sur 2 non trouvée
    assert controle.severity == dg.AssetCheckSeverity.WARN
    assert "sorbitol · 2 DEUX (ANSM : Sorbitol)" in controle.metadata["cas"].value
    monkeypatch.setattr("excipedia.assets.qualite.NON_TROUVES_MAX", 0.5)
    assert concordance_ansm_non_trouves(resultat.value, str(fichiers["medicaments"])).passed
