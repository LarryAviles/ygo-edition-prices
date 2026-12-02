"""Datos de muestra con la forma de TCGCSV y YGOPRODeck."""


def tcg_product(product_id, name, number, rarity, group_id=1):
    return {
        "productId": product_id,
        "name": name,
        "groupId": group_id,
        "extendedData": [
            {"name": "Number", "displayName": "Number", "value": number},
            {"name": "Rarity", "displayName": "Rarity", "value": rarity},
        ],
    }


def tcg_price(product_id, sub_type, market, low=None):
    return {
        "productId": product_id,
        "subTypeName": sub_type,
        "marketPrice": market,
        "lowPrice": low,
        "midPrice": None,
        "highPrice": None,
        "directLowPrice": None,
    }


def tcg_group(group_id, name):
    return {"groupId": group_id, "name": name, "abbreviation": "", "categoryId": 2}


def ygo_card(name, sets):
    return {
        "name": name,
        "card_sets": [
            {"set_code": code, "set_rarity": rarity, "set_name": "Sample Set"}
            for code, rarity in sets
        ],
    }
