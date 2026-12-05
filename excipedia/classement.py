"""Normaliser les noms d'excipients et les classer dans les catégories de categories.yaml, en Python pur.

Deux étapes distinctes :
- normaliser_nom : réécriture mécanique et explicable d'un libellé brut (minuscules, apostrophes, fautes
  fréquentes). Un nom inconnu passe tel quel : rien n'est deviné.
- categories_de : les catégories d'un excipient, d'après son nom (motifs, moins les exclusions) et ses numéros E.
"""
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import yaml

FICHIER_CATEGORIES = Path(__file__).with_name("categories.yaml")

# Réécritures appliquées dans l'ordre au nom en minuscules.
CORRECTIONS = [
    (re.compile(r"[’‘`´]"), "'"),
    (re.compile(r"\*"), " "),
    (re.compile(r"\bdioxide\b"), "dioxyde"),
    (re.compile(r"\boxide\b"), "oxyde"),
    (re.compile(r"\bmonohydrate\b"), "monohydraté"),
    (re.compile(r"\blacotse\b"), "lactose"),
    (re.compile(r"\s*pour\s*cent\b"), " %"),
    (re.compile(r"(\d)\s*%"), r"\1 %"),
]
BORDS = " \t-–—−•·.,;:[]"


def normaliser_nom(libelle: str) -> str:
    """« − Dioxide de titane ] » → « dioxyde de titane » ; « éthanol à 96 pour cent » → « éthanol à 96 % »."""
    nom = libelle.lower()
    for motif, remplacement in CORRECTIONS:
        nom = motif.sub(remplacement, nom)
    nom = " ".join(nom.split()).strip(BORDS)
    while nom.endswith(")") and nom.count(")") > nom.count("("):  # parenthèse fermante orpheline
        nom = nom[:-1].strip(BORDS)
    while nom.startswith("(") and nom.count("(") > nom.count(")"):
        nom = nom[1:].strip(BORDS)
    return nom


def sans_accents(texte: str) -> str:
    texte = unicodedata.normalize("NFKD", texte.lower())
    return "".join(c for c in texte if not unicodedata.combining(c)).replace("œ", "oe")


NUMERO_E_DANS_TEXTE = re.compile(r"\be ?(\d{3,4})", re.I)


def numeros_e(numero_e: str | None, texte: str) -> set[str]:
    """Numéros E de base (« E160A(ii) » → « E160 ») : la colonne numero_e, plus ceux restés dans le texte
    (« … dioxyde de titane (e 171), talc » dans un libellé mal découpé)."""
    trouves = set(re.findall(r"E(\d{3,4})", (numero_e or "").upper())) | set(NUMERO_E_DANS_TEXTE.findall(texte))
    return {f"E{n}" for n in trouves}


@dataclass
class Categorie:
    code: str
    libelle: str
    note: str = ""
    motifs: list[re.Pattern] = field(default_factory=list)
    exclusions: list[re.Pattern] = field(default_factory=list)
    numeros_e: set[str] = field(default_factory=set)
    racines: list[str] = field(default_factory=list)


def charger_categories(fichier: Path = FICHIER_CATEGORIES) -> list[Categorie]:
    donnees = yaml.safe_load(fichier.read_text(encoding="utf-8"))
    return [
        Categorie(
            code=code,
            libelle=c["libelle"],
            note=c.get("note", ""),
            motifs=[re.compile(m) for m in c.get("motifs", [])],
            exclusions=[re.compile(m) for m in c.get("exclusions", [])],
            numeros_e={n.upper() for n in c.get("numeros_e", [])},
            racines=c.get("racines", []),
        )
        for code, c in donnees.items()
    ]


def texte_a_classer(ligne: dict) -> str:
    """Nom normalisé et précision (« huile (de soja) »), sans accents."""
    return sans_accents(" ".join(t for t in (ligne.get("nom_normalise"), ligne.get("precision")) if t))


def classer(ligne: dict, categories: list[Categorie]) -> tuple[dict[str, str], list[str]]:
    """Catégories d'une ligne d'excipients_bruts (avec nom_normalise) et cas à revoir.

    Renvoie ({code: preuve}, [codes à revoir]). La preuve vaut « nom » si un motif est trouvé dans le nom,
    « numero_e » si seul le numéro E classe la ligne. À revoir : une racine apparaît dans le nom sans qu'il soit
    ni classé ni exclu (nouvelle variante, nouveau piège).
    """
    texte = texte_a_classer(ligne)
    numeros = numeros_e(ligne.get("numero_e"), texte)
    trouvees, revoir = {}, []
    for c in categories:
        reste = texte
        for exclusion in c.exclusions:
            reste = exclusion.sub(" ", reste)
        if any(m.search(reste) for m in c.motifs):
            trouvees[c.code] = "nom"
        elif numeros & c.numeros_e:
            trouvees[c.code] = "numero_e"
        elif any(r in texte for r in c.racines) and not any(e.search(texte) for e in c.exclusions):
            revoir.append(c.code)
    return trouvees, revoir
