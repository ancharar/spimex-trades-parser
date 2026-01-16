from __future__ import annotations

from datetime import date
import pandas as pd
from sqlalchemy.exc import IntegrityError

from app.models import TradeResult
from app.resources import detect_product

def _to_float(x):
    try:
        if x is None or (isinstance(x, float) and pd.isna(x)):
            return None
        s = str(x).replace(" ", "").replace(",", ".")
        return float(s)
    except Exception:
        return None

def _to_int(x):
    try:
        if x is None or (isinstance(x, float) and pd.isna(x)):
            return None
        return int(float(str(x).replace(" ", "").replace(",", ".")))
    except Exception:
        return None

def save_dataframe(session, df: pd.DataFrame, report_date: date, resources: list[str]) -> int:
    inserted = 0
    for _, r in df.iterrows():
        name = str(r.get("НаименованиеИнструмента") or "").strip()
        obj = TradeResult(
            КодИнструмента=str(r.get("КодИнструмента") or "").strip(),
            НаименованиеИнструмента=name,
            БазисПоставки=str(r.get("БазисПоставки") or "").strip() or None,
            ОбъемДоговоровЕИ=_to_float(r.get("ОбъемДоговоровЕИ")),
            ОбъемДоговоровРуб=_to_float(r.get("ОбъемДоговоровРуб")),
            ИзмРынРуб=_to_float(r.get("ИзмРынРуб")),
            ИзмРынПроц=_to_float(r.get("ИзмРынПроц")),
            МинЦена=_to_float(r.get("МинЦена")),
            СреднЦена=_to_float(r.get("СреднЦена")),
            МаксЦена=_to_float(r.get("МаксЦена")),
            РынЦена=_to_float(r.get("РынЦена")),
            ЛучшПредложение=_to_float(r.get("ЛучшПредложение")),
            ЛучшСпрос=_to_float(r.get("ЛучшСпрос")),
            КоличествоДоговоров=_to_int(r.get("КоличествоДоговоров")),
            Дата=report_date,
            Товар=detect_product(name, resources),
        )
        session.add(obj)
        try:
            session.commit()
            inserted += 1
        except IntegrityError:
            session.rollback()  # дубликат — игнорируем
    return inserted
