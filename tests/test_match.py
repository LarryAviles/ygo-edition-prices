import unittest

from tests.samples import ygo_card
from ygoprices.match import match_editions
from ygoprices.products import Product


def ids(result):
    return {(m.code, m.rarity): [p.product_id for p in m.products] for m in result.matched}


ASH = "Ash Blossom & Joyous Spring"

def product(pid, name, number, rarity, group="Set", prices=(("1st Edition", 100),)):
    return Product(pid, name, group, number, rarity, tuple(prices))

class MatchTest(unittest.TestCase):
    def test_exact_code_and_rarity(self):
        result = match_editions([ygo_card(ASH, [("DUDE-EN003", "Ultra Rare")])],
                                [product(1, ASH, "DUDE-EN003", "Ultra Rare"), product(2, ASH, "DUDE-EN003", "Secret Rare")])
        self.assertEqual(ids(result), {("DUDE-EN003", "Ultra Rare"): [1]})
        self.assertEqual(result.stats["exact"], 1)

    def test_the_code_matches_without_case_but_is_never_rewritten(self):
        products = [product(1, "4-Starred Ladybug of Doom", "PSV-088", "Common"),
                    product(2, "4-Starred Ladybug of Doom", "PSV-EN088", "Common")]
        result = match_editions([ygo_card("4-Starred Ladybug of Doom",
                                          [("psv-088", "Common"), ("PSV-E088", "Common"), ("PSV-EN088", "Common")])], products)
        self.assertEqual(ids(result), {("psv-088", "Common"): [1], ("PSV-EN088", "Common"): [2]})
        self.assertEqual(result.unmatched, [("4-Starred Ladybug of Doom", "PSV-E088", "Common", "no_code")])

    def test_a_product_with_another_name_is_discarded(self):
        result = match_editions([ygo_card("Amazoness Archer", [("LON-EN032", "Common")])],
                                [product(1, "Amazon Archer", "LON-EN032", "Common")])
        self.assertEqual(ids(result), {})
        self.assertEqual(result.unmatched[0][3], "name_mismatch")

    def test_the_name_ignores_what_tcgplayer_adds_in_parentheses(self):
        result = match_editions([ygo_card(ASH, [("RA01-EN008", "Ultra Rare")])],
                                [product(1, ASH + " (UR)", "RA01-EN008", "Ultra Rare")])
        self.assertEqual(ids(result), {("RA01-EN008", "Ultra Rare"): [1]})

    def test_an_alias_is_used_only_without_a_direct_match(self):
        products = [product(1, ASH, "RA01-EN008", "Prismatic Ultimate Rare"), product(2, ASH, "RA01-EN008", "Ultra Rare")]
        result = match_editions([ygo_card(ASH, [("RA01-EN008", "Ultimate Rare"), ("RA01-EN008", "Ultra Rare")])], products)
        self.assertEqual(ids(result), {("RA01-EN008", "Ultimate Rare"): [1], ("RA01-EN008", "Ultra Rare"): [2]})
        self.assertEqual((result.stats["alias"], result.stats["exact"]), (1, 1))

    def test_a_direct_match_wins_over_the_alias(self):
        products = [product(1, ASH, "X-EN001", "Ultimate Rare"), product(2, ASH, "X-EN001", "Prismatic Ultimate Rare")]
        result = match_editions([ygo_card(ASH, [("X-EN001", "Ultimate Rare")])], products)
        self.assertEqual(ids(result), {("X-EN001", "Ultimate Rare"): [1]})

    def test_a_junk_rarity_takes_the_single_candidate(self):
        result = match_editions([ygo_card(ASH, [("L5DD-ENC09", "2")])], [product(1, ASH, "L5DD-ENC09", "Common")])
        self.assertEqual(ids(result), {("L5DD-ENC09", "2"): [1]})
        self.assertEqual(result.stats["single"], 1)

    def test_the_single_candidate_needs_one_edition_with_that_code_and_one_rarity(self):
        two_rarities = [product(1, ASH, "A-EN001", "Common"), product(2, ASH, "A-EN001", "Ultra Rare")]
        self.assertEqual(ids(match_editions([ygo_card(ASH, [("A-EN001", "New")])], two_rarities)), {})
        one = [product(1, ASH, "A-EN001", "Common")]
        result = match_editions([ygo_card(ASH, [("A-EN001", "New"), ("A-EN001", "Reprint")])], one)
        self.assertEqual(ids(result), {})
        self.assertEqual([u[3] for u in result.unmatched], ["no_rarity", "no_rarity"])

    def test_two_products_for_one_edition_are_both_kept(self):
        products = [product(1, "7 Colored Fish", "MRD-EN098", "Common", "Metal Raiders (25th Anniversary Edition)"),
                    product(2, "7 Colored Fish", "MRD-EN098", "Common", "Metal Raiders (Worldwide English)")]
        result = match_editions([ygo_card("7 Colored Fish", [("MRD-EN098", "Common")])], products)
        self.assertEqual(ids(result), {("MRD-EN098", "Common"): [1, 2]})

    def test_a_key_shared_by_two_cards_is_not_published(self):
        products = [product(1, "Card A", "BLCR-EN015", "Secret Rare"), product(2, "Card B", "BLCR-EN015", "Secret Rare")]
        result = match_editions([ygo_card("Card A", [("BLCR-EN015", "Secret Rare")]),
                                 ygo_card("Card B", [("BLCR-EN015", "Secret Rare")])], products)
        self.assertEqual(ids(result), {})
        self.assertEqual(result.stats["shared_key"], 2)

    def test_the_same_card_listing_a_key_twice_publishes_it_once(self):
        result = match_editions([ygo_card(ASH, [("A-EN001", "Common"), ("A-EN001", "Common")])], [product(1, ASH, "A-EN001", "Common")])
        self.assertEqual(len(result.matched), 1)

    def test_cards_without_sets_and_empty_fields_do_not_break_the_run(self):
        cards = [{"name": "No Sets"}, {"name": "Null Sets", "card_sets": None},
                 ygo_card(ASH, [("", "Common"), ("A-EN001", "")])]
        result = match_editions(cards, [product(1, ASH, "A-EN001", "Common")])
        self.assertEqual(ids(result), {("A-EN001", ""): [1]})
        self.assertEqual(result.stats["editions"], 2)

    def test_stats_add_up(self):
        result = match_editions([ygo_card(ASH, [("A-EN001", "Common"), ("B-EN001", "Common")])], [product(1, ASH, "A-EN001", "Common")])
        s = result.stats
        self.assertEqual(s["editions"], s["exact"] + s["alias"] + s["single"] + s["no_code"] + s["name_mismatch"] + s["no_rarity"] + s["shared_key"])

    def test_the_single_candidate_counts_codes_without_case_or_spaces(self):
        result = match_editions([ygo_card(ASH, [("psv-088", "2"), ("PSV-088", "3")])],
                                [product(1, ASH, "PSV-088", "Common")])
        self.assertEqual(ids(result), {})
        self.assertEqual([u[3] for u in result.unmatched], ["no_rarity", "no_rarity"])
