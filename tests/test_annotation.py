"""Tests de l'outil d'annotation : tirage de l'échantillon, tableurs, mesure de la précision."""
from pathlib import Path

import pytest
from openpyxl import load_workbook

from excipedia import annotation
from excipedia.annotation import ecrire_tableur, forme, kappa, lire_lot, mesurer, tirer_echantillon
from excipedia.assets.transformation import ecrire_parquet


def test_forme():
    assert forme("OMEPRAZOLE 20 mg, gélule gastro-résistante") == "gelule"
    assert forme("PARACETAMOL 500 mg, comprimé pelliculé") == "comprime"
    assert forme("DUPHALAC 66,5 POUR CENT, solution buvable en flacon") == "liquide"
    assert forme("FOSFOMYCINE 3 g, granulés pour solution buvable en sachet") == "poudre"
    assert forme("XYZ 1 mg, collyre") == "autre"


def test_tirage(monkeypatch):
    monkeypatch.setattr(annotation, "NOMBRE", 30)
    monkeypatch.setattr(annotation, "PIEGES", 6)
    monkeypatch.setattr(annotation, "COMMUNS", 4)
    medicaments = [{"cis": str(i), "strate": f"ansm·{['comprime', 'gelule', 'liquide'][i % 3]}"} for i in range(200)]
    medicaments += [{"cis": "e1", "strate": "ema·autre"}]  # petite strate : au moins 1
    echantillon = tirer_echantillon(medicaments, pieges={str(i) for i in range(0, 200, 10)})
    assert len(echantillon) == 30 and len({m["cis"] for m in echantillon}) == 30
    assert sum(m["piege"] for m in echantillon) == 6
    assert "e1" in {m["cis"] for m in echantillon}
    assert [sum(m["lot"] == l for m in echantillon) for l in ("commun", "A", "B")] == [4, 13, 13]
    assert tirer_echantillon(medicaments, {str(i) for i in range(0, 200, 10)}) == echantillon  # reproductible


def test_kappa():
    assert kappa([(True, True), (False, False)]) == 1.0
    assert kappa([(True, False), (False, True)]) == -1.0
    assert kappa([]) is None


def remplir(fichier: Path, valeurs: dict[str, dict[str, str]]):
    classeur = load_workbook(fichier)
    feuille = classeur["Annotation"]
    entetes = [c.value for c in feuille[1]]
    for ligne in feuille.iter_rows(min_row=2):
        cis = ligne[0].value
        if cis in valeurs:
            for cle, valeur in valeurs[cis].items():
                ligne[entetes.index(cle)].value = valeur
    classeur.save(fichier)


def test_tableur_et_mesure(tmp_path):
    categories = ["lactose", "soja"]
    lignes = [{"cis": c, "denomination": f"MED {c}", "url_rcp": "https://rcp"} for c in "123"]
    textes = {"1": "Lactose", "2": "Lécithine de soja (encre)", "3": "Talc"}
    for lot, cis in (("A", "12"), ("B", "13")):
        ecrire_tableur(tmp_path / f"lot_{lot}.xlsx", [l for l in lignes if l["cis"] in cis], textes, categories)
    assert load_workbook(tmp_path / "lot_A.xlsx")["Annotation"]["D2"].value == "Lactose"

    # 1 : commun, A et B d'accord sur le lactose, en désaccord sur le soja ; 2 : soja en mélange ; 3 : rien
    remplir(tmp_path / "lot_A.xlsx", {"1": {"lactose": "D", "soja": "T", "Fait": "oui"},
                                      "2": {"soja": "m", "Fait": "oui"}})
    remplir(tmp_path / "lot_B.xlsx", {"1": {"lactose": "D", "Fait": "oui"}, "3": {"lactose": None}})  # 3 pas fait
    assert lire_lot(tmp_path / "lot_A.xlsx")["2"] == {"lactose": None, "soja": "melange"}
    assert set(lire_lot(tmp_path / "lot_B.xlsx")) == {"1"}

    (tmp_path / "echantillon.csv").write_text(
        "cis,lot,strate,piege\n1,commun,x,False\n2,A,x,True\n3,B,x,False\n", encoding="utf-8")
    publication = tmp_path / "publication"
    # Excipedia : lactose directe pour 1 (juste), soja directe pour 2 (juste, mais mauvais type), lactose pour 2 (faux +)
    ecrire_parquet([
        {"cis": "1", "categorie": "lactose", "presence": "directe"},
        {"cis": "2", "categorie": "soja", "presence": "directe"},
        {"cis": "2", "categorie": "lactose", "presence": "directe"},
        {"cis": "1", "categorie": "soja", "presence": "ansm_seulement"},  # ne compte pas : pas lu dans la 6.1
    ], publication / "presences.parquet", {"cis": "VARCHAR", "categorie": "VARCHAR", "presence": "VARCHAR"}, tri="cis")
    rapport = mesurer(publication, tmp_path)
    assert "Médicaments annotés : 2 sur 3 (A : 2, B : 1)" in rapport
    assert "| lactose | 1 | 1 | 0 | 50,0 % | 100,0 % | 100,0 % |" in rapport
    assert "| soja | 1 | 0 | 0 | 100,0 % | 100,0 % | 0,0 % |" in rapport
    assert "- 1 · soja : A = trace, B = absent" in rapport
    assert "- 2 · lactose : annoté absent, Excipedia directe" in rapport
    assert (tmp_path / "resultats.md").exists()


def test_ne_jamais_ecraser(tmp_path):
    (tmp_path / "lot_A.xlsx").write_text("déjà annoté")
    with pytest.raises(FileExistsError):
        annotation.tirer(tmp_path, tmp_path)
