# Feuille de route d'Excipedia

On coche au fur et à mesure. Durées indicatives pour deux personnes.

## Phase 0 : cadrage

- [x] Choisir l'idée, le nom (Excipedia) et l'orchestrateur (Dagster)
- [x] Vérifier les sources : fichiers de la base publique des médicaments, section 6.1 des RCP (test sur l'oméprazole)
- [ ] Conditions de réutilisation : fichiers en téléchargement libre et gratuit ; **reste à vérifier pour les pages RCP**
- [ ] Fixer la liste des catégories suivies : lactose, gélatine, alcool, aspartame, arachide, soja, blé, saccharose,
      sorbitol, parabènes, colorants azoïques, dioxyde de titane…

## Phase 1 : squelette et prise en main de Dagster (≈ 2 jours)

- [x] 2a. Arborescence, Git, README, `pyproject.toml`, `.gitignore`
- [x] 2b. Environnement virtuel et installation (`pip install -e ".[dev]"`)
- [x] 2c. Premier `definitions.py`, assets d'exemple, lancement de l'interface
- [ ] 2d. Premier commit, dépôt public sur GitHub, premier envoi

## Phase 2 : extraction (≈ 1 semaine)

- [ ] Ressource de téléchargement : pause entre deux requêtes, nouvelles tentatives, identification neutre
- [ ] Asset `fichiers_bdpm` : fichiers officiels rangés par date, avec une empreinte pour détecter les changements
- [ ] Asset `rcp_bruts` : pages RCP des médicaments génériques, avec cache et limite pour les essais
- [ ] Contrôle : part des RCP effectivement trouvés
- [ ] Plan B pour les RCP absents (archive de 2022 ou marqués « inconnu »)

## Phase 3 : transformation (1 à 2 semaines)

- [ ] Assets `medicaments` et `groupes_generiques` (encodage, tabulations)
- [ ] `parsing.py` : extraire la section 6.1 et découper la liste (parenthèses, sous-parties), avec tests
- [ ] Regrouper les noms d'excipients (variantes d'orthographe, numéros E)
- [ ] `categories.yaml` et classement (piège : « alcool benzylique » n'est pas de l'alcool éthylique)
- [ ] Annoter ≈ 200 RCP à la main et mesurer la précision de l'extraction
- [ ] Contrôles sur les données (groupes vides, taux d'excipients non classés…)

## Phase 4 : chargement et analyse (≈ 1 semaine)

- [ ] Schéma DuckDB : médicaments, groupes, excipients, catégories, comparaison par groupe
- [ ] Asset `comparaison_groupes` et export Parquet
- [ ] Résultat clé : « dans X % des groupes, changer de générique change l'exposition à telle catégorie »

## Phase 5 : automatisation (3 à 5 jours)

- [ ] Planification mensuelle dans Dagster
- [ ] Traitement incrémental : ne refaire que ce qui a changé
- [ ] GitHub Actions : tests à chaque envoi, pipeline mensuel, publication de la base en *release*
- [ ] Alerte si un contrôle échoue

## Phase 6 : outil de recherche (1 à 2 semaines)

- [ ] Choisir : Streamlit (Python, rapide) ou site statique avec DuckDB-WASM (sans serveur)
- [ ] Recherche d'un médicament, filtres « sans… », lien vers le RCP officiel, avertissement
- [ ] Mise en ligne

## Phase 7 : validation et diffusion (≈ 2 semaines)

- [ ] Tests par 3 à 5 pharmaciens et des associations de patients
- [ ] Corrections à partir de leurs retours
- [ ] Article de blog ou prépublication, publication des données ouvertes

**Total : ≈ 7 à 9 semaines.** Première démo (phases 1 à 4 sur 20 groupes de génériques) : 2 à 3 semaines.

## Décisions prises

| Date | Décision | Pourquoi |
|---|---|---|
| 2026-11-24 | Nom : Excipedia | Clair, libre sur GitHub, aucun produit existant de ce nom |
| 2026-11-24 | Orchestrateur : Dagster | Pensé « données » (assets), interface web, planification, contrôles |
| 2026-11-27 | Base : DuckDB | Un seul écrivain, peu de données, un fichier partageable en données ouvertes, aucun serveur. PostgreSQL le jour où des utilisateurs écriront |
| 2026-11-27 | Environnement : `venv` + `pip` | Déjà connu, pas de nouvel outil à apprendre en même temps |
