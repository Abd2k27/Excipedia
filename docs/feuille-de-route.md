# Feuille de route d'Excipedia

On coche au fur et à mesure. Durées indicatives pour deux personnes.

## Phase 0 : cadrage

- [x] Choisir l'idée, le nom (Excipedia) et l'orchestrateur (Dagster)
- [x] Vérifier les sources : fichiers de la base publique des médicaments, section 6.1 des RCP (test sur l'oméprazole)
- [x] Conditions de réutilisation : jeu ANSM sous Licence Ouverte ; citer la source et la date de mise à jour,
      ne pas laisser croire à une caution de l'ANSM
- [x] Fixer la liste des catégories suivies : lactose, gélatine, alcool, aspartame, arachide, soja, blé, saccharose,
      sorbitol, parabènes, colorants azoïques, dioxyde de titane (12, dans `categories.yaml`)

## Phase 1 : squelette et prise en main de Dagster (≈ 2 jours)

- [x] 2a. Arborescence, Git, README, `pyproject.toml`, `.gitignore`
- [x] 2b. Environnement virtuel et installation (`pip install -e ".[dev]"`)
- [x] 2c. Premier `definitions.py`, assets d'exemple, lancement de l'interface
- [x] 2d. Premier commit, dépôt public sur GitHub, premier envoi

## Phase 2 : extraction (≈ 1 semaine)

Source : le jeu « ANSM Open Data » sur data.gouv.fr (Licence Ouverte), qui remplace la base publique
des médicaments à sa fermeture en janvier 2027. Encore marqué « travaux en cours » : les colonnes peuvent changer.

- [x] Ressource de téléchargement : pause entre deux requêtes, nouvelles tentatives, identification neutre
- [x] Asset `jeu_ansm` : le zip data.gouv rangé par date, avec son empreinte sha1 ; tables utiles :
      `specialite`, `groupe_generique`, `specialite_groupe_generique`, `excipient_effet_notoire`,
      `specialite_excipient_effet_notoire`, `document`
- [x] Contrôle : les colonnes attendues sont présentes (alerte si l'ANSM change le format)
- [x] Asset `rcp_bruts` : les RCP HTML listés dans `document`, pour les médicaments des groupes de génériques ;
      ne retélécharger que ceux dont le sha256 a changé ; limite pour les essais
- [x] Contrôle : part des RCP trouvés (≈ 90 % attendu, 8 644 sur 9 627 au 10/11/2026 ; mesuré : 89,8 %, 0 échec)
- [x] Plan B pour les ≈ 10 % sans RCP : ce sont les AMM centralisées (977 sur 983). Assets `documents_ema`
      (index JSON de l'EMA) et `rcp_ema` (RCP français en PDF, un par produit EMA, relié par `code_ema`)
- [x] Contrôle : part des génériques sans RCP ANSM couverts par l'EMA (≈ 99 % attendu, 970 sur 983 ;
      mesuré le 02/12/2026 : 98,7 %, 0 échec ; couverture totale ANSM + EMA : 9 614 sur 9 627, 99,9 %)
- [x] Les restants : 20 médicaments sans 6.1 (13 sans RCP ANSM ni EMA en français, 7 PDF EMA non rattachés),
      marqués « incomplete » dans `medicaments`, avec seulement les excipients à effet notoire déclarés par l'ANSM

## Phase 3 : transformation (1 à 2 semaines)

- [x] 3e. Assets `medicaments` (9 627 : 8 644 ansm, 963 ema, 20 incomplete ; titulaire, ATC, disponibilité,
      lien vers le RCP officiel), `groupes_generiques` (1 613 groupes, dont 1 410 comparables ; 240 sans référence
      active, le princeps ayant disparu ; membres dans un second fichier, un médicament peut être dans 2 ou 3 groupes)
      et `excipients_effet_notoire` (déclarations de l'ANSM pour 7 927 médicaments, reliées aux catégories par le
      même classement que la 6.1). Toujours relier par le code CIS, jamais par le nom (MOPRAL ≠ MOPRALPRO)
- [x] 3a. Asset `sections_61` : texte de la 6.1 des RCP ANSM entre les repères `RcpListeExcipients` et
      `RcpIncompatibilites`, secours par le titre (51 RCP), réparation d'un RCP doublement encodé ;
      8 644 sur 8 644 trouvées ; Parquet ; ne relit que les RCP dont le sha256 a changé
- [x] 3b. Asset `excipients_bruts` : une ligne par excipient mentionné (partie, libellé, numéro E, précision,
      mélange parent, trace « peut contenir ») ; 82 019 lignes pour 8 644 médicaments, 0,22 % de libellés suspects.
      Les « apostrophes perdues » étaient des caractères Windows invisibles (0x92), traduits dans `sections_61`
      (méthode version 2). La soja n'apparaît que dans un mélange (encre, Opadry…) pour 60 des 185 médicaments concernés
- [x] 3c. Asset `sections_61_ema` : PDF de l'EMA lus avec pypdfium2 (licence Apache/BSD, 44 s pour 389 PDF) ;
      un RCP par forme dans l'Annexe I, relié au CIS par RCP unique, nom exact, puis dosage + forme ; la 6.1
      découpée par dosage (74 sur 607) réduite au morceau du bon dosage ; dans le doute « non_rattache ».
      `excipients_bruts` lit les deux sources (colonne `source` : ansm / ema)
- [x] 3d. Nom normalisé (`nom_normalise` : minuscules, fautes fréquentes ; 4 243 → 3 993 noms distincts) ;
      `categories.yaml` (motifs, exclusions, numéros E, racines) et asset `excipients_classes` : une ligne par
      (médicament, catégorie), présence directe / dans un mélange / en trace, preuve par le nom ou le numéro E seul.
      7 296 médicaments ont au moins une catégorie. Contrôle « à revoir » (avertissement) : 6 RCP qui se contredisent
      (« Oxyde de fer rouge (E 110) »). Corrigé au passage : 1 360 sous-titres sans « : » lus comme des excipients,
      et les « Peut contenir des traces de… » hors parenthèses
- [ ] Regrouper les 200 noms les plus fréquents en substances (si l'outil de recherche en a besoin)
- [x] Mesure provisoire de la précision : 200 RCP (160 au hasard par strate + 40 pièges) lus par Claude avec les
      consignes d'annotation (`annotation/lot_claude.xlsx`). Présence ou absence : 273 sur 273, aucun désaccord avec
      Excipedia (précision et rappel 100 % sur cet échantillon). Type de présence juste dans 94,9 % des cas : 14
      catégories dans un mélange nommé (« OPADRY II blanc […] », « Opadry II, jaune … contenant : », arôme ou encre
      décrits en note « * ») lues « directe ». Rapport : `annotation/resultats.md`
- [x] Mesure humaine (la seule à citer), 7 déc. 2026 : 60 RCP tirés au hasard, annotés à la main et à l'aveugle.
      69 catégories présentes : 69 trouvées, aucune en trop (précision et rappel 100 % ; avec 69 cas, au moins
      ≈ 95 % avec une confiance de 95 %). Type de présence juste : 97,1 % (2 cas discutables : couche de pigment
      d'un patch, « (SEPIFILM 752 blanc) »). Lecture de Claude : 69 sur 69 également. Limites : les deux lots ont été
      annotés par la même personne (le kappa de 1,00 mesure sa constance, pas l'accord entre deux personnes) ;
      les catégories rares (éthanol, aspartame, colorants azoïques, parabènes…) n'apparaissent pas dans ces 60 RCP
- [ ] Faire annoter les 20 RCP communs par une deuxième personne, pour un vrai kappa (≈ 40 min)
- [x] Reconnaître les mélanges nommés : crochets (« OPADRY II blanc […] »), crochet orphelin retiré, parenthèse
      jamais refermée refermée en fin de ligne, « Opadry rose 85F240048 : » ou « … contenant : » puis la composition
      ligne à ligne, « Pelliculage (Opadry QX Marron) », notes « * » / « ** » et « Composition de l'arôme … : ».
      Sur toute la base : aucune catégorie gagnée ni perdue, 422 présences « directe » → « mélange » et 4 → « trace »
      (« * peut contenir des traces de soja »), libellés suspects 190 → 142. Échantillon : bon type 94,9 % → 99,6 %
      (reste « cellulose microcristalline (SEPIFILM 752 blanc) », ambigu)
- [x] Contrôles sur les données : `publication_coherente` (identifiants, composition vide, présence en double)
      et `publication_stable` (avertissement si un nombre baisse de plus de 5 % d'une publication à l'autre)
- [x] Contrôle de concordance : asset `concordance_ansm` et contrôle `concordance_ansm_non_trouves`
      (avertissement au-delà de 2 %). 5 793 accords, 54 déclarations non trouvées au départ (0,9 %), 48 après
      correction de nos ratés (« Lacotse », « rouge nouvelle coccine », rhum dans les arômes). Les 48 restants
      viennent de l'ANSM ou du RCP : lactose du lactulose (substance active), « lécithine » sans origine que
      l'ANSM dit de soja, excipient caché dans un arôme, déclaration plus ancienne que le RCP. Publiés comme
      présence `ansm_seulement` (format 2), pour que le site ne dise jamais « sans »

## Phase 4 : chargement et analyse (≈ 1 semaine)

- [x] Asset `publication` : 7 fichiers Parquet (8 avec `comparaisons`) à noms et colonnes fixes et `meta.json` dans `data/publication/`,
      contrôle `publication_coherente` ; échantillon de 20 groupes dans `exemples/` ; contrat décrit dans
      `docs/donnees-pour-le-site.md` ; première Release GitHub `donnees-2026-11-10`
- [x] Schéma : les fichiers Parquet publiés, lus par DuckDB (pas de fichier `.duckdb` à part)
- [x] Asset `comparaison_groupes` (groupe `analyse`) : une ligne par (groupe, catégorie), publiée en
      `comparaisons.parquet` (2 318 lignes) ; contrôles de cohérence avec `presences`
- [x] Résultat clé, page [`resultats.md`](resultats.md) régénérée par l'asset `resultats` : **dans 633 groupes
      sur 1 406 (45 %), changer de générique change l'exposition à au moins une catégorie** (577 avec une version
      sans non indisponible). Lactose : 321 des 647 groupes concernés (50 %)

## Phase 5 : automatisation (3 à 5 jours)

- [x] Passage hebdomadaire par GitHub Actions (workflow `Données`, chaque lundi), pas par Dagster ; publication
      seulement quand l'ANSM sort un nouveau jeu (≈ une fois par mois). Job Dagster `tout` et script
      `python -m excipedia.automatisation`
- [x] Traitement incrémental : jeu ANSM, RCP et PDF de l'EMA ne sont retéléchargés que s'ils ont changé ;
      `data/brut/` gardé dans le cache de GitHub Actions, avec ménage des anciennes versions
- [x] GitHub Actions : tests à chaque envoi (`Tests`), Release `donnees-<date>` automatique, `docs/resultats.md`
      et `exemples/` poussés à jour
- [x] Alerte : un contrôle « erreur » qui échoue bloque la publication et fait échouer la tâche (e-mail de
      GitHub) ; les avertissements sont écrits dans les notes de la Release
- [x] Premier passage sur GitHub le 9 déc. 2026 : réussi en 3 h 20 sans cache, Release `donnees-2026-12-02`
      publiée, résultats et échantillon poussés par le bot (644 groupes sur 1 415, 46 %)

## Phase 6 : outil de recherche (1 à 2 semaines)

- [x] Choisir : site statique avec DuckDB-WASM (sans serveur)
- [x] Recherche d'un médicament, filtres « sans… », lien vers le RCP officiel, avertissement
- [x] Mise en ligne : <https://abd2k27.github.io/Excipedia/>, données mises à jour toutes seules
- [x] Refonte : liste « Mes excipients à éviter », tableau de comparaison, illustrations
- [x] Comparer deux médicaments côte à côte : écarts sur les 12 excipients suivis seulement, car les fabricants
      nomment un même ingrédient de plusieurs façons
- [x] Une page par excipient : pourquoi il est suivi, ses noms courants, les médicaments qui en contiennent
- [x] Page « Chiffres clés », recalculée à partir des données
- [x] Gélule de l’accueil et mascotte en 3D (Three.js) ; le dessin reste affiché si la 3D n’est pas possible
- [x] Page « À propos » : le pipeline Dagster animé, les sources et les outils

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
| 2026-11-30 | Source : jeu « ANSM Open Data » (data.gouv) au lieu des pages du site actuel | Le site ferme en janvier 2027 ; Licence Ouverte claire ; RCP en HTML statique avec empreinte sha256 et repères stables pour la section 6.1. La table `composant` ne contient pas les excipients : on lit toujours la 6.1 |
| 2026-12-02 | Deuxième source : RCP de l'EMA pour les AMM centralisées | L'ANSM n'en publie aucun ; l'index JSON de l'EMA donne la version française et la date de mise à jour ; réutilisation permise en citant l'EMA. Couverture : 89,8 % → ≈ 99,9 % |
| 2026-12-03 | Catégories : motifs + exclusions + racines, classement par précaution sur le numéro E | Un mot seul piège (« alcool polyvinylique », « saccharine ») ; l'exclusion retire le nom entier avant de chercher ; un nom inconnu proche d'une catégorie n'est jamais classé en silence mais listé « à revoir » |
| 2026-12-03 | Les déclarations de l'ANSM passent par le même classement que la 6.1 | Une seule source de vérité (`categories.yaml`) ; pas de table de correspondance à tenir à la main |
| 2026-12-04 | Le site lit `data/publication/` (Release GitHub), jamais les fichiers intermédiaires | Noms et colonnes fixes, `version_format` qui monte à chaque changement : les deux pistes avancent sans se bloquer |
| 2026-12-05 | Une déclaration de l'ANSM absente de la 6.1 est publiée (`ansm_seulement`), pas ignorée | Par prudence : un excipient caché dans un arôme ou une lécithine de soja non précisée ne doit jamais apparaître « sans » |
| 2026-12-06 | Claude lit les 200 RCP de l'échantillon ; les humains n'en annotent que 60 (dont 20 en commun), à l'aveugle | Trouve vite les erreurs probables ; la mesure humaine reste la seule citée et vérifie aussi la lecture de Claude, qui peut se tromper comme Excipedia |
| 2026-12-08 | Comparaison par groupe : « contient » = directe, mélange, traces ou déclarée par la seule ANSM ; compositions incomplètes à part | Prudence : on n'affirme jamais qu'une version sans existe à tort |
| 2026-12-08 | Pas de fichier `.duckdb` ; `comparaisons.parquet` ajouté sans monter `version_format` | Les Parquet lus par DuckDB suffisent ; un fichier de plus ne gêne pas un lecteur existant |
| 2026-12-09 | Automatisation par GitHub Actions, pas par une planification Dagster | Une planification Dagster demande un ordinateur allumé en permanence ; Dagster reste le moteur, lancé dans la tâche |
| 2026-12-09 | Vérification chaque lundi, publication seulement si le jeu ANSM est nouveau | L'ANSM publie environ une fois par mois ; le passage hebdomadaire garde aussi le cache en vie (effacé après 7 jours sans lecture) |
| 2026-12-09 | Un contrôle « erreur » bloque la publication ; un « avertissement » la laisse passer en le signalant | Une baisse ou un écart avec l'ANSM peut être réel ; une incohérence des fichiers, jamais |
| 2026-12-22 | Sur le site, « non trouvé » reste neutre (ni coche verte, ni mascotte souriante) | Ce n'est pas une garantie d'absence ; un signe positif se lirait « sans danger » |
| 2026-12-22 | La liste des excipients à éviter reste dans le navigateur ; police hébergée avec le site | Donnée de santé : rien ne doit partir vers un serveur |
