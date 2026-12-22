#!/usr/bin/env python3
"""Genera los calendarios .ics de Talent Connect a partir de index.html.

Salida en cal/: gonzalo.ics, alonso.ics, fiorella.ics (días presenciales de cada uno)
y equipo.ics (vista completa para la encargada: quién va, Encuentro TH, home office,
feriados y cumples). Outlook los lee por suscripción, así que cada cambio publicado
se refleja solo en el calendario de cada persona.
"""
import json, re, datetime as dt, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
HTML = (ROOT / "index.html").read_text(encoding="utf-8")
OUT = ROOT / "cal"
SITE = "https://ritamoreno28.github.io/talent-connect-metrica/"
TEAM = ["Gonzalo", "Alonso", "Fiorella"]
MONTHS = ["enero","febrero","marzo","abril","mayo","junio","julio","agosto","septiembre","octubre","noviembre","diciembre"]

def load_line(prefix):
    line = next(l for l in HTML.split("\n") if l.startswith(prefix))
    return json.loads(line[line.index("{"): line.rindex("}") + 1])

years = {2026: load_line("const DATA = "), 2027: load_line("  2027: {")}
birthdays = {}
for m in re.finditer(r'name: "(\w+)[^"]*", role: "[^"]*", badge: "[^"]*", birthday: "(\d+) de (\w+)"', HTML):
    birthdays[m.group(1)] = (MONTHS.index(m.group(3).lower()) + 1, int(m.group(2)))

def week_monday(w, year):
    m = re.match(r"(\d+)(?:\s+al\s+\d+)?\s+([a-záéíóú]+)", w["week"], re.I)
    first = next((i for i, c in enumerate(w["cells"]) if c["type"] != "empty"), 0)
    return dt.date(year, MONTHS.index(m.group(2).lower()) + 1, int(m.group(1))) - dt.timedelta(days=first)

days = {}  # fecha -> celda
for year, data in years.items():
    for month in data["months"]:
        for w in data["monthly"][month]:
            mon = week_monday(w, year)
            for i, c in enumerate(w["cells"]):
                if c["type"] != "empty":
                    days[mon + dt.timedelta(days=i)] = c

def esc(s):
    return s.replace("\\", "\\\\").replace(";", r"\;").replace(",", r"\,").replace("\n", r"\n")

def fold(line):
    out, cur = [], ""
    for ch in line:
        if len((cur + ch).encode("utf-8")) > 74:
            out.append(cur); cur = " " + ch
        else:
            cur += ch
    out.append(cur)
    return "\r\n".join(out)

STAMP = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")

def event(uid, day, summary, desc, busy=False):
    ymd = day.strftime("%Y%m%d"); nxt = (day + dt.timedelta(days=1)).strftime("%Y%m%d")
    return ["BEGIN:VEVENT", f"UID:{uid}-{ymd}@talent-connect-metrica", f"DTSTAMP:{STAMP}",
            f"DTSTART;VALUE=DATE:{ymd}", f"DTEND;VALUE=DATE:{nxt}", f"SUMMARY:{esc(summary)}",
            f"DESCRIPTION:{esc(desc)}", "TRANSP:" + ("OPAQUE" if busy else "TRANSPARENT"),
            "X-MICROSOFT-CDO-BUSYSTATUS:" + ("BUSY" if busy else "FREE"),
            "X-MICROSOFT-CDO-ALLDAYEVENT:TRUE", "END:VEVENT"]

def calendar(name, events):
    head = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Metrica Peru//Talent Connect//ES",
            "CALSCALE:GREGORIAN", "METHOD:PUBLISH", f"X-WR-CALNAME:{esc(name)}",
            "X-WR-TIMEZONE:America/Lima", "REFRESH-INTERVAL;VALUE=DURATION:PT6H",
            "X-PUBLISHED-TTL:PT6H"]
    return "\r\n".join(fold(l) for l in head + events + ["END:VCALENDAR"]) + "\r\n"

def ordered(people):
    return [p for p in TEAM if p in people] + [p for p in people if p not in TEAM]

OUT.mkdir(exist_ok=True)
counts = {}
# Calendarios personales
for person in TEAM:
    ev = []
    for day in sorted(days):
        c = days[day]
        if c["type"] not in ("people", "complete") or person not in c["people"] or person in c.get("remote", []):
            continue
        others = [p for p in ordered(c["people"]) if p != person]
        if c["type"] == "complete":
            summary = "Presencial · Encuentro TH"
            desc = "Encuentro de Talento Humano: " + ", ".join(ordered(c["people"])) + "."
        else:
            summary = "Presencial · Talent Connect"
            desc = f"También van: {' y '.join(others)}." if others else "Ese día no coincides con nadie del equipo."
        ev += event(f"tc-{person.lower()}", day, summary, desc + f"\nCronograma: {SITE}")
    (OUT / f"{person.lower()}.ics").write_text(calendar(f"Talent Connect · {person}", ev), encoding="utf-8", newline="")
    counts[person] = len(ev) // 11

# Calendario del equipo (encargada)
ev = []
for day in sorted(days):
    c = days[day]
    rem = c.get("remote", [])
    if c["type"] == "complete" and rem:
        pres = [p for p in ordered(c["people"]) if p not in rem]
        summary = "Encuentro TH · " + " y ".join(rem) + " en home office"
        desc = "Encuentro de Talento Humano. Presencial: " + ", ".join(pres) + ". Home office: " + ", ".join(rem) + "."
    elif c["type"] == "complete":
        summary, desc = "Encuentro TH", "Encuentro de Talento Humano: " + ", ".join(ordered(c["people"])) + "."
    elif c["type"] == "people":
        summary, desc = "En oficina: " + " + ".join(ordered(c["people"])), "Presencial: " + ", ".join(ordered(c["people"])) + "."
    elif c["type"] == "holiday":
        summary = f"Feriado: {c['label']}"
        desc = f"Por confirmar: podría pasar al {c['tentative']} (propuesta MEF)." if c.get("tentative") else "Feriado nacional."
    elif c["type"] == "remote":
        summary, desc = "🏠 Home office", "Home office: Gonzalo, Alonso y Fiorella trabajan remoto."
    else:
        continue
    if c.get("milestone"):
        summary += f" · {c['milestone']} ✅"
        desc += f"\nHito del día: {c['milestone']}."
    ev += event("tc-equipo", day, summary, desc + f"\nCronograma: {SITE}")
first, last = min(days), max(days)
for name, (mo, da) in birthdays.items():
    for year in range(first.year, last.year + 1):
        d = dt.date(year, mo, da)
        if first <= d <= last:
            ev += event(f"tc-cumple-{name.lower()}", d, f"🎂 Cumple de {name}", f"¡Feliz cumple, {name}! Día libre para celebrar.\nCronograma: {SITE}")
(OUT / "equipo.ics").write_text(calendar("Talent Connect · Vista general", ev), encoding="utf-8", newline="")
counts["equipo"] = len(ev) // 11
print("Calendarios generados:", counts)
