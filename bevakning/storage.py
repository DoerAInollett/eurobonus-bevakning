"""Historik: dagens lägsta pris per destination/resetyp/klass sparas i data/history.json.

Formatet är enkelt och läsbart så att det kan committas till repot varje dag:
{
  "ROM|roundtrip|economy": {
     "2026-11-12": {"points": 30000, "taxes_sek": 1240, "eff": 3640, "options": 14,
                    "out_date": "...", "back_date": "...", "carriers": ["SK"]}
  }
}
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from .models import Offer


class History:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.data: dict[str, dict[str, dict]] = {}
        if self.path.exists():
            self.data = json.loads(self.path.read_text(encoding="utf-8"))

    def record_day(self, day: str, offers: list[Offer], sek_per_point: float,
                   searched_keys: set[str]) -> dict[str, dict]:
        """Sparar dagens billigaste erbjudande per nyckel. Returnerar dagens poster.

        Nycklar som söktes men saknade bonusplatser sparas som {"options": 0}
        så att statistiken kan se när platser dyker upp igen.
        """
        best: dict[str, Offer] = {}
        counts: dict[str, int] = defaultdict(int)
        for o in offers:
            k = o.key()
            counts[k] += 1
            if k not in best or o.effective_sek(sek_per_point) < best[k].effective_sek(sek_per_point):
                best[k] = o

        today: dict[str, dict] = {}
        for k in searched_keys | set(best):
            if k in best:
                o = best[k]
                today[k] = {
                    "points": o.points,
                    "taxes_sek": round(o.taxes_sek),
                    "eff": o.effective_sek(sek_per_point),
                    "options": counts[k],
                    "out_date": o.out_date,
                    "back_date": o.back_date,
                    "carriers": o.carriers,
                    "stops": o.stops,
                    "booking_url": o.booking_url,
                }
            else:
                today[k] = {"options": 0}
            self.data.setdefault(k, {})[day] = today[k]
        return today

    def series(self, key: str) -> dict[str, dict]:
        return self.data.get(key, {})

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, ensure_ascii=False, separators=(",", ":"), sort_keys=True),
                             encoding="utf-8")
