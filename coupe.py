"""Coupe de France : affiches et cotes lues sur le flux public (non officiel) d'ESPN.

- Deux clubs de Ligue 1 ou Ligue 2 : le modèle donne une estimation.
- Un club amateur ou de National : pas de statistiques, donc uniquement les cotes.
"""
import math, re, unicodedata
from datetime import date, timedelta
import espn, modele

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


def coupe(pays, maintenant, lire):
    p = pays.prepare(maintenant.date() + timedelta(days=1))
    clubs = annuaire(pays, maintenant.date())
    sortie = []
    for a in espn.affiches("fra.coupe_de_france", maintenant, lire, tous_les_jours=True):
        dom, ext = clubs.get(cle(a["dom"])), clubs.get(cle(a["ext"]))
        m = {"id": f"CDF{a['id']}", "quand": a["quand"].strftime("%Y-%m-%dT%H:%M:%SZ"), "heure": a["heure"], "dom": dom or a["dom"], "ext": ext or a["ext"],
             "cotes": a["cotes"], "bk": a["bk"], "cotes25": a["buts"][1] if a["buts"] and a["buts"][0] == 2.5 else None,
             "vus": 99, "coupe": 1, "modele": bool(dom and ext), "bd": None, "be": None}
        if dom and ext:
            m["bd"], m["be"] = pays.buts(p, dom, ext)
            m["pq"] = modele.explique(pays, p, dom, ext, maintenant.date() + timedelta(days=1))
        elif a["cotes"]:
            m["bd"], m["be"] = depuis_cotes(a["cotes"], a["buts"])
        if m["bd"]:
            m["bd"], m["be"] = round(m["bd"], 2), round(m["be"], 2)
        sortie.append(m)
    return {"code": "CDF", "nom": "Coupe de France", "matchs": sortie, "bilan": None}
