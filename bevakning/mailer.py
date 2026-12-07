"""Bygger och skickar den dagliga sammanfattningen via SMTP.

SMTP-uppgifter läses från miljön (GitHub-hemligheter):
  SMTP_HOST, SMTP_PORT (587), SMTP_USER, SMTP_PASSWORD, MAIL_FROM (valfri)
"""
from __future__ import annotations

import os
import smtplib
import ssl
from email.message import EmailMessage
from html import escape

COLORS = {"deal": "#0a7d3b", "below": "#2b6cb0", "learning": "#6b7280",
          "normal": "#6b7280", "above": "#b45309", "none": "#9ca3af",
          "failed": "#b45309"}


def _row_html(r: dict) -> str:
    t = r["today"]
    link = t.get("booking_url")
    dates = ""
    if t.get("out_date"):
        dates = t["out_date"] + (f" – {t['back_date']}" if t.get("back_date") else "")
        if t.get("carriers") and t["carriers"] != ["SK"]:
            dates += f" · {'/'.join(t['carriers'])}"
    btn = (f' <a href="{escape(link)}" style="color:#1d4ed8">Sök hos SAS</a>' if link else "")
    return (f'<tr><td style="padding:8px 0;border-bottom:1px solid #eee">'
            f'<div style="color:{COLORS[r["status"]]};font-weight:600">{escape(r["message"])}</div>'
            f'<div style="color:#6b7280;font-size:13px">{escape(dates)}{btn}</div></td></tr>')


def build(rows: list[dict], cfg: dict, today: str, dashboard_url: str = "") -> tuple[str, str, str]:
    deals = [r for r in rows if r["status"] == "deal" and not r["always"]]
    always = [r for r in rows if r["always"]]
    n = len(deals)
    all_failed = all(r["status"] == "failed" for r in rows)
    if all_failed:
        summary = "sökningen misslyckades idag"
    elif n == 1:
        summary = "1 extra billig resa"
    elif n:
        summary = f"{n} extra billiga resor"
    else:
        summary = "inga extra billiga resor idag"
    subject = f"{cfg['email']['subject_prefix']} {today}: {summary}"
    no_deals = ("Sökningen misslyckades idag, så inga priser kunde jämföras." if all_failed
                else "Inga resor är extra billiga idag.")

    parts = [f'<div style="font-family:-apple-system,Segoe UI,Arial,sans-serif;max-width:640px">'
             f'<h2 style="margin:0 0 4px">EuroBonus-resor från Stockholm</h2>'
             f'<div style="color:#6b7280;margin-bottom:16px">{today} · tröskel '
             f'{cfg["threshold_percent"]:g} % under normalpris</div>']
    parts.append("<h3>Extra billigt idag</h3>")
    if deals:
        parts.append("<table style='width:100%;border-collapse:collapse'>"
                     + "".join(_row_html(r) for r in deals[:25]) + "</table>")
    else:
        parts.append(f"<p style='color:#6b7280'>{no_deals}</p>")
    if always:
        parts.append("<h3>Bevakas alltid</h3><table style='width:100%;border-collapse:collapse'>"
                     + "".join(_row_html(r) for r in always) + "</table>")
    if dashboard_url:
        parts.append(f'<p><a href="{escape(dashboard_url)}">Se all statistik</a></p>')
    parts.append("<p style='color:#9ca3af;font-size:12px'>Priser är poäng + skatter/avgifter för "
                 "en vuxen. Bonusplatser kan försvinna snabbt; kontrollera alltid hos SAS.</p></div>")
    html = "".join(parts)

    text_lines = [subject, ""]
    text_lines += [f"* {r['message']}" for r in deals[:25]] or [no_deals]
    if always:
        text_lines += ["", "Bevakas alltid:"] + [f"* {r['message']}" for r in always]
    if dashboard_url:
        text_lines += ["", f"Statistik: {dashboard_url}"]
    return subject, html, "\n".join(text_lines)


def should_send(rows: list[dict], cfg: dict) -> bool:
    if not cfg["email"].get("enabled", True):
        return False
    has_deal = any(r["status"] == "deal" for r in rows)
    return has_deal or cfg["email"].get("send_when_no_deals", True)


def send(subject: str, html: str, text: str, to: list[str], log=print) -> bool:
    host = os.environ.get("SMTP_HOST")
    if not to:
        log("[mejl] Ingen mottagare angiven (MAIL_TO) – hoppar över.")
        return False
    if not host:
        log("[mejl] SMTP_HOST saknas – hoppar över utskick.")
        return False
    user = os.environ.get("SMTP_USER", "")
    try:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = os.environ.get("MAIL_FROM") or user
        msg["To"] = ", ".join(to)
        msg.set_content(text)
        msg.add_alternative(html, subtype="html")
        port = int(os.environ.get("SMTP_PORT") or "587")
        ctx = ssl.create_default_context()
        if port == 465:
            with smtplib.SMTP_SSL(host, port, context=ctx, timeout=30) as s:
                s.login(user, os.environ.get("SMTP_PASSWORD", ""))
                s.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=30) as s:
                s.starttls(context=ctx)
                s.login(user, os.environ.get("SMTP_PASSWORD", ""))
                s.send_message(msg)
    except Exception as e:
        # Loggen kan vara publik: felmeddelandet kan innehålla adresser, så bara feltypen visas
        raise SystemExit(f"[mejl] Utskicket misslyckades ({type(e).__name__}).") from None
    log(f"[mejl] Skickat till {len(to)} mottagare.")
    return True
