from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import Optional, Tuple

import pandas as pd


TARGET_COLS = [
    "КодИнструмента",
    "НаименованиеИнструмента",
    "БазисПоставки",
    "ОбъемДоговоровЕИ",
    "ОбъемДоговоровРуб",
    "ИзмРынРуб",
    "ИзмРынПроц",
    "МинЦена",
    "СреднЦена",
    "МаксЦена",
    "РынЦена",
    "ЛучшПредложение",
    "ЛучшСпрос",
    "КоличествоДоговоров",
]

TRADE_HEADER_KEYS = ("код", "инструмент", "наимен", "базис", "объем", "цена")

MONTHLY_STATS_KEYS = (
    "год",
    "номер месяца",
    "категория",
    "секция",
    "объемы торгов",
    "объёмы торгов",
    "единица измерения",
)

DATE_RE = re.compile(r"(20\d{2})[-_.]?(0[1-9]|1[0-2])[-_.]?(0[1-9]|[12]\d|3[01])")


def _extract_date_from_filename(path: str | Path) -> Optional[date]:
    p = Path(path)
    m = DATE_RE.search(p.name)
    if not m:
        return None
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    try:
        return date(y, mo, d)
    except Exception:
        return None


def _norm_text(x) -> str:
    if x is None:
        return ""
    s = str(x).replace("\n", " ").strip()
    s = re.sub(r"\s+", " ", s)
    return s


def _looks_like_monthly_stats(df: pd.DataFrame) -> bool:
    head = df.head(30).astype(str).fillna("")
    joined = " ".join(head.values.flatten()).lower()
    return any(k in joined for k in MONTHLY_STATS_KEYS)


def _find_trade_header_row(df_raw: pd.DataFrame) -> Optional[int]:
    max_scan = min(len(df_raw), 120)
    best_i = None
    best_score = 0

    for i in range(max_scan):
        row = df_raw.iloc[i].tolist()
        joined = " ".join(_norm_text(v).lower() for v in row)
        score = sum(1 for k in TRADE_HEADER_KEYS if k in joined)
        if score > best_score:
            best_score = score
            best_i = i

    if best_i is not None and best_score >= 4:
        return int(best_i)
    return None


def _is_real_xlsx(path: Path) -> bool:
    # XLSX — это zip, должен начинаться с "PK"
    try:
        with path.open("rb") as f:
            sig = f.read(2)
        return sig == b"PK"
    except Exception:
        return False


def _read_excel_any(path: str) -> Optional[pd.DataFrame]:
    """
    Возвращает DataFrame или None (если файл битый/не excel).
    """
    p = Path(path)
    suf = p.suffix.lower()

    try:
        if suf == ".xlsx":
            if not _is_real_xlsx(p):
                return None
            return pd.read_excel(path, header=None, engine="openpyxl")

        if suf == ".xls":
            # xlrd==2.0.1
            return pd.read_excel(path, header=None, engine="xlrd")

        # fallback
        return pd.read_excel(path, header=None)
    except Exception:
        return None


def parse_excel(path: str) -> Tuple[pd.DataFrame, Optional[date]]:
    rep_date = _extract_date_from_filename(path)

    raw = _read_excel_any(path)
    if raw is None:
        # битый/не excel
        return pd.DataFrame(columns=TARGET_COLS), rep_date

    raw = raw.dropna(how="all")
    if raw.empty:
        return pd.DataFrame(columns=TARGET_COLS), rep_date

    # если это месячная статистика — это НЕ таблица торгов
    if _looks_like_monthly_stats(raw):
        return pd.DataFrame(columns=TARGET_COLS), rep_date

    header_i = _find_trade_header_row(raw)
    if header_i is None:
        return pd.DataFrame(columns=TARGET_COLS), rep_date

    header = [_norm_text(x) for x in raw.iloc[header_i].tolist()]
    df = raw.iloc[header_i + 1 :].copy()
    df.columns = header
    df = df.dropna(how="all")
    if df.empty:
        return pd.DataFrame(columns=TARGET_COLS), rep_date

    # очень простой маппинг “по ключевым словам”
    def pick_col(*needles: str) -> Optional[str]:
        for c in df.columns:
            cn = _norm_text(c).lower()
            if all(n in cn for n in needles):
                return c
        return None

    mapping = {}

    c_code = pick_col("код", "инстру")
    c_name = pick_col("наимен", "инстру")
    if not c_code or not c_name:
        return pd.DataFrame(columns=TARGET_COLS), rep_date

    mapping[c_code] = "КодИнструмента"
    mapping[c_name] = "НаименованиеИнструмента"

    optional_map = [
        (("базис",), "БазисПоставки"),
        (("объем", "еи"), "ОбъемДоговоровЕИ"),
        (("объем", "руб"), "ОбъемДоговоровРуб"),
        (("изм", "руб"), "ИзмРынРуб"),
        (("изм", "%"), "ИзмРынПроц"),
        (("мин",), "МинЦена"),
        (("средн",), "СреднЦена"),
        (("макс",), "МаксЦена"),
        (("рын", "цен"), "РынЦена"),
        (("лучш", "предл"), "ЛучшПредложение"),
        (("лучш", "спрос"), "ЛучшСпрос"),
        (("кол", "дог"), "КоличествоДоговоров"),
    ]
    for keys, tgt in optional_map:
        col = pick_col(*keys)
        if col and col not in mapping:
            mapping[col] = tgt

    df = df.rename(columns=mapping)

    for c in TARGET_COLS:
        if c not in df.columns:
            df[c] = None
    df = df[TARGET_COLS].copy()

    for c in ("КодИнструмента", "НаименованиеИнструмента", "БазисПоставки"):
        df[c] = df[c].map(_norm_text)
        df.loc[df[c].str.lower().isin({"", "nan", "none"}), c] = ""

    num_cols = [c for c in TARGET_COLS if c not in ("КодИнструмента", "НаименованиеИнструмента", "БазисПоставки")]
    for c in num_cols:
        df[c] = pd.to_numeric(df[c], errors="coerce")

    df = df[(df["КодИнструмента"] != "") & (df["НаименованиеИнструмента"] != "")]
    df = df.reset_index(drop=True)

    return df, rep_date
