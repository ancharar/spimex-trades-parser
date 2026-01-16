from __future__ import annotations

import re
from typing import Optional, Iterable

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
    "Товар",
]

# Код инструмента обычно: латиница+цифры, длина 6+ (например HELLBGEK31A)
_CODE_RE = re.compile(r"^[A-Z0-9]{6,}$", re.IGNORECASE)


def _norm_text(x) -> str:
    if x is None:
        return ""
    s = str(x).strip()
    s = s.replace("\n", " ").replace("\u00a0", " ").strip()
    # схлопнем множественные пробелы
    s = re.sub(r"\s+", " ", s)
    if s.lower() in {"none", "nan"}:
        return ""
    return s


def _to_float(x) -> Optional[float]:
    """
    "1 234,56" -> 1234.56
    "—" / "" / None -> None
    """
    if x is None:
        return None
    s = _norm_text(x)
    if not s:
        return None

    s = s.replace(" ", "").replace(",", ".")
    if s in {"—", "-", "–"}:
        return None

    try:
        return float(s)
    except Exception:
        return None


def _to_int(x) -> Optional[int]:
    f = _to_float(x)
    if f is None:
        return None
    try:
        return int(round(f))
    except Exception:
        return None


def _looks_like_header_row(row: pd.Series) -> bool:
    """
    Заголовок часто повторяется:
    'Код Инструмента', 'Наименование Инструмента', ...
    """
    first3 = " ".join(_norm_text(v).lower() for v in row.tolist()[:3])
    if not first3.strip():
        return True
    return (
        ("код" in first3 and "инструмент" in first3)
        or ("наименование" in first3 and "инструмент" in first3)
        or ("базис" in first3 and "постав" in first3)
    )


def _looks_like_data_row(row: pd.Series) -> bool:
    code = _norm_text(row.iloc[0])
    name = _norm_text(row.iloc[1])
    if not code or not name:
        return False
    if not _CODE_RE.match(code):
        return False
    return len(name) >= 4


def _pick_product(name: str, resources: Iterable[str]) -> Optional[str]:
    n = (name or "").lower()
    # чем длиннее совпадение — тем лучше (поэтому сортируем по длине)
    res_sorted = sorted(
        {r.strip() for r in resources if r and r.strip()},
        key=lambda x: len(x),
        reverse=True,
    )
    for r in res_sorted:
        if r.lower() in n:
            return r
    return None


def normalize_daily_df(raw: pd.DataFrame, resources: Iterable[str] | None = None) -> pd.DataFrame:
    """
    Нормализация таблицы из PDF в формат ТЗ.

    Ожидаем 14 колонок (0..13):
      0  КодИнструмента
      1  НаименованиеИнструмента
      2  БазисПоставки
      3  ОбъемДоговоровЕИ
      4  ОбъемДоговоровРуб
      5  ИзмРынРуб
      6  ИзмРынПроц
      7  МинЦена
      8  СреднЦена
      9  МаксЦена
      10 РынЦена
      11 ЛучшПредложение
      12 ЛучшСпрос
      13 КоличествоДоговоров
    """
    if raw is None or raw.empty:
        return pd.DataFrame(columns=TARGET_COLS)

    df = raw.copy()
    df = df.dropna(how="all")
    if df.empty:
        return pd.DataFrame(columns=TARGET_COLS)

    # Нормализуем ширину: ровно 14 колонок
    if df.shape[1] > 14:
        df = df.iloc[:, :14]
    elif df.shape[1] < 14:
        for _ in range(14 - df.shape[1]):
            df[df.shape[1]] = None
        df = df.iloc[:, :14]

    # Удаляем повторяющиеся заголовки
    df = df[~df.apply(_looks_like_header_row, axis=1)]
    df = df.dropna(how="all")
    if df.empty:
        return pd.DataFrame(columns=TARGET_COLS)

    # Находим первую строку данных и отрезаем мусор сверху
    start_pos = None
    for i in range(len(df)):
        if _looks_like_data_row(df.iloc[i]):
            start_pos = df.index[i]
            break

    if start_pos is None:
        return pd.DataFrame(columns=TARGET_COLS)

    df = df.loc[start_pos:].copy()

    # Переименовываем колонки
    df.columns = TARGET_COLS[:-1]  # без "Товар" пока

    # Текстовые колонки
    for c in ["КодИнструмента", "НаименованиеИнструмента", "БазисПоставки"]:
        df[c] = df[c].map(_norm_text)

    # Числовые колонки (float)
    float_cols = [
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
    ]
    for c in float_cols:
        df[c] = df[c].map(_to_float)

    # КоличествоДоговоров (int)
    df["КоличествоДоговоров"] = df["КоличествоДоговоров"].map(_to_int)

    # Оставляем только реальные строки данных
    df = df[df.apply(_looks_like_data_row, axis=1)]
    df = df.reset_index(drop=True)

    # Товар по resources.txt
    if resources is not None:
        df["Товар"] = df["НаименованиеИнструмента"].map(lambda x: _pick_product(x, resources))
    else:
        df["Товар"] = None

    # Финальный порядок колонок
    return df[TARGET_COLS]
