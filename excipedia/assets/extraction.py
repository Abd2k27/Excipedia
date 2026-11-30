"""E : extraction des données brutes.

Assets : jeu_ansm (ici), rcp_bruts (à venir).
"""
import csv
import hashlib
import json
import os
import shutil
import zipfile
from pathlib import Path

import dagster as dg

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
