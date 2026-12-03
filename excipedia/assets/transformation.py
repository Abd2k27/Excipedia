"""T : transformation des données brutes en tables propres.

Assets : sections_61 (le texte de la section 6.1 « Liste des excipients » de chaque RCP de l'ANSM),
excipients_bruts (cette liste découpée : une ligne par excipient mentionné).
Prévus : medicaments, groupes_generiques.
"""
from pathlib import Path

import dagster as dg
import duckdb

from excipedia.assets.extraction import dossier_donnees, lire_csv
from excipedia.parsing import VERSION_61, decouper_61, decoder_rcp, extraire_61, libelle_suspect

TROUVEES_MIN = 0.99  # part minimale des RCP dont la section 6.1 est trouvée (≈ 1,00 mesuré)
SUSPECTS_MAX = 0.02  # part maximale de libellés d'excipients qui ressemblent à un découpage raté (≈ 0,002 mesuré)

# Colonnes et types DuckDB de chaque table produite.
COLONNES_SECTIONS = {
    "cis": "VARCHAR", "sha256": "VARCHAR", "version": "INTEGER", "methode": "VARCHAR",
    "encodage_repare": "BOOLEAN", "texte": "VARCHAR",
}
COLONNES_EXCIPIENTS = {
    "cis": "VARCHAR", "ordre": "INTEGER", "partie": "VARCHAR", "libelle": "VARCHAR", "numero_e": "VARCHAR",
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


def resultats_precedents(dossier: Path) -> dict[tuple[str, str], dict]:
    """Lignes déjà calculées avec la méthode actuelle, par (cis, sha256), lues dans le fichier le plus récent.

    Un RCP dont le sha256 n'a pas changé a la même section 6.1, si la méthode d'extraction n'a pas changé
    non plus : d'où la version, sans laquelle une amélioration du code ne serait jamais appliquée.
    """
    fichiers = sorted(dossier.glob("*.parquet"), key=lambda f: f.stat().st_mtime)
    if not fichiers:
        return {}
    return {(l["cis"], l["sha256"]): l for l in lire_parquet(fichiers[-1]) if l.get("version") == VERSION_61}


@dg.asset(
    group_name="transformation",
    description="Texte de la section 6.1 « Liste des excipients » de chaque RCP de l'ANSM, une ligne par médicament "
    "(cis, sha256, methode, encodage_repare, texte). Renvoie le chemin du fichier Parquet.",
)
def sections_61(context: dg.AssetExecutionContext, rcp_bruts: str) -> dg.MaterializeResult:
    dossier = dossier_donnees() / "intermediaire" / "sections_61"
    precedents = resultats_precedents(dossier)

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


# --- Découpage en excipients ----------------------------------------------------------------------


@dg.asset(
    group_name="transformation",
    description="Chaque section 6.1 découpée en excipients, une ligne par excipient mentionné, dans l'ordre du RCP : "
    "partie (noyau, pelliculage…), libellé brut, numéro E, précision, mélange qui le contient, trace "
    "(« peut contenir »). Aucun regroupement ni classement ici. Renvoie le chemin du fichier Parquet.",
)
def excipients_bruts(context: dg.AssetExecutionContext, sections_61: str) -> dg.MaterializeResult:
    lignes = []
    for section in lire_parquet(Path(sections_61)):
        if section["methode"] == "introuvable":
            continue
        for ordre, excipient in enumerate(decouper_61(section["texte"]), start=1):
            lignes.append({"cis": section["cis"], "ordre": ordre, "suspect": libelle_suspect(excipient), **excipient})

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
    description="Chaque médicament dont la 6.1 a été trouvée a au moins une ligne (un excipient, ou « aucun »).",
    additional_ins={"sections_61": dg.AssetIn("sections_61")},
)
def excipients_bruts_complets(excipients_bruts: str, sections_61: str) -> dg.AssetCheckResult:
    attendus = {s["cis"] for s in lire_parquet(Path(sections_61)) if s["methode"] != "introuvable"}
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
    exemples = "\n".join(f"- {l['cis']} : {l['texte_source'][:150]}" for l in suspects[:30])
    return dg.AssetCheckResult(
        passed=part < SUSPECTS_MAX,
        metadata={
            "part_suspects": dg.MetadataValue.float(round(part, 4)),
            "suspects": len(suspects),
            "exemples": dg.MetadataValue.md(exemples or "aucun"),
        },
    )
