"""L : la publication, des fichiers à noms et colonnes fixes pour l'outil de recherche et les données ouvertes.

Les fichiers de data/intermediaire/ sont des fichiers de travail : leur nom porte la version du jeu ANSM et leurs
colonnes peuvent changer. data/publication/ est le contrat avec l'outil : mêmes noms à chaque version, colonnes
décrites dans docs/donnees-pour-le-site.md. Toute modification des colonnes fait monter VERSION_FORMAT.
"""
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

import dagster as dg
import duckdb

from excipedia.assets.extraction import dossier_donnees
from excipedia.assets.medicaments import chemin_membres
from excipedia.classement import charger_categories

VERSION_FORMAT = 2  # 2 : presences gagne declare_ansm et la présence « ansm_seulement »
BAISSE_MAX = 0.05  # baisse maximale, d'une publication à la suivante, du nombre de médicaments par catégorie

# Pour chaque fichier publié : la requête qui le produit, à partir des vues intermédiaires.
# L'ordre des colonnes et le tri sont ceux de la fiche.
REQUETES = {
    "medicaments": """
        SELECT m.cis, m.denomination, m.titulaire, m.code_atc, m.libelle_atc, m.procedure, m.disponibilite,
               m.source_composition, coalesce(s.sans_excipient, false) AS sans_excipient, m.url_rcp, m.date_rcp
        FROM medicaments m
        LEFT JOIN (SELECT cis, bool_or(aucun_excipient) AS sans_excipient FROM excipients_bruts GROUP BY cis) s
          USING (cis)
        ORDER BY cis""",
    "groupes": """
        SELECT code_groupe, libelle, code_atc, libelle_atc, membres_actifs, references_actives, comparable
        FROM groupes ORDER BY code_groupe::INTEGER""",
    "membres": "SELECT code_groupe, cis, role FROM membres ORDER BY code_groupe::INTEGER, cis",
    "categories": "SELECT code, libelle, note, ordre FROM categories ORDER BY ordre",
    # Les catégories trouvées dans la 6.1, plus celles que l'ANSM déclare et que la 6.1 ne montre pas (par prudence).
    "presences": """
        SELECT cis, categorie, presence, preuve, libelles, declare_ansm FROM (
            SELECT e.cis, e.categorie, e.presence, e.preuve, e.libelles, c.statut IS NOT NULL AS declare_ansm
            FROM excipients_classes e
            LEFT JOIN concordance c ON c.cis = e.cis AND c.categorie = e.categorie AND c.statut = 'accord'
            UNION ALL
            SELECT cis, categorie, 'ansm_seulement', 'ansm', libelles_ansm, true
            FROM concordance WHERE statut = 'declare_non_trouve')
        ORDER BY cis, categorie""",
    "excipients": """
        SELECT cis, ordre, partie, libelle, numero_e, precision, contenu_dans, trace
        FROM excipients_bruts WHERE NOT aucun_excipient ORDER BY cis, ordre""",
    "declarations_ansm": """
        SELECT cis, code, libelle, categorie FROM excipients_effet_notoire ORDER BY cis, code::INTEGER, categorie""",
    # Ajout sans changement de format : un fichier de plus ne gêne pas les lecteurs existants.
    "comparaisons": """
        SELECT code_groupe, categorie, membres_connus, avec, sans, sans_disponibles, inconnus, statut
        FROM comparaison_groupes ORDER BY code_groupe::INTEGER, categorie""",
}

SOURCES = [
    "ANSM, jeu « ANSM Open Data » (data.gouv.fr), Licence Ouverte 2.0",
    "EMA (Agence européenne des médicaments), résumés des caractéristiques du produit en français",
]
AVERTISSEMENT = (
    "Excipedia informe ; il ne remplace ni le RCP officiel ni l'avis d'un pharmacien ou d'un médecin. "
    "Données extraites automatiquement, sans caution de l'ANSM ni de l'EMA."
)


def dossier_publication() -> Path:
    return dossier_donnees() / "publication"


def publier(entrees: dict[str, str], dossier: Path, jeu_ansm: str) -> dict[str, int]:
    """Écrit les fichiers publiés et meta.json dans un dossier temporaire, puis remplace le dossier d'un coup.

    entrees : {vue intermédiaire : chemin Parquet}. Renvoie le nombre de lignes de chaque fichier.
    """
    temporaire = dossier.with_name(dossier.name + ".tmp")
    shutil.rmtree(temporaire, ignore_errors=True)
    temporaire.mkdir(parents=True)
    lignes = {}
    ancien = dossier / "meta.json"
    precedent = json.loads(ancien.read_text(encoding="utf-8")) if ancien.exists() else None
    with duckdb.connect() as base:
        for vue, chemin in entrees.items():
            base.execute(f"CREATE VIEW {vue} AS SELECT * FROM read_parquet('{chemin}')")
        base.execute("CREATE TABLE categories (code VARCHAR, libelle VARCHAR, note VARCHAR, ordre INTEGER)")
        base.executemany("INSERT INTO categories VALUES (?, ?, ?, ?)",
                         [[c.code, c.libelle, " ".join(c.note.split()), i + 1]
                          for i, c in enumerate(charger_categories())])
        for nom, requete in REQUETES.items():
            base.execute(f"COPY ({requete}) TO '{temporaire / nom}.parquet' (FORMAT parquet)")
            lignes[nom] = base.execute(f"SELECT count(*) FROM '{temporaire / nom}.parquet'").fetchall()[0][0]
        par_categorie = dict(base.execute(
            f"SELECT categorie, count(DISTINCT cis) FROM '{temporaire}/presences.parquet' "
            "WHERE presence <> 'ansm_seulement' GROUP BY categorie ORDER BY categorie").fetchall())

    version = Path(jeu_ansm).name  # « 2026-11-10_fcf9fed5 » : date de publication et début du sha1 du zip
    meta = {
        "version_format": VERSION_FORMAT,
        "jeu_ansm": version,
        "date_jeu_ansm": version.split("_")[0],
        "genere_le": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "lignes": lignes,
        "medicaments_par_categorie": par_categorie,
        "precedent": {k: precedent.get(k) for k in ("jeu_ansm", "genere_le", "lignes", "medicaments_par_categorie")}
        if precedent else None,
        "sources": SOURCES,
        "avertissement": AVERTISSEMENT,
    }
    (temporaire / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    shutil.rmtree(dossier, ignore_errors=True)
    temporaire.rename(dossier)
    return lignes


@dg.asset(
    group_name="chargement",
    description="Les fichiers publiés pour l'outil de recherche (data/publication/) : medicaments, groupes, membres, "
    "categories, presences, excipients, declarations_ansm, comparaisons (Parquet, noms et colonnes fixes) et meta.json "
    "(version du jeu ANSM, version du format). Décrits dans docs/donnees-pour-le-site.md. Renvoie le dossier.",
)
def publication(
    context: dg.AssetExecutionContext, jeu_ansm: str, medicaments: str, groupes_generiques: str,
    excipients_bruts: str, excipients_classes: str, excipients_effet_notoire: str, concordance_ansm: str,
    comparaison_groupes: str,
) -> dg.MaterializeResult:
    dossier = dossier_publication()
    lignes = publier({
        "medicaments": medicaments, "groupes": groupes_generiques,
        "membres": str(chemin_membres(groupes_generiques)), "excipients_bruts": excipients_bruts,
        "excipients_classes": excipients_classes, "excipients_effet_notoire": excipients_effet_notoire,
        "concordance": concordance_ansm, "comparaison_groupes": comparaison_groupes,
    }, dossier, jeu_ansm)
    context.log.info(f"Publié dans {dossier} : {lignes}")
    return dg.MaterializeResult(
        value=str(dossier),
        metadata={
            **{f"lignes_{nom}": n for nom, n in lignes.items()},
            "version_format": VERSION_FORMAT,
            "dossier": dg.MetadataValue.path(str(dossier)),
        },
    )


# Ce que l'outil suppose sans le vérifier : chaque requête renvoie les lignes en faute.
COHERENCE = {
    "cis_en_double": "SELECT cis FROM medicaments GROUP BY cis HAVING count(*) > 1",
    "membre_inconnu": "SELECT cis FROM membres WHERE cis NOT IN (SELECT cis FROM medicaments)",
    "groupe_inconnu": "SELECT code_groupe FROM membres WHERE code_groupe NOT IN (SELECT code_groupe FROM groupes)",
    "medicament_sans_groupe": "SELECT cis FROM medicaments WHERE cis NOT IN (SELECT cis FROM membres)",
    "presence_medicament_inconnu": "SELECT cis FROM presences WHERE cis NOT IN (SELECT cis FROM medicaments)",
    "presence_categorie_inconnue": "SELECT categorie FROM presences WHERE categorie NOT IN (SELECT code FROM categories)",
    "presence_sans_composition": """SELECT cis FROM presences JOIN medicaments USING (cis)
                                    WHERE source_composition NOT IN ('ansm', 'ema')""",
    "presence_en_double": "SELECT cis FROM presences GROUP BY cis, categorie HAVING count(*) > 1",
    "composition_vide": """SELECT cis FROM medicaments WHERE source_composition IN ('ansm', 'ema')
                           AND NOT sans_excipient AND cis NOT IN (SELECT cis FROM excipients)""",
    "excipient_medicament_inconnu": "SELECT cis FROM excipients WHERE cis NOT IN (SELECT cis FROM medicaments)",
    "declaration_categorie_inconnue": """SELECT categorie FROM declarations_ansm
                                         WHERE categorie NOT IN (SELECT code FROM categories)""",
    "comparaison_groupe_non_comparable": """SELECT code_groupe FROM comparaisons
                                            WHERE code_groupe NOT IN (SELECT code_groupe FROM groupes WHERE comparable)""",
    "comparaison_categorie_inconnue": """SELECT categorie FROM comparaisons
                                         WHERE categorie NOT IN (SELECT code FROM categories)""",
    "comparaison_comptes_faux": """SELECT code_groupe FROM comparaisons WHERE avec < 1 OR sans < 0
                                   OR avec + sans <> membres_connus OR sans_disponibles > sans
                                   OR statut <> CASE WHEN sans = 0 THEN 'tous' ELSE 'variable' END""",
    # Les comptes doivent se retrouver dans presences : l'outil affiche les deux.
    "comparaison_desaccord_presences": """
        SELECT c.code_groupe FROM comparaisons c WHERE c.avec <> (
            SELECT count(DISTINCT p.cis) FROM presences p JOIN membres mb USING (cis) JOIN medicaments m USING (cis)
            WHERE mb.code_groupe = c.code_groupe AND p.categorie = c.categorie
              AND m.source_composition IN ('ansm', 'ema'))""",
}


def problemes_de_coherence(dossier: Path) -> dict[str, list]:
    with duckdb.connect() as base:
        for nom in REQUETES:
            base.execute(f"CREATE VIEW {nom} AS SELECT * FROM read_parquet('{dossier / nom}.parquet')")
        return {nom: [r[0] for r in base.execute(requete).fetchall()] for nom, requete in COHERENCE.items()}


@dg.asset_check(
    asset=publication,
    description="Les fichiers publiés se tiennent : chaque cis, groupe et catégorie cité existe, chaque médicament "
    "est dans un groupe, aucune catégorie n'est donnée pour un médicament sans composition complète, chaque "
    "médicament à composition connue a au moins un excipient (ou « aucun excipient »).",
)
def publication_coherente(publication: str) -> dg.AssetCheckResult:
    problemes = problemes_de_coherence(Path(publication))
    return dg.AssetCheckResult(
        passed=not any(problemes.values()),
        metadata={nom: dg.MetadataValue.md(", ".join(map(str, fautes[:20])) or "aucun")
                  for nom, fautes in problemes.items()},
    )


def baisses(meta: dict) -> list[str]:
    """Ce qui a baissé de plus de BAISSE_MAX depuis la publication précédente : médicaments, ou médicaments d'une
    catégorie. Une baisse brutale trahit souvent une régression (motif cassé, format de l'ANSM changé)."""
    precedent = meta.get("precedent") or {}
    avant = {"medicaments": (precedent.get("lignes") or {}).get("medicaments"),
             **(precedent.get("medicaments_par_categorie") or {})}
    apres = {"medicaments": meta["lignes"]["medicaments"], **meta["medicaments_par_categorie"]}
    return [f"{nom} : {avant[nom]} → {apres.get(nom, 0)}" for nom in sorted(avant)
            if avant[nom] and apres.get(nom, 0) < avant[nom] * (1 - BAISSE_MAX)]


@dg.asset_check(
    asset=publication,
    description=f"Rien ne baisse de plus de {BAISSE_MAX:.0%} depuis la publication précédente (nombre de "
    "médicaments, et de médicaments par catégorie). Avertissement : une baisse peut être réelle (retraits).",
)
def publication_stable(publication: str) -> dg.AssetCheckResult:
    meta = json.loads((Path(publication) / "meta.json").read_text(encoding="utf-8"))
    trouvees = baisses(meta)
    return dg.AssetCheckResult(
        passed=not trouvees,
        severity=dg.AssetCheckSeverity.WARN,
        metadata={
            "comparee_a": (meta.get("precedent") or {}).get("genere_le") or "aucune publication précédente",
            "baisses": dg.MetadataValue.md("\n".join(f"- {b}" for b in trouvees) or "aucune"),
        },
    )
