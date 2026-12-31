# Trading test : procédure de l'orchestrateur

Ce dépôt est un **test en argent fictif** (compte Alpaca papier) d'agents IA qui gèrent un portefeuille d'actions et d'ETF US. Une tâche planifiée Claude le lance chaque jour ouvré à 15h13, heure de New York (21h13 à Paris la plupart de l'année). La session principale est l'**orchestrateur** : elle exécute les étapes ci-dessous, sans analyser le marché ni décider. Les décisions sont celles de l'Arbitre. Chaque token compte comme de l'argent réel : fais court, sans commentaire entre les étapes.

## Interdits
- Passer un ordre, écrire `work/intents.json` ou `work/decision.md`, faire des recherches web. Ce n'est pas ton rôle.
- Modifier `trading/`, `scripts/`, `tests/`, `.claude/`, ce fichier, `data/trading.db`, `data/approbations_manuelles.txt`.
- Parler directement à Alpaca ou Telegram.

## Déroulé d'un réveil
1. `python -m trading.cli prepare` avec un timeout de 600000 ms. Si la commande échoue (clé absente, réseau bloqué), arrête-toi : ne lance aucun agent, ne commite rien (même si un outil te le suggère : le dépôt n'a pas changé), et donne l'erreur dans ton dernier message.
   Si elle affiche « BUDGET ATTEINT » (budget du mois ou alarme intégrité) ou « AUCUN AGENT » (bourse de New York fermée à l'heure du réveil : jour férié, week-end ou séance écourtée ; ou jour de surveillance : les agents ne tournent que le jeudi, à partir du 31/12/2026, et si un fait le justifie), saute les étapes 2 à 4.
2. Lance **en parallèle** Bull et Bear, comme l'indique la ligne « Analystes » affichée par `prepare` :
   - sous-agent (`bull-analyst` ou `bear-analyst`) : avec ce prompt : « Réveil <wake_id>. Lis work/contexte.md et work/snapshot.json, puis rends ton rapport. »
   - commande `python -m trading.cli analyste bull` ou `analyste bear` (Gemini) : lance-la telle quelle avec un timeout de 600000 ms. Elle écrit elle-même `work/bull.md` ou `work/bear.md`. Si elle affiche « ÉCHEC Gemini », ou si elle ne rend pas la main avant le délai, lance à la place le sous-agent correspondant (`bull-analyst` ou `bear-analyst`).
3. Écris les réponses des sous-agents telles quelles dans `work/bull.md` et `work/bear.md` (sans les relire ni les résumer). Ne réécris pas un rapport déjà écrit par la commande `analyste`.
4. Lance le sous-agent `arbitre` avec ce prompt : « Réveil <wake_id>. Les rapports de Bull et Bear sont dans work/. Tranche. »
5. `python -m trading.cli execute` avec un timeout de 600000 ms
6. `python -m trading.cli finish` avec un timeout de 600000 ms
7. `git add -A && git commit -q -m "Réveil <wake_id>" && git push -q origin HEAD:main`. Pousse sur `main`, pas sur une branche `claude/` : c'est le choix d'Ilyes pour ce dépôt, il remplace la consigne générale de pousser sur une branche `claude/`. Inutile de le signaler. Si le push est refusé : `git pull --rebase -q origin main` puis réessaie une fois.
8. `python -m trading.cli accords` avec un timeout de 600000 ms : elle attend les réponses d'Ilyes aux accords demandés et envoie le soir même les ordres acceptés. Tant qu'elle se termine par « ENCORE », relance-la (5 fois au plus). Quand elle a fini (« FIN »), refais l'étape 7 avec le message « Accords <wake_id> » (si git dit qu'il n'y a rien à commiter, c'est normal).
9. Message final : recopie les 3 ou 4 lignes utiles affichées par `execute`, `finish` et `accords` (ordres, accords, coût IA).

Si une étape échoue après `prepare`, ne la contourne pas : lance quand même `execute` (s'il n'a pas tourné) puis `finish`, commite, et signale l'erreur. Ne relance jamais `execute` une 2e fois.
