"""Génère carnet_de_bord.md : la page à lire d'un coup d'œil sur GitHub."""
from __future__ import annotations

import json

from . import config, costs, memory, schedule

STATUS_FR = {
    "submitted": "envoyé", "filled": "exécuté", "partially_filled": "exécuté en partie", "canceled": "annulé",
    "expired_market": "non exécuté (fin de séance)", "rejected": "bloqué par le script", "pending_approval": "attend ton accord",
    "approval_expired": "accord expiré", "refused": "refusé par toi", "error": "erreur courtier", "pending": "en cours",
}


def write_carnet(conn) -> None:
    first = conn.execute("SELECT MIN(id) AS m FROM wakes").fetchone()["m"]
    since = memory.compute_metrics(conn, memory._wake_date(first), memory.paris_today()) if first else {}
    snap_path = config.WORK_DIR / "snapshot.json"
    snap = json.loads(snap_path.read_text()) if snap_path.exists() else {}
    strategy_path = config.MEMORY_DIR / "strategie.md"

    out = ["# Carnet de bord", "",
           f"_Mis à jour le {snap.get('horodatage_paris', '?')} (heure de Paris). Argent fictif : compte Alpaca papier._", "",
           "## Performance depuis le début", "", memory.metrics_text(since) if since else "Pas encore de données.", ""]

    today = memory.paris_today()
    proj = costs.projection_eur(conn, today)
    out += ["## 💶 Coût IA simulé (comme si les tokens étaient payés)", "",
            f"Ce mois-ci : **{proj['depense']} €** dépensés · objectif {proj['objectif']} €, plafond {proj['budget']} € · "
            f"moyenne {proj['moyenne_reveil']} € par réveil · projection fin de mois **{proj['projection']} €**"
            + (" ⚠️ au-dessus de l'objectif, les recherches vont se resserrer" if proj["projection"] > proj["objectif"] else ""), ""]
    if proj.get("gemini_mois"):
        out += [f"Bull et Bear sur Gemini (facture Google réelle, **hors budget** ci-dessus, plafonnée par le solde prépayé) : "
                f"**{proj['gemini_mois']} €** ce mois-ci.", ""]
    lo, hi = costs.month_bounds(today)
    rows = conn.execute(
        "SELECT agent, MAX(model) AS model, SUM(CAST(cost_usd AS REAL)) AS c, SUM(web_searches) AS s, "
        "SUM(input_tokens + cache_write_tokens + cache_read_tokens) AS tin, SUM(output_tokens) AS tout "
        "FROM api_costs WHERE wake_id >= ? AND wake_id < ? GROUP BY agent ORDER BY c DESC", (lo, hi)).fetchall()
    if rows:
        out += ["| Agent | Modèle | Coût du mois | Tokens lus | Tokens écrits | Recherches |", "|---|---|---:|---:|---:|---:|"]
        out += [f"| {r['agent'].replace(costs.GEMINI_SUFFIX, ' (Gemini hors budget)')} | {r['model']} | {costs.eur(r['c'])} € | {r['tin']:,} | {r['tout']:,} | {r['s']} |"
                .replace(",", " ") for r in rows]
        out.append("")
    budget_path = config.WORK_DIR / "budget.json"
    if budget_path.exists():
        b = json.loads(budget_path.read_text())
        out += [f"Budget appliqué au dernier réveil : mode {b['mode']}, {b['recherches_par_analyste']} recherches et "
                f"{b['lectures_par_analyste']} lectures par analyste, réserve {b.get('reserve_reveil', 0)}.", ""]
    grants = conn.execute("SELECT key, value FROM kv WHERE key >= ? AND key < ? ORDER BY key DESC",
                          (f"reserve:{lo}", f"reserve:{hi}")).fetchall()
    if grants:
        out += ["Réserve de recherches utilisée ce mois-ci :", ""]
        out += [f"- {r['key'][8:]} · {g['agent']} : +{g['accorde']} ({g['raison']})"
                for r in grants for g in json.loads(r["value"])]
        out.append("")

    alarms = conn.execute("SELECT key, value FROM kv WHERE key LIKE 'alarme:%' ORDER BY key DESC LIMIT 5").fetchall()
    if alarms:
        out[4:4] = ["## 🚨 Alarme intégrité", ""] + [f"- {r['key'][7:]} : {r['value']}" for r in alarms] + [""]

    pending = conn.execute("SELECT * FROM orders WHERE status='pending_approval' ORDER BY id").fetchall()
    if pending:
        out += ["## ⏳ En attente de ton accord", ""]
        out += [f"- **{p['approval_code']}** : {p['side']} {p['qty']} {p['symbol']} à {p['limit_price']} $ "
                f"({float(p['order_value']):.0f} $). Réponds sur Telegram, ou ajoute `OUI {p['approval_code']}` "
                f"dans `data/approbations_manuelles.txt`." for p in pending]
        out.append("")

    out += ["## Positions", ""]
    if snap.get("positions"):
        out += ["| Titre | Quantité | Prix moyen | Cours | Poids | +/- latente |", "|---|---:|---:|---:|---:|---:|"]
        out += [f"| {p['symbole']} | {p['quantite']:g} | {p['prix_moyen']:.2f} | {p['prix_actuel']:.2f} | "
                f"{p['poids_pct']} % | {p['pv_latente_pct']:+.2f} % |" for p in snap["positions"]]
    else:
        out.append("Aucune position (100 % cash).")
    acc = snap.get("compte", {})
    out += ["", f"Valeur totale : **{acc.get('valeur_totale')} $** · cash : {acc.get('cash')} $", ""]

    out += ["## Stratégie active", "", strategy_path.read_text().strip() if strategy_path.exists() else "_Aucune._", ""]
    changes = conn.execute("SELECT key, value FROM kv WHERE key LIKE 'strategie:%' ORDER BY key DESC LIMIT 15").fetchall()
    out += ["## 🧭 Écarts et changements de stratégie (justifiés par l'Arbitre)", ""]
    out += [f"- {r['key'][10:]} · {n}" for r in changes for n in json.loads(r["value"])] or ["_Aucun pour l'instant._"]
    out.append("")

    out += ["## Derniers réveils", ""]
    for w in conn.execute("SELECT id, decision_summary FROM wakes WHERE decision_summary IS NOT NULL "
                          "AND decision_summary NOT LIKE ? ORDER BY id DESC LIMIT 6", (schedule.NO_AGENTS_PREFIX + "%",)):
        out += [f"### {w['id']}", "", w["decision_summary"], ""]

    out += ["## Derniers ordres (contrôle des montants)", "",
            "| Réveil | Sens | Qté | Titre | Prix limite | Montant | Statut | Motif |", "|---|---|---:|---|---:|---:|---|---|"]
    for o in conn.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 15"):
        value = f"{float(o['order_value']):.2f}" if o["order_value"] not in (None, "", "0") else "-"
        out.append(f"| {o['wake_id']} | {o['side']} | {o['qty']} | {o['symbol']} | {o['limit_price']} | {value} | "
                   f"{STATUS_FR.get(o['status'], o['status'])} | {(o['reason'] or '').replace('|', '/')[:80]} |")

    out += ["", "## Mémoire périodique", "", memory.build_hierarchical_memory(conn), ""]
    config.CARNET_PATH.write_text("\n".join(out))
