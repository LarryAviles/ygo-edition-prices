import argparse
import os
import sys

from ygoprices import config
from ygoprices.build import build_files, problems, summary, unmatched_tsv
from ygoprices.fetch import (
    FetchError,
    Http,
    download_tcgcsv,
    download_ygoprodeck,
    load_dump,
    published_stamp,
    tcgcsv_last_updated,
)
from ygoprices.match import match_editions
from ygoprices.products import load_products


def _report_published(value: bool) -> None:
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(f"published={'true' if value else 'false'}\n")


def _write(directory: str, relative: str, content) -> None:
    path = os.path.join(directory, relative)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    mode = "wb" if isinstance(content, bytes) else "w"
    with open(path, mode, **({} if mode == "wb" else {"encoding": "utf-8"})) as handle:
        handle.write(content)


def _gather(args, http):
    if args.from_dump:
        return load_dump(args.from_dump)
    http = http or Http()
    stamp = tcgcsv_last_updated(http)
    if not args.force and published_stamp(http) == stamp:
        return None
    # El catálogo va antes que TCGCSV: si YGOPRODeck falla, no se gastan
    # las 1,323 peticiones a TCGCSV.
    cards = download_ygoprodeck(http)
    if len(cards) < config.MIN_CARDS:
        raise FetchError(
            f"YGOPRODeck trajo {len(cards)} cartas (mínimo {config.MIN_CARDS}); no se descargó TCGCSV."
        )
    groups, products, prices = download_tcgcsv(http)
    return stamp, groups, products, prices, cards


def run(argv: list[str], http: Http | None = None, out=sys.stdout) -> int:
    parser = argparse.ArgumentParser(prog="ygoprices")
    parser.add_argument("--out", required=True)
    parser.add_argument("--from-dump")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)

    try:
        gathered = _gather(args, http)
        if gathered is None:
            print("El sello no cambió: no hay nada que publicar.", file=out)
            _report_published(False)
            return 0
        stamp, groups, products_by_group, prices_by_group, cards = gathered
        products = load_products(groups, products_by_group, prices_by_group)
        result = match_editions(cards, products)
        found = problems(result, card_count=len(cards), product_count=len(products))
        text = summary(result)
        if found:
            # Sin v1/: no se publica nada, pero el resumen y la lista de
            # ediciones sin cruzar quedan para diagnosticar.
            text += "\n## No se publicó\n\n" + "".join(f"- {problem}\n" for problem in found)
            _write(args.out, "summary.md", text)
            _write(args.out, "unmatched.tsv", unmatched_tsv(result))
            print(text, file=out)
            return 1
        latest, prices = build_files(result, stamp)
        _write(args.out, "v1/latest.json", latest)
        _write(args.out, "v1/prices.json", prices)
        _write(args.out, "summary.md", text)
        _write(args.out, "unmatched.tsv", unmatched_tsv(result))
    except FetchError as error:
        print(f"Error: {error}", file=out)
        return 1
    print(text, file=out)
    _report_published(True)
    return 0


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
