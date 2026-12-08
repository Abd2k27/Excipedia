"""Analyse : dans un groupe de génériques, changer de médicament change-t-il l'exposition à une catégorie ?

Un groupe de génériques réunit des médicaments substituables (même substance, même dose, même forme). Pour chaque
groupe et chaque catégorie, on compte les membres qui la contiennent et ceux qui ne la contiennent pas.

Règles, toutes prudentes (on n'affirme jamais « sans » à tort) :
- seuls comptent les membres dont la composition est connue (6.1 lue en entier, ANSM ou EMA) ; les autres sont
  comptés à part dans `inconnus` ;
- « contient » : présence directe, dans un mélange, à l'état de traces, ou déclarée par la seule ANSM ;
- un groupe n'est comparé que s'il a au moins deux membres de composition connue.
"""
from pathlib import Path

import dagster as dg
import duckdb

from excipedia.assets.extraction import dossier_donnees
from excipedia.assets.medicaments import chemin_membres
from excipedia.assets.transformation import lire_parquet
from excipedia.classement import charger_categories

COLONNES_COMPARAISON = [
    "code_groupe", "categorie", "membres_connus", "avec", "sans", "sans_disponibles", "inconnus", "statut",
]
EXEMPLES = ("lactose", "dioxyde_de_titane", "colorants_azoiques", "gelatine")

# Vues attendues : medicaments, groupes, membres, excipients_classes, concordance.
REQUETE_BASE = """
    CREATE TEMP VIEW connus AS
        SELECT mb.code_groupe, mb.cis, coalesce(m.disponibilite, '') <> 'INDISPONIBLE' AS disponible
        FROM membres mb JOIN medicaments m USING (cis) JOIN groupes g USING (code_groupe)
        WHERE g.comparable AND m.source_composition IN ('ansm', 'ema');
    CREATE TEMP VIEW compares AS
        SELECT g.code_groupe, count(c.cis) AS membres_connus,
               (SELECT count(*) FROM membres mb JOIN medicaments m USING (cis)
                WHERE mb.code_groupe = g.code_groupe AND m.source_composition NOT IN ('ansm', 'ema')) AS inconnus
        FROM groupes g JOIN connus c USING (code_groupe)
        GROUP BY g.code_groupe HAVING count(c.cis) >= 2;
    CREATE TEMP VIEW contient AS
        SELECT cis, categorie FROM excipients_classes
        UNION SELECT cis, categorie FROM concordance WHERE statut = 'declare_non_trouve';
    CREATE TEMP VIEW comparaisons AS
        SELECT code_groupe, categorie, membres_connus, avec, membres_connus - avec AS sans,
               sans_disponibles, inconnus, CASE WHEN avec = membres_connus THEN 'tous' ELSE 'variable' END AS statut
        FROM (
            SELECT p.code_groupe, k.code AS categorie, p.membres_connus, p.inconnus,
                   count(*) FILTER (WHERE ct.cis IS NOT NULL) AS avec,
                   count(*) FILTER (WHERE ct.cis IS NULL AND c.disponible) AS sans_disponibles
            FROM compares p JOIN connus c USING (code_groupe) CROSS JOIN categories k
            LEFT JOIN contient ct ON ct.cis = c.cis AND ct.categorie = k.code
            GROUP BY ALL)
        WHERE avec > 0;
"""


def ouvrir(entrees: dict[str, str]) -> duckdb.DuckDBPyConnection:
    """Une base en mémoire avec les vues intermédiaires, les catégories et les vues de l'analyse."""
    base = duckdb.connect()
    for vue, chemin in entrees.items():
        base.execute(f"CREATE VIEW {vue} AS SELECT * FROM read_parquet('{chemin}')")
    base.execute("CREATE TABLE categories (code VARCHAR, ordre INTEGER)")
    base.executemany("INSERT INTO categories VALUES (?, ?)",
                     [[c.code, i + 1] for i, c in enumerate(charger_categories())])
    base.execute(REQUETE_BASE)
    return base


def entrees_de(medicaments: str, groupes_generiques: str, excipients_classes: str, concordance_ansm: str):
    return {"medicaments": medicaments, "groupes": groupes_generiques,
            "membres": str(chemin_membres(groupes_generiques)), "excipients_classes": excipients_classes,
            "concordance": concordance_ansm}


def pourcent(n: int, total: int) -> str:
    return f"{100 * n / total:.0f} %".replace(".", ",") if total else "–"


def chiffres(base: duckdb.DuckDBPyConnection) -> dict:
    """Le résultat clé et le tableau par catégorie."""
    compares = base.execute("SELECT count(*) FROM compares").fetchall()[0][0]
    variables = base.execute(
        "SELECT count(DISTINCT code_groupe) FROM comparaisons WHERE statut = 'variable'").fetchall()[0][0]
    variables_disponibles = base.execute("""SELECT count(DISTINCT code_groupe) FROM comparaisons
                                            WHERE statut = 'variable' AND sans_disponibles > 0""").fetchall()[0][0]
    par_categorie = base.execute("""
        SELECT k.code, count(c.code_groupe), count(*) FILTER (WHERE c.statut = 'variable'),
               count(*) FILTER (WHERE c.statut = 'variable' AND c.sans_disponibles > 0)
        FROM categories k LEFT JOIN comparaisons c ON c.categorie = k.code
        GROUP BY k.code, k.ordre ORDER BY 3 DESC, k.ordre""").fetchall()
    return {"groupes_compares": compares, "groupes_variables": variables,
            "groupes_variables_disponibles": variables_disponibles, "par_categorie": par_categorie}


def exemples(base: duckdb.DuckDBPyConnection) -> list[tuple]:
    """Pour quelques catégories : le groupe variable le plus fourni, avec ses médicaments avec et sans."""
    trouves = []
    for categorie in EXEMPLES:
        groupe = base.execute("""
            SELECT c.code_groupe, g.libelle, c.avec, c.sans FROM comparaisons c JOIN groupes g USING (code_groupe)
            WHERE c.categorie = ? AND c.statut = 'variable' AND c.sans_disponibles > 0
            ORDER BY least(c.avec, c.sans) DESC, c.membres_connus DESC, c.code_groupe::INTEGER LIMIT 1""",
                              [categorie]).fetchall()
        if groupe:
            trouves.append((categorie, *groupe[0]))
    return trouves


def ecrire_resultats(base: duckdb.DuckDBPyConnection, fichier: Path, jeu_ansm: str) -> dict:
    c = chiffres(base)
    libelles = {k.code: k.libelle for k in charger_categories()}
    n, v, vd = c["groupes_compares"], c["groupes_variables"], c["groupes_variables_disponibles"]
    lignes = [
        "# Résultats : changer de générique change-t-il les excipients ?",
        "",
        f"*Page générée automatiquement par l'asset `resultats` (jeu ANSM `{Path(jeu_ansm).name}`). "
        "Ne pas modifier à la main.*",
        "",
        "## Le résultat clé",
        "",
        f"**Dans {v} groupes de génériques sur {n} ({pourcent(v, n)}), changer de générique change l'exposition "
        "à au moins une des catégories suivies** : certains médicaments du groupe la contiennent, d'autres non.",
        "",
        f"Dans {vd} de ces groupes ({pourcent(vd, n)} des {n}), au moins une version sans la catégorie n'est pas "
        "déclarée indisponible.",
        "",
        "## Par catégorie",
        "",
        "*Groupes concernés* : au moins un médicament du groupe contient la catégorie. *Variable* : certains en "
        "contiennent, d'autres non ; il existe donc une version sans dans le groupe.",
        "",
        "| Catégorie | Groupes concernés | Variable | Part | Variable, version sans disponible |",
        "|---|---|---|---|---|",
    ]
    for code, concernes, variables, disponibles in c["par_categorie"]:
        lignes.append(f"| {libelles[code]} | {concernes} | {variables} | {pourcent(variables, concernes)} "
                      f"| {disponibles} |")
    lignes += ["", "## Exemples", ""]
    for categorie, code_groupe, libelle, avec, sans in exemples(base):
        lignes.append(f"- **{libelles[categorie]}** — groupe {code_groupe}, {libelle.rstrip('. ')} : {avec} médicament(s) "
                      f"avec, {sans} sans.")
    lignes += [
        "",
        "## Comment lire ces chiffres",
        "",
        f"- Un groupe est comparé s'il a au moins deux médicaments dont la composition est connue (section 6.1 du "
        f"RCP lue en entier, ANSM ou EMA) : {n} groupes.",
        "- « Contient » compte la présence directe, dans un mélange (lactose dans un pelliculage), à l'état de "
        "traces, et les catégories que seule l'ANSM déclare. On n'affirme donc jamais « sans » à tort ; l'erreur "
        "possible est dans l'autre sens.",
        "- On compare la présence, pas la quantité.",
        "- Ces chiffres informent ; ils ne remplacent ni le RCP officiel ni l'avis d'un pharmacien ou d'un médecin.",
        "",
    ]
    fichier.parent.mkdir(parents=True, exist_ok=True)
    fichier.write_text("\n".join(lignes), encoding="utf-8")
    return c


@dg.asset(
    group_name="analyse",
    description="Une ligne par (groupe de génériques comparable, catégorie contenue par au moins un membre) : "
    "membres de composition connue, avec, sans, sans et disponibles, inconnus, statut « tous » ou « variable ». "
    "Renvoie le chemin du fichier Parquet.",
)
def comparaison_groupes(
    context: dg.AssetExecutionContext, medicaments: str, groupes_generiques: str, excipients_classes: str,
    concordance_ansm: str,
) -> dg.MaterializeResult:
    fichier = dossier_donnees() / "intermediaire" / "comparaison_groupes" / (
        Path(medicaments).name.replace("medicaments_", "comparaison_groupes_"))
    fichier.parent.mkdir(parents=True, exist_ok=True)
    with ouvrir(entrees_de(medicaments, groupes_generiques, excipients_classes, concordance_ansm)) as base:
        base.execute(f"""COPY (SELECT {', '.join(COLONNES_COMPARAISON)} FROM comparaisons
                         ORDER BY code_groupe::INTEGER, categorie) TO '{fichier}' (FORMAT parquet)""")
        c = chiffres(base)
    context.log.info(f"{c['groupes_variables']} groupes variables sur {c['groupes_compares']}")
    return dg.MaterializeResult(
        value=str(fichier),
        metadata={
            "lignes": len(lire_parquet(fichier)),
            "groupes_compares": c["groupes_compares"],
            "groupes_variables": c["groupes_variables"],
            "fichier": dg.MetadataValue.path(str(fichier)),
        },
    )


def chemin_resultats() -> Path:
    """docs/resultats.md, à côté du dossier des données (data/ → ./docs ; dans les tests, un dossier temporaire)."""
    return dossier_donnees().parent / "docs" / "resultats.md"


@dg.asset(
    group_name="analyse",
    deps=[comparaison_groupes],
    description="La page docs/resultats.md : résultat clé, tableau par catégorie, exemples. Renvoie son chemin.",
)
def resultats(
    context: dg.AssetExecutionContext, jeu_ansm: str, medicaments: str, groupes_generiques: str,
    excipients_classes: str, concordance_ansm: str,
) -> dg.MaterializeResult:
    fichier = chemin_resultats()
    with ouvrir(entrees_de(medicaments, groupes_generiques, excipients_classes, concordance_ansm)) as base:
        c = ecrire_resultats(base, fichier, jeu_ansm)
    n, v = c["groupes_compares"], c["groupes_variables"]
    context.log.info(f"Résultat clé : {v}/{n} groupes ({pourcent(v, n)})")
    return dg.MaterializeResult(
        value=str(fichier),
        metadata={"resultat_cle": f"{v}/{n} groupes ({pourcent(v, n)})",
                  "page": dg.MetadataValue.path(str(fichier))},
    )
