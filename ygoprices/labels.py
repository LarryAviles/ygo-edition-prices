from ygoprices.products import Product, parentheticals

SUBTYPE_ORDER = ("1st Edition", "Unlimited", "Limited", "Normal")

SEPARATOR = " · "


def _subtype_key(sub_type: str) -> tuple[int, str]:
    if sub_type in SUBTYPE_ORDER:
        return (SUBTYPE_ORDER.index(sub_type), "")
    return (len(SUBTYPE_ORDER), sub_type)


def edition_prices(products: list[Product]) -> list[list]:
    ordered = sorted(products, key=lambda product: product.product_id)
    several = len(ordered) > 1
    names_differ = len({product.name.strip() for product in ordered}) > 1
    rows = []
    for product in ordered:
        suffix = ""
        if several:
            source = product.name if names_differ else product.group_name
            suffix = ", ".join(parentheticals(source))
        prices = sorted(product.prices, key=lambda price: _subtype_key(price[0]))
        if not prices:
            prices = [("Sin precio", None)]
        for sub_type, cents in prices:
            label = f"{sub_type}{SEPARATOR}{suffix}" if suffix else sub_type
            rows.append([label, cents, product.product_id])
    return rows
