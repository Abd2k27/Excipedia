"""Tests de la lecture des RCP de l'EMA : normaliser les noms, relier un CIS au bon RCP et au bon morceau de 6.1."""
from excipedia.parsing_ema import (
    choisir_rcp,
    dosages,
    etendre,
    forme,
    normaliser,
    rcps_du_pdf,
    section_61,
    texte_pour,
)

# Texte d'un PDF de l'EMA, réduit à l'essentiel : un RCP pour deux dosages dont la 6.1 est découpée par dosage,
# avec les sous-titres de dosage mêlés aux parties (comme Revlimid), un numéro de page au milieu.
PDF_REVLIMID = """ANNEXE I
RÉSUMÉ DES CARACTÉRISTIQUES DU PRODUIT
1. DÉNOMINATION DU MÉDICAMENT
Revlimid 2,5 mg gélules
Revlimid 15 mg gélules
2. COMPOSITION QUALITATIVE ET QUANTITATIVE
Chaque gélule contient 2,5 mg de lénalidomide.
6.1 Liste des excipients
Contenu des gélules
Lactose anhydre
12
Enveloppe des gélules :
Revlimid 2,5 mg gélules
Gélatine
Revlimid 15 mg gélules
Gélatine
Carmin indigo (E132)
Encre d'impression :
Gomme laque
6.2 Incompatibilités
Sans objet.
ANNEXE II
FABRICANT
6.1 Liste des excipients
Ceci n'est pas dans l'Annexe I.
"""


def test_normaliser():
    assert normaliser("TADALAFIL MYLAN 2,5 mg, comprimés pelliculés") == "tadalafil mylan 2.5 mg comprime pellicule"
    assert normaliser("Metformine 1 000 mg") == "metformine 1000 mg"
    assert normaliser("Aprovel 75 µg") == "aprovel 75 microgramme"
    assert dosages(normaliser("Aprovel 75 µg, 1 000 unités")) == ("75microgramme", "1000unite")


def test_dosages_et_listes():
    assert dosages(normaliser("Xigduo 5 mg/850 mg comprimés")) == ("5mg/850mg",)
    assert dosages(normaliser("Xarelto 15 mg + 20 mg")) == ("15mg", "20mg")
    liste = etendre(dosages(normaliser("Pregabaline Sandoz 12,5/25/50/75 mg gélules")))
    assert {"12.5mg", "25mg", "50mg", "75mg"} <= liste


def test_forme():
    assert forme(normaliser("Xarelto 20 mg, comprimés pelliculés")) == "comprime pellicule"
    assert forme(normaliser("Orfadin gélule 5 mg")) == "gelule"  # dosage à la fin


def test_rcps_du_pdf_s_arrete_a_l_annexe_2():
    rcps = rcps_du_pdf(PDF_REVLIMID)
    assert len(rcps) == 1
    assert rcps[0]["noms"] == ["revlimid 2.5 mg gelule", "revlimid 15 mg gelule"]
    assert "12" not in rcps[0]["texte_61"].split("\n")  # numéro de page retiré
    assert "Contenu des gélules :" in rcps[0]["texte_61"]  # « : » ajouté au sous-titre de partie
    assert "Annexe I" not in rcps[0]["texte_61"]


def test_section_61_absente():
    assert section_61("1. DÉNOMINATION\nRien ici\n") == ""


def test_le_bon_morceau_de_la_6_1():
    rcps = rcps_du_pdf(PDF_REVLIMID)
    methode, texte = texte_pour("REVLIMID 15 mg, gélule", rcps)
    assert methode == "rcp_unique+sous_bloc"
    assert texte.split("\n") == [
        "Contenu des gélules :", "Lactose anhydre",
        "Enveloppe des gélules :", "Gélatine", "Carmin indigo (E132)",  # seulement la zone 15 mg
        "Encre d'impression :", "Gomme laque",  # partie suivante : de nouveau commune
    ]
    _, texte = texte_pour("REVLIMID 2,5 mg, gélule", rcps)
    assert "Carmin indigo (E132)" not in texte and "Gélatine" in texte

    # Un dosage dont aucun sous-titre ne parle : on ne devine pas.
    assert texte_pour("REVLIMID 5 mg, gélule", rcps) == ("non_rattache", "")


XARELTO = [
    {"noms": [normaliser("Xarelto 15 mg comprimés pelliculés")], "texte_61": "A"},
    {"noms": [normaliser("Xarelto 20 mg comprimés pelliculés")], "texte_61": "B"},
    {"noms": [normaliser(n) for n in ("Xarelto 15 mg comprimés pelliculés", "Xarelto 20 mg comprimés pelliculés",
                                      "Boîte d'initiation")], "texte_61": "C"},
]


def test_choisir_rcp():
    assert choisir_rcp("N'importe quoi", XARELTO[:1]) == ("rcp_unique", 0)
    # Le RCP simple, pas la boîte d'initiation qui répète le même nom.
    assert choisir_rcp("XARELTO 15 mg, comprimé pelliculé", XARELTO) == ("nom_exact", 0)
    assert choisir_rcp("RIVAROXABAN XARELTO 20 mg, comprimé pelliculé", XARELTO) == ("dosage_forme", 1)
    assert choisir_rcp("XARELTO 15 mg + 20 mg, comprimé pelliculé", XARELTO) == ("dosage_forme", 2)
    # Dosage inconnu et deux RCP de même forme : on ne choisit pas.
    assert choisir_rcp("XARELTO 10 mg, comprimé pelliculé", XARELTO) == ("non_rattache", None)


def test_rcp_sans_6_1():
    assert texte_pour("X", [{"noms": ["x"], "texte_61": ""}]) == ("sans_61", "")
