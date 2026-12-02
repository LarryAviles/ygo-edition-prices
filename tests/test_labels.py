import unittest

from ygoprices.labels import edition_prices
from ygoprices.products import Product


class EditionPricesTest(unittest.TestCase):
    def test_one_product_with_two_printings_in_fixed_order(self):
        p = Product(131518, "Ash", "Maximum Crisis", "MACR-EN036", "Secret Rare", (("Unlimited", 1361), ("1st Edition", 1902)))
        self.assertEqual(edition_prices([p]), [["1st Edition", 1902, 131518], ["Unlimited", 1361, 131518]])

    def test_a_single_product_never_gets_a_suffix(self):
        p = Product(1, "Ash (UR)", "Set (2020 Date Reprint)", "A-EN001", "Ultra Rare", (("1st Edition", 253),))
        self.assertEqual(edition_prices([p]), [["1st Edition", 253, 1]])

    def test_same_name_in_two_sets_is_told_apart_by_the_set(self):
        a = Product(2, "7 Colored Fish", "Metal Raiders (Worldwide English)", "MRD-EN098", "Common", (("Unlimited", 129),))
        b = Product(1, "7 Colored Fish", "Metal Raiders (25th Anniversary Edition)", "MRD-EN098", "Common", (("Unlimited", 21),))
        self.assertEqual(edition_prices([a, b]), [["Unlimited · 25th Anniversary Edition", 21, 1],
                                                  ["Unlimited · Worldwide English", 129, 2]])

    def test_an_original_without_parentheses_keeps_the_plain_label(self):
        a = Product(1, "X", "Retro Pack 2", "RP02-EN022", "Common", (("Unlimited", 17),))
        b = Product(2, "X", "Retro Pack 2 (2020 Date Reprint)", "RP02-EN022", "Common", (("Unlimited", 12),))
        self.assertEqual([row[0] for row in edition_prices([a, b])], ["Unlimited", "Unlimited · 2020 Date Reprint"])

    def test_different_names_are_told_apart_by_the_name(self):
        a = Product(1, "Ash", "Maximum Gold", "MAGO-EN011", "Premium Gold Rare", (("1st Edition", 862),))
        b = Product(2, "Ash (Alternate Art)", "Maximum Gold", "MAGO-EN011", "Premium Gold Rare", (("1st Edition", 489),))
        self.assertEqual([row[0] for row in edition_prices([a, b])], ["1st Edition", "1st Edition · Alternate Art"])

    def test_a_product_without_market_price_keeps_its_id(self):
        self.assertEqual(edition_prices([Product(22107, "7 Completed", "S", "PSV-EN004", "Common", (("Unlimited", None),))]),
                         [["Unlimited", None, 22107]])
        self.assertEqual(edition_prices([Product(5, "A", "S", "S-EN001", "Common", ())]), [["No price", None, 5]])

    def test_a_repeated_label_adds_the_set_parenthetical_to_every_product(self):
        v1 = Product(161927, "Blue-Eyes White Dragon (Version 1)", "Legendary Collection Kaiba", "LCKC-EN001",
                     "Ultra Rare", (("1st Edition", 242), ("Unlimited", 157)))
        v2 = Product(162087, "Blue-Eyes White Dragon (Version 2)", "Legendary Collection Kaiba", "LCKC-EN001",
                     "Ultra Rare", (("Unlimited", 1212),))
        reprint = Product(658907, "Blue-Eyes White Dragon (Version 1)", "Legendary Collection Kaiba (2020 Date Reprint)",
                          "LCKC-EN001", "Ultra Rare", (("Unlimited", 94),))
        self.assertEqual(edition_prices([reprint, v2, v1]), [
            ["1st Edition · Version 1", 242, 161927],
            ["Unlimited · Version 1", 157, 161927],
            ["Unlimited · Version 2", 1212, 162087],
            ["Unlimited · Version 1, 2020 Date Reprint", 94, 658907],
        ])

    def test_several_parentheticals_in_the_name_are_joined_with_a_comma(self):
        a = Product(1, "Ash", "S", "S-EN001", "Secret Rare", (("1st Edition", 900),))
        b = Product(2, "Ash (Alternate Art) (Secret Rare)", "S", "S-EN001", "Secret Rare", (("1st Edition", 500),))
        self.assertEqual([row[0] for row in edition_prices([a, b])],
                         ["1st Edition", "1st Edition · Alternate Art, Secret Rare"])

    def test_empty_parentheticals_never_leave_a_dangling_separator(self):
        a = Product(1, "Foo ( )", "S", "S-EN001", "Common", (("Unlimited", 10),))
        b = Product(2, "Foo ( Alternate Art )", "S", "S-EN001", "Common", (("Unlimited", 20),))
        self.assertEqual([row[0] for row in edition_prices([a, b])], ["Unlimited", "Unlimited · Alternate Art"])

    def test_unknown_sub_types_go_last(self):
        p = Product(1, "A", "S", "S-EN001", "Common", (("Zeta", 3), ("Normal", 2), ("Alfa", 4), ("Limited", 1)))
        self.assertEqual([row[0] for row in edition_prices([p])], ["Limited", "Normal", "Alfa", "Zeta"])


if __name__ == "__main__":
    unittest.main()
