# Carnet de bord

_Mis à jour le 2026-12-18 21:13 (heure de Paris). Argent fictif : compte Alpaca papier._

## 🚨 Alarme intégrité

- 2026-12-14T20:13Z : les fichiers de règles ont changé sans mise à jour de RISK_FILES_SHA256 (attendu 43f227f858ee…, trouvé 267d0d929da9…). Ordres bloqués.

## Performance depuis le début

Période 2026-12-10 → 2026-12-18 · 7 réveils · rendement +0.08 % vs SPY +3.09 % (écart -3.02 pts) · baisse max 0.14 % · ordres exécutés 9, bloqués 1, proposés 11 · glissement moyen -31.4 pb · coût IA simulé 11.28 $ (rendement net de l'IA -0.30 %)

## 💶 Coût IA simulé (comme si les tokens étaient payés)

Ce mois-ci : **3.50 €** dépensés · objectif 15 €, plafond 20 € · moyenne 0.50 € par réveil · projection fin de mois **8.00 €**

Bull et Bear sur Gemini (facture Google réelle, **hors budget** ci-dessus, plafonnée par le solde prépayé) : **6.23 €** ce mois-ci.

| Agent | Modèle | Coût du mois | Tokens lus | Tokens écrits | Recherches |
|---|---|---:|---:|---:|---:|
| arbitre | claude-opus-5-5 | 3.45 € | 2 259 253 | 79 815 | 0 |
| bull-analyst (Gemini hors budget) | gemini-4-neon | 3.12 € | 1 442 178 | 139 413 | 36 |
| bear-analyst (Gemini hors budget) | gemini-4-neon | 3.10 € | 1 350 849 | 150 277 | 44 |
| orchestrateur | claude-haiku-5-5 | 0.05 € | 2 149 508 | 9 060 | 0 |

Budget appliqué au dernier réveil : mode large, 10 recherches et 5 lectures par analyste, réserve 5.

## Positions

| Titre | Quantité | Prix moyen | Cours | Poids | +/- latente |
|---|---:|---:|---:|---:|---:|
| AVGO | 0.2869 | 346.83 | 390.67 | 3.73 % | +12.64 % |
| CBOE | 0.4766 | 376.30 | 366.76 | 5.82 % | -2.53 % |
| HWM | 0.3794 | 236.09 | 239.47 | 3.03 % | +1.43 % |
| REGN | 0.173 | 1039.06 | 1031.77 | 5.95 % | -0.70 % |
| SGOV | 17.76 | 100.56 | 100.28 | 59.32 % | -0.28 % |
| SPY | 0.4165 | 718.26 | 726.84 | 10.08 % | +1.20 % |
| TKO | 0.4027 | 222.55 | 212.05 | 2.84 % | -4.72 % |

Valeur totale : **3002.37 $** · cash : 276.99 $

## Stratégie active

# Stratégie de l'Arbitre (rédigée le 2026-12-10, révisée le 2026-12-17)

## Objectif
Battre SPY sur plusieurs mois avec un portefeuille papier de 3 000 $. Le coupe-circuit est à -20 %, mais je me fixe une baisse maximale d'environ -10 %.

## Lecture du régime (mi-décembre 2026)
La Fed a relevé ses taux le 9/12 et pourrait recommencer en janvier (PPI cœur +0,4 % m/m, inflation 3,7 %). La BCE a monté les siens le 17/12, les pétroliers attaqués près d'Ormuz tirent le Brent vers 88-89 $ et le 10 ans reste proche de 4,9 %. Le VIX est repassé sous 24. Donc :
- SGOV rapporte environ 4 % ; le cash qui dort ne rapporte rien ;
- je privilégie les bénéfices qui progressent pour une raison propre (pharma, opérateurs de marché, aéronautique, défensives de qualité) ; la tech reste possible si ses résultats prouvent la croissance.

## Construction du portefeuille
1. **SGOV = parking et poudre sèche**, environ 60 % au plus (plafond 75 %). Depuis le 17/12, les achats de SGOV et d'ETF larges sont hors du cumul de 25 % et sans accord. En cash : la réserve de 5 % et un peu de marge ; je vends du SGOV pour financer les achats. Si les achats d'actions et d'autres ETF dépassent 25 % sur un réveil, j'assume l'accord d'Ilyes sans découper un ordre.
2. **Cœur indiciel = ETF larges seulement (SPY, VOO ; VT pour l'international)**. QQQ en sort : 100 valeurs dominées par une dizaine de géants de la tech, il devient un satellite tech, soumis à la règle « tech avant une pause de la Fed ».
   - Tranche 1 de 10 % le 17/12 (condition remplie : 3 clôtures au-dessus de 686,75 $ après le PPI, VIX sous 24).
   - Tranches suivantes de 10 %, au plus une par semaine, financées par SGOV, après chaque risque binaire passé (PCE du 23/12, CPI et FOMC de janvier) si SPY est au-dessus de 700 $ et le VIX sous 24. Cible : 30 % avant une pause de la Fed, 50 % ensuite, 75 % seulement après une pause avec un VIX sous 20.
   - Pause des tranches si SPY clôture sous 686,75 $ ou si le VIX dépasse 26 ; une baisse de -12 à -15 % depuis le plus haut redevient un point d'achat.
   - Pas d'achat la veille d'un FOMC, d'un CPI ou d'un PCE.
3. **Satellites en actions, 3 à 8 % chacun, 6 à 10 lignes à terme**, chacun avec thèse, catalyseur, invalidation et stop. Demi-position en marché stressé, complétée quand des faits (résultats, prévisions) confirment la thèse, pas le seul cours.
4. **Diversification** : 25 % au plus par secteur. Les titres qui dépendent des mêmes clients comptent comme une seule exposition : c'est le cas d'AVGO, NVDA, MU, SMH et QQQ (dépenses IA des hyperscalers, OpenAI).

## Règles d'entrée
- La thèse doit tenir sans l'actualité du jour, sur des chiffres (BPA, flux de trésorerie, comptes SEC vérifiés par `fiche`).
- Pas de couteau qui tombe : stabilisation (plus bas 20 j tenu) et risque principal levé ou chiffré. Après un saut de plus de 8 % (résultats ou nouvelle), j'attends quelques séances.
- **Tech avant une pause de la Fed** : demi-position d'environ 3 %, résultats publiés qui confirment la croissance, risque principal chiffré, stop de -10 à -12 %. Jamais sur une seule note d'analyste.
- Pas de position pleine dans les 3 jours avant des résultats.
- Bull apporte les idées, Bear fixe le niveau de prudence : un risque de gravité 4 ou 5 réduit la taille sans tout bloquer.

## Règles de sortie
- Un stop par action, en général de -8 à -12 %, sous un support. Sur une fraction, il n'est vérifié qu'une fois par jour. Pas de stop sur le cœur indiciel : je suspends les tranches et ne vends SPY qu'en cas de récession avérée.
- Je vends si l'invalidation écrite se réalise, même si le cours tient.
- Après +10 %, je remonte le stop vers le prix d'entrée ; après +20 %, je l'y place au moins et j'allège au-delà de 10 % du portefeuille.
- Une ou deux mauvaises nouvelles qui ne touchent pas la thèse ne justifient pas une vente.

## Ce qui me fera changer d'avis
- Pause de la Fed et 2 ans sous 4,5 % : je déploie plus vite le cœur et je complète la tech de qualité.
- Retard de plus de 3 points sur SPY en un mois à cause des liquidités : je passe à des tranches de 15-20 %.
- Récession avérée (chômage en hausse rapide, crédit tendu) : j'ajoute TLT/IEF et je réduis les cycliques.

## Discipline
Au plus 2 à 3 nouveaux ordres par réveil sauf urgence, chacun avec une thèse datée et un bilan honnête à chaque résumé. Je ne découpe jamais un ordre pour éviter l'accord d'Ilyes.

## 🧭 Écarts et changements de stratégie (justifiés par l'Arbitre)

- 2026-12-18T20:13Z · **Écart à la stratégie** : la règle « attendre quelques séances après un saut de plus de 8 % » n'est pas appliquée à VLO (+8,7 % en 3 séances), parce que sa fonction de couverture compte avant le PCE ; une clôture sous 313 $ d'ici deux semaines montrerait que c'était une erreur.
- 2026-12-17T20:13Z · **Changement de stratégie** : QQQ sort du cœur indiciel, désormais réservé aux ETF larges (SPY/VOO), et devient un satellite tech ; les tranches de SPY (10 %, une par semaine au plus, financées par SGOV après chaque risque binaire passé, cible de 30 % avant une pause de la Fed) se font sans accord, parce que les règles ont changé les 16 et 17/12 et que la condition d'entrée est remplie.
- 2026-12-15T20:13Z · **Changement de stratégie** : SGOV se remplit désormais par tranches allant jusqu'à 25 % sans accord, pour atteindre environ 55-60 % en deux réveils, et j'assume l'accord exigé quand les achats cumulés d'un réveil dépassent 25 %, parce qu'Ilyes a assoupli la règle le 15/12 et que 75 % de cash ne rapporte rien.
- 2026-12-11T20:13Z · **Changement de stratégie** : SGOV devient le parking par défaut (jusqu'à environ 60 %), le cœur indiciel peut monter à 50 % avec une condition d'entrée précisée (3 clôtures au-dessus de 686,75 $ après le vote anti-shutdown et le PPI, VIX sous 24), et je garde -10 % comme baisse maximale, parce qu'Ilyes a relevé les plafonds alors que le régime de taux n'a pas changé.
- 2026-12-11T20:13Z · **Changement de stratégie** : la tech peut entrer avant une pause de la Fed en demi-position avec un stop de -10 à -12 %, si les résultats publiés prouvent la croissance et que le risque principal est chiffré, parce que le T4 d'AVGO a levé le doute qui me l'avait fait écarter le 10 décembre.
- 2026-12-10T20:13Z · **Changement de stratégie** : première stratégie rédigée : cœur indiciel construit par tranches sous conditions (SPY qui tient 686,75 $, VIX qui se détend), satellites à faible bêta avec stops de -8 à -12 % et poche SGOV jusqu'à 15 %, parce que la Fed durcit, que le 10 ans est à 5 % et que les actifs baissent tous ensemble.

## Derniers réveils

### 2026-12-18T20:13Z

**Marché** : la hausse continue (SPY +1,1 % à 726,83 $, VIX 20,4) un jour de triple échéance, mais le 10 ans frôle 5 %, le Brent approche 90 $ (attaques près d'Ormuz) et MU chute de 6,8 % malgré un trimestre record.

**Bull a dit** : acheter VLO (5/5), porter SPY à 20-25 % tout de suite, acheter MU et CPAY. **Bear a dit** : éviter NVDA (gravité 5 : Sénat, DOJ), pas de tranche SPY avant le PCE du 23/12 (gravité 4), stop AVGO vers 360-365 $, éviter MU (même exposition IA qu'AVGO).

**Décision** : 1 achat.
- VLO 0,2525 à 356,50 $ max (90 $, 3 %), **stop 313 $**, payé avec le cash (il en restera environ 6 %). La fiche SEC confirme les chiffres (résultat opérationnel T3 9,07 Md$ contre 1,51 Md$, trésorerie supérieure à la dette). Le titre ajoute l'énergie, absente du portefeuille, et couvre en partie le risque d'Ormuz. Demi-position, car les bénéfices sont au sommet du cycle (BPA T4 attendu 18,42 $ contre 23,89 $).
- **Stop AVGO relevé de 349 à 358 $** (Bear), sans renforcer.
- Écartés : SPY (la tranche 2 attend le PCE, comme prévu) ; MU (Bear : second pari IA, bêta 2,35 ; à revoir au-dessus de 760 $) ; NVDA (Bear) ; CPAY, mis en watchlist (+8,4 % en 5 j au plus haut 52 s, dette LT passée de 8,1 à 11,2 Md$ en un an, catalyseur = une note d'analyste ; entrée possible vers 450 $).
- Stops REGN 940 $, CBOE 344 $, HWM 218 $, TKO 200 $ maintenus. Aucun stop ni take profit déclenché.

**Thèses ouvertes** :
- REGN : pharma peu sensible aux taux (Dupixent, Eylea HD) ; invalidée par un PTAB défavorable sur le brevet '036 ou sous 940 $.
- CBOE : monopole des options SPX/VIX ; invalidée par un VIX durablement sous 13-15, un frein sur les 0DTE ou sous 344 $.
- AVGO : croissance IA prouvée (objectif FY27 de 125 Md$) ; invalidée sous 358 $ ou si l'objectif baisse.
- HWM : pièces de moteurs d'avion, BPA +49 % ; invalidé sous 218 $ ou par une baisse des cadences.
- TKO : droits UFC/WWE, résultat opérationnel en accélération ; invalidé sous 200 $ ou par une acquisition dilutive.
- SPY : tranche 1 du cœur ; tranches suspendues sous 686,75 $ ou VIX au-dessus de 26.
- SGOV : cash rémunéré (environ 4 %), poudre sèche.
- VLO (si exécuté) : marges de raffinage élevées, PER 6,8, couverture d'Ormuz ; invalidé sous 313 $, par une désescalade qui écrase les marges ou un T4 nettement sous 18 $.

**Écart à la stratégie** : la règle « attendre quelques séances après un saut de plus de 8 % » n'est pas appliquée à VLO (+8,7 % en 3 séances), parce que sa fonction de couverture compte avant le PCE ; une clôture sous 313 $ d'ici deux semaines montrerait que c'était une erreur.

**À surveiller au prochain réveil** : exécution de VLO ; le retard sur SPY (-3,02 pts) déclenche la règle écrite : tranche 2 de 15 % après le PCE du 23/12 si SPY reste au-dessus de 700 $ et le VIX sous 24 ; aucun achat le 22/12 ; 10 ans face à 5 % ; Ormuz ; MU au-dessus de 760 $ ; CPAY sur repli ; AVGO face à 358 $.

### 2026-12-17T20:13Z

**Marché** : fort rebond (SPY +3,2 % à 718,22 $, XLK +5,6 %, NVDA +12,3 %) après l'audition de Lutnick sans « preuve accablante » ; VIX vers 21, mais BCE en hausse de taux, pétroliers attaqués près d'Ormuz, 10 ans proche de 4,9 %.
**Bull a dit** : ouvrir 10-15 % de SPY (conditions remplies), acheter NVDA (PER 12,65, CA T3 +103 %), doubler AVGO et HWM. **Bear a dit** : risque de gravité 4, ne pas courir après +3,2 % avant le PCE du 23/12 ; éviter MU et JBL ; ne pas renforcer AVGO et monter son stop vers 347-350 $.

**Décision** : 1 achat.
- SPY 0,4165 à 720,37 $ max (300 $, 10 %), payé avec le cash (il en restera environ 9 %). La condition écrite le 11/12 est remplie (clôtures à 693,51, 696,11 et environ 718 $, VIX sous 24), et 79 % de liquidités nous coûtent -1,76 pt face à SPY. Je prends 10 % et non 15 % à cause du risque signalé par Bear. L'ordre est sans accord et hors cumul (nouvelle règle).
- **Stops** : AVGO relevé de 332 à **349 $**, au-dessus du prix d'entrée (Bear) ; HWM resserré de 208 à **218 $** (-9,7 %). REGN 940 $, CBOE 344 $ et TKO 200 $ maintenus. Aucun stop ni take profit déclenché.
- Écartés : NVDA. La fiche confirme les comptes (BPA T3 2,70 $ contre 1,30 $), mais le titre a pris +12 % sur une audition, l'enquête Megaspeed n'est pas close, il partage le risque IA d'AVGO et MU publie ce soir. Pas de renfort d'AVGO (demi-position tech tant que la Fed n'a pas fait de pause), ni de HWM (2 jours de détention, rien de neuf sur les chiffres). MU et JBL écartés (Bear).

**Thèses ouvertes** :
- REGN : pharma peu sensible aux taux (Dupixent, Eylea HD) ; invalidée par un PTAB défavorable sur le brevet '036 ou une clôture sous 940 $.
- CBOE : monopole des options SPX/VIX ; invalidée par un VIX durablement sous 13-15, un frein sur les 0DTE ou une clôture sous 344 $.
- AVGO : croissance IA prouvée (objectif FY27 de 125 Md$), garanties chiffrées (1,5 Md$ d'exposition) ; invalidée sous 349 $ ou si l'objectif baisse.
- HWM : pièces de moteurs d'avion qui s'usent, BPA +49 % ; invalidé sous 218 $ ou par une baisse des cadences.
- TKO : droits UFC/WWE, résultat opérationnel en accélération ; invalidé sous 200 $ ou par une acquisition dilutive.
- SGOV : cash rémunéré (environ 4 %), poudre sèche.
- SPY (si exécuté) : tranche 1 sur 3 du cœur avant une pause de la Fed ; tranches suspendues si clôture sous 686,75 $ ou VIX au-dessus de 26.

**Changement de stratégie** : QQQ sort du cœur indiciel, désormais réservé aux ETF larges (SPY/VOO), et devient un satellite tech ; les tranches de SPY (10 %, une par semaine au plus, financées par SGOV après chaque risque binaire passé, cible de 30 % avant une pause de la Fed) se font sans accord, parce que les règles ont changé les 16 et 17/12 et que la condition d'entrée est remplie.

**À surveiller au prochain réveil** : exécution de SPY ; résultats de MU ce soir (effet sur AVGO) ; NVDA au-dessus de 130 $ quelques séances sans relance de l'enquête (demi-position possible) ; PCE cœur le 23/12 avant la tranche 2 ; Ormuz, Brent et 10 ans.

### 2026-12-16T20:14Z

**Marché** : rebond mené par les semi-conducteurs (SPY +1,3 % à 697,54 $, XLK +3,2 %, SMH +5,7 %) alors que le reste du marché est plat ; le VIX reste à 25,4, le PMI manufacturier passe sous 50 (49,2) et le 10 ans est à 4,86 %.
**Bull a dit** : renforcer AVGO jusqu'à une ligne pleine, acheter MU (résultats demain), JBL (+19,5 % après ses résultats) et TKO. **Bear a dit** : ORCL à éviter (13,3 Md$ de prépaiements à rembourser), risque de marché de gravité 4 (PMI, PCE du 23/12), ne pas renforcer AVGO et remonter son stop, placer le cash en SGOV.

**Décision** : 2 achats, 27,85 % au total. Comme le cumul dépasse 25 %, **l'accord d'Ilyes est requis**, et je ne réduis pas les tailles pour l'éviter.
- SGOV 7,39 à 100,78 $ max (744,76 $, 24,85 %) : deuxième tranche, la poche monte à environ 60 %. Il restera environ 19 % de cash (réserve et poudre sèche).
- TKO 0,4027 à 223,50 $ max (90 $, 3 %), **stop 200 $**. Fiche vérifiée : résultat opérationnel de 1,15 Md$ sur T1-T3 2026, contre 0,835 Md$ sur toute l'année 2025, et bêta de 0,6. Je prends une demi-taille parce que le titre est au plus haut 52 s.
- **Stop AVGO relevé de 318 à 332 $** (Bear), sans renforcer : en tech, je reste en demi-position tant que la Fed n'a pas fait de pause.
- Écartés : MU (bêta 2,4, +8 % aujourd'hui, résultats demain : risque binaire, et second pari sur les semi-conducteurs de l'IA) ; JBL (+19,5 % sur ses résultats : j'attends quelques séances, comme le prévoit la stratégie, et sa marge opérationnelle est de 4,7 %) ; ORCL (Bear a raison). SPY : 2 clôtures sur 3 au-dessus de 686,75 $, mais le VIX est au-dessus de 24 et le PCE tombe le 23/12.
- Stops REGN 940 $, CBOE 344 $ et HWM 208 $ maintenus. Aucun stop ni take profit déclenché.

**Thèses ouvertes** :
- REGN : pharma peu sensible aux taux (Dupixent, Eylea HD, Ordspono en phase 2) ; invalidée par un PTAB défavorable sur le brevet '036 ou une clôture sous 940 $.
- CBOE : monopole des options SPX/VIX, profite de la volatilité ; invalidée par un VIX durablement sous 13-15, un frein sur les 0DTE ou une clôture sous 344 $.
- AVGO : croissance IA prouvée (objectif FY27 de 125 Md$) ; invalidée sous 332 $, par un objectif revu en baisse ou par des garanties appelées.
- HWM : pièces de moteurs d'avion qui s'usent, BPA +50 % ; invalidé sous 208 $ ou par une baisse des cadences.
- SGOV : cash rémunéré (environ 4 %), parking par défaut.
- TKO (si exécuté) : droits sportifs UFC/WWE dont le résultat opérationnel accélère, faible bêta ; invalidé sous 200 $, par une acquisition dilutive ou par un T4 très inférieur à 1,16 $ de BPA.

**À surveiller au prochain réveil** : accord et exécution de SGOV et TKO ; résultats de MU le 17/12 au soir (entrée possible après stabilisation) ; JBL qui doit tenir au-dessus de 270 $ après son saut ; 3e clôture de SPY au-dessus de 686,75 $ et VIX sous 24 ; PCE cœur le 23/12 ; CBOE face à 344 $ ; AVGO face à 332 $.

**Suggestions pour Ilyes** : exclure les achats d'ETF monétaires du cumul de 25 % par réveil. Aujourd'hui encore, un placement de trésorerie sans risque fait passer une demi-position de 3 % sous accord.

### 2026-12-15T20:13Z

**Marché** : le repli continue (SPY -0,6 % à 693,51 $, -4,3 % sur 5 j ; finance et énergie chutent) ; le shutdown est écarté jusqu'au 19/03/2027, mais le PPI cœur est ressorti à +0,4 % m/m (VIX 24,61).
**Bull a dit** : porter AVGO à une ligne pleine, acheter ORCL (+10 % après son T2) et HWM. **Bear a dit** : risque de marché de gravité 4 (PPI cœur, hausse de taux possible en janvier), ne pas renforcer AVGO et relever son stop, placer le cash en SGOV.

**Décision** : 2 achats, 27,9 % du portefeuille au total. Comme ce cumul dépasse 25 %, **l'accord d'Ilyes est requis** ; je ne réduis pas la taille pour l'éviter.
- SGOV 7,40 à 100,77 $ max (745,70 $, 24,9 %), permis sans accord par la nouvelle règle. Il remplace l'achat accordé le 11/12, jamais passé.
- HWM 0,3794 à 237,20 $ max (89,99 $, 3 %), **stop 208 $**. Fiche vérifiée : BPA T3 1,42 $ contre 0,95 $, marge opérationnelle 27,9 %. Je prends une demi-position, parce que le PER est de 46,6.
- **Stop AVGO relevé de 310 à 318 $** (idée de Bear). Je ne renforce pas : en tech, je reste en demi-position tant que la Fed n'a pas fait de pause.
- Écartés : ORCL (bêta 1,87, dette/fonds propres 2,01, flux de trésorerie négatifs, +10 % en un jour, second pari sur OpenAI après AVGO), que je mets en watchlist. SPY : le VIX est au-dessus de 24 et le décompte des 3 clôtures après le PPI commence ce soir.
- Stops REGN 940 $ et CBOE 344 $ maintenus. Aucun stop ni take profit déclenché.

**Thèses ouvertes** :
- REGN : pharma peu sensible aux taux (Dupixent, Eylea HD) ; invalidée par un PTAB défavorable sur le brevet '036 ou une clôture sous 940 $.
- CBOE : monopole des options SPX/VIX, profite de la volatilité ; invalidée par un VIX durablement sous 13-15 ou un frein sur les 0DTE.
- SGOV : cash rémunéré (environ 4 %), parking par défaut.
- AVGO : croissance IA prouvée (objectif FY27 de 125 Md$) ; invalidée sous 318 $ ou par un objectif revu en baisse.
- HWM (si exécuté) : pièces de moteurs d'avion qui s'usent, BPA +50 % ; invalidé sous 208 $ ou par une baisse des cadences.

**Changement de stratégie** : SGOV se remplit désormais par tranches allant jusqu'à 25 % sans accord, pour atteindre environ 55-60 % en deux réveils, et j'assume l'accord exigé quand les achats cumulés d'un réveil dépassent 25 %, parce qu'Ilyes a assoupli la règle le 15/12 et que 75 % de cash ne rapporte rien.

**À surveiller au prochain réveil** : exécution de SGOV et accord pour HWM ; deuxième tranche de SGOV ; ventes au détail le 16/12, PCE cœur le 23/12 ; SPY au-dessus de 686,75 $ et VIX sous 24 ; ORCL au-dessus de 100 $ ; AVGO face à 318 $.

**Suggestions pour Ilyes** : exclure les ETF monétaires du cumul de 25 % par réveil, pour qu'un placement de trésorerie sans risque ne fasse pas attendre un achat d'action.

### 2026-12-14T20:13Z

**Décision** : alarme intégrité, aucun agent lancé et aucun ordre passé. les fichiers de règles ont changé sans mise à jour de RISK_FILES_SHA256 (attendu 43f227f858ee…, trouvé 267d0d929da9…). Ordres bloqués.

### 2026-12-11T20:13Z

**Marché** : petit rebond (SPY +0,3 % à 705,84 $, au-dessus de son plus bas 20 j de 686,75 $) mené par les semi-conducteurs ; l'énergie chute (XLE -4,7 %), le VIX reste à 26 et le 2 ans à 4,78 %.
**Bull a dit** : acheter AVGO (5/5, T4 record), META, FTNT et une tranche de SPY, car le shutdown s'éloigne. **Bear a dit** : risque de marché de gravité 4 (Goolsbee juge que l'inflation s'aggrave, PPI le 15 déc.), AVGO serait un piège après +7,7 %, REGN et CBOE restent sains.

**Décision** : 2 achats, 18,3 % du portefeuille au total.
- SGOV 4,45 à 100,75 $ max (448 $, 15 %, **accord d'Ilyes requis**) : le cash qui dort (78 %) passe en bons du Trésor, puisque le plafond monétaire est maintenant à 75 %.
- AVGO 0,2869 à 348,60 $ max (100 $, 3,3 %), **stop 310 $** (-10,8 %, fraction vérifiée une fois par réveil). Les comptes SEC et la prévision du T1 (38,7 Md$) confirment la croissance, le plus bas 20 j a tenu et le risque des garanties est chiffré. Je prends une demi-taille parce que Bear a raison sur le risque de courir après le cours.
- Écartés : META (résultat opérationnel du T3 à 12,99 contre 20,54 Md$ un an plus tôt, dette long terme passée de 28,8 à 80,9 Md$, hausse portée par une note d'analyste) ; FTNT (+35 % en 20 j sur un thème, PER 57, analystes surtout à « conserver ») ; SPY (vote anti-shutdown ce soir, PPI lundi, VIX 26).
- Stops REGN 940 $ et CBOE 344 $ maintenus. Aucun stop ni take profit déclenché.
- **Anomalie** : chez Alpaca, une vente au marché de 2 SGOV est ouverte. Je ne l'ai pas demandée.

**Thèses ouvertes** :
- REGN : pharma peu sensible aux taux (Dupixent, Eylea HD), avis favorable du CHMP pour Pasatru ; invalidée par une décision PTAB défavorable ou une clôture sous 940 $.
- CBOE : monopole des options SPX/VIX, profite d'une volatilité durable ; invalidée par un VIX durablement sous 13-15 ou un frein sur les 0DTE.
- SGOV : cash rémunéré (environ 4 %), parking par défaut.
- AVGO (si exécuté) : la croissance de l'IA (objectif FY27 de 125 Md$) est prouvée par les résultats ; invalidée sous 310 $, par un objectif revu en baisse ou par des garanties appelées.

**Changement de stratégie** : SGOV devient le parking par défaut (jusqu'à environ 60 %), le cœur indiciel peut monter à 50 % avec une condition d'entrée précisée (3 clôtures au-dessus de 686,75 $ après le vote anti-shutdown et le PPI, VIX sous 24), et je garde -10 % comme baisse maximale, parce qu'Ilyes a relevé les plafonds alors que le régime de taux n'a pas changé.
**Changement de stratégie** : la tech peut entrer avant une pause de la Fed en demi-position avec un stop de -10 à -12 %, si les résultats publiés prouvent la croissance et que le risque principal est chiffré, parce que le T4 d'AVGO a levé le doute qui me l'avait fait écarter le 10 décembre.

**À surveiller au prochain réveil** : accord sur SGOV ; sort de la vente de 2 SGOV ; vote anti-shutdown ; PPI du 15 déc. ; VIX ; AVGO face à 310 $ et 369 $ ; décision PTAB sur REGN.

**Suggestions pour Ilyes** : vérifier l'origine de la vente de 2 SGOV et l'annuler si elle n'est pas voulue. Dispenser d'accord les achats de SGOV au-delà de 10 %, vu son risque quasi nul.

## Derniers ordres (contrôle des montants)

| Réveil | Sens | Qté | Titre | Prix limite | Montant | Statut | Motif |
|---|---|---:|---|---:|---:|---|---|
| 2026-12-18T20:13Z | buy | 0.2525 | VLO | 356.50 | 90.02 | envoyé | OK |
| 2026-12-17T20:13Z | buy | 0.4165 | SPY | 720.37 | 300.03 | exécuté | OK |
| 2026-12-16T20:14Z | buy | 0.4027 | TKO | 223.50 | 90.00 | exécuté | Approuvé par Ilyes |
| 2026-12-16T20:14Z | buy | 7.39 | SGOV | 100.78 | 744.76 | exécuté | OK |
| 2026-12-15T20:13Z | buy | 0.3794 | HWM | 237.20 | 89.99 | exécuté | Approuvé par Ilyes |
| 2026-12-15T20:13Z | buy | 7.4 | SGOV | 100.77 | 745.70 | exécuté | OK |
| 2026-12-11T20:13Z | buy | 0.2869 | AVGO | 348.60 | 100.01 | exécuté | OK |
| 2026-12-11T20:13Z | buy | 4.45 | SGOV | 100.75 | 448.34 | bloqué par le script | Approuvé par Ilyes |
| 2026-12-10T20:13Z | buy | 2.97 | SGOV | 100.71 | 299.11 | exécuté | OK |
| 2026-12-10T20:13Z | buy | 0.4766 | CBOE | 377.70 | 180.01 | exécuté | OK |
| 2026-12-10T20:13Z | buy | 0.173 | REGN | 1040.78 | 180.05 | exécuté | OK |

## Mémoire périodique

### MÉMOIRE RÉCENTE (HEBDOMADAIRE)

**Semaine 2026-W50** — chiffres verrouillés : Période 2026-12-07 → 2026-12-13 · 2 réveils · rendement -0.05 % vs SPY +0.12 % (écart -0.17 pts) · baisse max 0.05 % · ordres exécutés 4, bloqués 1, proposés 5 · glissement moyen -31.1 pb · coût IA simulé 4.03 $ (rendement net de l'IA -0.18 %)

**Régime de marché** : première semaine du test, marquée par une hausse de taux de la Fed le 9 décembre, un CPI collant à 3,7 %, un 10 ans proche de 5 % et un VIX autour de 26. Le 10 décembre, tout a baissé ensemble (SPY -2,7 %, or -3,9 %) ; le 11, un petit rebond a été mené par les semi-conducteurs. Le risque de shutdown planait jusqu'au vote du 11-12 décembre.
**Bilan des thèses** : aucune position fermée. Quatre lignes ouvertes : REGN et CBOE (6 % chacune, faible bêta, stops 940 $ et 344 $), SGOV (10 %) et AVGO en demi-position (3,3 %, stop 310 $) après un T4 record. À la fin de la semaine, aucune thèse n'est invalidée : REGN et CBOE évoluent peu, AVGO a rebondi après l'achat. La deuxième tranche de SGOV (15 %, accordée par Ilyes) n'a pas été exécutée, si bien que le portefeuille termine la semaine avec environ 75 % de cash non rémunéré.
**Calibration Bull vs Bear** : Bear a eu raison sur le niveau de prudence. Le régime de taux ne s'est pas détendu et le marché a continué de reculer la semaine suivante, ce qui a donné raison au refus d'acheter SPY. Bull a eu raison sur AVGO : Bear y voyait un piège après +7,7 %, et le titre a pourtant continué de monter grâce à des résultats prouvés. Les idées de Bull portées par le seul élan (FTNT, META sur une note d'analyste) ont été écartées à juste titre, faute de chiffres.
**Leçons comportementales** : la prudence a protégé le capital, mais au prix d'un cash qui dort. La légère sous-performance face à SPY sur la semaine vient en partie de ce cash pendant le rebond. Le risque principal n'est pas une perte mais l'inertie. Il faut aussi surveiller la tentation de renforcer une ligne tech juste parce qu'elle monte.

Leçons : Placer le cash dormant en SGOV dès le premier réveil, sans attendre une procédure d'accord, car un ordre monétaire bloqué coûte du rendement sans rien protéger ; la demi-position sur une tech dont les résultats sont prouvés (AVGO) est un bon compromis entre l'idée de Bull et la prudence de Bear ; écarter les titres achetés sur une note d'analyste ou un thème à la mode, sans chiffres SEC ; vérifier à chaque réveil le sort des ordres (exécution, rejet, ordre fantôme comme la vente de 2 SGOV) avant d'en proposer de nouveaux
