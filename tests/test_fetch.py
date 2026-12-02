import gzip
import io
import json
import unittest
import urllib.error

from ygoprices import config
from ygoprices.fetch import (
    FetchError,
    Http,
    NotFound,
    download_tcgcsv,
    download_ygoprodeck,
    published_stamp,
    tcgcsv_last_updated,
)
from tests.samples import tcg_group, tcg_price, tcg_product

TCG = f"{config.TCGCSV_BASE}/tcgplayer/{config.TCGCSV_CATEGORY}"
YGO = f"{config.YGOPRODECK_BASE}/cardinfo.php?misc=yes"


class FakeResponse:
    def __init__(self, status, body, headers=None):
        self.status = status
        self.headers = headers or {}
        self._body = body

    def read(self):
        return self._body


class FakeOpener:
    """url -> lista de respuestas (status, bytes) o excepciones, entregadas en orden."""

    def __init__(self, responses):
        self.responses = {url: list(items) for url, items in responses.items()}
        self.urls = []
        self.user_agents = []

    def __call__(self, request, timeout=None):
        self.urls.append(request.full_url)
        self.user_agents.append(request.get_header("User-agent"))
        item = self.responses[request.full_url].pop(0)
        if isinstance(item, Exception):
            raise item
        status, body = item[0], item[1]
        headers = item[2] if len(item) > 2 else {}
        if status != 200:
            raise urllib.error.HTTPError(request.full_url, status, "x", {}, io.BytesIO(b""))
        return FakeResponse(status, body, headers)


def make_http(responses):
    opener = FakeOpener(responses)
    pauses = []
    return Http(opener=opener, sleep=pauses.append), opener, pauses


def js(data):
    return json.dumps(data).encode()


class HttpTest(unittest.TestCase):
    def test_every_request_identifies_itself_and_pauses(self):
        opener = FakeOpener({"https://x/a": [(200, b"hola")]})
        pauses = []
        http = Http(opener=opener, sleep=pauses.append)
        self.assertEqual(http.get("https://x/a"), b"hola")
        self.assertEqual(opener.user_agents, ["ygo-edition-prices/1.0 (+https://github.com/LarryAviles/ygo-edition-prices)"])
        self.assertEqual(pauses, [0.15])

    def test_gzip_bodies_are_decompressed(self):
        http, _, _ = make_http(
            {"https://x/a": [(200, gzip.compress(b'{"a":1}'), {"Content-Encoding": "gzip"})]}
        )
        self.assertEqual(http.get_json("https://x/a"), {"a": 1})

    def test_a_passing_failure_is_retried(self):
        http, _, pauses = make_http(
            {"https://x/a": [urllib.error.URLError("caído"), (500, b""), (200, b"ok")]}
        )
        self.assertEqual(http.get("https://x/a"), b"ok")
        self.assertEqual(http.requests, 3)
        self.assertEqual(pauses, [0.15, 1.0, 0.15, 5.0, 0.15])

    def test_three_failures_give_up(self):
        http, _, pauses = make_http({"https://x/a": [(503, b"")] * 3})
        with self.assertRaises(FetchError) as caught:
            http.get("https://x/a")
        self.assertIn("https://x/a", str(caught.exception))
        self.assertEqual(http.requests, 3)
        self.assertEqual(config.RETRY_WAITS, (1.0, 5.0))
        self.assertEqual(pauses, [0.15, 1.0, 0.15, 5.0, 0.15])

    def test_not_found_is_not_retried(self):
        http, _, pauses = make_http({"https://x/a": [(404, b"")]})
        with self.assertRaises(NotFound):
            http.get("https://x/a")
        self.assertEqual(http.requests, 1)
        self.assertEqual(pauses, [0.15])

    def test_a_body_that_is_not_json_is_an_error(self):
        http, _, _ = make_http({"https://x/a": [(200, b"<html>")]})
        with self.assertRaises(FetchError):
            http.get_json("https://x/a")


class SourcesTest(unittest.TestCase):
    def test_last_updated_is_normalized(self):
        http, _, _ = make_http(
            {f"{config.TCGCSV_BASE}/last-updated.txt": [(200, b"2026-12-01T20:05:31+0000")]}
        )
        self.assertEqual(tcgcsv_last_updated(http), "2026-12-01T20:05:31Z")

    def test_last_updated_that_is_not_a_date_is_an_error(self):
        http, _, _ = make_http({f"{config.TCGCSV_BASE}/last-updated.txt": [(200, b"<html>")]})
        with self.assertRaises(FetchError):
            tcgcsv_last_updated(http)

    def test_published_stamp_is_none_before_the_first_publication(self):
        http, _, _ = make_http({f"{config.PAGES_BASE_URL}/v1/latest.json": [(404, b"")]})
        self.assertIsNone(published_stamp(http))

    def test_published_stamp_reads_latest_json(self):
        url = "https://larryaviles.github.io/ygo-edition-prices/v1/latest.json"
        http, opener, _ = make_http(
            {url: [(200, js({"schema": 1, "pricesAsOf": "2026-12-01T20:05:31Z"}))]}
        )
        self.assertEqual(published_stamp(http), "2026-12-01T20:05:31Z")
        self.assertEqual(opener.urls, [url])

    def test_tcgcsv_downloads_products_and_prices_of_every_group(self):
        groups = [tcg_group(1, "A"), tcg_group(2, "B")]
        responses = {f"{TCG}/groups": [(200, js({"success": True, "results": groups}))]}
        for gid in (1, 2):
            responses[f"{TCG}/{gid}/products"] = [
                (200, js({"success": True, "results": [tcg_product(gid * 10, "X", "A-001", "Common", gid)]}))
            ]
            responses[f"{TCG}/{gid}/prices"] = [
                (200, js({"success": True, "results": [tcg_price(gid * 10, "Normal", 1.5)]}))
            ]
        http, opener, _ = make_http(responses)
        got_groups, products, prices = download_tcgcsv(http)
        self.assertEqual(
            opener.urls,
            [
                f"{TCG}/groups",
                f"{TCG}/1/products",
                f"{TCG}/1/prices",
                f"{TCG}/2/products",
                f"{TCG}/2/prices",
            ],
        )
        self.assertEqual(got_groups, groups)
        self.assertEqual(sorted(products), [1, 2])
        self.assertEqual(prices[2][0]["productId"], 20)

    def test_a_tcgcsv_file_with_the_wrong_shape_stops_the_download(self):
        for body in (b"<html>", b'{"success": false, "results": []}', b'{"totalItems": 3}', b'{"results": {}}'):
            with self.subTest(body=body):
                responses = {
                    f"{TCG}/groups": [(200, js({"success": True, "results": [tcg_group(1, "A"), tcg_group(2, "B")]}))],
                    f"{TCG}/1/products": [(200, js({"success": True, "results": []}))],
                    f"{TCG}/1/prices": [(200, js({"success": True, "results": []}))],
                    f"{TCG}/2/products": [(200, js({"success": True, "results": []}))],
                    f"{TCG}/2/prices": [(200, body)],
                }
                http, _, _ = make_http(responses)
                with self.assertRaises(FetchError):
                    download_tcgcsv(http)

    def test_ygoprodeck_pages_until_total_rows(self):
        cards = [{"id": 100 + i, "name": f"C{i}"} for i in range(3)]
        meta = {"total_rows": 3}
        http, opener, _ = make_http(
            {
                f"{YGO}&num=2&offset=0": [(200, js({"data": cards[:2], "meta": meta}))],
                f"{YGO}&num=2&offset=2": [(200, js({"data": cards[2:], "meta": meta}))],
            }
        )
        self.assertEqual(download_ygoprodeck(http, page_size=2), cards)
        self.assertEqual(opener.urls, [f"{YGO}&num=2&offset=0", f"{YGO}&num=2&offset=2"])

    def test_a_ygoprodeck_page_that_brings_no_new_card_is_an_error(self):
        # Una API que ignora offset devuelve siempre la primera página.
        cards = [{"id": 100 + i, "name": f"C{i}"} for i in range(6)]
        first = (200, js({"data": cards[:2], "meta": {"total_rows": 6}}))
        http, opener, _ = make_http(
            {f"{YGO}&num=2&offset=0": [first], f"{YGO}&num=2&offset=2": [first], f"{YGO}&num=2&offset=4": [first]}
        )
        with self.assertRaises(FetchError):
            download_ygoprodeck(http, page_size=2)
        self.assertEqual(opener.urls, [f"{YGO}&num=2&offset=0", f"{YGO}&num=2&offset=2"])

    def test_ygoprodeck_cards_are_unique_by_id(self):
        cards = [{"id": 100 + i, "name": f"C{i}"} for i in range(4)]
        meta = {"total_rows": 4}
        http, _, _ = make_http(
            {
                f"{YGO}&num=2&offset=0": [(200, js({"data": cards[:2], "meta": meta}))],
                f"{YGO}&num=2&offset=2": [(200, js({"data": cards[1:3], "meta": meta}))],
                f"{YGO}&num=2&offset=3": [(200, js({"data": cards[3:], "meta": meta}))],
            }
        )
        self.assertEqual(download_ygoprodeck(http, page_size=2), cards)

    def test_a_ygoprodeck_card_without_an_id_is_an_error(self):
        for card in ({"name": "C0"}, {"id": None, "name": "C0"}, "C0"):
            with self.subTest(card=card):
                http, _, _ = make_http(
                    {f"{YGO}&num=2&offset=0": [(200, js({"data": [card], "meta": {"total_rows": 1}}))]}
                )
                with self.assertRaises(FetchError):
                    download_ygoprodeck(http, page_size=2)

    def test_an_empty_ygoprodeck_page_is_an_error(self):
        cards = [{"id": 100 + i, "name": f"C{i}"} for i in range(2)]
        meta = {"total_rows": 3}
        http, _, _ = make_http(
            {
                f"{YGO}&num=2&offset=0": [(200, js({"data": cards, "meta": meta}))],
                f"{YGO}&num=2&offset=2": [(200, js({"data": [], "meta": meta}))],
            }
        )
        with self.assertRaises(FetchError):
            download_ygoprodeck(http, page_size=2)

    def test_a_ygoprodeck_page_without_data_is_an_error(self):
        http, _, _ = make_http(
            {f"{YGO}&num=2&offset=0": [(200, js({"error": "nope", "meta": {"total_rows": 3}}))]}
        )
        with self.assertRaises(FetchError):
            download_ygoprodeck(http, page_size=2)


if __name__ == "__main__":
    unittest.main()
