"""Tests de l'analyse par groupe de génériques (comparaison_groupes et la page de résultats)."""
from pathlib import Path

import dagster as dg
import pytest

from excipedia.assets.analyse import comparaison_groupes, resultats
from excipedia.assets.medicaments import COLONNES_GROUPES, COLONNES_MEDICAMENTS, COLONNES_MEMBRES, chemin_membres
from excipedia.assets.qualite import COLONNES_CONCORDANCE
from excipedia.assets.transformation import COLONNES_CLASSES, ecrire_parquet, lire_parquet


@pytest.fixture(autouse=True)
def donnees_temporaires(tmp_path, monkeypatch):
    monkeypatch.setenv("EXCIPEDIA_DATA", str(tmp_path / "data"))


def medicament(cis, source="ansm", disponibilite="DISPONIBLE"):
    return {"cis": cis, "denomination": f"MEDICAMENT {cis}", "source_composition": source,
            "disponibilite": disponibilite}


def classe(cis, categorie, presence="directe"):
    return {"cis": cis, "source": "ansm", "categorie": categorie, "presence": presence, "preuve": "nom",
            "libelles": categorie}


@pytest.fixture
def entrees(tmp_path) -> dict[str, str]:
    """Groupe 1 : a (lactose), b (lactose dans un mélange), c (rien), d (incomplet).
    Groupe 2 : e (gélatine, traces), f (gélatine), g (sans gélatine, indisponible).
    Groupe 3 : h (lactose) et i (incomplet) : un seul membre connu, pas comparé.
    Groupe 4 : j et k, sorbitol déclaré par la seule ANSM pour j."""
    d = tmp_path / "intermediaire"
    f = {n: d / f"{n}_2026-11-10_abcdef12.parquet" for n in
         ("medicaments", "groupes_generiques", "excipients_classes", "concordance_ansm")}
    ecrire_parquet([medicament("a"), medicament("b"), medicament("c"), medicament("d", "incomplete"),
                    medicament("e"), medicament("f"), medicament("g", disponibilite="INDISPONIBLE"),
                    medicament("h"), medicament("i", "incomplete_inconnue"), medicament("j"), medicament("k")],
                   f["medicaments"], COLONNES_MEDICAMENTS, tri="cis")
    ecrire_parquet([{"code_groupe": g, "libelle": f"GROUPE {g}", "comparable": True} for g in "1234"],
                   f["groupes_generiques"], COLONNES_GROUPES, tri="code_groupe")
    membres = {"1": "abcd", "2": "efg", "3": "hi", "4": "jk"}
    ecrire_parquet([{"code_groupe": g, "cis": c, "role": "GENERIQUE"} for g, liste in membres.items() for c in liste],
                   chemin_membres(str(f["groupes_generiques"])), COLONNES_MEMBRES, tri="code_groupe, cis")
    ecrire_parquet([classe("a", "lactose"), classe("b", "lactose", "melange"), classe("e", "gelatine", "trace"),
                    classe("f", "gelatine"), classe("h", "lactose")],
                   f["excipients_classes"], COLONNES_CLASSES, tri="cis")
    ecrire_parquet([{"cis": "j", "categorie": "sorbitol", "statut": "declare_non_trouve", "libelles_ansm": "Sorbitol"},
                    {"cis": "a", "categorie": "lactose", "statut": "accord", "libelles_ansm": "Lactose"}],
                   f["concordance_ansm"], COLONNES_CONCORDANCE, tri="cis")
    return {k: str(v) for k, v in f.items()}


def comparer(entrees) -> dict:
    fichier = comparaison_groupes(context=dg.build_asset_context(), **entrees).value
    return {(l["code_groupe"], l["categorie"]): l for l in lire_parquet(Path(fichier))}


def test_comparaison(entrees):
    lignes = comparer(entrees)
    assert sorted(lignes) == [("1", "lactose"), ("2", "gelatine"), ("4", "sorbitol")]  # groupe 3 : pas comparé
    lactose = lignes["1", "lactose"]
    # Le mélange compte comme « contient » ; d (incomplet) n'est compté qu'en inconnus
    assert (lactose["membres_connus"], lactose["avec"], lactose["sans"], lactose["inconnus"],
            lactose["statut"]) == (3, 2, 1, 1, "variable")
    gelatine = lignes["2", "gelatine"]
    # Les traces comptent ; la seule version sans est indisponible
    assert (gelatine["avec"], gelatine["sans"], gelatine["sans_disponibles"]) == (2, 1, 0)
    # Déclaré par la seule ANSM : compté « contient », par prudence
    assert (lignes["4", "sorbitol"]["avec"], lignes["4", "sorbitol"]["sans"]) == (1, 1)


def test_tous(entrees):
    classes = lire_parquet(Path(entrees["excipients_classes"])) + [classe("c", "lactose")]
    ecrire_parquet(classes, Path(entrees["excipients_classes"]), COLONNES_CLASSES, tri="cis")
    lactose = comparer(entrees)["1", "lactose"]
    assert (lactose["avec"], lactose["sans"], lactose["statut"]) == (3, 0, "tous")


def test_page_resultats(tmp_path, entrees):
    fichier = Path(resultats(context=dg.build_asset_context(), jeu_ansm=str(tmp_path / "2026-11-10_abcdef12"),
                             **entrees).value)
    assert fichier == tmp_path / "docs" / "resultats.md"
    texte = fichier.read_text(encoding="utf-8")
    assert "Dans 3 groupes de génériques sur 3 (100 %)" in texte
    assert "Dans 2 de ces groupes" in texte  # le groupe 2 n'a pas de version sans disponible
    assert "| Lactose | 1 | 1 | 100 % | 1 |" in texte
    assert "groupe 1, GROUPE 1 : 2 médicament(s) avec, 1 sans" in texte
