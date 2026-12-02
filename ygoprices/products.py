import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation


def norm_rarity(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def norm_name(text: str) -> str:
    return norm_rarity(re.sub(r"\([^)]*\)", "", text))


def parentheticals(text: str) -> list[str]:
    return re.findall(r"\(([^)]*)\)", text)


def to_cents(price) -> int | None:
    if price is None or isinstance(price, bool):
        return None
    try:
        cents = (Decimal(str(price)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        return None
    if not cents.is_finite() or cents <= 0:
        return None
    return int(cents)


@dataclass(frozen=True)
class Product:
    product_id: int
    name: str
    group_name: str
    number: str
    rarity: str
    prices: tuple[tuple[str, int | None], ...]


def _extended(product: dict, key: str) -> str | None:
    for item in product.get("extendedData") or []:
        if item.get("name") == key:
            return item.get("value")
    return None


def _sub_type(row: dict) -> str:
    # Una etiqueta nula haría que la app rechace el archivo entero.
    value = row.get("subTypeName")
    if not isinstance(value, str) or not value.strip():
        return "Unknown"
    return value


def load_products(groups: list[dict], products_by_group: dict[int, list[dict]],
                  prices_by_group: dict[int, list[dict]]) -> list[Product]:
    loaded = []
    for group in groups:
        group_id = group["groupId"]
        rows_by_product: dict[int, list[tuple[str, int | None]]] = {}
        for row in prices_by_group.get(group_id, []):
            rows_by_product.setdefault(row["productId"], []).append(
                (_sub_type(row), to_cents(row.get("marketPrice"))))
        for product in products_by_group.get(group_id, []):
            number = _extended(product, "Number")
            if not number or not number.strip():
                continue
            loaded.append(Product(
                product_id=product["productId"],
                name=product["name"],
                group_name=group["name"],
                number=number.strip().upper(),
                rarity=_extended(product, "Rarity") or "",
                prices=tuple(rows_by_product.get(product["productId"], [])),
            ))
    return loaded
