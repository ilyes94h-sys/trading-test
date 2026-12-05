# Carnet de bord

_Mis à jour le 2026-12-05 21:24 (heure de Paris). Argent fictif : compte Alpaca papier._

## Performance depuis le début

Période 2026-12-05 → 2026-12-05 · 1 réveils · rendement +0.00 % vs SPY n/d (écart n/d) · baisse max 0.0 % · ordres exécutés 0, bloqués 0, proposés 1 · glissement moyen None pb · coût IA simulé 0.28 $ (rendement net de l'IA -0.00 %)

## 💶 Coût IA simulé (comme si les tokens étaient payés)

Ce mois-ci : **0.24 €** dépensés · objectif 15 €, plafond 20 € · moyenne 0.24 € par réveil · projection fin de mois **4.82 €**

| Agent | Modèle | Coût du mois | Tokens lus | Tokens écrits | Recherches |
|---|---|---:|---:|---:|---:|
| arbitre | claude-opus-5-5 | 0.15 € | 36 309 | 4 269 | 0 |
| bull-analyst | claude-sonnet-5-5 | 0.05 € | 22 745 | 1 650 | 1 |
| bear-analyst | claude-sonnet-5-5 | 0.03 € | 12 611 | 1 643 | 0 |
| orchestrateur | claude-haiku-5-5 | 0.01 € | 337 062 | 4 876 | 0 |

Budget appliqué au dernier réveil : mode large, 10 recherches et 5 lectures par analyste.

## Positions

Aucune position (100 % cash).

Valeur totale : **100000.0 $** · cash : 100000.0 $

## Stratégie active

# Stratégie active (rédigée le 2026-12-05, premier réveil)

## Objectif
Battre SPY, net du coût de l'IA, avec une baisse maximale inférieure à celle de l'indice. Le compte est fictif, mais on le gère comme de l'argent réel : la discipline compte plus que les coups d'éclat.

## Architecture du portefeuille
- **Cœur indiciel (30 à 50 %)** : SPY, éventuellement QQQ. Il sert d'exposition de base au marché, pour ne pas laisser le cash peser sur la performance face à la référence. Il se construit par tranches de 4 à 5 %, sans demander l'accord d'Ilyes, à raison d'une tranche par réveil au plus, et seulement si SPY reste au-dessus de son plus bas 20 jours.
- **Satellites (30 à 50 %)** : actions individuelles avec une thèse écrite (catalyseur, horizon, condition d'invalidation). Une ligne pèse 3 à 5 % par défaut. Elle peut monter jusqu'à 8 % en plusieurs tranches, uniquement si la thèse est confirmée par les faits.
- **Cash (≥ 10 %)** : au-dessus de la réserve obligatoire de 5 %, il sert à profiter des excès de marché.

## Diversification
- La tech et les mégacaps corrélées (NVDA, MSFT, GOOGL, AMZN, AAPL, plus QQQ en transparence) ne dépassent pas 35 % du portefeuille au total.
- Il faut au moins trois secteurs dans les satellites dès qu'on en a plus de quatre lignes : énergie, finance, santé, consommation, etc.

## Règles d'entrée
- On n'achète pas un titre en chute libre (plus de 5 % sur un jour) au réveil suivant si la cause n'a pas été vérifiée par une source. On attend que la cause soit identifiée et que le cours se stabilise : 2 à 3 clôtures au-dessus d'un niveau défini.
- On entre en 2 ou 3 tranches. La 2e tranche se fait seulement si le cours tient au-dessus du niveau d'invalidation.
- Le prix limite d'achat est fixé entre +0,2 et +0,5 % du dernier cours. Après un week-end ou une séance de forte baisse, on accepte de ne pas être exécuté plutôt que de courir après le prix.
- Une idée sans source vérifiée (résultats, guidance, actualité datée) peut au mieux justifier une petite taille, jamais une ligne pleine.

## Règles de sortie
- La condition d'invalidation écrite à l'entrée est respectée : si elle est atteinte en clôture, on vend au réveil suivant, sauf fait nouveau documenté.
- Une ligne qui perd 12 % depuis l'entrée est revue obligatoirement. On la vend sauf si la thèse est intacte et vérifiée.
- On prend une partie des gains (un tiers) quand une ligne dépasse 8 % du portefeuille ou gagne plus de 25 %.

## Arbitrage Bull / Bear
- Une conviction ne pèse que si elle s'appuie sur des sources. Un argument non vérifié ne fait que réduire la taille d'une position.
- Bear a la priorité sur le timing (risque de gap, couteau qui tombe). Bull a la priorité sur le coût de l'inaction quand le marché n'est pas en tendance baissière (SPY au-dessus de son plus bas 20 j).
- On trace chaque thèse dans decision.md pour juger plus tard quel camp est le mieux calibré.

## Économie
Pas plus de 2 ordres par réveil en régime normal. Ne rien faire est une décision valable. On évite la rotation inutile.

## État au 2026-12-05
Le portefeuille est 100 % en cash. Le marché sort d'un selloff sur l'IA et la tech (NVDA -24,7 % sur 20 j, MSFT -15,9 %). Première tranche SPY de 4,4 %. NVDA et MSFT sont en observation, sans achat avant que la cause soit vérifiée et que le cours se stabilise. GOOGL et les secteurs défensifs (XOM, JPM, UNH) sont des candidats pour les satellites.

## Derniers réveils

### 2026-12-05T20:24Z

**Marché** : séance de vendredi en forte baisse et menée par la tech (QQQ -2,56 %, NVDA -9,29 %, MSFT -3,63 %). SPY recule de 1,46 % mais reste stable sur 5 jours. Le marché est fermé jusqu'à lundi.
**Bull a dit** : il faut acheter la baisse de NVDA et de MSFT par petites tranches, et GOOGL pour sa force relative. Il a fait une seule recherche, donc ses fondamentaux ne sont pas vérifiés. **Bear a dit** : il ne faut pas rattraper le couteau qui tombe sur NVDA et MSFT, il faut entrer par tranches et plafonner la tech à 30-35 %. Il n'a fait aucune recherche.
**Décision** : un seul ordre, 6 SPY à 729,67 $ maximum (4,4 %), comme première tranche d'exposition au marché. Je n'achète aucun titre de la tech isolé, parce que la cause de la chute est inconnue et qu'un gap est possible lundi. Bear l'emporte sur le timing, Bull sur le fait qu'il ne faut pas rester 100 % cash.
**Thèses ouvertes** : SPY : exposition de base à l'indice de référence, construite par tranches. Elle est invalidée par une clôture sous 686,75 $.
**À surveiller au prochain réveil** : l'exécution de l'ordre SPY. NVDA : cause de la baisse, tenue de 124 $ et clôtures au-dessus de 140 $. MSFT : support à 446 $. GOOGL : force relative. Calendrier macro (CPI, Fed de décembre) et dates de résultats. Bull et Bear doivent utiliser leurs recherches web pour identifier la cause du selloff de l'IA.
**Suggestions pour Ilyes** : au premier réveil, les deux agents ont très peu cherché (1 recherche et 0 recherche sur 10). Il faudrait peut-être exiger un minimum de recherches avant d'émettre une conviction.

## Derniers ordres (contrôle des montants)

| Réveil | Sens | Qté | Titre | Prix limite | Montant | Statut | Motif |
|---|---|---:|---|---:|---:|---|---|
| 2026-12-05T20:24Z | buy | 6 | SPY | 729.67 | 4378.02 | envoyé | OK |

## Mémoire périodique

_Aucun résumé périodique pour l'instant (le premier arrive après une semaine complète)._
