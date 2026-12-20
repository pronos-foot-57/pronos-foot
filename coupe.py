"""Coupe de France : affiches et cotes lues sur le flux public (non officiel) d'ESPN.

- Deux clubs de Ligue 1 ou Ligue 2 : le modèle donne une estimation.
- Un club amateur ou de National : pas de statistiques, donc uniquement les cotes.
"""
import json, math, re, unicodedata
from datetime import date, datetime, timedelta, timezone
import modele

FLUX = "https://site.api.espn.com/apis/site/v2/sports/soccer/fra.coupe_de_france/scoreboard?dates="
JOURS = 14
TOTAL = 3.0   # buts par match supposés quand aucune cote de buts n'est connue
MOTS = set("as fc ac ogc rc sc aj us ea sm hsc sco fco losc estac stade olympique club football foot de du af usl us 29 38 63 alsace lorraine".split())
SYN = {"rennais": "rennes", "brestois": "brest", "lyonnais": "lyon", "st": "saint", "nimois": "nimes", "lavallois": "laval"}
SPECIAUX = {"Paris SG": "paris saint germain"}


def cle(nom):
    t = unicodedata.normalize("NFD", nom.lower())
    t = re.findall(r"[a-z0-9]+", "".join(c for c in t if unicodedata.category(c) != "Mn"))
    t = [SYN.get(x, x) for x in t]
    return frozenset(x for x in t if x not in MOTS) or frozenset(t)


def annuaire(pays, jour):
    """Clubs de Ligue 1 et Ligue 2 de la saison en cours uniquement."""
    debut = date(jour.year if jour.month >= 7 else jour.year - 1, 7, 1)
    clubs = {c for r in pays.x if r["date"] >= debut for c in (r["dom"], r["ext"])}
    return {cle(SPECIAUX.get(c, c)): c for c in clubs}


def decimale(v):
    """Cote américaine (+650, -300) vers cote décimale."""
    try:
        v = float(str(v).replace("EVEN", "100"))
    except ValueError:
        return None
    return round(1 + (v / 100 if v > 0 else 100 / -v), 2) if abs(v) >= 100 else None


def lit_cotes(c):
    o = next((x for x in c.get("odds") or [] if x), None)
    if not o:
        return None, None, None
    val = lambda *k: _fouille(o, *k)
    ml = [decimale(val("moneyline", s, "close", "odds") or val("moneyline", s, "open", "odds")) for s in ("home", "draw", "away")]
    cotes = ml if all(ml) and sum(1 / x for x in ml) >= 1 else None
    ligne = re.sub(r"[^0-9.]", "", str(val("total", "over", "close", "line") or ""))
    tot = [decimale(val("total", s, "close", "odds")) for s in ("over", "under")]
    buts = (float(ligne), tot) if ligne and all(tot) and float(ligne) % 1 == 0.5 else None
    return cotes, buts, (o.get("provider") or {}).get("name")


def _fouille(o, *k):
    for x in k:
        o = o.get(x) if isinstance(o, dict) else None
    return o


def sans_marge(c):
    q = [1 / x for x in c]
    a, b = 0.5, 3.0
    for _ in range(60):
        m = (a + b) / 2
        a, b = (m, b) if sum(x ** m for x in q) > 1 else (a, m)
    return [x ** a for x in q]


def depuis_cotes(cotes, buts):
    """Buts attendus qui collent aux cotes 1N2 et, si elle existe, à la cote de buts."""
    p = sans_marge(cotes)
    sur = sans_marge(buts[1])[0] if buts else None

    def ecart(l, m):
        g = modele.probabilites(l, m)
        e = (g["p1"] - p[0]) ** 2 + (g["pn"] - p[1]) ** 2 + (g["p2"] - p[2]) ** 2
        if buts:
            s = l + m
            e += (1 - sum(math.exp(-s) * s ** k / math.factorial(k) for k in range(int(buts[0]) + 1)) - sur) ** 2
        else:
            e += (0.1 * math.log((l + m) / TOTAL)) ** 2
        return e
    x, pas = [math.log(1.5), math.log(1.5)], 0.6
    while pas > 0.002:
        e0 = ecart(*map(math.exp, x))
        for d in ((pas, 0), (-pas, 0), (0, pas), (0, -pas), (pas, -pas), (-pas, pas)):
            y = [max(-3.5, min(2, x[0] + d[0])), max(-3.5, min(2, x[1] + d[1]))]
            if ecart(*map(math.exp, y)) < e0:
                x = y
                break
        else:
            pas /= 2
    return tuple(map(math.exp, x))


def coupe(pays, maintenant, telecharge_json):
    p = pays.prepare(maintenant.date() + timedelta(days=1))
    clubs = annuaire(pays, maintenant.date())
    sortie, lus = {}, 0
    for k in range(JOURS):
        jour = (maintenant + timedelta(days=k)).strftime("%Y%m%d")
        try:
            d = telecharge_json(FLUX + jour)
            lus += 1
        except Exception as e:
            print("  coupe", jour, repr(e))
            continue
        for ev in d.get("events") or []:
            try:
                c = ev["competitions"][0]
                quand = datetime.fromisoformat(ev["date"].replace("Z", "+00:00"))
                if c["status"]["type"]["state"] != "pre" or quand < maintenant:
                    continue
                eq = {x["homeAway"]: x["team"]["displayName"] for x in c["competitors"]}
                dom, ext = (clubs.get(cle(eq[s])) for s in ("home", "away"))
                cotes, buts, qui = lit_cotes(c)
                m = {"id": f"CDF{ev['id']}", "quand": quand.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "heure": bool(c.get("timeValid", True)),
                     "dom": dom or eq["home"], "ext": ext or eq["away"], "cotes": cotes, "bk": qui if cotes else None,
                     "cotes25": buts[1] if buts and buts[0] == 2.5 else None, "vus": 99, "coupe": 1, "modele": bool(dom and ext)}
                if dom and ext:
                    l, e = pays.buts(p, dom, ext)
                    m["pq"] = modele.explique(pays, p, dom, ext, maintenant.date() + timedelta(days=1))
                elif cotes:
                    l, e = depuis_cotes(cotes, buts)
                else:
                    l = e = None
                m["bd"], m["be"] = (round(l, 2), round(e, 2)) if l else (None, None)
                sortie[m["id"]] = m
            except (KeyError, IndexError, TypeError, ValueError) as e:
                print("  coupe, affiche ignorée :", repr(e))
    if not lus:
        raise RuntimeError("flux de la coupe injoignable")
    return {"code": "CDF", "nom": "Coupe de France", "matchs": sorted(sortie.values(), key=lambda m: m["quand"]), "bilan": None}
