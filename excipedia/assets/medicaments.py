"""T : les médicaments, leurs groupes de génériques et les excipients à effet notoire déclarés par l'ANSM.

Assets : medicaments (une ligne par générique actif, avec la source de sa composition et le lien vers son RCP),
groupes_generiques (les groupes et leurs membres actifs), excipients_effet_notoire (ce que l'ANSM déclare, relié
aux catégories suivies). Tout est relié par le code CIS, jamais par le nom.
"""
from pathlib import Path

import dagster as dg

from excipedia.assets.extraction import dossier_donnees, lire_csv, rcp_a_avoir
from excipedia.assets.transformation import SANS_TEXTE, ecrire_parquet, lire_parquet
from excipedia.classement import charger_categories, classer, normaliser_nom

INCOMPLETS_MAX = 0.005  # part maximale de médicaments sans composition complète (≈ 0,002 mesuré)

COLONNES_MEDICAMENTS = {
    "cis": "VARCHAR", "denomination": "VARCHAR", "procedure": "VARCHAR", "statut_amm": "VARCHAR",
    "disponibilite": "VARCHAR", "code_ema": "VARCHAR", "titulaire": "VARCHAR", "code_atc": "VARCHAR",
    "libelle_atc": "VARCHAR", "een": "VARCHAR", "source_composition": "VARCHAR", "url_rcp": "VARCHAR",
    "date_rcp": "VARCHAR",
}
COLONNES_GROUPES = {
    "code_groupe": "VARCHAR", "libelle": "VARCHAR", "code_atc": "VARCHAR", "libelle_atc": "VARCHAR",
    "membres_actifs": "INTEGER", "references_actives": "INTEGER", "comparable": "BOOLEAN",
}
COLONNES_MEMBRES = {"code_groupe": "VARCHAR", "cis": "VARCHAR", "role": "VARCHAR"}
COLONNES_EEN = {"cis": "VARCHAR", "code": "VARCHAR", "libelle": "VARCHAR", "categorie": "VARCHAR"}

# source_composition :
#   ansm                 la 6.1 vient du RCP de l'ANSM
#   ema                  la 6.1 vient du RCP de l'EMA
#   incomplete           pas de 6.1 : seuls les excipients à effet notoire déclarés par l'ANSM sont connus
#   incomplete_inconnue  pas de 6.1, et l'ANSM ne dit pas s'il y a des excipients à effet notoire
SOURCES_INCOMPLETES = ("incomplete", "incomplete_inconnue")


def table(jeu_ansm: str, nom: str) -> list[dict]:
    return lire_csv(Path(jeu_ansm) / "extrait" / nom / "data.csv")


def cis_avec_61(fichier_sections: str) -> set[str]:
    return {s["cis"] for s in lire_parquet(Path(fichier_sections)) if s["methode"] not in SANS_TEXTE}


def source_composition(cis: str, een: str, ansm: set[str], ema: set[str]) -> str:
    if cis in ansm:
        return "ansm"
    if cis in ema:
        return "ema"
    return "incomplete_inconnue" if een == "NON_RENSEIGNE" else "incomplete"


@dg.asset(
    group_name="transformation",
    description="Une ligne par médicament actif d'un groupe de génériques : dénomination, titulaire, ATC, "
    "disponibilité, source de la composition (ansm, ema, incomplete, incomplete_inconnue) et lien vers le RCP "
    "officiel. Renvoie le chemin du fichier Parquet.",
)
def medicaments(
    context: dg.AssetExecutionContext, jeu_ansm: str, sections_61: str, sections_61_ema: str, rcp_ema: str
) -> dg.MaterializeResult:
    specialites = {r["cis"]: r for r in table(jeu_ansm, "specialite")}
    atc = {r["code"]: r for r in table(jeu_ansm, "atc")}
    atc_de = {r["cis"]: atc.get(r["code_atc"], {}) for r in table(jeu_ansm, "specialite_atc")}
    titulaire_de: dict[str, dict] = {}
    for r in table(jeu_ansm, "specialite_titulaire"):  # le plus récent si plusieurs
        if r["date_debut"] >= titulaire_de.get(r["cis"], {}).get("date_debut", ""):
            titulaire_de[r["cis"]] = r
    rcp_ansm = {r["cis"]: r for r in table(jeu_ansm, "document") if r["type"] == "rcp"}
    rcp_eu = {r["cis"]: r for r in lire_csv(Path(rcp_ema)) if r["url"]}
    ansm, ema = cis_avec_61(sections_61), cis_avec_61(sections_61_ema)

    lignes = []
    for a_avoir in rcp_a_avoir(Path(jeu_ansm) / "extrait"):  # actifs et dans un groupe, comme rcp_bruts
        cis = a_avoir["cis"]
        s = specialites[cis]
        source = source_composition(cis, s["een"], ansm, ema)
        if cis in rcp_ansm:
            url, date = rcp_ansm[cis]["url"], rcp_ansm[cis]["date_modification"][:10]
        elif cis in rcp_eu:
            url, date = rcp_eu[cis]["url"], rcp_eu[cis]["date_maj"][:10]
        else:
            url, date = None, None
        lignes.append({
            **{k: s[k] or None for k in ("cis", "denomination", "procedure", "statut_amm", "disponibilite",
                                         "code_ema", "een")},
            "titulaire": titulaire_de.get(cis, {}).get("raison_sociale"),
            "code_atc": atc_de.get(cis, {}).get("libelle_abr"),
            "libelle_atc": atc_de.get(cis, {}).get("libelle_court"),
            "source_composition": source, "url_rcp": url, "date_rcp": date,
        })

    fichier = dossier_donnees() / "intermediaire" / "medicaments" / f"medicaments_{Path(jeu_ansm).name}.parquet"
    ecrire_parquet(lignes, fichier, COLONNES_MEDICAMENTS, tri="cis")

    compte: dict[str, int] = {}
    for ligne in lignes:
        compte[ligne["source_composition"]] = compte.get(ligne["source_composition"], 0) + 1
    context.log.info(f"{len(lignes)} médicaments : {compte}")
    return dg.MaterializeResult(
        value=str(fichier),
        metadata={
            "medicaments": len(lignes),
            "sources": dg.MetadataValue.md("\n".join(f"- {s} : {n}" for s, n in sorted(compte.items()))),
            "sans_lien_rcp": sum(1 for l in lignes if not l["url_rcp"]),
            "fichier": dg.MetadataValue.path(str(fichier)),
        },
    )


@dg.asset_check(
    asset=medicaments,
    description=f"Au plus {INCOMPLETS_MAX:.1%} des médicaments n'ont pas de composition complète (ni 6.1 ANSM, "
    "ni 6.1 EMA) ; les liste.",
)
def medicaments_incomplets(medicaments: str) -> dg.AssetCheckResult:
    lignes = lire_parquet(Path(medicaments))
    incomplets = [l for l in lignes if l["source_composition"] in SOURCES_INCOMPLETES]
    part = len(incomplets) / len(lignes) if lignes else 1.0
    return dg.AssetCheckResult(
        passed=part <= INCOMPLETS_MAX,
        metadata={
            "part_incomplets": dg.MetadataValue.float(round(part, 4)),
            "incomplets": dg.MetadataValue.md(
                "\n".join(f"- {l['cis']} {l['denomination']} ({l['source_composition']}, een {l['een']})"
                          for l in incomplets[:50]) or "aucun"
            ),
        },
    )


# --- Groupes de génériques -------------------------------------------------------------------------


def chemin_membres(fichier_groupes: str) -> Path:
    fichier = Path(fichier_groupes)
    return fichier.with_name(fichier.name.replace("groupes_generiques_", "membres_groupes_"))


@dg.asset(
    group_name="transformation",
    description="Les groupes de génériques qui ont au moins un membre actif (code, libellé, ATC, nombre de membres "
    "et de références actifs, comparable = au moins 2 membres actifs) et, dans un second fichier "
    "« membres_groupes_… », leurs membres actifs avec leur rôle. Un médicament peut être dans plusieurs groupes. "
    "Renvoie le chemin du fichier des groupes.",
)
def groupes_generiques(context: dg.AssetExecutionContext, jeu_ansm: str, medicaments: str) -> dg.MaterializeResult:
    actifs = {m["cis"] for m in lire_parquet(Path(medicaments))}
    atc = {r["code"]: r for r in table(jeu_ansm, "atc")}
    membres = sorted(
        {(r["code_groupe"], r["cis"], r["role"]) for r in table(jeu_ansm, "specialite_groupe_generique")
         if r["cis"] in actifs}
    )
    par_groupe: dict[str, list[tuple]] = {}
    for m in membres:
        par_groupe.setdefault(m[0], []).append(m)
    lignes_groupes = []
    for g in table(jeu_ansm, "groupe_generique"):
        siens = par_groupe.get(g["code_groupe"])
        if not siens:
            continue
        n_cis = len({m[1] for m in siens})
        lignes_groupes.append({
            "code_groupe": g["code_groupe"], "libelle": g["libelle"],
            "code_atc": atc.get(g["code_atc"], {}).get("libelle_abr"),
            "libelle_atc": atc.get(g["code_atc"], {}).get("libelle_court"),
            "membres_actifs": n_cis, "references_actives": sum(1 for m in siens if m[2] == "REFERENCE"),
            "comparable": n_cis >= 2,
        })

    fichier = dossier_donnees() / "intermediaire" / "groupes_generiques" / (
        f"groupes_generiques_{Path(jeu_ansm).name}.parquet"
    )
    ecrire_parquet(lignes_groupes, fichier, COLONNES_GROUPES, tri="code_groupe::INTEGER")
    ecrire_parquet([dict(zip(COLONNES_MEMBRES, m)) for m in membres], chemin_membres(str(fichier)),
                   COLONNES_MEMBRES, tri="code_groupe::INTEGER, cis")

    comparables = [g for g in lignes_groupes if g["comparable"]]
    context.log.info(f"{len(lignes_groupes)} groupes, dont {len(comparables)} comparables")
    return dg.MaterializeResult(
        value=str(fichier),
        metadata={
            "groupes": len(lignes_groupes),
            "comparables": len(comparables),
            "membres": len(membres),
            "sans_reference_active": sum(1 for g in lignes_groupes if not g["references_actives"]),
            "fichier": dg.MetadataValue.path(str(fichier)),
            "membres_fichier": dg.MetadataValue.path(str(chemin_membres(str(fichier)))),
        },
    )


@dg.asset_check(
    asset=groupes_generiques,
    description="Chaque médicament est dans au moins un groupe, et chaque membre d'un groupe est un médicament connu.",
    additional_ins={"medicaments": dg.AssetIn("medicaments")},
)
def groupes_generiques_coherents(groupes_generiques: str, medicaments: str) -> dg.AssetCheckResult:
    connus = {m["cis"] for m in lire_parquet(Path(medicaments))}
    membres = {m["cis"] for m in lire_parquet(chemin_membres(groupes_generiques))}
    sans_groupe, inconnus = sorted(connus - membres), sorted(membres - connus)
    return dg.AssetCheckResult(
        passed=not sans_groupe and not inconnus,
        metadata={
            "sans_groupe": dg.MetadataValue.md(", ".join(sans_groupe[:50]) or "aucun"),
            "membres_inconnus": dg.MetadataValue.md(", ".join(inconnus[:50]) or "aucun"),
        },
    )


# --- Excipients à effet notoire déclarés par l'ANSM -----------------------------------------------


@dg.asset(
    group_name="transformation",
    description="Les excipients à effet notoire que l'ANSM déclare pour chaque médicament (cis, code, libellé), "
    "reliés aux catégories suivies par le même classement que les excipients de la 6.1 (categories.yaml). "
    "Une ligne par (médicament, excipient, catégorie) ; catégorie vide si l'excipient n'est pas suivi. "
    "Renvoie le chemin du fichier Parquet.",
)
def excipients_effet_notoire(
    context: dg.AssetExecutionContext, jeu_ansm: str, medicaments: str
) -> dg.MaterializeResult:
    actifs = {m["cis"] for m in lire_parquet(Path(medicaments))}
    categories = charger_categories()
    categories_de: dict[str, list[str | None]] = {}
    libelles: dict[str, str] = {}
    for e in table(jeu_ansm, "excipient_effet_notoire"):
        libelles[e["code"]] = e["libelle"].replace("\x1a", "'")  # apostrophe perdue dans le fichier de l'ANSM
        trouvees = classer({"nom_normalise": normaliser_nom(e["libelle"])}, categories)[0]
        categories_de[e["code"]] = sorted(trouvees) or [None]

    lignes = [
        {"cis": r["cis"], "code": r["code_excipient"], "libelle": libelles.get(r["code_excipient"]), "categorie": c}
        for r in table(jeu_ansm, "specialite_excipient_effet_notoire") if r["cis"] in actifs
        for c in categories_de.get(r["code_excipient"], [None])
    ]
    fichier = dossier_donnees() / "intermediaire" / "excipients_effet_notoire" / (
        f"excipients_effet_notoire_{Path(jeu_ansm).name}.parquet"
    )
    ecrire_parquet(lignes, fichier, COLONNES_EEN, tri="cis, code::INTEGER, categorie")

    relies = sorted({(libelles[code], c) for code, cs in categories_de.items() for c in cs if c})
    context.log.info(f"{len(lignes)} lignes pour {len({l['cis'] for l in lignes})} médicaments")
    return dg.MaterializeResult(
        value=str(fichier),
        metadata={
            "lignes": len(lignes),
            "medicaments": len({l["cis"] for l in lignes}),
            "avec_categorie": sum(1 for l in lignes if l["categorie"]),
            "libelles_relies": dg.MetadataValue.md("\n".join(f"- {l} → {c}" for l, c in relies)),
            "fichier": dg.MetadataValue.path(str(fichier)),
        },
    )
