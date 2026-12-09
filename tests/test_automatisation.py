"""Tests de l'automatisation : résumé, notes de Release, ménage de data/brut/."""
import csv
import json
from pathlib import Path

from excipedia.automatisation import bloquants, date_en_clair, menage, notes_release, resultat_cle, resume

EVALS = [
    {"asset": "publication", "nom": "publication_coherente", "passe": True, "severite": "ERROR"},
    {"asset": "publication", "nom": "publication_stable", "passe": False, "severite": "WARN"},
    {"asset": "rcp_bruts", "nom": "rcp_bruts_echecs", "passe": False, "severite": "ERROR"},
]
CLE = "**Dans 633 groupes de génériques sur 1406 (45 %), changer de générique…**"


def test_date_en_clair():
    assert date_en_clair("2026-12-02") == "2 décembre 2026"
    assert date_en_clair("2027-01-01") == "1er janvier 2027"


def test_resume():
    assert [e["nom"] for e in bloquants(EVALS)] == ["rcp_bruts_echecs"]
    texte = resume("2026-12-02_49790f11", True, EVALS, CLE)
    assert "passage échoué" in texte  # une erreur bloque, même si toutes les étapes ont tourné
    assert "1 passés sur 3" in texte and "- publication_stable (publication)" in texte
    assert "passage réussi" in resume("x", True, EVALS[:2], None)


def test_resultat_cle(tmp_path):
    fichier = tmp_path / "resultats.md"
    assert resultat_cle(fichier) is None
    fichier.write_text(f"# Titre\n\n{CLE}\n", encoding="utf-8")
    assert resultat_cle(fichier) == CLE


def test_notes_release(tmp_path):
    (tmp_path / "meta.json").write_text(json.dumps({"lignes": {"medicaments": 9627, "groupes": 1613}}))
    notes = notes_release("2026-12-02_49790f11", EVALS[:2], CLE, tmp_path)
    assert notes.startswith("Données du jeu ANSM du 2 décembre 2026 (`2026-12-02_49790f11`)")
    assert "Dans 633 groupes" in notes and "**Dans" not in notes
    assert "medicaments 9627, groupes 1613" in notes
    assert "- publication_stable (publication)" in notes
    assert "Avertissement" in notes  # le texte fixe de docs/notes-release.md suit


def ecrire_index(fichier: Path, chemins: list[Path]) -> Path:
    fichier.parent.mkdir(parents=True, exist_ok=True)
    with fichier.open("w", encoding="utf-8", newline="") as f:
        ecrivain = csv.DictWriter(f, fieldnames=["cis", "chemin"])
        ecrivain.writeheader()
        ecrivain.writerows([{"cis": str(i), "chemin": str(c)} for i, c in enumerate(chemins)] + [{"cis": "x", "chemin": ""}])
    return fichier


def fichier(chemin: Path) -> Path:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text("x")
    return chemin


def test_menage(tmp_path):
    brut = tmp_path / "brut"
    jeux = [brut / "ansm" / v for v in ("2026-10-01_aaaa", "2026-11-10_bbbb", "2026-12-02_cccc")]
    for jeu in jeux:
        fichier(jeu / "extrait" / "data.csv")
    rcp_garde, rcp_vieux = fichier(brut / "rcp" / "1" / "neuf.html"), fichier(brut / "rcp" / "1" / "vieux.html")
    rcp_orphelin = fichier(brut / "rcp" / "2" / "retire.html")
    pdf_garde, pdf_vieux = fichier(brut / "ema" / "rcp" / "E1" / "b.pdf"), fichier(brut / "ema" / "rcp" / "E2" / "a.pdf")
    index_rcp = ecrire_index(brut / "rcp" / "index_2026-12-02_cccc.csv", [rcp_garde])
    vieil_index = ecrire_index(brut / "rcp" / "index_2026-11-10_bbbb.csv", [rcp_vieux])
    index_ema = ecrire_index(brut / "ema" / "index_2026-12-02_cccc_T2.csv", [pdf_garde])
    documents, vieux_documents = fichier(brut / "ema" / "documents" / "T2.json"), fichier(brut / "ema" / "documents" / "T1.json")

    supprimes = menage(brut, jeux[-1], index_rcp, index_ema, documents)

    assert supprimes == {"jeux_ansm": 1, "rcp": 2, "pdf_ema": 1, "index": 1, "documents_ema": 1}
    assert [p.name for p in sorted((brut / "ansm").iterdir())] == ["2026-11-10_bbbb", "2026-12-02_cccc"]
    assert rcp_garde.exists() and pdf_garde.exists() and documents.exists() and index_rcp.exists()
    assert not any(p.exists() for p in (rcp_vieux, rcp_orphelin, pdf_vieux, vieil_index, vieux_documents))
    assert not (brut / "rcp" / "2").exists() and not (brut / "ema" / "rcp" / "E2").exists()  # dossiers vides retirés
