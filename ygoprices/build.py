import json
from datetime import datetime, timezone

from ygoprices import config
from ygoprices.labels import edition_prices
from ygoprices.match import MatchResult


def normalize_stamp(text: str) -> str:
    try:
        moment = datetime.strptime(text.strip(), "%Y-%m-%dT%H:%M:%S%z")
    except ValueError as error:
        raise ValueError(f"Fecha sin zona o con formato inesperado: {text!r}") from error
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _dump(data: dict) -> bytes:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def build_files(result: MatchResult, prices_as_of: str) -> tuple[bytes, bytes]:
    ordered = sorted(result.matched, key=lambda item: (item.code, item.rarity))
    editions = [[item.code, item.rarity, edition_prices(item.products)] for item in ordered]
    latest = {"schema": 1, "pricesAsOf": prices_as_of}
    prices = {"schema": 1, "pricesAsOf": prices_as_of, "editions": editions}
    return _dump(latest), _dump(prices)


def _with_market_price(result: MatchResult) -> int:
    return sum(
        1
        for item in result.matched
        if any(row[1] is not None for row in edition_prices(item.products))
    )


def _percent(count: int, total: int) -> str:
    return f"{(count / total * 100) if total else 0.0:.1f}%"


def market_share(result: MatchResult) -> float:
    total = result.stats.get("editions", 0)
    return _with_market_price(result) / total if total else 0.0


def problems(result: MatchResult, card_count: int, product_count: int) -> list[str]:
    found = []
    share = market_share(result)
    if share < config.MIN_MARKET_SHARE:
        found.append(
            f"Solo {share * 100:.1f}% de las ediciones tiene precio de mercado "
            f"(mínimo {config.MIN_MARKET_SHARE * 100:.1f}%)."
        )
    if card_count < config.MIN_CARDS:
        found.append(f"YGOPRODeck trajo {card_count} cartas (mínimo {config.MIN_CARDS}).")
    if product_count < config.MIN_PRODUCTS:
        found.append(f"TCGCSV trajo {product_count} productos (mínimo {config.MIN_PRODUCTS}).")
    return found


def summary(result: MatchResult) -> str:
    total = result.stats.get("editions", 0)
    with_product = len(result.matched)
    with_price = _with_market_price(result)
    lines = ["## Resumen de la corrida", ""]
    lines += [f"- {key}: {value}" for key, value in result.stats.items()]
    lines += [
        f"- Ediciones con producto: {with_product} ({_percent(with_product, total)})",
        f"- Ediciones con precio de mercado: {with_price} ({_percent(with_price, total)})",
        f"- Ediciones sin cruzar: {len(result.unmatched)}",
        "",
    ]
    return "\n".join(lines)


def unmatched_tsv(result: MatchResult) -> str:
    return "".join("\t".join(row) + "\n" for row in result.unmatched)
