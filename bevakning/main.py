"""Kör en daglig bevakning: hämta priser → spara historik → statistik → panel → mejl.

    python -m bevakning.main                 # vanlig körning (källa enligt config)
    python -m bevakning.main --source demo   # testa med påhittad data
    python -m bevakning.main --no-mail       # utan mejl
    python -m bevakning.main --seed-demo 45  # fyll på 45 dagars demohistorik (för test)
"""
from __future__ import annotations

import argparse
import json
import os
from datetime import date, timedelta
from pathlib import Path

from . import mailer, stats
from .config import ROOT, all_destinations, load_config
from .storage import History


def run(cfg: dict, day: date, history: History, raw_dir: Path | None, log=print):
    if cfg["source"] == "demo":
        from .sources import demo
        offers, searched = demo.fetch(cfg, day, log)
    else:
        from .sources import sas
        offers, searched = sas.fetch(cfg, day, log, raw_dir)
    history.record_day(day.isoformat(), offers, cfg["sek_per_point"], searched)
    return offers


def write_dashboard(rows, history: History, cfg, day: str, out: Path):
    names = all_destinations(cfg)
    series = {}
    for r in rows:
        s = history.series(r["key"])
        series[r["key"]] = [[d, v.get("eff"), v.get("points"), v.get("taxes_sek")]
                            for d, v in sorted(s.items())][-180:]
    payload = {
        "generated": day, "threshold_percent": cfg["threshold_percent"],
        "sek_per_point": cfg["sek_per_point"], "origin": cfg["origin"],
        "source": cfg["source"], "names": names, "rows": rows, "series": series,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--source")
    ap.add_argument("--no-mail", action="store_true")
    ap.add_argument("--date", help="kör som om det vore detta datum (YYYY-MM-DD)")
    ap.add_argument("--seed-demo", type=int, default=0)
    ap.add_argument("--preview", help="skriv mejlet som HTML-fil hit")
    a = ap.parse_args(argv)

    cfg = load_config()
    if a.source:
        cfg["source"] = a.source
    day = date.fromisoformat(a.date) if a.date else date.today()
    history = History(ROOT / "data" / "history.json")
    raw_dir = ROOT / "raw" / day.isoformat()

    if a.seed_demo:
        demo_cfg = dict(cfg, source="demo")
        for i in range(a.seed_demo, 0, -1):
            run(demo_cfg, day - timedelta(days=i), history, None, log=lambda *_: None)

    run(cfg, day, history, raw_dir)
    history.save()

    rows = stats.analyse(history, day.isoformat(), cfg, all_destinations(cfg))
    write_dashboard(rows, history, cfg, day.isoformat(), ROOT / "docs" / "data.json")
    deals = [r for r in rows if r["status"] == "deal"]
    print(f"Klart: {len(rows)} resor analyserade, {len(deals)} extra billiga.")
    for r in deals[:10]:
        print("  •", r["message"])

    dash = os.environ.get("DASHBOARD_URL", "")
    subject, html, text = mailer.build(rows, cfg, day.isoformat(), dash)
    if a.preview:
        Path(a.preview).write_text(html, encoding="utf-8")
    if not a.no_mail and mailer.should_send(rows, cfg):
        mailer.send(subject, html, text, cfg["mail_to"])


if __name__ == "__main__":
    main()
