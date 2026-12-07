"""Statistik: jämför dagens pris med normalpriset (median) för samma resa."""
from __future__ import annotations

from datetime import date, timedelta
from statistics import median

from .models import CABIN_LABELS, TRIP_LABELS


def _fmt_int(n: float) -> str:
    return f"{int(round(n)):,}".replace(",", "\u00a0")


def analyse(history, today: str, cfg: dict, names: dict[str, str]) -> list[dict]:
    """Returnerar en rad per resa (destination/resetyp/klass) med jämförelse mot normalt."""
    cutoff = (date.fromisoformat(today) - timedelta(days=cfg["history_days"])).isoformat()
    always = set(cfg["always_include"])
    rows = []

    for key, series in history.data.items():
        dest, trip, cabin = key.split("|")
        if dest not in names:
            continue
        cur = series.get(today)
        if cur is None:
            continue
        past = [v for d, v in sorted(series.items()) if cutoff <= d < today]
        priced = [v for v in past if v.get("options")]
        row = {
            "key": key, "destination": dest, "name": names[dest], "trip_type": trip,
            "cabin": cabin, "trip_label": TRIP_LABELS[trip], "cabin_label": CABIN_LABELS[cabin],
            "always": dest in always, "today": cur, "history_days": len(past),
            "normal_eff": None, "normal_points": None, "normal_taxes": None,
            "pct_below": None, "status": "", "message": "",
        }

        if len(priced) >= cfg["min_history_days"]:
            row["normal_eff"] = median(v["eff"] for v in priced)
            row["normal_points"] = median(v["points"] for v in priced)
            row["normal_taxes"] = median(v["taxes_sek"] for v in priced)

        what = f"{row['trip_label']}, {'ekonomi' if cabin == 'economy' else 'business'}"
        if not cur.get("options"):
            row["status"] = "none"
            row["message"] = f"Inga bonusplatser till {row['name']} ({what}) hittades idag."
        elif row["normal_eff"]:
            pct = round((row["normal_eff"] - cur["eff"]) / row["normal_eff"] * 100)
            row["pct_below"] = round(pct)
            price = f"{_fmt_int(cur['points'])}\u00a0p + {_fmt_int(cur['taxes_sek'])}\u00a0kr"
            normal = (f"{_fmt_int(row['normal_points'])}\u00a0p + "
                      f"{_fmt_int(row['normal_taxes'])}\u00a0kr")
            if pct >= cfg["threshold_percent"]:
                row["status"] = "deal"
                row["message"] = (f"Idag kostar en resa till {row['name']} ({what}) "
                                  f"{round(pct)} % mindre än vanligt: {price} (normalt {normal}).")
            elif pct >= 1:
                row["status"] = "below"
                row["message"] = (f"{row['name']} ({what}) är {round(pct)} % under normalt: "
                                  f"{price} (normalt {normal}).")
            elif pct <= -1:
                row["status"] = "above"
                row["message"] = (f"{row['name']} ({what}) är {round(-pct)} % dyrare än vanligt: "
                                  f"{price} (normalt {normal}).")
            else:
                row["status"] = "normal"
                row["message"] = f"{row['name']} ({what}) kostar som vanligt: {price}."
            # Platser som dykt upp efter en period utan
            recent = past[-3:]
            if len(recent) == 3 and all(not v.get("options") for v in recent):
                if row["status"] != "deal" and pct >= 0:
                    row["status"] = "deal"
                row["message"] += " Bonusplatser har dykt upp igen efter flera dagar utan."
        else:
            price = f"{_fmt_int(cur['points'])}\u00a0p + {_fmt_int(cur['taxes_sek'])}\u00a0kr"
            row["status"] = "learning"
            row["message"] = (f"{row['name']} ({what}): {price}. Samlar historik "
                              f"({len(priced)}/{cfg['min_history_days']} dagar) innan jämförelse.")
        rows.append(row)

    # "Alltid med" ska synas även när dagens sökning misslyckades
    done = {r["key"] for r in rows}
    for dest in cfg["always_include"]:
        for trip in cfg["trip_types"]:
            for cabin in cfg["cabins"]:
                key = f"{dest}|{trip}|{cabin}"
                if key in done or dest not in names:
                    continue
                what = f"{TRIP_LABELS[trip]}, {'ekonomi' if cabin == 'economy' else 'business'}"
                rows.append({
                    "key": key, "destination": dest, "name": names[dest], "trip_type": trip,
                    "cabin": cabin, "trip_label": TRIP_LABELS[trip],
                    "cabin_label": CABIN_LABELS[cabin], "always": True, "today": {},
                    "history_days": 0, "normal_eff": None, "normal_points": None,
                    "normal_taxes": None, "pct_below": None, "status": "failed",
                    "message": f"Sökningen till {names[dest]} ({what}) misslyckades idag.",
                })

    order = {"deal": 0, "below": 1, "learning": 2, "normal": 3, "above": 4, "none": 5,
             "failed": 6}
    rows.sort(key=lambda r: (order[r["status"]], -(r["pct_below"] or 0), r["name"]))
    return rows
