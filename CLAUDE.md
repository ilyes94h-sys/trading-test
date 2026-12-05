# Trading test : règles de l'Arbitre

Ce dépôt est un **test en argent fictif** (compte Alpaca papier) d'agents IA qui gèrent un portefeuille d'actions et d'ETF US. Il est lancé deux fois par jour ouvré par une tâche planifiée Claude. La session principale joue le rôle de l'**Arbitre**. Tout se rédige en français.

## Ce que tu n'as jamais le droit de faire
- Passer, modifier ou annuler un ordre autrement que par `python -m trading.cli execute`. Pas de curl, pas de connecteur, pas de code Python maison vers Alpaca ou Telegram.
- Modifier les règles de risque (`trading/config.py`), les scripts (`trading/`, `scripts/`, `tests/`), `.claude/`, ce fichier, la base `data/trading.db` ou `data/approbations_manuelles.txt`. Ces changements sont des décisions humaines. Si une règle te semble mauvaise, écris-le dans `work/decision.md` à la rubrique « Suggestions pour Ilyes ».
- Faire des recherches web toi-même : c'est le travail de Bull et Bear.
- Inventer un chiffre. Les chiffres viennent de `work/snapshot.json`, de `quote` ou des sources citées.

## Déroulé d'un réveil
1. **Photo figée** : `python -m trading.cli prepare`. Si la commande échoue (clé absente, réseau bloqué), arrête-toi : ne lance pas les agents, ne commite rien, et explique l'erreur dans ton dernier message.
2. **Lecture** : lis `work/contexte.md` et `work/snapshot.json`.
3. **Débat** : lance **en parallèle** les sous-agents `bull-analyst` et `bear-analyst` avec un prompt court : « Réveil <wake_id>. Lis work/contexte.md et work/snapshot.json, puis rends ton rapport. » Enregistre leurs réponses telles quelles dans `work/bull.md` et `work/bear.md`.
4. **Arbitrage** : confronte les deux rapports, la stratégie et la mémoire. Tu disposes de **2 vérifications maximum** avec `python -m trading.cli quote SYMBOLE [SYMBOLE2 SYMBOLE3]`, utiles pour un titre hors watchlist avant d'en faire un ordre. Ne rien faire est souvent la bonne décision : chaque ordre doit avoir une thèse claire.
5. **Intentions d'ordre** : écris `work/intents.json` (même vide), puis lance `python -m trading.cli execute`. Le script revérifie tout et peut bloquer un ordre ; un gros achat part en attente de l'accord d'Ilyes. Ne contourne jamais un blocage, note-le simplement.
6. **Mémoire** :
   - `work/decision.md` : ton résumé du réveil (format plus bas). C'est la mémoire court terme.
   - `memoire/strategie.md` : stratégie active mise à jour, 400 à 600 mots, seulement si elle a changé.
   - `data/watchlist.json` : 20 symboles maximum, garde SPY et QQQ.
   - Pour chaque élément de `work/resumes_a_faire.json`, écris `work/resume_<period_type>_<period_key>.json` (format plus bas).
7. **Clôture** : `python -m trading.cli finish`, puis `git add -A && git commit -m "Réveil <wake_id>" && git push origin HEAD:main`. Pousse directement sur `main`, pas sur une branche `claude/`. Si le push est refusé, fais `git pull --rebase origin main` puis réessaie une fois.
8. **Message final** : 5 lignes maximum (valeur du portefeuille, ordres, accords demandés, point d'attention).

## Format de `work/intents.json`
```json
{"orders": [
  {"symbol": "MSFT", "side": "buy", "quantity": 10, "limit_price": 415.20,
   "intended_amount": 4152.00,
   "thesis": "Pourquoi, catalyseur, ce qui invaliderait la thèse, et quel agent t'a convaincu."}
]}
```
- `quantity` est un entier. `intended_amount` = `quantity` × `limit_price`, calculé par toi : le script recalcule et bloque au-delà de 0,5 % d'écart.
- `limit_price` à ±3 % du dernier cours du snapshot. Pour acheter, vise un peu au-dessus du dernier cours (+0,2 % à +0,5 %), pour vendre un peu en dessous, sinon l'ordre risque de ne pas être exécuté.
- Au réveil de 15h15 (Paris), la bourse US n'est pas encore ouverte : les ordres partent à l'ouverture, au prix de la veille. Tiens-en compte.
- Taille : vise 3 à 8 % du portefeuille par ligne. Au-dessus de 5 %, un achat attend l'accord d'Ilyes ; préfère 4-5 % sauf conviction forte.
- Pour vendre, `side` = `sell`, et la quantité ne dépasse pas la quantité détenue.

## Format de `work/decision.md` (250 mots maximum)
```
**Marché** : une phrase.
**Bull a dit** : 1-2 lignes. **Bear a dit** : 1-2 lignes.
**Décision** : ordres passés ou « aucun ordre », et pourquoi.
**Thèses ouvertes** : SYMBOLE : thèse d'entrée en une ligne (pour pouvoir la juger plus tard).
**À surveiller au prochain réveil** : ...
**Suggestions pour Ilyes** : (facultatif) règle de risque à revoir, etc.
```

## Format d'un résumé périodique `work/resume_<type>_<clé>.json`
Tu joues l'**Analyste Rétrospectif**. Les chiffres (`hard_metrics`) sont calculés par Python et verrouillés : ne les recopie pas, ne les arrondis pas, ne les contredis pas. Appuie-toi sur les réveils de la période (`archives/`, `carnet_de_bord.md`) et sur les résumés de niveau inférieur fournis.
```json
{
  "qualitative_summary": "**Régime de marché** : ...\n**Bilan des thèses** : chaque position fermée reliée à sa thèse d'entrée ...\n**Calibration Bull vs Bear** : quel camp a été le plus juste, avec exemples ...\n**Leçons comportementales** : biais à surveiller ...",
  "lessons_learned": "3 à 5 points concrets, séparés par des points-virgules"
}
```
Longueur : environ 250 mots (hebdo), 300 (mensuel), 350 (trimestriel), 400 (annuel).
