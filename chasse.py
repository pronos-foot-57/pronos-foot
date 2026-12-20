"""Chasse aux bonnes cotes : prix moyen de nombreux bookmakers sur 18 championnats, et résultats récents pour le suivi."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

DIVS = ["F1", "F2", "E0", "E1", "E2", "E3", "SP1", "SP2", "I1", "I2", "D1", "D2", "N1", "P1", "B1", "T1", "G1", "SC0"]
LONDRES = ZoneInfo("Europe/London")


def trio(nombre, r, p):
    c = [nombre(r, p + k) for k in "HDA"]
    return c if all(v and v > 1 for v in c) else None


def affiches(prochains, ligues, maintenant, nombre, lit_date):
    """Matchs à venir qui ont une cote moyenne du marché. `dk` : cote plus fraîche d'un bookmaker, si connue."""
    frais = {(l["code"], m["dom"], m["ext"]): m for l in ligues for m in l["matchs"] if m.get("bk")}
    sortie = []
    for r in prochains:
        div = (r.get("Div") or "").strip()
        moy = trio(nombre, r, "Avg")
        if div not in DIVS or not moy or not r.get("Date"):
            continue
        try:
            j = lit_date(r["Date"])
            h = [int(v) for v in (r.get("Time") or "12:00").split(":")[:2]]
        except ValueError:
            continue
        quand = datetime(j.year, j.month, j.day, *h, tzinfo=LONDRES).astimezone(timezone.utc)
        dom, ext = r["HomeTeam"].strip(), r["AwayTeam"].strip()
        f = frais.get((div, dom, ext))
        if f:
            quand = datetime.fromisoformat(f["quand"].replace("Z", "+00:00"))
        if quand < maintenant:
            continue
        sortie.append({"id": f"{div}{quand.astimezone(LONDRES).date()}{dom}", "lg": div, "quand": quand.strftime("%Y-%m-%dT%H:%M:%SZ"),
                       "heure": bool(r.get("Time")), "dom": dom, "ext": ext, "moy": moy, "dk": f["cotes"] if f else None})
    return sorted(sortie, key=lambda m: m["quand"])


def recents(maintenant, lire, nombre, lit_date, jours=45):
    """{id: [buts dom, buts ext, cotes moyennes de clôture ou None]}"""
    an = maintenant.year if maintenant.month >= 7 else maintenant.year - 1
    depuis, sortie = maintenant.date() - timedelta(days=jours), {}
    for div in DIVS:
        try:
            for r in lire(f"mmz4281/{an % 100:02d}{(an + 1) % 100:02d}/{div}.csv"):
                g = [nombre(r, "FTHG"), nombre(r, "FTAG")]
                if not r.get("Date") or None in g:
                    continue
                j = lit_date(r["Date"])
                if j >= depuis:
                    sortie[f"{div}{j}{r['HomeTeam'].strip()}"] = [int(g[0]), int(g[1]), trio(nombre, r, "AvgC")]
        except Exception as e:
            print("  résultats récents", div, repr(e))
    return sortie
