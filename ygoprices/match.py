from collections import Counter, defaultdict
from dataclasses import dataclass, field

from ygoprices.products import Product, norm_name, norm_rarity

RARITY_ALIASES: dict[str, tuple[str, ...]] = {
    "shortprint": ("common",),
    "supershortprint": ("common",),
    "starfoil": ("starfoilrare",),
    "collectorsrare": ("prismaticcollectorsrare",),
    "ultimaterare": ("prismaticultimaterare",),
    "ultraparallelrare": ("parallelrare", "duelterminalultraparallelrare"),
    "normalparallelrare": ("parallelrare", "duelterminalnormalparallelrare"),
    "ultrararepharaohsrare": ("ultrapharaohsrare",),
    "secretrarepharaohsrare": ("secretpharaohsrare",),
    "duelterminalnormalparallelrare": ("duelterminaltechnologycommon",),
    "duelterminalultraparallelrare": ("duelterminaltechnologyultrarare",),
}

STAT_KEYS = ("editions", "exact", "alias", "single", "no_code", "name_mismatch", "no_rarity", "shared_key")


@dataclass
class Matched:
    code: str
    rarity: str
    products: list[Product]


@dataclass
class MatchResult:
    matched: list[Matched] = field(default_factory=list)
    stats: dict[str, int] = field(default_factory=dict)
    unmatched: list[tuple[str, str, str, str]] = field(default_factory=list)


def _sets(card: dict) -> list[dict]:
    return card.get("card_sets") or []


def match_editions(cards: list[dict], products: list[Product]) -> MatchResult:
    by_code: dict[str, list[Product]] = defaultdict(list)
    for product in products:
        by_code[product.number.strip().upper()].append(product)

    names_by_key: dict[tuple[str, str], set[str]] = defaultdict(set)
    for card in cards:
        for edition in _sets(card):
            names_by_key[(edition["set_code"], edition["set_rarity"])].add(card["name"])

    result = MatchResult(stats={key: 0 for key in STAT_KEYS})
    stats = result.stats
    seen: set[tuple[str, str]] = set()

    for card in cards:
        editions = _sets(card)
        listings_per_code = Counter(e["set_code"].strip().upper() for e in editions)
        card_name = norm_name(card["name"])
        for edition in editions:
            code, rarity = edition["set_code"], edition["set_rarity"]
            stats["editions"] += 1

            def reject(reason: str) -> None:
                stats[reason] += 1
                result.unmatched.append((card["name"], code, rarity, reason))

            if len(names_by_key[(code, rarity)]) > 1:
                reject("shared_key")
                continue
            key = code.strip().upper()
            with_code = by_code.get(key)
            if not with_code:
                reject("no_code")
                continue
            named = [p for p in with_code if norm_name(p.name) == card_name]
            if not named:
                reject("name_mismatch")
                continue

            wanted = norm_rarity(rarity)
            hit = [p for p in named if norm_rarity(p.rarity) == wanted]
            how = "exact"
            if not hit:
                aliases = RARITY_ALIASES.get(wanted, ())
                hit = [p for p in named if norm_rarity(p.rarity) in aliases]
                how = "alias"
            if not hit and listings_per_code[key] == 1 and len({norm_rarity(p.rarity) for p in named}) == 1:
                hit = named
                how = "single"
            if not hit:
                reject("no_rarity")
                continue

            stats[how] += 1
            if (code, rarity) not in seen:
                seen.add((code, rarity))
                result.matched.append(Matched(code, rarity, sorted(hit, key=lambda p: p.product_id)))
    return result
