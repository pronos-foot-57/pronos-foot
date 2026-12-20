"""Bilan de la veille : on garde la dernière prédiction affichée avant chaque coup d'envoi, puis on la compare au score (ESPN).

Le journal voyage dans data.json : il est relu sur la page en ligne à chaque passage. Une prédiction n'est jamais
modifiée après le coup d'envoi. Le détail est gardé 45 jours, le total depuis le début.
"""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import coupe, espn, modele

PARIS = ZoneInfo("Europe/Paris")
GARDE = 45            # jours de détail
ABANDON = 4           # au-delà, un match sans score est considéré comme reporté


def lit_heure(t):
    return datetime.fromisoformat(t.replace("Z", "+00:00"))


def prediction(m):
    """Les trois pourcentages affichés dans l'onglet Matchs."""
    if m.get("cotes"):
        return coupe.sans_marge(m["cotes"])
    if m.get("p1") is not None:
        return [m["p1"], m["pn"], m["p2"]]
    if m.get("modele") and m.get("bd"):
        x = modele.probabilites(m["bd"], m["be"])
        return [x["p1"], x["pn"], x["p2"]]
    return None


def scores(ligue, jours, lire):
    """Matchs terminés : [(id ESPN, coup d'envoi, dom, ext, buts dom, buts ext)], au bout du temps réglementaire."""
    sortie = []
    for j in jours:
        for ev in lire(espn.FLUX.format(ligue, j)).get("events") or []:
            try:
                c = ev["competitions"][0]
                s = c["status"]["type"]
                if not s.get("completed") or s.get("state") != "post":
                    continue
                e = {x["homeAway"]: x for x in c["competitors"]}
                if "AET" in str(s.get("name", "")) + str(s.get("detail", "")) + str(s.get("shortDetail", "")):
                    b = [sum(int(float(p["value"] if "value" in p else p["displayValue"])) for p in e[k]["linescores"][:2]) for k in ("home", "away")]
                else:
                    b = [int(e[k]["score"]) for k in ("home", "away")]
                sortie.append((str(ev["id"]), lit_heure(ev["date"]), e["home"]["team"]["displayName"], e["away"]["team"]["displayName"], *b))
            except (KeyError, IndexError, TypeError, ValueError):
                continue
    return sortie


def met_a_jour(avant, ligues, maintenant, lire, flux):
    """avant : journal précédent ou None. flux : {code: identifiant ESPN}."""
    j = avant or {"debut": maintenant.astimezone(PARIS).date().isoformat(), "attente": {}, "jours": {}, "total": {"n": 0, "ok": 0, "att": 0.0}}
    attente = j["attente"]
    for l in ligues:
        for m in l["matchs"]:
            p = prediction(m)
            if p and lit_heure(m["quand"]) > maintenant:
                attente[m["id"]] = {"lg": l["code"], "dom": m["dom"], "ext": m["ext"], "q": m["quand"], "p": [round(v, 4) for v in p]}
    finis = {}
    for k, a in attente.items():
        if lit_heure(a["q"]) + timedelta(minutes=105) < maintenant:
            finis.setdefault(a["lg"], {})[k] = a
    deja = {x["id"] for g in j["jours"].values() for x in g}
    for lg, g in finis.items():
        # ESPN range ses journées à l'heure américaine : on regarde aussi la veille
        jours = sorted({(lit_heure(a["q"]) - timedelta(hours=h)).strftime("%Y%m%d") for a in g.values() for h in (0, 5)})
        try:
            s = scores(flux[lg], jours, lire)
        except Exception as e:
            print("  scores", lg, repr(e))
            continue
        clubs = {c for a in g.values() for c in (a["dom"], a["ext"])}
        for n, q, dom, ext, b1, b2 in s:
            if lg == "CDF":
                k = "CDF" + n if "CDF" + n in g else None
            else:
                d, e = espn.retrouve(dom, clubs), espn.retrouve(ext, clubs)
                k = next((k for k, a in g.items() if a["dom"] == d and a["ext"] == e and abs(lit_heure(a["q"]) - q) < timedelta(hours=30)), None)
            if not k or k not in attente or k in deja:
                continue
            a = attente.pop(k)
            i = a["p"].index(max(a["p"]))
            reel = 0 if b1 > b2 else 1 if b1 == b2 else 2
            jour = lit_heure(a["q"]).astimezone(PARIS).date().isoformat()
            j["jours"].setdefault(jour, []).append({"id": k, "lg": lg, "dom": a["dom"], "ext": a["ext"], "q": a["q"], "i": i, "p": a["p"][i], "b": [b1, b2], "ok": int(i == reel)})
            j["total"]["n"] += 1
            j["total"]["ok"] += int(i == reel)
            j["total"]["att"] = round(j["total"]["att"] + a["p"][i], 4)
    for k in [k for k, a in attente.items() if lit_heure(a["q"]) + timedelta(days=ABANDON) < maintenant]:
        del attente[k]
    limite = (maintenant - timedelta(days=GARDE)).date().isoformat()
    j["jours"] = {d: sorted(g, key=lambda x: x["q"]) for d, g in sorted(j["jours"].items()) if d >= limite}
    print("Bilan :", len(attente), "prédictions en attente,", j["total"])
    return j


def en_resultats(journal):
    """Scores au format du suivi : {id: [buts dom, buts ext, None]}"""
    return {x["id"]: [*x["b"], None] for g in journal["jours"].values() for x in g}
