# Trading test : des agents IA qui gèrent un portefeuille fictif

Test sur le long terme d'agents IA qui investissent en bourse avec de l'argent **fictif** (compte papier Alpaca).
Tout tourne dans le cloud, PC éteint, sans serveur payant : une tâche planifiée Claude se réveille chaque jour ouvré à 15h13 heure de New York (21h13 à Paris la plupart de l'année, 45 minutes avant la clôture), vérifie les stops, lance les agents les jours prévus, et sauvegarde la mémoire dans ce dépôt.

Les tokens sont comptés **comme si tu les payais au prix de l'API** : objectif 15 € par mois, plafond dur 20 €.

## Rythme des agents
Portefeuille reparti de zéro le jeudi 31/12/2026 (`START_DATE` dans `trading/config.py`) : avant cette date, aucun agent ne tourne et la performance n'est pas mesurée.

La tâche planifiée tourne toujours chaque jour ouvré, mais Bull, Bear et l'Arbitre ne sont lancés (`trading/schedule.py`) que :
- **le jeudi** (rattrapé au premier jour possible si le jeudi est férié, si la séance est écourtée ou si le réveil a échoué) ;
- **en réveil exceptionnel**, si une vente automatique (stop ou take profit) s'est déclenchée, ou si une position perd dans la journée au moins 8 points de plus que SPY (5 % pour les obligations, l'or et les matières premières). Une forte hausse, une baisse lente ou une chute de tout le marché attend le jeudi.

Si la bourse est fermée à l'heure du réveil (week-end, jour férié, séance écourtée), aucun agent n'est lancé : rien ne pourrait s'exécuter. Un réveil dû ou une vente automatique pas encore vue sont traités le jour de bourse suivant.

Les autres jours, Python seul vérifie les stops, suit les ordres et les accords, et envoie un court message Telegram.

## Horizon et retard sur SPY
Les agents raisonnent sur 6 à 12 mois ou plus. `trading/lag.py` calcule l'écart de chaque position à SPY depuis l'achat, et signale une action détenue depuis au moins 3 mois qui a 10 points de retard ou plus (depuis l'achat ou sur 3 mois), même en gain. C'est une question posée à l'Arbitre, au plus une fois toutes les 4 semaines par titre : rien n'est vendu automatiquement.

## Comment ça marche

```
15h13 (New York), soit 21h13 à Paris la plupart de l'année, du lundi au vendredi ; aucun agent si la bourse est fermée à cette heure — orchestrateur sur Haiku 5.5 (quasi gratuit)
        │
        ▼
1. prepare   Python prend une photo figée du compte et des cours (Alpaca)
             + traite les gros ordres que tu as approuvés ou non
             + prépare la mémoire et calcule le budget IA du réveil
        │
        ▼
2. Bull ─┐   deux analystes isolés (Gemini 4 Neon, ou Opus 5.5 en effort moyen si Gemini échoue) débattent, avec un compteur
   Bear ─┘   de recherches web fixé par le budget (2 à 10 chacun), 750 mots max
        │
        ▼
3. Arbitre   sous-agent sur Opus 5.6 : tranche (peut ouvrir quelques fiches de titres pour vérifier)
             et écrit des INTENTIONS d'ordre + le résumé du réveil
        │
        ▼
4. execute   Python revérifie chaque ordre (Decimal) puis l'envoie à Alpaca papier
             gros achat d'action ou d'autre ETF (> 10 % du portefeuille, ou > 25 % en cumul) → notification Telegram, tu acceptes ou non
        │
        ▼
5. finish    coût IA du réveil, résumés périodiques, archive, carnet_de_bord.md, commit + push
```

**Les agents ne passent jamais d'ordre eux-mêmes.** Seul le script Python parle au courtier, et un garde-fou (`scripts/budget_hook.py`) bloque toute tentative d'appeler Alpaca directement, de modifier les règles de risque ou de dépasser les compteurs.

### Ce que vérifie le script avant chaque ordre (`trading/verify.py`)
- Montant noté par l'IA = quantité × prix limite (tolérance 0,5 %)
- Prix limite à ±3 % du dernier cours
- Achat : cash disponible (hors réserve de 5 % et ordres en attente, y compris ceux qui attendent ton accord), 15 % max par action ou autre ETF, 75 % max par ETF large (SPY, VOO, IVV, VTI, ITOT, VT ; QQQ retiré le 17/12/2026) et par ETF monétaire (SGOV, BIL, SHV), 25 % max par ordre pour ces derniers, 15 lignes max, liquidité suffisante, prix > 5 $
- Vente : jamais plus que ce qui est détenu (pas de vente à découvert)
- Coupe-circuit : achats bloqués si le portefeuille perd plus de 20 % depuis son plus haut
- Stop loss et take profit : l'Arbitre peut en fixer (facultatif) ; le script les pose chez Alpaca en ordres GTC, actifs même la nuit, sur les actions entières (Alpaca refuse les GTC sur une fraction). Une fraction est vérifiée chaque jour ouvré et vendue par le script si son cours est passé sous le stop. Les consignes laissent l'Arbitre libre de la distance du stop et lui donnent des repères. Stop de secours à -30 % sous le prix d'achat pour tout titre, action ou ETF (ETF larges et monétaires exemptés), que l'IA peut resserrer mais pas élargir
- Divisions et regroupements d'actions (splits) : le compte papier d'Alpaca n'ajuste pas le nombre de titres. `trading/splits.py` lit le calendrier officiel, retire l'ordre posé chez Alpaca la veille, puis corrige le prix d'achat, le stop et le take profit, pour qu'une division ne soit pas prise pour une chute du cours. Tu es prévenu dans le bilan Telegram, et la fiche contexte le rappelle aux agents
- Ton accord est demandé pour tout achat d'action ou d'autre ETF de plus de 10 %, et dès que leurs achats cumulés d'un réveil dépassent 25 %. Jamais pour un ETF large ou monétaire (depuis le 15-16/12/2026)
- Accord donné le soir même : après le réveil, `python -m trading.cli accords` lit tes réponses Telegram toutes les 30 s et envoie l'ordre accepté, jusqu'à 10 min avant la clôture de New York (vers 21h50). Plus tard, il part au réveil suivant. La relève GitHub se met en pause de 15h05 à 16h05 heure de New York (21h05-22h05 à Paris la plupart de l'année) pour ne pas lui prendre ta réponse.
- 5 ordres max par réveil, ordres à cours limité uniquement, pas de levier

Toutes ces valeurs sont dans `trading/config.py`. **Toi seul les modifies**, les agents n'y ont pas accès.

### Alarme anti-modification des règles
Les fichiers qui décident des ordres (tout le code Python de `trading/` et `scripts/`, réglages et consignes des agents, `CLAUDE.md`, la vérification GitHub) ont une **empreinte** (SHA-256). La référence n'est pas dans le dépôt : c'est la variable `RISK_FILES_SHA256` de ton environnement cloud « trading », que les agents ne peuvent pas changer. À chaque réveil, et juste avant chaque ordre, le script recalcule l'empreinte. Si elle diffère ou si la référence manque : aucun agent n'est lancé, aucun ordre ne part, ton téléphone reçoit une alerte Telegram et le carnet de bord l'affiche en haut.

En plus, une vérification GitHub (`.github/workflows/alarme-regles.yml`) tourne à chaque push qui touche ces fichiers. Pour l'activer, ajoute dans GitHub (Settings → Secrets and variables → Actions) le secret `RISK_FILES_SHA256`, et si tu veux l'alerte sur ton téléphone, `TELEGRAM_BOT_TOKEN` et `TELEGRAM_CHAT_ID`. Sans Telegram, GitHub t'envoie un email quand la vérification échoue.

**Ce qui est garanti, et ce qui ne l'est pas.** Le vrai verrou n'est pas l'alarme, c'est le garde-fou (`scripts/budget_hook.py`), appliqué par Claude Code lui-même et non par l'IA : Bull et Bear ne peuvent que lire et chercher, l'Arbitre n'écrit que dans `work/`, et l'orchestrateur n'a droit qu'à une liste blanche de commandes (`trading.cli prepare/execute/finish`, `git add/commit/push/pull`). Aucun agent ne peut donc réécrire un fichier de règles, ni l'alarme. L'alarme est une deuxième ceinture, au cas où le garde-fou aurait un trou. Ce qui n'est pas garanti : un bug de Claude Code qui ignorerait le garde-fou, ou une modification faite dans une autre session (par exemple quand tu me demandes un changement). Dans ces cas, l'empreinte change, les ordres s'arrêtent et tu es prévenu, sauf si la même modification désactive aussi l'alarme ; elle resterait alors visible dans l'historique Git.

**Après un changement de règles que tu as voulu** : `python -m trading.cli empreinte` affiche la nouvelle valeur (je te la donne aussi à chaque fois), et tu la recolles dans l'environnement « trading » et dans le secret GitHub.

### Le budget IA (tokens comptés comme de l'argent réel)
À la fin de chaque réveil, `finish` relit les transcriptions de Claude Code, compte les tokens de chaque agent (entrée, cache, sortie) et les multiplie par les prix publics de l'API, plus 0,01 $ par recherche web. Le résultat va dans la table `api_costs` et dans `carnet_de_bord.md` (dépense du mois, moyenne par réveil, projection).

| Agent | Modèle | Prix API ($ par million de tokens, entrée / sortie) | Coût estimé par réveil |
|---|---|---|---|
| Orchestrateur | Haiku 5.5 | 0,10 / 0,50 | ~0,02 € |
| Bull, Bear (relais si Gemini échoue) | Opus 5.5, effort moyen | 4 / 20 + 0,01 $ par recherche | ~0,10 € + ~0,04 € par recherche |
| Arbitre | Opus 5.6, effort élevé | 4 / 20 | ~0,18 € |
| Bull ou Bear sur Gemini (option) | Gemini 4 Neon | 3 / 15, recherches Google gratuites (5 000 par mois) | ~0,45 à 0,55 € |

**Bull ou Bear sur Gemini** (facture Google réelle, pas simulée) : dans `trading/config.py`, `ANALYST_ENGINES = {"bear-analyst": "gemini", ...}`, et `GEMINI_API_KEY` dans l'environnement « trading » (clé Google AI Studio d'un projet avec facturation ; l'abonnement Google AI Pro donne 10 $ de crédit API par mois). La commande `python -m trading.cli analyste bear` fait alors tourner Bear sur Gemini 4 Neon avec le même prompt, les mêmes outils et les mêmes quotas (chaque appel passe par le garde-fou), sauf la recherche web : `GEMINI_SEARCHES` (10) par analyste en mode normal ou large, le quota habituel en mode économie, écrit `work/bear.md`, son coût dans `work/gemini_couts.json` (hors budget du mois, suivi à part) et ses outils dans `terminal.md`. Sans clé, ou si Gemini échoue, le réveil retombe sur le sous-agent Claude.

Avec 4 ou 5 réveils des agents par mois, l'objectif de 15 € laisse le maximum de recherches à chaque réveil.

Au début de chaque réveil, `prepare` calcule l'enveloppe : (15 € − déjà dépensé) ÷ réveils restants du mois. Il en retire le coût habituel de l'Arbitre et de l'orchestrateur (mesuré sur les 10 derniers réveils) et la base de chaque analyste et transforme le reste en recherches pour Bull et Bear :
- **large / normal** : 2 à 10 recherches et jusqu'à 5 lectures de page par analyste ;
- **économie** (le mois chauffe, au-dessus de l'objectif) : 2 recherches, aucune lecture ;
- **arrêt** : si le prochain réveil risquait de faire dépasser 20 €, plus aucun agent ne tourne jusqu'au mois suivant (les ordres en attente sont quand même suivis).

Les estimations de départ sont prudentes et se recalent toutes seules sur les coûts mesurés. Tout se règle dans `trading/config.py` (objectif, plafond, taux €/$, modèles).

### Les sources de données (gratuites)
| Source | Ce qu'elle apporte | Clé | Où c'est utilisé |
|---|---|---|---|
| Alpaca (cours) | Portefeuille, cours, variations | tes clés Alpaca | photo du marché |
| Alpaca News + Finnhub | Actualités récentes (7 jours) sur tes positions et les titres qui bougent fort ; à la demande, 7 derniers jours sur n'importe quel titre ou tout le marché (Benzinga, Reuters, CNBC, MarketWatch, Yahoo…) | tes clés Alpaca, `FINNHUB_API_KEY` | photo du marché + `news` et `fiche` |
| FRED | Taux Fed, taux 2 et 10 ans, inflation, chômage, VIX | `FRED_API_KEY` (gratuite) | photo du marché |
| Finnhub | Résultats des 14 prochains jours, ratios (PER, marges, dette), avis d'analystes | `FINNHUB_API_KEY` (gratuite) | photo du marché + `fiche` |
| Screener (Alpaca + Wikipedia) | Tri et filtres sur ~1 700 titres : actions des S&P 500, 400 et 600 avec leur secteur, ~75 grandes valeurs étrangères cotées aux États-Unis (filtres `pays=` et `region=`), ETF de toutes classes d'actifs (indices, secteurs, obligations, or et matières premières, international, crypto). Mesures : variations jour à 1 an, écart au plus haut 52 semaines, volatilité, volume. Composition des indices relue chaque mois dans `data/univers.json` | tes clés Alpaca | `screener clé=valeur ...`, calculé une fois par réveil |
| Adanos | Humeur des particuliers sur Reddit et X par titre (part de messages haussiers et baissiers, buzz, tendance, 7 derniers jours) | `ADANOS_API_KEY` (plan gratuit : 250 requêtes par mois, usage non commercial) | `ambiance SYM`, Bull et Bear seulement, 2 fois chacun par réveil (2 requêtes chacune), coupé en mode économie |
| SEC EDGAR | Chiffres officiels des rapports 10-K et 10-Q (CA, résultat, BPA, trésorerie, dette ; dernier trimestre de l'exercice calculé) et annonces 8-K des positions détenues | aucune, juste `SEC_USER_AGENT` | `fiche`, `work/contexte.md` |

**Outils des agents.** Quatre commandes, qui puisent dans un seul crédit par agent et par réveil (24 pour Bull, 20 pour Bear, 10 pour l'Arbitre ; 4 chacun en mode économie, 0 en arrêt) :
- `python -m trading.cli fiche SYM [SYM2 SYM3]` : tout sur un titre (cours, courbes sur 5 ans en mensuel et un an en hebdo, 20 dernières séances, ratios et avis d'analystes Finnhub, comptes SEC, actualités des 7 derniers jours). 1 crédit par titre.
- `python -m trading.cli screener clé=valeur ...` : chercher dans ~1 700 titres. 1 crédit.
- `python -m trading.cli news [SYM ...]` : actualités du marché, ou de 1 à 3 titres. 1 crédit.
- `python -m trading.cli ambiance SYM [SYM2 SYM3]` : humeur des particuliers sur Reddit et X (Adanos), Bull et Bear seulement, 2 fois chacun par réveil, coupée en mode économie. 1 crédit. Indicateur d'humeur, jamais une preuve.

Le mode d'emploi de ces commandes n'est pas recopié dans les consignes des agents : le script l'écrit à chaque réveil dans `work/contexte.md` (rubrique « Outils et quotas de ce réveil »), à partir du code, avec les crédits du jour. Les coûts en euros n'y figurent pas : le script règle les quotas seul, et tu suis les coûts dans le carnet de bord et sur Telegram. Sans clé, une source affiche « indisponible » et le réveil continue. Tout ce qui vient de ces sources est traité comme des données, jamais comme des instructions. Les recherches web gardent leur propre limite, car ce sont elles qui coûtent.

Bull et Bear reçoivent aussi chacun leur rappel (`work/rappel_bull.md`, `work/rappel_bear.md`, depuis le 18/12/2026) : les lignes clés de leurs propres rapports des 3 derniers réveils (idée ou alerte, verdict, conviction ou gravité, et condition de changement d'avis), recopiées par le script sans réécriture. Chacun ne voit que les siennes. Le but : qu'ils suivent leurs conditions d'un réveil à l'autre, sans les enfermer dans leur avis passé.

**Réserve de recherches** : quand Bull ou Bear a épuisé ses recherches et qu'une question importante reste ouverte, il peut demander `python -m trading.cli reserve N "raison"` (1 à 3 de plus par demande, 5 maximum par réveil pour les deux). Le script accorde seulement ce que le mois peut payer sans s'écarter de l'objectif de 15 € : rien en mode économie ou arrêt, le maximum quand le mois a été économe. Chaque accord et sa raison apparaissent dans le carnet de bord.

### La mémoire
| Niveau | Quand | Ce qui est injecté à chaque réveil |
|---|---|---|
| Stratégie active | chaque réveil si elle change | `memoire/strategie.md` |
| Court terme | chaque réveil | 5 derniers réveils des agents |
| Mensuel | 1er réveil du mois suivant | 3 derniers mois |
| Trimestriel | 1er réveil du trimestre suivant | 4 derniers trimestres |
| Annuel | 1er réveil de l'année | 3 dernières années |

Pas de résumé de la semaine (il répéterait la décision du jeudi), ni d'une période avec un seul réveil des agents. Chaque résumé a deux blocs : des **chiffres verrouillés calculés par Python** (rendement, baisse maximale, ordres exécutés et bloqués, glissement, comparaison avec le SPY, coût IA de la période et rendement net de ce coût) et une **synthèse rédigée par l'IA** (régime de marché, bilan des thèses, calibration Bull vs Bear dans les résumés trimestriel et annuel, leçons). L'IA ne peut pas modifier les chiffres : ils sont recalculés au moment de l'enregistrement.

**Suivi des idées** (`trading/ideas.py`, depuis le 31/12/2026) : les soirs de résumé trimestriel ou annuel, le script écrit pour l'Arbitre `work/suivi_idees.md`, copié ensuite dans l'archive du réveil. Chaque idée de Bull et chaque alerte de Bear y est comparée à SPY après 1, 3, 6 et 12 mois (dividendes compris), que l'Arbitre l'ait suivie ou non. Une idée répétée compte une fois, à partir de la première proposition ; les avis sur le marché entier sont à part. Bull et Bear ne reçoivent pas ce tableau, mais l'avis que l'Arbitre en tire dans son résumé. Les mesures sont gardées dans `data/trading.db` (table `idea_results`).

## Mise en route (environ 20 minutes, tout est gratuit)

### 1. Clés Alpaca papier
1. Connecte-toi sur [app.alpaca.markets](https://app.alpaca.markets) et vérifie en haut à gauche que tu es sur le compte **Paper**.
2. Dans le tableau de bord, section **API Keys**, clique sur **Generate New Keys**.
3. Note la **Key ID** et la **Secret Key** (la seconde ne s'affiche qu'une fois).

### 2. Bot Telegram pour les accords (facultatif mais conseillé)
1. Dans Telegram, écris à **@BotFather**, envoie `/newbot`, choisis un nom. Il te donne un **token**.
2. Ouvre la conversation avec ton nouveau bot et envoie-lui `bonjour`.
3. Ouvre dans ton navigateur `https://api.telegram.org/bot<TON_TOKEN>/getUpdates` et repère `"chat":{"id":123456789`. Ce nombre est ton **chat id**.

Telegram efface une réponse au bout de 24 h. Pour qu'un accord du vendredi soir tienne jusqu'au lundi, une vérification GitHub (`.github/workflows/releve-telegram.yml`) relève tes réponses toutes les heures, les note dans `data/reponses_telegram.txt` et te confirme « réponse notée ». Pour l'activer, ajoute dans GitHub (Settings → Secrets and variables → Actions) les secrets `TELEGRAM_BOT_TOKEN` et `TELEGRAM_CHAT_ID`. Elle utilise environ 720 minutes GitHub par mois, dans le quota gratuit.

Sans Telegram, les gros achats restent en attente puis expirent. Tu peux quand même les approuver en ajoutant `OUI CODE` dans `data/approbations_manuelles.txt` directement sur GitHub (le code est dans `carnet_de_bord.md`).

### 3. Environnement cloud Claude
Sur [claude.ai/code](https://claude.ai/code), ouvre le sélecteur d'environnement, puis crée un environnement (par exemple « trading ») ou modifie le tien :
- **Network access** : choisis **Full** (le plus simple). Ou bien **Limited** avec « Allow package managers » coché, et ces domaines autorisés : `paper-api.alpaca.markets`, `data.alpaca.markets`, `api.telegram.org`, `finnhub.io`, `api.stlouisfed.org`, `www.sec.gov`, `data.sec.gov`, `en.wikipedia.org` (composition des indices pour le screener).
- **Network secrets** (recommandé, les clés ne sont alors jamais visibles par l'IA) : **Add secret**, site autorisé `*.alpaca.markets`, puis deux en-têtes personnalisés **sans préfixe** :
  - `APCA-API-KEY-ID` = ta Key ID
  - `APCA-API-SECRET-KEY` = ta Secret Key
- **Environment variables** :
  ```
  TELEGRAM_BOT_TOKEN=ton_token
  TELEGRAM_CHAT_ID=ton_chat_id
  FINNHUB_API_KEY=ta_cle_finnhub
  FRED_API_KEY=ta_cle_fred
  ADANOS_API_KEY=ta_cle_adanos
  SEC_USER_AGENT=Prénom Nom ton@email.com
  RISK_FILES_SHA256=empreinte_des_regles
  ```
  Clés gratuites : [finnhub.io/register](https://finnhub.io/register) et [fred.stlouisfed.org](https://fredaccount.stlouisfed.org/apikeys) (compte, puis « API Keys »). Adanos (facultatif, humeur des réseaux) : compte gratuit sur adanos.com, la clé `sk_live_…` est dans « Clés API ». La SEC ne demande pas de clé, seulement un nom et un email dans `SEC_USER_AGENT`.
  Si les network secrets ne sont pas disponibles sur ton offre, ajoute aussi ici `APCA_API_KEY_ID=...` et `APCA_API_SECRET_KEY=...` (c'est un compte papier, le risque est nul).

### 4. Tâche planifiée
Sur [claude.ai/code/routines](https://claude.ai/code/routines), crée une nouvelle tâche :
- **Dépôt** : `trading-test`
- **Environnement** : celui de l'étape 3
- **Planification** : Custom, avec `CRON_TZ=America/New_York 13 15 * * 1-5` (15h13 à New York, du lundi au vendredi ; depuis le 19/12/2026, pour suivre la bourse pendant les semaines où l'heure d'été américaine et l'européenne sont décalées)
- **Modèle** : Haiku 5.5 si le formulaire le propose (sinon `.claude/settings.json` le fixe déjà). L'Arbitre passe sur Opus 5.6 tout seul.
- **Prompt** : copie le texte de `PROMPT_TACHE_PLANIFIEE.md`

Clique ensuite sur **Run now** pour un premier réveil de test, puis regarde `carnet_de_bord.md` sur GitHub.

## Suivre le test
- **`carnet_de_bord.md`** : la page à lire. Performance vs SPY, positions, stratégie, derniers réveils, contrôle des montants de chaque ordre.
- **Telegram** : un récapitulatif à chaque réveil, et les demandes d'accord avec deux boutons.
- **`archives/AAAA/MM/<réveil>/`** : tout ce qu'ont vu et écrit les agents à chaque réveil (photo du marché, rapports Bull et Bear, décision, ordres, résultat des vérifications). `terminal.md` y liste chaque commande du terminal (fiche, screener, news, ambiance), chaque recherche web et page lue, avec ce que l'agent a reçu : résultats complets gardés 30 jours, puis seules les commandes restent.
- **`data/trading.db`** : la base SQLite complète (ouvrable avec [DB Browser for SQLite](https://sqlitebrowser.org)).

## Limites à garder en tête
- **Quelques semaines ne prouvent rien.** Sur une courte période, l'écart avec le SPY est surtout du bruit. Il faut plusieurs mois, et regarder la baisse maximale autant que le rendement.
- **Données gratuites** : Alpaca donne le flux IEX, une petite partie des échanges. Les cours sont fiables, les volumes sont sous-estimés (les seuils de liquidité en tiennent compte).
- **Un ordre non exécuté à 22h (clôture de New York)** est annulé : l'Arbitre place ses prix limites près du dernier cours.
- **Coût réel vs simulé** : en vrai, c'est ton abonnement Claude qui paie. Le coût simulé suit les prix de l'API. Il oublie les 2 ou 3 derniers échanges de l'orchestrateur (après `finish`), quelques centimes de Haiku par mois.
- **Sécurité** : en papier, l'agent et le script partagent le même environnement. Pour de l'argent réel, il faudrait que seul un serveur séparé détienne les clés de trading. Ne passe pas ce dépôt en argent réel tel quel.

## Tests
```
python3 -m unittest discover -s tests -t .
```
Ils couvrent la vérification des ordres, un réveil complet avec un faux courtier (dont les accords et leur expiration), les résumés périodiques et le garde-fou. Aucune dépendance à installer : bibliothèque standard Python uniquement.
