# Carnet de bord

_Mis à jour le 2026-12-10 21:13 (heure de Paris). Argent fictif : compte Alpaca papier._

## Performance depuis le début

Période 2026-12-10 → 2026-12-10 · 1 réveils · rendement +0.00 % vs SPY n/d (écart n/d) · baisse max 0.0 % · ordres exécutés 0, bloqués 0, proposés 3 · glissement moyen None pb · coût IA simulé 1.85 $ (rendement net de l'IA -0.06 %)

## 💶 Coût IA simulé (comme si les tokens étaient payés)

Ce mois-ci : **0.45 €** dépensés · objectif 15 €, plafond 20 € · moyenne 0.45 € par réveil · projection fin de mois **7.16 €**

Bull et Bear sur Gemini (facture Google réelle, **hors budget** ci-dessus, plafonnée par le solde prépayé) : **1.15 €** ce mois-ci.

| Agent | Modèle | Coût du mois | Tokens lus | Tokens écrits | Recherches |
|---|---|---:|---:|---:|---:|
| bull-analyst (Gemini hors budget) | gemini-4-neon | 0.61 € | 213 692 | 32 254 | 9 |
| bear-analyst (Gemini hors budget) | gemini-4-neon | 0.54 € | 190 325 | 28 987 | 9 |
| arbitre | claude-opus-5-5 | 0.44 € | 229 285 | 10 590 | 0 |
| orchestrateur | claude-haiku-5-5 | 0.01 € | 265 534 | 1 202 | 0 |

Budget appliqué au dernier réveil : mode large, 10 recherches et 5 lectures par analyste, réserve 5.

## Positions

Aucune position (100 % cash).

Valeur totale : **3000.0 $** · cash : 3000.0 $

## Stratégie active

# Stratégie de l'Arbitre (rédigée le 2026-12-10, premier réveil)

## Objectif
Faire fructifier un portefeuille de 3 000 $ (papier) en battant SPY sur l'horizon de plusieurs mois, avec une baisse maximale qui reste nettement sous le coupe-circuit de -15 %. Ma priorité : ne pas perdre gros au départ. Un portefeuille qui commence par -10 % doit ensuite faire +11 % pour revenir à zéro.

## Lecture du régime (décembre 2026)
La Fed relève ses taux (4,00-4,25 %) et en annonce d'autres. Le 10 ans est à 5 %, l'inflation reste collante (3,7 %) et la tech corrige fort (XLK -11 % sur 20 j, NVDA -27 %). Les actions, l'or et les petites capitalisations baissent ensemble. Dans ce régime :
- le cash rapporte vraiment (bons du Trésor à environ 4 %) : il n'est pas un coût d'attente ;
- les valeurs à forte duration (tech chère, valeurs de croissance sans bénéfices) sont pénalisées ;
- je privilégie les titres à faible bêta dont les bénéfices progressent pour une raison propre à l'entreprise : franchise pharma, opérateurs de marché, défensives de qualité.

## Construction du portefeuille
1. **Cœur indiciel (SPY/QQQ/VOO), jusqu'à 40 %, par tranches de 8 à 10 %.** Pas de première tranche tant que SPY n'a pas tenu son plus bas 20 j (686,75 $) plusieurs séances avec un VIX qui se détend, ou après une baisse supplémentaire nette (environ -12 à -15 % depuis le plus haut) qui offre un vrai rabais. Pas d'achat la veille d'un risque binaire connu (shutdown, FOMC).
2. **Satellites en actions, 3 à 8 % chacun, 6 à 10 lignes à terme.** Chaque ligne demande une thèse écrite, un catalyseur, une condition d'invalidation et un stop. J'entre par demi-position quand le marché est stressé, puis je complète si la thèse se confirme (résultats, cours qui tient).
3. **Poche de liquidités rémunérée (SGOV), jusqu'à 15 %.** Le reste du cash attend, réserve de 5 % minimum.
4. **Diversification** : pas plus de 2 lignes dans un même secteur tant que le portefeuille compte moins de 6 lignes, et pas plus de 25 % du portefeuille par secteur.

## Règles d'entrée
- La thèse doit tenir sans l'actualité du jour. Une bonne nouvelle ne suffit pas, il faut aussi des chiffres (BPA, flux de trésorerie, chiffres SEC vérifiés par `fiche`).
- Je ne rattrape pas un couteau qui tombe : un titre en forte baisse (comme NVDA ou les semi-conducteurs aujourd'hui) n'est acheté qu'après stabilisation (plus bas 20 j tenu) et si le risque principal (réglementaire, juridique, financement) est levé ou chiffré.
- Avant les résultats : pas de position pleine dans les 3 jours qui les précèdent.
- Bull apporte les idées, Bear fixe le niveau de prudence. Quand Bear signale un risque de marché de gravité 5, je réduis la taille totale déployée, sans pour autant tout bloquer.

## Règles de sortie
- Un stop pour chaque action, en général entre -8 et -12 %, placé sous un support (plus bas 20 j). Comme la plupart des lignes sont des fractions, je sais qu'il n'est vérifié qu'une fois par jour.
- Je vends si la condition d'invalidation écrite se réalise, même si le cours tient.
- Après +20 % sur une ligne, je relève le stop au moins au prix d'entrée et je prends une partie des gains si la ligne dépasse 10 % du portefeuille.
- Une ou deux mauvaises nouvelles qui ne touchent pas la thèse ne justifient pas une vente.

## Ce qui me fera changer d'avis
- Pause explicite de la Fed et 2 ans sous 4,5 % : je déploie plus vite le cœur indiciel et je réintroduis de la tech de qualité (AVGO, MSFT) si leur repli s'est stabilisé.
- Si le portefeuille sous-performe SPY de plus de 3 points sur un mois à cause d'un excès de cash dans un marché qui monte, je raccourcis les conditions d'entrée du cœur indiciel.
- Récession avérée (chômage en hausse rapide, crédit sous tension) : j'ajoute des obligations longues (TLT/IEF) et je réduis les cycliques.

## Discipline
Au plus 2 à 3 nouveaux ordres par réveil sauf en cas d'urgence, chaque ordre avec une thèse datée, et un bilan honnête des thèses à chaque résumé périodique.

## 🧭 Écarts et changements de stratégie (justifiés par l'Arbitre)

- 2026-12-10T20:13Z · **Changement de stratégie** : première stratégie rédigée : cœur indiciel construit par tranches sous conditions (SPY qui tient 686,75 $, VIX qui se détend), satellites à faible bêta avec stops de -8 à -12 % et poche SGOV jusqu'à 15 %, parce que la Fed durcit, que le 10 ans est à 5 % et que les actifs baissent tous ensemble.

## Derniers réveils

### 2026-12-10T20:13Z

**Marché** : la séance baisse partout (SPY -2,7 %, XLK -3,5 %, or -3,9 %) après la hausse de taux de la Fed du 9 déc. et un CPI collant (3,7 %). Le 10 ans est à 5,01 % et seul TLT monte.
**Bull a dit** : profiter du repli pour acheter AVGO, DIS, CBOE et REGN. **Bear a dit** : risque de marché de gravité 5 (Fed qui durcit, shutdown possible le 11 déc., thème IA fragilisé), éviter NVDA/MSFT/GLD, garder 85 à 100 % de cash.

**Décision** : 3 achats, soit 22 % du portefeuille, vérifiés par `fiche`. Je suis Bear sur la prudence globale et Bull sur deux idées peu corrélées au marché.
- REGN 0,1730 à 1 040,78 $ max (environ 180 $, 6 %) : bêta 0,06, BPA T3 dilué 18,45 $ contre 13,62 $ (SEC). **Stop 940 $.**
- CBOE 0,4766 à 377,70 $ max (environ 180 $, 6 %) : bêta 0,30, l'action profite de la volatilité que craint Bear. **Stop 344 $** (sous le plus bas 20 j). Ce sont des fractions : le stop n'est vérifié qu'une fois par réveil.
- SGOV 2,97 à 100,71 $ max (environ 299 $, 10 %) : bons du Trésor à environ 4 % plutôt que du cash qui ne rapporte rien.
- Idées écartées : AVGO, car les semi-conducteurs restent sous pression, les objectifs des analystes baissent et les garanties de valeur résiduelle (jusqu'à 50 Md$) ajoutent un risque ; je le mets en watchlist. DIS : je n'achète pas juste sous son plus haut 52 s, avant un événement (*Avengers*), avec un BPA sur 12 mois en recul de 17,8 %. Pas de SPY avant que le risque de shutdown soit levé.
Aucun stop ni take profit déclenché (aucune position avant ce réveil).

**Thèses ouvertes** (si exécutées) :
- REGN : franchise pharma peu sensible aux taux, BPA porté par 100 % de sa part des profits Dupixent et la croissance d'Eylea HD ; invalidée par une décision PTAB défavorable ou une clôture sous 940 $.
- CBOE : monopole des options SPX/VIX qui profite d'une volatilité durable ; invalidée par un VIX qui reste sous 13 ou un frein réglementaire sur les 0DTE.
- SGOV : cash rémunéré en attendant de meilleures entrées.

**Changement de stratégie** : première stratégie rédigée : cœur indiciel construit par tranches sous conditions (SPY qui tient 686,75 $, VIX qui se détend), satellites à faible bêta avec stops de -8 à -12 % et poche SGOV jusqu'à 15 %, parce que la Fed durcit, que le 10 ans est à 5 % et que les actifs baissent tous ensemble.

**À surveiller au prochain réveil** : exécution des 3 ordres ; shutdown (11 déc. minuit) ; SPY face à 686,75 $ ; VIX ; décision PTAB sur REGN ; stabilisation d'AVGO ; DIS après le 18 déc.

**Suggestions pour Ilyes** : le plafond de 15 % sur les ETF monétaires (SGOV/BIL) pousse à garder beaucoup de cash non rémunéré. Les traiter comme des ETF larges (40 %) serait cohérent avec leur risque quasi nul.

## Derniers ordres (contrôle des montants)

| Réveil | Sens | Qté | Titre | Prix limite | Montant | Statut | Motif |
|---|---|---:|---|---:|---:|---|---|
| 2026-12-10T20:13Z | buy | 2.97 | SGOV | 100.71 | 299.11 | envoyé | OK |
| 2026-12-10T20:13Z | buy | 0.4766 | CBOE | 377.70 | 180.01 | envoyé | OK |
| 2026-12-10T20:13Z | buy | 0.173 | REGN | 1040.78 | 180.05 | envoyé | OK |

## Mémoire périodique

_Aucun résumé périodique pour l'instant (le premier arrive après une semaine complète)._
