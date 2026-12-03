"""T : transformation des données brutes en tables propres.

Assets : sections_61 (le texte de la section 6.1 « Liste des excipients » de chaque RCP de l'ANSM),
sections_61_ema (la même chose pour les RCP de l'EMA, en PDF), excipients_bruts (ces listes découpées :
une ligne par excipient mentionné, avec la source), excipients_classes (les catégories suivies, par médicament).
Les médicaments et leurs groupes sont dans medicaments.py.
"""
from pathlib import Path

import dagster as dg
import duckdb

from excipedia.assets.extraction import dossier_donnees, lire_csv
from excipedia.classement import charger_categories, classer, normaliser_nom
from excipedia.parsing import VERSION_61, decouper_61, decoder_rcp, extraire_61, libelle_suspect
from excipedia.parsing_ema import VERSION_61_EMA, pdf_en_texte, rcps_du_pdf, texte_pour

TROUVEES_MIN = 0.99  # part minimale des RCP dont la section 6.1 est trouvée (≈ 1,00 mesuré)
RATTACHES_MIN = 0.97  # part minimale des médicaments EMA reliés à leur 6.1 dans le PDF (≈ 0,993 mesuré)
SUSPECTS_MAX = 0.02  # part maximale de libellés d'excipients qui ressemblent à un découpage raté (≈ 0,002 mesuré)

# Méthodes qui ne donnent aucun texte de 6.1 (ANSM : introuvable ; EMA : les trois autres).
SANS_TEXTE = {"introuvable", "non_rattache", "sans_61", "pdf_illisible"}

# Colonnes et types DuckDB de chaque table produite.
COLONNES_SECTIONS = {
    "cis": "VARCHAR", "sha256": "VARCHAR", "version": "INTEGER", "methode": "VARCHAR",
    "encodage_repare": "BOOLEAN", "texte": "VARCHAR",
}
COLONNES_SECTIONS_EMA = {
    "cis": "VARCHAR", "code_ema": "VARCHAR", "sha256": "VARCHAR", "version": "INTEGER", "methode": "VARCHAR",
    "texte": "VARCHAR",
}
COLONNES_CLASSES = {
    "cis": "VARCHAR", "source": "VARCHAR", "categorie": "VARCHAR", "presence": "VARCHAR", "preuve": "VARCHAR",
    "libelles": "VARCHAR",
}
# Comment une catégorie est présente, de la plus directe à la plus faible.
PRESENCES = ("directe", "melange", "trace")
COLONNES_EXCIPIENTS = {
    "cis": "VARCHAR", "source": "VARCHAR", "ordre": "INTEGER", "partie": "VARCHAR", "libelle": "VARCHAR",
    "nom_normalise": "VARCHAR", "numero_e": "VARCHAR",
    "precision": "VARCHAR", "contenu_dans": "VARCHAR", "trace": "BOOLEAN", "aucun_excipient": "BOOLEAN",
    "a_verifier": "BOOLEAN", "suspect": "BOOLEAN", "texte_source": "VARCHAR",
}


def lire_parquet(fichier: Path) -> list[dict]:
    """Lit un fichier Parquet en liste de dictionnaires (une par ligne)."""
    with duckdb.connect() as base:
        resultat = base.execute("SELECT * FROM read_parquet(?)", [str(fichier)])
        noms = [c[0] for c in resultat.description]
        return [dict(zip(noms, ligne)) for ligne in resultat.fetchall()]


def ecrire_parquet(lignes: list[dict], fichier: Path, colonnes: dict[str, str], tri: str) -> None:
    """Écrit les lignes dans un fichier Parquet, d'un coup (fichier temporaire puis renommage)."""
    fichier.parent.mkdir(parents=True, exist_ok=True)
    temporaire = fichier.with_suffix(".tmp")
    with duckdb.connect() as base:
        base.execute(f"CREATE TABLE t ({', '.join(f'{nom} {type_}' for nom, type_ in colonnes.items())})")
        if lignes:
            base.executemany(
                f"INSERT INTO t VALUES ({', '.join('?' for _ in colonnes)})",
                [[ligne.get(nom) for nom in colonnes] for ligne in lignes],
            )
        base.execute(f"COPY (SELECT * FROM t ORDER BY {tri}) TO '{temporaire}' (FORMAT parquet)")
    temporaire.rename(fichier)


def resultats_precedents(dossier: Path, version: int) -> dict[tuple[str, str], dict]:
    """Lignes déjà calculées avec la méthode actuelle, par (cis, sha256), lues dans le fichier le plus récent.

    Un RCP dont le sha256 n'a pas changé a la même section 6.1, si la méthode d'extraction n'a pas changé
    non plus : d'où la version, sans laquelle une amélioration du code ne serait jamais appliquée.
    """
    fichiers = sorted(dossier.glob("*.parquet"), key=lambda f: f.stat().st_mtime)
    if not fichiers:
        return {}
    return {(l["cis"], l["sha256"]): l for l in lire_parquet(fichiers[-1]) if l.get("version") == version}


@dg.asset(
    group_name="transformation",
    description="Texte de la section 6.1 « Liste des excipients » de chaque RCP de l'ANSM, une ligne par médicament "
    "(cis, sha256, methode, encodage_repare, texte). Renvoie le chemin du fichier Parquet.",
)
def sections_61(context: dg.AssetExecutionContext, rcp_bruts: str) -> dg.MaterializeResult:
    dossier = dossier_donnees() / "intermediaire" / "sections_61"
    precedents = resultats_precedents(dossier, VERSION_61)

    lignes, nb_reutilises = [], 0
    for rcp in lire_csv(Path(rcp_bruts)):
        if not rcp["chemin"]:  # pas de RCP ANSM (sans_rcp, echec ou reporte)
            continue
        deja = precedents.get((rcp["cis"], rcp["sha256"]))
        if deja:
            lignes.append(deja)
            nb_reutilises += 1
            continue
        page, repare = decoder_rcp(Path(rcp["chemin"]).read_bytes())
        methode, texte = extraire_61(page)
        lignes.append({"cis": rcp["cis"], "sha256": rcp["sha256"], "version": VERSION_61, "methode": methode,
                       "encodage_repare": repare, "texte": texte})

    # Même nom que l'index des RCP, donc propre à la version du jeu ANSM.
    fichier = dossier / f"{Path(rcp_bruts).stem.replace('index_', 'sections_61_')}.parquet"
    ecrire_parquet(lignes, fichier, COLONNES_SECTIONS, tri="cis")
    context.log.info(f"{len(lignes)} sections 6.1, dont {nb_reutilises} reprises sans relire le RCP")

    compte = {m: sum(1 for l in lignes if l["methode"] == m) for m in ("reperes", "titre", "introuvable")}
    return dg.MaterializeResult(
        value=str(fichier),
        metadata={
            "rcp": len(lignes),
            "reutilises": nb_reutilises,
            **{f"nb_{m}": n for m, n in compte.items()},
            "encodage_repare": sum(1 for l in lignes if l["encodage_repare"]),
            "fichier": dg.MetadataValue.path(str(fichier)),
        },
    )


@dg.asset_check(
    asset=sections_61,
    description=f"La section 6.1 est trouvée dans au moins {TROUVEES_MIN:.0%} des RCP ; liste ceux où elle manque.",
)
def sections_61_trouvees(sections_61: str) -> dg.AssetCheckResult:
    lignes = lire_parquet(Path(sections_61))
    introuvables = [l["cis"] for l in lignes if l["methode"] == "introuvable"]
    part = 1 - len(introuvables) / len(lignes) if lignes else 0.0
    return dg.AssetCheckResult(
        passed=part >= TROUVEES_MIN,
        metadata={
            "part_trouvees": dg.MetadataValue.float(round(part, 4)),
            "introuvables": dg.MetadataValue.md(", ".join(introuvables[:50]) or "aucun"),
        },
    )


# --- Section 6.1 des RCP de l'EMA ----------------------------------------------------------------


def lire_pdf_ema(chemin: Path) -> list[dict]:
    """Les RCP (noms + texte de la 6.1) d'un PDF de l'EMA ; liste vide si le PDF est illisible."""
    try:
        return rcps_du_pdf(pdf_en_texte(chemin))
    except Exception:  # PDF abîmé : on le signale par la méthode « pdf_illisible » plutôt que d'arrêter tout
        return []


@dg.asset(
    group_name="transformation",
    description="Texte de la section 6.1 des RCP de l'EMA (PDF), une ligne par médicament français "
    "(cis, code_ema, sha256, methode, texte). Un PDF couvre plusieurs formes et dosages : chaque CIS est relié "
    "au bon RCP par son nom, sinon dosage + forme, puis au bon morceau de la 6.1 si elle est découpée par dosage. "
    "Dans le doute : « non_rattache », jamais de devinette. Renvoie le chemin du fichier Parquet.",
)
def sections_61_ema(context: dg.AssetExecutionContext, rcp_ema: str, jeu_ansm: str) -> dg.MaterializeResult:
    dossier = dossier_donnees() / "intermediaire" / "sections_61_ema"
    precedents = resultats_precedents(dossier, VERSION_61_EMA)
    noms = {r["cis"]: r["denomination"] for r in lire_csv(Path(jeu_ansm) / "extrait" / "specialite" / "data.csv")}

    lignes, nb_reutilises, pdf_lus = [], 0, {}
    for rcp in lire_csv(Path(rcp_ema)):
        if not rcp["chemin"]:  # pas de RCP EMA en français (sans_code, sans_fr, echec…)
            continue
        deja = precedents.get((rcp["cis"], rcp["sha256"]))
        if deja:
            lignes.append(deja)
            nb_reutilises += 1
            continue
        if rcp["chemin"] not in pdf_lus:  # un même PDF sert à plusieurs CIS : on ne le lit qu'une fois
            pdf_lus[rcp["chemin"]] = lire_pdf_ema(Path(rcp["chemin"]))
        rcps = pdf_lus[rcp["chemin"]]
        methode, texte = texte_pour(noms.get(rcp["cis"], ""), rcps) if rcps else ("pdf_illisible", "")
        lignes.append({"cis": rcp["cis"], "code_ema": rcp["code_ema"], "sha256": rcp["sha256"],
                       "version": VERSION_61_EMA, "methode": methode, "texte": texte})

    fichier = dossier / f"{Path(rcp_ema).stem.replace('index_', 'sections_61_ema_')}.parquet"
    ecrire_parquet(lignes, fichier, COLONNES_SECTIONS_EMA, tri="cis")
    context.log.info(f"{len(lignes)} médicaments, {len(pdf_lus)} PDF lus, {nb_reutilises} repris sans relire")

    compte: dict[str, int] = {}
    for ligne in lignes:
        compte[ligne["methode"]] = compte.get(ligne["methode"], 0) + 1
    return dg.MaterializeResult(
        value=str(fichier),
        metadata={
            "medicaments": len(lignes),
            "reutilises": nb_reutilises,
            "pdf_lus": len(pdf_lus),
            "rattaches": sum(1 for l in lignes if l["methode"] not in SANS_TEXTE),
            "methodes": dg.MetadataValue.md("\n".join(f"- {m} : {n}" for m, n in sorted(compte.items()))),
            "fichier": dg.MetadataValue.path(str(fichier)),
        },
    )


@dg.asset_check(
    asset=sections_61_ema,
    description=f"Au moins {RATTACHES_MIN:.0%} des médicaments EMA sont reliés à leur 6.1 ; liste les autres.",
)
def sections_61_ema_rattaches(sections_61_ema: str) -> dg.AssetCheckResult:
    lignes = lire_parquet(Path(sections_61_ema))
    autres = [l for l in lignes if l["methode"] in SANS_TEXTE]
    part = 1 - len(autres) / len(lignes) if lignes else 0.0
    return dg.AssetCheckResult(
        passed=part >= RATTACHES_MIN,
        metadata={
            "part_rattaches": dg.MetadataValue.float(round(part, 4)),
            "non_rattaches": dg.MetadataValue.md(
                "\n".join(f"- {l['cis']} ({l['code_ema']}) : {l['methode']}" for l in autres[:50]) or "aucun"
            ),
        },
    )


# --- Découpage en excipients ----------------------------------------------------------------------


@dg.asset(
    group_name="transformation",
    description="Chaque section 6.1 découpée en excipients, une ligne par excipient mentionné, dans l'ordre du RCP : "
    "partie (noyau, pelliculage…), libellé brut, numéro E, précision, mélange qui le contient, trace "
    "(« peut contenir »), source (ansm ou ema), nom normalisé (minuscules, fautes fréquentes corrigées). "
    "Aucun classement ici. "
    "Renvoie le chemin du fichier Parquet.",
)
def excipients_bruts(
    context: dg.AssetExecutionContext, sections_61: str, sections_61_ema: str
) -> dg.MaterializeResult:
    lignes = []
    for source, fichier_sections in (("ansm", sections_61), ("ema", sections_61_ema)):
        for section in lire_parquet(Path(fichier_sections)):
            if section["methode"] in SANS_TEXTE:
                continue
            for ordre, excipient in enumerate(decouper_61(section["texte"]), start=1):
                lignes.append({"cis": section["cis"], "source": source, "ordre": ordre,
                               "nom_normalise": normaliser_nom(excipient["libelle"]),
                               "suspect": libelle_suspect(excipient), **excipient})

    fichier = dossier_donnees() / "intermediaire" / "excipients_bruts" / (
        Path(sections_61).name.replace("sections_61_", "excipients_bruts_")
    )
    ecrire_parquet(lignes, fichier, COLONNES_EXCIPIENTS, tri="cis, ordre")

    medicaments = {l["cis"] for l in lignes}
    context.log.info(f"{len(lignes)} lignes pour {len(medicaments)} médicaments")
    return dg.MaterializeResult(
        value=str(fichier),
        metadata={
            "lignes": len(lignes),
            "medicaments": len(medicaments),
            "medicaments_ema": len({l["cis"] for l in lignes if l["source"] == "ema"}),
            "aucun_excipient": sum(1 for l in lignes if l["aucun_excipient"]),
            "dans_un_melange": sum(1 for l in lignes if l["contenu_dans"]),
            "traces": sum(1 for l in lignes if l["trace"]),
            "avec_numero_e": sum(1 for l in lignes if l["numero_e"]),
            "suspects": sum(1 for l in lignes if l["suspect"]),
            "libelles_distincts": len({l["libelle"].lower() for l in lignes if l["libelle"]}),
            "fichier": dg.MetadataValue.path(str(fichier)),
        },
    )


@dg.asset_check(
    asset=excipients_bruts,
    description="Chaque médicament dont la 6.1 a été trouvée (ANSM ou EMA) a au moins une ligne "
    "(un excipient, ou « aucun »).",
    additional_ins={"sections_61": dg.AssetIn("sections_61"), "sections_61_ema": dg.AssetIn("sections_61_ema")},
)
def excipients_bruts_complets(excipients_bruts: str, sections_61: str, sections_61_ema: str) -> dg.AssetCheckResult:
    attendus = {
        s["cis"] for fichier in (sections_61, sections_61_ema)
        for s in lire_parquet(Path(fichier)) if s["methode"] not in SANS_TEXTE
    }
    presents = {l["cis"] for l in lire_parquet(Path(excipients_bruts))}
    manquants = sorted(attendus - presents)
    return dg.AssetCheckResult(
        passed=not manquants,
        metadata={"manquants": len(manquants), "exemples": dg.MetadataValue.md(", ".join(manquants[:50]) or "aucun")},
    )


@dg.asset_check(
    asset=excipients_bruts,
    description=f"Moins de {SUSPECTS_MAX:.0%} des libellés ressemblent à un découpage raté ; en donne des exemples.",
)
def excipients_bruts_suspects(excipients_bruts: str) -> dg.AssetCheckResult:
    lignes = lire_parquet(Path(excipients_bruts))
    suspects = [l for l in lignes if l["suspect"]]
    part = len(suspects) / len(lignes) if lignes else 0.0
    exemples = "\n".join(f"- {l['cis']} ({l['source']}) : {l['texte_source'][:150]}" for l in suspects[:30])
    return dg.AssetCheckResult(
        passed=part < SUSPECTS_MAX,
        metadata={
            "part_suspects": dg.MetadataValue.float(round(part, 4)),
            "suspects": len(suspects),
            "exemples": dg.MetadataValue.md(exemples or "aucun"),
        },
    )


# --- Classement dans les catégories suivies ---------------------------------------------------------


def presence(ligne: dict) -> str:
    if ligne["trace"]:
        return "trace"
    return "melange" if ligne["contenu_dans"] else "directe"


@dg.asset(
    group_name="transformation",
    description="Les catégories suivies (categories.yaml : lactose, gélatine, éthanol, soja…) présentes dans chaque "
    "médicament : une ligne par (médicament, catégorie), avec la présence la plus directe (directe, dans un "
    "mélange, trace « peut contenir »), la preuve (nom ou numéro E seul) et les libellés du RCP qui l'ont "
    "déclenchée. Renvoie le chemin du fichier Parquet.",
)
def excipients_classes(context: dg.AssetExecutionContext, excipients_bruts: str) -> dg.MaterializeResult:
    categories = charger_categories()
    trouves: dict[tuple[str, str], dict] = {}
    for ligne in lire_parquet(Path(excipients_bruts)):
        if ligne["aucun_excipient"]:
            continue
        for code, preuve in classer(ligne, categories)[0].items():
            cle = (ligne["cis"], code)
            resultat = trouves.setdefault(cle, {"cis": ligne["cis"], "source": ligne["source"], "categorie": code,
                                                "presence": "trace", "preuve": "numero_e", "libelles": []})
            if PRESENCES.index(presence(ligne)) < PRESENCES.index(resultat["presence"]):
                resultat["presence"] = presence(ligne)
            if preuve == "nom":
                resultat["preuve"] = "nom"
            if ligne["libelle"] not in resultat["libelles"]:
                resultat["libelles"].append(ligne["libelle"])
    lignes = [{**r, "libelles": " ; ".join(r["libelles"])} for r in trouves.values()]

    fichier = dossier_donnees() / "intermediaire" / "excipients_classes" / (
        Path(excipients_bruts).name.replace("excipients_bruts_", "excipients_classes_")
    )
    ecrire_parquet(lignes, fichier, COLONNES_CLASSES, tri="cis, categorie")

    tableau = ["| Catégorie | Médicaments | dont seulement dans un mélange | dont seulement en trace |", "|---|---|---|---|"]
    for c in categories:
        des = [l for l in lignes if l["categorie"] == c.code]
        tableau.append(f"| {c.libelle} | {len(des)} | {sum(l['presence'] == 'melange' for l in des)} "
                       f"| {sum(l['presence'] == 'trace' for l in des)} |")
    context.log.info(f"{len(lignes)} couples (médicament, catégorie)")
    return dg.MaterializeResult(
        value=str(fichier),
        metadata={
            "lignes": len(lignes),
            "medicaments": len({l["cis"] for l in lignes}),
            "par_categorie": dg.MetadataValue.md("\n".join(tableau)),
            "fichier": dg.MetadataValue.path(str(fichier)),
        },
    )


@dg.asset_check(
    asset=excipients_classes,
    description="Aucun nom à revoir : un nom qui contient une racine de catégorie (« alcool », « sucr »…) sans être "
    "ni classé ni exclu, ou un excipient classé par son seul numéro E (le nom dit autre chose). Avertissement : "
    "à examiner, puis à régler dans categories.yaml.",
    additional_ins={"excipients_bruts": dg.AssetIn("excipients_bruts")},
)
def excipients_classes_a_revoir(excipients_classes: str, excipients_bruts: str) -> dg.AssetCheckResult:
    categories = charger_categories()
    cas: dict[tuple[str, str, str], set[str]] = {}
    for ligne in lire_parquet(Path(excipients_bruts)):
        if ligne["aucun_excipient"]:
            continue
        trouvees, revoir = classer(ligne, categories)
        motifs = [(c, "racine sans classement") for c in revoir]
        motifs += [(c, f"numéro E seul ({ligne['numero_e']})") for c, p in trouvees.items() if p == "numero_e"]
        for code, raison in motifs:
            cas.setdefault((code, raison, ligne["libelle"]), set()).add(ligne["cis"])
    exemples = [f"- {code} · {raison} : « {libelle[:100]} » ({len(cis)} méd., ex. {min(cis)})"
                for (code, raison, libelle), cis in sorted(cas.items(), key=lambda x: -len(x[1]))]
    return dg.AssetCheckResult(
        passed=not cas,
        severity=dg.AssetCheckSeverity.WARN,
        metadata={"a_revoir": len(cas), "exemples": dg.MetadataValue.md("\n".join(exemples[:50]) or "aucun")},
    )
