"""Mesurer la précision d'Excipedia : annoter des RCP, puis comparer à nos catégories.

Trois commandes :

    python -m excipedia.annotation tirer       tire l'échantillon, crée annotation/lot_A.xlsx et lot_B.xlsx (humains)
    python -m excipedia.annotation arbitrage   liste les désaccords entre Excipedia et lot_claude.xlsx → arbitrage.xlsx
    python -m excipedia.annotation mesurer     compare tout aux fichiers publiés → annotation/resultats.md

L'échantillon : NOMBRE médicaments à composition connue, dont PIEGES tirés parmi les cas difficiles (mélanges,
traces, autres « alcools », lécithine, arômes, déclaration de l'ANSM absente de la 6.1) et le reste tiré au hasard,
proportionnellement à chaque strate (source × forme).

Trois lectures indépendantes d'Excipedia :
- lot_claude.xlsx : les NOMBRE médicaments lus par Claude, avec les mêmes consignes. Ce n'est pas une annotation
  humaine : elle sert à trouver vite les erreurs probables (désaccords, à trancher dans arbitrage.xlsx) et donne
  une mesure provisoire.
- lot_A.xlsx et lot_B.xlsx : COMMUNS + HUMAINS médicaments chacun, tirés parmi les non-pièges, annotés à la main et
  à l'aveugle. Les COMMUNS mesurent l'accord entre les deux annotateurs ; l'ensemble donne la mesure humaine, la
  seule à citer publiquement, et vérifie aussi la lecture de Claude.
"""
import csv
import math
import random
import re
import sys
from pathlib import Path

import duckdb

from excipedia.assets.chargement import dossier_publication
from excipedia.assets.extraction import dossier_donnees

DOSSIER = Path("annotation")
GRAINE = 20261205
NOMBRE, PIEGES = 200, 40
COMMUNS, HUMAINS = 20, 20  # par lot humain : COMMUNS annotés par les deux, plus HUMAINS chacun
VALEURS = {"D": "directe", "M": "melange", "T": "trace"}
PRESENCES_6_1 = ("directe", "melange", "trace")

FORMES = [  # dans l'ordre : la première qui correspond dans la dénomination
    ("gelule", r"g[ée]lule|capsule"),
    ("comprime", r"comprim[ée]"),
    ("poudre", r"poudre|granul[ée]s"),  # avant « liquide » : « granulés pour solution buvable »
    ("liquide", r"solution|sirop|suspension|gouttes|émulsion|buvable"),
]
PIEGE_LIBELLE = r"alcool|l[ée]cithine|ar[ôo]me|saccharine|sucralose|st[ée]arate de saccharose|sorbitan|galactose|rhum"

CONSIGNES = """Comment annoter

Pour chaque ligne : lire le texte de la section 6.1 (colonne « Texte 6.1 ») ; s'il paraît tronqué ou bizarre,
ouvrir le RCP officiel (colonne « RCP »). Puis, pour chacune des 12 catégories, écrire :
  D  la catégorie est citée comme excipient (« lactose monohydraté », « gélatine »)
  M  elle est dans un mélange nommé : un produit dont on donne la composition (« Opadry II blanc (…) »,
     « Sepifilm », une encre d'impression, un arôme, un parfum)
  T  « peut contenir… » (« lécithine (peut contenir de l'huile de soja) » : soja = T)
  (vide)  elle n'apparaît pas dans le texte
Une partie du médicament n'est pas un mélange : « Pelliculage : hypromellose, dioxyde de titane » ou
« Enveloppe de la gélule : gélatine » donnent D. « Pelliculage : Opadry blanc (…, dioxyde de titane) » donne M.
« Sphères de sucre » (ou « microsphères de sucre ») donne saccharose = D : le nom dit déjà « sucre ».
Si elle apparaît plusieurs fois, garder la plus directe (D avant M avant T).
Enfin écrire « oui » dans « Fait » : une ligne sans « oui » n'est pas comptée.

Ce qui compte, catégorie par catégorie
  lactose        lactose, Cellactose, MicroceLac, Ludipress. Pas le galactose ni le lactulose (substance active).
  gelatine       gélatine (quelle qu'en soit l'origine). Pas l'« amidon prégélatinisé ».
  ethanol        éthanol, alcool éthylique, « alcool » seul, alcoolat, rhum. PAS l'alcool polyvinylique, benzylique,
                 cétylique, cétostéarylique, isopropylique, les esters d'alcool, le phénoxyéthanol.
  aspartame      aspartam(e), E951.
  arachide       huile d'arachide. Pas l'alcool arachidique.
  soja           soja, soya. Une « lécithine » SANS origine écrite ne compte pas : on ne devine pas.
  ble            blé, froment, gluten, amidon de blé. Pas le « blé noir » (sarrasin).
  saccharose     saccharose, sucre, sucrose, sphères de sucre. Pas la saccharine, le sucralose, les esters de
                 saccharose (stéarate, palmitate), le sucre inverti (glucose + fructose) seulement si écrit tel quel.
  sorbitol       sorbitol, E420. Pas les « anhydrides de sorbitol » ni le sorbitan, le polysorbate.
  parabenes      parahydroxybenzoates (de méthyle, propyle, éthyle…), E214 à E219, parabènes.
  colorants_azoiques  tartrazine (E102), jaune orangé S (E110), azorubine (E122), amarante (E123), ponceau 4R /
                 rouge cochenille A / rouge coccine (E124), rouge allura (E129), noir brillant (E151), brun HT (E155),
                 litholrubine (E180). PAS le jaune de quinoléine (E104), l'indigotine (E132), les oxydes de fer (E172).
  dioxyde_de_titane   dioxyde de titane, E171.

Si le texte se contredit (« oxyde de fer rouge (E110) »), suivre le nom et l'écrire dans « Commentaire ».
En cas de doute, laisser vide et expliquer dans « Commentaire ».
"""


def dernier(motif: str) -> Path:
    fichiers = sorted((dossier_donnees() / "intermediaire").glob(motif), key=lambda f: f.stat().st_mtime)
    if not fichiers:
        raise FileNotFoundError(f"Aucun fichier {motif} : lancer le pipeline d'abord.")
    return fichiers[-1]


def forme(denomination: str) -> str:
    texte = denomination.split(",", 1)[-1].lower()
    return next((nom for nom, motif in FORMES if re.search(motif, texte)), "autre")


def charger(source: Path) -> tuple[list[dict], dict[str, str], set[str], list[str]]:
    """Médicaments à composition connue (avec leur strate), texte de la 6.1, CIS « pièges », codes des catégories."""
    with duckdb.connect() as base:
        for nom in ("medicaments", "presences", "excipients", "categories"):
            base.execute(f"CREATE VIEW {nom} AS SELECT * FROM read_parquet('{source / nom}.parquet')")
        noms = ["cis", "denomination", "source_composition", "url_rcp"]
        medicaments = [dict(zip(noms, r)) for r in base.execute(
            f"SELECT {', '.join(noms)} FROM medicaments WHERE source_composition IN ('ansm', 'ema') ORDER BY cis"
        ).fetchall()]
        pieges = {r[0] for r in base.execute(f"""
            SELECT cis FROM presences WHERE presence IN ('melange', 'trace', 'ansm_seulement')
            UNION SELECT cis FROM excipients WHERE regexp_matches(lower(libelle), '{PIEGE_LIBELLE}')""").fetchall()}
        categories = [r[0] for r in base.execute("SELECT code FROM categories ORDER BY ordre").fetchall()]
        textes = dict(base.execute(f"""
            SELECT cis, texte FROM read_parquet('{dernier("sections_61/sections_61_*.parquet")}')
            UNION ALL
            SELECT cis, texte FROM read_parquet('{dernier("sections_61_ema/sections_61_ema_*.parquet")}')
            WHERE methode NOT IN ('non_rattache', 'sans_61', 'pdf_illisible')""").fetchall())
    for m in medicaments:
        m["strate"] = f"{m['source_composition']}·{forme(m['denomination'])}"
    return medicaments, textes, pieges, categories


def tirer_echantillon(medicaments: list[dict], pieges: set[str], graine: int = GRAINE) -> list[dict]:
    """PIEGES cas difficiles, puis le reste au hasard réparti entre les strates au prorata (au moins 1 par strate).
    Tous vont à Claude ; parmi les tirés au hasard, COMMUNS vont aux deux humains et 2 × HUMAINS moitié A, moitié B."""
    hasard = random.Random(graine)
    choisis = [dict(m, piege=True) for m in hasard.sample([m for m in medicaments if m["cis"] in pieges], PIEGES)]
    pris = {m["cis"] for m in choisis}
    reste = [m for m in medicaments if m["cis"] not in pris]
    strates: dict[str, list[dict]] = {}
    for m in reste:
        strates.setdefault(m["strate"], []).append(m)
    a_tirer = NOMBRE - PIEGES
    quotas = {s: max(1, math.floor(a_tirer * len(ms) / len(reste))) for s, ms in strates.items()}
    for s in sorted(strates, key=lambda s: -len(strates[s])):  # compléter par les plus grosses strates
        if sum(quotas.values()) >= a_tirer:
            break
        quotas[s] += 1
    while sum(quotas.values()) > a_tirer:  # trop, à cause des minimums : retirer aux plus grosses
        quotas[max(quotas, key=quotas.get)] -= 1
    for s in sorted(strates):
        choisis += [dict(m, piege=False) for m in hasard.sample(strates[s], min(quotas[s], len(strates[s])))]

    hasard.shuffle(choisis)
    humains = [m for m in choisis if not m["piege"]][:COMMUNS + 2 * HUMAINS]
    for m in choisis:
        m["lot"] = "claude"
    for i, m in enumerate(humains):  # les humains n'annotent que des tirés au hasard : la mesure qu'on cite
        m["lot"] = "commun" if i < COMMUNS else "A" if i % 2 else "B"
    return choisis


def ecrire_tableur(fichier: Path, lignes: list[dict], textes: dict[str, str], categories: list[str],
                   remplies: dict[str, dict[str, str]] | None = None) -> None:
    """Le tableur à remplir ; avec `remplies` ({cis : {catégorie : D/M/T}}), déjà rempli et marqué « Fait »."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    classeur = Workbook()
    feuille = classeur.active
    feuille.title = "Annotation"
    entetes = ["CIS", "Médicament", "RCP", "Texte 6.1", *categories, "Fait", "Commentaire"]
    feuille.append(entetes)
    for cellule in feuille[1]:
        cellule.font = Font(bold=True)
        cellule.fill = PatternFill("solid", fgColor="DDDDDD")
        cellule.alignment = Alignment(wrap_text=True, vertical="top")
    for m in lignes:
        rempli = [] if remplies is None else [
            *(remplies.get(m["cis"], {}).get(c) for c in categories), "oui"]
        feuille.append([m["cis"], m["denomination"], m["url_rcp"], textes.get(m["cis"], ""), *rempli])
        ligne = feuille.max_row
        if m["url_rcp"]:
            feuille.cell(ligne, 3).hyperlink = m["url_rcp"]
            feuille.cell(ligne, 3).value = "ouvrir"
        for colonne in (2, 4):
            feuille.cell(ligne, colonne).alignment = Alignment(wrap_text=True, vertical="top")
    derniere = feuille.max_row
    lettres = [feuille.cell(1, 5 + i).column_letter for i in range(len(categories) + 1)]
    valeurs = DataValidation(type="list", formula1='"D,M,T"', allow_blank=True)
    fait = DataValidation(type="list", formula1='"oui"', allow_blank=True)
    feuille.add_data_validation(valeurs)
    feuille.add_data_validation(fait)
    valeurs.add(f"{lettres[0]}2:{lettres[-2]}{derniere}")
    fait.add(f"{lettres[-1]}2:{lettres[-1]}{derniere}")
    for lettre, largeur in {"A": 10, "B": 30, "C": 7, "D": 80}.items():
        feuille.column_dimensions[lettre].width = largeur
    for lettre in lettres[:-1]:
        feuille.column_dimensions[lettre].width = 6
    feuille.column_dimensions[feuille.cell(1, len(entetes)).column_letter].width = 40
    feuille.freeze_panes = "E2"

    consignes = classeur.create_sheet("Consignes")
    for texte in CONSIGNES.splitlines():
        consignes.append([texte])
    consignes.column_dimensions["A"].width = 120
    classeur.save(fichier)


def tirer(source: Path, dossier: Path) -> dict[str, int]:
    if any(dossier.glob("lot_*.xlsx")):
        raise FileExistsError(f"{dossier} contient déjà des lots : on n'écrase jamais une annotation.")
    medicaments, textes, pieges, categories = charger(source)
    echantillon = tirer_echantillon(medicaments, pieges)
    dossier.mkdir(parents=True, exist_ok=True)
    with (dossier / "echantillon.csv").open("w", encoding="utf-8", newline="") as f:
        ecrivain = csv.DictWriter(f, fieldnames=["cis", "lot", "strate", "piege"], extrasaction="ignore")
        ecrivain.writeheader()
        ecrivain.writerows(sorted(echantillon, key=lambda m: (m["lot"], m["cis"])))
    for lot in ("A", "B"):
        lignes = [m for m in echantillon if m["lot"] in (lot, "commun")]  # COMMUNS + HUMAINS
        random.Random(f"{GRAINE}{lot}").shuffle(lignes)  # les communs ne se repèrent pas
        ecrire_tableur(dossier / f"lot_{lot}.xlsx", lignes, textes, categories)
    return {lot: sum(m["lot"] == lot for m in echantillon) for lot in ("A", "B", "commun", "claude")}


# --- Mesure -------------------------------------------------------------------------------------------


def lire_lot(fichier: Path) -> dict[str, dict[str, str | None]]:
    """{cis : {catégorie : « directe » / « melange » / « trace » / None}} pour les lignes marquées « Fait »."""
    from openpyxl import load_workbook

    feuille = load_workbook(fichier, read_only=True)["Annotation"]
    lignes = feuille.iter_rows(values_only=True)
    entetes = list(next(lignes))
    categories = entetes[4:-2]
    annotations = {}
    for valeurs in lignes:
        ligne = dict(zip(entetes, valeurs))
        if str(ligne.get("Fait") or "").strip().lower() != "oui":
            continue
        annotations[str(ligne["CIS"])] = {
            c: VALEURS.get(str(ligne[c] or "").strip().upper()) for c in categories
        }
    return annotations


def kappa(paires: list[tuple[bool, bool]]) -> float | None:
    """Kappa de Cohen (présent / absent) : l'accord entre deux annotateurs, corrigé du hasard."""
    if not paires:
        return None
    n = len(paires)
    accord = sum(a == b for a, b in paires) / n
    pa, pb = sum(a for a, _ in paires) / n, sum(b for _, b in paires) / n
    hasard = pa * pb + (1 - pa) * (1 - pb)
    return 1.0 if hasard == 1 else (accord - hasard) / (1 - hasard)


def pourcent(x: float | None) -> str:
    return "—" if x is None else f"{x * 100:.1f} %".replace(".", ",")


def nombre(x: float | None) -> str:
    return "—" if x is None else f"{x:.2f}".replace(".", ",")


def predictions(source: Path) -> dict[tuple[str, str], str]:
    """Ce qu'Excipedia a lu dans la 6.1 : {(cis, catégorie) : présence} (sans « ansm_seulement »)."""
    with duckdb.connect() as base:
        return {(c, k): p for c, k, p in base.execute(
            f"SELECT cis, categorie, presence FROM read_parquet('{source}/presences.parquet') "
            f"WHERE presence IN {PRESENCES_6_1}").fetchall()}


def comme_verite(annotations: dict[str, dict[str, str | None]]) -> dict[tuple[str, str], str | None]:
    return {(cis, c): v for cis, a in annotations.items() for c, v in a.items()}


def lire_arbitrage(fichier: Path) -> dict[tuple[str, str], str | None]:
    """Les verdicts remplis : {(cis, catégorie) : présence ou None (absent)}."""
    from openpyxl import load_workbook

    if not fichier.exists():
        return {}
    lignes = load_workbook(fichier, read_only=True)["Arbitrage"].iter_rows(values_only=True)
    entetes = list(next(lignes))
    verdicts = {}
    for valeurs in lignes:
        ligne = dict(zip(entetes, valeurs))
        verdict = str(ligne.get("Verdict") or "").strip().upper()
        if verdict in VALEURS or verdict == "ABSENT":
            verdicts[str(ligne["CIS"]), ligne["Catégorie"]] = VALEURS.get(verdict)
    return verdicts


def arbitrage(source: Path, dossier: Path) -> int:
    """arbitrage.xlsx : une ligne par (médicament, catégorie) où Excipedia et Claude ne s'accordent pas sur la
    présence. Un humain tranche dans « Verdict ». N'écrase jamais un arbitrage commencé."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    from openpyxl.worksheet.datavalidation import DataValidation

    fichier = dossier / "arbitrage.xlsx"
    if lire_arbitrage(fichier):
        raise FileExistsError(f"{fichier} contient déjà des verdicts : on ne l'écrase pas.")
    medicaments, textes, _, _ = charger(source)
    fiches = {m["cis"]: m for m in medicaments}
    claude, predit = lire_lot(dossier / "lot_claude.xlsx"), predictions(source)
    cas = sorted((cis, c, predit.get((cis, c)), v) for cis, a in claude.items() for c, v in a.items()
                 if bool(predit.get((cis, c))) != bool(v))

    classeur = Workbook()
    feuille = classeur.active
    feuille.title = "Arbitrage"
    feuille.append(["CIS", "Médicament", "RCP", "Texte 6.1", "Catégorie", "Excipedia", "Claude", "Verdict",
                    "Commentaire"])
    for cellule in feuille[1]:
        cellule.font = Font(bold=True)
    for cis, c, excipedia, lu in cas:
        m = fiches[cis]
        feuille.append([cis, m["denomination"], m["url_rcp"], textes.get(cis, ""), c, excipedia or "absent",
                        lu or "absent"])
        feuille.cell(feuille.max_row, 4).alignment = Alignment(wrap_text=True, vertical="top")
    verdict = DataValidation(type="list", formula1='"D,M,T,absent"', allow_blank=True)
    feuille.add_data_validation(verdict)
    verdict.add(f"H2:H{max(feuille.max_row, 2)}")
    for lettre, largeur in {"A": 10, "B": 30, "C": 7, "D": 80, "E": 18, "F": 11, "G": 11, "H": 9, "I": 40}.items():
        feuille.column_dimensions[lettre].width = largeur
    feuille.freeze_panes = "E2"
    aide = classeur.create_sheet("Consignes")
    for texte in ["Pour chaque ligne : lire le texte (ou le RCP), et écrire dans « Verdict » ce qui est vrai pour",
                  "cette catégorie : D, M, T ou absent (mêmes règles que l'onglet Consignes des lots).",
                  "Excipedia et Claude ne sont pas d'accord : l'un des deux se trompe (ou les consignes sont floues :",
                  "l'écrire dans « Commentaire »).", "", *CONSIGNES.splitlines()]:
        aide.append([texte])
    aide.column_dimensions["A"].width = 120
    classeur.save(fichier)
    return len(cas)


def scores(verite: dict[tuple[str, str], str | None], predit: dict[tuple[str, str], str]
           ) -> dict[str, tuple[int, int, int, int]]:
    """Par catégorie : (vrais positifs, faux positifs, ratés, bon type de présence parmi les vrais positifs)."""
    resultat: dict[str, list[int]] = {}
    for (cis, c), vrai in verite.items():
        lu = predit.get((cis, c))
        compte = resultat.setdefault(c, [0, 0, 0, 0])
        compte[0] += bool(vrai and lu)
        compte[1] += bool(lu and not vrai)
        compte[2] += bool(vrai and not lu)
        compte[3] += bool(vrai and lu == vrai)
    return {c: tuple(v) for c, v in sorted(resultat.items())}


def tableau(titre: str, verite, predit) -> list[str]:
    lignes = [f"### {titre}", "", f"{len({cis for cis, _ in verite})} médicaments.", "",
              "| Catégorie | Vrais + | Faux + | Ratés | Précision | Rappel | Bon type de présence |",
              "|---|---|---|---|---|---|---|"]
    total = [0, 0, 0, 0]

    def ligne(nom, vp, fp, fn, bp):
        return (f"| {nom} | {vp} | {fp} | {fn} | {pourcent(vp / (vp + fp) if vp + fp else None)} | "
                f"{pourcent(vp / (vp + fn) if vp + fn else None)} | {pourcent(bp / vp if vp else None)} |")
    for c, valeurs in scores(verite, predit).items():
        total = [t + x for t, x in zip(total, valeurs)]
        lignes.append(ligne(c, *valeurs))
    return lignes + [ligne("**Toutes**", *total), ""]


def mesurer(source: Path, dossier: Path) -> str:
    echantillon = {r["cis"]: r for r in csv.DictReader((dossier / "echantillon.csv").open(encoding="utf-8"))}
    predit = predictions(source)
    claude = lire_lot(dossier / "lot_claude.xlsx") if (dossier / "lot_claude.xlsx").exists() else {}
    verdicts = lire_arbitrage(dossier / "arbitrage.xlsx")
    lots = {lot: lire_lot(dossier / f"lot_{lot}.xlsx") for lot in ("A", "B") if (dossier / f"lot_{lot}.xlsx").exists()}

    # Vérité humaine : un annotateur, ou les deux s'ils sont d'accord ; les désaccords sont à trancher.
    humaine: dict[tuple[str, str], str | None] = {}
    desaccords, paires = [], {}
    for cis in sorted(set().union(*(a.keys() for a in lots.values()))) if lots else []:
        avis = [lots[l][cis] for l in lots if cis in lots[l]]
        for c in avis[0]:
            valeurs = [a.get(c) for a in avis]
            if len(valeurs) == 2:
                paires.setdefault(c, []).append((valeurs[0] is not None, valeurs[1] is not None))
                if valeurs[0] != valeurs[1]:
                    desaccords.append((cis, c, valeurs[0], valeurs[1]))
                    continue
            humaine[cis, c] = valeurs[0]
    # Référence provisoire : la lecture de Claude, corrigée par les verdicts humains de l'arbitrage.
    provisoire = {**comme_verite(claude), **{k: v for k, v in verdicts.items() if k[0] in claude}}
    a_trancher = sum(1 for (cis, c), v in comme_verite(claude).items()
                     if bool(v) != bool(predit.get((cis, c))) and (cis, c) not in verdicts)
    hasard = {k: v for k, v in provisoire.items() if echantillon.get(k[0], {}).get("piege") == "False"}

    rapport = [
        "# Précision d'Excipedia, mesurée sur des RCP annotés", "",
        "Précision : parmi les catégories qu'Excipedia trouve, la part juste. Rappel : parmi les catégories "
        "réellement présentes, la part qu'Excipedia trouve. « Bon type » : directe / mélange / trace identique.", "",
        "## 1. Mesure humaine (la seule à citer)", "",
        f"Annotés à la main : A {len(lots.get('A', {}))}, B {len(lots.get('B', {}))} "
        f"(sur {sum(r['lot'] in ('A', 'commun') for r in echantillon.values())} chacun).", "",
    ]
    rapport += tableau("Excipedia comparé aux annotateurs humains", humaine, predit) if humaine else ["Pas encore d'annotation humaine.", ""]
    rapport += ["### Accord entre annotateurs (médicaments communs)", "",
                "Kappa de Cohen : 1 = accord parfait, 0 = pas mieux que le hasard ; au-dessus de 0,8, l'accord est très bon.", "",
                "| Catégorie | Paires | Kappa de Cohen |", "|---|---|---|"]
    rapport += [f"| {c} | {len(p)} | {nombre(kappa(p))} |" for c, p in sorted(paires.items())]
    toutes = [x for p in paires.values() for x in p]
    rapport += [f"| **Toutes** | {len(toutes)} | {nombre(kappa(toutes))} |", "", "Désaccords à trancher (exclus) :", ""]
    rapport += [f"- {cis} · {c} : A = {a or 'absent'}, B = {b or 'absent'}" for cis, c, a, b in desaccords] or ["aucun"]
    if humaine and claude:
        rapport += ["", *tableau("Fiabilité de la lecture de Claude, comparée aux humains",
                                 {k: v for k, v in humaine.items() if k[0] in claude},
                                 {k: v for k, v in comme_verite(claude).items() if v})]
    rapport += ["## 2. Mesure provisoire (lecture de Claude, corrigée par l'arbitrage)", "",
                f"{len(verdicts)} verdicts d'arbitrage ; {a_trancher} désaccords Excipedia / Claude encore à trancher "
                "(arbitrage.xlsx). Tant qu'il en reste, cette mesure suppose que Claude a raison.", ""]
    if claude:
        rapport += tableau("Tous les médicaments de l'échantillon", provisoire, predit)
        rapport += tableau("Tirés au hasard seulement (sans les pièges)", hasard, predit)
    erreurs = [(cis, c, v, predit.get((cis, c))) for (cis, c), v in sorted({**provisoire, **humaine}.items())
               if bool(v) != bool(predit.get((cis, c)))]
    rapport += ["## 3. Erreurs probables d'Excipedia (référence : humains, sinon arbitrage, sinon Claude)", ""]
    rapport += [f"- {cis} · {c} : attendu {v or 'absent'}, Excipedia {p or 'absent'}" for cis, c, v, p in erreurs] or ["aucune"]
    types = [(cis, c, v, predit[cis, c]) for (cis, c), v in sorted({**provisoire, **humaine}.items())
             if v and predit.get((cis, c)) and v != predit[cis, c]]
    rapport += ["", "Mauvais type de présence (la catégorie est bien trouvée ; seul l'affichage change) :", ""]
    rapport += [f"- {cis} · {c} : attendu {v}, Excipedia {p}" for cis, c, v, p in types] or ["aucun"]
    texte = "\n".join(rapport) + "\n"
    (dossier / "resultats.md").write_text(texte, encoding="utf-8")
    return texte


if __name__ == "__main__":
    commande = sys.argv[1] if len(sys.argv) > 1 else ""
    if commande == "tirer":
        print(tirer(dossier_publication(), DOSSIER))
    elif commande == "arbitrage":
        print(f"{arbitrage(dossier_publication(), DOSSIER)} désaccords dans {DOSSIER / 'arbitrage.xlsx'}")
    elif commande == "mesurer":
        print(mesurer(dossier_publication(), DOSSIER))
    else:
        sys.exit(__doc__)
