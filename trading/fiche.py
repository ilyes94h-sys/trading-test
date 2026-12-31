"""Fiche d'un titre : tout ce qu'un agent peut vouloir savoir sur une action ou un ETF, en une commande.

Cours et variations (Alpaca), courbes sur 5 ans (mensuelle), un an (hebdo) et 20 dernières séances (Alpaca), ratios, avis
d'analystes et date des prochains résultats (Finnhub), comptes officiels (SEC EDGAR), actualités des 7 derniers jours (Alpaca News
et Finnhub). Chaque partie est facultative : une source en panne affiche « indisponible » sans
empêcher le reste.
"""
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from . import alpaca, data_sources

FICHE_YEARS = 5           # courbe mensuelle de la fiche (les positions détenues gardent 3 ans dans le contexte)
NEWS_PER_SOURCE = 5        # 5 par fil (Alpaca, Finnhub), 8 gardés : `news SYM` en donne plus
NEWS_MAX = 8
NEWS_SUMMARY_CHARS = 250   # 3 fiches restent sous la limite de sortie du terminal de Claude Code (~30 000 caractères)
_SEC_LOCK = threading.Lock()  # le cache des numéros SEC est un fichier : un seul accès à la fois


def _num(x: float) -> str:
    return f"{x:.4g}" if abs(x) < 10000 else f"{x:.0f}"


def _amount(v) -> str:
    if not isinstance(v, (int, float)):
        return str(v)
    if abs(v) >= 1e9:
        return f"{v / 1e9:.2f} Md"
    if abs(v) >= 1e6:
        return f"{v / 1e6:.1f} M"
    return _num(v)


def price_history(symbols: list[str], months: int = 36, weeks: int = 52, days: int = 20) -> dict:
    """Courbes en texte, trois niveaux de zoom : clôture de chaque mois (3 ans par défaut, 5 ans dans la fiche),
    de chaque semaine sur un an, et des dernières séances.

    {"SYM": {"mensuel": "...", "hebdo": "...", "seances": "..."}}. Si le marché est ouvert, le dernier point est la séance en cours."""
    symbols = sorted({s.upper() for s in symbols})
    if not symbols:
        return {}
    bars = alpaca.get_daily_bars(symbols, days=months * 22, calendar_days=months * 31 + 10)  # ~21 séances par mois
    out = {}
    for s in symbols:
        daily = []
        for b in bars.get(s) or []:
            try:
                daily.append((date.fromisoformat(str(b["t"])[:10]), float(b["c"])))
            except (KeyError, TypeError, ValueError):
                continue
        last_of_week: dict = {}
        for d, c in daily:
            last_of_week[d.isocalendar()[:2]] = (d, c)
        weekly = [last_of_week[k] for k in sorted(last_of_week)][-weeks:]
        last_of_month: dict = {}
        for d, c in daily:
            last_of_month[(d.year, d.month)] = (d, c)
        monthly = [last_of_month[k] for k in sorted(last_of_month)][-months:]
        recent = daily[-days:]
        out[s] = {
            "mensuel": (f"{len(monthly)} clôtures mensuelles de {monthly[0][0]:%m/%Y} à {monthly[-1][0]:%m/%Y} : "
                        + " ".join(_num(c) for _, c in monthly)) if len(monthly) >= 2 else "indisponible",
            "hebdo": (f"{len(weekly)} clôtures hebdo du {weekly[0][0]:%d/%m/%Y} au {weekly[-1][0]:%d/%m/%Y} : "
                      + " ".join(_num(c) for _, c in weekly)) if len(weekly) >= 2 else "indisponible",
            "seances": (f"{len(recent)} dernières séances du {recent[0][0]:%d/%m/%Y} au {recent[-1][0]:%d/%m/%Y} : "
                        + " ".join(_num(c) for _, c in recent)) if len(recent) >= 2 else "indisponible",
        }
    return out


def _px(x) -> str:
    return "n/d" if x is None else f"{x:.2f}"


def _pct(x) -> str:
    return "n/d" if x is None else f"{x:+.2f} %"


def _price_lines(sym: str, q: dict, asset: dict, hist: dict) -> list[str]:
    name = asset.get("name") or "nom inconnu"
    if not asset:
        status = "introuvable chez Alpaca"
    else:
        tradable = bool(asset.get("tradable")) and asset.get("status") == "active"
        status = ("négociable chez Alpaca" if tradable else "non négociable chez Alpaca") \
            + (", fractions possibles" if asset.get("fractionable") else ", actions entières seulement")
    lines = [f"═══ {sym} · {name} · {status} ═══"]
    if q.get("dernier") is None:
        lines.append("Cours : indisponible.")
    else:
        lines.append(
            f"Cours : {_px(q['dernier'])} $ (veille {_px(q.get('cloture_veille'))}) · "
            f"jour {_pct(q.get('var_jour_pct'))} · 5 séances {_pct(q.get('var_5j_pct'))} · 20 séances {_pct(q.get('var_20j_pct'))} · "
            f"plus haut / plus bas 20 séances : {_px(q.get('plus_haut_20j'))} / {_px(q.get('plus_bas_20j'))} · "
            f"volume moyen IEX 20 séances : {q.get('volume_moyen_iex_20j') or 'n/d'}")
    lines.append(f"Courbe sur {FICHE_YEARS} ans (clôture de chaque mois, de la plus ancienne à la plus récente) : {hist.get('mensuel', 'indisponible')}")
    lines.append(f"Courbe sur un an (clôture de chaque semaine, de la plus ancienne à la plus récente) : {hist.get('hebdo', 'indisponible')}")
    lines.append(f"Séances récentes (clôtures quotidiennes) : {hist.get('seances', 'indisponible')}")
    return lines


def _finnhub_lines(profile: dict) -> list[str]:
    ratios = profile.get("ratios")
    if isinstance(ratios, dict):
        ratio_text = " · ".join(f"{k.replace('_', ' ')} {v}" for k, v in ratios.items()) or "aucun (ETF ou titre non couvert)"
    else:
        ratio_text = str(ratios or "indisponible")
    lines = [f"Ratios (Finnhub) : {ratio_text}"]
    rec = profile.get("avis_analystes")
    if isinstance(rec, dict):
        lines.append(f"Avis des analystes (Finnhub, {rec.get('periode')}) : achat fort {rec.get('achat_fort')} · achat {rec.get('achat')} · "
                     f"conserver {rec.get('conserver')} · vente {rec.get('vente')} · vente forte {rec.get('vente_forte')}")
    elif rec:
        lines.append(f"Avis des analystes (Finnhub) : {rec}")
    else:
        lines.append("Avis des analystes (Finnhub) : aucun.")
    if "prochains_resultats" in profile:
        nxt = profile["prochains_resultats"]
        if isinstance(nxt, dict):
            extra = "".join(f" · {label} {_amount(nxt[k])}" for k, label in (("bpa_attendu", "BPA attendu"), ("ca_attendu", "CA attendu"))
                            if isinstance(nxt.get(k), (int, float)))
            n = nxt.get("dans_jours")
            when = "" if n is None else " (aujourd'hui)" if n == 0 else " (demain)" if n == 1 else f" (dans {n} jours)"
            lines.append(f"Prochains résultats (Finnhub) : {nxt.get('date')}{when}, {nxt.get('moment')}{extra}")
        elif nxt:
            lines.append(f"Prochains résultats (Finnhub) : {nxt}")
        else:
            lines.append(f"Prochains résultats (Finnhub) : aucune date annoncée dans les "
                         f"{data_sources.EARNINGS_HORIZON_DAYS} prochains jours.")
    return lines


def _sec_lines(fin: dict) -> list[str]:
    if fin.get("indisponible"):
        return [f"Comptes officiels (SEC EDGAR) : indisponible ({fin['indisponible']})."]
    lines = [f"Comptes officiels ({fin.get('_source', 'SEC EDGAR')}) :"]
    for key, series in fin.items():
        if key.startswith("_") or not isinstance(series, dict):
            continue
        parts = []
        if series.get("annuel"):
            parts.append("annuel " + " · ".join(f"{p} {_amount(v)}" for p, v in series["annuel"].items()))
        if series.get("trimestriel"):
            computed = series.get("calcule") or {}
            parts.append("trimestriel " + " · ".join(f"{p} {_amount(v)}{'*' if p in computed else ''}" for p, v in series["trimestriel"].items()))
        if parts:
            lines.append(f"- {key.replace('_', ' ')} : " + " | ".join(parts))
    if any(isinstance(v, dict) and v.get("calcule") for v in fin.values()):
        lines.append("  * trimestre calculé (l'exercice moins ses neuf premiers mois) : la SEC ne le reçoit pas séparément ; "
                     "approximatif si l'entreprise a changé de périmètre")
    if fin.get("_a_noter"):
        lines.append(f"- à noter : {fin['_a_noter']}")
    return lines if len(lines) > 1 else ["Comptes officiels (SEC EDGAR) : aucune donnée exploitable."]


def _news_lines(sym: str, res: dict) -> list[str]:
    arts = (res.get("articles") or [])[:NEWS_MAX]
    lines = [f"Actualités des 7 derniers jours ({len(arts)} article{'s' if len(arts) > 1 else ''} ; `news {sym}` pour en voir plus) :"]
    for a in arts:
        resume = (a.get("resume") or "")[:NEWS_SUMMARY_CHARS]
        lines.append(f"- {a.get('date', '')} · {a.get('source') or '?'} · {a.get('titre') or ''}"
                     + (f" — {resume}" if resume else "") + (f" — {a['lien']}" if a.get("lien") else ""))
    if res.get("indisponible"):
        lines.append("  (indisponible : " + ", ".join(f"{k} {v}" for k, v in res["indisponible"].items()) + ")")
    if not arts and not res.get("indisponible"):
        lines[0] = "Actualités des 7 derniers jours : aucune."
    return lines


def _safe(fn, *args, fallback):
    try:
        return fn(*args)
    except Exception as e:  # une source en panne ne doit jamais faire tomber la fiche
        return fallback(f"{type(e).__name__} : {str(e)[:120]}")


def _sec(sym: str) -> dict:
    with _SEC_LOCK:
        return data_sources.edgar_financials(sym)


def build(symbols: list[str], quotes: dict) -> str:
    """Texte de la fiche pour 1 à 3 symboles. `quotes` = résultat de cli.market_info(symbols).

    Les sources sont interrogées en parallèle : une fiche de 3 titres reste sous la minute."""
    jobs = {"hist": (lambda s: price_history(s, months=FICHE_YEARS * 12), (symbols,), lambda e: {})}
    for sym in symbols:
        jobs[("asset", sym)] = (alpaca.get_asset, (sym,), lambda e: {})
        jobs[("finnhub", sym)] = (data_sources.finnhub_profile, (sym,), lambda e: {"ratios": f"indisponible ({e})"})
        jobs[("sec", sym)] = (_sec, (sym,), lambda e: {"indisponible": e})
        jobs[("news", sym)] = (lambda s: data_sources.news_search([s], limit=NEWS_PER_SOURCE), (sym,),
                               lambda e: {"articles": [], "indisponible": {"actualites": e}})
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {k: pool.submit(_safe, fn, *args, fallback=fb) for k, (fn, args, fb) in jobs.items()}
        res = {k: f.result() for k, f in futures.items()}
    hist = res["hist"] or {}
    blocks = [data_sources.UNTRUSTED_NOTE]
    for sym in symbols:
        lines = _price_lines(sym, quotes.get(sym) or {}, res[("asset", sym)] or {}, hist.get(sym) or {})
        lines += _finnhub_lines(res[("finnhub", sym)] or {})
        lines += _sec_lines(res[("sec", sym)] or {})
        lines += _news_lines(sym, res[("news", sym)] or {})
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)
