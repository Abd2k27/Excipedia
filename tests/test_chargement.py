"""Tests de l'asset publication (fichiers à colonnes fixes) et de l'échantillon exemples/."""
import json
from pathlib import Path

import dagster as dg
import duckdb
import pytest

from excipedia.assets.chargement import REQUETES, publication, publication_coherente
from excipedia.assets.medicaments import (
    COLONNES_EEN, COLONNES_GROUPES, COLONNES_MEDICAMENTS, COLONNES_MEMBRES, chemin_membres,
)
from excipedia.assets.transformation import COLONNES_CLASSES, COLONNES_EXCIPIENTS, ecrire_parquet, lire_parquet
from excipedia.exemples import extraire


@pytest.fixture(autouse=True)
def donnees_temporaires(tmp_path, monkeypatch):
    monkeypatch.setenv("EXCIPEDIA_DATA", str(tmp_path / "data"))


def medicament(cis, source="ansm"):
    return {"cis": cis, "denomination": f"MEDICAMENT {cis}", "titulaire": "LABO", "code_atc": "A02BC01",
            "libelle_atc": "Oméprazole", "procedure": "NATIONALE", "statut_amm": "ACTIVE",
            "disponibilite": "DISPONIBLE", "een": "PRESENTS", "source_composition": source,
            "url_rcp": f"https://rcp/{cis}.html", "date_rcp": "2025-01-01"}


def excipient(cis, ordre, libelle, **autres):
    return {"cis": cis, "source": "ansm", "ordre": ordre, "partie": None, "libelle": libelle,
            "nom_normalise": libelle.lower(), "trace": False, "aucun_excipient": False, "a_verifier": False,
            "suspect": False, "texte_source": libelle, **autres}


@pytest.fixture
def intermediaires(tmp_path) -> dict[str, str]:
    """1 : lactose ; 2 (EMA) : soja dans une encre ; 3 : sans excipient ; 4 : incomplet. Groupes 10 (1, 2, 3), 11 (4)."""
    d = tmp_path / "intermediaire"
    f = {n: d / f"{n}_2026-11-10_abcdef12.parquet" for n in
         ("medicaments", "groupes_generiques", "excipients_bruts", "excipients_classes", "excipients_effet_notoire")}
    ecrire_parquet([medicament("1"), medicament("2", "ema"), medicament("3"), medicament("4", "incomplete")],
                   f["medicaments"], COLONNES_MEDICAMENTS, tri="cis")
    ecrire_parquet([
        {"code_groupe": "10", "libelle": "OMEPRAZOLE 20 mg", "membres_actifs": 3, "references_actives": 1,
         "comparable": True},
        {"code_groupe": "11", "libelle": "OMEPRAZOLE 10 mg", "membres_actifs": 1, "references_actives": 0,
         "comparable": False},
    ], f["groupes_generiques"], COLONNES_GROUPES, tri="code_groupe")
    ecrire_parquet([{"code_groupe": "10", "cis": c, "role": "REFERENCE" if c == "1" else "GENERIQUE"} for c in "123"]
                   + [{"code_groupe": "11", "cis": "4", "role": "GENERIQUE"}],
                   chemin_membres(str(f["groupes_generiques"])), COLONNES_MEMBRES, tri="code_groupe, cis")
    ecrire_parquet([
        excipient("1", 1, "Lactose monohydraté"), excipient("1", 2, "Talc"),
        excipient("2", 1, "Lécithine de soja", contenu_dans="Encre noire"),
        excipient("3", 1, "Aucun", aucun_excipient=True),
    ], f["excipients_bruts"], COLONNES_EXCIPIENTS, tri="cis, ordre")
    ecrire_parquet([
        {"cis": "1", "source": "ansm", "categorie": "lactose", "presence": "directe", "preuve": "nom",
         "libelles": "Lactose monohydraté"},
        {"cis": "2", "source": "ema", "categorie": "soja", "presence": "melange", "preuve": "nom",
         "libelles": "Lécithine de soja"},
    ], f["excipients_classes"], COLONNES_CLASSES, tri="cis")
    ecrire_parquet([{"cis": "1", "code": "26", "libelle": "Lactose", "categorie": "lactose"},
                    {"cis": "4", "code": "26", "libelle": "Lactose", "categorie": "lactose"}],
                   f["excipients_effet_notoire"], COLONNES_EEN, tri="cis")
    return {k: str(v) for k, v in f.items()}


def publier(tmp_path, intermediaires) -> Path:
    resultat = publication(context=dg.build_asset_context(), jeu_ansm=str(tmp_path / "2026-11-10_abcdef12"),
                           **intermediaires)
    return Path(resultat.value)


def colonnes(fichier: Path) -> list[str]:
    with duckdb.connect() as base:
        return [c[0] for c in base.execute(f"DESCRIBE SELECT * FROM '{fichier}'").fetchall()]


def test_fichiers_et_colonnes(tmp_path, intermediaires):
    dossier = publier(tmp_path, intermediaires)
    assert sorted(p.name for p in dossier.iterdir()) == sorted([f"{n}.parquet" for n in REQUETES] + ["meta.json"])
    # Le contrat avec l'outil : ces colonnes, dans cet ordre (docs/donnees-pour-le-site.md).
    assert colonnes(dossier / "medicaments.parquet") == [
        "cis", "denomination", "titulaire", "code_atc", "libelle_atc", "procedure", "disponibilite",
        "source_composition", "sans_excipient", "url_rcp", "date_rcp"]
    assert colonnes(dossier / "presences.parquet") == ["cis", "categorie", "presence", "preuve", "libelles"]
    assert colonnes(dossier / "excipients.parquet") == [
        "cis", "ordre", "partie", "libelle", "numero_e", "precision", "contenu_dans", "trace"]
    assert colonnes(dossier / "categories.parquet") == ["code", "libelle", "note", "ordre"]


def test_contenu(tmp_path, intermediaires):
    dossier = publier(tmp_path, intermediaires)
    medicaments = {m["cis"]: m for m in lire_parquet(dossier / "medicaments.parquet")}
    assert [c for c, m in medicaments.items() if m["sans_excipient"]] == ["3"]
    assert {e["cis"] for e in lire_parquet(dossier / "excipients.parquet")} == {"1", "2"}  # pas la ligne « Aucun »
    categories = lire_parquet(dossier / "categories.parquet")
    assert categories[0]["code"] == "lactose" and len(categories) == 12
    meta = json.loads((dossier / "meta.json").read_text(encoding="utf-8"))
    assert meta["version_format"] == 1 and meta["date_jeu_ansm"] == "2026-11-10"
    assert meta["lignes"]["medicaments"] == 4


def test_republier_remplace(tmp_path, intermediaires):
    dossier = publier(tmp_path, intermediaires)
    (dossier / "ancien.parquet").write_text("x")
    assert not (publier(tmp_path, intermediaires) / "ancien.parquet").exists()


def test_coherence(tmp_path, intermediaires):
    dossier = publier(tmp_path, intermediaires)
    assert publication_coherente(str(dossier)).passed
    # Une catégorie pour un médicament incomplet : l'outil afficherait « contient » sans connaître la 6.1.
    with duckdb.connect() as base:
        base.execute(f"""COPY (SELECT * FROM '{dossier}/presences.parquet' UNION ALL
                              SELECT '4', 'lactose', 'directe', 'nom', 'Lactose')
                         TO '{dossier}/presences2.parquet' (FORMAT parquet)""")
    (dossier / "presences2.parquet").rename(dossier / "presences.parquet")
    controle = publication_coherente(str(dossier))
    assert not controle.passed and controle.metadata["presence_sans_composition"].value == "4"


def test_echantillon(tmp_path, intermediaires, monkeypatch):
    monkeypatch.setattr("excipedia.exemples.GROUPES_IMPOSES", ["10"])
    monkeypatch.setattr("excipedia.exemples.NOMBRE_GROUPES", 1)
    cible = tmp_path / "exemples"
    lignes = extraire(publier(tmp_path, intermediaires), cible)
    # 10 est imposé ; 11 contient le cas « incomplete » mais n'est pas comparable, donc pas ajouté
    assert lignes["groupes"] == 1 and lignes["medicaments"] == 3 and lignes["categories"] == 12
    assert {d["cis"] for d in lire_parquet(cible / "declarations_ansm.parquet")} == {"1"}
    assert publication_coherente(str(cible)).passed
    assert json.loads((cible / "meta.json").read_text(encoding="utf-8"))["groupes_echantillon"] == ["10"]
