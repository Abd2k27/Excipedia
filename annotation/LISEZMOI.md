# Annotation à la main : mesurer la précision d'Excipedia

200 médicaments tirés au hasard (graine fixe, `excipedia/annotation.py`) :
- 160 tirés au hasard, au prorata de chaque strate (source ANSM ou EMA × forme : comprimé, gélule, liquide…) ;
- 40 « pièges » : mélanges, traces, autres « alcools », lécithine, arômes, déclarations de l'ANSM absentes de la 6.1.

| Fichier | Pour qui | Lignes |
|---|---|---|
| `lot_A.xlsx` | personne A | 110 (90 + 20 communs) |
| `lot_B.xlsx` | personne B | 110 (90 + 20 communs) |
| `echantillon.csv` | le script | quel médicament est dans quel lot, sa strate, piège ou non |

Les 20 communs sont mêlés aux autres, on ne sait pas lesquels c'est : ils mesurent l'accord entre nous deux.

**Comment faire**
1. Ouvrir son lot dans Excel, Numbers ou LibreOffice ; lire l'onglet **Consignes** (ce qui compte ou non dans
   chaque catégorie).
2. Pour chaque ligne : lire le « Texte 6.1 » (ou le RCP, lien « ouvrir »), mettre **D**, **M** ou **T** dans
   les catégories présentes, laisser vide les autres, puis **oui** dans « Fait ». Environ 2 minutes par ligne.
3. Ne pas regarder les résultats d'Excipedia avant d'avoir fini : l'annotation est à l'aveugle.
4. Enregistrer au même format (.xlsx), commit, push. On peut s'arrêter et reprendre : seules les lignes « oui »
   comptent.

**Mesurer**

```bash
python -m excipedia.annotation mesurer
```

écrit `resultats.md` : précision et rappel par catégorie (tous, et sans les pièges), kappa de Cohen sur les
communs, désaccords à trancher, et la liste des erreurs d'Excipedia à examiner.
