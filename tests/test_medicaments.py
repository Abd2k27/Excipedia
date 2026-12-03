"""Tests des assets medicaments, groupes_generiques et excipients_effet_notoire, sur un faux jeu ANSM."""
import csv
from pathlib import Path

import dagster as dg
import pytest

from excipedia.assets.ema import COLONNES_INDEX_EMA
from excipedia.assets.medicaments import (
    chemin_membres, excipients_effet_notoire, groupes_generiques, groupes_generiques_coherents, medicaments,
    medicaments_incomplets,
)
from excipedia.assets.transformation import (
    COLONNES_SECTIONS, COLONNES_SECTIONS_EMA, ecrire_parquet, lire_parquet,
)


@pytest.fixture(autouse=True)
def donnees_temporaires(tmp_path, monkeypatch):
    monkeypatch.setenv("EXCIPEDIA_DATA", str(tmp_path / "data"))


def ecrire_table(jeu: Path, nom: str, lignes: list[dict]) -> None:
    (jeu / "extrait" / nom).mkdir(parents=True, exist_ok=True)
    with (jeu / "extrait" / nom / "data.csv").open("w", encoding="utf-8", newline="") as f:
        ecrivain = csv.DictWriter(f, fieldnames=list(lignes[0]))
        ecrivain.writeheader()
        ecrivain.writerows(lignes)


def specialite(cis, nom, statut="ACTIVE", een="PRESENTS", code_ema=""):
    return {"cis": cis, "denomination": nom, "procedure": "NATIONALE", "statut_amm": statut,
            "disponibilite": "DISPONIBLE", "code_ema": code_ema, "een": een}


@pytest.fixture
def jeu(tmp_path) -> Path:
    """1 : ANSM ; 2 : EMA ; 3 : rien, een connu ; 4 : rien, een inconnu ; 5 : abrogé ; 6 : hors groupe."""
    jeu = tmp_path / "2026-11-10_abcdef12"
    ecrire_table(jeu, "specialite", [
        specialite("1", "PRINCEPS 10 mg"), specialite("2", "GENERIQUE EU 10 mg", code_ema="EMEA/H/C/1"),
        specialite("3", "GENERIQUE C 10 mg"), specialite("4", "GENERIQUE D 10 mg", een="NON_RENSEIGNE"),
        specialite("5", "ANCIEN 10 mg", statut="ABROGEE"), specialite("6", "HORS GROUPE"),
    ])
    ecrire_table(jeu, "groupe_generique", [
        {"code_groupe": "10", "libelle": "MOLECULE 10 mg", "code_atc": "100"},
        {"code_groupe": "11", "libelle": "MOLECULE 10 mg, autre forme", "code_atc": "100"},
        {"code_groupe": "12", "libelle": "SANS MEMBRE ACTIF", "code_atc": "100"},
    ])
    ecrire_table(jeu, "specialite_groupe_generique", [
        {"code_groupe": "10", "cis": "1", "role": "REFERENCE"}, {"code_groupe": "10", "cis": "2", "role": "GENERIQUE"},
        {"code_groupe": "10", "cis": "3", "role": "GENERIQUE"}, {"code_groupe": "11", "cis": "4", "role": "GENERIQUE"},
        {"code_groupe": "11", "cis": "3", "role": "GENERIQUE"}, {"code_groupe": "12", "cis": "5", "role": "REFERENCE"},
    ])
    ecrire_table(jeu, "atc", [{"code": "100", "libelle_abr": "A02BC01", "libelle_court": "Oméprazole"}])
    ecrire_table(jeu, "specialite_atc", [{"cis": c, "code_atc": "100"} for c in "1234"])
    ecrire_table(jeu, "specialite_titulaire", [
        {"cis": "1", "raison_sociale": "ANCIEN LABO", "date_debut": "2001-01-01"},
        {"cis": "1", "raison_sociale": "NOUVEAU LABO", "date_debut": "2020-01-01"},
    ])
    ecrire_table(jeu, "document", [
        {"cis": "1", "type": "rcp", "date_modification": "2025-03-04T10:00:00", "url": "https://ansm/1.html", "sha256": "a"},
        {"cis": "1", "type": "notice", "date_modification": "2025-03-04T10:00:00", "url": "https://ansm/n1.html", "sha256": "b"},
    ])
    ecrire_table(jeu, "excipient_effet_notoire", [
        {"code": "26", "libelle": "Lactose"}, {"code": "21", "libelle": "Huile de soja"}, {"code": "16", "libelle": "Huile d\x1aarachide"},
        {"code": "51", "libelle": "Chlorure de sodium"},
    ])
    ecrire_table(jeu, "specialite_excipient_effet_notoire", [
        {"cis": "1", "code_excipient": "26"}, {"cis": "3", "code_excipient": "21"},
        {"cis": "3", "code_excipient": "51"}, {"cis": "3", "code_excipient": "16"}, {"cis": "5", "code_excipient": "26"},
    ])
    return jeu


@pytest.fixture
def entrees(tmp_path) -> dict[str, str]:
    """Sections 6.1 (1 trouvée côté ANSM ; 2 trouvée côté EMA, 3 non rattachée) et index EMA."""
    ansm, ema = tmp_path / "sections_61.parquet", tmp_path / "sections_61_ema.parquet"
    ecrire_parquet([{"cis": "1", "methode": "reperes", "texte": "Lactose"}], ansm, COLONNES_SECTIONS, tri="cis")
    ecrire_parquet([{"cis": "2", "methode": "rcp_unique", "texte": "Talc"},
                    {"cis": "3", "methode": "non_rattache", "texte": ""}], ema, COLONNES_SECTIONS_EMA, tri="cis")
    index = tmp_path / "index_ema.csv"
    with index.open("w", encoding="utf-8", newline="") as f:
        ecrivain = csv.DictWriter(f, fieldnames=COLONNES_INDEX_EMA)
        ecrivain.writeheader()
        for cis in "23":
            ecrivain.writerow({"cis": cis, "code_ema": "EMEA/H/C/1", "url": "https://ema/fr.pdf",
                               "date_maj": "2026-10-01T00:00:00", "sha256": "s", "chemin": "x.pdf", "statut": "present"})
    return {"sections_61": str(ansm), "sections_61_ema": str(ema), "rcp_ema": str(index)}


def lancer_medicaments(jeu, entrees) -> str:
    return medicaments(context=dg.build_asset_context(), jeu_ansm=str(jeu), **entrees).value


def test_medicaments(jeu, entrees):
    lignes = {l["cis"]: l for l in lire_parquet(Path(lancer_medicaments(jeu, entrees)))}
    assert set(lignes) == {"1", "2", "3", "4"}  # 5 abrogé, 6 hors groupe
    assert {c: l["source_composition"] for c, l in lignes.items()} == {
        "1": "ansm", "2": "ema", "3": "incomplete", "4": "incomplete_inconnue"}
    assert lignes["1"]["url_rcp"] == "https://ansm/1.html" and lignes["1"]["date_rcp"] == "2025-03-04"
    assert lignes["3"]["url_rcp"] == "https://ema/fr.pdf"  # lien utile même si la 6.1 n'a pas été rattachée
    assert lignes["4"]["url_rcp"] is None
    assert lignes["1"]["titulaire"] == "NOUVEAU LABO"
    assert (lignes["2"]["code_atc"], lignes["2"]["libelle_atc"]) == ("A02BC01", "Oméprazole")
    assert lignes["1"]["code_ema"] is None and lignes["2"]["code_ema"] == "EMEA/H/C/1"


def test_controle_incomplets(jeu, entrees, monkeypatch):
    fichier = lancer_medicaments(jeu, entrees)
    controle = medicaments_incomplets(fichier)
    assert not controle.passed  # 2 sur 4
    assert "3 GENERIQUE C 10 mg (incomplete, een PRESENTS)" in controle.metadata["incomplets"].value
    monkeypatch.setattr("excipedia.assets.medicaments.INCOMPLETS_MAX", 0.5)
    assert medicaments_incomplets(fichier).passed


def test_groupes_generiques(jeu, entrees):
    fichier_medicaments = lancer_medicaments(jeu, entrees)
    resultat = groupes_generiques(context=dg.build_asset_context(), jeu_ansm=str(jeu), medicaments=fichier_medicaments)
    groupes = {g["code_groupe"]: g for g in lire_parquet(Path(resultat.value))}
    assert set(groupes) == {"10", "11"}  # 12 n'a plus de membre actif
    assert groupes["10"]["membres_actifs"] == 3 and groupes["10"]["references_actives"] == 1
    assert groupes["11"]["references_actives"] == 0 and groupes["11"]["comparable"]
    assert groupes["10"]["code_atc"] == "A02BC01"
    membres = lire_parquet(chemin_membres(resultat.value))
    assert sorted(m["code_groupe"] for m in membres if m["cis"] == "3") == ["10", "11"]  # deux groupes
    assert groupes_generiques_coherents(resultat.value, fichier_medicaments).passed


def test_excipients_effet_notoire(jeu, entrees):
    resultat = excipients_effet_notoire(
        context=dg.build_asset_context(), jeu_ansm=str(jeu), medicaments=lancer_medicaments(jeu, entrees)
    )
    lignes = {(l["cis"], l["libelle"]): l["categorie"] for l in lire_parquet(Path(resultat.value))}
    assert lignes == {("1", "Lactose"): "lactose", ("3", "Huile de soja"): "soja", ("3", "Chlorure de sodium"): None,
                      ("3", "Huile d'arachide"): "arachide"}
