from __future__ import annotations

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from datetime import datetime
import pandas as pd
import ttkbootstrap as tb

from sqlalchemy import text
from app.config import DB_URL
from app.db import make_engine

COLUMNS = [
    "КодИнструмента","НаименованиеИнструмента","БазисПоставки",
    "ОбъемДоговоровЕИ","ОбъемДоговоровРуб","ИзмРынРуб","ИзмРынПроц",
    "МинЦена","СреднЦена","МаксЦена","РынЦена","ЛучшПредложение","ЛучшСпрос",
    "КоличествоДоговоров","Дата","Товар"
]

class App(tb.Window):
    def __init__(self):
        super().__init__(themename="flatly")
        self.title("SPIMEX — результаты торгов (Excel)")
        self.geometry("1400x800")

        self.engine = make_engine(DB_URL)
        self.df_all = self._load_all()
        self.df_view = self.df_all.copy()

        self._build_filters()
        self._build_table()
        self._refresh_table(self.df_view)

    def _load_all(self) -> pd.DataFrame:
        with self.engine.connect() as con:
            df = pd.read_sql(text("SELECT * FROM trade_results"), con)
        if "Дата" in df.columns:
            df["Дата"] = pd.to_datetime(df["Дата"], errors="coerce").dt.date
        return df

    def _build_filters(self):
        frm = ttk.Frame(self)
        frm.pack(fill="x", padx=10, pady=10)

        ttk.Label(frm, text="Дата с (YYYY-MM-DD):").grid(row=0, column=0, sticky="w")
        self.date_from = ttk.Entry(frm, width=12)
        self.date_from.grid(row=0, column=1, padx=6)

        ttk.Label(frm, text="по:").grid(row=0, column=2, sticky="w")
        self.date_to = ttk.Entry(frm, width=12)
        self.date_to.grid(row=0, column=3, padx=6)

        ttk.Label(frm, text="Инструмент содержит:").grid(row=0, column=4, sticky="w")
        self.q_name = ttk.Entry(frm, width=30)
        self.q_name.grid(row=0, column=5, padx=6)

        ttk.Label(frm, text="Товар:").grid(row=0, column=6, sticky="w")
        товары = sorted([x for x in self.df_all["Товар"].dropna().unique().tolist()])
        self.q_product = ttk.Combobox(frm, values=["(любой)"] + товары, width=20, state="readonly")
        self.q_product.set("(любой)")
        self.q_product.grid(row=0, column=7, padx=6)

        ttk.Label(frm, text="Цена (РынЦена) от:").grid(row=1, column=0, sticky="w", pady=(8,0))
        self.price_from = ttk.Entry(frm, width=12)
        self.price_from.grid(row=1, column=1, padx=6, pady=(8,0))

        ttk.Label(frm, text="до:").grid(row=1, column=2, sticky="w", pady=(8,0))
        self.price_to = ttk.Entry(frm, width=12)
        self.price_to.grid(row=1, column=3, padx=6, pady=(8,0))

        btn_apply = ttk.Button(frm, text="Применить фильтры", command=self.apply_filters)
        btn_apply.grid(row=1, column=5, padx=6, pady=(8,0), sticky="w")

        btn_reset = ttk.Button(frm, text="Сброс", command=self.reset_filters)
        btn_reset.grid(row=1, column=6, padx=6, pady=(8,0), sticky="w")

        btn_export_csv = ttk.Button(frm, text="Экспорт CSV", command=lambda: self.export("csv"))
        btn_export_csv.grid(row=1, column=7, padx=6, pady=(8,0), sticky="e")

        btn_export_xlsx = ttk.Button(frm, text="Экспорт Excel", command=lambda: self.export("xlsx"))
        btn_export_xlsx.grid(row=1, column=8, padx=6, pady=(8,0), sticky="e")

    def _build_table(self):
        container = ttk.Frame(self)
        container.pack(fill="both", expand=True, padx=10, pady=10)

        self.tree = ttk.Treeview(container, columns=COLUMNS, show="headings")
        vsb = ttk.Scrollbar(container, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(container, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")

        container.grid_rowconfigure(0, weight=1)
        container.grid_columnconfigure(0, weight=1)

        for col in COLUMNS:
            self.tree.heading(col, text=col, command=lambda c=col: self.sort_by(c))
            self.tree.column(col, width=140, anchor="w")

        self._sort_state = {"col": None, "asc": True}

    def _refresh_table(self, df: pd.DataFrame):
        self.tree.delete(*self.tree.get_children())
        if df.empty:
            return
        # показываем только нужные колонки, если id присутствует — игнорим
        view = df.copy()
        for c in COLUMNS:
            if c not in view.columns:
                view[c] = None
        view = view[COLUMNS]

        for _, row in view.iterrows():
            vals = [row.get(c) for c in COLUMNS]
            self.tree.insert("", "end", values=vals)

    def _parse_date(self, s: str):
        s = (s or "").strip()
        if not s:
            return None
        return datetime.strptime(s, "%Y-%m-%d").date()

    def _parse_float(self, s: str):
        s = (s or "").strip()
        if not s:
            return None
        return float(s.replace(" ", "").replace(",", "."))

    def apply_filters(self):
        df = self.df_all.copy()

        try:
            d1 = self._parse_date(self.date_from.get())
            d2 = self._parse_date(self.date_to.get())
            if d1:
                df = df[df["Дата"] >= d1]
            if d2:
                df = df[df["Дата"] <= d2]
        except Exception:
            messagebox.showerror("Ошибка", "Неверный формат даты. Используйте YYYY-MM-DD.")
            return

        qn = (self.q_name.get() or "").strip().lower()
        if qn:
            df = df[df["НаименованиеИнструмента"].astype(str).str.lower().str.contains(qn, na=False)]

        prod = self.q_product.get()
        if prod and prod != "(любой)":
            df = df[df["Товар"] == prod]

        try:
            pf = self._parse_float(self.price_from.get())
            pt = self._parse_float(self.price_to.get())
            if pf is not None:
                df = df[pd.to_numeric(df["РынЦена"], errors="coerce") >= pf]
            if pt is not None:
                df = df[pd.to_numeric(df["РынЦена"], errors="coerce") <= pt]
        except Exception:
            messagebox.showerror("Ошибка", "Неверный формат цены.")
            return

        self.df_view = df
        self._refresh_table(df)

    def reset_filters(self):
        for w in [self.date_from, self.date_to, self.q_name, self.price_from, self.price_to]:
            w.delete(0, tk.END)
        self.q_product.set("(любой)")
        self.df_view = self.df_all.copy()
        self._refresh_table(self.df_view)

    def sort_by(self, col: str):
        df = self.df_view.copy()
        asc = True
        if self._sort_state["col"] == col:
            asc = not self._sort_state["asc"]

        # пытаемся числом, иначе строкой
        s = df[col]
        s_num = pd.to_numeric(s, errors="coerce")
        if s_num.notna().sum() > 0:
            df = df.assign(_k=s_num).sort_values("_k", ascending=asc).drop(columns=["_k"])
        else:
            df = df.sort_values(col, ascending=asc, key=lambda x: x.astype(str).str.lower())

        self._sort_state = {"col": col, "asc": asc}
        self.df_view = df
        self._refresh_table(df)

    def export(self, fmt: str):
        if self.df_view.empty:
            messagebox.showinfo("Экспорт", "Нет данных для экспорта.")
            return

        if fmt == "csv":
            path = filedialog.asksaveasfilename(defaultextension=".csv",
                                                filetypes=[("CSV", "*.csv")])
            if not path:
                return
            self.df_view[COLUMNS].to_csv(path, index=False, encoding="utf-8-sig")
        else:
            path = filedialog.asksaveasfilename(defaultextension=".xlsx",
                                                filetypes=[("Excel", "*.xlsx")])
            if not path:
                return
            self.df_view[COLUMNS].to_excel(path, index=False)

        messagebox.showinfo("Экспорт", f"Сохранено: {path}")
