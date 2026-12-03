"""Tests de l'asset sections_61 et de son contrôle, sur un faux index de RCP."""
import csv
from pathlib import Path

import dagster as dg
import pytest

from excipedia.assets.transformation import lire_parquet, sections_61, sections_61_trouvees

RCP = """<p><a name="RcpListeExcipients">6.1. Liste des excipients</a></p>
<p>{contenu}</p>
<p><a name="RcpIncompatibilites">6.2. Incompatibilités</a></p>"""


@pytest.fixture(autouse=True)
def donnees_temporaires(tmp_path, monkeypatch):
    monkeypatch.setenv("EXCIPEDIA_DATA", str(tmp_path / "data"))


def faux_index(tmp_path: Path, rcp: dict[str, str | None], version: str = "2026-11-10_abcdef12") -> Path:
    """Index comme celui de rcp_bruts ; une valeur None = médicament sans RCP téléchargé."""
    index = tmp_path / f"index_{version}.csv"
    with index.open("w", encoding="utf-8", newline="") as f:
        ecrivain = csv.DictWriter(f, fieldnames=["cis", "sha256", "chemin", "statut"])
        ecrivain.writeheader()
        for cis, page in rcp.items():
            if page is None:
                ecrivain.writerow({"cis": cis, "sha256": "", "chemin": "", "statut": "sans_rcp"})
                continue
            chemin = tmp_path / "rcp" / f"{cis}.html"
            chemin.parent.mkdir(exist_ok=True)
            chemin.write_text(page, encoding="utf-8")
            ecrivain.writerow({"cis": cis, "sha256": f"sha-{hash(page)}", "chemin": str(chemin), "statut": "present"})
    return index


def lancer(index: Path) -> dg.MaterializeResult:
    return sections_61(context=dg.build_asset_context(), rcp_bruts=str(index))


def test_une_ligne_par_rcp_telecharge(tmp_path):
    resultat = lancer(faux_index(tmp_path, {
        "111": RCP.format(contenu="Talc, mannitol."), "222": "<p>pas de 6.1</p>", "333": None,
    }))
    lignes = {l["cis"]: l for l in lire_parquet(Path(resultat.value))}

    assert set(lignes) == {"111", "222"}  # 333 n'a pas de RCP
    assert lignes["111"]["methode"] == "reperes" and lignes["111"]["texte"] == "Talc, mannitol."
    assert lignes["222"]["methode"] == "introuvable"
    assert Path(resultat.value).name == "sections_61_2026-11-10_abcdef12.parquet"


def test_reprend_les_rcp_inchanges_sans_les_relire(tmp_path):
    lancer(faux_index(tmp_path, {"111": RCP.format(contenu="Talc."), "222": RCP.format(contenu="Lactose.")}))
    (tmp_path / "rcp" / "111.html").unlink()  # le RCP inchangé ne doit plus être lu

    # Nouvelle version du jeu : 111 inchangé (même sha256), 222 modifié.
    index = faux_index(tmp_path, {"222": RCP.format(contenu="Lactose, gélatine.")}, version="2026-11-17_99999999")
    with index.open("a", encoding="utf-8", newline="") as f:
        csv.writer(f).writerow(["111", f"sha-{hash(RCP.format(contenu='Talc.'))}", "/chemin/supprime.html", "present"])
    resultat = lancer(index)

    lignes = {l["cis"]: l["texte"] for l in lire_parquet(Path(resultat.value))}
    assert lignes == {"111": "Talc.", "222": "Lactose, gélatine."}
    assert resultat.metadata["reutilises"] == 1


def test_controle(tmp_path):
    bons = {str(i): RCP.format(contenu="Talc.") for i in range(99)}
    assert sections_61_trouvees(lancer(faux_index(tmp_path, {**bons, "x": "<p>rien</p>"})).value).passed  # 99 %

    controle = sections_61_trouvees(lancer(faux_index(tmp_path, {"a": RCP.format(contenu="Talc."), "b": "<p>rien</p>"})).value)
    assert not controle.passed
    assert controle.metadata["introuvables"].value == "b"


def test_une_nouvelle_version_de_la_methode_relit_tout(tmp_path, monkeypatch):
    index = faux_index(tmp_path, {"111": RCP.format(contenu="Talc.")})
    lancer(index)
    monkeypatch.setattr("excipedia.assets.transformation.VERSION_61", 999)  # on a amélioré le code

    resultat = lancer(index)
    assert resultat.metadata["reutilises"] == 0
    assert lire_parquet(Path(resultat.value))[0]["version"] == 999
