"""Tests sur des réponses réelles du portail SMICTOM d'Alsace Centrale (20/12/2026)."""
from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import async_fire_time_changed
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse

from custom_components.collecte_dechets import api
from custom_components.collecte_dechets.coordinator import day_text, to_put_out

HOST = "mesdechets-smictom-alsacecentrale.collect-iv.fr"
BASE = f"https://{HOST}/api/public"
ADDRESS_ID = "0f4e7a1c-5b2d-4c3e-9a8f-1d2c3b4a5e6f"
PARIS = ZoneInfo("Europe/Paris")

COMMUNES = [{"codeInsee": "67999", "libelle": "VILLE-EXEMPLE", "codePostal": "67999"}]
ADRESSES = [{"id": ADDRESS_ID, "codeInsee": "67999", "libelle": "12 RUE DES LILAS 67999 VILLE-EXEMPLE",
             "longitude": 7.0, "latitude": 48.0}]


def _c(d, flux):
    color = "#777777" if "Gris" in flux else "#FFCC33"
    return {"date": d, "fluxLibelle": flux, "fluxImage": "BAC", "fluxCouleur": color,
            "fluxCouleurSecondaire": "#6E6E6D", "typeLibelle": None}


GRIS, JAUNE = "Bac Gris (OMR)", "Bac jaune (TRI)"
CALENDRIER = {"dossierId": None, "collectes": [
    _c("2026-12-16", GRIS), _c("2026-12-18", JAUNE), _c("2026-12-23", GRIS), _c("2026-12-30", GRIS),
    _c("2027-01-06", GRIS), _c("2027-01-13", GRIS), _c("2027-01-02", JAUNE), _c("2027-01-08", JAUNE),
    _c("2027-01-20", GRIS), _c("2027-01-22", JAUNE),
]}


def test_parse_and_group():
    cols = api.parse_calendar(CALENDRIER)
    assert [c.day for c in cols][:3] == [date(2026, 12, 16), date(2026, 12, 18), date(2026, 12, 23)]
    streams = api.group_streams(cols)
    assert set(streams) == {"bac_gris", "bac_jaune"}
    assert streams["bac_jaune"].color == "#FFCC33"
    assert api.parse_communes(COMMUNES)[0].label == "VILLE-EXEMPLE (67999)"
    assert api.parse_addresses(ADRESSES)[0].id == ADDRESS_ID
    assert api.normalize_host(f"https://{HOST}/tabs/home") == HOST


def test_put_out_rules():
    cols = api.parse_calendar(CALENDRIER)
    # Veille à 11 h : pas encore ; à 18 h : oui (bac gris du 23)
    assert to_put_out(cols, datetime(2026, 12, 22, 11, tzinfo=PARIS), 12)[1] == []
    day, items = to_put_out(cols, datetime(2026, 12, 22, 18, tzinfo=PARIS), 12)
    assert day == date(2026, 12, 23) and [c.stream for c in items] == [GRIS]
    # Le matin même avant 10 h : toujours affiché ; après : non
    assert to_put_out(cols, datetime(2026, 12, 23, 7, tzinfo=PARIS), 12)[1]
    assert to_put_out(cols, datetime(2026, 12, 23, 10, tzinfo=PARIS), 12)[1] == []
    # Jour férié : bac jaune décalé au samedi 2 janvier
    assert to_put_out(cols, datetime(2027, 1, 1, 20, tzinfo=PARIS), 12)[0] == date(2027, 1, 2)
    assert day_text(date(2026, 12, 23), date(2026, 12, 22)) == "demain"
    assert day_text(date(2027, 1, 2), date(2026, 12, 20)) == "samedi 2 janvier"


async def _api(method, url, data):
    path = url.path.split("/api/public/")[1]
    if path == "referentiel/communes":
        return AiohttpClientMockResponse(method, url, json=COMMUNES)
    if path == "referentiel/adresses":
        return AiohttpClientMockResponse(method, url, json=ADRESSES)
    if path == "calendrier":
        assert url.query["adresseId"] == ADDRESS_ID
        return AiohttpClientMockResponse(method, url, json=CALENDRIER)
    return AiohttpClientMockResponse(method, url, status=404)


@pytest.mark.freeze_time("2026-12-22 17:00:00+00:00")  # 18 h à Paris, veille du bac gris
async def test_flow_and_entities(hass: HomeAssistant, enable_custom_integrations, aioclient_mock, freezer):
    await hass.config.async_set_time_zone("Europe/Paris")
    for path in ("referentiel/communes", "referentiel/adresses", "calendrier"):
        aioclient_mock.get(f"{BASE}/{path}", side_effect=_api)

    result = await hass.config_entries.flow.async_init("collecte_dechets", context={"source": "user"})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": f"https://{HOST}/", "commune": "Ville"}
    )
    assert result["step_id"] == "adresse"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"adresse": "12 rue des lilas"})
    assert result["type"] == "create_entry", result
    assert result["title"] == "12 Rue Des Lilas 67999 Ville-Exemple"
    await hass.async_block_till_done()

    gris = hass.states.get("sensor.collecte_des_dechets_bac_gris_omr")
    assert gris.state == "2026-12-23" and gris.attributes["quand"] == "demain"
    jaune = hass.states.get("sensor.collecte_des_dechets_bac_jaune_tri")
    assert jaune.state == "2027-01-02" and jaune.attributes["jours_restants"] == 11
    assert hass.states.get("sensor.collecte_des_dechets_prochaine_collecte").state == GRIS

    alerte = hass.states.get("binary_sensor.collecte_des_dechets_poubelles_a_sortir")
    assert alerte.state == "on"
    assert alerte.attributes["message"] == "Bac Gris (OMR) : collecte demain"

    cal = hass.states.get("calendar.collecte_des_dechets")
    assert cal.attributes["message"] == GRIS

    events = await hass.services.async_call(
        "calendar", "get_events",
        {"entity_id": "calendar.collecte_des_dechets", "start_date_time": "2027-01-01 00:00:00",
         "end_date_time": "2027-01-10 00:00:00"},
        blocking=True, return_response=True,
    )
    summaries = [(e["start"], e["summary"]) for e in events["calendar.collecte_des_dechets"]["events"]]
    assert summaries == [("2027-01-02", JAUNE), ("2027-01-06", GRIS), ("2027-01-08", JAUNE)]

    # Le lendemain à 11 h : collecte passée -> alerte éteinte, bac gris passe au 30/12
    freezer.move_to("2026-12-23 10:00:30+00:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.collecte_des_dechets_poubelles_a_sortir").state == "off"
    assert hass.states.get("sensor.collecte_des_dechets_bac_gris_omr").state == "2026-12-30"
