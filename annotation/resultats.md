# Précision d'Excipedia, mesurée sur des RCP annotés

Précision : parmi les catégories qu'Excipedia trouve, la part juste. Rappel : parmi les catégories réellement présentes, la part qu'Excipedia trouve. « Bon type » : directe / mélange / trace identique.

## 1. Mesure humaine (la seule à citer)

Annotés à la main : A 40, B 40 (sur 40 chacun).

### Excipedia comparé aux annotateurs humains

60 médicaments.

| Catégorie | Vrais + | Faux + | Ratés | Précision | Rappel | Bon type de présence |
|---|---|---|---|---|---|---|
| arachide | 0 | 0 | 0 | — | — | — |
| aspartame | 0 | 0 | 0 | — | — | — |
| ble | 0 | 0 | 0 | — | — | — |
| colorants_azoiques | 0 | 0 | 0 | — | — | — |
| dioxyde_de_titane | 33 | 0 | 0 | 100,0 % | 100,0 % | 93,9 % |
| ethanol | 0 | 0 | 0 | — | — | — |
| gelatine | 7 | 0 | 0 | 100,0 % | 100,0 % | 100,0 % |
| lactose | 25 | 0 | 0 | 100,0 % | 100,0 % | 100,0 % |
| parabenes | 0 | 0 | 0 | — | — | — |
| saccharose | 3 | 0 | 0 | 100,0 % | 100,0 % | 100,0 % |
| soja | 1 | 0 | 0 | 100,0 % | 100,0 % | 100,0 % |
| sorbitol | 0 | 0 | 0 | — | — | — |
| **Toutes** | 69 | 0 | 0 | 100,0 % | 100,0 % | 97,1 % |

### Accord entre annotateurs (médicaments communs)

Kappa de Cohen : 1 = accord parfait, 0 = pas mieux que le hasard ; au-dessus de 0,8, l'accord est très bon.

| Catégorie | Paires | Kappa de Cohen |
|---|---|---|
| arachide | 20 | 1,00 |
| aspartame | 20 | 1,00 |
| ble | 20 | 1,00 |
| colorants_azoiques | 20 | 1,00 |
| dioxyde_de_titane | 20 | 1,00 |
| ethanol | 20 | 1,00 |
| gelatine | 20 | 1,00 |
| lactose | 20 | 1,00 |
| parabenes | 20 | 1,00 |
| saccharose | 20 | 1,00 |
| soja | 20 | 1,00 |
| sorbitol | 20 | 1,00 |
| **Toutes** | 240 | 1,00 |

Désaccords à trancher (exclus) :

aucun

### Fiabilité de la lecture de Claude, comparée aux humains

60 médicaments.

| Catégorie | Vrais + | Faux + | Ratés | Précision | Rappel | Bon type de présence |
|---|---|---|---|---|---|---|
| arachide | 0 | 0 | 0 | — | — | — |
| aspartame | 0 | 0 | 0 | — | — | — |
| ble | 0 | 0 | 0 | — | — | — |
| colorants_azoiques | 0 | 0 | 0 | — | — | — |
| dioxyde_de_titane | 33 | 0 | 0 | 100,0 % | 100,0 % | 97,0 % |
| ethanol | 0 | 0 | 0 | — | — | — |
| gelatine | 7 | 0 | 0 | 100,0 % | 100,0 % | 100,0 % |
| lactose | 25 | 0 | 0 | 100,0 % | 100,0 % | 100,0 % |
| parabenes | 0 | 0 | 0 | — | — | — |
| saccharose | 3 | 0 | 0 | 100,0 % | 100,0 % | 100,0 % |
| soja | 1 | 0 | 0 | 100,0 % | 100,0 % | 100,0 % |
| sorbitol | 0 | 0 | 0 | — | — | — |
| **Toutes** | 69 | 0 | 0 | 100,0 % | 100,0 % | 98,6 % |

## 2. Mesure provisoire (lecture de Claude, corrigée par l'arbitrage)

0 verdicts d'arbitrage ; 0 désaccords Excipedia / Claude encore à trancher (arbitrage.xlsx). Tant qu'il en reste, cette mesure suppose que Claude a raison.

### Tous les médicaments de l'échantillon

200 médicaments.

| Catégorie | Vrais + | Faux + | Ratés | Précision | Rappel | Bon type de présence |
|---|---|---|---|---|---|---|
| arachide | 0 | 0 | 0 | — | — | — |
| aspartame | 9 | 0 | 0 | 100,0 % | 100,0 % | 100,0 % |
| ble | 0 | 0 | 0 | — | — | — |
| colorants_azoiques | 8 | 0 | 0 | 100,0 % | 100,0 % | 100,0 % |
| dioxyde_de_titane | 120 | 0 | 0 | 100,0 % | 100,0 % | 99,2 % |
| ethanol | 5 | 0 | 0 | 100,0 % | 100,0 % | 100,0 % |
| gelatine | 29 | 0 | 0 | 100,0 % | 100,0 % | 100,0 % |
| lactose | 78 | 0 | 0 | 100,0 % | 100,0 % | 100,0 % |
| parabenes | 3 | 0 | 0 | 100,0 % | 100,0 % | 100,0 % |
| saccharose | 11 | 0 | 0 | 100,0 % | 100,0 % | 100,0 % |
| soja | 9 | 0 | 0 | 100,0 % | 100,0 % | 100,0 % |
| sorbitol | 1 | 0 | 0 | 100,0 % | 100,0 % | 100,0 % |
| **Toutes** | 273 | 0 | 0 | 100,0 % | 100,0 % | 99,6 % |

### Tirés au hasard seulement (sans les pièges)

160 médicaments.

| Catégorie | Vrais + | Faux + | Ratés | Précision | Rappel | Bon type de présence |
|---|---|---|---|---|---|---|
| arachide | 0 | 0 | 0 | — | — | — |
| aspartame | 4 | 0 | 0 | 100,0 % | 100,0 % | 100,0 % |
| ble | 0 | 0 | 0 | — | — | — |
| colorants_azoiques | 3 | 0 | 0 | 100,0 % | 100,0 % | 100,0 % |
| dioxyde_de_titane | 92 | 0 | 0 | 100,0 % | 100,0 % | 98,9 % |
| ethanol | 1 | 0 | 0 | 100,0 % | 100,0 % | 100,0 % |
| gelatine | 24 | 0 | 0 | 100,0 % | 100,0 % | 100,0 % |
| lactose | 61 | 0 | 0 | 100,0 % | 100,0 % | 100,0 % |
| parabenes | 2 | 0 | 0 | 100,0 % | 100,0 % | 100,0 % |
| saccharose | 8 | 0 | 0 | 100,0 % | 100,0 % | 100,0 % |
| soja | 2 | 0 | 0 | 100,0 % | 100,0 % | 100,0 % |
| sorbitol | 0 | 0 | 0 | — | — | — |
| **Toutes** | 197 | 0 | 0 | 100,0 % | 100,0 % | 99,5 % |

## 3. Erreurs probables d'Excipedia (référence : humains, sinon arbitrage, sinon Claude)

aucune

Mauvais type de présence (la catégorie est bien trouvée ; seul l'affichage change) :

- 60200500 · dioxyde_de_titane : attendu directe, Excipedia melange
- 66300735 · dioxyde_de_titane : attendu melange, Excipedia directe
