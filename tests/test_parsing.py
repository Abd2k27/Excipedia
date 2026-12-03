"""Tests de la lecture de la section 6.1, sur des morceaux de HTML calqués sur de vrais RCP de l'ANSM."""
from excipedia.parsing import decoder_rcp, extraire_61, html_en_lignes

# Forme habituelle (MOPRAL 20 mg, CIS 64103828) : ancres, sous-titres soulignés, <br> au milieu d'une liste.
MOPRAL = """
<p class="AmmAnnexeTitre1"><a name="RcpDonneesPharmaceutiques">6. DONNEES PHARMACEUTIQUES</a></p>
<p class="AmmAnnexeTitre2"><a name="RcpListeExcipients">6.1. Liste des excipients</a></p>
<p class=AmmCorpsTexte><a name="_Toc142278937"><u>Contenu : </u></a></p>
<p class=AmmCorpsTexte>Lactose anhydre, acide méthacrylique - copolymère dacrylate déthyle <br> (1 : 1) dispersion 30%,
mannitol.</p>
<p class=AmmCorpsTexte><u>Composition de lenveloppe de la gélule : </u></p>
<p class=AmmCorpsTexte>Gélatine, encre (contenant de la laque (E 904), de la lécithine de soja (E 322)).</p>
<p class="AmmAnnexeTitre2"><a name="RcpIncompatibilites">6.2. Incompatibilités</a></p>
<p class=AmmCorpsTexte>Sans objet.</p>
"""

# Ancre de début absente, titre coupé par une balise (« excipient</a>s ») : CIS 60184188.
SANS_ANCRE_DE_DEBUT = """
<p class=AmmAnnexeTitre2><a name="_Toc142278936">6.1. Liste des excipient</a>s </p>
<p class=AmmCorpsTexte><a name="_Toc142278937">Povidone K90, talc, phtalate d&#39;éthyle.</a></p>
<p class="AmmAnnexeTitre2"><a name="RcpIncompatibilites">6.2. Incompatibilités</a></p>
"""

# Aucune ancre, espaces insécables dans les titres.
SANS_ANCRE = """
<p>Pour la liste complète des excipients, voir rubrique 6.1.</p>
<p class=AmmAnnexeTitre2>6.1.&nbsp;&nbsp;Liste des excipients</p>
<p>Mannitol.</p>
<p class=AmmAnnexeTitre2>6.2.&nbsp;Incompatibilités</p>
"""


def test_forme_habituelle_garde_une_ligne_par_paragraphe():
    methode, texte = extraire_61(MOPRAL)
    assert methode == "reperes"
    assert texte.split("\n") == [
        "Contenu :",
        "Lactose anhydre, acide méthacrylique - copolymère dacrylate déthyle",
        "(1 : 1) dispersion 30%, mannitol.",
        "Composition de lenveloppe de la gélule :",
        "Gélatine, encre (contenant de la laque (E 904), de la lécithine de soja (E 322)).",
    ]


def test_secours_par_le_titre_quand_l_ancre_manque():
    assert extraire_61(SANS_ANCRE_DE_DEBUT) == ("titre", "Povidone K90, talc, phtalate d'éthyle.")


def test_secours_sans_aucune_ancre_et_ignore_le_renvoi_de_la_rubrique_2():
    # « voir rubrique 6.1. » n'est pas suivi de « Liste des excipients » : ce n'est pas le titre.
    assert extraire_61(SANS_ANCRE) == ("titre", "Mannitol.")


def test_introuvable():
    assert extraire_61("<p>4.1. Indications thérapeutiques</p>") == ("introuvable", "")


def test_html_en_lignes_nettoie_espaces_et_entites():
    # Le retour à la ligne du code source n'est qu'une espace ; le <br> coupe la ligne.
    assert html_en_lignes("<p>Talc&nbsp;;   amidon\r\n de maïs<br>eau</p><p> </p>") == ["Talc ; amidon de maïs", "eau"]


# --- Encodage -------------------------------------------------------------------------------------


def test_texte_normal_non_modifie():
    octets = "Gélatine, l’enveloppe, à libération prolongée".encode("utf-8")
    assert decoder_rcp(octets) == ("Gélatine, l’enveloppe, à libération prolongée", False)


def test_repare_un_double_encodage_melange():
    # Comme le RCP 61018059 : accents abîmés (« Ã© »), apostrophe abîmée sur deux tables de caractères,
    # espaces insécables réduites à « Â », et quelques vrais « é » au milieu.
    abime = "6.1.ÂÂÂ Liste des excipients : lactose monohydratÃ©, lâ\x80\x99enveloppe, déjà bon"
    texte, repare = decoder_rcp(abime.encode("utf-8"))
    assert repare
    assert texte == "6.1.    Liste des excipients : lactose monohydraté, l’enveloppe, déjà bon"
