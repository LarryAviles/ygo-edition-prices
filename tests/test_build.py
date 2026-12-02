import json
import unittest

from ygoprices.build import build_files, market_share, normalize_stamp, problems, summary, unmatched_tsv
from ygoprices.match import Matched, MatchResult
from ygoprices.products import Product


def result_with(matched, editions=None):
    return MatchResult(matched=matched, unmatched=[], stats={"editions": editions if editions is not None else len(matched),
                       "exact": len(matched), "alias": 0, "single": 0, "no_code": 0, "name_mismatch": 0, "no_rarity": 0, "shared_key": 0})


RA01 = Matched("RA01-EN008", "Super Rare", [Product(524809, "Ash", "S", "RA01-EN008", "Super Rare", (("1st Edition", 203),))])
PSV = Matched("PSV-EN004", "Common", [Product(22107, "7 Completed", "S", "PSV-EN004", "Common", (("Unlimited", None),))])


class FilesTest(unittest.TestCase):
    def test_the_two_files_follow_the_contract(self):
        latest, prices = build_files(result_with([RA01, PSV]), "2026-12-01T20:05:31Z")
        self.assertEqual(json.loads(latest), {"schema": 1, "pricesAsOf": "2026-12-01T20:05:31Z"})
        self.assertEqual(json.loads(prices), {
            "schema": 1, "pricesAsOf": "2026-12-01T20:05:31Z",
            "editions": [["PSV-EN004", "Common", [["Unlimited", None, 22107]]],
                         ["RA01-EN008", "Super Rare", [["1st Edition", 203, 524809]]]]})
        self.assertNotIn(b" ", latest)

    def test_code_and_rarity_are_written_exactly_as_ygoprodeck_gives_them(self):
        odd = Matched("l5dd-enc09", "2", RA01.products)
        _, prices = build_files(result_with([odd]), "2026-12-01T20:05:31Z")
        self.assertEqual(json.loads(prices)["editions"][0][:2], ["l5dd-enc09", "2"])

    def test_normalize_stamp(self):
        self.assertEqual(normalize_stamp("2026-12-01T20:05:31+0000\n"), "2026-12-01T20:05:31Z")
        self.assertEqual(normalize_stamp("2026-12-01T15:05:31-0500"), "2026-12-01T20:05:31Z")
        for bad in ("", "<html>", "2026-12-01"):
            with self.assertRaises(ValueError):
                normalize_stamp(bad)


class ProblemsTest(unittest.TestCase):
    def test_market_share_counts_editions_with_a_real_price(self):
        self.assertEqual(market_share(result_with([RA01, PSV], editions=4)), 0.25)
        self.assertEqual(market_share(result_with([], editions=0)), 0.0)

    def test_a_good_run_has_no_problems(self):
        self.assertEqual(problems(result_with([RA01] * 95, editions=100), 14709, 47013), [])

    def test_below_ninety_percent_does_not_publish(self):
        found = problems(result_with([RA01] * 89, editions=100), 14709, 47013)
        self.assertEqual(len(found), 1)
        self.assertIn("89.0%", found[0])

    def test_a_source_with_less_than_half_does_not_publish(self):
        self.assertEqual(len(problems(result_with([RA01] * 95, editions=100), 6999, 47013)), 1)
        self.assertEqual(len(problems(result_with([RA01] * 95, editions=100), 14709, 22999)), 1)


class ReportTest(unittest.TestCase):
    def test_summary_and_unmatched_list(self):
        result = result_with([RA01], editions=2)
        result.unmatched.append(("Aqua Madoor", "LOB-E021", "Rare", "no_code"))
        self.assertIn("50.0%", summary(result))
        self.assertEqual(unmatched_tsv(result), "Aqua Madoor\tLOB-E021\tRare\tno_code\n")
