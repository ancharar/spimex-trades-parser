from pathlib import Path

def load_resources(path: str) -> list[str]:
    p = Path(path)
    items = []
    for line in p.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s:
            items.append(s)
    return items

def detect_product(name: str, resources: list[str]) -> str | None:
    # простое правило: если в названии инструмента встречается ресурс — считаем это "Товар"
    # можно усложнить (словарь синонимов/регекспы) при необходимости.
    low = name.lower()
    for r in resources:
        if r.lower() in low:
            return r
    return None
