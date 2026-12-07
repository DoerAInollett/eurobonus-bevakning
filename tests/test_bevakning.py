"""Kör med:  python -m pytest -q   (eller python tests/test_bevakning.py)"""
import os
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bevakning import mailer, stats
from bevakning.config import load_config, all_destinations
from bevakning.models import Offer
from bevakning.sources import sas
from bevakning.storage import History

# Ett påhittat svar i den stil SAS bonussök brukar använda
FAKE = {
    "outboundFlights": {
        "f1": {"segments": [{"marketingCarrier": {"code": "SK"}}],
               "cabins": {"GO": {"products": {"GOLIGHT": {"price": {"points": 15000, "totalTax": 450}}}},
                          "PLUS": {"products": {"PLUS": {"price": {"points": 30000, "totalTax": 600}}}}}},
        "f2": {"segments": [{"marketingCarrier": {"code": "SK"}}, {"operatingCarrier": {"code": "KL"}}],
               "cabins": {"GO": {"products": {"GOSMART": {"price": {"points": 12000, "totalTax": 900}}}}}},
    },
    "inboundFlights": [
        {"segments": [{"marketingCarrier": {"code": "SK"}}],
         "cabins": {"GO": {"price": {"points": "16 000", "taxes": {"amount": 500}}}}},
    ],
}


def test_parser_finds_both_directions_and_cabins():
    legs = sas.parse_legs([FAKE])
    out = {(x["cabin"], x["points"]) for x in legs["out"]}
    assert ("economy", 15000) in out and ("business", 30000) in out and ("economy", 12000) in out
    assert legs["in"][0]["points"] == 16000 and legs["in"][0]["taxes"] == 500
    partner = [x for x in legs["out"] if x["points"] == 12000][0]
    assert partner["carriers"] == ["SK", "KL"] and partner["stops"] == 1
    # utan partners väljs SAS-flyget
    assert sas._cheapest(legs["out"], "economy", partners=False)["points"] == 15000
    assert sas._cheapest(legs["out"], "economy", partners=True)["points"] == 12000


def test_url():
    cfg = {"origin": "ARN", "sas_market": "se-sv"}
    u = sas.build_url(cfg, "ROM", date(2026, 12, 1), date(2026, 12, 5))
    assert "RT_ARN-ROM-20261201-20261205_a1c0i0y0" in u and "bookingFlow=points" in u


def test_deal_detected(tmp_path):
    cfg = load_config()
    cfg.update(threshold_percent=30, min_history_days=3, history_days=60)
    h = History(tmp_path / "h.json")
    key = {"ROM|roundtrip|economy"}
    for d in ("2026-11-01", "2026-11-02", "2026-11-03", "2026-11-04"):
        h.record_day(d, [Offer("ROM", "roundtrip", "economy", "2026-12-01", "2026-12-05",
                               30000, 1000, ["SK"])], 0.08, key)
    h.record_day("2026-11-05", [Offer("ROM", "roundtrip", "economy", "2026-12-01", "2026-12-05",
                                      15000, 1000, ["SK"])], 0.08, key)
    rows = stats.analyse(h, "2026-11-05", cfg, all_destinations(cfg))
    r = [x for x in rows if x["key"] == "ROM|roundtrip|economy"][0]
    assert r["status"] == "deal" and r["pct_below"] == 35
    assert r["message"].startswith("Idag kostar en resa till Rom")


def test_subject_wording():
    cfg = load_config()
    deal = {"status": "deal", "always": False, "message": "x", "today": {}}
    other = {"status": "normal", "always": False, "message": "x", "today": {}}
    subject = lambda rows: mailer.build(rows, cfg, "2026-11-05")[0]
    assert subject([other]).endswith(": inga extra billiga resor idag")
    assert subject([deal]).endswith(": 1 extra billig resa")
    assert subject([deal, deal]).endswith(": 2 extra billiga resor")
    assert subject([]).endswith(": sökningen misslyckades idag")


def test_failed_search_is_not_an_answer():
    empty = [{"outboundFlights": [], "inboundFlights": []}]
    assert sas.answered_directions(200, empty) == {"out", "in"}
    assert sas.answered_directions(200, [{"outboundFlights": []}]) == {"out"}
    assert sas.answered_directions(200, [{"error": "x"}]) == set()
    assert sas.answered_directions(None, []) == set()
    assert sas.answered_directions(403, empty) == set()


def test_failed_search_still_lists_aruba(tmp_path):
    cfg = load_config()
    rows = stats.analyse(History(tmp_path / "h.json"), "2026-11-05", cfg, all_destinations(cfg))
    assert len(rows) == 4
    assert all(r["destination"] == "AUA" and r["status"] == "failed" for r in rows)
    assert "Sökningen till Aruba" in mailer.build(rows, cfg, "2026-11-05")[1]


def test_mail_error_hides_addresses():
    def boom(*a, **k):
        raise OSError("kunde inte leverera till hemlig@exempel.se")

    old_smtp, old_host = mailer.smtplib.SMTP, os.environ.get("SMTP_HOST")
    mailer.smtplib.SMTP, os.environ["SMTP_HOST"] = boom, "smtp.exempel.se"
    try:
        mailer.send("s", "<p>h</p>", "t", ["hemlig@exempel.se"])
        raise AssertionError("borde ha avbrutits")
    except SystemExit as e:
        assert "hemlig" not in str(e) and "OSError" in str(e)
    finally:
        mailer.smtplib.SMTP = old_smtp
        if old_host is None:
            del os.environ["SMTP_HOST"]
        else:
            os.environ["SMTP_HOST"] = old_host


if __name__ == "__main__":
    import tempfile
    test_mail_error_hides_addresses()
    test_parser_finds_both_directions_and_cabins(); test_url()
    test_deal_detected(Path(tempfile.mkdtemp()))
    test_subject_wording(); test_failed_search_is_not_an_answer()
    test_failed_search_still_lists_aruba(Path(tempfile.mkdtemp()))
    print("Alla tester OK")
