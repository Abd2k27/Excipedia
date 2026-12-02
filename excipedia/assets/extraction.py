"""E : extraction des données brutes.

Assets : jeu_ansm (le jeu de l'ANSM), rcp_bruts (les RCP des génériques).
"""
import csv
import hashlib
import json
import os
import shutil
import zipfile
from pathlib import Path

import dagster as dg
import requests

from excipedia.ressources import Telechargeur

# Jeu « ANSM Open Data » sur data.gouv.fr. L'API donne toujours la version la plus récente.
ID_JEU_ANSM = "6af32d9a2a3ba5095b6702a0"
URL_API_JEU_ANSM = f"https://www.data.gouv.fr/api/1/datasets/{ID_JEU_ANSM}/"

# Tables qu'on utilise, et les colonnes dont on a besoin dans chacune.
# Si l'ANSM en renomme une, le contrôle jeu_ansm_format passe au rouge.
COLONNES_ATTENDUES: dict[str, set[str]] = {
    "specialite": {"cis", "denomination", "statut_amm", "een"},
    "groupe_generique": {"code_groupe", "libelle"},
    "specialite_groupe_generique": {"code_groupe", "cis", "role"},
    "excipient_effet_notoire": {"code", "libelle"},
    "specialite_excipient_effet_notoire": {"cis", "code_excipient"},
    "document": {"cis", "type", "url", "sha256", "date_modification"},
}


def dossier_donnees() -> Path:
    """Racine des données produites : variable d'environnement EXCIPEDIA_DATA, sinon ./data.

    Le chemin est rendu absolu : celui que l'asset enregistre reste valable même si
    l'étape suivante est lancée depuis un autre dossier (tâche planifiée, GitHub Actions…).
    """
    return Path(os.environ.get("EXCIPEDIA_DATA", "data")).resolve()


# --- Fonctions pures : sans réseau ni Dagster, donc faciles à tester -----------------------------


def choisir_zip(metadonnees_jeu: dict) -> dict:
    """Dans la réponse de l'API data.gouv, trouve l'archive zip complète (« datapackage (zip) »)."""
    zips = [r for r in metadonnees_jeu["resources"] if r.get("format") == "zip"]
    if len(zips) != 1:
        raise ValueError(f"Attendu une seule archive zip dans le jeu ANSM, trouvé {len(zips)}")
    return zips[0]


def nom_version(ressource_zip: dict) -> str:
    """Nom du dossier d'une version : date de publication + début du sha1, ex. « 2026-11-10_fcf9fed5 »."""
    return f"{ressource_zip['last_modified'][:10]}_{ressource_zip['checksum']['value'][:8]}"


def sha1_de(contenu: bytes) -> str:
    return hashlib.sha1(contenu).hexdigest()


def problemes_de_format(dossier_extrait: Path) -> list[str]:
    """Liste lisible des tables ou colonnes manquantes (vide si tout va bien)."""
    problemes = []
    for table, colonnes in COLONNES_ATTENDUES.items():
        fichier = dossier_extrait / table / "data.csv"
        if not fichier.exists():
            problemes.append(f"table absente : {table}")
            continue
        with fichier.open(encoding="utf-8", newline="") as f:
            entete = set(next(csv.reader(f), []))
        manquantes = colonnes - entete
        if manquantes:
            problemes.append(f"{table} : colonnes absentes {sorted(manquantes)}")
    return problemes


def compter_lignes(fichier_csv: Path) -> int:
    """Nombre de lignes de données (le lecteur csv gère les retours à la ligne entre guillemets)."""
    with fichier_csv.open(encoding="utf-8", newline="") as f:
        return sum(1 for _ in csv.reader(f)) - 1


# --- Asset et contrôle ---------------------------------------------------------------------------


@dg.asset(
    group_name="extraction",
    description="Dernière version du jeu « ANSM Open Data » (data.gouv.fr), téléchargée, vérifiée et décompressée. "
    "Renvoie le chemin du dossier de la version.",
)
def jeu_ansm(context: dg.AssetExecutionContext, telechargeur: Telechargeur) -> dg.MaterializeResult:
    # 1. Demander à data.gouv quelle est la dernière version (petit fichier JSON).
    metadonnees = json.loads(telechargeur.telecharger(URL_API_JEU_ANSM))
    ressource = choisir_zip(metadonnees)
    sha1_annonce = ressource["checksum"]["value"]
    dossier = dossier_donnees() / "brut" / "ansm" / nom_version(ressource)

    # 2. Ne télécharger que si cette version n'est pas déjà là.
    nouvelle = not dossier.exists()
    if nouvelle:
        context.log.info(f"Nouvelle version : téléchargement de {ressource['url']}")
        contenu = telechargeur.telecharger(ressource["url"])
        if sha1_de(contenu) != sha1_annonce:
            raise ValueError("Le sha1 du zip reçu ne correspond pas à celui annoncé par data.gouv : fichier abîmé ?")

        # On prépare tout dans un dossier temporaire, puis on le renomme d'un coup :
        # un téléchargement interrompu ne laisse jamais un dossier à moitié rempli qu'on croirait complet.
        temporaire = dossier.with_name(dossier.name + ".tmp")
        shutil.rmtree(temporaire, ignore_errors=True)
        temporaire.mkdir(parents=True)
        (temporaire / "datapackage.zip").write_bytes(contenu)
        with zipfile.ZipFile(temporaire / "datapackage.zip") as archive:
            archive.extractall(temporaire / "extrait")
        temporaire.rename(dossier)
    else:
        context.log.info(f"Version déjà téléchargée : {dossier}")

    # 3. Métadonnées visibles dans l'interface.
    extrait = dossier / "extrait"
    lignes = {
        f"lignes_{table}": compter_lignes(extrait / table / "data.csv")
        for table in COLONNES_ATTENDUES
        if (extrait / table / "data.csv").exists()
    }
    return dg.MaterializeResult(
        value=str(dossier),
        metadata={
            "statut": "nouvelle version" if nouvelle else "déjà à jour",
            "date_publication": ressource["last_modified"][:10],
            "sha1": sha1_annonce,
            "taille_mo": round(ressource["filesize"] / 1_000_000, 1),
            "dossier": dg.MetadataValue.path(str(dossier)),
            **lignes,
        },
    )


@dg.asset_check(
    asset=jeu_ansm,
    description="Les tables et colonnes utilisées par Excipedia sont bien présentes (alerte si l'ANSM change le format).",
)
def jeu_ansm_format(jeu_ansm: str) -> dg.AssetCheckResult:
    # Le paramètre porte le nom de l'asset : Dagster y met la valeur qu'il a renvoyée (le chemin du dossier).
    problemes = problemes_de_format(Path(jeu_ansm) / "extrait")
    return dg.AssetCheckResult(
        passed=not problemes,
        metadata={"problemes": dg.MetadataValue.md("\n".join(f"- {p}" for p in problemes) or "aucun")},
    )


# --- RCP des génériques ---------------------------------------------------------------------------

# Seuils des contrôles de rcp_bruts.
COUVERTURE_MIN = 0.85  # part minimale des génériques actifs ayant un RCP lisible (≈ 0,90 attendu)
ECHECS_MAX = 0.01  # part maximale de téléchargements en échec

COLONNES_INDEX_RCP = ["cis", "sha256", "chemin", "statut"]
# Statuts possibles dans l'index :
#   present    : fichier déjà là avec ce sha256, rien à faire
#   telecharge : téléchargé pendant cette exécution
#   echec      : erreur réseau ou sha256 incorrect
#   reporte    : pas tenté, à cause de la limite d'essai
#   sans_rcp   : le jeu de l'ANSM ne fournit pas de RCP pour ce médicament


class RcpConfig(dg.Config):
    """Paramètres saisis dans l'interface au moment de lancer l'exécution (onglet « Launchpad »)."""

    limite: int | None = None
    """Nombre maximal de RCP à télécharger pendant cette exécution (vide = tous). Pratique pour les essais."""


def lire_csv(fichier: Path) -> list[dict]:
    with fichier.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def rcp_a_avoir(dossier_extrait: Path) -> list[dict]:
    """Médicaments ACTIFS des groupes de génériques, avec l'URL et le sha256 de leur RCP s'il existe.

    Renvoie une ligne par médicament : {cis, url, sha256} ; url et sha256 sont vides si pas de RCP.
    """
    actifs = {r["cis"] for r in lire_csv(dossier_extrait / "specialite" / "data.csv") if r["statut_amm"] == "ACTIVE"}
    dans_un_groupe = {r["cis"] for r in lire_csv(dossier_extrait / "specialite_groupe_generique" / "data.csv")}
    rcp = {r["cis"]: r for r in lire_csv(dossier_extrait / "document" / "data.csv") if r["type"] == "rcp"}
    return [
        {"cis": cis, "url": rcp.get(cis, {}).get("url", ""), "sha256": rcp.get(cis, {}).get("sha256", "")}
        for cis in sorted(actifs & dans_un_groupe)  # toujours relier par le CIS, jamais par le nom
    ]


def chemin_rcp(racine: Path, cis: str, sha256: str) -> Path:
    """Un dossier par médicament, un fichier par version : la présence du fichier suffit à savoir qu'on l'a."""
    return racine / cis / f"{sha256[:16]}.html"


@dg.asset(
    group_name="extraction",
    description="RCP (HTML) des médicaments actifs des groupes de génériques. Ne télécharge que les versions "
    "absentes, vérifie leur sha256. Renvoie le chemin de l'index CSV (cis, sha256, chemin, statut).",
)
def rcp_bruts(
    context: dg.AssetExecutionContext, config: RcpConfig, telechargeur: Telechargeur, jeu_ansm: str
) -> dg.MaterializeResult:
    racine = dossier_donnees() / "brut" / "rcp"
    racine.mkdir(parents=True, exist_ok=True)
    a_avoir = rcp_a_avoir(Path(jeu_ansm) / "extrait")
    context.log.info(f"{len(a_avoir)} génériques actifs, dont {sum(1 for r in a_avoir if r['url'])} avec un RCP")

    index, nb_tentes = [], 0
    for ligne in a_avoir:
        cis, sha256 = ligne["cis"], ligne["sha256"]
        if not ligne["url"]:
            index.append({"cis": cis, "sha256": "", "chemin": "", "statut": "sans_rcp"})
            continue
        chemin = chemin_rcp(racine, cis, sha256)
        if chemin.exists():
            statut = "present"
        elif config.limite is not None and nb_tentes >= config.limite:
            statut = "reporte"
        else:
            nb_tentes += 1
            statut = telecharger_un_rcp(context, telechargeur, ligne, chemin)
            if nb_tentes % 100 == 0:
                context.log.info(f"{nb_tentes} RCP tentés…")
        index.append({"cis": cis, "sha256": sha256, "chemin": str(chemin) if statut in ("present", "telecharge") else "", "statut": statut})

    # L'index est propre à la version du jeu ANSM : la même version donne le même nom de fichier.
    fichier_index = racine / f"index_{Path(jeu_ansm).name}.csv"
    with fichier_index.open("w", encoding="utf-8", newline="") as f:
        ecrivain = csv.DictWriter(f, fieldnames=COLONNES_INDEX_RCP)
        ecrivain.writeheader()
        ecrivain.writerows(index)

    compte = {s: 0 for s in ("present", "telecharge", "echec", "reporte", "sans_rcp")}
    for ligne in index:
        compte[ligne["statut"]] += 1
    return dg.MaterializeResult(
        value=str(fichier_index),
        metadata={
            "generiques_actifs": len(index),
            **{f"nb_{s}": n for s, n in compte.items()},
            "index": dg.MetadataValue.path(str(fichier_index)),
        },
    )


def telecharger_un_rcp(context, telechargeur: Telechargeur, ligne: dict, chemin: Path) -> str:
    """Télécharge un RCP, vérifie son sha256 et l'écrit. Renvoie le statut ; ne lève jamais d'erreur."""
    try:
        contenu = telechargeur.telecharger(ligne["url"])
    except requests.RequestException as erreur:
        context.log.warning(f"RCP {ligne['cis']} : {erreur}")
        return "echec"
    if hashlib.sha256(contenu).hexdigest() != ligne["sha256"]:
        context.log.warning(f"RCP {ligne['cis']} : sha256 différent de celui de l'index")
        return "echec"
    chemin.parent.mkdir(parents=True, exist_ok=True)
    temporaire = chemin.with_suffix(".tmp")
    temporaire.write_bytes(contenu)
    temporaire.rename(chemin)  # un fichier .html n'existe que s'il est complet et vérifié
    return "telecharge"


def statuts_index(fichier_index: str) -> dict[str, int]:
    compte: dict[str, int] = {}
    for ligne in lire_csv(Path(fichier_index)):
        compte[ligne["statut"]] = compte.get(ligne["statut"], 0) + 1
    return compte


@dg.asset_check(
    asset=rcp_bruts,
    description=f"Au moins {COUVERTURE_MIN:.0%} des génériques actifs ont un RCP téléchargé et vérifié.",
)
def rcp_bruts_couverture(rcp_bruts: str) -> dg.AssetCheckResult:
    compte = statuts_index(rcp_bruts)
    total = sum(compte.values())
    lisibles = compte.get("present", 0) + compte.get("telecharge", 0)
    part = lisibles / total if total else 0.0
    return dg.AssetCheckResult(
        passed=part >= COUVERTURE_MIN,
        metadata={"couverture": dg.MetadataValue.float(round(part, 4)), "lisibles": lisibles, "total": total},
    )


@dg.asset_check(
    asset=rcp_bruts,
    description=f"Moins de {ECHECS_MAX:.0%} des téléchargements tentés ont échoué.",
)
def rcp_bruts_echecs(rcp_bruts: str) -> dg.AssetCheckResult:
    compte = statuts_index(rcp_bruts)
    echecs = compte.get("echec", 0)
    tentes = echecs + compte.get("telecharge", 0)
    part = echecs / tentes if tentes else 0.0
    return dg.AssetCheckResult(
        passed=part < ECHECS_MAX,
        metadata={"part_echecs": dg.MetadataValue.float(round(part, 4)), "echecs": echecs, "tentes": tentes},
    )
