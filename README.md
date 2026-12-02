# Excipedia

**Comparateur ouvert des excipients des médicaments génériques en France.**

Un générique contient la même substance active que le médicament de marque, mais pas forcément
les mêmes excipients (lactose, gélatine, alcool, aspartame, arachide, soja, amidon de blé…).
Excipedia permet de choisir un médicament, de cocher ce qu'on veut éviter, et de voir les
équivalents qui n'en contiennent pas, avec un lien vers le document officiel.

> Excipedia est un outil d'information. Il ne remplace pas l'avis d'un pharmacien ou d'un médecin.

## Données

Toutes les données viennent du jeu [ANSM Open Data](https://www.data.gouv.fr/datasets/ansm-open-data)
publié par l'ANSM sur data.gouv.fr sous Licence Ouverte. Ce jeu succède à la base de données publique
des médicaments, qui ferme en janvier 2027.

- la liste des médicaments, les groupes de génériques et les excipients à effet notoire (tables CSV) ;
- la liste complète des excipients, lue dans la section 6.1 du résumé des caractéristiques du produit (RCP)
  de chaque médicament, publié en HTML.

Les médicaments autorisés au niveau européen (AMM « centralisée ») n'ont pas de RCP dans le jeu de l'ANSM.
Pour eux, la source est l'Agence européenne des médicaments (EMA) : son
[index des documents](https://www.ema.europa.eu/en/about-us/about-website/download-website-data-json-data-format)
et le RCP en français (« product information », en PDF) de chaque médicament. L'EMA en permet la
réutilisation à condition d'être citée comme source ; chaque RCP est cité avec son adresse et sa date
de mise à jour. Seul le texte officiel adopté fait foi.

Excipedia n'est ni produit ni validé par l'ANSM ou l'EMA.

## Fonctionnement

Un pipeline ETL orchestré par [Dagster](https://dagster.io) :

1. **Extraction** : téléchargement du jeu ANSM et des RCP (seulement ceux qui ont changé) ;
2. **Transformation** : lecture de la section 6.1, découpage, regroupement des noms d'excipients,
   classement par catégorie ;
3. **Chargement** : tables prêtes à interroger dans une base DuckDB.

Le pipeline se relance tout seul chaque semaine, au rythme des publications de l'ANSM.

## Structure

```
excipedia/
├── definitions.py      point d'entrée de Dagster
├── assets/             une fonction = une donnée produite (extraction, transformation, chargement)
├── ressources.py       outils partagés (téléchargement, base DuckDB)
├── parsing.py          logique de lecture, en Python pur, testable sans réseau
└── categories.yaml     dictionnaire des catégories d'excipients
tests/                  tests du parsing
data/                   données produites (non versionnées)
```

## Installation

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
dagster dev        # ouvre l'interface sur http://localhost:3000
```

## Statut

En construction.
