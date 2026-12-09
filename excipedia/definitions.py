"""Point d'entrée de Dagster : rassemble les assets, les contrôles et les ressources.

Dagster lit ce fichier au démarrage (voir [tool.dagster] dans pyproject.toml)
et cherche un objet `Definitions`.
"""
import dagster as dg

from excipedia.assets import analyse, chargement, ema, exemple, extraction, medicaments, qualite, transformation
from excipedia.ressources import Telechargeur

defs = dg.Definitions(
    # load_assets_from_modules récupère toutes les fonctions @asset d'un module.
    assets=dg.load_assets_from_modules(
        [exemple, extraction, ema, transformation, medicaments, qualite, analyse, chargement]),
    asset_checks=dg.load_asset_checks_from_modules([extraction, ema, transformation, medicaments, qualite, chargement]),
    # La clé « telechargeur » est le nom du paramètre que les assets utilisent pour la recevoir.
    resources={"telechargeur": Telechargeur(pause_secondes=1.0)},
    # Le passage complet, lancé chaque semaine par GitHub Actions (excipedia.automatisation). Pas de planification
    # dans Dagster : elle demanderait un ordinateur allumé en permanence.
    jobs=[dg.define_asset_job(
        "tout", selection=dg.AssetSelection.all() - dg.AssetSelection.groups("exemple"),
        description="Tout le pipeline, de l'extraction à la publication, avec ses contrôles.")],
)
