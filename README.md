# Excipedia

**Comparateur ouvert des excipients des médicaments génériques en France.**

Un générique contient la même substance active que le médicament de marque, mais pas forcément les mêmes
excipients : lactose, gélatine, alcool, soja, blé, aspartame, colorants… Excipedia lit la liste des excipients de
chaque générique et dit, pour chaque groupe de médicaments substituables, lesquels contiennent une catégorie et
lesquels n'en contiennent pas, avec un lien vers le document officiel.

> Excipedia est un outil d'information. Il ne remplace ni le RCP officiel ni l'avis d'un pharmacien ou d'un
> médecin. « Sans » veut dire « non trouvé dans le RCP », pas « garanti sans ».

## Le résultat clé

**Dans 644 groupes de génériques sur 1 415 (46 %), changer de générique change l'exposition à au moins une des
12 catégories suivies** (jeu ANSM du 2 décembre 2026). Quand un groupe contient du lactose, une fois sur deux il
existe une version sans lactose dans ce même groupe. Détail par catégorie : [`docs/resultats.md`](docs/resultats.md),
régénéré à chaque publication.

Catégories suivies : lactose, gélatine, alcool (éthanol), aspartame, arachide, soja, blé (gluten), saccharose,
sorbitol, parabènes, colorants azoïques, dioxyde de titane (définies dans
[`categories.yaml`](excipedia/categories.yaml)).

## Les données

Les données ouvertes sont publiées dans les [Releases](https://github.com/Abd2k27/Excipedia/releases/latest)
du dépôt, une par version du jeu ANSM : 8 fichiers Parquet (médicaments, groupes, excipients, catégories
trouvées, comparaisons par groupe…) et un `meta.json`.

```bash
gh release download -R Abd2k27/Excipedia -p '*' -D donnees   # la dernière Release
```

Colonnes, pièges à connaître et requêtes DuckDB prêtes à l'emploi :
[`docs/donnees-pour-le-site.md`](docs/donnees-pour-le-site.md). Un échantillon de 20 groupes est dans
[`exemples/`](exemples).

## Les sources

- Le jeu [ANSM Open Data](https://www.data.gouv.fr/datasets/ansm-open-data), publié par l'ANSM sur data.gouv.fr
  sous Licence Ouverte 2.0 : médicaments, groupes de génériques, excipients à effet notoire déclarés, et le RCP
  (résumé des caractéristiques du produit) de chaque médicament, dont on lit la section 6.1 « Liste des
  excipients ». Ce jeu succède à la base de données publique des médicaments, qui ferme en janvier 2027.
- Pour les médicaments autorisés au niveau européen, qui n'ont pas de RCP dans le jeu de l'ANSM : l'Agence
  européenne des médicaments (EMA), son
  [index des documents](https://www.ema.europa.eu/en/about-us/about-website/download-website-data-json-data-format)
  et le RCP en français de chaque médicament (PDF). L'EMA en permet la réutilisation à condition d'être citée ;
  seul le texte officiel adopté fait foi.

Couverture : la composition complète de 99,8 % des génériques actifs. Excipedia n'est ni produit ni validé par
l'ANSM ou l'EMA.

## Fiabilité

- **Mesure humaine** sur 60 RCP tirés au hasard et annotés à l'aveugle : 69 catégories présentes, 69 trouvées,
  aucune en trop ; type de présence (directe, dans un mélange, en traces) juste dans 97 % des cas. Détails et
  limites : [`annotation/`](annotation) et la [feuille de route](docs/feuille-de-route.md).
- **Comparaison avec les déclarations de l'ANSM** à chaque passage : quand l'ANSM déclare une catégorie que le RCP
  ne montre pas, elle est publiée quand même (présence `ansm_seulement`), pour ne jamais afficher « sans » à tort.
- **16 contrôles automatiques** : format des sources, couverture, cohérence des fichiers publiés, baisse brutale
  d'une publication à l'autre.

## Fonctionnement

Un pipeline [Dagster](https://dagster.io), du téléchargement à la publication :

1. **Extraction** : jeu ANSM, RCP de l'ANSM (HTML) et de l'EMA (PDF), en ne retéléchargeant que ce qui a changé ;
2. **Transformation** : lecture de la section 6.1, découpage en excipients (mélanges, traces, numéros E),
   classement dans les 12 catégories, comparaison avec les déclarations de l'ANSM ;
3. **Analyse** : comparaison des membres de chaque groupe de génériques, page des résultats ;
4. **Publication** : fichiers Parquet à colonnes fixes, lus avec DuckDB.

Chaque lundi, GitHub Actions regarde si l'ANSM a publié un nouveau jeu (environ une fois par mois). Si oui, il
relance tout et publie une nouvelle Release ; si un contrôle bloquant échoue, rien n'est publié.

```
excipedia/
├── definitions.py      point d'entrée de Dagster (assets, contrôles, job « tout »)
├── assets/             une fonction = une donnée produite
│   ├── extraction.py   jeu ANSM et RCP de l'ANSM
│   ├── ema.py          index et RCP de l'EMA
│   ├── transformation.py  section 6.1, excipients, catégories
│   ├── medicaments.py  médicaments, groupes de génériques, déclarations de l'ANSM
│   ├── qualite.py      concordance avec l'ANSM
│   ├── analyse.py      comparaison par groupe, page des résultats
│   └── chargement.py   fichiers publiés
├── parsing.py, parsing_ema.py, classement.py   lecture et classement, en Python pur
├── categories.yaml     dictionnaire des catégories
├── automatisation.py   passage complet sans interface (GitHub Actions)
├── exemples.py         échantillon de 20 groupes
├── annotation.py       mesure de la précision
└── ressources.py       téléchargement poli (pause, nouvelles tentatives)
tests/                  tests, sans réseau
docs/                   fiche des données, résultats, feuille de route
.github/workflows/      tests à chaque envoi, passage hebdomadaire
```

## Installation

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
python -m pytest -q   # les tests
dagster dev           # l'interface sur http://localhost:3000
```

Un passage complet sans interface : `python -m excipedia.automatisation lancer`. Le premier télécharge environ
1,4 Go, poliment (une requête par seconde, ≈ 3 h).

## Statut

Pipeline, données ouvertes et automatisation en place. En cours : l'outil de recherche en ligne, puis la relecture
par des pharmaciens. Voir la [feuille de route](docs/feuille-de-route.md).
