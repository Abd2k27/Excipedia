"""Fonctions de lecture en Python pur (sans Dagster, sans réseau), donc faciles à tester."""
import html
import re

# Texte « doublement encodé » : de l'UTF-8 relu comme du Windows-1252 puis réencodé.
# « é » devient « Ã© », « è » « Ã¨ », l'espace insécable « Â ». Un seul RCP de l'ANSM sur 8 644 en souffrait,
# et il mélangeait ces séquences avec quelques vrais « é » : on répare donc séquence par séquence.
SIGNES_DOUBLE_ENCODAGE = ("Ã©", "Ã¨", "ÂÂ")
# Une lettre de tête (Â, Ã, â…) suivie de 1 ou 2 caractères qui, en Windows-1252, sont des octets 0x80-0xBF.
SUITE_CP1252 = "\u0080-¿ŒœŠšŸŽžƒˆ˜–-›€™"
SEQUENCE_ABIMEE = re.compile(f"[Â-ô][{SUITE_CP1252}]{{1,2}}")


def _octet(caractere: str) -> bytes:
    # Les caractères 0x80-0x9F sont tantôt restés tels quels (lecture Latin-1), tantôt devenus €, ™…
    # (lecture Windows-1252) : on accepte les deux.
    return caractere.encode("latin-1") if ord(caractere) < 256 else caractere.encode("cp1252")


def _reparer_sequence(m: re.Match) -> str:
    try:
        return b"".join(_octet(c) for c in m.group()).decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return m.group()  # pas une séquence abîmée : on n'y touche pas


def decoder_rcp(octets: bytes) -> tuple[str, bool]:
    """Décode un RCP en texte. Renvoie (texte, True si un double encodage a été réparé)."""
    texte = octets.decode("utf-8", errors="replace")
    if not any(signe in texte for signe in SIGNES_DOUBLE_ENCODAGE):
        return texte, False
    texte = SEQUENCE_ABIMEE.sub(_reparer_sequence, texte)
    # Restes isolés dont le 2e octet (0xA0, l'espace insécable) s'est perdu : « Â » était une espace
    # insécable, « Ã » un « à ». Aucune des deux lettres n'existe en français.
    return texte.replace("Â", " ").replace("Ã", "à"), True

# --- Repérer la section 6.1 dans le HTML des RCP de l'ANSM ----------------------------------------
#
# Cas normal : deux ancres posées par l'ANSM encadrent la section,
#   <a name="RcpListeExcipients">6.1. Liste des excipients</a> … <a name="RcpIncompatibilites">6.2. …
# Secours : quand une ancre manque, on cherche le titre lui-même. Les balises peuvent le couper
# en morceaux (« Liste des excipient</a>s »), d'où les ENTRE_DEUX qui les sautent.

ENTRE_DEUX = r"(?:\s|&nbsp;|&#160;|<[^>]+>)*"
TITRE_61 = re.compile(r"6\.1\.?" + ENTRE_DEUX + r"Liste" + ENTRE_DEUX + r"des" + ENTRE_DEUX + r"excipient", re.I)
TITRE_62 = re.compile(r"6\.2\.?" + ENTRE_DEUX + r"Incompatibilit", re.I)


def debut_section(page: str) -> tuple[int, bool] | None:
    """Position juste après le paragraphe du titre 6.1, et True si trouvée par l'ancre (sinon par le titre)."""
    i = page.find('name="RcpListeExcipients"')
    par_ancre = i >= 0
    if not par_ancre:
        m = TITRE_61.search(page)
        if not m:
            return None
        i = m.start()
    fin_titre = page.find("</p>", i)
    return (fin_titre + len("</p>") if fin_titre >= 0 else i), par_ancre


def fin_section(page: str, depart: int) -> tuple[int, bool] | None:
    """Position du début du paragraphe du titre 6.2, et True si trouvée par l'ancre (sinon par le titre)."""
    j = page.find('name="RcpIncompatibilites"', depart)
    par_ancre = j >= 0
    if not par_ancre:
        m = TITRE_62.search(page, depart)
        if not m:
            return None
        j = m.start()
    debut_paragraphe = page.rfind("<p", depart, j)
    return (debut_paragraphe if debut_paragraphe >= 0 else j), par_ancre


# Version de la méthode d'extraction de la 6.1. À augmenter à chaque changement qui modifie les textes
# produits : sections_61 relit alors tous les RCP au lieu de reprendre les textes de la version précédente.
#   1 : première version
#   2 : traduction des caractères de contrôle Windows (apostrophes, « œ », tirets)
VERSION_61 = 2

# Caractères de contrôle 0x80-0x9F : dans les RCP de l'ANSM, ce sont des caractères Windows-1252 mal
# relus (0x92 = ’, 0x9C = œ, 0x96 = –…). Invisibles à l'écran, ils donnaient l'impression d'apostrophes perdues.
CARACTERES_WINDOWS = {
    code: bytes([code]).decode("cp1252") for code in range(0x80, 0xA0) if code not in (0x81, 0x8D, 0x8F, 0x90, 0x9D)
}


def traduire_caracteres_windows(texte: str) -> str:
    return texte.translate(CARACTERES_WINDOWS)


def html_en_lignes(fragment: str) -> list[str]:
    """Texte d'un morceau de HTML : un élément par paragraphe ou <br>, espaces nettoyés.

    Comme dans un navigateur, un retour à la ligne dans le code source n'est qu'une espace :
    seuls les paragraphes et les <br> coupent les lignes.
    """
    fragment = re.sub(r"\s+", " ", fragment)
    fragment = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</div>|</tr>", "\n", fragment)
    fragment = re.sub(r"<[^>]+>", "", fragment)
    texte = traduire_caracteres_windows(html.unescape(fragment)).replace("\xa0", " ")
    return [" ".join(ligne.split()) for ligne in texte.split("\n") if ligne.strip()]


def extraire_61(page: str) -> tuple[str, str]:
    """Renvoie (méthode, texte) de la section 6.1 d'un RCP HTML de l'ANSM.

    méthode : « reperes » (les deux ancres), « titre » (au moins un titre a servi de secours)
    ou « introuvable » (texte vide). Le texte garde une ligne par paragraphe.
    """
    debut = debut_section(page)
    if debut is None:
        return "introuvable", ""
    depart, debut_par_ancre = debut
    fin = fin_section(page, depart)
    if fin is None:
        return "introuvable", ""
    arrivee, fin_par_ancre = fin
    texte = "\n".join(html_en_lignes(page[depart:arrivee]))
    if not texte:
        return "introuvable", ""
    return ("reperes" if debut_par_ancre and fin_par_ancre else "titre"), texte


# --- Découper une section 6.1 en excipients -------------------------------------------------------
#
# On découpe fidèlement, sans rien interpréter : regrouper les variantes d'un même excipient et les
# classer en catégories viendra après. Exemple (MOPRAL) :
#   « Composition de l'enveloppe de la gélule : »          → partie des lignes suivantes
#   « gélatine, encre (contenant de la laque (E 904), de la lécithine de soja (E 322)) »
#       → gélatine ; encre ; laque [E904, dans encre] ; lécithine de soja [E322, dans encre]

TEXTES_AUCUN = {"aucun", "aucun excipient", "sans objet", "néant", "neant", "pas d'excipient", "pas d’excipient"}

# Mots qui signalent un sous-titre désignant une partie du médicament (et non le nom d'un mélange).
MOTS_PARTIE = re.compile(
    r"noyau|pelliculage|pellicule|enrobage|enveloppe|contenu|encre|corps|t[êe]te|comprim[ée]|g[ée]lule|capsule|"
    r"couche|solvant|support|coque|granul|poudre|solution|suspension|sirop|film|microgranule|sph[èe]re|"
    r"composition|excipient|flacon|seringue|ampoule|diluant|lyophilisat|partie|face|rev[êe]tement|mati[èe]re|"
    r"cartouche|stylo|dispositif|patch|matrice|adh[ée]sif|feuillet|opercule|cœur|coeur|pastille",
    re.I,
)

# Sous-titre de partie écrit seul sur sa ligne, sans « : » (« Noyau du comprimé », « Pelliculage »).
# On n'en reconnaît que par leur premier mot, et sans chiffre, pour ne pas prendre « Poudre de cellulose »
# ou « Solution d'hydroxyde de sodium » pour des sous-titres.
SOUS_TITRE_NU = re.compile(
    r"^(?:contenu|noyau|enveloppe|pelliculage|pellicule|enrobage|encre|corps|t[êe]te|coque|composition|"
    r"comprim[ée]s?|g[ée]lules?|capsules?|couche|solvant|rev[êe]tement)\b[^\d()]{0,55}(?:\(([^()]{1,60})\))?$",
    re.I,
)

# Nom d'un mélange du commerce ou d'un produit composé (et non d'une partie du médicament) : ce qui suit sa
# déclaration (« Opadry rose 85F240048 : », « Pelliculage (Opadry QX Marron) », « *Composition de l'arôme : »)
# est sa composition.
MELANGE_NOMME = re.compile(
    r"opadry|opacode|sepifilm|premix|aquapolish|tabcoat|ar[ôo]me|parfum|[ée]lixir|colorant|m[ée]lange|"
    r"contenant$|constitu[ée]e? (?:par|de)$|compos[ée]e? de$",
    re.I,
)
SUFFIXE_COMPOSITION = re.compile(r"\s*(?:contenant|constitu[ée]e? (?:par|de)|compos[ée]e? de)$", re.I)
COMPOSITION_DE = re.compile(
    r"^(?:la\s+)?composition\s+(?:de\s+l[’']\s?|du\s+|de\s+la\s+|des\s+|de\s+|d[’']\s?)(.+)$", re.I
)
NOTE = re.compile(r"^(\*+)\s*")  # « *Composition de l'arôme : … » : la note d'un excipient marqué « arôme* »
ETOILES_EN_FIN = re.compile(r"(\*+)[\s.;,:]*$")


def est_sous_titre_nu(ligne: str) -> bool:
    """Ligne qui n'est qu'un sous-titre de partie sans « : » ; pas de virgule (sinon c'est une liste)."""
    return bool(SOUS_TITRE_NU.match(nettoyer_libelle(ligne))) and not any(c in ligne for c in ",;:")


def melange_declare(avant: str) -> str | None:
    """« Opadry rose 85F240048 » → le mélange ; « Composition de l'arôme caramel » → « arôme caramel » ;
    « Pelliculage du comprimé » → None (une partie du médicament)."""
    m = COMPOSITION_DE.match(avant)
    nom = m.group(1) if m else avant
    if MELANGE_NOMME.search(nom):
        return nettoyer_libelle(SUFFIXE_COMPOSITION.sub("", nom))
    return None


def crochets(ligne: str) -> str:
    """Crochets appariés lus comme des parenthèses (« OPADRY II blanc [hypromellose, …] ») ; un crochet orphelin
    (« … oxyde de fer jaune (E172)]. ») est retiré."""
    if ligne.count("[") == ligne.count("]"):
        return ligne.replace("[", "(").replace("]", ")")
    return ligne.replace("[", " ").replace("]", " ")


def reparer_parentheses(ligne: str) -> str:
    """Parenthèse(s) jamais refermée(s) refermée(s) en fin de ligne
    (« OPADRY II Jaune (alcool polyvinylique, …, talc. » : le RCP a oublié la dernière)."""
    profondeur = profondeur_finale(ligne)
    if profondeur > 0:
        fin = len(ligne.rstrip(" .;,"))
        ligne = ligne[:fin] + ")" * profondeur + ligne[fin:]
    return ligne


NUMERO_E = re.compile(r"^E\s?(\d{3,4}[a-z]?)(?:\s?\(?([ivx]+)\)?)?$", re.I)
NUMERO_E_EN_FIN = re.compile(r"\s*[-–]?\s*\bE\s?(\d{3,4}[a-z]?)$", re.I)
PREFIXES_COMPOSITION = re.compile(
    r"^(?:contenant|contient|compos[ée]e?s? de|constitu[ée]e?s? de|composition\s*:|qui contient|à base de)\s*:?\s*",
    re.I,
)
PREFIXES_TRACE = re.compile(r"^(?:peut contenir|pouvant contenir|contient des traces d[e’'])\s*:?\s*", re.I)
# La même mention, en tête d'un excipient hors parenthèses : « Peut contenir des traces de soja. »,
# « Les arômes contiennent des traces d'éthanol », « traces de sulfites ».
TRACE_EN_TETE = re.compile(
    r"^(?:(?:le comprim[ée]|les ar[ôo]mes)\s+)?(?:peu(?:t|vent)|pouvant)\s+(?:[ée]galement\s+|aussi\s+)?contenir\s+"
    r"(?:des\s+traces\s+)?(?:de\s+la\s+|de\s+l[’']\s?|du\s+|des\s+|de\s+|d[’']\s?)?"
    r"|^(?:les ar[ôo]mes\s+)?contiennent\s+des\s+traces\s+d(?:e\s+|[’']\s?)"
    r"|^traces?\s+d(?:e\s+|[’']\s?)",
    re.I,
)
ARTICLES = re.compile(r"^(?:de la |du |des |de l[’']\s?|d[’']\s?|de |la |le |les |l[’']\s?|une? )", re.I)
# Virgule ou point-virgule qui sépare deux excipients, pas la virgule d'un nombre décimal (« 16,792 mg »).
SEPARATEUR = re.compile(r"[;]|,(?!\d)|(?<!\d),")


def profondeur_finale(texte: str) -> int:
    """Parenthèses ouvertes moins fermées ; négatif dès qu'une fermante arrive sans ouvrante."""
    profondeur = 0
    for c in texte:
        if c == "(":
            profondeur += 1
        elif c == ")":
            profondeur -= 1
            if profondeur < 0:
                return -1
    return profondeur


def couper_hors_parentheses(texte: str, motif: re.Pattern = SEPARATEUR) -> list[str]:
    """Coupe le texte aux séparateurs situés hors de toute parenthèse."""
    morceaux, debut, profondeur = [], 0, 0
    for m in re.finditer(r"[()]|" + motif.pattern, texte):
        if m.group() == "(":
            profondeur += 1
        elif m.group() == ")":
            profondeur = max(0, profondeur - 1)
        elif profondeur == 0:
            morceaux.append(texte[debut:m.start()])
            debut = m.end()
    morceaux.append(texte[debut:])
    return [m.strip() for m in morceaux if m.strip()]


def deux_points_hors_parentheses(ligne: str) -> int:
    """Position du premier « : » hors parenthèses, ou -1. Ignore « (1 : 1) »."""
    profondeur = 0
    for i, c in enumerate(ligne):
        if c == "(":
            profondeur += 1
        elif c == ")":
            profondeur = max(0, profondeur - 1)
        elif c == ":" and profondeur == 0:
            return i
    return -1


def separer_parentheses(item: str) -> tuple[str, list[str]]:
    """« encre (contenant …) noire » → (« encre noire », [« contenant … »]) : groupes de premier niveau."""
    nom, groupes, profondeur, debut = [], [], 0, 0
    for i, c in enumerate(item):
        if c == "(":
            if profondeur == 0:
                debut = i + 1
            profondeur += 1
        elif c == ")" and profondeur > 0:
            profondeur -= 1
            if profondeur == 0:
                groupes.append(item[debut:i].strip())
        elif profondeur == 0:
            nom.append(c)
    return " ".join("".join(nom).split()), groupes


def nettoyer_libelle(texte: str) -> str:
    texte = re.sub(r"^[-–•·*]\s*", "", texte.strip())  # puce en tête
    return texte.strip(" .;,:*").strip()  # « arôme orange* » : l'étoile renvoie à une note


def recoller_lignes(lignes: list[str]) -> list[str]:
    """Recolle une ligne coupée au milieu d'un nom (un <br> mal placé dans le RCP).

    On recolle si la ligne commence par « ( », si la précédente a une parenthèse restée ouverte,
    ou si elle commence par une minuscule alors que la précédente est une liste à virgules non terminée.
    """
    resultat: list[str] = []
    for ligne in lignes:
        if resultat:
            precedente = resultat[-1]
            ouverte = profondeur_finale(precedente) > 0
            suite = ligne.startswith("(") or (
                ligne[:1].islower() and "," in precedente and not precedente.rstrip().endswith((".", ":", ";"))
            )
            if ouverte or (suite and not precedente.rstrip().endswith(":")):
                resultat[-1] = f"{precedente} {ligne}"
                continue
        resultat.append(ligne)
    return resultat


FIN_DE_PHRASE = re.compile(r"\.\s*(?=[A-ZÉÈÀ])")


def separer_phrases(lignes: list[str]) -> list[str]:
    """Coupe une ligne là où un nouveau sous-titre commence après un point, sans retour à la ligne :
    « stéarate de magnésium.Pelliculage du comprimé : hypromellose » → deux lignes.

    On ne coupe que si le morceau qui suit contient « : » (un sous-titre), pour ne pas casser « Ph. Eur. ».
    """
    resultat = []
    for ligne in lignes:
        debut = 0
        for m in FIN_DE_PHRASE.finditer(ligne):
            suite = ligne[m.end():]
            if profondeur_finale(ligne[: m.start()]) == 0 and deux_points_hors_parentheses(suite) > 0:
                resultat.append(ligne[debut: m.start() + 1])
                debut = m.end()
        resultat.append(ligne[debut:])
    return [l.strip() for l in resultat if l.strip()]


def analyser_item(item: str, partie: str, contenu_dans: str, trace: bool) -> list[dict]:
    """Un excipient (et ses composants s'il est un mélange) → une ou plusieurs lignes."""
    source = item
    nom, groupes = separer_parentheses(item)
    numeros, precisions, enfants = [], [], []
    for groupe in groupes:
        sous_numeros = [NUMERO_E.match(p.strip()) for p in couper_hors_parentheses(groupe)]
        if sous_numeros and all(sous_numeros):
            numeros += [f"E{m.group(1).upper()}" + (f"({m.group(2).lower()})" if m.group(2) else "") for m in sous_numeros]
        elif PREFIXES_TRACE.match(groupe):
            enfants.append((PREFIXES_TRACE.sub("", groupe), True))
        elif PREFIXES_COMPOSITION.match(groupe) or len(couper_hors_parentheses(groupe)) > 1:
            enfants.append((PREFIXES_COMPOSITION.sub("", groupe), False))
        else:
            precisions.append(groupe)
    m = NUMERO_E_EN_FIN.search(nom)
    if m and not numeros and len(nom) > m.end() - m.start():
        numeros.append(f"E{m.group(1).upper()}")
        nom = nom[: m.start()]
    libelle = nettoyer_libelle(nom)
    lignes = [{
        "partie": partie, "libelle": libelle, "numero_e": ";".join(numeros) or None,
        "precision": "; ".join(precisions) or None, "contenu_dans": contenu_dans or None,
        "trace": trace, "a_verifier": False, "aucun_excipient": False, "texte_source": source,
    }]
    if not libelle and enfants:  # « (hypromellose, talc) » seul : on garde les composants, sans ligne vide
        lignes, libelle = [], contenu_dans
    for texte_enfants, est_trace in enfants:
        for morceau in couper_hors_parentheses(texte_enfants):
            morceau = ARTICLES.sub("", PREFIXES_TRACE.sub("", morceau.strip()))
            if nettoyer_libelle(morceau):
                lignes += analyser_item(morceau, partie, libelle, trace or est_trace)
    return lignes


def decouper_61(texte: str) -> list[dict]:
    """Découpe le texte d'une section 6.1 en lignes d'excipients, dans l'ordre du RCP.

    Chaque ligne : partie, libelle, numero_e, precision, contenu_dans, trace, a_verifier,
    aucun_excipient, texte_source. « Aucun » / « Sans objet » donne une seule ligne aucun_excipient.
    """
    if nettoyer_libelle(texte).lower() in TEXTES_AUCUN:
        return [{"partie": None, "libelle": "", "numero_e": None, "precision": None, "contenu_dans": None,
                 "trace": False, "a_verifier": False, "aucun_excipient": True, "texte_source": texte}]

    resultat: list[dict] = []
    partie, melange = None, ""  # melange : le mélange dont les lignes suivantes donnent la composition
    notes: dict[str, tuple[str | None, str]] = {}  # « * » → (partie, libellé) de l'excipient qui y renvoie
    lignes = [l.strip() for l in texte.split("\n") if l.strip()]
    lignes = separer_phrases(recoller_lignes([crochets(l) for l in lignes]))
    for n, ligne in enumerate(lignes):
        # « Pelliculage » seul sur sa ligne, suivi d'autres lignes : un sous-titre. En dernière ligne, c'est
        # un excipient (« Encre d'impression »). « Pelliculage (Opadry QX Marron) » : la suite est l'Opadry.
        if n < len(lignes) - 1 and est_sous_titre_nu(ligne):
            sous_titre = SOUS_TITRE_NU.match(nettoyer_libelle(ligne))
            nom_melange = sous_titre.group(1) and melange_declare(sous_titre.group(1))
            partie = nettoyer_libelle(ligne[: ligne.index("(")] if nom_melange else ligne)
            melange = nom_melange or ""
            if melange:
                resultat += analyser_item(melange, partie, "", False)
            continue
        # « *Composition de l'arôme : … » ou « * Glycérol, … » : la composition de l'excipient marqué « * ».
        note = NOTE.match(ligne)
        parent_note = None
        if note and (note.group(1) in notes or "*" in notes):
            partie_note, parent_note = notes.get(note.group(1)) or notes["*"]
            ligne = ligne[note.end():]
        ligne = reparer_parentheses(ligne)
        if profondeur_finale(ligne) != 0:  # parenthèses déséquilibrées : on garde la ligne entière
            resultat.append({"partie": partie, "libelle": nettoyer_libelle(ligne), "numero_e": None,
                             "precision": None, "contenu_dans": None, "trace": False, "a_verifier": True,
                             "aucun_excipient": False, "texte_source": ligne})
            continue
        contenu, parent = ligne, parent_note or ""
        # Jusqu'à deux « : » : « Pelliculage : Opadry jaune : hypromellose, talc ».
        for _ in range(2):
            i = deux_points_hors_parentheses(contenu)
            if i < 0:
                break
            avant, apres = nettoyer_libelle(contenu[:i]), contenu[i + 1:].strip()
            if parent_note:  # « *Encre noire pour impression : … » : le nom est déjà connu
                if len(avant) <= 80 and "," not in avant:
                    contenu = apres
                break
            declare = melange_declare(avant) if len(avant) <= 80 else None
            if not apres and len(avant) <= 80 and not parent:  # titre seul sur sa ligne
                sous_titre = SOUS_TITRE_NU.match(avant)
                if sous_titre and sous_titre.group(1) and melange_declare(sous_titre.group(1)):
                    # « Pelliculage (Opadry II rose) : » puis la composition de l'Opadry
                    partie = nettoyer_libelle(avant[: avant.index("(")])
                    declare = melange_declare(sous_titre.group(1))
                if declare:  # « Opadry rose 85F240048 : » puis sa composition, ligne à ligne
                    resultat += analyser_item(declare, partie, "", False)
                    melange = declare
                else:
                    partie, melange = avant, ""
                contenu = ""
                break
            if not avant or len(avant) > 80 or "," in avant:
                break
            sous_titre = SOUS_TITRE_NU.match(avant)
            if declare and COMPOSITION_DE.match(avant):  # « Composition de l'arôme caramel : vanilline, … »
                contenu, parent = apres, declare
            elif sous_titre and sous_titre.group(1) and melange_declare(sous_titre.group(1)) and not parent:
                # « Pelliculage (Opadry AMB blanc OY-B-28920) : hypromellose, … »
                partie = nettoyer_libelle(avant[: avant.index("(")])
                parent = melange_declare(sous_titre.group(1))
                resultat += analyser_item(parent, partie, "", False)
                contenu, melange = apres, ""
            elif MOTS_PARTIE.search(avant) and not parent and not declare:  # « Pelliculage : … » : sous-titre
                partie, melange, contenu = avant, "", apres
            else:  # « Opadry II rouge 85G35208 : … » : un mélange suivi de sa composition
                resultat += analyser_item(avant, partie, parent, False)
                contenu, parent = apres, avant
        if not contenu:
            continue
        parent = parent or melange
        for item in couper_hors_parentheses(contenu):
            if nettoyer_libelle(item).lower() in TEXTES_AUCUN or not nettoyer_libelle(item):
                continue
            item = ARTICLES.sub("", item) if parent else item
            trace = TRACE_EN_TETE.match(item)
            if trace and item[trace.end():].strip():
                item = item[trace.end():]
            lignes_item = analyser_item(item, partie_note if parent_note else partie, parent, bool(trace))
            etoiles = ETOILES_EN_FIN.search(separer_parentheses(item)[0])
            if etoiles and lignes_item:
                notes[etoiles.group(1)] = (lignes_item[0]["partie"], lignes_item[0]["libelle"])
                notes.setdefault("*", notes[etoiles.group(1)])
            resultat += lignes_item
    return resultat


def libelle_suspect(ligne: dict) -> bool:
    """Libellé qui ressemble à un découpage raté : à examiner à la main."""
    if ligne["aucun_excipient"]:
        return False
    libelle = ligne["libelle"]
    return (ligne["a_verifier"] or not libelle or len(libelle) > 80 or ":" in libelle
            or "(" in libelle or ")" in libelle)
