# Carnet de bord

_Mis à jour le 2026-12-06 11:21 (heure de Paris). Argent fictif : compte Alpaca papier._

## Performance depuis le début

Période 2026-12-06 → 2026-12-06 · 1 réveils · rendement +0.00 % vs SPY n/d (écart n/d) · baisse max 0.0 % · ordres exécutés 0, bloqués 0, proposés 2 · glissement moyen None pb · coût IA simulé 0.53 $ (rendement net de l'IA -0.02 %)

## 💶 Coût IA simulé (comme si les tokens étaient payés)

Ce mois-ci : **0.46 €** dépensés · objectif 15 €, plafond 20 € · moyenne 0.46 € par réveil · projection fin de mois **9.13 €**

| Agent | Modèle | Coût du mois | Tokens lus | Tokens écrits | Recherches |
|---|---|---:|---:|---:|---:|
| arbitre | claude-opus-5-5 | 0.20 € | 55 108 | 5 122 | 0 |
| bear-analyst | claude-sonnet-5-5 | 0.12 € | 93 145 | 3 008 | 4 |
| bull-analyst | claude-sonnet-5-5 | 0.12 € | 116 414 | 3 105 | 3 |
| orchestrateur | claude-haiku-5-5 | 0.01 € | 415 987 | 9 349 | 0 |

Budget appliqué au dernier réveil : mode large, 10 recherches et 5 lectures par analyste, réserve 5.

## Positions

Aucune position (100 % cash).

Valeur totale : **3000.0 $** · cash : 3000.0 $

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
| 2026-12-06T10:21Z | buy | 0.2653 | MSFT | 452.4 | 120.02 | envoyé | OK |
| 2026-12-06T10:21Z | buy | 0.2 | SPY | 731.8 | 146.36 | envoyé | OK |

## Mémoire périodique

_Aucun résumé périodique pour l'instant (le premier arrive après une semaine complète)._
