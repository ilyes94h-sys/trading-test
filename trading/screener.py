"""Screener : trier et filtrer un large univers de titres US sur les cours.

Univers : les actions des indices S&P 500, S&P 400 (moyennes capitalisations) et S&P 600 (petites),
avec leur secteur GICS, environ 75 grandes valeurs étrangères cotées aux États-Unis (Europe, Asie, Amériques), plus une liste d'ETF de toutes les classes d'actifs (indices, secteurs,
obligations, matières premières, international, crypto...).
- La composition des indices vient de Wikipedia, relue au plus une fois par mois et gardée dans
  data/univers.json (si Wikipedia ne répond pas, la dernière version gardée sert).
- Les cours viennent d'Alpaca (flux IEX, clôtures ajustées). Ils sont calculés une fois par réveil
  (pendant `prepare`) et gardés dans work/screener.json : chaque appel des agents ne coûte que la lecture.
Pas de ratios (PER...) : les sources gratuites n'en donnent pas en masse. Pour un titre repéré, les
agents ouvrent ensuite sa `fiche`.
"""
from __future__ import annotations

import json
import math
import re
import urllib.request
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

from . import alpaca, config

UNIVERSE_MAX_AGE_DAYS = 30
WIKI_PAGES = {
    "sp500": "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies",
    "sp400": "https://en.wikipedia.org/wiki/List_of_S%26P_400_companies",
    "sp600": "https://en.wikipedia.org/wiki/List_of_S%26P_600_companies",
}
SECTORS = {
    "information technology": "tech", "health care": "sante", "financials": "finance", "industrials": "industrie",
    "consumer discretionary": "conso_discretionnaire", "consumer staples": "conso_base", "energy": "energie",
    "materials": "materiaux", "utilities": "services_publics", "real estate": "immobilier",
    "communication services": "communication",
}
# ETF suivis par le screener, par catégorie (pas d'ETF à effet de levier ni inversés).
ETFS = {
    "indices": {"SPY": "S&P 500", "VOO": "S&P 500 Vanguard", "IVV": "S&P 500 iShares", "VTI": "Marché US total",
                "ITOT": "Marché US total iShares", "QQQ": "Nasdaq 100", "DIA": "Dow Jones", "RSP": "S&P 500 équipondéré",
                "MDY": "S&P 400 moyennes cap.", "IJR": "S&P 600 petites cap.", "IWM": "Russell 2000", "VT": "Monde entier"},
    "facteurs": {"SCHD": "Dividendes US", "VIG": "Dividendes croissants", "MTUM": "Momentum", "QUAL": "Qualité",
                 "USMV": "Faible volatilité", "VLUE": "Value", "VUG": "Croissance", "VTV": "Value Vanguard"},
    "secteurs": {"XLK": "Tech", "XLC": "Communication", "XLY": "Conso. discrétionnaire", "XLP": "Conso. de base",
                 "XLE": "Énergie", "XLF": "Finance", "XLV": "Santé", "XLI": "Industrie", "XLB": "Matériaux",
                 "XLU": "Services publics", "XLRE": "Immobilier", "VNQ": "Immobilier Vanguard", "SMH": "Semi-conducteurs",
                 "SOXX": "Semi-conducteurs iShares", "IGV": "Logiciels", "XBI": "Biotech", "IBB": "Biotech Nasdaq",
                 "KRE": "Banques régionales", "ITB": "Construction de logements", "XHB": "Habitat", "ITA": "Défense et aérospatial",
                 "XOP": "Pétrole et gaz exploration", "OIH": "Services pétroliers", "XME": "Métaux et mines", "JETS": "Compagnies aériennes"},
    "thematiques": {"TAN": "Solaire", "ICLN": "Énergie propre", "LIT": "Lithium et batteries", "URA": "Uranium",
                    "ARKK": "Innovation ARK", "BOTZ": "Robotique et IA", "CIBR": "Cybersécurité", "PAVE": "Infrastructures US"},
    "obligations": {"TLT": "Trésor US 20 ans et +", "IEF": "Trésor US 7-10 ans", "SHY": "Trésor US 1-3 ans",
                    "SGOV": "Bons du Trésor 0-3 mois", "BIL": "Bons du Trésor 1-3 mois", "SHV": "Trésor US moins d'un an", "TIP": "Trésor indexé inflation",
                    "AGG": "Obligations US agrégées", "BND": "Obligations US totales", "LQD": "Entreprises qualité",
                    "VCIT": "Entreprises moyen terme", "HYG": "Haut rendement", "JNK": "Haut rendement SPDR",
                    "MUB": "Municipales", "EMB": "Émergents en dollars"},
    "matieres_premieres": {"GLD": "Or", "IAU": "Or iShares", "SLV": "Argent", "GDX": "Mines d'or", "GDXJ": "Mines d'or juniors",
                           "USO": "Pétrole", "UNG": "Gaz naturel", "CPER": "Cuivre", "DBC": "Matières premières diversifiées",
                           "PDBC": "Matières premières (sans K-1)", "DBA": "Agriculture"},
    "international": {"EFA": "Pays développés hors US", "VEA": "Développés Vanguard", "EEM": "Émergents", "VWO": "Émergents Vanguard",
                      "ACWX": "Monde hors US", "EWJ": "Japon", "EWG": "Allemagne", "EWU": "Royaume-Uni", "EWQ": "France",
                      "FXI": "Chine grandes cap.", "MCHI": "Chine", "KWEB": "Internet chinois", "INDA": "Inde", "EWZ": "Brésil",
                      "EWT": "Taïwan", "EWY": "Corée du Sud", "EWC": "Canada", "EWW": "Mexique"},
    "crypto": {"IBIT": "Bitcoin iShares", "FBTC": "Bitcoin Fidelity", "ETHA": "Ethereum iShares"},
}
# Grandes valeurs étrangères cotées sur une bourse américaine (ADR ou cotation directe), achetables chez Alpaca.
# Les titres seulement cotés hors bourse (OTC : LVMH, L'Oréal, Nestlé, Roche, Siemens...) ne le sont pas.
FOREIGN = {
    # Europe
    "ASML": ("ASML", "tech", "pays_bas"), "SAP": ("SAP", "tech", "allemagne"), "ARM": ("Arm Holdings", "tech", "royaume_uni"),
    "STM": ("STMicroelectronics", "tech", "suisse"), "ERIC": ("Ericsson", "tech", "suede"), "NOK": ("Nokia", "tech", "finlande"),
    "LOGI": ("Logitech", "tech", "suisse"), "NVO": ("Novo Nordisk", "sante", "danemark"), "AZN": ("AstraZeneca", "sante", "royaume_uni"),
    "GSK": ("GSK", "sante", "royaume_uni"), "SNY": ("Sanofi", "sante", "france"), "NVS": ("Novartis", "sante", "suisse"),
    "ALC": ("Alcon", "sante", "suisse"), "PHG": ("Philips", "sante", "pays_bas"), "ARGX": ("argenx", "sante", "belgique"),
    "SHEL": ("Shell", "energie", "royaume_uni"), "BP": ("BP", "energie", "royaume_uni"), "TTE": ("TotalEnergies", "energie", "france"),
    "EQNR": ("Equinor", "energie", "norvege"), "E": ("Eni", "energie", "italie"), "TS": ("Tenaris", "energie", "italie"),
    "UL": ("Unilever", "conso_base", "royaume_uni"), "DEO": ("Diageo", "conso_base", "royaume_uni"),
    "BTI": ("British American Tobacco", "conso_base", "royaume_uni"), "BUD": ("AB InBev", "conso_base", "belgique"),
    "CCEP": ("Coca-Cola Europacific", "conso_base", "royaume_uni"), "HSBC": ("HSBC", "finance", "royaume_uni"),
    "BCS": ("Barclays", "finance", "royaume_uni"), "LYG": ("Lloyds", "finance", "royaume_uni"), "SAN": ("Banco Santander", "finance", "espagne"),
    "BBVA": ("BBVA", "finance", "espagne"), "ING": ("ING", "finance", "pays_bas"), "UBS": ("UBS", "finance", "suisse"),
    "RELX": ("RELX", "industrie", "royaume_uni"), "RIO": ("Rio Tinto", "materiaux", "royaume_uni"),
    "STLA": ("Stellantis", "conso_discretionnaire", "pays_bas"), "RACE": ("Ferrari", "conso_discretionnaire", "italie"),
    "SPOT": ("Spotify", "communication", "suede"), "VOD": ("Vodafone", "communication", "royaume_uni"),
    "TEF": ("Telefonica", "communication", "espagne"), "NGG": ("National Grid", "services_publics", "royaume_uni"),
    # Asie et Océanie
    "TSM": ("TSMC", "tech", "taiwan"), "INFY": ("Infosys", "tech", "inde"), "SONY": ("Sony", "conso_discretionnaire", "japon"),
    "TM": ("Toyota", "conso_discretionnaire", "japon"), "HMC": ("Honda", "conso_discretionnaire", "japon"),
    "MUFG": ("Mitsubishi UFJ", "finance", "japon"), "SMFG": ("Sumitomo Mitsui", "finance", "japon"),
    "BABA": ("Alibaba", "conso_discretionnaire", "chine"), "PDD": ("PDD (Temu)", "conso_discretionnaire", "chine"),
    "JD": ("JD.com", "conso_discretionnaire", "chine"), "TCOM": ("Trip.com", "conso_discretionnaire", "chine"),
    "BIDU": ("Baidu", "communication", "chine"), "NTES": ("NetEase", "communication", "chine"),
    "IBN": ("ICICI Bank", "finance", "inde"), "HDB": ("HDFC Bank", "finance", "inde"), "SE": ("Sea Ltd", "conso_discretionnaire", "singapour"),
    "BHP": ("BHP", "materiaux", "australie"), "TEVA": ("Teva", "sante", "israel"), "CHKP": ("Check Point", "tech", "israel"),
    # Amériques
    "SHOP": ("Shopify", "tech", "canada"), "RY": ("Royal Bank of Canada", "finance", "canada"), "TD": ("Toronto-Dominion", "finance", "canada"),
    "BN": ("Brookfield", "finance", "canada"), "ENB": ("Enbridge", "energie", "canada"), "CNQ": ("Canadian Natural", "energie", "canada"),
    "CP": ("Canadian Pacific Kansas City", "industrie", "canada"), "CNI": ("Canadian National", "industrie", "canada"),
    "MELI": ("MercadoLibre", "conso_discretionnaire", "argentine"), "NU": ("Nu Holdings", "finance", "bresil"),
    "VALE": ("Vale", "materiaux", "bresil"), "PBR": ("Petrobras", "energie", "bresil"), "ITUB": ("Itau Unibanco", "finance", "bresil"),
}
REGIONS = {
    "europe": {"pays_bas", "allemagne", "royaume_uni", "suisse", "suede", "finlande", "danemark", "france", "belgique",
               "norvege", "italie", "espagne"},
    "asie": {"taiwan", "inde", "japon", "chine", "singapour", "australie", "israel"},
    "ameriques": {"canada", "argentine", "bresil", "etats_unis"},
}
METRICS = {  # clé : description (toutes en %, sauf prix et volume)
    "prix": "dernier cours ($)", "jour": "variation du jour", "5j": "variation 5 séances", "20j": "variation 20 séances",
    "3m": "variation 3 mois", "6m": "variation 6 mois", "1a": "variation 1 an", "ytd": "depuis le 1er janvier",
    "haut52": "écart au plus haut 52 semaines (≤ 0)", "bas52": "écart au plus bas 52 semaines (≥ 0)",
    "vol20": "volatilité annualisée sur 20 séances", "volume": "volume moyen 20 séances, en milliers de $ (flux IEX : partiel)",
}
DEFAULTS = {"type": "tout", "tri": "20j", "sens": "haut", "n": "15"}
MAX_ROWS = 30
SYNTAX = ("Syntaxe : python -m trading.cli screener [clé=valeur ...]. Clés : type=actions|etf|tout ; "
          f"indice=sp500,sp400,sp600,etranger ; secteur={','.join(sorted(set(SECTORS.values())))} ; "
          f"categorie={','.join(ETFS)} ; pays=france,japon... ; region={','.join(REGIONS)} ; nom=texte ; tri={'|'.join(METRICS)} ; sens=haut|bas ; n=1-{MAX_ROWS} ; "
          "<mesure>_min=X et <mesure>_max=X pour chaque mesure (ex. 20j_max=-10 haut52_max=-25 prix_min=10).")
ARG_RE = re.compile(r"^([a-z0-9_]+)=([A-Za-z0-9_.,\-]{1,60})$")


# --- Univers ------------------------------------------------------------------------------------
class _Tables(HTMLParser):
    """Lit les tableaux d'une page HTML : liste de tableaux, chacun liste de lignes de cellules (texte)."""

    def __init__(self):
        super().__init__()
        self.tables: list[list[list[str]]] = []
        self._depth = 0
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self._depth += 1
            if self._depth == 1:
                self.tables.append([])
        elif self._depth == 1 and tag == "tr":
            self._row = []
        elif self._depth == 1 and tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag):
        if tag == "table":
            self._depth = max(0, self._depth - 1)
        elif self._depth == 1 and tag in ("td", "th") and self._row is not None and self._cell is not None:
            self._row.append(" ".join(re.sub(r"\[\d+\]", "", "".join(self._cell)).split()))
            self._cell = None
        elif self._depth == 1 and tag == "tr" and self._row is not None:
            if self._row:
                self.tables[-1].append(self._row)
            self._row = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)


def parse_constituents(html: str) -> dict[str, dict]:
    """Composants d'un indice depuis une page Wikipedia : {symbole: {nom, secteur}}."""
    p = _Tables()
    p.feed(html)
    for table in p.tables:
        if not table:
            continue
        head = [h.lower() for h in table[0]]
        sym = next((i for i, h in enumerate(head) if h in ("symbol", "ticker", "ticker symbol")), None)
        name = next((i for i, h in enumerate(head) if h in ("security", "company")), None)
        sect = next((i for i, h in enumerate(head) if "sector" in h), None)
        if sym is None or sect is None:
            continue
        out = {}
        for row in table[1:]:
            if len(row) <= max(sym, sect, name or 0):
                continue
            s = row[sym].strip().upper().replace("-", ".")
            if re.fullmatch(r"[A-Z]{1,5}(\.[A-Z])?", s):
                out[s] = {"nom": row[name] if name is not None else s,
                          "secteur": SECTORS.get(row[sect].strip().lower(), "autre")}
        if len(out) >= 50:
            return out
    return {}


def _fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "trading-test-screener/1.0 (paper trading research)"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8", errors="replace")


def universe_path() -> Path:
    return config.DATA_DIR / "univers.json"


def load_universe(today: date | None = None) -> tuple[dict, str]:
    """Actions de l'univers {symbole: {nom, secteur, indice}} et une note sur leur fraîcheur."""
    today = today or date.today()
    UNIVERSE_PATH = universe_path()
    saved = json.loads(UNIVERSE_PATH.read_text()) if UNIVERSE_PATH.exists() else {}
    try:
        fresh = (today - date.fromisoformat(saved.get("maj", "2000-01-01"))).days < UNIVERSE_MAX_AGE_DAYS
    except ValueError:
        fresh = False
    if saved.get("titres") and fresh:
        return saved["titres"], f"composition des indices du {saved['maj']}"
    stocks: dict[str, dict] = {}
    failed = []
    for index, url in WIKI_PAGES.items():
        try:
            rows = parse_constituents(_fetch(url))
        except Exception:  # réseau, page changée : on garde l'ancienne version
            rows = {}
        if not rows:
            failed.append(index)
        for s, info in rows.items():
            stocks.setdefault(s, {**info, "indice": index})
    if failed and saved.get("titres"):
        return saved["titres"], f"composition des indices du {saved.get('maj')} (mise à jour impossible : {', '.join(failed)})"
    if stocks:
        UNIVERSE_PATH.parent.mkdir(parents=True, exist_ok=True)
        UNIVERSE_PATH.write_text(json.dumps({"maj": today.isoformat(), "source": "Wikipedia (listes S&P 500, 400, 600)",
                                             "titres": stocks}, ensure_ascii=False, indent=0, sort_keys=True))
        note = f"composition des indices du {today.isoformat()}"
        return stocks, note + (f" ({', '.join(failed)} indisponible)" if failed else "")
    return {}, "composition des indices indisponible : seuls les ETF sont analysés"


SECTOR_LABELS = {"sante": "santé", "energie": "énergie", "materiaux": "matériaux", "conso_discretionnaire": "conso. discrétionnaire",
                 "conso_base": "conso. de base"}


def category(symbol: str) -> str:
    """Type d'un titre détenu, pour le tableau du portefeuille : secteur d'une action (liste gardée dans
    data/univers.json, sans appel réseau) ou catégorie d'un ETF connu. « autre » si le titre est inconnu."""
    if symbol in config.MONEY_MARKET_ETFS:
        return "monétaire"
    if symbol in config.BROAD_ETFS:
        return "ETF indice large"
    for cat, items in ETFS.items():
        if symbol in items:
            return f"ETF {cat.replace('_', ' ')} ({items[symbol]})"
    if symbol in FOREIGN:
        sector = FOREIGN[symbol][1]
        return SECTOR_LABELS.get(sector, sector.replace("_", " "))
    try:
        saved = json.loads(universe_path().read_text()).get("titres", {})
    except (OSError, ValueError):
        saved = {}
    sector = (saved.get(symbol) or {}).get("secteur")
    return SECTOR_LABELS.get(sector, sector.replace("_", " ")) if sector else "autre"


# --- Calcul des mesures -------------------------------------------------------------------------
def metrics(price: float | None, bars: list[dict], year: int) -> dict:
    """Mesures d'un titre à partir de ses barres journalières (anciennes d'abord) et du dernier cours."""
    closes = [float(b["c"]) for b in bars if b.get("c")]
    if not closes:
        return {}
    price = price or closes[-1]

    def chg(n):
        if len(closes) > n and closes[-n - 1]:
            return round((price / closes[-n - 1] - 1) * 100, 1)
        return None
    prev_year = [float(b["c"]) for b in bars if str(b.get("t", ""))[:4] == str(year - 1)]
    last52 = bars[-252:]
    high = max(float(b.get("h") or b["c"]) for b in last52)
    low = min(float(b.get("l") or b["c"]) for b in last52)
    rets = [math.log(closes[i] / closes[i - 1]) for i in range(max(1, len(closes) - 20), len(closes)) if closes[i - 1] > 0]
    vol = None
    if len(rets) >= 10:
        mean = sum(rets) / len(rets)
        vol = round(math.sqrt(sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)) * math.sqrt(252) * 100, 1)
    vols = [float(b.get("v") or 0) * float(b["c"]) for b in bars[-20:]]
    return {
        "prix": round(price, 2), "jour": chg(1), "5j": chg(5), "20j": chg(20), "3m": chg(63), "6m": chg(126),
        "1a": chg(252) if len(closes) > 252 else None,
        "ytd": round((price / prev_year[-1] - 1) * 100, 1) if prev_year and prev_year[-1] else None,
        "haut52": round((price / high - 1) * 100, 1) if high else None,
        "bas52": round((price / low - 1) * 100, 1) if low else None,
        "vol20": vol, "volume": round(sum(vols) / len(vols) / 1000) if vols else None,
    }


def _fetch_prices(part: list[str]) -> tuple[dict, dict, list]:
    """Cours d'un lot ; si Alpaca refuse le lot (un symbole disparu), on le coupe en deux pour ne perdre que le fautif."""
    try:
        return alpaca.get_snapshots(part), alpaca.get_daily_bars(part, days=260, calendar_days=380), []
    except Exception as e:
        # couper n'a de sens que si un symbole est refusé ; en cas de panne, ce serait des centaines d'appels pour rien
        if len(part) == 1 or not (isinstance(e, alpaca.AlpacaError) and re.search(r"HTTP 4(?!29)\d\d", str(e))):
            return {}, {}, part
        half = len(part) // 2
        s1, b1, l1 = _fetch_prices(part[:half])
        s2, b2, l2 = _fetch_prices(part[half:])
        return {**s1, **s2}, {**b1, **b2}, l1 + l2


def build_cache(work_dir: Path, today: date | None = None, chunk: int = 100) -> str:
    """Calcule les mesures de tout l'univers et les garde dans work/screener.json. Renvoie un résumé."""
    today = today or date.today()
    stocks, note = load_universe(today)
    rows: dict[str, dict] = {s: {"type": "actions", "nom": i["nom"], "secteur": i["secteur"], "indice": i["indice"],
                                 "pays": "etats_unis"} for s, i in stocks.items()}
    for s, (n, sect, country) in FOREIGN.items():
        rows.setdefault(s, {"type": "actions", "nom": n, "secteur": sect, "indice": "etranger", "pays": country})
    for cat, items in ETFS.items():
        for s, n in items.items():
            rows[s] = {"type": "etf", "nom": n, "categorie": cat}
    symbols = sorted(rows)
    failed_chunks = 0
    for i in range(0, len(symbols), chunk):
        snaps, bars, lost = _fetch_prices(symbols[i:i + chunk])
        failed_chunks += bool(lost)
        for s in symbols[i:i + chunk]:
            price = alpaca.last_price(snaps.get(s) or {})
            rows[s].update(metrics(float(price) if price else None, bars.get(s) or [], today.year))
    rows = {s: r for s, r in rows.items() if r.get("prix")}
    (work_dir / "screener.json").write_text(json.dumps({"note": note, "titres": rows}, ensure_ascii=False))
    lost = f", {failed_chunks} lot(s) de cours en erreur" if failed_chunks else ""
    return f"Screener prêt : {len(rows)} titres ({note}{lost})."


# --- Requête ------------------------------------------------------------------------------------
def parse_args(args: list[str]) -> tuple[dict, list[str]]:
    opts, errors = dict(DEFAULTS), []
    for a in args:
        m = ARG_RE.match(a)
        if not m:
            errors.append(f"« {a} » n'est pas de la forme clé=valeur")
            continue
        opts[m.group(1)] = m.group(2)
    return opts, errors


def run(cache: dict, args: list[str]) -> str:
    opts, errors = parse_args(args)
    filters, wanted = [], {}
    for k, v in opts.items():
        if k in ("type", "tri", "sens", "n", "nom"):
            continue
        if k in ("indice", "secteur", "categorie", "pays", "region"):
            wanted[k] = set(v.lower().split(","))
            continue
        m = re.fullmatch(r"(.+)_(min|max)", k)
        if m and m.group(1) in METRICS:
            try:
                filters.append((m.group(1), m.group(2), float(v)))
            except ValueError:
                errors.append(f"{k} : nombre attendu")
            continue
        errors.append(f"clé inconnue « {k} »")
    if opts["type"] not in ("actions", "etf", "tout"):
        errors.append("type : actions, etf ou tout")
    if opts["tri"] not in METRICS:
        errors.append(f"tri : une mesure parmi {', '.join(METRICS)}")
    if opts["sens"] not in ("haut", "bas"):
        errors.append("sens : haut (plus grandes valeurs d'abord) ou bas")
    n = 15
    try:
        n = max(1, min(MAX_ROWS, int(opts["n"])))
    except ValueError:
        errors.append("n : nombre entier")
    if errors:
        return "Erreur : " + " ; ".join(errors) + "\n" + SYNTAX

    rows = cache.get("titres", {})
    found = []
    for s, r in rows.items():
        if opts["type"] != "tout" and r.get("type") != opts["type"]:
            continue
        if any(k in wanted and str(r.get(k, "")).lower() not in wanted[k] for k in ("indice", "secteur", "categorie", "pays")):
            continue
        if "region" in wanted and not any(r.get("pays") in REGIONS.get(g, ()) for g in wanted["region"]):
            continue
        if "nom" in opts and opts["nom"].lower() not in (r.get("nom", "") + " " + s).lower():
            continue
        if any(r.get(m) is None or (r[m] < x if side == "min" else r[m] > x) for m, side, x in filters):
            continue
        if r.get(opts["tri"]) is None:
            continue
        found.append((s, r))
    found.sort(key=lambda sr: sr[1][opts["tri"]], reverse=opts["sens"] == "haut")
    cols = ["prix", "jour", "5j", "20j", "3m", "1a", "ytd", "haut52", "vol20", "volume"]
    crit = " ".join(f"{k}={v}" for k, v in opts.items() if DEFAULTS.get(k) != v) or "par défaut"
    lines = [f"Screener ({crit}) : {len(found)} titres sur {len(rows)} correspondent ; tri {opts['tri']} "
             f"({'plus grandes' if opts['sens'] == 'haut' else 'plus petites'} valeurs d'abord), {min(n, len(found))} affichés. "
             f"Cours Alpaca IEX, {cache.get('note', '')}.",
             "symbole | nom | secteur ou catégorie | " + " | ".join(cols)]
    for s, r in found[:n]:
        group = r.get("secteur") or r.get("categorie") or ""
        if r.get("pays") and r["pays"] != "etats_unis":
            group += f" ({r['pays']})"
        vals = ["-" if r.get(c) is None else (f"{r[c]:g}" if c in ("prix", "volume") else f"{r[c]:+g}") for c in cols]
        lines.append(f"{s} | {r.get('nom', '')[:26]} | {group} | " + " | ".join(vals))
    if not found:
        lines.append("Aucun titre ne correspond : élargis les critères.")
    lines.append("Mesures en % sauf prix ($) et volume (k$, flux IEX partiel) ; haut52 = écart au plus haut 52 semaines, "
                 "vol20 = volatilité annualisée. Pour creuser un titre : fiche SYMBOLE.")
    return "\n".join(lines)
