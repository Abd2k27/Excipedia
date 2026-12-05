"""Tests de la normalisation des noms et du classement dans categories.yaml (le vrai fichier)."""
import pytest

from excipedia.classement import charger_categories, classer, normaliser_nom, numeros_e

CATEGORIES = charger_categories()


def categories(libelle: str, precision: str | None = None, numero_e: str | None = None) -> dict[str, str]:
    ligne = {"nom_normalise": normaliser_nom(libelle), "precision": precision, "numero_e": numero_e}
    return classer(ligne, CATEGORIES)[0]


def a_revoir(libelle: str) -> list[str]:
    return classer({"nom_normalise": normaliser_nom(libelle)}, CATEGORIES)[1]


def test_le_fichier_contient_les_12_categories():
    assert len(CATEGORIES) == 12 and all(c.motifs and c.racines for c in CATEGORIES)


def test_normaliser_nom():
    assert normaliser_nom("− Dioxide de titane ]") == "dioxyde de titane"
    assert normaliser_nom("Lactose monohydrate*") == "lactose monohydraté"
    assert normaliser_nom("Éthanol à 96 pour cent") == "éthanol à 96 %"
    assert normaliser_nom("Huile d’arachide)") == "huile d'arachide"
    assert normaliser_nom("Nom inconnu (xyz)") == "nom inconnu (xyz)"  # rien n'est deviné


def test_numeros_e():
    assert numeros_e("E160A(ii);E171", "") == {"E160", "E171"}
    assert numeros_e(None, "talc, dioxyde de titane (e 171)") == {"E171"}


@pytest.mark.parametrize("libelle", [
    "Éthanol à 96 %", "Alcool déshydraté", "alcool", "Alcool éthylique à 95°", "Alcoolat de cerise",
    "Alcool SDA 35A", "notamment du propylène glycol et de l'alcool",
])
def test_ethanol(libelle):
    assert "ethanol" in categories(libelle)


@pytest.mark.parametrize("libelle", [
    "Alcool polyvinylique", "alcool polyvinilique partiellement hydrolysé", "Poly-alcool vinylque",
    "Alcool benzylique", "Alcool cétostéarylique", "isopropyl alcool", "Phénoxyéthanol", "Triéthanolamine",
    "Méthanol", "Esters d'alcools gras",
])
def test_pas_ethanol(libelle):
    assert "ethanol" not in categories(libelle)


def test_un_alcool_inconnu_est_a_revoir_et_non_classe():
    assert "ethanol" not in categories("Alcool cétéarylique")
    assert a_revoir("Alcool cétéarylique") == ["ethanol"]


def test_pieges_des_autres_categories():
    assert "saccharose" in categories("Sphères de sucres")
    assert "saccharose" not in categories("Saccharine sodique")
    assert "saccharose" not in categories("Stéarate de saccharose")
    assert "lactose" not in categories("Galactose")
    assert "gelatine" not in categories("Amidon de maïs prégélatinisé")
    assert "sorbitol" not in categories("Anhydrides de sorbitol")
    assert "ble" in categories("Amidon de blé") and "ble" not in categories("Amidon", precision="sans gluten")
    assert "colorants_azoiques" not in categories("Jaune de quinoléine", numero_e="E104")


def test_la_precision_compte():
    assert categories("Lécithine", precision="de soja") == {"soja": "nom"}
    assert categories("Lécithine") == {}  # origine inconnue : on ne devine pas


def test_preuve_par_numero_e_seul():
    assert categories("Jaune orangé S", numero_e="E110") == {"colorants_azoiques": "nom"}
    # Le RCP se contredit : classé par précaution, mais la preuve le dit.
    assert categories("Oxyde de fer rouge", numero_e="E110") == {"colorants_azoiques": "numero_e"}


@pytest.mark.parametrize("libelle, attendu", [
    ("Colorant(s) azoïque(s)", "colorants_azoiques"),
    ("Laque nouvelle rouge coccine", "colorants_azoiques"),
    ("laque rouge nouvelle coccine", "colorants_azoiques"),
    ("Lacotse monohydraté", "lactose"),
    ("distillat de rhum", "ethanol"),
    ("Noir brillant (E151)", "colorants_azoiques"),
    ("Huile d'arachide raffinée", "arachide"),
    ("Polydextrose (glucose + sorbitol)", "sorbitol"),
])
def test_libelles_de_l_ansm(libelle, attendu):
    """Les libellés de la table « excipient_effet_notoire » passent par le même classement que la 6.1."""
    assert attendu in categories(libelle)


@pytest.mark.parametrize("libelle", ["Epilactose", "Acide parahydroxybenzoïque", "Alcool phénoxyéthylique",
                                     "Alcool cétylstéarylique et éther cétostéarylique de macrogol"])
def test_libelles_de_l_ansm_non_classes_et_pas_a_revoir(libelle):
    assert not categories(libelle) and not a_revoir(libelle)
