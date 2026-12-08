"""Extrait un petit échantillon cohérent des fichiers publiés, versionné dans exemples/ pour développer l'outil
hors ligne et pour ses tests.

Lancement : python -m excipedia.exemples [dossier_publication] [dossier_cible]

On garde le groupe de l'oméprazole 20 mg gélule (l'exemple de la présentation), un groupe pour chaque cas
particulier (composition venue de l'EMA, incomplète, sans excipient), puis les groupes comparables les plus
fournis, jusqu'à NOMBRE_GROUPES. Tous les fichiers sont réduits aux médicaments de ces groupes.
"""
import json
import shutil
import sys
from pathlib import Path

import duckdb

from excipedia.assets.chargement import REQUETES, dossier_publication

NOMBRE_GROUPES = 20
GROUPES_IMPOSES = ["14"]  # OMEPRAZOLE 20 mg - MOPRAL 20 mg, gélule gastro-résistante
CAS_PARTICULIERS = [
    "m.source_composition = 'ema'",
    "m.source_composition LIKE 'incomplete%'",
    "m.sans_excipient",
]


def choisir_groupes(base: duckdb.DuckDBPyConnection) -> list[str]:
    choisis = [g for g in GROUPES_IMPOSES
               if base.execute("SELECT 1 FROM groupes WHERE code_groupe = ?", [g]).fetchall()]
    for condition in CAS_PARTICULIERS:
        trouve = base.execute(f"""
            SELECT g.code_groupe FROM groupes g JOIN membres USING (code_groupe) JOIN medicaments m USING (cis)
            WHERE g.comparable AND {condition} ORDER BY g.code_groupe::INTEGER LIMIT 1""").fetchall()
        choisis += [t[0] for t in trouve if t[0] not in choisis]
    for (g,) in base.execute(
            "SELECT code_groupe FROM groupes WHERE comparable ORDER BY membres_actifs DESC, code_groupe::INTEGER"
    ).fetchall():
        if len(choisis) >= NOMBRE_GROUPES:
            break
        if g not in choisis:
            choisis.append(g)
    return choisis


def extraire(source: Path, cible: Path) -> dict[str, int]:
    shutil.rmtree(cible, ignore_errors=True)
    cible.mkdir(parents=True)
    lignes = {}
    with duckdb.connect() as base:
        for nom in REQUETES:
            base.execute(f"CREATE VIEW {nom} AS SELECT * FROM read_parquet('{source / nom}.parquet')")
        groupes = choisir_groupes(base)
        base.execute("CREATE TABLE choisis AS SELECT unnest(?) AS code_groupe", [groupes])
        base.execute("CREATE TABLE cis_choisis AS SELECT DISTINCT cis FROM membres JOIN choisis USING (code_groupe)")
        filtres = {
            "groupes": "code_groupe IN (SELECT code_groupe FROM choisis)",
            "membres": "code_groupe IN (SELECT code_groupe FROM choisis)",
            "comparaisons": "code_groupe IN (SELECT code_groupe FROM choisis)",
            "categories": "true",
        }
        for nom in REQUETES:
            filtre = filtres.get(nom, "cis IN (SELECT cis FROM cis_choisis)")
            fichier = cible / f"{nom}.parquet"
            base.execute(f"COPY (SELECT * FROM {nom} WHERE {filtre}) TO '{fichier}' (FORMAT parquet)")
            lignes[nom] = base.execute(f"SELECT count(*) FROM '{fichier}'").fetchall()[0][0]

    meta = json.loads((source / "meta.json").read_text(encoding="utf-8"))
    meta.update({"echantillon": True, "groupes_echantillon": groupes, "lignes": lignes})
    (cible / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return lignes


if __name__ == "__main__":
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else dossier_publication()
    cible = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("exemples")
    print(extraire(source, cible))
