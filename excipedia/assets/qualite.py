"""Qualité : comparer nos catégories (lues dans la 6.1) aux excipients à effet notoire déclarés par l'ANSM.

L'ANSM déclare, pour chaque médicament, ses « excipients à effet notoire ». Ce n'est pas une vérité absolue (déclaration
parfois ancienne, ou excipient venu de la substance active), mais un désaccord mérite toujours un regard :
- declare_non_trouve : l'ANSM déclare la catégorie, notre 6.1 ne la contient pas. Soit on rate un nom (à corriger
  dans categories.yaml), soit la 6.1 ne la montre pas (caché dans un arôme, déclaration périmée…). Le site le
  signale, par prudence.
- trouve_non_declare : notre 6.1 la contient, l'ANSM ne la déclare pas. Souvent normal (seuil de l'éthanol, soja
  caché dans une encre) ; c'est ce qu'Excipedia apporte en plus.
"""
from pathlib import Path

import dagster as dg

from excipedia.assets.extraction import dossier_donnees
from excipedia.assets.medicaments import SOURCES_INCOMPLETES
from excipedia.assets.transformation import ecrire_parquet, lire_parquet

NON_TROUVES_MAX = 0.02  # part maximale des déclarations de l'ANSM absentes de notre 6.1 (≈ 0,01 mesuré)

COLONNES_CONCORDANCE = {
    "cis": "VARCHAR", "categorie": "VARCHAR", "statut": "VARCHAR", "presence": "VARCHAR",
    "libelles_ansm": "VARCHAR", "libelles_61": "VARCHAR",
}
STATUTS = ("accord", "declare_non_trouve", "trouve_non_declare")


def comparer(medicaments: list[dict], classes: list[dict], declarations: list[dict]) -> list[dict]:
    """Une ligne par (médicament à composition connue, catégorie déclarée par l'ANSM ou trouvée par nous), pour les
    seules catégories que l'ANSM déclare au moins une fois (pas la gélatine ni le dioxyde de titane)."""
    connus = {m["cis"] for m in medicaments if m["source_composition"] not in SOURCES_INCOMPLETES}
    declarables = {d["categorie"] for d in declarations if d["categorie"]}
    declare: dict[tuple[str, str], list[str]] = {}
    for d in declarations:
        if d["categorie"] and d["cis"] in connus:
            declare.setdefault((d["cis"], d["categorie"]), []).append(d["libelle"])
    trouve = {(c["cis"], c["categorie"]): c for c in classes
              if c["categorie"] in declarables and c["cis"] in connus}
    lignes = []
    for cle in sorted(declare.keys() | trouve.keys()):
        t = trouve.get(cle)
        statut = "accord" if cle in declare and t else "declare_non_trouve" if cle in declare else "trouve_non_declare"
        lignes.append({
            "cis": cle[0], "categorie": cle[1], "statut": statut, "presence": t["presence"] if t else None,
            "libelles_ansm": " ; ".join(sorted(set(declare.get(cle, [])))) or None,
            "libelles_61": t["libelles"] if t else None,
        })
    return lignes


def tableau_par_categorie(lignes: list[dict]) -> str:
    tableau = ["| Catégorie | Accord | Déclaré, non trouvé | Trouvé, non déclaré |", "|---|---|---|---|"]
    for categorie in sorted({l["categorie"] for l in lignes}):
        des = [l["statut"] for l in lignes if l["categorie"] == categorie]
        tableau.append(f"| {categorie} | " + " | ".join(str(des.count(s)) for s in STATUTS) + " |")
    return "\n".join(tableau)


@dg.asset(
    group_name="qualite",
    description="Concordance entre les excipients à effet notoire déclarés par l'ANSM et les catégories trouvées "
    "dans la 6.1 : une ligne par (médicament à composition connue, catégorie), statut accord, declare_non_trouve "
    "ou trouve_non_declare. Renvoie le chemin du fichier Parquet.",
)
def concordance_ansm(
    context: dg.AssetExecutionContext, medicaments: str, excipients_classes: str, excipients_effet_notoire: str
) -> dg.MaterializeResult:
    lignes = comparer(lire_parquet(Path(medicaments)), lire_parquet(Path(excipients_classes)),
                      lire_parquet(Path(excipients_effet_notoire)))
    fichier = dossier_donnees() / "intermediaire" / "concordance_ansm" / (
        Path(medicaments).name.replace("medicaments_", "concordance_ansm_")
    )
    ecrire_parquet(lignes, fichier, COLONNES_CONCORDANCE, tri="categorie, statut, cis")
    compte = {s: sum(l["statut"] == s for l in lignes) for s in STATUTS}
    context.log.info(f"Concordance : {compte}")
    return dg.MaterializeResult(
        value=str(fichier),
        metadata={
            **compte,
            "par_categorie": dg.MetadataValue.md(tableau_par_categorie(lignes)),
            "fichier": dg.MetadataValue.path(str(fichier)),
        },
    )


@dg.asset_check(
    asset=concordance_ansm,
    description=f"Au plus {NON_TROUVES_MAX:.0%} des déclarations de l'ANSM (catégories suivies) sont absentes de "
    "notre 6.1 ; liste les cas à examiner. Avertissement : l'ANSM peut aussi se tromper.",
    additional_ins={"medicaments": dg.AssetIn("medicaments")},
)
def concordance_ansm_non_trouves(concordance_ansm: str, medicaments: str) -> dg.AssetCheckResult:
    lignes = lire_parquet(Path(concordance_ansm))
    noms = {m["cis"]: m["denomination"] for m in lire_parquet(Path(medicaments))}
    declares = [l for l in lignes if l["statut"] != "trouve_non_declare"]
    non_trouves = [l for l in lignes if l["statut"] == "declare_non_trouve"]
    part = len(non_trouves) / len(declares) if declares else 0.0
    return dg.AssetCheckResult(
        passed=part <= NON_TROUVES_MAX,
        severity=dg.AssetCheckSeverity.WARN,
        metadata={
            "part_non_trouves": dg.MetadataValue.float(round(part, 4)),
            "non_trouves": len(non_trouves),
            "cas": dg.MetadataValue.md("\n".join(
                f"- {l['categorie']} · {l['cis']} {noms.get(l['cis'], '')[:70]} (ANSM : {l['libelles_ansm']})"
                for l in non_trouves[:100]) or "aucun"),
        },
    )
