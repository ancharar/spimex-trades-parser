from __future__ import annotations

from datetime import date as _date
from pathlib import Path

from app.config import DB_URL
from app.db import make_engine, make_session_factory
from app.migrate import main as migrate
from app.resources import load_resources
from app.ingest import save_dataframe

from app.fetcher import list_excel_links_requests, download_file
from app.parser import parse_excel


def run_ingestion(resources_path: str = "resources.txt", pages_to_scan: int = 3, max_files: int = 10) -> dict:
    migrate()
    resources = load_resources(resources_path)

    try:
        links = list_excel_links_requests(pages_to_scan=pages_to_scan)
    except Exception:
        links = []

    engine = make_engine(DB_URL)
    Session = make_session_factory(engine)

    inserted_total = 0
    downloaded_ok: list[Path] = []
    parsed_files = 0
    skipped = 0

    with Session() as session:
        for url in links[: max(1, int(max_files))]:
            try:
                xls_path = download_file(url)
                downloaded_ok.append(xls_path)
            except Exception as e:
                # не excel / html / ошибка — пропускаем
                skipped += 1
                continue

            try:
                df, rep_date = parse_excel(str(xls_path))
            except Exception:
                skipped += 1
                continue

            if rep_date is None:
                rep_date = _date.today()

            if df is None or df.empty:
                skipped += 1
                continue

            parsed_files += 1
            inserted_total += save_dataframe(session, df, rep_date, resources)

        session.commit()

    return {
        "links": len(links),
        "downloaded_ok": len(downloaded_ok),
        "parsed_files": parsed_files,
        "skipped": skipped,
        "inserted": inserted_total,
    }
