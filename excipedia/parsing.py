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


def html_en_lignes(fragment: str) -> list[str]:
    """Texte d'un morceau de HTML : un élément par paragraphe ou <br>, espaces nettoyés.

    Comme dans un navigateur, un retour à la ligne dans le code source n'est qu'une espace :
    seuls les paragraphes et les <br> coupent les lignes.
    """
    fragment = re.sub(r"\s+", " ", fragment)
    fragment = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</div>|</tr>", "\n", fragment)
    fragment = re.sub(r"<[^>]+>", "", fragment)
    texte = html.unescape(fragment).replace("\xa0", " ")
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
