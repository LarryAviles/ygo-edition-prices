from ygoprices.products import Product, parentheticals

SUBTYPE_ORDER = ("1st Edition", "Unlimited", "Limited", "Normal")

SEPARATOR = " · "

NO_PRICE = "No price"


def _subtype_key(sub_type: str) -> tuple[int, str]:
    if sub_type in SUBTYPE_ORDER:
        return (SUBTYPE_ORDER.index(sub_type), "")
    return (len(SUBTYPE_ORDER), sub_type)


def _parts(text: str) -> list[str]:
    return [part.strip() for part in parentheticals(text) if part.strip()]


def _rows(ordered: list[Product], suffixes: list[str]) -> list[list]:
    rows = []
    for product, suffix in zip(ordered, suffixes):
        prices = sorted(product.prices, key=lambda price: _subtype_key(price[0]))
        if not prices:
            prices = [(NO_PRICE, None)]
        for sub_type, cents in prices:
            label = f"{sub_type}{SEPARATOR}{suffix}" if suffix else sub_type
            rows.append([label, cents, product.product_id])
    return rows


def _repeats_across_products(rows: list[list]) -> bool:
    owner: dict[str, int] = {}
    for label, _, product_id in rows:
        if owner.setdefault(label, product_id) != product_id:
            return True
    return False


def edition_prices(products: list[Product]) -> list[list]:
    ordered = sorted(products, key=lambda product: product.product_id)
    if len(ordered) < 2:
        return _rows(ordered, [""] * len(ordered))
    names_differ = len({product.name.strip() for product in ordered}) > 1
    suffixes = [
        ", ".join(_parts(product.name if names_differ else product.group_name))
        for product in ordered
    ]
    rows = _rows(ordered, suffixes)
    if _repeats_across_products(rows):
        # Mismo nombre en la tirada original y en su reimpresión (LCKC-EN001):
        # a todos los productos de la edición se les suma el paréntesis del set.
        suffixes = [", ".join(_parts(product.name) + _parts(product.group_name)) for product in ordered]
        rows = _rows(ordered, suffixes)
    return rows
