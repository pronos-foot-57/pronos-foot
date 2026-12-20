"""Cotes des sites français, par The Odds API (clé gratuite, 500 crédits par mois, secret ODDS_API_KEY).

Une requête = un championnat = un crédit, avec dix bookmakers : cinq français et cinq étrangers qui servent de repère.
La mémoire (dernières cotes, crédits) est relue dans le data.json déjà en ligne : sans elle, on ne dépense rien.
"""
import calendar
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
import coupe, espn

API = "https://api.the-odds-api.com/v4/sports"
FR = {"betclic_fr": "Betclic", "winamax_fr": "Winamax", "unibet_fr": "Unibet", "pmu_fr": "PMU", "netbet_fr": "NetBet"}
REPERES = ["pinnacle", "marathonbet", "williamhill", "onexbet", "betsson"]
CLES = {"F1": "soccer_france_ligue_one", "CDF": "soccer_france_coupe_de_france", "E0": "soccer_epl", "SP1": "soccer_spain_la_liga", "I1": "soccer_italy_serie_a",
        "D1": "soccer_germany_bundesliga", "F2": "soccer_france_ligue_two", "E1": "soccer_efl_champ", "E2": "soccer_england_league1", "E3": "soccer_england_league2",
        "SP2": "soccer_spain_segunda_division", "I2": "soccer_italy_serie_b", "D2": "soccer_germany_bundesliga2", "N1": "soccer_netherlands_eredivisie",
        "P1": "soccer_portugal_primeira_liga", "B1": "soccer_belgium_first_div", "T1": "soccer_turkey_super_league", "G1": "soccer_greece_super_league", "SC0": "soccer_spl"}
GRANDS = ["F1", "CDF", "E0", "SP1", "I1", "D1"]


def telecharge(chemin, cle, **args):
    """(données, crédits restants). L'adresse contient la clé : elle ne doit jamais apparaître dans les journaux."""
    u = f"{API}{chemin}?" + urllib.parse.urlencode({"apiKey": cle, **args})
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "pronos-foot (usage personnel)"}), timeout=40) as r:
            reste = r.headers.get("x-requests-remaining")
            return json.loads(r.read()), int(float(reste)) if reste not in (None, "") else None
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}") from None
    except Exception as e:
        raise RuntimeError(type(e).__name__) from None


def lit(ev):
    """Cotes 1N2 par bookmaker pour une affiche."""
    sortie = {}
    for b in ev.get("bookmakers") or []:
        for m in b.get("markets") or []:
            if m.get("key") != "h2h":
                continue
            c = {o.get("name"): o.get("price") for o in m.get("outcomes") or []}
            t = [c.get(ev["home_team"]), c.get("Draw"), c.get(ev["away_team"])]
            if all(isinstance(v, (int, float)) and v > 1 for v in t):
                sortie[b["key"]] = [round(float(v), 2) for v in t]
    return sortie


def resume(ev):
    c = lit(ev)
    ref = [c[k] for k in REPERES if k in c]
    return {"quand": ev["commence_time"], "dom": ev["home_team"], "ext": ev["away_team"], "fr": {FR[k]: c[k] for k in FR if k in c},
            "ref": [round(sum(r[i] for r in ref) / len(ref), 3) for i in range(3)] if len(ref) >= 3 else None}


def a_rafraichir(div, matchs, memo, maintenant):
    """Plus le coup d'envoi approche, plus on rafraîchit souvent. Renvoie une urgence (petit = pressé) ou None."""
    avenir = sorted(q for q in matchs if q > maintenant)
    if not avenir:
        return None
    h = (avenir[0] - maintenant).total_seconds() / 3600
    age = (maintenant - datetime.fromisoformat(memo["t"])).total_seconds() / 3600 if memo else 999
    limite = 1.8 if h < 3 else 5 if h < 12 else 11 if h < 36 else 23 if h < 96 else 70 if h < 240 else 1e9
    return None if age < limite else h + (0 if div in GRANDS else 30)


def budget(reste, maintenant):
    """Crédits permis aujourd'hui : davantage du vendredi au dimanche."""
    jours = calendar.monthrange(maintenant.year, maintenant.month)[1] - maintenant.day + 1
    return max(2, int(reste / jours * (1.6 if maintenant.weekday() >= 4 else 0.55)))


def collecte(cle, horaires, avant, maintenant, lire=telecharge):
    """horaires : {div: [coups d'envoi]}. avant : mémoire précédente ({} la première fois)."""
    jour = maintenant.date().isoformat()
    e = {"jour": jour, "depense": avant.get("depense", 0) if avant.get("jour") == jour else 0, "reste": avant.get("reste"), "ligues": dict(avant.get("ligues") or {})}
    actifs, reste = lire("/", cle)                     # gratuit : liste des compétitions et crédits restants
    actifs = {s["key"] for s in actifs}
    e["reste"] = reste if reste is not None else e["reste"] if e["reste"] is not None else 500
    permis = budget(e["reste"] + e["depense"], maintenant)
    file = sorted((u, d) for d, q in horaires.items() if CLES.get(d) in actifs and (u := a_rafraichir(d, q, e["ligues"].get(d), maintenant)) is not None)
    for _, d in file:
        if e["depense"] >= permis or e["reste"] < 1:
            break
        try:
            ev, reste = lire(f"/{CLES[d]}/odds", cle, bookmakers=",".join([*FR, *REPERES]), markets="h2h", oddsFormat="decimal")
        except RuntimeError as x:
            print("  cotes françaises", d, x)
            if "401" in str(x) or "429" in str(x):
                break
            continue
        e["depense"] += 1 if ev else 0
        e["reste"] = reste if reste is not None else e["reste"] - 1
        e["ligues"][d] = {"t": maintenant.isoformat(timespec="seconds"), "m": [resume(v) for v in ev]}
    for d in list(e["ligues"]):                        # on oublie les matchs commencés
        e["ligues"][d]["m"] = [m for m in e["ligues"][d]["m"] if datetime.fromisoformat(m["quand"].replace("Z", "+00:00")) > maintenant]
    print("Cotes françaises :", e["depense"], "crédits aujourd'hui sur", permis, "permis,", e["reste"], "restants ce mois-ci")
    return e


def range_(etat, ligues, chasse):
    """Ajoute `fr` (cotes par site), `ref` (moyenne étrangère) et `frt` (heure) aux matchs de la page."""
    groupes = {}
    for m, d in [(m, l["code"]) for l in ligues for m in l["matchs"]] + [(m, m["lg"]) for m in chasse]:
        groupes.setdefault(d, []).append(m)
    n = perdus = 0
    for d, g in (etat.get("ligues") or {}).items():
        liste = groupes.get(d, [])
        clubs = {c for m in liste for c in (m["dom"], m["ext"])}
        trouve = (lambda nom: {coupe.cle(coupe.SPECIAUX.get(c, c)): c for c in clubs}.get(coupe.cle(nom))) if d == "CDF" else (lambda nom: espn.retrouve(nom, clubs))
        for o in g["m"]:
            q, vus = datetime.fromisoformat(o["quand"].replace("Z", "+00:00")), 0
            dom, ext = trouve(o["dom"]), trouve(o["ext"])
            if not any((m["dom"], m["ext"]) == (dom, ext) for m in liste):
                # même coup d'envoi et un mot du nom en commun, à condition qu'une seule affiche convienne
                gros = lambda n: {w for w in espn.mots(n) if len(w) > 3}
                proches = [m for m in liste if abs(datetime.fromisoformat(m["quand"].replace("Z", "+00:00")) - q) < timedelta(minutes=20)
                           and (gros(m["dom"]) & gros(o["dom"]) or gros(m["ext"]) & gros(o["ext"]))]
                if len(proches) == 1:
                    dom, ext = proches[0]["dom"], proches[0]["ext"]
            for m in liste:
                if abs(datetime.fromisoformat(m["quand"].replace("Z", "+00:00")) - q) > timedelta(hours=30):
                    continue
                if m["dom"] == dom and m["ext"] == ext and dom != ext:
                    m.update(fr=o["fr"], ref=o["ref"], frt=g["t"])
                    if "cotes" in m and not m["cotes"] and o["ref"]:
                        m["cotes"] = [round(v, 2) for v in o["ref"]]
                    vus = 1
            n += vus
            if not vus and any(abs(datetime.fromisoformat(m["quand"].replace("Z", "+00:00")) - q) < timedelta(minutes=5) for m in liste):
                perdus += 1
                print("  affiche non reliée :", d, o["dom"], "/", o["ext"])
    print("Cotes françaises reliées à", n, "affiches,", perdus, "non reliées")


def ajoute(ligues, chasse, maintenant, page, env=os.environ, lire=telecharge):
    cle = (env.get("ODDS_API_KEY") or "").strip()
    if not cle:
        print("Cotes françaises : pas de clé ODDS_API_KEY, saisie à la main")
        return None
    try:
        avant = page().get("sites") or {}
    except Exception as e:
        print("Cotes françaises : mémoire illisible, aucun crédit dépensé :", type(e).__name__)
        return None
    horaires = {}
    for d, q in [(l["code"], m["quand"]) for l in ligues for m in l["matchs"]] + [(m["lg"], m["quand"]) for m in chasse]:
        horaires.setdefault(d, []).append(datetime.fromisoformat(q.replace("Z", "+00:00")))
    try:
        etat = collecte(cle, horaires, avant, maintenant, lire)
    except RuntimeError as e:
        print("Cotes françaises indisponibles :", e)
        etat = avant
    if etat:
        range_(etat, ligues, chasse)
    return etat or None
