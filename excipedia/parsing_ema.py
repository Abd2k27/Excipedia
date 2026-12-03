"""Lecture des RCP de l'EMA (PDF), en Python pur sauf pdf_en_texte.

Un PDF de l'EMA (« product information ») commence par l'Annexe I : un RCP par forme du médicament
(gélule, solution buvable…). Chaque RCP commence par « 1. DÉNOMINATION DU MÉDICAMENT » suivie de ses noms
(« Lyrica 25 mg gélule », « Lyrica 50 mg gélule »…) et contient une section 6.1. Parfois, la 6.1 est elle-même
redécoupée par dosage (« ZYPREXA 15 mg comprimés enrobés : … »).

Le travail ici : pour un médicament français (CIS, dénomination ANSM), retrouver le bon RCP, puis le bon
morceau de sa 6.1. En cas de doute, on ne devine pas : le médicament est marqué « non_rattache ».
"""
import re
import unicodedata
from pathlib import Path

# Version de la méthode : à augmenter à chaque changement qui modifie les textes produits (voir VERSION_61).
VERSION_61_EMA = 1

DEBUT_RCP = re.compile(r"\n\s*1\.\s+D[ÉE]NOMINATION DU M[ÉE]DICAMENT\s*\n")
FIN_NOMS = re.compile(r"\n\s*2\.\s+COMPOSITION")
FIN_ANNEXE_1 = re.compile(r"\n\s*ANNEXE II\s*\n")
TITRE_61 = re.compile(r"6\.1\.?\s+Liste des excipients[^\n]*\n")
TITRE_62 = re.compile(r"\n\s*6\.2\.?\s+Incompatibilit")
NUMERO_DE_PAGE = re.compile(r"^\s*\d{1,3}\s*$")


def pdf_en_texte(chemin: Path) -> str:
    """Texte de toutes les pages d'un PDF, avec pypdfium2 (le moteur PDF de Chrome)."""
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(str(chemin))
    try:
        pages = [document[i].get_textpage().get_text_range() for i in range(len(document))]
    finally:
        document.close()
    return "\n".join(pages).replace("\r\n", "\n").replace("\r", "\n")


# --- Normaliser les noms pour les comparer --------------------------------------------------------

UNITES = r"(?:mg|g|microgrammes?|nanogrammes?|ui|unites?|ml|%|mmol|mol)"  # pluriel facultatif : normaliser le retire
DOSAGE = re.compile(rf"\d+(?:\.\d+)?\s?{UNITES}(?:\s?/\s?(?:\d+(?:\.\d+)?\s?)?(?:{UNITES}|dose|pression|h|heures|jour))?")


def normaliser(texte: str) -> str:
    """Minuscules, sans accents, décimales avec un point, sans pluriel : pour comparer ANSM et EMA.

    « TADALAFIL MYLAN 2,5 mg, comprimés pelliculés » → « tadalafil mylan 2.5 mg comprime pellicule »
    """
    texte = unicodedata.normalize("NFKD", texte.lower().replace("’", "'"))
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    texte = re.sub(r"(\d),(\d)", r"\1.\2", texte)  # 2,5 → 2.5
    texte = re.sub(r"(\d) (\d{3})(?!\d)", r"\1\2", texte)  # 1 000 → 1000
    texte = re.sub(r"\s/\s", " ", texte)  # « 2,5 mg / 10 mg » est une liste ; « 5 mg/850 mg » une association
    texte = texte.replace("µg", "microgrammes").replace("μg", "microgrammes")
    texte = re.sub(r"[^\w/.%+' ]", " ", texte)
    mots = [m.strip(".") for m in texte.split()]
    mots = [m[:-1] if len(m) > 3 and m.endswith("s") and not m[0].isdigit() else m for m in mots if m]
    return " ".join(mots)


LISTE_SANS_UNITE = re.compile(rf"\b(\d+(?:\.\d+)?(?:\s?/\s?\d+(?:\.\d+)?)+)\s?({UNITES})\b")


def dosages(texte: str) -> tuple[str, ...]:
    """Dosages d'un nom normalisé, dans l'ordre : « xarelto 15 mg + 20 mg … » → (« 15mg », « 20mg »).

    « 12.5/25/50/75 mg » est d'abord écrit en entier : « 12.5 mg/25 mg/50 mg/75 mg ».
    """
    texte = LISTE_SANS_UNITE.sub(lambda m: "/".join(f"{n.strip()} {m.group(2)}" for n in m.group(1).split("/")), texte)
    return tuple(d.replace(" ", "") for d in DOSAGE.findall(texte))


def etendre(dosages_trouves) -> set[str]:
    """Ajoute les morceaux de chaque « a/b » : dans un sous-titre, « 25mg/50mg » peut être une liste de dosages
    (« Pregabaline 25 mg/ 50 mg/ 75 mg ») autant qu'une association (« Xigduo 5 mg/850 mg »)."""
    resultat = set(dosages_trouves)
    for d in dosages_trouves:
        morceaux = d.split("/")
        if all(re.match(rf"^\d+(?:\.\d+)?{UNITES}$", m) for m in morceaux):
            resultat.update(morceaux)
    return resultat


def forme(texte: str) -> str:
    """Forme pharmaceutique d'un nom normalisé : ce qui suit le dernier dosage (« comprime pellicule »),
    ou, si le dosage est à la fin (« orfadin gelule 5 mg »), ce qui le précède sans la marque."""
    trouves = list(DOSAGE.finditer(texte))
    if not trouves:
        return texte
    reste = texte[trouves[-1].end():]
    if not reste.strip():
        reste = " ".join(texte[: trouves[0].start()].split()[1:])
    return " ".join(m for m in reste.split() if m not in ("+", "et", "/")).strip(" .")


def est_boite_d_initiation(noms: list[str]) -> bool:
    return any("initiation" in n or "pack" in n.split() for n in noms)


# --- Découper l'Annexe I en RCP -------------------------------------------------------------------


def rcps_du_pdf(texte: str) -> list[dict]:
    """Les RCP de l'Annexe I : [{"noms": [noms normalisés], "texte_61": texte de la 6.1 ou ""}]."""
    fin = FIN_ANNEXE_1.search(texte)
    annexe = texte[: fin.start()] if fin else texte
    resultat = []
    for morceau in DEBUT_RCP.split(annexe)[1:]:
        fin_noms = FIN_NOMS.search(morceau)
        noms = [normaliser(l) for l in morceau[: fin_noms.start() if fin_noms else 400].split("\n") if l.strip()]
        resultat.append({"noms": [n for n in noms if n], "texte_61": section_61(morceau)})
    return resultat


# Dans les PDF, les sous-titres de partie n'ont pas toujours de « : » (« Enveloppe de la gélule »).
# On n'en reconnaît que par leur premier mot, et sans chiffre, pour ne pas prendre « Poudre de cellulose »
# ou « Solution d'hydroxyde de sodium » pour des sous-titres.
SOUS_TITRE_PDF = re.compile(
    r"^(?:contenu|noyau|enveloppe|pelliculage|pellicule|enrobage|encre|corps|t[êe]te|coque|composition|"
    r"comprim[ée]s?|g[ée]lules?|capsules?|couche|solvant|rev[êe]tement)\b[^\d()]{0,55}$",
    re.I,
)


def est_sous_titre(ligne: str) -> bool:
    return bool(SOUS_TITRE_PDF.match(ligne.strip().rstrip(":").strip())) or (len(ligne) < 60 and ligne.rstrip().endswith(":"))


def section_61(rcp: str) -> str:
    """Texte de la 6.1 d'un RCP, sans les numéros de page ; un « : » ajouté aux sous-titres qui n'en ont pas,
    pour que le découpage de l'ANSM (decouper_61) les reconnaisse."""
    debut = TITRE_61.search(rcp)
    if not debut:
        return ""
    fin = TITRE_62.search(rcp, debut.end())
    lignes = [" ".join(l.split()) for l in rcp[debut.end(): fin.start() if fin else debut.end() + 5000].split("\n")]
    lignes = [l for l in lignes if l and not NUMERO_DE_PAGE.match(l)]
    return "\n".join(f"{l} :" if est_sous_titre(l) and not l.endswith(":") else l for l in lignes)


# --- Rattacher un médicament français à un RCP, puis à un morceau de sa 6.1 -----------------------


def choisir_rcp(denomination: str, rcps: list[dict]) -> tuple[str, int | None]:
    """Renvoie (méthode, indice du RCP) pour une dénomination ANSM ; (« non_rattache », None) si doute.

    Règles, dans l'ordre : un seul RCP ; nom identique ; même(s) dosage(s) et même forme ; même forme seule.
    """
    if len(rcps) == 1:
        return "rcp_unique", 0
    nom = normaliser(denomination)
    d, f = dosages(nom), forme(nom)

    # Une boîte d'initiation (« 15 mg + 20 mg », « pack d'initiation ») a son propre RCP, qui répète les noms
    # des dosages simples : un médicament simple ne doit jamais y être rattaché, et inversement.
    boite = "initiation" in nom or "pack" in nom.split() or len(d) > 1
    possibles = [i for i, r in enumerate(rcps) if est_boite_d_initiation(r["noms"]) == boite] or list(range(len(rcps)))

    def le_plus_simple(candidats: list[int]) -> list[int]:
        # Même nom dans un RCP simple et dans une boîte de titration qui ne dit pas « pack » (Champix, Xarelto) :
        # pour un dosage simple, on garde le RCP qui a le moins de dosages.
        if boite or len(candidats) < 2:
            return candidats
        taille = {i: len({x for n in rcps[i]["noms"] for x in dosages(n)}) for i in candidats}
        return [i for i in candidats if taille[i] == min(taille.values())]

    candidats = le_plus_simple([i for i in possibles if nom in rcps[i]["noms"]])
    if len(candidats) == 1:
        return "nom_exact", candidats[0]

    if len(d) > 1:  # « 15 mg + 20 mg » : le RCP qui contient tous ces dosages
        candidats = [i for i in possibles
                     if set(d) <= {x for n in rcps[i]["noms"] for x in dosages(n)} and any(forme(n) == f for n in rcps[i]["noms"])]
    else:
        candidats = le_plus_simple([i for i in possibles if any(dosages(n) == d and forme(n) == f for n in rcps[i]["noms"])])
    if len(candidats) == 1:
        return "dosage_forme", candidats[0]

    candidats = [i for i in possibles if any(forme(n) == f for n in rcps[i]["noms"])]
    if len(candidats) == 1:
        return "forme", candidats[0]
    return "non_rattache", None


def titres_de_dosage(texte_61: str, noms_rcp: list[str]) -> dict[int, set[str]]:
    """{numéro de ligne: dosages} des sous-titres de dosage : une ligne qui commence par la marque du RCP
    et contient au moins un dosage (« Revlimid 2,5 mg / 10 mg / 20 mg gélules »)."""
    if not noms_rcp:
        return {}
    marque = noms_rcp[0].split(" ")[0]
    titres = {}
    for i, ligne in enumerate(texte_61.split("\n")):
        n = normaliser(ligne)
        if n.startswith(marque) and dosages(n):
            titres[i] = etendre(dosages(n))
    return titres


def texte_du_dosage(texte_61: str, titres: dict[int, set[str]], voulus: set[str]) -> str:
    """Les lignes de la 6.1 qui valent pour ces dosages, sans les sous-titres de dosage.

    Les sous-titres de dosage sont mêlés aux parties (Revlimid, Nilotinib) :
        Enveloppe des gélules :          ← commun à tous
        Revlimid 2,5 mg / 10 mg gélules  ← ouvre une zone pour 2,5 et 10 mg
        Gélatine …
        Revlimid 15 mg gélules           ← ouvre une zone pour 15 mg
        Carmin indigo (E132)
        Encre d'impression :             ← partie qui ne suit pas un sous-titre de dosage : retour au commun
    """
    garde, zone, juste_apres_titre = [], None, False
    for i, ligne in enumerate(texte_61.split("\n")):
        if i in titres:
            zone, juste_apres_titre = titres[i], True
            continue
        if est_sous_titre(ligne) and not juste_apres_titre:
            zone = None
        juste_apres_titre = False
        if zone is None or voulus & zone:  # une boîte « 15 mg + 20 mg » garde les zones de ses deux dosages
            garde.append(ligne)
    return "\n".join(garde)


def texte_pour(denomination: str, rcps: list[dict]) -> tuple[str, str]:
    """Renvoie (méthode, texte de la 6.1) d'un médicament français dans un PDF de l'EMA."""
    methode, i = choisir_rcp(denomination, rcps)
    if i is None:
        return methode, ""
    rcp = rcps[i]
    if not rcp["texte_61"]:
        return "sans_61", ""
    titres = titres_de_dosage(rcp["texte_61"], rcp["noms"])
    if not titres:
        return methode, rcp["texte_61"]
    voulus = set(dosages(normaliser(denomination)))
    if not voulus or not voulus <= set().union(*titres.values()):
        return "non_rattache", ""  # un dosage dont aucun sous-titre ne parle : on ne devine pas
    return f"{methode}+sous_bloc", texte_du_dosage(rcp["texte_61"], titres, voulus)
