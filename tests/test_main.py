import io
import json
import os
import tempfile
import unittest
from unittest import mock

from tests.samples import tcg_group, tcg_price, tcg_product, ygo_card
from tests.test_fetch import FakeOpener, js
from ygoprices import config
from ygoprices.__main__ import run
from ygoprices.fetch import Http

STAMP = "2026-12-01T20:05:31+0000"
STAMP_Z = "2026-12-01T20:05:31Z"
TCG = f"{config.TCGCSV_BASE}/tcgplayer/{config.TCGCSV_CATEGORY}"
YGO = f"{config.YGOPRODECK_BASE}/cardinfo.php?misc=yes"
LATEST = f"{config.PAGES_BASE_URL}/v1/latest.json"

GROUPS = [tcg_group(1, "Sample Set")]
PRODUCTS = [
    tcg_product(10, "Dark Magician", "SDY-006", "Ultra Rare"),
    tcg_product(11, "Blue-Eyes White Dragon", "SDK-001", "Ultra Rare"),
]
PRICES = [tcg_price(10, "1st Edition", 12.5), tcg_price(11, "1st Edition", 30.0)]
CARDS = [
    {**ygo_card("Dark Magician", [("SDY-006", "Ultra Rare")]), "id": 46986414},
    {**ygo_card("Blue-Eyes White Dragon", [("SDK-001", "Ultra Rare")]), "id": 89631139},
]


def explode(request, timeout=None):
    raise AssertionError("No debía hacer ninguna petición")


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as handle:
        json.dump(data, handle)


def network_responses(stamp_published=None):
    responses = {
        f"{config.TCGCSV_BASE}/last-updated.txt": [(200, STAMP.encode())],
        LATEST: [(404, b"")] if stamp_published is None
        else [(200, js({"schema": 1, "pricesAsOf": stamp_published}))],
        f"{TCG}/groups": [(200, js({"success": True, "results": GROUPS}))],
        f"{TCG}/1/products": [(200, js({"success": True, "results": PRODUCTS}))],
        f"{TCG}/1/prices": [(200, js({"success": True, "results": PRICES}))],
        f"{YGO}&num=2000&offset=0": [(200, js({"data": CARDS[:1], "meta": {"total_rows": 2}}))],
        f"{YGO}&num=2000&offset=1": [(200, js({"data": CARDS[1:], "meta": {"total_rows": 2}}))],
    }
    return responses


class RunTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dump = os.path.join(self.tmp.name, "dump")
        self.out = os.path.join(self.tmp.name, "site")
        self.github_output = os.path.join(self.tmp.name, "github_output")
        tcg = os.path.join(self.dump, "tcgcsv")
        os.makedirs(tcg)
        with open(os.path.join(tcg, "last-updated.txt"), "w") as handle:
            handle.write(STAMP + "\n")
        write_json(os.path.join(tcg, "groups.json"), {"success": True, "results": GROUPS})
        write_json(os.path.join(tcg, "groups", "1-products.json"), {"success": True, "results": PRODUCTS})
        write_json(os.path.join(tcg, "groups", "1-prices.json"), {"success": True, "results": PRICES})
        write_json(os.path.join(self.dump, "ygopro", "page-0.json"),
                   {"data": CARDS, "meta": {"total_rows": 2}})
        for name, value in (("MIN_CARDS", 1), ("MIN_PRODUCTS", 1)):
            patcher = mock.patch.object(config, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        env = mock.patch.dict(os.environ, {"GITHUB_OUTPUT": self.github_output})
        env.start()
        self.addCleanup(env.stop)

    def github_lines(self):
        if not os.path.exists(self.github_output):
            return []
        with open(self.github_output) as handle:
            return handle.read().split()

    def network_http(self, responses):
        opener = FakeOpener(responses)
        return Http(opener=opener, sleep=lambda seconds: None)

    def no_network(self):
        return Http(opener=explode, sleep=lambda seconds: None)

    def test_from_dump_writes_the_site_without_any_request(self):
        output = io.StringIO()
        http = Http(opener=explode, sleep=lambda seconds: None)
        code = run(["--out", self.out, "--from-dump", self.dump], http=http, out=output)
        self.assertEqual(code, 0)
        for relative in ("v1/latest.json", "v1/prices.json", "summary.md", "unmatched.tsv"):
            self.assertTrue(os.path.exists(os.path.join(self.out, relative)), relative)
        with open(os.path.join(self.out, "v1", "prices.json")) as handle:
            prices = json.load(handle)
        self.assertEqual(prices["schema"], 1)
        self.assertEqual(prices["pricesAsOf"], STAMP_Z)
        self.assertEqual(
            prices["editions"],
            [["SDK-001", "Ultra Rare", [["1st Edition", 3000, 11]]],
             ["SDY-006", "Ultra Rare", [["1st Edition", 1250, 10]]]],
        )
        self.assertEqual(http.requests, 0)
        self.assertIn("Resumen", output.getvalue())
        self.assertEqual(self.github_lines(), ["published=true"])

    def test_an_unchanged_stamp_stops_before_downloading(self):
        http = self.network_http(network_responses(stamp_published=STAMP_Z))
        output = io.StringIO()
        self.assertEqual(run(["--out", self.out], http=http, out=output), 0)
        self.assertEqual(http.requests, 2)
        self.assertFalse(os.path.exists(self.out))
        self.assertEqual(self.github_lines(), ["published=false"])

    def test_force_downloads_even_if_the_stamp_did_not_change(self):
        http = self.network_http(network_responses(stamp_published=STAMP_Z))
        self.assertEqual(run(["--out", self.out, "--force"], http=http, out=io.StringIO()), 0)
        self.assertTrue(os.path.exists(os.path.join(self.out, "v1", "prices.json")))
        self.assertEqual(self.github_lines(), ["published=true"])

    def test_a_new_stamp_downloads_and_publishes(self):
        http = self.network_http(network_responses(stamp_published="2026-11-30T20:00:00Z"))
        self.assertEqual(run(["--out", self.out], http=http, out=io.StringIO()), 0)
        with open(os.path.join(self.out, "v1", "latest.json")) as handle:
            self.assertEqual(json.load(handle)["pricesAsOf"], STAMP_Z)

    def test_a_failed_download_writes_nothing_and_exits_with_one(self):
        responses = network_responses()
        responses[f"{TCG}/1/prices"] = [(500, b"")] * 3
        http = self.network_http(responses)
        output = io.StringIO()
        self.assertEqual(run(["--out", self.out], http=http, out=output), 1)
        self.assertFalse(os.path.exists(os.path.join(self.out, "v1")))
        self.assertIn(f"{TCG}/1/prices", output.getvalue())
        self.assertNotIn("Traceback", output.getvalue())

    def test_ygoprodeck_is_downloaded_before_any_tcgcsv_group(self):
        http = self.network_http(network_responses())
        self.assertEqual(run(["--out", self.out], http=http, out=io.StringIO()), 0)
        urls = http.opener.urls
        catalog = [index for index, url in enumerate(urls) if "cardinfo.php" in url]
        self.assertEqual(len(catalog), 2)
        self.assertLess(max(catalog), urls.index(f"{TCG}/groups"))

    def test_a_ygoprodeck_failure_never_reaches_tcgcsv_groups(self):
        failing = network_responses()
        failing[f"{YGO}&num=2000&offset=0"] = [(500, b"")] * 3
        for case, responses, min_cards in (("caída", failing, 1), ("pocas cartas", network_responses(), 3)):
            with self.subTest(case=case), mock.patch.object(config, "MIN_CARDS", min_cards):
                http = self.network_http(responses)
                output = io.StringIO()
                self.assertEqual(run(["--out", self.out], http=http, out=output), 1)
                self.assertEqual([url for url in http.opener.urls if url.startswith(TCG)], [])
                self.assertFalse(os.path.exists(self.out))
                self.assertIn("ygoprodeck", output.getvalue().lower())
                self.assertEqual(len(output.getvalue().strip().splitlines()), 1)
                self.assertEqual(self.github_lines(), [])

    def test_a_broken_dump_exits_with_one(self):
        os.remove(os.path.join(self.dump, "tcgcsv", "groups.json"))
        output = io.StringIO()
        http = self.no_network()
        self.assertEqual(run(["--out", self.out, "--from-dump", self.dump], http=http, out=output), 1)
        self.assertFalse(os.path.exists(os.path.join(self.out, "v1")))
        self.assertIn("groups.json", output.getvalue())

    def test_problems_leave_diagnostics_without_v1_and_exit_with_one(self):
        write_json(os.path.join(self.dump, "tcgcsv", "groups", "1-products.json"),
                   {"success": True, "results": PRODUCTS[:1]})
        output = io.StringIO()
        with mock.patch.object(config, "MIN_MARKET_SHARE", 1.01):
            code = run(["--out", self.out, "--from-dump", self.dump], http=self.no_network(), out=output)
        self.assertEqual(code, 1)
        self.assertFalse(os.path.exists(os.path.join(self.out, "v1")))
        with open(os.path.join(self.out, "summary.md")) as handle:
            text = handle.read()
        self.assertIn("Resumen de la corrida", text)
        self.assertIn("No se publicó", text)
        self.assertIn("precio de mercado", text)
        with open(os.path.join(self.out, "unmatched.tsv")) as handle:
            self.assertEqual(handle.read(), "Blue-Eyes White Dragon\tSDK-001\tUltra Rare\tno_code\n")
        self.assertIn(text, output.getvalue())
        self.assertEqual(self.github_lines(), [])


if __name__ == "__main__":
    unittest.main()
