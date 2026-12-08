# Carnet de bord

_Mis à jour le 2026-12-08 21:13 (heure de Paris). Argent fictif : compte Alpaca papier._

## Performance depuis le début

Période 2026-12-06 → 2026-12-08 · 3 réveils · rendement +0.23 % vs SPY -0.44 % (écart +0.67 pts) · baisse max 0.02 % · ordres exécutés 3, bloqués 0, proposés 3 · glissement moyen -38.3 pb · coût IA simulé 2.07 $ (rendement net de l'IA +0.16 %)

## 💶 Coût IA simulé (comme si les tokens étaient payés)

Ce mois-ci : **1.78 €** dépensés · objectif 15 €, plafond 20 € · moyenne 0.59 € par réveil · projection fin de mois **11.89 €**

| Agent | Modèle | Coût du mois | Tokens lus | Tokens écrits | Recherches |
|---|---|---:|---:|---:|---:|
| arbitre | claude-opus-5-5 | 0.64 € | 261 758 | 11 856 | 0 |
| bull-analyst | claude-sonnet-5-5 | 0.59 € | 884 969 | 13 641 | 10 |
| bear-analyst | claude-sonnet-5-5 | 0.52 € | 559 064 | 12 614 | 12 |
| orchestrateur | claude-haiku-5-5 | 0.04 € | 1 116 846 | 22 167 | 0 |

Budget appliqué au dernier réveil : mode large, 10 recherches et 5 lectures par analyste, réserve 5.

## Positions

| Titre | Quantité | Prix moyen | Cours | Poids | +/- latente |
|---|---:|---:|---:|---:|---:|
| LLY | 0.0634 | 1420.65 | 1427.06 | 3.01 % | +0.45 % |
| MSFT | 0.2653 | 452.39 | 476.86 | 4.21 % | +5.41 % |
| SPY | 0.2 | 724.85 | 725.02 | 4.82 % | +0.02 % |

Valeur totale : **3006.93 $** · cash : 2644.94 $

## Stratégie active

# Stratégie de l'Arbitre (v1, 2026-12-06)

## Objectif
Battre SPY, ou au minimum le suivre, sur l'année avec une baisse maximale contenue (moins de 10 %), tout en gardant le coût IA bas. Le portefeuille est petit (3000 $). Chaque ordre doit donc avoir une thèse écrite et un critère d'invalidation.

## Allocation cible
- **Socle indiciel (30 à 50 %)** : SPY, et QQQ en appoint. Il est construit par tranches d'environ 5 % (seuil d'accord d'Ilyes), de préférence après les événements macro majeurs (Fed, CPI) ou lors des replis de 3 % ou plus. C'est ma position par défaut quand je n'ai pas de meilleure idée.
- **Actions individuelles (30 à 50 %, 6 à 10 lignes)** : de 3 à 5 % chacune à l'entrée, 8 % au maximum après renforcement. La priorité va aux entreprises rentables (marge et flux de trésorerie solides) qui ont baissé pour des raisons de marché, sans incident propre à l'entreprise.
- **Cash (5 à 40 %)** : je le garde haut quand les taux montent ou quand un risque macro proche est identifié. Il n'est jamais sous 5 %.

## Règles d'entrée
1. Une thèse avec un catalyseur, un horizon et une invalidation chiffrée (un niveau de cours ou un fait).
2. J'entre par paliers : une demi-position d'abord, puis le complément si la thèse se confirme (stabilisation, catalyseur passé).
3. J'évite d'acheter une action prise dans un risque juridique, comptable ou réglementaire non mesurable (un 10-Q en retard, une enquête), même si elle est bon marché. J'attends que le fait soit levé.
4. Pas de micro-caps, d'ETF à effet de levier ni de « plus fortes hausses du jour ».
5. J'évite de concentrer le portefeuille sur un seul bloc corrélé, par exemple les mégacaps tech et l'IA : 25 % au maximum en actions tech individuelles hors ETF.

## Règles de sortie
- **Stop par ligne** : sous le plus bas 20 jours ou sous le niveau d'invalidation, en général de -6 à -10 % du prix d'entrée. Sur une fraction, le stop est vérifié à chaque réveil.
- **Prise de profit partielle** : je vends un tiers à +20 %, ou si la ligne dépasse 8 % du portefeuille.
- Si la thèse est invalidée par un fait, je sors sans attendre le stop.
- Je ne renforce jamais une ligne perdante sans fait nouveau qui la conforte.

## Calibrage Bull et Bear
- Je donne plus de poids à une source datée et recoupée (Reuters, SEC, Fed) qu'à un agrégateur ou à une note auto-générée.
- Les idées de Bull sans recherche (« non vérifié ») ne sont pas exécutées.
- Les alertes de Bear sur le calendrier macro règlent la taille et le moment d'entrée, pas forcément la décision de fond.

## Contexte actuel (décembre 2026)
Les taux sont hauts (10 ans à 5,08 %) et une hausse de la Fed est attendue le 9/12. La tech et l'IA sont sous pression, avec une rotation vers la santé, l'industrie et l'énergie. Je démarre donc petit (environ 9 % investi) et je renforcerai après la Fed et le CPI si le marché se stabilise. Je regarde aussi les secteurs en force relative (XLI, XLV) pour diversifier hors de la tech.

## Revue
Je relis cette stratégie à chaque résumé hebdomadaire. Je la change si deux semaines de résultats montrent qu'une règle coûte plus qu'elle ne protège.

## 🧭 Écarts et changements de stratégie (justifiés par l'Arbitre)

- 2026-12-06T10:21Z · **Changement de stratégie** : je rédige la première stratégie (socle indiciel par tranches, actions à 3-5 %, entrées par paliers autour des événements macro), faute d'une stratégie existante.

## Derniers réveils

### 2026-12-08T20:13Z

**Marché** : rebond avant la Fed (SPY +0,5 %, XLK +1,5 %, MSFT +3,9 % sans cause identifiée) ; VIX autour de 22-23, 10 ans à 5,0 %. Fed et AVGO le 9/12, CPI et audition de Huang le 10/12.
**Bull a dit** : conserver MSFT, LLY et SPY ; tranche SPY après le CPI ; AMGN en petite ligne de diversification (catalyseur non vérifié). **Bear a dit** : rien ajouter avant jeudi (Fed, vote budgétaire, CPI) ; NVDA à éviter (NT 10-Q, DOJ, plainte) ; AVGO binaire ; MSFT : ne pas renforcer, un stop suiveur se défend.
**Décision** : aucun ordre. Bull et Bear s'accordent : attendre jeudi. AMGN est écartée pour l'instant, car son catalyseur n'est pas vérifié et la dette est lourde : à revoir après la Fed. NVDA reste exclue (règle 3).
**Protections** : stop MSFT remonté de 432 à 444 (sous le plus bas 20 j de 446,22 et sous l'invalidation à 446), ce qui rend le stop cohérent avec l'invalidation (leçon W49). Stop LLY maintenu à 1335. Aucune protection déclenchée.
**Thèses ouvertes** : SPY : socle indiciel, renforcé par tranches après le 10/12. MSFT : rebond d'un leader rentable survendu ; sortie sous 444/446 ou sur une révision d'Azure ou des dépenses IA. LLY : le retatrutide prolonge la croissance de l'obésité (dépôt FDA T1 2027) ; invalidée sous 1341 ou sur un problème de sécurité (taux d'arrêts 7,9 % à suivre).
**À surveiller au prochain réveil** : réaction à la Fed et au dot plot ; résultats d'AVGO (thermomètre IA pour MSFT) ; 10-Q de NVDA ; CPI le 10/12 puis tranche SPY d'environ 5 % si le marché tient ; AMGN avec un catalyseur vérifié.
**Suggestions pour Ilyes** : aucune.

### 2026-12-07T20:13Z

**Marché** : la tech recule encore (XLK -2,6 %, NVDA -6,1 %, Tesla -10 %), SPY -1,1 %, défensifs stables ; Fed et AVGO le 9/12, CPI et audition de Huang le 10/12.
**Bull a dit** : acheter une demi-position de LLY (TRIUMPH-5 bat Zepbound, rachat de 30 Md$, bêta 0,32), attendre pour CAT, garder MSFT et SPY. **Bear a dit** : ne rien ajouter avant jeudi à cause des 4 événements en 48 h ; éviter NVDA (10-Q, enquêtes) ; MSFT à 1,7 % de l'invalidation.
**Décision** : 1 ordre. LLY 0,0634 à 1423,45 (~3 %, 90 $). C'est un catalyseur propre à l'entreprise, avec une source primaire et un faible bêta, qui diversifie hors de l'IA. L'alerte de Bear règle la taille (demi-position réduite), pas le fond. Rien sur CAT (bêta 1,67, lié à l'IA, cause de la baisse non vérifiée), NVDA (règle 3) ni SPY (tranche après le CPI). Cash après l'ordre : environ 88 %.
**Protections** : stop LLY à 1335 (fraction, vérifiée à chaque réveil). Stop MSFT confirmé à 432. Aucune protection déclenchée.
**Thèses ouvertes** : SPY : socle indiciel, renforcé par tranches après le 10/12. MSFT : rebond d'un leader rentable survendu ; je sors si clôture sous 446 ou révision d'Azure ou des dépenses IA. LLY : le retatrutide prolonge la croissance de l'obésité, catalyseur dossier FDA T1 2027 ; invalidée sous 1341 ou sur un problème de sécurité.
**À surveiller au prochain réveil** : exécution de LLY ; MSFT par rapport à 446 (vendre si clôture dessous) ; Fed et AVGO le 9/12 ; CPI, 10-Q NVDA et audition de Huang le 10/12 ; tranche SPY de ~5 % si le marché tient après le CPI ; CAT si XLI se stabilise.
**Suggestions pour Ilyes** : les stops sur fraction n'apparaissent pas dans `protections` du snapshot ; les y afficher permettrait de vérifier qu'ils sont bien suivis.

### 2026-12-06T10:21Z

**Marché** : la tech décroche vendredi (XLK -3,8 %, NVDA -9,3 %) alors que les secteurs défensifs montent. Une hausse de taux est attendue à la Fed du 9/12, le 10 ans est à 5,08 % et le VIX reste calme (18,5).
**Bull a dit** : MSFT est survendu et de qualité, à acheter par tranches. NVDA est bon marché, mais avec un risque de gouvernance. XOM sert de couverture (thèse non étayée). **Bear a dit** : attendre la Fed et le CPI, éviter NVDA (10-Q en retard, saisine du DOJ demandée), MSFT est un couteau qui tombe sans cause propre à l'entreprise.
**Décision** : 2 petits achats, 9 % du portefeuille au total, marché fermé, donc exécution lundi. SPY 0,2 à 731,80 (environ 5 %) pour démarrer le socle indiciel. MSFT 0,2653 à 452,40 (4 %), avec un stop à 432 (fraction, vérifié à chaque réveil). Pas de NVDA : le risque juridique et comptable n'est pas mesurable. Pas de XOM : la thèse n'a pas été étudiée. 91 % reste en cash jusqu'après la Fed et le CPI.
**Thèses ouvertes** : SPY : socle indiciel, renforcé par tranches après le 10/12. MSFT : rebond d'un leader rentable survendu, invalidé sous 446 ou si les dépenses d'IA et Azure sont révisées à la baisse.
**Changement de stratégie** : je rédige la première stratégie (socle indiciel par tranches, actions à 3-5 %, entrées par paliers autour des événements macro), faute d'une stratégie existante.
**À surveiller au prochain réveil** : exécution des ordres de lundi (écart à l'ouverture), décision de la Fed le 9/12, CPI du 10/12, dépôt du 10-Q de NVDA, MSFT par rapport à 446, résultats de Broadcom vers le 16/12.
**Suggestions pour Ilyes** : aucune.

## Derniers ordres (contrôle des montants)

| Réveil | Sens | Qté | Titre | Prix limite | Montant | Statut | Motif |
|---|---|---:|---|---:|---:|---|---|
| 2026-12-07T20:13Z | buy | 0.0634 | LLY | 1423.45 | 90.25 | exécuté | OK |
| 2026-12-06T10:21Z | buy | 0.2653 | MSFT | 452.4 | 120.02 | exécuté | OK |
| 2026-12-06T10:21Z | buy | 0.2 | SPY | 731.8 | 146.36 | exécuté | OK |

## Mémoire périodique

### MÉMOIRE RÉCENTE (HEBDOMADAIRE)

**Semaine 2026-W49** — chiffres verrouillés : Période 2026-11-30 → 2026-12-06 · 1 réveils · rendement +0.00 % vs SPY n/d (écart n/d) · baisse max 0.0 % · ordres exécutés 2, bloqués 0, proposés 2 · glissement moyen -47.6 pb · coût IA simulé 0.53 $ (rendement net de l'IA -0.02 %)

**Régime de marché** : fin de semaine marquée par un décrochage de la tech et de l'IA (XLK -3,8 % vendredi, NVDA -9,3 %) sur fond de taux hauts (10 ans à 5,08 %) et d'une hausse de la Fed attendue le 9/12. Les secteurs défensifs (santé, conso. de base, services publics) et l'industrie ont mieux résisté : c'est une rotation hors IA plus qu'une panique générale, le VIX restant modéré.
**Bilan des thèses** : un seul réveil (samedi 6/12), donc aucune position fermée. Deux entrées prudentes ont été décidées, pour 9 % du portefeuille, exécutées lundi : SPY (début du socle indiciel) et MSFT (rebond d'un leader rentable survendu, invalidé sous 446, stop à 432). La décision clé a été de ne pas toucher NVDA malgré une baisse marquée, à cause du 10-Q en retard et des enquêtes. Aucun résultat mesurable sur la semaine elle-même.
**Calibration Bull vs Bear** : Bear a été le plus utile. Son alerte sur NVDA (risque juridique non mesurable) et sa consigne d'attendre la Fed et le CPI ont fixé la taille. Bull a bien repéré la qualité de MSFT, mais l'idée XOM n'était pas étayée et a été écartée à juste titre. Le jugement sur MSFT (« couteau qui tombe » ou survente) reste à trancher.
**Leçons comportementales** : résister à l'attrait d'une grosse baisse (NVDA) quand le risque n'est pas mesurable ; entrer petit avant un événement macro ; noter qu'un ordre passé le week-end s'exécute à un cours d'ouverture qui peut s'écarter (SPY rempli à 724,85 pour une limite à 731,80).

Leçons : Ne pas acheter un titre pris dans un risque comptable ou juridique ouvert, même après une forte baisse ; avant un événement macro majeur, garder la taille réduite plutôt que renoncer à une thèse solide ; écarter toute idée de Bull non étayée par une source ; fixer l'invalidation et le stop à des niveaux cohérents (MSFT : 446 contre 432) pour ne pas hésiter le moment venu ; tenir compte de l'écart d'ouverture pour les ordres passés marché fermé
