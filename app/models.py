from datetime import date

from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy import String, Float, Integer, Date, UniqueConstraint

class Base(DeclarativeBase):
    pass

class TradeResult(Base):
    __tablename__ = "trade_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    КодИнструмента: Mapped[str] = mapped_column(String(64), nullable=False)
    НаименованиеИнструмента: Mapped[str] = mapped_column(String(512), nullable=False)
    БазисПоставки: Mapped[str | None] = mapped_column(String(256), nullable=True)

    ОбъемДоговоровЕИ: Mapped[float | None] = mapped_column(Float, nullable=True)
    ОбъемДоговоровРуб: Mapped[float | None] = mapped_column(Float, nullable=True)

    ИзмРынРуб: Mapped[float | None] = mapped_column(Float, nullable=True)
    ИзмРынПроц: Mapped[float | None] = mapped_column(Float, nullable=True)

    МинЦена: Mapped[float | None] = mapped_column(Float, nullable=True)
    СреднЦена: Mapped[float | None] = mapped_column(Float, nullable=True)
    МаксЦена: Mapped[float | None] = mapped_column(Float, nullable=True)

    РынЦена: Mapped[float | None] = mapped_column(Float, nullable=True)
    ЛучшПредложение: Mapped[float | None] = mapped_column(Float, nullable=True)
    ЛучшСпрос: Mapped[float | None] = mapped_column(Float, nullable=True)

    КоличествоДоговоров: Mapped[int | None] = mapped_column(Integer, nullable=True)

    Дата: Mapped[date] = mapped_column(Date, nullable=False)
    Товар: Mapped[str | None] = mapped_column(String(128), nullable=True)

    __table_args__ = (
        UniqueConstraint("КодИнструмента", "Дата", "БазисПоставки", name="uq_instr_date_basis"),
    )
