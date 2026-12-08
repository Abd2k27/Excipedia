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
    # Plus tard : schedules=[...] (relance hebdomadaire).
)
