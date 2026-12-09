"""Automatisation : un passage complet du pipeline sans interface, pour GitHub Actions (ou à la main).

    python -m excipedia.automatisation version          # la dernière version du jeu ANSM, sans rien télécharger
    python -m excipedia.automatisation lancer [--menage]

`lancer` exécute le job Dagster « tout » (extraction → publication, avec les 16 contrôles), puis :
- écrit un résumé (résultat clé, contrôles) dans data/resume.md, et dans la page de la tâche GitHub ;
- écrit les notes de la future Release dans data/notes-release.md ;
- avec --menage, supprime de data/brut/ ce qui ne sert plus (anciens jeux ANSM, anciennes versions des RCP) :
  c'est ce qui garde le cache de GitHub Actions à taille constante.

Code de sortie 1 si une étape échoue ou si un contrôle de sévérité « erreur » ne passe pas : la tâche GitHub échoue,
rien n'est publié et GitHub prévient par e-mail. Un contrôle « avertissement » qui ne passe pas laisse publier ;
il est écrit dans les notes de la Release.
"""
import csv
import json
import os
import shutil
import sys
from pathlib import Path

import dagster as dg

from excipedia.assets.analyse import chemin_resultats
from excipedia.assets.chargement import dossier_publication
from excipedia.assets.extraction import URL_API_JEU_ANSM, choisir_zip, dossier_donnees, nom_version
from excipedia.ressources import Telechargeur

JOB = "tout"
JEUX_GARDES = 2  # jeux ANSM gardés dans data/brut/ansm (le courant et le précédent)
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre"]
NOTES_FIXES = Path(__file__).resolve().parent.parent / "docs" / "notes-release.md"


def version_ansm() -> str:
    """« 2026-12-02_49790f11 » : la version que jeu_ansm téléchargerait maintenant."""
    return nom_version(choisir_zip(json.loads(Telechargeur().telecharger(URL_API_JEU_ANSM))))


def date_en_clair(date_iso: str) -> str:
    annee, mois, jour = date_iso.split("-")
    return f"{int(jour)}{'er' if jour == '01' else ''} {MOIS[int(mois) - 1]} {annee}"


# --- Lire le résultat d'une exécution -------------------------------------------------------------------


def evaluations(resultat) -> list[dict]:
    return [{"asset": e.asset_key.to_user_string(), "nom": e.check_name, "passe": e.passed,
             "severite": e.severity.value}
            for e in resultat.get_asset_check_evaluations()]


def bloquants(evals: list[dict]) -> list[dict]:
    return [e for e in evals if not e["passe"] and e["severite"] == "ERROR"]


def avertissements(evals: list[dict]) -> list[dict]:
    return [e for e in evals if not e["passe"] and e["severite"] == "WARN"]


def resultat_cle(fichier: Path) -> str | None:
    """La phrase en gras du résultat clé, dans docs/resultats.md."""
    if not fichier.exists():
        return None
    for ligne in fichier.read_text(encoding="utf-8").splitlines():
        if ligne.startswith("**Dans "):
            return ligne
    return None


def liste_controles(evals: list[dict]) -> str:
    return "\n".join(f"- {e['nom']} ({e['asset']})" for e in evals) or "aucun"


def resume(jeu: str | None, succes: bool, evals: list[dict], cle: str | None) -> str:
    etat = "réussi" if succes and not bloquants(evals) else "échoué"
    lignes = [f"## Excipedia : passage {etat}", "", f"Jeu ANSM : `{jeu or 'inconnu'}`", ""]
    if not succes:
        lignes += ["**Une étape a échoué** : voir le journal de la tâche.", ""]
    lignes += [f"Contrôles : {sum(e['passe'] for e in evals)} passés sur {len(evals)}.", "",
               "**Erreurs (bloquent la publication)**", "", liste_controles(bloquants(evals)), "",
               "**Avertissements**", "", liste_controles(avertissements(evals)), ""]
    if cle:
        lignes += ["**Résultat clé**", "", cle, ""]
    return "\n".join(lignes)


def notes_release(jeu: str, evals: list[dict], cle: str | None, publication: Path) -> str:
    meta = json.loads((publication / "meta.json").read_text(encoding="utf-8"))
    lignes = [f"Données du jeu ANSM du {date_en_clair(jeu[:10])} (`{jeu}`), publiées automatiquement.", ""]
    if cle:
        lignes += [cle.replace("**", ""), ""]
    lignes += ["Lignes : " + ", ".join(f"{nom} {n}" for nom, n in meta["lignes"].items()) + ".", ""]
    if avertissements(evals):
        lignes += ["**Contrôles en avertissement** (la publication n'est pas bloquée, mais un regard est utile) :",
                   "", liste_controles(avertissements(evals)), ""]
    return "\n".join(lignes) + "\n" + NOTES_FIXES.read_text(encoding="utf-8")


# --- Ménage dans data/brut/ ------------------------------------------------------------------------------


def chemins_de(index_csv: Path) -> set[Path]:
    with index_csv.open(encoding="utf-8", newline="") as f:
        return {Path(l["chemin"]).resolve() for l in csv.DictReader(f) if l["chemin"]}


def menage(brut: Path, jeu: Path, index_rcp: Path, index_ema: Path, documents_ema: Path) -> dict[str, int]:
    """Supprime ce que le passage courant n'utilise plus. Renvoie le nombre de fichiers ou dossiers supprimés.

    Garde : les JEUX_GARDES derniers jeux ANSM, les RCP et PDF cités par les index courants, les index courants,
    l'index des documents de l'EMA courant.
    """
    supprimes = {"jeux_ansm": 0, "rcp": 0, "pdf_ema": 0, "index": 0, "documents_ema": 0}
    jeux = sorted(p for p in (brut / "ansm").iterdir() if p.is_dir() and not p.name.endswith(".tmp"))
    for vieux in jeux[:-JEUX_GARDES]:
        if vieux.resolve() != jeu.resolve():
            shutil.rmtree(vieux)
            supprimes["jeux_ansm"] += 1
    for dossier, index, cle in ((brut / "rcp", index_rcp, "rcp"), (brut / "ema" / "rcp", index_ema, "pdf_ema")):
        gardes = chemins_de(index)
        for fichier in dossier.rglob("*"):
            if fichier.is_file() and fichier.suffix in (".html", ".pdf") and fichier.resolve() not in gardes:
                fichier.unlink()
                supprimes[cle] += 1
        for vide in sorted((p for p in dossier.rglob("*") if p.is_dir()), reverse=True):
            if not any(vide.iterdir()):
                vide.rmdir()
    for index_courant in (index_rcp, index_ema):
        for autre in index_courant.parent.glob("index_*.csv"):
            if autre.resolve() != index_courant.resolve():
                autre.unlink()
                supprimes["index"] += 1
    for autre in documents_ema.parent.glob("*.json"):
        if autre.resolve() != documents_ema.resolve():
            autre.unlink()
            supprimes["documents_ema"] += 1
    return supprimes


# --- Le passage complet --------------------------------------------------------------------------------


def sortie(resultat, noeud: str) -> str | None:
    try:
        return resultat.output_for_node(noeud)
    except Exception:  # l'étape n'a pas tourné (une étape précédente a échoué)
        return None


def ecrire_sorties_github(valeurs: dict[str, str]) -> None:
    if fichier := os.environ.get("GITHUB_OUTPUT"):
        with open(fichier, "a", encoding="utf-8") as f:
            f.writelines(f"{cle}={valeur}\n" for cle, valeur in valeurs.items())


def lancer(avec_menage: bool) -> int:
    from excipedia.definitions import defs

    resultat = defs.resolve_job_def(JOB).execute_in_process(
        instance=dg.DagsterInstance.ephemeral(), raise_on_error=False)
    evals = evaluations(resultat)
    jeu_chemin = sortie(resultat, "jeu_ansm")
    jeu = Path(jeu_chemin).name if jeu_chemin else None
    # La page des résultats n'est lue que si l'asset a tourné : sinon ce serait celle d'un passage précédent.
    cle = resultat_cle(chemin_resultats()) if sortie(resultat, "resultats") else None
    publiable = resultat.success and not bloquants(evals)

    texte = resume(jeu, resultat.success, evals, cle)
    (dossier_donnees() / "resume.md").write_text(texte, encoding="utf-8")
    if fichier := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(fichier, "a", encoding="utf-8") as f:
            f.write(texte)
    print(texte)

    if publiable:
        (dossier_donnees() / "notes-release.md").write_text(
            notes_release(jeu, evals, cle, dossier_publication()), encoding="utf-8")
    if avec_menage and resultat.success:
        print("Ménage :", menage(dossier_donnees() / "brut", Path(jeu_chemin), Path(sortie(resultat, "rcp_bruts")),
                                 Path(sortie(resultat, "rcp_ema")), Path(sortie(resultat, "documents_ema"))))
    ecrire_sorties_github({"jeu": jeu or "", "date": jeu[:10] if jeu else "",
                           "titre": f"Données du {date_en_clair(jeu[:10])}" if jeu else "",
                           "publiable": str(publiable).lower()})
    return 0 if publiable else 1


if __name__ == "__main__":
    commande = sys.argv[1] if len(sys.argv) > 1 else ""
    if commande == "version":
        print(version_ansm())
    elif commande == "lancer":
        sys.exit(lancer("--menage" in sys.argv[2:]))
    else:
        sys.exit(__doc__)
