"""T : transformation des données brutes en tables propres.

Assets : sections_61 (le texte de la section 6.1 « Liste des excipients » de chaque RCP de l'ANSM).
Prévus : excipients_bruts, medicaments, groupes_generiques.
"""
from pathlib import Path

import dagster as dg
import duckdb

from excipedia.assets.extraction import dossier_donnees, lire_csv
from excipedia.parsing import decoder_rcp, extraire_61

TROUVEES_MIN = 0.99  # part minimale des RCP dont la section 6.1 est trouvée (≈ 1,00 mesuré)

COLONNES_SECTIONS = ["cis", "sha256", "methode", "encodage_repare", "texte"]


def lire_parquet(fichier: Path) -> list[dict]:
    """Lit un fichier Parquet en liste de dictionnaires (une par ligne)."""
    with duckdb.connect() as base:
        resultat = base.execute("SELECT * FROM read_parquet(?)", [str(fichier)])
        noms = [c[0] for c in resultat.description]
        return [dict(zip(noms, ligne)) for ligne in resultat.fetchall()]


def ecrire_parquet(lignes: list[dict], fichier: Path) -> None:
    """Écrit les lignes dans un fichier Parquet, d'un coup (fichier temporaire puis renommage)."""
    fichier.parent.mkdir(parents=True, exist_ok=True)
    temporaire = fichier.with_suffix(".tmp")
    with duckdb.connect() as base:
        base.execute(
            "CREATE TABLE sections (cis VARCHAR, sha256 VARCHAR, methode VARCHAR, encodage_repare BOOLEAN, texte VARCHAR)"
        )
        base.executemany(
            "INSERT INTO sections VALUES (?, ?, ?, ?, ?)", [[l[c] for c in COLONNES_SECTIONS] for l in lignes]
        )
        base.execute(f"COPY (SELECT * FROM sections ORDER BY cis) TO '{temporaire}' (FORMAT parquet)")
    temporaire.rename(fichier)


def resultats_precedents(dossier: Path) -> dict[tuple[str, str], dict]:
    """Lignes déjà calculées, par (cis, sha256), lues dans le fichier le plus récent du dossier.

    Un RCP dont le sha256 n'a pas changé a forcément la même section 6.1 : inutile de la relire.
    """
    fichiers = sorted(dossier.glob("*.parquet"), key=lambda f: f.stat().st_mtime)
    if not fichiers:
        return {}
    return {(l["cis"], l["sha256"]): l for l in lire_parquet(fichiers[-1])}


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
        lignes.append({"cis": rcp["cis"], "sha256": rcp["sha256"], "methode": methode,
                       "encodage_repare": repare, "texte": texte})

    # Même nom que l'index des RCP, donc propre à la version du jeu ANSM.
    fichier = dossier / f"{Path(rcp_bruts).stem.replace('index_', 'sections_61_')}.parquet"
    ecrire_parquet(lignes, fichier)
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
