"""Constantes."""
from __future__ import annotations

DOMAIN = "collecte_dechets"

CONF_HOST = "host"
CONF_COMMUNE_SEARCH = "commune"
CONF_COMMUNE = "code_insee"
CONF_COMMUNE_NAME = "commune_nom"
CONF_ADDRESS_SEARCH = "adresse"
CONF_ADDRESS_ID = "adresse_id"
CONF_ADDRESS_LABEL = "adresse_libelle"
CONF_EVENING_HOUR = "heure_veille"

DEFAULT_EVENING_HOUR = 12  # « à sortir » dès midi la veille

DAYS_BEFORE = 7
DAYS_AFTER = 365
UPDATE_HOURS = 6
