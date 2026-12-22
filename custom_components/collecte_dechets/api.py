"""Client de l'API publique Collect'iV (portail « Mes déchets » d'Adventera).

Utilisée par le SMICTOM d'Alsace Centrale et d'autres collectivités, chacune
sur son propre sous-domaine. Aucune authentification n'est nécessaire.

    GET /api/public/referentiel/communes?recherche=ville
        -> [{"codeInsee": "67999", "libelle": "VILLE-EXEMPLE", "codePostal": "67999"}]
    GET /api/public/referentiel/adresses?codeInsee=67999&recherche=12 rue des lilas
        -> [{"id": "<uuid>", "codeInsee": "67999", "libelle": "12 RUE DES LILAS 67999 VILLE-EXEMPLE",
             "longitude": 7.0, "latitude": 48.0}]
    GET /api/public/calendrier?adresseId=<uuid>&dateDebut=AAAA-MM-JJ&dateFin=AAAA-MM-JJ
        -> {"dossierId": null, "collectes": [{"date": "2026-12-23", "fluxLibelle": "Bac Gris (OMR)",
             "fluxImage": "BAC", "fluxCouleur": "#777777", "fluxCouleurSecondaire": "#6E6E6D",
             "typeLibelle": null}, ...]}
"""
from __future__ import annotations

import asyncio
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import aiohttp

DEFAULT_HOST = "mesdechets-smictom-alsacecentrale.collect-iv.fr"


class CollectivError(Exception):
    """Erreur d'accès à l'API."""


@dataclass(frozen=True)
class Commune:
    code_insee: str
    name: str
    postal_code: str

    @property
    def label(self) -> str:
        return f"{self.name} ({self.postal_code})" if self.postal_code else self.name


@dataclass(frozen=True)
class Address:
    id: str
    label: str
    code_insee: str
    latitude: float | None = None
    longitude: float | None = None


@dataclass(frozen=True)
class Collection:
    day: date
    stream: str  # « Bac Gris (OMR) »
    color: str | None = None
    kind: str | None = None  # typeLibelle (collecte exceptionnelle, rattrapage…)
    image: str | None = None


@dataclass
class Stream:
    """Un flux de collecte (un bac) et ses dates."""

    key: str
    name: str
    color: str | None = None
    image: str | None = None
    dates: list[Collection] = field(default_factory=list)


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"\(.*?\)", " ", text)  # « Bac Gris (OMR) » -> « Bac Gris »
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return slug or "bac"


def normalize_host(value: str) -> str:
    value = value.strip()
    value = re.sub(r"^https?://", "", value)
    return value.split("/")[0].lower()


def parse_communes(payload: Any) -> list[Commune]:
    out = []
    for item in payload or []:
        if not isinstance(item, dict) or not item.get("codeInsee"):
            continue
        out.append(
            Commune(
                code_insee=str(item["codeInsee"]),
                name=str(item.get("libelle") or item["codeInsee"]),
                postal_code=str(item.get("codePostal") or ""),
            )
        )
    return out


def parse_addresses(payload: Any) -> list[Address]:
    out = []
    for item in payload or []:
        if not isinstance(item, dict) or not item.get("id"):
            continue
        out.append(
            Address(
                id=str(item["id"]),
                label=str(item.get("libelle") or item["id"]),
                code_insee=str(item.get("codeInsee") or ""),
                latitude=item.get("latitude"),
                longitude=item.get("longitude"),
            )
        )
    return out


def parse_calendar(payload: Any) -> list[Collection]:
    if not isinstance(payload, dict):
        raise CollectivError("Réponse du calendrier inattendue")
    out = []
    for item in payload.get("collectes") or []:
        try:
            day = date.fromisoformat(str(item["date"])[:10])
        except (KeyError, ValueError):
            continue
        stream = str(item.get("fluxLibelle") or "Collecte").strip()
        out.append(
            Collection(
                day=day,
                stream=stream,
                color=item.get("fluxCouleur"),
                kind=item.get("typeLibelle"),
                image=item.get("fluxImage"),
            )
        )
    # Dédoublonnage (même bac, même jour)
    unique = {(c.day, c.stream): c for c in out}
    return sorted(unique.values(), key=lambda c: (c.day, c.stream))


def group_streams(collections: list[Collection]) -> dict[str, Stream]:
    streams: dict[str, Stream] = {}
    for c in collections:
        key = slugify(c.stream)
        stream = streams.setdefault(key, Stream(key=key, name=c.stream, color=c.color, image=c.image))
        stream.dates.append(c)
        if c.color and not stream.color:
            stream.color = c.color
    return streams


class CollectivClient:
    def __init__(self, session: aiohttp.ClientSession, host: str = DEFAULT_HOST) -> None:
        self._session = session
        self.host = normalize_host(host)

    async def _get(self, path: str, params: dict[str, str]) -> Any:
        url = f"https://{self.host}/api/public/{path}"
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                async with self._session.get(
                    url,
                    params=params,
                    headers={"Accept": "application/json", "User-Agent": "home-assistant-collecte-dechets"},
                    timeout=aiohttp.ClientTimeout(total=30),
                ) as resp:
                    if resp.status == 200:
                        return await resp.json(content_type=None)
                    text = await resp.text()
                    if resp.status < 500 and resp.status != 429:
                        raise CollectivError(f"HTTP {resp.status} : {text[:200]}")
                    last_error = CollectivError(f"HTTP {resp.status}")
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
                last_error = err
            await asyncio.sleep(2 * (attempt + 1))
        raise CollectivError(f"Portail {self.host} injoignable : {last_error}")

    async def communes(self, search: str) -> list[Commune]:
        return parse_communes(await self._get("referentiel/communes", {"recherche": search.strip()}))

    async def addresses(self, code_insee: str, search: str) -> list[Address]:
        return parse_addresses(
            await self._get("referentiel/adresses", {"codeInsee": code_insee, "recherche": search.strip()})
        )

    async def calendar(self, address_id: str, start: date, end: date) -> list[Collection]:
        return parse_calendar(
            await self._get(
                "calendrier",
                {"adresseId": address_id, "dateDebut": start.isoformat(), "dateFin": end.isoformat()},
            )
        )
