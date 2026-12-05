# Trading test : des agents IA qui gèrent un portefeuille fictif

Test sur le long terme d'agents IA qui investissent en bourse avec de l'argent **fictif** (compte papier Alpaca).
Tout tourne dans le cloud, PC éteint, sans serveur payant : une tâche planifiée Claude se réveille deux fois par jour ouvré, lance les agents, et sauvegarde la mémoire dans ce dépôt.

## Comment ça marche

```
15h15 et 21h15 (Paris), du lundi au vendredi
        │
        ▼
1. prepare   Python prend une photo figée du compte et des cours (Alpaca)
             + traite les gros ordres que tu as approuvés ou non
             + prépare la mémoire (court terme + résumés hebdo/mensuels/...)
        │
        ▼
2. Bull ─┐   deux sous-agents isolés débattent, chacun avec un compteur :
   Bear ─┘   5 recherches web + 3 lectures de page max, rapport de 300 mots
        │
        ▼
3. Arbitre   tranche (2 vérifications de cours max) et écrit des INTENTIONS d'ordre
        │
        ▼
4. execute   Python revérifie chaque ordre (Decimal) puis l'envoie à Alpaca papier
             gros achat (> 5 % du portefeuille) → notification Telegram, tu acceptes ou non
        │
        ▼
5. finish    résumé du réveil, résumés périodiques, archive, carnet_de_bord.md, commit + push
```

**Les agents ne passent jamais d'ordre eux-mêmes.** Seul le script Python parle au courtier, et un garde-fou (`scripts/budget_hook.py`) bloque toute tentative d'appeler Alpaca directement, de modifier les règles de risque ou de dépasser les compteurs.

### Ce que vérifie le script avant chaque ordre (`trading/verify.py`)
- Montant noté par l'IA = quantité × prix limite (tolérance 0,5 %)
- Prix limite à ±3 % du dernier cours
- Achat : cash disponible (hors réserve de 5 % et ordres en attente), 15 % max par ordre et par ligne, 15 lignes max, liquidité suffisante, prix > 5 $
- Vente : jamais plus que ce qui est détenu (pas de vente à découvert)
- Coupe-circuit : achats bloqués si le portefeuille perd plus de 15 % depuis son plus haut
- 5 ordres max par réveil, ordres à cours limité uniquement, pas de levier

Toutes ces valeurs sont dans `trading/config.py`. **Toi seul les modifies**, les agents n'y ont pas accès.

### La mémoire
| Niveau | Quand | Ce qui est injecté à chaque réveil |
|---|---|---|
| Stratégie active | chaque réveil si elle change | `memoire/strategie.md` |
| Court terme | chaque réveil | 6 derniers résumés (~3 jours) |
| Hebdomadaire | 1er réveil de la semaine suivante | 4 dernières semaines |
| Mensuel | 1er réveil du mois suivant | 3 derniers mois |
| Trimestriel | 1er réveil du trimestre suivant | 4 derniers trimestres |
| Annuel | 1er réveil de l'année | 3 dernières années |

Chaque résumé a deux blocs : des **chiffres verrouillés calculés par Python** (rendement, baisse maximale, ordres exécutés et bloqués, glissement, comparaison avec le SPY) et une **synthèse rédigée par l'IA** (régime de marché, bilan des thèses, calibration Bull vs Bear, leçons). L'IA ne peut pas modifier les chiffres : ils sont recalculés au moment de l'enregistrement.

## Mise en route (environ 20 minutes, tout est gratuit)

### 1. Clés Alpaca papier
1. Connecte-toi sur [app.alpaca.markets](https://app.alpaca.markets) et vérifie en haut à gauche que tu es sur le compte **Paper**.
2. Dans le tableau de bord, section **API Keys**, clique sur **Generate New Keys**.
3. Note la **Key ID** et la **Secret Key** (la seconde ne s'affiche qu'une fois).

### 2. Bot Telegram pour les accords (facultatif mais conseillé)
1. Dans Telegram, écris à **@BotFather**, envoie `/newbot`, choisis un nom. Il te donne un **token**.
2. Ouvre la conversation avec ton nouveau bot et envoie-lui `bonjour`.
3. Ouvre dans ton navigateur `https://api.telegram.org/bot<TON_TOKEN>/getUpdates` et repère `"chat":{"id":123456789`. Ce nombre est ton **chat id**.

Sans Telegram, les gros achats restent en attente puis expirent. Tu peux quand même les approuver en ajoutant `OUI CODE` dans `data/approbations_manuelles.txt` directement sur GitHub (le code est dans `carnet_de_bord.md`).

### 3. Environnement cloud Claude
Sur [claude.ai/code](https://claude.ai/code), ouvre le sélecteur d'environnement, puis crée un environnement (par exemple « trading ») ou modifie le tien :
- **Network access** : choisis **Full** (le plus simple). Ou bien **Limited** avec « Allow package managers » coché, et ces domaines autorisés : `paper-api.alpaca.markets`, `data.alpaca.markets`, `api.telegram.org`.
- **Network secrets** (recommandé, les clés ne sont alors jamais visibles par l'IA) : **Add secret**, site autorisé `*.alpaca.markets`, puis deux en-têtes personnalisés **sans préfixe** :
  - `APCA-API-KEY-ID` = ta Key ID
  - `APCA-API-SECRET-KEY` = ta Secret Key
- **Environment variables** :
  ```
  TELEGRAM_BOT_TOKEN=ton_token
  TELEGRAM_CHAT_ID=ton_chat_id
  ```
  Si les network secrets ne sont pas disponibles sur ton offre, ajoute aussi ici `APCA_API_KEY_ID=...` et `APCA_API_SECRET_KEY=...` (c'est un compte papier, le risque est nul).

### 4. Tâche planifiée
Sur [claude.ai/code/routines](https://claude.ai/code/routines), crée une nouvelle tâche :
- **Dépôt** : `trading-test`
- **Environnement** : celui de l'étape 3
- **Planification** : Custom, avec `CRON_TZ=Europe/Paris 13 15,21 * * 1-5` (15h13 et 21h13, du lundi au vendredi)
- **Prompt** : copie le texte de `PROMPT_TACHE_PLANIFIEE.md`

Clique ensuite sur **Run now** pour un premier réveil de test, puis regarde `carnet_de_bord.md` sur GitHub.

## Suivre le test
- **`carnet_de_bord.md`** : la page à lire. Performance vs SPY, positions, stratégie, derniers réveils, contrôle des montants de chaque ordre.
- **Telegram** : un récapitulatif à chaque réveil, et les demandes d'accord avec deux boutons.
- **`archives/AAAA/MM/<réveil>/`** : tout ce qu'ont vu et écrit les agents à chaque réveil (photo du marché, rapports Bull et Bear, décision, ordres, résultat des vérifications).
- **`data/trading.db`** : la base SQLite complète (ouvrable avec [DB Browser for SQLite](https://sqlitebrowser.org)).

## Limites à garder en tête
- **Quelques semaines ne prouvent rien.** Sur une courte période, l'écart avec le SPY est surtout du bruit. Il faut plusieurs mois, et regarder la baisse maximale autant que le rendement.
- **Données gratuites** : Alpaca donne le flux IEX, une petite partie des échanges. Les cours sont fiables, les volumes sont sous-estimés (les seuils de liquidité en tiennent compte).
- **Le réveil de 15h15** tombe avant l'ouverture de New York (15h30) : les ordres partent à l'ouverture, sur la base des prix de la veille.
- **Consommation** : chaque réveil utilise ton abonnement Claude (Bull et Bear tournent sur Sonnet pour limiter la dépense). Les compteurs sont dans `trading/config.py`.
- **Sécurité** : en papier, l'agent et le script partagent le même environnement. Pour de l'argent réel, il faudrait que seul un serveur séparé détienne les clés de trading. Ne passe pas ce dépôt en argent réel tel quel.

## Tests
```
python3 -m unittest discover -s tests -t .
```
Ils couvrent la vérification des ordres, un réveil complet avec un faux courtier (dont les accords et leur expiration), les résumés périodiques et le garde-fou. Aucune dépendance à installer : bibliothèque standard Python uniquement.
