"""E (suite) : les RCP que l'ANSM ne publie pas, pris à l'Agence européenne des médicaments (EMA).

Les médicaments à AMM « centralisée » sont autorisés par l'EMA pour toute l'Union européenne :
leur RCP officiel est publié par l'EMA, en PDF, et le jeu de l'ANSM n'en contient aucun.

Assets : documents_ema (l'index des documents de l'EMA), rcp_ema (les RCP en français).
Réutilisation permise par l'EMA à condition de toujours la citer comme source (pas de logo).
"""
import csv
import hashlib
import json
from pathlib import Path

import dagster as dg
import requests

from excipedia.assets.extraction import (
    ECHECS_MAX,
    RcpConfig,
    dossier_donnees,
    lire_csv,
    rcp_a_avoir,
    statuts_index,
)
from excipedia.ressources import Telechargeur

# Index de tous les documents des médicaments centralisés, avec leurs traductions.
# Fichier prévu pour les programmes, mis à jour deux fois par jour par l'EMA.
URL_DOCUMENTS_EMA = "https://www.ema.europa.eu/en/documents/report/documents-output-epar_documents_json-report_en.json"

# Champs utilisés dans chaque document ; s'ils disparaissent, le contrôle documents_ema_format passe au rouge.
CHAMPS_ATTENDUS = {"ema_product_number", "type", "last_updated_date", "translations"}

COUVERTURE_EMA_MIN = 0.95  # part minimale des génériques sans RCP ANSM qui ont un RCP EMA (≈ 0,99 attendu)

COLONNES_INDEX_EMA = ["cis", "code_ema", "url", "date_maj", "sha256", "chemin", "statut"]
# Mêmes statuts que pour rcp_bruts : present, telecharge, echec, reporte, sans_rcp.


# --- Fonctions pures ------------------------------------------------------------------------------


def nom_version_ema(documents: dict) -> str:
    """Nom de fichier d'une version de l'index, tiré de son horodatage : « 2026-12-02T06-02 »."""
    return documents["meta"]["timestamp"][:16].replace(":", "-")


def problemes_documents(documents: dict) -> list[str]:
    """Liste lisible des problèmes de format de l'index EMA (vide si tout va bien)."""
    if "meta" not in documents or "timestamp" not in documents.get("meta", {}):
        return ["horodatage (meta.timestamp) absent"]
    if not documents.get("data"):
        return ["aucun document dans data"]
    # Un champ est absent quand aucun document ne l'a : « translations » n'existe que sur les documents traduits.
    presents = set().union(*(d.keys() for d in documents["data"]))
    manquants = CHAMPS_ATTENDUS - presents
    problemes = [f"champs absents {sorted(manquants)}"] if manquants else []
    if not rcp_fr_par_code(documents) and not manquants:
        problemes.append("aucun RCP (product-information) en français")
    return problemes


def rcp_fr_par_code(documents: dict) -> dict[str, dict]:
    """{code EMA: {url, date_maj}} pour chaque RCP (« product-information ») disponible en français.

    Si un produit a plusieurs documents de ce type, on garde le plus récent.
    """
    rcp: dict[str, dict] = {}
    for doc in documents["data"]:
        url = (doc.get("translations") or {}).get("fr")
        if doc.get("type") != "product-information" or not url:
            continue
        code, date_maj = doc["ema_product_number"], doc["last_updated_date"]
        if code not in rcp or date_maj > rcp[code]["date_maj"]:
            rcp[code] = {"url": url, "date_maj": date_maj}
    return rcp


def sans_rcp_ansm(dossier_extrait: Path) -> list[dict]:
    """Génériques actifs sans RCP dans le jeu de l'ANSM, avec leur code EMA (vide s'ils n'en ont pas)."""
    codes = {r["cis"]: (r.get("code_ema") or "") for r in lire_csv(dossier_extrait / "specialite" / "data.csv")}
    return [{"cis": r["cis"], "code_ema": codes[r["cis"]]} for r in rcp_a_avoir(dossier_extrait) if not r["url"]]


def chemin_pdf(racine: Path, code_ema: str, date_maj: str) -> Path:
    """Un dossier par produit EMA, un fichier par date de mise à jour.

    « EMEA/H/C/000546 » + « 2026-10-13T14:23:00Z » → EMEA-H-C-000546/2026-10-13T14-23.pdf
    """
    return racine / code_ema.replace("/", "-") / f"{date_maj[:16].replace(':', '-')}.pdf"


def sha256_de(contenu: bytes) -> str:
    return hashlib.sha256(contenu).hexdigest()


# --- Assets et contrôles -------------------------------------------------------------------------


@dg.asset(
    group_name="extraction",
    description="Index des documents de l'EMA (médicaments centralisés et traductions), rangé par horodatage. "
    "Renvoie le chemin du fichier JSON.",
)
def documents_ema(context: dg.AssetExecutionContext, telechargeur: Telechargeur) -> dg.MaterializeResult:
    # Pas d'empreinte annoncée par l'EMA : il faut télécharger l'index pour connaître sa version.
    contenu = telechargeur.telecharger(URL_DOCUMENTS_EMA)
    documents = json.loads(contenu)
    fichier = dossier_donnees() / "brut" / "ema" / "documents" / f"{nom_version_ema(documents)}.json"

    nouvelle = not fichier.exists()
    if nouvelle:
        fichier.parent.mkdir(parents=True, exist_ok=True)
        temporaire = fichier.with_suffix(".tmp")
        temporaire.write_bytes(contenu)
        temporaire.rename(fichier)
    context.log.info(f"Index EMA {'enregistré' if nouvelle else 'déjà présent'} : {fichier}")

    return dg.MaterializeResult(
        value=str(fichier),
        metadata={
            "statut": "nouvelle version" if nouvelle else "déjà à jour",
            "horodatage": documents["meta"]["timestamp"],
            "documents": len(documents.get("data", [])),
            "rcp_en_francais": len(rcp_fr_par_code(documents)),
            "taille_mo": round(len(contenu) / 1_000_000, 1),
            "fichier": dg.MetadataValue.path(str(fichier)),
        },
    )


@dg.asset_check(
    asset=documents_ema,
    description="L'index de l'EMA a toujours les champs utilisés par Excipedia (alerte si le format change).",
)
def documents_ema_format(documents_ema: str) -> dg.AssetCheckResult:
    problemes = problemes_documents(json.loads(Path(documents_ema).read_text(encoding="utf-8")))
    return dg.AssetCheckResult(
        passed=not problemes,
        metadata={"problemes": dg.MetadataValue.md("\n".join(f"- {p}" for p in problemes) or "aucun")},
    )


@dg.asset(
    group_name="extraction",
    description="RCP (PDF, en français) publiés par l'EMA pour les génériques actifs sans RCP dans le jeu ANSM. "
    "Un PDF par produit EMA, partagé par ses dosages. Renvoie le chemin de l'index CSV.",
)
def rcp_ema(
    context: dg.AssetExecutionContext,
    config: RcpConfig,
    telechargeur: Telechargeur,
    jeu_ansm: str,
    documents_ema: str,
) -> dg.MaterializeResult:
    racine = dossier_donnees() / "brut" / "ema" / "rcp"
    racine.mkdir(parents=True, exist_ok=True)
    a_avoir = sans_rcp_ansm(Path(jeu_ansm) / "extrait")
    rcp_fr = rcp_fr_par_code(json.loads(Path(documents_ema).read_text(encoding="utf-8")))
    context.log.info(f"{len(a_avoir)} génériques actifs sans RCP ANSM, {len({r['code_ema'] for r in a_avoir})} codes EMA")

    # Plusieurs CIS (les dosages) partagent le même PDF : on note le résultat par code pour ne le traiter qu'une fois.
    deja_traite: dict[str, tuple[str, str]] = {}  # code EMA → (statut, sha256)
    index, nb_tentes = [], 0
    for ligne in a_avoir:
        cis, code = ligne["cis"], ligne["code_ema"]
        rcp = rcp_fr.get(code)  # relié par le code EMA, jamais par le nom
        if not rcp:
            index.append({"cis": cis, "code_ema": code, "url": "", "date_maj": "", "sha256": "", "chemin": "", "statut": "sans_rcp"})
            continue
        chemin = chemin_pdf(racine, code, rcp["date_maj"])
        if code not in deja_traite:
            if chemin.exists():
                deja_traite[code] = ("present", sha256_de(chemin.read_bytes()))
            elif config.limite is not None and nb_tentes >= config.limite:
                deja_traite[code] = ("reporte", "")
            else:
                nb_tentes += 1
                deja_traite[code] = telecharger_un_pdf(context, telechargeur, code, rcp["url"], chemin)
                if nb_tentes % 50 == 0:
                    context.log.info(f"{nb_tentes} PDF tentés…")
        statut, sha256 = deja_traite[code]
        lisible = statut in ("present", "telecharge")
        index.append({
            "cis": cis, "code_ema": code, "url": rcp["url"], "date_maj": rcp["date_maj"],
            "sha256": sha256, "chemin": str(chemin) if lisible else "", "statut": statut,
        })

    # Un index par couple (version du jeu ANSM, version de l'index EMA).
    fichier_index = racine.parent / f"index_{Path(jeu_ansm).name}_{Path(documents_ema).stem}.csv"
    with fichier_index.open("w", encoding="utf-8", newline="") as f:
        ecrivain = csv.DictWriter(f, fieldnames=COLONNES_INDEX_EMA)
        ecrivain.writeheader()
        ecrivain.writerows(index)

    compte = {s: 0 for s in ("present", "telecharge", "echec", "reporte", "sans_rcp")}
    for ligne in index:
        compte[ligne["statut"]] += 1
    return dg.MaterializeResult(
        value=str(fichier_index),
        metadata={
            "generiques_sans_rcp_ansm": len(index),
            "pdf_tentes": nb_tentes,
            **{f"nb_{s}": n for s, n in compte.items()},
            "index": dg.MetadataValue.path(str(fichier_index)),
        },
    )


def telecharger_un_pdf(context, telechargeur: Telechargeur, code: str, url: str, chemin: Path) -> tuple[str, str]:
    """Télécharge un PDF de l'EMA et l'écrit. Renvoie (statut, sha256) ; ne lève jamais d'erreur.

    L'EMA n'annonce pas d'empreinte : on vérifie au moins que c'est bien un PDF, puis on calcule son sha256.
    """
    try:
        contenu = telechargeur.telecharger(url)
    except requests.RequestException as erreur:
        context.log.warning(f"PDF {code} : {erreur}")
        return "echec", ""
    if not contenu.startswith(b"%PDF"):
        context.log.warning(f"PDF {code} : le fichier reçu n'est pas un PDF")
        return "echec", ""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    temporaire = chemin.with_suffix(".tmp")
    temporaire.write_bytes(contenu)
    temporaire.rename(chemin)  # un .pdf n'existe que s'il est complet
    return "telecharge", sha256_de(contenu)


@dg.asset_check(
    asset=rcp_ema,
    description=f"Au moins {COUVERTURE_EMA_MIN:.0%} des génériques sans RCP ANSM ont un RCP de l'EMA.",
)
def rcp_ema_couverture(rcp_ema: str) -> dg.AssetCheckResult:
    compte = statuts_index(rcp_ema)
    total = sum(compte.values())
    lisibles = compte.get("present", 0) + compte.get("telecharge", 0)
    part = lisibles / total if total else 0.0
    return dg.AssetCheckResult(
        passed=part >= COUVERTURE_EMA_MIN,
        metadata={"couverture": dg.MetadataValue.float(round(part, 4)), "lisibles": lisibles, "total": total},
    )


@dg.asset_check(
    asset=rcp_ema,
    description=f"Moins de {ECHECS_MAX:.0%} des médicaments dont le PDF a été tenté sont en échec.",
)
def rcp_ema_echecs(rcp_ema: str) -> dg.AssetCheckResult:
    compte = statuts_index(rcp_ema)
    echecs = compte.get("echec", 0)
    tentes = echecs + compte.get("telecharge", 0)
    part = echecs / tentes if tentes else 0.0
    return dg.AssetCheckResult(
        passed=part < ECHECS_MAX,
        metadata={"part_echecs": dg.MetadataValue.float(round(part, 4)), "echecs": echecs, "tentes": tentes},
    )
