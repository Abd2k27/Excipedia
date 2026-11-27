"""Assets d'exemple pour découvrir Dagster (étape 2c). À supprimer en phase 2.

Données écrites à la main, tirées du test sur le groupe oméprazole 20 mg (RCP lus le 2026-11-24).
"""
import dagster as dg


@dg.asset(
    group_name="exemple",
    description="Quatre médicaments du groupe oméprazole 20 mg et la présence de lactose (données d'exemple).",
)
def exemple_omeprazole(context: dg.AssetExecutionContext) -> list[dict]:
    # Un asset est une fonction : ce qu'elle renvoie EST la donnée produite.
    medicaments = [
        {"nom": "MOPRAL 20 mg", "lactose": True},
        {"nom": "ZOLTUM 20 mg", "lactose": True},
        {"nom": "OMEPRAZOLE ALMUS 20 mg", "lactose": False},
        {"nom": "OMEPRAZOLE ARROW 20 mg", "lactose": False},
    ]
    context.log.info(f"{len(medicaments)} médicaments chargés")  # visible dans les journaux de l'interface
    return medicaments


@dg.asset(
    group_name="exemple",
    description="Les équivalents sans lactose, calculés à partir de exemple_omeprazole.",
)
def exemple_sans_lactose(exemple_omeprazole: list[dict]) -> dg.MaterializeResult:
    # Le NOM du paramètre est le nom d'un autre asset : c'est ainsi que Dagster
    # comprend la dépendance et dessine la flèche dans le graphe.
    sans = [m["nom"] for m in exemple_omeprazole if not m["lactose"]]
    return dg.MaterializeResult(
        value=sans,
        # Les métadonnées s'affichent dans l'interface, à côté de chaque exécution.
        metadata={
            "nb_sans_lactose": len(sans),
            "part_sans_lactose": dg.MetadataValue.float(len(sans) / len(exemple_omeprazole)),
            "liste": dg.MetadataValue.md("\n".join(f"- {n}" for n in sans)),
        },
    )
