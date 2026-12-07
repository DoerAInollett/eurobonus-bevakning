"""Gemensamma datatyper."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Optional

CABIN_LABELS = {"economy": "Ekonomi (SAS Go)", "business": "Business/Plus"}
TRIP_LABELS = {"oneway": "enkel", "roundtrip": "tur och retur"}


@dataclass
class Offer:
    """Ett bokningsbart bonuserbjudande (en riktning eller tur och retur)."""

    destination: str                 # IATA, t.ex. ROM
    trip_type: str                   # oneway | roundtrip
    cabin: str                       # economy | business
    out_date: str                    # YYYY-MM-DD
    back_date: Optional[str] = None  # YYYY-MM-DD för tur och retur
    points: int = 0
    taxes_sek: float = 0.0
    carriers: list[str] = field(default_factory=list)  # t.ex. ["SK"] eller ["SK", "KL"]
    stops: int = 0
    seats: Optional[int] = None
    booking_url: str = ""

    @property
    def is_partner(self) -> bool:
        return any(c != "SK" for c in self.carriers)

    def key(self) -> str:
        return f"{self.destination}|{self.trip_type}|{self.cabin}"

    def effective_sek(self, sek_per_point: float) -> float:
        return round(self.points * sek_per_point + self.taxes_sek, 0)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["is_partner"] = self.is_partner
        return d
