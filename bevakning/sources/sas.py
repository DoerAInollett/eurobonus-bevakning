"""Läser bonuspriser (poäng + skatter) från flysas.com med en riktig webbläsare (Playwright).

Hur det fungerar
----------------
SAS har ingen öppen API för bonusresor. Sidan för bonussök laddar däremot sina
priser som JSON i bakgrunden. Vi öppnar samma sökning som en vanlig besökare
(tur och retur ARN–destination med "betala med poäng") och fångar upp de
JSON-svaren. Ur dem plockas billigaste poäng + skatt per riktning och kabin.

Eftersom SAS kan ändra sin sida när som helst är tolkningen medvetet tålig:
den letar efter poäng-, skatt-, kabin- och flygbolagsfält var de än ligger i
svaret. Alla råsvar sparas (save_raw_responses) så att tolkningen kan justeras
om SAS byter format. Se README, avsnittet "Om SAS ändrar sin sida".
"""
from __future__ import annotations

import json
import re
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Iterable

from ..config import all_destinations, search_dates
from ..models import Offer

POINT_KEYS = re.compile(r"^(points|pointsamount|totalpoints|milesamount|miles|bonuspoints|"
                        r"pointsprice|awardpoints|pointstotal)$", re.I)
TAX_KEYS = re.compile(r"^(tax|taxes|totaltax|totaltaxes|taxamount|taxesandfees|"
                      r"totaltaxesandfees|cashamount|surcharges|fees)$", re.I)
CARRIER_KEYS = re.compile(r"(operatingcarrier|marketingcarrier|operatingairline|"
                          r"marketingairline|carrier|airline)(code)?$", re.I)
SEAT_KEYS = re.compile(r"^(seats|seatsleft|availableseats|numberofseats|seatcount)$", re.I)


def build_url(cfg: dict, dest: str, out: date, back: date | None) -> str:
    market = cfg.get("sas_market", "se-sv")
    o = cfg["origin"]
    if back:
        search = f"RT_{o}-{dest}-{out:%Y%m%d}-{back:%Y%m%d}_a1c0i0y0"
    else:
        search = f"OW_{o}-{dest}-{out:%Y%m%d}_a1c0i0y0"
    return (f"https://www.flysas.com/{market}/book/flights?search={search}"
            f"&view=upsell&bookingFlow=points&sortBy=stop,stop")


# ---------------------------------------------------------------- tolkning --

def _num(v: Any) -> float | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        s = re.sub(r"[^\d.,]", "", v).replace(",", ".")
        try:
            return float(s) if s else None
        except ValueError:
            return None
    if isinstance(v, dict):  # {"amount": 123, "currency": "SEK"} m.m.
        for k in ("amount", "value", "total", "totalAmount"):
            if k in v:
                return _num(v[k])
    return None


def cabin_of(text: str) -> str | None:
    t = text.lower()
    if any(w in t for w in ("business", "plus", "pandion", "premium", "biz")):
        return "business"
    if any(w in t for w in ("go", "economy", "eco", "light", "smart")):
        return "economy"
    return None


def _walk(node: Any, path: tuple = ()) -> Iterable[tuple[tuple, Any]]:
    yield path, node
    if isinstance(node, dict):
        for k, v in node.items():
            yield from _walk(v, path + (str(k),))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _walk(v, path + (i,))


def _carriers(flight: Any) -> list[str]:
    found: list[str] = []
    for p, v in _walk(flight):
        if not p or not isinstance(p[-1], str):
            continue
        if CARRIER_KEYS.search(p[-1]):
            code = v.get("code") if isinstance(v, dict) else v
            if isinstance(code, str) and re.fullmatch(r"[A-Z0-9]{2}", code) and code not in found:
                found.append(code)
    return found or ["SK"]


def _segments(flight: Any) -> int:
    for k in ("segments", "segment", "flightSegments", "legs"):
        if isinstance(flight, dict) and isinstance(flight.get(k), list):
            return len(flight[k])
    return 1


def _prices_in(flight: Any) -> list[tuple[str, int, float, int | None]]:
    """Hittar (kabin, poäng, skatt, platser) i ett flygobjekt."""
    out = []
    for p, v in _walk(flight):
        if not isinstance(v, dict):
            continue
        pts = next((_num(x) for k, x in v.items() if POINT_KEYS.match(k)), None)
        if not pts or pts < 500:
            continue
        tax = next((_num(x) for k, x in v.items() if TAX_KEYS.match(k)), None) or 0.0
        seats = next((_num(x) for k, x in v.items() if SEAT_KEYS.match(k)), None)
        # kabinnamn: närmaste nyckel/värde i sökvägen eller objektet som ser ut som en kabin
        label = " ".join(str(x) for x in p if isinstance(x, str))
        for k in ("cabin", "cabinName", "productName", "fareFamily", "productCode", "name"):
            if isinstance(v.get(k), str):
                label += " " + v[k]
        cab = cabin_of(label)
        if cab:
            out.append((cab, int(pts), float(tax), int(seats) if seats else None))
    return out


def _direction(name: str) -> str | None:
    name = name.lower()
    if "outbound" in name or name in ("outbounds", "departureflights"):
        return "out"
    if "inbound" in name or name in ("inbounds", "returnflights"):
        return "in"
    return None


def answered_directions(status: int | None, payloads: list[Any]) -> set[str]:
    """Vilka riktningar ("out"/"in") SAS faktiskt svarade på, även med tom lista.

    Tom mängd betyder att sökningen misslyckades. Det är inte samma sak som
    att det saknas bonusplatser.
    """
    if status in (403, 429):
        return set()
    found: set[str] = set()
    for payload in payloads:
        for p, node in _walk(payload):
            if p and isinstance(p[-1], str) and isinstance(node, (list, dict)):
                direction = _direction(p[-1])
                if direction:
                    found.add(direction)
    return found


def parse_legs(payloads: list[Any]) -> dict[str, list[dict]]:
    """Returnerar {"out": [...], "in": [...]} med billigaste per kabin och flyg."""
    legs: dict[str, list[dict]] = {"out": [], "in": []}
    for payload in payloads:
        for p, node in _walk(payload):
            if not p or not isinstance(p[-1], str) or not isinstance(node, (list, dict)):
                continue
            direction = _direction(p[-1])
            if not direction:
                continue
            flights = node if isinstance(node, list) else list(node.values())
            for f in flights:
                if not isinstance(f, (dict, list)):
                    continue
                for cab, pts, tax, seats in _prices_in(f):
                    legs[direction].append({
                        "cabin": cab, "points": pts, "taxes": tax, "seats": seats,
                        "carriers": _carriers(f), "stops": max(_segments(f) - 1, 0),
                    })
    # ta bort dubbletter
    for d in legs:
        seen, uniq = set(), []
        for x in legs[d]:
            k = (x["cabin"], x["points"], x["taxes"], tuple(x["carriers"]), x["stops"])
            if k not in seen:
                seen.add(k)
                uniq.append(x)
        legs[d] = uniq
    return legs


def _cheapest(options: list[dict], cabin: str, partners: bool) -> dict | None:
    c = [o for o in options if o["cabin"] == cabin and (partners or o["carriers"] == ["SK"])]
    return min(c, key=lambda o: (o["points"], o["taxes"])) if c else None


# ---------------------------------------------------------------- hämtning --

def fetch(cfg: dict, today: date, log=print, raw_dir: Path | None = None
          ) -> tuple[list[Offer], set[str]]:
    from playwright.sync_api import sync_playwright  # importeras först här

    partners = cfg.get("include_partners", True)
    offers: list[Offer] = []
    searched: set[str] = set()
    jobs = []
    for dest in all_destinations(cfg):
        for d in search_dates(cfg, today):
            for n in cfg["roundtrip_nights"]:
                jobs.append((dest, d, d + timedelta(days=n)))
    # Prioritera "alltid med" (Aruba) först så de aldrig faller bort p.g.a. taket
    always = set(cfg["always_include"])
    jobs.sort(key=lambda j: j[0] not in always)
    limit = cfg.get("max_searches_per_run", 400)
    dropped = jobs[limit:]
    jobs = jobs[:limit]
    log(f"[sas] {len(jobs)} sökningar planerade")
    if dropped:
        names = ", ".join(dict.fromkeys(j[0] for j in dropped))
        log(f"[sas] VARNING: {len(dropped)} sökningar ryms inte inom max_searches_per_run "
            f"({limit}) och hoppas över. Berörda destinationer: {names}")

    failures_in_row = 0
    failed = 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        ctx = browser.new_context(
            locale="sv-SE", timezone_id="Europe/Stockholm",
            user_agent=("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                        "(KHTML, like Gecko) Chrome/130.0 Safari/537.36"),
        )
        page = ctx.new_page()
        for i, (dest, out, back) in enumerate(jobs, 1):
            payloads: list[Any] = []

            def on_response(resp):
                try:
                    ct = resp.headers.get("content-type", "")
                    if "json" in ct and re.search(r"offer|flight|award|avail|price", resp.url, re.I):
                        payloads.append(resp.json())
                except Exception:
                    pass

            page.on("response", on_response)
            url = build_url(cfg, dest, out, back)
            status = None
            try:
                r = page.goto(url, wait_until="domcontentloaded", timeout=45000)
                status = r.status if r else None
                page.wait_for_load_state("networkidle", timeout=30000)
            except Exception as e:  # timeout m.m.
                log(f"[sas] {dest} {out}: {type(e).__name__}")
            page.remove_listener("response", on_response)

            if raw_dir is not None and cfg.get("save_raw_responses"):
                raw_dir.mkdir(parents=True, exist_ok=True)
                (raw_dir / f"{dest}_{out:%Y%m%d}_{back:%Y%m%d}.json").write_text(
                    json.dumps({"url": url, "status": status, "payloads": payloads},
                               ensure_ascii=False)[:2_000_000], encoding="utf-8")

            answered = answered_directions(status, payloads)
            legs = parse_legs(payloads if answered else [])
            # Bara besvarade sökningar får räknas som "inga platser" i historiken
            for cabin in cfg["cabins"]:
                for trip in cfg["trip_types"]:
                    needed = {"out", "in"} if trip == "roundtrip" else {"out"}
                    if needed <= answered:
                        searched.add(f"{dest}|{trip}|{cabin}")
            if "out" not in answered:
                failed += 1
                log(f"[sas] {dest} {out}: sökningen misslyckades (status {status})")

            if status in (403, 429) or (not payloads and status != 200):
                failures_in_row += 1
                if failures_in_row >= 8:
                    log("[sas] SAS verkar blockera förfrågningarna – avbryter körningen.")
                    break
            else:
                failures_in_row = 0

            for cabin in cfg["cabins"]:
                o = _cheapest(legs["out"], cabin, partners)
                b = _cheapest(legs["in"], cabin, partners)
                if o and "oneway" in cfg["trip_types"]:
                    offers.append(Offer(dest, "oneway", cabin, out.isoformat(), None,
                                        o["points"], o["taxes"], o["carriers"], o["stops"],
                                        o["seats"], build_url(cfg, dest, out, None)))
                if o and b and "roundtrip" in cfg["trip_types"]:
                    carriers = list(dict.fromkeys(o["carriers"] + b["carriers"]))
                    offers.append(Offer(dest, "roundtrip", cabin, out.isoformat(),
                                        back.isoformat(), o["points"] + b["points"],
                                        o["taxes"] + b["taxes"], carriers,
                                        max(o["stops"], b["stops"]),
                                        min(filter(None, [o["seats"], b["seats"]]), default=None),
                                        url))
            if i % 20 == 0:
                log(f"[sas] {i}/{len(jobs)} klara, {len(offers)} erbjudanden hittills")
            time.sleep(cfg.get("request_delay_seconds", 4))
        browser.close()

    if failed:
        log(f"[sas] VARNING: {failed} sökningar misslyckades.")
    if not offers:
        log("[sas] VARNING: inga priser kunde tolkas. Kontrollera råsvaren i artefakten "
            "'sas-raw' och se README om SAS har ändrat format.")
    return offers, searched
