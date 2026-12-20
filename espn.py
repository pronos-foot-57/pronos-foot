"""Affiches et cotes du flux public (non officiel) d'ESPN, sans clé."""
import re, unicodedata
from datetime import datetime, timedelta, timezone

FLUX = "https://site.api.espn.com/apis/site/v2/sports/soccer/{}/scoreboard?dates={}"
JOURS = 16
# nom football-data.co.uk -> mots à retrouver dans le nom ESPN (plusieurs essais possibles)
ALIAS = {"Man City": ["manchester city"], "Man United": ["manchester united"], "Nott'm Forest": ["nottingham"], "Wolves": ["wolverhampton"],
         "West Brom": ["west bromwich"], "Ath Madrid": ["atletico"], "Ath Bilbao": ["athletic"], "Espanol": ["espanyol"], "La Coruna": ["coruna", "deportivo"],
         "Inter": ["internazionale", "inter milan", "inter"], "Hamburg": ["hamburg", "hamburger"], "FC Koln": ["cologne", "koln"], "Ein Frankfurt": ["frankfurt"], "M'gladbach": ["monchengladbach", "gladbach"],
         "Bayern Munich": ["bayern"], "RB Leipzig": ["leipzig"], "Schalke 04": ["schalke"], "St Pauli": ["pauli"], "Werder Bremen": ["bremen"],
         "Paris SG": ["paris saint germain"], "Paris FC": ["paris fc"], "St Etienne": ["etienne"], "Rennes": ["rennes", "rennais"],
         "Brest": ["brest", "brestois"], "Greuther Furth": ["furth"], "Fortuna Dusseldorf": ["dusseldorf"], "Verona": ["verona"]}


def mots(nom):
    t = unicodedata.normalize("NFD", nom.lower())
    return re.findall(r"[a-z0-9]+", "".join(c for c in t if unicodedata.category(c) != "Mn"))


def retrouve(nom, clubs):
    """Club de la liste dont tous les mots figurent dans le nom ESPN ; le plus précis gagne, None si ambigu."""
    dans, trouves = set(mots(nom)), {}
    for c in clubs:
        for a in ALIAS.get(c, [c]):
            m = set(mots(a))
            if m <= dans:
                trouves[c] = max(trouves.get(c, 0), len(m))
    if not trouves:
        return None
    haut = max(trouves.values())
    gagnants = [c for c, n in trouves.items() if n == haut]
    return gagnants[0] if len(gagnants) == 1 else None


def decimale(v):
    """Cote américaine (+650, -300) vers cote décimale."""
    try:
        v = float(str(v).replace("EVEN", "100"))
    except ValueError:
        return None
    return round(1 + (v / 100 if v > 0 else 100 / -v), 2) if abs(v) >= 100 else None


def fouille(o, *k):
    for x in k:
        o = o.get(x) if isinstance(o, dict) else None
    return o


def lit_cotes(c):
    """(cotes 1N2, (ligne de buts, [plus, moins]), bookmaker)"""
    o = next((x for x in c.get("odds") or [] if x), None)
    if not o:
        return None, None, None
    ml = [decimale(fouille(o, "moneyline", s, "close", "odds") or fouille(o, "moneyline", s, "open", "odds")) for s in ("home", "draw", "away")]
    cotes = ml if all(ml) and sum(1 / x for x in ml) >= 1 else None
    ligne = re.sub(r"[^0-9.]", "", str(fouille(o, "total", "over", "close", "line") or ""))
    tot = [decimale(fouille(o, "total", s, "close", "odds")) for s in ("over", "under")]
    buts = (float(ligne), tot) if ligne and all(tot) and float(ligne) % 1 == 0.5 and sum(1 / x for x in tot) >= 1 else None
    return cotes, buts, (o.get("provider") or {}).get("name")


def affiches(ligue, maintenant, lire, tous_les_jours=False):
    """Matchs à venir : [{id, quand, heure, dom, ext, cotes, buts, bk}]. Lève une erreur si le flux est injoignable."""
    jours = [(maintenant + timedelta(days=k)).strftime("%Y%m%d") for k in range(JOURS)]
    premier = lire(FLUX.format(ligue, jours[0]))
    pages = [premier]
    cal = (premier.get("leagues") or [{}])[0]
    if cal.get("calendarType") == "day" and not tous_les_jours:
        avec = {str(d)[:10].replace("-", "") for d in cal.get("calendar") or []}
        jours = [jours[0]] + [j for j in jours[1:] if j in avec]
    for j in jours[1:]:
        try:
            pages.append(lire(FLUX.format(ligue, j)))
        except Exception as e:
            print("  espn", ligue, j, repr(e))
    sortie = {}
    for d in pages:
        for ev in d.get("events") or []:
            try:
                c = ev["competitions"][0]
                quand = datetime.fromisoformat(ev["date"].replace("Z", "+00:00")).astimezone(timezone.utc)
                if c["status"]["type"]["state"] != "pre" or quand < maintenant:
                    continue
                eq = {x["homeAway"]: x["team"]["displayName"] for x in c["competitors"]}
                cotes, buts, bk = lit_cotes(c)
                sortie[ev["id"]] = {"id": ev["id"], "quand": quand, "heure": bool(c.get("timeValid", True)), "dom": eq["home"], "ext": eq["away"],
                                    "cotes": cotes, "buts": buts, "bk": bk if cotes else None}
            except (KeyError, IndexError, TypeError, ValueError) as e:
                print("  affiche ignorée :", repr(e))
    return sorted(sortie.values(), key=lambda m: m["quand"])
