"""Point d'entrée de Dagster : rassemble les assets, les ressources et la planification.

Dagster lit ce fichier au démarrage (voir [tool.dagster] dans pyproject.toml)
et cherche un objet `Definitions`.
"""
import dagster as dg

from excipedia.assets import exemple

defs = dg.Definitions(
    # load_assets_from_modules récupère toutes les fonctions @asset d'un module.
    assets=dg.load_assets_from_modules([exemple]),
    # Plus tard : resources={...} (téléchargement, DuckDB), schedules=[...] (relance mensuelle).
)
