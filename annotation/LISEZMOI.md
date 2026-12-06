# Annotation : mesurer la précision d'Excipedia

200 médicaments tirés au hasard (graine fixe, `excipedia/annotation.py`) :
- 160 tirés au hasard, au prorata de chaque strate (source ANSM ou EMA × forme : comprimé, gélule, liquide…) ;
- 40 « pièges » : mélanges, traces, autres « alcools », lécithine, arômes, déclarations de l'ANSM absentes de la 6.1.

| Fichier | Qui | Lignes | Rôle |
|---|---|---|---|
| `lot_claude.xlsx` | Claude (rempli) | 200 | Lecture indépendante d'Excipedia, mêmes consignes. **Pas une annotation humaine** : sert à trouver les erreurs probables et donne une mesure provisoire |
| `arbitrage.xlsx` | vous deux, ensemble | les désaccords Excipedia / Claude | Trancher qui a raison (colonne « Verdict ») |
| `lot_A.xlsx` | personne A | 40 (20 + 20 communs) | Annotation humaine à l'aveugle, tirée parmi les non-pièges |
| `lot_B.xlsx` | personne B | 40 (20 + 20 communs) | idem |
| `echantillon.csv` | le script | 200 | lot, strate, piège ou non |
| `resultats.md` | le script | | le rapport |

Les 20 communs sont mêlés aux autres : on ne sait pas lesquels c'est. Ils mesurent l'accord entre vous deux.

**Comment annoter son lot** (≈ 1 h 20)
1. Ouvrir son lot dans Excel, Numbers ou LibreOffice ; lire l'onglet **Consignes**.
2. Pour chaque ligne : lire le « Texte 6.1 » (ou le RCP, lien « ouvrir »), mettre **D**, **M** ou **T** dans les
   catégories présentes, laisser vide les autres, puis **oui** dans « Fait ».
3. Ne regarder ni les résultats d'Excipedia ni `lot_claude.xlsx` avant d'avoir fini : l'annotation est à l'aveugle.
4. Enregistrer en .xlsx, commit, push. On peut s'arrêter et reprendre : seules les lignes « oui » comptent.

**Mesurer**

```bash
python -m excipedia.annotation mesurer
```

écrit `resultats.md`, en trois parties :
1. **la mesure humaine** (Excipedia contre vous deux), la seule à citer publiquement ; l'accord entre vous deux
   (kappa) ; et la fiabilité de la lecture de Claude, comparée à vous ;
2. **la mesure provisoire** sur les 200 (Excipedia contre Claude, corrigé par l'arbitrage) ;
3. **les erreurs probables** d'Excipedia à examiner.

Si `lot_claude.xlsx` change (nouvelle lecture), `python -m excipedia.annotation arbitrage` refait la liste des
désaccords ; il refuse d'écraser un arbitrage déjà commencé.
