# Excipedia

**Comparateur ouvert des excipients des médicaments génériques en France.**

Un générique contient la même substance active que le médicament de marque, mais pas forcément
les mêmes excipients (lactose, gélatine, alcool, aspartame, arachide, soja, amidon de blé…).
Excipedia permet de choisir un médicament, de cocher ce qu'on veut éviter, et de voir les
équivalents qui n'en contiennent pas, avec un lien vers le document officiel.

> Excipedia est un outil d'information. Il ne remplace pas l'avis d'un pharmacien ou d'un médecin.

## Données

Toutes les données viennent de la
[base de données publique des médicaments](https://base-donnees-publique.medicaments.gouv.fr/telechargement)
(ANSM, ministère de la Santé) :

- la liste des médicaments et les groupes de génériques (fichiers téléchargeables) ;
- la liste des excipients, lue dans la section 6.1 du résumé des caractéristiques du produit (RCP)
  de chaque médicament.

## Fonctionnement

Un pipeline ETL orchestré par [Dagster](https://dagster.io) :

1. **Extraction** : téléchargement des fichiers officiels et des pages RCP ;
2. **Transformation** : lecture de la section 6.1, découpage, regroupement des noms d'excipients,
   classement par catégorie ;
3. **Chargement** : tables prêtes à interroger dans une base DuckDB.

Le pipeline se relance tout seul chaque mois pour suivre les mises à jour de la base publique.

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
