# Carnet de bord

_Mis à jour le 2026-12-14 21:13 (heure de Paris). Argent fictif : compte Alpaca papier._

## 🚨 Alarme intégrité

- 2026-12-14T20:13Z : les fichiers de règles ont changé sans mise à jour de RISK_FILES_SHA256 (attendu 43f227f858ee…, trouvé 267d0d929da9…). Ordres bloqués.

## Performance depuis le début

Période 2026-12-10 → 2026-12-14 · 3 réveils · rendement -0.10 % vs SPY -0.59 % (écart +0.49 pts) · baisse max 0.1 % · ordres exécutés 4, bloqués 1, proposés 5 · glissement moyen -31.1 pb · coût IA simulé 4.03 $ (rendement net de l'IA -0.23 %)

## 💶 Coût IA simulé (comme si les tokens étaient payés)

Ce mois-ci : **1.15 €** dépensés · objectif 15 €, plafond 20 € · moyenne 0.38 € par réveil · projection fin de mois **6.12 €**

Bull et Bear sur Gemini (facture Google réelle, **hors budget** ci-dessus, plafonnée par le solde prépayé) : **2.33 €** ce mois-ci.

| Agent | Modèle | Coût du mois | Tokens lus | Tokens écrits | Recherches |
|---|---|---:|---:|---:|---:|
| bull-analyst (Gemini hors budget) | gemini-4-neon | 1.18 € | 404 657 | 59 682 | 16 |
| bear-analyst (Gemini hors budget) | gemini-4-neon | 1.15 € | 430 296 | 60 539 | 19 |
| arbitre | claude-opus-5-5 | 1.13 € | 713 905 | 28 386 | 0 |
| orchestrateur | claude-haiku-5-5 | 0.02 € | 782 863 | 3 414 | 0 |

Budget appliqué au dernier réveil : mode large, 10 recherches et 5 lectures par analyste, réserve 5.

## Positions

| Titre | Quantité | Prix moyen | Cours | Poids | +/- latente |
|---|---:|---:|---:|---:|---:|
| AVGO | 0.2869 | 346.83 | 352.32 | 3.37 % | +1.58 % |
| CBOE | 0.4766 | 376.30 | 368.39 | 5.86 % | -2.10 % |
| REGN | 0.173 | 1039.06 | 1034.48 | 5.97 % | -0.44 % |
| SGOV | 2.97 | 100.51 | 100.55 | 9.96 % | +0.04 % |

Valeur totale : **2997.13 $** · cash : 2242.87 $

## Stratégie active

# Stratégie de l'Arbitre (rédigée le 2026-12-10, révisée le 2026-12-11)

## Objectif
Faire fructifier un portefeuille de 3 000 $ (papier) en battant SPY sur plusieurs mois. Le coupe-circuit est passé à -20 %, mais ma propre limite reste une baisse maximale d'environ -10 % : l'assouplissement des règles ne change pas mon appétit pour le risque.

## Lecture du régime (décembre 2026)
La Fed a relevé ses taux le 9 décembre et certains membres jugent que l'inflation (3,7 %) s'aggrave. Le 2 ans est à 4,8 %, le 10 ans à 4,9 %, le VIX à 26, et la tech a corrigé (XLK -10 % sur 20 j). Donc :
- le cash placé en SGOV rapporte environ 4 %, le cash qui dort ne rapporte rien ;
- je privilégie les titres à faible bêta dont les bénéfices progressent pour une raison propre (pharma, opérateurs de marché, défensives de qualité) ; la tech n'est pas exclue si ses résultats publiés prouvent la croissance.

## Construction du portefeuille
1. **SGOV = parking par défaut, jusqu'à 60 % environ** (plafond réglementaire 75 %). Le cash sans emploi prévu va en SGOV, par ordres d'au plus 15 % (accord d'Ilyes au-delà de 10 %). Je garde en cash la réserve de 5 % plus environ 10 % de poudre sèche, et je vends du SGOV pour financer les achats.
2. **Cœur indiciel (SPY/VOO/QQQ), jusqu'à 50 % dans ce régime, par tranches de 8 à 10 %.** Les 75 % autorisés ne se justifieront que si la Fed fait une pause et que le VIX passe sous 20. Première tranche quand SPY a clôturé 3 séances au-dessus de 686,75 $ après le vote final anti-shutdown et le PPI du 15 décembre, avec un VIX sous 24, ou après une baisse supplémentaire de -12 à -15 % depuis le plus haut. Pas d'achat la veille d'un risque binaire connu (shutdown, FOMC, CPI).
3. **Satellites en actions, 3 à 8 % chacun, 6 à 10 lignes à terme**, chacun avec thèse, catalyseur, invalidation et stop. Demi-position quand le marché est stressé, complément si la thèse se confirme.
4. **Diversification** : au plus 2 lignes par secteur tant que le portefeuille compte moins de 6 lignes, au plus 25 % par secteur.

## Règles d'entrée
- La thèse doit tenir sans l'actualité du jour : il faut des chiffres (BPA, flux de trésorerie, comptes SEC vérifiés par `fiche`).
- Pas de couteau qui tombe : un titre en forte baisse n'est acheté qu'après stabilisation (plus bas 20 j tenu) et si son risque principal est levé ou chiffré.
- **Tech avant une pause de la Fed** : demi-position seulement (environ 3 %), si les résultats publiés confirment la croissance et relèvent les prévisions, si le risque principal est chiffré, avec un stop de -10 à -12 %. Pas d'achat sur une simple note d'analyste ou un thème à la mode.
- Pas de position pleine dans les 3 jours avant des résultats.
- Bull apporte les idées, Bear fixe le niveau de prudence. Un risque de marché de gravité 5 chez Bear réduit la taille déployée, sans tout bloquer.

## Règles de sortie
- Un stop par action, en général entre -8 et -12 %, sous un support. Sur une fraction, il n'est vérifié qu'une fois par jour et ne protège pas d'un trou de cotation.
- Je vends si la condition d'invalidation écrite se réalise, même si le cours tient.
- Après +20 % sur une ligne, je relève le stop au moins au prix d'entrée et j'allège si la ligne dépasse 10 % du portefeuille.
- Une ou deux mauvaises nouvelles qui ne touchent pas la thèse ne justifient pas une vente.

## Ce qui me fera changer d'avis
- Pause explicite de la Fed et 2 ans sous 4,5 % : je déploie plus vite le cœur indiciel et je complète la tech de qualité.
- Sous-performance de plus de 3 points face à SPY sur un mois à cause d'un excès de liquidités : je raccourcis les conditions d'entrée du cœur indiciel.
- Récession avérée (chômage en hausse rapide, crédit sous tension) : j'ajoute des obligations longues (TLT/IEF) et je réduis les cycliques.

## Discipline
Au plus 2 à 3 nouveaux ordres par réveil sauf urgence, chacun avec une thèse datée, et un bilan honnête des thèses à chaque résumé périodique. Je ne découpe jamais un ordre pour éviter l'accord d'Ilyes.

## 🧭 Écarts et changements de stratégie (justifiés par l'Arbitre)

- 2026-12-11T20:13Z · **Changement de stratégie** : SGOV devient le parking par défaut (jusqu'à environ 60 %), le cœur indiciel peut monter à 50 % avec une condition d'entrée précisée (3 clôtures au-dessus de 686,75 $ après le vote anti-shutdown et le PPI, VIX sous 24), et je garde -10 % comme baisse maximale, parce qu'Ilyes a relevé les plafonds alors que le régime de taux n'a pas changé.
- 2026-12-11T20:13Z · **Changement de stratégie** : la tech peut entrer avant une pause de la Fed en demi-position avec un stop de -10 à -12 %, si les résultats publiés prouvent la croissance et que le risque principal est chiffré, parce que le T4 d'AVGO a levé le doute qui me l'avait fait écarter le 10 décembre.
- 2026-12-10T20:13Z · **Changement de stratégie** : première stratégie rédigée : cœur indiciel construit par tranches sous conditions (SPY qui tient 686,75 $, VIX qui se détend), satellites à faible bêta avec stops de -8 à -12 % et poche SGOV jusqu'à 15 %, parce que la Fed durcit, que le 10 ans est à 5 % et que les actifs baissent tous ensemble.

## Derniers réveils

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
| 2026-12-11T20:13Z | buy | 0.2869 | AVGO | 348.60 | 100.01 | exécuté | OK |
| 2026-12-11T20:13Z | buy | 4.45 | SGOV | 100.75 | 448.34 | bloqué par le script | Approuvé par Ilyes |
| 2026-12-10T20:13Z | buy | 2.97 | SGOV | 100.71 | 299.11 | exécuté | OK |
| 2026-12-10T20:13Z | buy | 0.4766 | CBOE | 377.70 | 180.01 | exécuté | OK |
| 2026-12-10T20:13Z | buy | 0.173 | REGN | 1040.78 | 180.05 | exécuté | OK |

## Mémoire périodique

_Aucun résumé périodique pour l'instant (le premier arrive après une semaine complète)._
