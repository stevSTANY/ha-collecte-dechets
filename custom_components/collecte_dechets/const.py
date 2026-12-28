"""Constantes de l'intégration."""
from datetime import timedelta

DOMAIN = "collecte_dechets"
CONF_CITY = "city"
CONF_CITY_CODE = "city_code"
CONF_ADDRESS = "address"
CONF_ADDRESS_ID = "address_id"
CONF_HOUSING = "housing"
HOUSINGS = ("individual_housing", "collective_housing")
# Le calendrier change très peu : deux lectures par jour suffisent.
UPDATE_INTERVAL = timedelta(hours=12)
# Service en panne : le dernier calendrier lu sert encore pendant ce temps.
CACHE_MAX_AGE = timedelta(days=30)
DAYS_BEFORE = 31
DAYS_AFTER = 400

# Code Publidata → (nom, icône)
WASTE = {
    "omr": ("Ordures ménagères", "mdi:trash-can"),
    "emb": ("Emballages", "mdi:recycle"),
    "verre": ("Verre", "mdi:bottle-soda"),
    "dv": ("Déchets verts", "mdi:leaf"),
    "bio": ("Biodéchets", "mdi:food-apple"),
    "alim": ("Déchets alimentaires", "mdi:food-apple"),
    "enc": ("Encombrants", "mdi:sofa"),
    "jrm": ("Papiers", "mdi:newspaper"),
    "sapin": ("Sapins", "mdi:pine-tree"),
    "deee": ("Appareils électriques", "mdi:washing-machine"),
}


def label(code: str) -> str:
    return WASTE[code][0] if code in WASTE else code.capitalize()


def icon(code: str) -> str:
    return WASTE[code][1] if code in WASTE else "mdi:delete"
