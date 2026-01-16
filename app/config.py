from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DOWNLOAD_DIR = DATA_DIR / "downloads"

DB_URL = f"sqlite:///{(DATA_DIR / 'spimex.sqlite3').as_posix()}"

RESULTS_URL = "https://spimex.com/markets/oil_products/trades/results/"

DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
DATA_DIR.mkdir(parents=True, exist_ok=True)
