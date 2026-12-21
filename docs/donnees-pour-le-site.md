# Les données pour le site : ce qui est disponible, où, et comment s'en servir

Cette fiche est le contrat entre le pipeline (piste A) et le site (piste B). Le pipeline produit 8 fichiers
Parquet et un `meta.json`. Leurs noms et leurs colonnes ne changent pas sans que `version_format` monte dans
`meta.json` et que cette fiche soit mise à jour.

## 1. Où sont les fichiers

| Quoi | Où | Pour quoi faire |
|---|---|---|
| **Toutes les données** (≈ 1,3 Mo) | Release GitHub `donnees-AAAA-MM-JJ` du dépôt, toujours la [dernière](https://github.com/Abd2k27/Excipedia/releases/latest) | Le site réel |
| **Un échantillon** (20 groupes, 470 médicaments, 100 Ko) | Dossier [`exemples/`](../exemples) du dépôt, versionné | Développer hors ligne, tests du site |
| Les données fraîches, chez la piste A | `data/publication/`, écrit par l'asset Dagster `publication` | Préparer la Release suivante |

**Récupérer les données** sans lancer le pipeline :

```bash
gh release download -R Abd2k27/Excipedia -p '*' -D donnees   # la dernière Release
```

Ou sans `gh`, fichier par fichier, toujours la dernière Release :
`https://github.com/Abd2k27/Excipedia/releases/latest/download/medicaments.parquet`.

**Attention pour un site statique :** ces liens GitHub ne sont pas faits pour être lus directement par un
navigateur (redirections, en-têtes CORS non garantis). Le site doit embarquer sa propre copie des fichiers
(les copier au moment de construire le site), et non les lire chez GitHub.

**C'est ce que fait le site du dépôt** (`site/`) : le workflow `Deploy Excipedia` télécharge la dernière Release
dans `site/public/donnees/` juste avant `npm run build`. Il tourne à chaque push sur `main` et après chaque
passage du workflow `Données` : une nouvelle Release arrive donc en ligne toute seule. Ce dossier n'est pas
versionné ; en local, le remplir une fois avec `npm run donnees` (dans `site/`, demande `gh`).

**L'échantillon** contient le groupe de l'oméprazole 20 mg gélule (14), un groupe avec une composition venue de
l'EMA (701), un avec un médicament incomplet (1246), un avec un médicament sans excipient (25) et les groupes
comparables les plus fournis. Il se refait avec `python -m excipedia.exemples` ; la liste est dans
`exemples/meta.json`.

## 2. Comment les fichiers se relient

```
                     categories (12)
                          │ code = categorie
                          ▼
groupes ──code_groupe── membres ──cis── medicaments ──cis── presences      (catégories trouvées dans la 6.1)
 (1 613)                (9 674)         (9 627)       ├─cis── excipients     (liste complète de la 6.1)
                                                      └─cis── declarations_ansm (ce que l'ANSM déclare)
   │
   └──code_groupe── comparaisons (par groupe et catégorie : combien avec, combien sans)
```

- On relie **toujours par `cis` ou `code_groupe`**, jamais par le nom (MOPRAL ≠ MOPRALPRO).
- Tous les identifiants sont du **texte** (`"14"`, `"60806188"`) : ne pas les convertir en nombres. Pour trier les
  groupes dans l'ordre, `code_groupe::INTEGER`.
- **Un médicament peut appartenir à 2 ou 3 groupes** : `membres` n'a pas de clé unique sur `cis`.

## 3. Les fichiers, colonne par colonne

### `medicaments.parquet` : une ligne par médicament (9 627)

Les médicaments actifs qui sont dans au moins un groupe de génériques.

| Colonne | Type | Sens |
|---|---|---|
| `cis` | texte | Code CIS, l'identifiant officiel du médicament. Clé unique |
| `denomination` | texte | Nom complet : « OMEPRAZOLE ALMUS 20 mg, gélule gastro-résistante » |
| `titulaire` | texte | Laboratoire titulaire de l'AMM |
| `code_atc`, `libelle_atc` | texte | Classe thérapeutique : « A02BC01 », « Oméprazole ». Parfois vide |
| `procedure` | texte | `NATIONALE`, `DECENTRALISEE`, `RECONNAISSANCE_MUTUELLE`, `CENTRALISEE` (AMM européenne) |
| `disponibilite` | texte | `DISPONIBLE` (7 233), `PARTIELLE` (769), `INDISPONIBLE` (1 625) : à afficher, car un médicament indisponible n'est pas une alternative |
| `source_composition` | texte | D'où vient la liste des excipients : `ansm` (8 644), `ema` (963), `incomplete` (20). Voir le piège n° 1. `incomplete_inconnue` est possible dans une version future |
| `sans_excipient` | booléen | Le RCP dit « aucun excipient » (129 médicaments, par exemple des solutions de lactulose) |
| `url_rcp` | texte | Lien vers le RCP officiel (page ANSM, ou PDF de l'EMA). Vide pour 13 médicaments |
| `date_rcp` | texte | Date de mise à jour du RCP, `AAAA-MM-JJ` |

### `groupes.parquet` : une ligne par groupe de génériques (1 613)

| Colonne | Type | Sens |
|---|---|---|
| `code_groupe` | texte | Identifiant du groupe |
| `libelle` | texte | Libellé officiel : « OMEPRAZOLE 20 mg - MOPRAL 20 mg, gélule gastro-résistante - … » |
| `code_atc`, `libelle_atc` | texte | Classe thérapeutique du groupe |
| `membres_actifs` | entier | Nombre de médicaments actifs dans le groupe |
| `references_actives` | entier | Nombre de médicaments de référence (princeps) encore actifs. 0 pour 240 groupes : le princeps a disparu, c'est normal |
| `comparable` | booléen | Au moins 2 membres : il y a un choix à comparer (1 410 groupes) |

### `membres.parquet` : une ligne par (groupe, médicament) (9 674)

| Colonne | Type | Sens |
|---|---|---|
| `code_groupe` | texte | → `groupes` |
| `cis` | texte | → `medicaments` |
| `role` | texte | `REFERENCE` (le princeps), `GENERIQUE`, `GENERIQUE_AVEC_COMPLEMENTARITE_POSOLOGIQUE`, `SUBSTITUTION` |

### `categories.parquet` : les 12 catégories suivies

| Colonne | Type | Sens |
|---|---|---|
| `code` | texte | `lactose`, `gelatine`, `ethanol`, `aspartame`, `arachide`, `soja`, `ble`, `saccharose`, `sorbitol`, `parabenes`, `colorants_azoiques`, `dioxyde_de_titane` |
| `libelle` | texte | Nom à afficher : « Alcool (éthanol) », « Blé (gluten) »… |
| `note` | texte | Pourquoi elle est suivie et le piège éventuel, à afficher en info-bulle |
| `ordre` | entier | Ordre d'affichage |

Le site ne doit pas coder la liste en dur : il la lit ici. Elle vient de `excipedia/categories.yaml`.

### `presences.parquet` : une ligne par (médicament, catégorie) (12 666)

C'est le fichier principal des filtres « sans… ». Une ligne veut dire : la catégorie est dans le médicament, ou
l'ANSM dit qu'elle y est.

| Colonne | Type | Sens |
|---|---|---|
| `cis` | texte | → `medicaments` |
| `categorie` | texte | → `categories.code` |
| `presence` | texte | `directe` (cité comme excipient), `melange` (dans un mélange : encre, pelliculage Opadry, arôme…), `trace` (« peut contenir des traces de »), `ansm_seulement` (l'ANSM la déclare, mais la 6.1 du RCP ne la montre pas : 48 cas). Pour les trois premières, la plus directe l'emporte |
| `preuve` | texte | `nom` (le nom de l'excipient le dit), `numero_e` (seul le numéro E le dit, le nom dit autre chose : 5 cas, à afficher avec prudence) ou `ansm` (pour `ansm_seulement`) |
| `libelles` | texte | Les libellés qui justifient la ligne, séparés par « ; » : ceux du RCP, ou celui de l'ANSM pour `ansm_seulement` |
| `declare_ansm` | booléen | L'ANSM déclare aussi cette catégorie comme excipient à effet notoire. Faux pour la gélatine et le dioxyde de titane, que l'ANSM ne déclare jamais, et quand notre lecture trouve plus que l'ANSM (soja caché dans une encre, éthanol sous le seuil de déclaration…) |

**Pourquoi `ansm_seulement` ?** Quand l'ANSM déclare un excipient que la 6.1 ne montre pas (caché dans un
« arôme fraise », « lécithine » sans origine que l'ANSM dit de soja, déclaration plus ancienne que le RCP…), on
ne peut pas dire « sans ». Le site affiche par exemple : « L'ANSM signale du sorbitol, absent de la liste des
excipients du RCP : vérifier avec le pharmacien. »

### `excipients.parquet` : la liste complète de la 6.1 (91 144 lignes)

Pour afficher la composition d'un médicament telle que le RCP la donne.

| Colonne | Type | Sens |
|---|---|---|
| `cis` | texte | → `medicaments` |
| `ordre` | entier | Ordre dans le RCP : trier dessus |
| `partie` | texte | « Noyau du comprimé », « Pelliculage », « Contenu de la gélule »… Vide si le RCP ne découpe pas |
| `libelle` | texte | Le libellé tel qu'écrit dans le RCP |
| `numero_e` | texte | « E171 » si le RCP le donne |
| `precision` | texte | Ce qui était entre parenthèses (« huile (de soja) ») |
| `contenu_dans` | texte | Le mélange parent : « saccharose » est dans « Sphères de sucre ». Vide sinon |
| `trace` | booléen | Mentionné en « peut contenir des traces de » |

### `declarations_ansm.parquet` : ce que l'ANSM déclare (12 846 lignes)

Les « excipients à effet notoire » déclarés par l'ANSM, indépendamment de notre lecture du RCP.

| Colonne | Type | Sens |
|---|---|---|
| `cis` | texte | → `medicaments` |
| `code`, `libelle` | texte | Code et nom de l'excipient selon l'ANSM (« Lactose », « Huile d'arachide ») |
| `categorie` | texte | → `categories.code`, ou vide si l'excipient n'est pas suivi (sodium, potassium… : 6 885 lignes) |

Utile surtout pour les 20 médicaments `incomplete` : c'est tout ce qu'on sait d'eux.

### `comparaisons.parquet` : une ligne par (groupe, catégorie) (2 318 lignes)

Le calcul « existe-t-il une version sans… dans ce groupe ? », déjà fait. Seulement pour les groupes comparables
ayant au moins 2 médicaments de composition connue, et seulement pour les catégories qu'au moins un membre
contient : pas de ligne = aucun membre connu ne la contient (ou groupe non comparé).

| Colonne | Type | Sens |
|---|---|---|
| `code_groupe` | texte | → `groupes` |
| `categorie` | texte | → `categories.code` |
| `membres_connus` | entier | Membres dont la composition est connue (`ansm` ou `ema`) |
| `avec` | entier | Membres qui la contiennent : toute ligne de `presences`, `ansm_seulement` compris |
| `sans` | entier | `membres_connus - avec` |
| `sans_disponibles` | entier | Parmi les `sans`, ceux dont `disponibilite` ne vaut pas `INDISPONIBLE` |
| `inconnus` | entier | Membres de composition incomplète, comptés ni avec ni sans |
| `statut` | texte | `tous` (tous les connus la contiennent) ou `variable` (une version sans existe) |

Les comptes se retrouvent exactement dans `presences` (contrôle `publication_coherente`). Le site peut afficher,
sur la page d'un médicament qui contient du lactose : « 14 autres médicaments de ce groupe n'en contiennent pas ».

### `meta.json`

```json
{
  "version_format": 2,
  "jeu_ansm": "2026-11-10_fcf9fed5",
  "date_jeu_ansm": "2026-11-10",
  "genere_le": "2026-12-04T11:30:20+00:00",
  "lignes": {"medicaments": 9627, "...": "..."},
  "medicaments_par_categorie": {"lactose": 3921, "...": "..."},
  "precedent": {"jeu_ansm": "…", "genere_le": "…", "lignes": {}, "medicaments_par_categorie": {}},
  "sources": ["ANSM, jeu « ANSM Open Data » (data.gouv.fr), Licence Ouverte 2.0", "EMA …"],
  "avertissement": "Excipedia informe ; il ne remplace ni le RCP officiel ni l'avis d'un pharmacien …"
}
```

Le site affiche `date_jeu_ansm` (« données ANSM du 10 novembre 2026 »), les `sources` et l'`avertissement`. Il
vérifie `version_format` au chargement : s'il ne vaut pas celui qu'il connaît, il s'arrête avec un message
clair plutôt que d'afficher des données mal lues.

## 4. Les pièges à connaître

1. **Une absence de ligne dans `presences` ne veut dire « sans » que si la composition est connue.** Un
   médicament est « sans lactose » si `source_composition` vaut `ansm` ou `ema` **et** qu'il n'a pas de ligne
   `lactose` dans `presences`. Pour un médicament `incomplete`, on ne sait pas : afficher « composition
   inconnue, voir le RCP », jamais « sans ».
2. **« Sans » veut dire « non trouvé dans le RCP », pas « garanti sans ».** Le texte du site doit le dire.
3. **`melange`, `trace` et `ansm_seulement` comptent.** Une personne allergique au soja doit voir le soja caché dans une encre.
   Le filtre « sans soja » exclut donc toute ligne de `presences`, quelle que soit la présence ; l'affichage
   peut les distinguer.
4. **La gélatine et la lécithine** : on ne sait pas d'où elles viennent (porc, bœuf, poisson, soja…), et on ne
   le devine pas. Ne pas écrire « d'origine porcine ».
5. **Un médicament peut être dans plusieurs groupes** : ne pas compter les médicaments en comptant `membres`.
6. **Toujours mettre le lien `url_rcp`** à côté d'une composition : c'est la source officielle.

## 5. Requêtes prêtes à l'emploi (DuckDB, en Python ou dans le navigateur avec DuckDB-WASM)

Déclarer d'abord les fichiers comme des vues :

```sql
CREATE VIEW medicaments AS SELECT * FROM 'donnees/medicaments.parquet';
CREATE VIEW groupes     AS SELECT * FROM 'donnees/groupes.parquet';
CREATE VIEW membres     AS SELECT * FROM 'donnees/membres.parquet';
CREATE VIEW categories  AS SELECT * FROM 'donnees/categories.parquet';
CREATE VIEW presences   AS SELECT * FROM 'donnees/presences.parquet';
CREATE VIEW excipients  AS SELECT * FROM 'donnees/excipients.parquet';
```

**Chercher un médicament ou un groupe par son nom**

```sql
SELECT code_groupe, libelle, membres_actifs
FROM groupes
WHERE libelle ILIKE '%omeprazole 20 mg%'
ORDER BY membres_actifs DESC;
```

(Les libellés sont en majuscules sans accents pour les molécules, avec accents ailleurs : pour une recherche
tolérante, comparer avec `strip_accents(lower(...))` des deux côtés.)

**Le tableau d'un groupe : chaque boîte et ses catégories**

```sql
SELECT m.cis, m.denomination, m.titulaire, m.disponibilite, m.source_composition, m.url_rcp,
       list(p.categorie || ':' || p.presence ORDER BY p.categorie) FILTER (WHERE p.categorie IS NOT NULL) AS categories
FROM membres mb
JOIN medicaments m USING (cis)
LEFT JOIN presences p USING (cis)
WHERE mb.code_groupe = '14'
GROUP BY ALL
ORDER BY m.denomination;
```

**Les boîtes d'un groupe sans lactose** (en respectant le piège n° 1)

```sql
SELECT m.cis, m.denomination, m.titulaire
FROM membres mb
JOIN medicaments m USING (cis)
WHERE mb.code_groupe = '14'
  AND m.source_composition IN ('ansm', 'ema')
  AND m.cis NOT IN (SELECT cis FROM presences WHERE categorie = 'lactose')
ORDER BY m.denomination;
```

Pour l'oméprazole 20 mg gélule (27 boîtes), 4 contiennent du lactose : il en reste 23.

**La composition complète d'un médicament**

```sql
SELECT partie, libelle, numero_e, contenu_dans, trace
FROM excipients
WHERE cis = '60806188'
ORDER BY ordre;
```

### Les groupes où une version sans lactose existe

```sql
SELECT g.code_groupe, g.libelle, c.avec, c.sans, c.sans_disponibles
FROM 'comparaisons.parquet' c JOIN 'groupes.parquet' g USING (code_groupe)
WHERE c.categorie = 'lactose' AND c.statut = 'variable'
ORDER BY c.sans DESC;
```

## 6. Ce qui peut encore bouger, et comment on se prévient

- Les **valeurs** changent à chaque nouvelle Release (nouveau jeu ANSM, `categories.yaml` amélioré) : c'est
  normal, le site ne suppose aucun chiffre.
- Historique du format : **1** (4 déc. 2026), **2** (5 déc. 2026 : `presences` gagne `declare_ansm` et la
  présence `ansm_seulement`). Le 8 déc. 2026, ajout de `comparaisons.parquet` sans changer le format : un
  fichier de plus ne gêne pas un lecteur existant.
- Les **colonnes** ne changent pas sans que `version_format` monte, que cette fiche soit mise à jour dans le
  même commit, et que l'autre soit prévenu.
- Une nouvelle Release porte le nom `donnees-<date du jeu ANSM>`. GitHub Actions la publie tout seul quand
  l'ANSM sort un nouveau jeu (environ une fois par mois) : le site peut toujours lire la dernière Release.

## 7. Comment une nouvelle Release est publiée

**Automatiquement**, par le workflow GitHub Actions `Données` (`.github/workflows/donnees.yml`), chaque lundi :

1. Il regarde la dernière version du jeu ANSM. Si la Release `donnees-<date>` existe déjà, il s'arrête.
2. Sinon, il lance tout le pipeline (`python -m excipedia.automatisation lancer --menage`), avec ses 16 contrôles.
3. Si aucun contrôle de sévérité « erreur » n'échoue, il crée la Release, avec en notes le résultat clé et les
   contrôles en avertissement, puis pousse `docs/resultats.md` et `exemples/` à jour sur `main`. Sinon, la
   tâche échoue, rien n'est publié et GitHub prévient par e-mail.
4. Une fois `Données` terminé, le workflow `Deploy Excipedia` reconstruit le site avec la dernière Release.

Le résumé de chaque passage est dans l'onglet Actions du dépôt.

**À la main**, si besoin : onglet Actions → Données → *Run workflow*. Ou en local :

```bash
python -m excipedia.automatisation lancer
gh release create donnees-<date> data/publication/* -R Abd2k27/Excipedia \
  --title "Données du <date>" --notes-file data/notes-release.md
```
