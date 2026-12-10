"""Geocodificação de cidades pelo arquivo estático IBGE (config/municipios_coords.json) — P-184, ADR-011 D5.
Normaliza nome (sem acento, maiúsculo) + UF; cidades sem correspondência ficam sem coordenadas."""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional, Tuple

MUNICIPIOS_PATH = Path(__file__).resolve().parent.parent / "config" / "municipios_coords.json"
ERP_CITY_MAX_LENGTH = 30  # [Cidade] é nvarchar(30): nomes longos chegam truncados
_NON_ALNUM = re.compile(r"[^A-Z0-9]+")


def normalize_city(name: str) -> str:
    """Maiúsculo, sem acentos e com pontuação reduzida a espaço simples."""
    ascii_name = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode("ascii")
    return _NON_ALNUM.sub(" ", ascii_name.upper()).strip()


@dataclass(frozen=True)
class Coords:
    lat: float
    lng: float


class CityGeocoder:
    """Índice (cidade normalizada, UF) → coordenadas, com tolerância a nomes truncados em 30 caracteres."""

    def __init__(self, municipios: List[dict]) -> None:
        self._exact: Dict[Tuple[str, str], Coords] = {}
        self._by_uf: Dict[str, List[Tuple[str, Coords]]] = {}
        for item in municipios:
            key = (normalize_city(item["nome"]), str(item["uf"]).upper())
            coords = Coords(float(item["lat"]), float(item["lng"]))
            self._exact[key] = coords
            self._by_uf.setdefault(key[1], []).append((key[0], coords))

    def locate(self, city: str, uf: str) -> Optional[Coords]:
        norm, state = normalize_city(city), str(uf or "").strip().upper()
        found = self._exact.get((norm, state))
        if found is not None or len(norm) < ERP_CITY_MAX_LENGTH - 1:
            return found
        return self._unique_prefix_match(norm, state)

    def _unique_prefix_match(self, norm: str, state: str) -> Optional[Coords]:
        matches = [coords for name, coords in self._by_uf.get(state, []) if name.startswith(norm)]
        return matches[0] if len(matches) == 1 else None


@lru_cache(maxsize=1)
def default_geocoder() -> CityGeocoder:
    return CityGeocoder(json.loads(MUNICIPIOS_PATH.read_text(encoding="utf-8")))
