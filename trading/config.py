"""Règles de risque et paramètres.

CE FICHIER EST RÉSERVÉ À L'HUMAIN. Les agents IA n'ont pas le droit de le modifier
(règle dans CLAUDE.md + blocage dans .claude/settings.json). Toute évolution se
décide lors de tes revues mensuelles ou trimestrielles.
"""
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
WORK_DIR = ROOT / "work"            # fichiers du réveil en cours (non versionnés)
ARCHIVE_DIR = ROOT / "archives"     # copie de chaque réveil, pour l'audit
MEMORY_DIR = ROOT / "memoire"
DB_PATH = DATA_DIR / "trading.db"
WATCHLIST_PATH = DATA_DIR / "watchlist.json"
CARNET_PATH = ROOT / "carnet_de_bord.md"

TIMEZONE = "Europe/Paris"
BENCHMARK = "SPY"                   # référence : simple achat du S&P 500

# --- Plafonds de risque -------------------------------------------------------
TOLERANCE_PCT = Decimal("0.005")          # écart max entre montant noté et qté x prix limite
MAX_PRICE_DEVIATION_PCT = Decimal("0.03") # prix limite vs dernier prix du marché
MAX_TRADE_PCT = Decimal("0.15")           # un ordre ne dépasse jamais 15 % du portefeuille
MAX_POSITION_PCT = Decimal("0.15")        # une ligne ne dépasse jamais 15 % du portefeuille
APPROVAL_THRESHOLD_PCT = Decimal("0.05")  # au-dessus de 5 % : ton accord sur Telegram
APPROVAL_FOR_SELLS = False                # les ventes (qui réduisent le risque) passent sans accord
CASH_RESERVE_PCT = Decimal("0.05")        # garder 5 % de liquidités
MAX_POSITIONS = 15
MAX_ORDERS_PER_WAKE = 5
KILL_SWITCH_DRAWDOWN_PCT = Decimal("0.15")  # -15 % depuis le plus haut : achats bloqués

# --- Liquidité (données gratuites Alpaca = flux IEX, ~2-3 % du volume total) ---
MIN_PRICE = Decimal("5")
MIN_AVG_DOLLAR_VOLUME_IEX = Decimal("200000")  # ~10 M$/jour en volume consolidé
MAX_QTY_PCT_OF_IEX_VOLUME = Decimal("0.25")

# --- Budgets de tokens (compteurs, appliqués par scripts/budget_hook.py) -------
SEARCH_BUDGET = {"bull-analyst": 5, "bear-analyst": 5}  # WebSearch par réveil
FETCH_BUDGET = {"bull-analyst": 3, "bear-analyst": 3}   # WebFetch par réveil
ARBITRE_QUOTE_BUDGET = 2                                # `python -m trading.cli quote` par réveil
WATCHLIST_MAX = 20

# --- Mémoire hiérarchique : nombre de résumés injectés à chaque réveil ---------
MEMORY_WINDOWS = [
    ("annual", 3, "MÉMOIRE LONG TERME (ANNUELLE)"),
    ("quarterly", 4, "MÉMOIRE MOYEN-LONG TERME (TRIMESTRIELLE)"),
    ("monthly", 3, "MÉMOIRE MOYEN TERME (MENSUELLE)"),
    ("weekly", 4, "MÉMOIRE RÉCENTE (HEBDOMADAIRE)"),
]
SHORT_TERM_WAKES = 6  # derniers réveils bruts injectés (~3 jours)

# --- Alpaca (papier uniquement) -----------------------------------------------
ALPACA_TRADING_URL = "https://paper-api.alpaca.markets"
ALPACA_DATA_URL = "https://data.alpaca.markets"
ALPACA_FEED = "iex"
