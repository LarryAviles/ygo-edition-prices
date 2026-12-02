import unittest

from tests.samples import tcg_group, tcg_price, tcg_product
from ygoprices.products import (
    Product,
    load_products,
    norm_name,
    norm_rarity,
    parentheticals,
    to_cents,
)


class NormalizationTest(unittest.TestCase):
    def test_rarity_ignores_case_and_punctuation(self):
        self.assertEqual(norm_rarity("Collector's Rare"), "collectorsrare")
        self.assertEqual(norm_rarity("Ultra Pharaoh’s Rare"), norm_rarity("Ultra Pharaoh's Rare"))
        self.assertEqual(norm_rarity(""), "")

    def test_name_drops_what_tcgplayer_adds_in_parentheses(self):
        self.assertEqual(norm_name("Ash Blossom & Joyous Spring (UR)"), norm_name("Ash Blossom & Joyous Spring"))
        self.assertEqual(norm_name("Ash Blossom & Joyous Spring  (Alternate Art) (Secret Rare)"), "ashblossomjoyousspring")
        self.assertNotEqual(norm_name("Amazon Archer"), norm_name("Amazoness Archer"))

    def test_parentheticals(self):
        self.assertEqual(parentheticals("Metal Raiders (25th Anniversary Edition)"), ["25th Anniversary Edition"])
        self.assertEqual(parentheticals("X (Alternate Art) (Secret Rare)"), ["Alternate Art", "Secret Rare"])
        self.assertEqual(parentheticals("Retro Pack 2"), [])


class CentsTest(unittest.TestCase):
    def test_rounds_half_up_without_float_error(self):
        self.assertEqual(to_cents(2.03), 203)
        self.assertEqual(to_cents(2.675), 268)
        self.assertEqual(to_cents(0.285), 29)
        self.assertEqual(to_cents(43.46), 4346)
        self.assertEqual(to_cents(100000), 10000000)

    def test_missing_or_not_positive_is_none(self):
        for value in (None, 0, 0.0, -1.5, "abc", 0.004):
            self.assertIsNone(to_cents(value), value)


class LoadProductsTest(unittest.TestCase):
    def test_keeps_cards_and_drops_sealed_product(self):
        groups = [tcg_group(1, "Maximum Crisis")]
        prods = {1: [tcg_product(10, "Ash Blossom & Joyous Spring", " macr-en036 ", "Secret Rare"),
                     {"productId": 11, "name": "Maximum Crisis Booster Box", "groupId": 1, "extendedData": []}]}
        prices = {1: [tcg_price(10, "1st Edition", 19.02), tcg_price(10, "Unlimited", 13.61), tcg_price(11, "1st Edition", 80.0)]}
        self.assertEqual(load_products(groups, prods, prices), [
            Product(10, "Ash Blossom & Joyous Spring", "Maximum Crisis", "MACR-EN036", "Secret Rare",
                    (("1st Edition", 1902), ("Unlimited", 1361)))])

    def test_a_product_without_price_rows_or_market_price_is_kept(self):
        groups = [tcg_group(1, "Set")]
        prods = {1: [tcg_product(10, "A", "S-EN001", "Common"), tcg_product(12, "B", "S-EN002", "Common")]}
        prices = {1: [tcg_price(12, "Unlimited", None, low=0.5)]}
        loaded = load_products(groups, prods, prices)
        self.assertEqual(loaded[0].prices, ())
        self.assertEqual(loaded[1].prices, (("Unlimited", None),))

    def test_a_missing_or_blank_sub_type_is_unknown(self):
        groups = [tcg_group(1, "Set")]
        prods = {1: [tcg_product(10, "A", "S-EN001", "Common")]}
        missing = tcg_price(10, "x", 1.0)
        del missing["subTypeName"]
        rows = [missing, tcg_price(10, None, 2.0), tcg_price(10, 7, 3.0), tcg_price(10, "  ", 4.0)]
        loaded = load_products(groups, prods, {1: rows})
        self.assertEqual(loaded[0].prices, (("Unknown", 100), ("Unknown", 200), ("Unknown", 300), ("Unknown", 400)))

    def test_a_group_without_files_contributes_nothing(self):
        self.assertEqual(load_products([tcg_group(1, "Set")], {}, {}), [])
