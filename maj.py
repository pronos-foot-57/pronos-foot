"""Télécharge les résultats de football-data.co.uk et écrit data.json pour la page."""
import csv, io, json, os, sys, time, urllib.request
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import apprend, bilan, chasse, coupe, espn, modele, sites, tickets

SITE = "https://www.football-data.co.uk"
LIGUES = [("F1", "F2", "Ligue 1"), ("E0", "E1", "Premier League"), ("SP1", "SP2", "Liga"),
          ("I1", "I2", "Serie A"), ("D1", "D2", "Bundesliga")]
FLUX = {"F1": "fra.1", "E0": "eng.1", "SP1": "esp.1", "I1": "ita.1", "D1": "ger.1"}
PAGE = "https://pronos-foot-57.github.io/pronos-foot/data.json"
CACHE = ".cache"     # fichiers de résultats gardés pour la journée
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


def resultats(chemin):
    """Fichier de résultats : téléchargé une fois par jour, puis relu depuis le disque."""
    nom = os.path.join(CACHE, f"{date.today():%Y%m%d}-" + chemin.replace("/", "-"))
    if os.path.exists(nom):
        with open(nom, "rb") as f:
            return f.read()
    octets = telecharge(chemin)
    os.makedirs(CACHE, exist_ok=True)
    with open(nom, "wb") as f:
        f.write(octets)
    return octets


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


def charge_pays(d1, d2, maintenant, telecharge=resultats):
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
    return modele.Pays(matchs)


def ligue(d1, d2, nom, prochains, maintenant, telecharge=resultats, garde=None, flux=(), pays=None):
    an = maintenant.year if maintenant.month >= 7 else maintenant.year - 1
    pays = pays or charge_pays(d1, d2, maintenant, telecharge)
    matchs = pays.x
    p = pays.prepare(maintenant.date() + timedelta(days=1))
    debut = date(an, 7, 1)
    clubs = {c for m in matchs if not m["div"] and m["date"] >= debut for c in (m["dom"], m["ext"])}
    londres = ZoneInfo("Europe/London")
    a_venir = {}
    for r in prochains:              # cotes moyennes du marché
        if r.get("Div") != d1 or not r.get("Date"):
            continue
        m = match(r, 0)
        h = [int(v) for v in (r.get("Time") or "12:00").split(":")[:2]]
        quand = datetime(m["date"].year, m["date"].month, m["date"].day, *h, tzinfo=londres).astimezone(timezone.utc)
        a_venir[m["dom"], m["ext"]] = {"quand": quand, "heure": bool(r.get("Time")), "cotes": m["cotes"], "cotes25": cotes25(r), "bk": None}
    for a in flux:                   # ESPN : plus frais, donc prioritaire quand il y a des cotes
        dom, ext = espn.retrouve(a["dom"], clubs), espn.retrouve(a["ext"], clubs)
        if not dom or not ext or dom == ext:
            print("  club non reconnu :", a["dom"], "/", a["ext"])
            continue
        v = a_venir.setdefault((dom, ext), {"cotes": None, "cotes25": None, "bk": None})
        v.update(quand=a["quand"], heure=a["heure"])
        if a["cotes"]:
            v.update(cotes=a["cotes"], bk=a["bk"])
            if a["buts"] and a["buts"][0] == 2.5:
                v["cotes25"] = a["buts"][1]
    sortie = []
    for (dom, ext), v in a_venir.items():
        if v["quand"] < maintenant or not p or dom not in pays.i or ext not in pays.i:
            continue
        l, e = pays.buts(p, dom, ext)
        x = modele.probabilites(l, e)
        sortie.append({"id": f"{d1}{v['quand'].astimezone(londres).date()}{dom}", "quand": v["quand"].strftime("%Y-%m-%dT%H:%M:%SZ"), "heure": v["heure"],
                       "dom": dom, "ext": ext, "bd": round(l, 2), "be": round(e, 2), "cotes": v["cotes"], "cotes25": v["cotes25"], "bk": v["bk"],
                       "pq": modele.explique(pays, p, dom, ext, maintenant.date() + timedelta(days=1)),
                       "vus": int(min(p["vus"][pays.i[dom]], p["vus"][pays.i[ext]])),
                       **{k: round(q, 4) if isinstance(q, float) else [[a, round(b, 4)] for a, b in q] for k, q in x.items()}})
    dernier = max(m["date"] for m in matchs if not m["div"])
    if garde is not None:
        garde[d1] = pays
    return {"code": d1, "nom": nom, "dernier": dernier.isoformat(), "matchs": sorted(sortie, key=lambda m: m["quand"]),
            "bilan": modele.verifie(pays, date(an, 7, 1))}


def main():
    maintenant = datetime.now(timezone.utc)
    lire = lambda u: json.loads(telecharge(u))
    try:
        prochains = lignes(telecharge("fixtures.csv"))
    except Exception as e:
        prochains = []
        print("fixtures.csv indisponible :", repr(e))
    sortie, pannes, garde, tous, appris = [], [], {}, {}, None
    for d1, d2, nom in LIGUES:
        try:
            tous[d1] = charge_pays(d1, d2, maintenant)
        except Exception as e:
            print("  chargement", nom, ":", repr(e))
    try:
        modele.SUITE, appris = apprend.apprends(list(tous.values()), maintenant.date())
        print("Apprentissage :", appris)
    except Exception as e:
        print("  apprentissage impossible, poids de départ gardés :", repr(e))
    for d1, d2, nom in LIGUES:
        try:
            try:
                flux = espn.affiches(FLUX[d1], maintenant, lire)
            except Exception as e:
                flux = []
                print("  ESPN injoignable pour", nom, ":", repr(e))
            sortie.append(ligue(d1, d2, nom, prochains, maintenant, garde=garde, flux=flux, pays=tous.get(d1)))
            x = sortie[-1]["matchs"]
            print(nom, ":", len(x), "matchs à venir dont", sum(1 for m in x if m["bk"]), "avec cotes ESPN, dernier résultat le", sortie[-1]["dernier"])
        except Exception as e:
            pannes.append(nom)
            print("ÉCHEC", nom, ":", repr(e))
        if d1 == "F1" and d1 in garde:
            try:
                sortie.append(coupe.coupe(garde[d1], maintenant, lire))
                print("Coupe de France :", [(m["dom"], m["ext"], m["modele"], bool(m["cotes"])) for m in sortie[-1]["matchs"]])
            except Exception as e:
                pannes.append("Coupe de France")
                print("ÉCHEC Coupe de France :", repr(e))
    if not sortie:
        sys.exit("Aucune ligue récupérée : la page garde sa version précédente.")
    moy = chasse.affiches(prochains, sortie, maintenant, nombre, lit_date)
    try:                             # mémoire : elle voyage dans la page en ligne
        page = json.loads(telecharge(f"{PAGE}?t={int(time.time())}"))
    except Exception as e:
        sys.exit(f"Page en ligne illisible ({type(e).__name__}) : on la garde telle quelle pour ne pas perdre le journal.")
    etat = sites.ajoute(sortie, moy, maintenant, lambda: page)
    journal = page.get("journal")
    try:
        journal = bilan.met_a_jour(json.loads(json.dumps(journal)), sortie, maintenant, lire, {**FLUX, "CDF": "fra.coupe_de_france"})
        journal = tickets.met_a_jour(journal, sortie, moy, maintenant)
    except Exception as e:
        print("  bilan impossible, journal précédent gardé :", repr(e))
    res = chasse.recents(maintenant, lambda c: lignes(resultats(c)), nombre, lit_date)
    if journal:
        res = {**bilan.en_resultats(journal), **res}
    print("Chasse :", len(moy), "matchs avec une cote moyenne,", sum(1 for m in moy if m["dk"]), "avec une cote fraîche,", len(res), "résultats récents")
    with open("data.json", "w", encoding="utf-8") as fic:
        json.dump({"maj": maintenant.isoformat(timespec="seconds"), "pannes": pannes, "ligues": sortie, "chasse": moy, "res": res, "appris": appris, "sites": etat, "journal": journal}, fic, ensure_ascii=False)


if __name__ == "__main__":
    main()
