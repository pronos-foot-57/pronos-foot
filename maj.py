"""Télécharge les résultats de football-data.co.uk et écrit data.json pour la page."""
import csv, io, json, sys, time, urllib.request
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import coupe, modele

SITE = "https://www.football-data.co.uk"
LIGUES = [("F1", "F2", "Ligue 1"), ("E0", "E1", "Premier League"), ("SP1", "SP2", "Liga"),
          ("I1", "I2", "Serie A"), ("D1", "D2", "Bundesliga")]
SAISONS = 5          # saison en cours + 4 précédentes


def telecharge(chemin):
    q = urllib.request.Request(chemin if chemin.startswith("https://") else f"{SITE}/{chemin}", headers={"User-Agent": "pronos-foot (usage personnel)"})
    for essai in (1, 2, 3):
        try:
            time.sleep(0.5)
            with urllib.request.urlopen(q, timeout=40) as r:
                return r.read()
        except Exception:
            if essai == 3:
                raise
            time.sleep(10 * essai)


def lignes(octets):
    try:
        texte = octets.decode("utf-8-sig")
    except UnicodeDecodeError:
        texte = octets.decode("latin-1")
    return list(csv.DictReader(io.StringIO(texte)))


def nombre(r, c):
    try:
        return float(r.get(c) or "")
    except ValueError:
        return None


def lit_date(t):
    j, m, a = (int(v) for v in t.split("/"))
    return date(a + 2000 if a < 100 else a, m, j)


def cotes(r):
    for p in ("Avg", "B365", "Max"):
        c = [nombre(r, p + k) for k in "HDA"]
        if all(v and v > 1 for v in c):
            return c
    return None


def cotes25(r):
    for p in ("Avg", "B365", "Max"):
        c = [nombre(r, p + k) for k in (">2.5", "<2.5")]
        if all(v and v > 1 for v in c):
            return c
    return None


def match(r, div):
    return {"date": lit_date(r["Date"]), "div": div, "dom": r["HomeTeam"].strip(), "ext": r["AwayTeam"].strip(),
            "cotes": cotes(r), **{c: nombre(r, c) for c in ("FTHG", "FTAG", "HST", "AST", "HS", "AS")}}


def ligue(d1, d2, nom, prochains, maintenant, telecharge=telecharge, garde=None):
    an = maintenant.year if maintenant.month >= 7 else maintenant.year - 1
    matchs = []
    for s in range(an - SAISONS + 1, an + 1):
        for div, code in enumerate((d1, d2)):
            brut = lignes(telecharge(f"mmz4281/{s % 100:02d}{(s + 1) % 100:02d}/{code}.csv"))
            for r in brut:
                if r.get("Date") and r.get("HomeTeam"):
                    m = match(r, div)
                    if m["FTHG"] is not None and m["FTAG"] is not None:
                        matchs.append(m)
    pays = modele.Pays(matchs)
    p = pays.prepare(maintenant.date() + timedelta(days=1))
    sortie = []
    for r in prochains:
        if r.get("Div") != d1 or not r.get("Date"):
            continue
        m = match(r, 0)
        h = [int(v) for v in (r.get("Time") or "12:00").split(":")[:2]]
        quand = datetime(m["date"].year, m["date"].month, m["date"].day, *h, tzinfo=ZoneInfo("Europe/London")).astimezone(timezone.utc)
        if quand < maintenant or not p or m["dom"] not in pays.i or m["ext"] not in pays.i:
            continue
        l, e = pays.buts(p, m["dom"], m["ext"])
        x = modele.probabilites(l, e)
        sortie.append({"id": f"{d1}{m['date']}{m['dom']}", "quand": quand.strftime("%Y-%m-%dT%H:%M:%SZ"), "heure": bool(r.get("Time")),
                       "dom": m["dom"], "ext": m["ext"], "bd": round(l, 2), "be": round(e, 2), "cotes": m["cotes"], "cotes25": cotes25(r),
                       "pq": modele.explique(pays, p, m["dom"], m["ext"], maintenant.date() + timedelta(days=1)),
                       "vus": int(min(p["vus"][pays.i[m["dom"]]], p["vus"][pays.i[m["ext"]]])),
                       **{k: round(v, 4) if isinstance(v, float) else [[a, round(b, 4)] for a, b in v] for k, v in x.items()}})
    dernier = max(m["date"] for m in matchs if not m["div"])
    if garde is not None:
        garde[d1] = pays
    return {"code": d1, "nom": nom, "dernier": dernier.isoformat(), "matchs": sorted(sortie, key=lambda m: m["quand"]),
            "bilan": modele.verifie(pays, date(an, 7, 1))}


def main():
    maintenant = datetime.now(timezone.utc)
    prochains = lignes(telecharge("fixtures.csv"))
    sortie, pannes, garde = [], [], {}
    for d1, d2, nom in LIGUES:
        try:
            sortie.append(ligue(d1, d2, nom, prochains, maintenant, garde=garde))
            print(nom, ":", len(sortie[-1]["matchs"]), "matchs à venir, dernier résultat le", sortie[-1]["dernier"])
        except Exception as e:
            pannes.append(nom)
            print("ÉCHEC", nom, ":", repr(e))
        if d1 == "F1" and d1 in garde:
            try:
                sortie.append(coupe.coupe(garde[d1], maintenant, lambda u: json.loads(telecharge(u))))
                print("Coupe de France :", [(m["dom"], m["ext"], m["modele"], bool(m["cotes"])) for m in sortie[-1]["matchs"]])
            except Exception as e:
                pannes.append("Coupe de France")
                print("ÉCHEC Coupe de France :", repr(e))
    if not sortie:
        sys.exit("Aucune ligue récupérée : la page garde sa version précédente.")
    with open("data.json", "w", encoding="utf-8") as fic:
        json.dump({"maj": maintenant.isoformat(timespec="seconds"), "pannes": pannes, "ligues": sortie}, fic, ensure_ascii=False)


if __name__ == "__main__":
    main()
