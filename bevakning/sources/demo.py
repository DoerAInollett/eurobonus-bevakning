"""Påhittad men realistisk testdata, så att statistik, panel och mejl kan provas
utan att kontakta SAS. Aktiveras med `source: demo` eller `--source demo`."""
from __future__ import annotations

import hashlib
import random
from datetime import date, timedelta

from ..config import all_destinations, search_dates
from ..models import Offer

# Ungefärliga baspoäng för en enkelresa i ekonomi, per region
BASE = {
    "AUA": 40000, "NYC": 30000, "CHI": 30000, "MIA": 35000, "LAX": 35000,
    "BKK": 40000, "TYO": 40000,
}
PARTNER_ONLY = {"AUA", "MIA"}  # nås bara via partner (KLM/Delta) i demon


def _rng(*parts) -> random.Random:
    h = hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()
    return random.Random(int(h[:12], 16))


def fetch(cfg: dict, today: date, log=print) -> tuple[list[Offer], set[str]]:
    offers: list[Offer] = []
    searched: set[str] = set()
    for dest in all_destinations(cfg):
        base = BASE.get(dest, 12000)
        r_day = _rng(dest, today)
        campaign = 0.5 if r_day.random() < 0.06 else 1.0     # ibland poängkampanj
        available_today = r_day.random() > 0.08
        for cabin in cfg["cabins"]:
            mult = 1.0 if cabin == "economy" else 2.2
            for trip in cfg["trip_types"]:
                searched.add(f"{dest}|{trip}|{cabin}")
            if not available_today:
                continue
            for d in search_dates(cfg, today):
                r = _rng(dest, cabin, today, d)
                if r.random() < 0.35:
                    continue
                carriers = ["SK", "KL"] if dest in PARTNER_ONLY else ["SK"]
                if dest in PARTNER_ONLY and not cfg.get("include_partners", True):
                    continue
                pts = int(round(base * mult * campaign * r.uniform(0.95, 1.4), -3))
                tax = round(r.uniform(300, 900) * (2 if base > 20000 else 1))
                if "oneway" in cfg["trip_types"]:
                    offers.append(Offer(dest, "oneway", cabin, d.isoformat(), None, pts, tax,
                                        carriers, len(carriers) - 1 + (dest in BASE)))
                if "roundtrip" in cfg["trip_types"]:
                    for n in cfg["roundtrip_nights"]:
                        back = d + timedelta(days=n)
                        rb = _rng(dest, cabin, today, back)
                        pts_b = int(round(base * mult * campaign * rb.uniform(0.95, 1.4), -3))
                        tax_b = round(rb.uniform(300, 900) * (2 if base > 20000 else 1))
                        offers.append(Offer(dest, "roundtrip", cabin, d.isoformat(),
                                            back.isoformat(), pts + pts_b, tax + tax_b,
                                            carriers, len(carriers) - 1))
    log(f"[demo] {len(offers)} påhittade erbjudanden")
    return offers, searched
