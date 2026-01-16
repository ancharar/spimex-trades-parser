from __future__ import annotations

import re
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from app.config import DOWNLOAD_DIR, RESULTS_URL

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/122.0.0.0 Safari/537.36"
)

EXCEL_EXTS = (".xls", ".xlsx")

BAD_EXTS = (
    ".css", ".js", ".png", ".jpg", ".jpeg", ".gif", ".svg",
    ".woff", ".woff2", ".ttf", ".eot",
)

ANY_EXCEL_HTTP = re.compile(r"https?://[^\s\"']+?\.(?:xlsx|xls)(?=$|[?#])", re.IGNORECASE)
ANY_EXCEL_REL = re.compile(r"/[^\s\"']+?\.(?:xlsx|xls)(?=$|[?#])", re.IGNORECASE)

# Иногда экспорт — это URL без .xlsx (например /ajax/..../export/)
EXPORT_HINT = re.compile(r"(export|excel|xls|xlsx|download|report|file)", re.IGNORECASE)


# ------------------------------------------------------------
# Helpers
# ------------------------------------------------------------

def _abs_url(base: str, href: str) -> str:
    return urljoin(base, href)


def _path_ext(url: str) -> str:
    try:
        return Path(urlparse(url).path).suffix.lower()
    except Exception:
        return ""


def _is_bad_asset(url: str) -> bool:
    return _path_ext(url) in BAD_EXTS


def _path_is_excel(url: str) -> bool:
    try:
        p = urlparse(url).path.lower()
        return p.endswith(".xls") or p.endswith(".xlsx")
    except Exception:
        return False


def _headers_look_like_excel(headers: dict) -> bool:
    """
    Сигналы, что ответ — именно файл Excel.
    """
    h = {k.lower(): v for k, v in (headers or {}).items()}
    ct = (h.get("content-type") or "").lower()
    cd = (h.get("content-disposition") or "").lower()

    # сильные сигналы
    if "excel" in ct or "spreadsheet" in ct:
        return True
    if ".xls" in cd or ".xlsx" in cd:
        return True

    # иногда отдают как octet-stream, но с attachment
    if "octet-stream" in ct and "attachment" in cd:
        return True

    return False


def _page_url(page: int) -> str:
    """
    Bitrix пагинация часто через ?PAGEN_1=2,3...
    """
    if page <= 1:
        return RESULTS_URL
    sep = "&" if "?" in RESULTS_URL else "?"
    return f"{RESULTS_URL}{sep}PAGEN_1={page}"


def _dedupe_keep_order(items: list[str]) -> list[str]:
    seen = set()
    out: list[str] = []
    for x in items:
        if x in seen:
            continue
        seen.add(x)
        out.append(x)
    return out


def _filename_from_cd(cd: str) -> str | None:
    """
    Пытаемся достать имя файла из Content-Disposition.
    """
    if not cd:
        return None

    # filename*=utf-8''.... (RFC)
    m = re.search(r"filename\*=utf-8''([^;]+)", cd, flags=re.IGNORECASE)
    if m:
        return requests.utils.unquote(m.group(1)).strip().strip('"')

    # filename="abc.xlsx" или filename=abc.xlsx
    m = re.search(r'filename="?([^";]+)"?', cd, flags=re.IGNORECASE)
    if m:
        return m.group(1).strip().strip('"')

    return None


def _is_xlsx_file(path: Path) -> bool:
    # XLSX = ZIP -> PK
    try:
        with path.open("rb") as f:
            return f.read(2) == b"PK"
    except Exception:
        return False


def _is_xls_file(path: Path) -> bool:
    # XLS (BIFF/OLE) обычно начинается с D0 CF 11 E0 A1 B1 1A E1
    try:
        with path.open("rb") as f:
            sig = f.read(8)
        return sig == bytes.fromhex("D0CF11E0A1B11AE1")
    except Exception:
        return False


# ------------------------------------------------------------
# Link discovery
# ------------------------------------------------------------

def is_probably_excel_url(url: str) -> bool:
    """
    Проверяем URL:
    - фильтруем статику
    - HEAD 200
    - заголовки выглядят как Excel attachment
    """
    if _is_bad_asset(url):
        return False

    try:
        r = requests.head(url, allow_redirects=True, timeout=30, headers={"User-Agent": UA})
        if r.status_code != 200:
            return False
        return _headers_look_like_excel(dict(r.headers))
    except Exception:
        return False


def list_excel_links_requests(pages_to_scan: int = 3) -> list[str]:
    """
    Ищем Excel на нескольких страницах results/:
      - прямые .xls/.xlsx в href и в html
      - “похожие на экспорт” ссылки (export/download/...) -> проверим HEAD
    Возвращает только валидные ссылки (по HEAD заголовкам).
    """
    pages_to_scan = max(1, int(pages_to_scan))

    candidates: list[str] = []

    for page in range(1, pages_to_scan + 1):
        url_page = _page_url(page)
        resp = requests.get(url_page, timeout=45, headers={"User-Agent": UA})
        resp.raise_for_status()

        soup = BeautifulSoup(resp.text, "html.parser")

        # 1) href ссылки
        for a in soup.select("a[href]"):
            href = (a.get("href") or "").strip()
            if not href:
                continue

            u = _abs_url(url_page, href)
            if _is_bad_asset(u):
                continue

            # прямые excel
            if _path_is_excel(u):
                candidates.append(u)
                continue

            # не обязательно .xlsx, но похоже на экспорт
            if EXPORT_HINT.search(u):
                candidates.append(u)

        # 2) regex по html (прямые excel)
        html = resp.text
        candidates.extend([u for u in ANY_EXCEL_HTTP.findall(html) if not _is_bad_asset(u)])

        for rel in ANY_EXCEL_REL.findall(html):
            u = _abs_url(url_page, rel)
            if not _is_bad_asset(u):
                candidates.append(u)

    candidates = _dedupe_keep_order(candidates)

    # Финальная фильтрация: оставим только те, что реально Excel по HEAD заголовкам
    valid = [u for u in candidates if is_probably_excel_url(u)]
    return valid


# ------------------------------------------------------------
# Download
# ------------------------------------------------------------

def download_file(url: str, out_dir: Path = DOWNLOAD_DIR) -> Path:
    """
    Скачивание Excel по URL.
    Если URL без расширения — имя берём из Content-Disposition, иначе генерим.
    После скачивания проверяем, что файл реально Excel (по сигнатуре),
    иначе удаляем и кидаем RuntimeError.
    """
    out_dir.mkdir(parents=True, exist_ok=True)

    r = requests.get(url, stream=True, timeout=180, headers={"User-Agent": UA})
    r.raise_for_status()

    ct = (r.headers.get("content-type") or "").lower()
    cd = (r.headers.get("content-disposition") or "") or ""

    # Если сервер отдал HTML — это почти наверняка не excel (страница ошибки/капча)
    if "text/html" in ct:
        raise RuntimeError(f"Not an Excel file (HTML response): {url}")

    name = _filename_from_cd(cd)
    if not name:
        name = urlparse(url).path.split("/")[-1] or f"spimex_{int(time.time())}.xlsx"

    # если нет расширения — добавим .xlsx по умолчанию
    if not name.lower().endswith(EXCEL_EXTS):
        name = name + ".xlsx"

    out_path = out_dir / name

    with out_path.open("wb") as f:
        for chunk in r.iter_content(chunk_size=1024 * 256):
            if chunk:
                f.write(chunk)

    # Проверка по “магическим байтам”
    ext = out_path.suffix.lower()
    if ext == ".xlsx" and not _is_xlsx_file(out_path):
        out_path.unlink(missing_ok=True)
        raise RuntimeError(f"Downloaded file is not a real XLSX (no PK signature): {url}")

    if ext == ".xls" and not _is_xls_file(out_path):
        out_path.unlink(missing_ok=True)
        raise RuntimeError(f"Downloaded file is not a real XLS (no OLE signature): {url}")

    return out_path
