"""Tests de la lecture de la section 6.1, sur des morceaux de HTML calqués sur de vrais RCP de l'ANSM."""
from excipedia.parsing import decoder_rcp, decouper_61, extraire_61, html_en_lignes, libelle_suspect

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


def test_traduit_les_caracteres_windows_invisibles():
    # Dans 1 562 sections 6.1, l'apostrophe est le caractère de contrôle 0x92 (invisible), « œ » est 0x9C.
    assert html_en_lignes("<p>copolymère d\x92acrylate, lysozyme d\x92\x9cuf</p>") == ["copolymère d’acrylate, lysozyme d’œuf"]


# --- Découpage en excipients ----------------------------------------------------------------------


def resume(texte: str) -> list[tuple]:
    """(partie, libelle, numero_e, contenu_dans, trace) de chaque ligne, pour des comparaisons lisibles."""
    return [(l["partie"], l["libelle"], l["numero_e"], l["contenu_dans"], l["trace"]) for l in decouper_61(texte)]


def test_liste_a_virgules_et_numeros_e():
    assert resume("Talc, dioxyde de titane (E 171), oxyde de fer jaune (E172), stéarate de magnésium.") == [
        (None, "Talc", None, None, False),
        (None, "dioxyde de titane", "E171", None, False),
        (None, "oxyde de fer jaune", "E172", None, False),
        (None, "stéarate de magnésium", None, None, False),
    ]


def test_un_excipient_par_ligne_avec_puces():
    assert [l["libelle"] for l in decouper_61("- Mannitol\n- Povidone K30\n• Talc")] == ["Mannitol", "Povidone K30", "Talc"]


def test_sous_titres_seuls_ou_en_tete_de_ligne():
    texte = "Noyau du comprimé :\nLactose, talc.\nPelliculage : hypromellose, macrogol 400."
    assert [(l["partie"], l["libelle"]) for l in decouper_61(texte)] == [
        ("Noyau du comprimé", "Lactose"), ("Noyau du comprimé", "talc"),
        ("Pelliculage", "hypromellose"), ("Pelliculage", "macrogol 400"),
    ]


def test_ouvre_les_melanges_et_garde_les_allergenes_caches():
    # L'encre de MOPRAL : la lécithine de soja n'apparaît qu'entre parenthèses, deux niveaux plus bas.
    texte = "gélatine, encre (contenant de la laque (E 904), de l’antimousse à base de silicone,de la lécithine de soja (E 322))"
    assert resume(texte) == [
        (None, "gélatine", None, None, False),
        (None, "encre", None, None, False),
        (None, "laque", "E904", "encre", False),
        (None, "antimousse à base de silicone", None, "encre", False),
        (None, "lécithine de soja", "E322", "encre", False),
    ]


def test_melange_annonce_par_deux_points():
    assert resume("Pelliculage : Opadry II rouge 85G35208 : hypromellose, talc") == [
        ("Pelliculage", "Opadry II rouge 85G35208", None, None, False),
        ("Pelliculage", "hypromellose", None, "Opadry II rouge 85G35208", False),
        ("Pelliculage", "talc", None, "Opadry II rouge 85G35208", False),
    ]


def test_trace_peut_contenir():
    assert resume("Lactose (pouvant contenir des protéines de lait)")[1] == (None, "protéines de lait", None, "Lactose", True)


def test_precisions_et_virgule_decimale():
    lignes = decouper_61("lactose (16,792 mg/gélule), hydroxyde de sodium (pour ajustement du pH), povidone (K-30)")
    assert [(l["libelle"], l["precision"]) for l in lignes] == [
        ("lactose", "16,792 mg/gélule"), ("hydroxyde de sodium", "pour ajustement du pH"), ("povidone", "K-30"),
    ]


def test_deux_points_entre_parentheses_n_est_pas_un_sous_titre():
    # MOPRAL : un <br> coupe le nom en deux ; « (1 : 1) » n'est pas un sous-titre.
    lignes = decouper_61("lactose anhydre, copolymère d’acrylate d’éthyle\n(1 : 1) dispersion 30%, mannitol.")
    assert [(l["partie"], l["libelle"]) for l in lignes] == [
        (None, "lactose anhydre"), (None, "copolymère d’acrylate d’éthyle dispersion 30%"), (None, "mannitol"),
    ]


def test_ne_coupe_pas_sur_et():
    assert [l["libelle"] for l in decouper_61("copolymère d’acide méthacrylique et d’acrylate d’éthyle, talc")] == [
        "copolymère d’acide méthacrylique et d’acrylate d’éthyle", "talc",
    ]


def test_sous_titre_colle_apres_un_point():
    lignes = decouper_61("stéarate de magnésium.Pelliculage du comprimé : hypromellose")
    assert [(l["partie"], l["libelle"]) for l in lignes] == [(None, "stéarate de magnésium"), ("Pelliculage du comprimé", "hypromellose")]


def test_aucun_excipient():
    (ligne,) = decouper_61("Sans objet.")
    assert ligne["aucun_excipient"] and not libelle_suspect(ligne)


def test_parentheses_desequilibrees_a_verifier():
    (ligne,) = decouper_61("Opadry jaune (hypromellose, talc")
    assert ligne["a_verifier"] and libelle_suspect(ligne)


def test_sous_titre_sans_deux_points_seul_sur_sa_ligne():
    lignes = decouper_61("Noyau du comprimé\nLactose, talc.\nPelliculage\nHypromellose\nEncre d'impression")
    assert [(l["partie"], l["libelle"]) for l in lignes] == [
        ("Noyau du comprimé", "Lactose"), ("Noyau du comprimé", "talc"),
        ("Pelliculage", "Hypromellose"),
        ("Pelliculage", "Encre d'impression"),  # en dernière ligne : un excipient, pas un sous-titre
    ]
    # « Solution d'hydroxyde de sodium » ou « Poudre de cellulose » ne sont pas des sous-titres.
    assert [l["libelle"] for l in decouper_61("Poudre de cellulose\nTalc")] == ["Poudre de cellulose", "Talc"]


def test_trace_en_tete_d_excipient():
    lignes = decouper_61("Talc.\nPeut contenir des traces de soja.\nLes arômes contiennent des traces d’éthanol")
    assert [(l["libelle"], l["trace"]) for l in lignes] == [("Talc", False), ("soja", True), ("éthanol", True)]
