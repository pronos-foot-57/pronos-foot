"""Combinés du jour : notés avant les matchs, réglés après. Mêmes règles que l'onglet Combiné de la page.

- rentable : trois favoris dont la cote, sur un même site, dépasse le prix juste d'au moins AV ;
- probable : les trois favoris les plus sûrs, sans regarder le prix (témoin, jamais conseillé).
Un ticket peut changer tant qu'aucun de ses matchs n'a commencé ; ensuite il est figé.
"""
from math import prod
import coupe
from bilan import GARDE, PARIS, lit_heure
from datetime import timedelta

AV, HAUT, SEUIL, MISE = 0.03, 0.25, 0.4, 10


def favoris(ligues, chasse, maintenant):
    """Favoris du jour pas encore commencés, du plus sûr au moins sûr, un seul match par club."""
    moy, jour, L, vus, T = {c["id"]: c["moy"] for c in chasse}, maintenant.astimezone(PARIS).date(), [], set(), []
    for m in (m for l in ligues for m in l["matchs"]):
        q = lit_heure(m["quand"])
        reperes = [coupe.sans_marge(c) for c in (m.get("cotes"), moy.get(m["id"]), m.get("ref")) if c]
        if q <= maintenant or q.astimezone(PARIS).date() != jour or not reperes:
            continue
        p = [min(r[i] for r in reperes) for i in range(3)]
        i = p.index(max(p))
        L.append({"id": m["id"], "dom": m["dom"], "ext": m["ext"], "q": m["quand"], "i": i, "p": round(p[i], 4),
                  "fr": {s: c[i] for s, c in (m.get("fr") or {}).items()}, "c": m["cotes"][i] if m.get("cotes") else None})
    for t in sorted(L, key=lambda t: -t["p"]):
        if t["dom"] not in vus and t["ext"] not in vus:
            vus |= {t["dom"], t["ext"]}
            T.append(t)
    return T


def ticket(site, jambes, cotes):
    return {"site": site, "c": round(prod(cotes), 3), "p": round(prod(t["p"] for t in jambes), 4),
            "m": [{**{k: t[k] for k in ("id", "dom", "ext", "q", "i", "p")}, "c": c} for t, c in zip(jambes, cotes)], "r": None}


def propose(T):
    """(ticket rentable ou None, trio le plus probable ou None)"""
    bons = []
    for s in {s for t in T for s in t["fr"]}:
        g = [t for t in T if s in t["fr"] and AV <= t["p"] * t["fr"][s] - 1 <= HAUT][:3]
        if len(g) == 3 and prod(t["p"] for t in g) >= SEUIL:
            bons.append(ticket(s, g, [t["fr"][s] for t in g]))
    trio, probable = T[:3], None
    if len(trio) == 3:
        communs = set.intersection(*(set(t["fr"]) for t in trio))
        if communs:
            s = max(communs, key=lambda s: prod(t["fr"][s] for t in trio))
            probable = ticket(s, trio, [t["fr"][s] for t in trio])
        elif all(t["c"] for t in trio):
            probable = ticket("", trio, [t["c"] for t in trio])
    return max(bons, key=lambda b: b["p"] * b["c"], default=None), probable


def commence(t, maintenant):
    return min(lit_heure(m["q"]) for m in t["m"]) <= maintenant


def met_a_jour(journal, ligues, chasse, maintenant):
    k = journal.setdefault("tickets", {"jours": {}, "total": {x: {"n": 0, "g": 0, "eur": 0.0} for x in ("rentable", "probable")}})
    jour = maintenant.astimezone(PARIS).date().isoformat()
    neuf = dict(zip(("rentable", "probable"), propose(favoris(ligues, chasse, maintenant))))
    for x, t in neuf.items():
        ancien = k["jours"].get(jour, {}).get(x)
        if ancien and commence(ancien, maintenant):
            continue
        if t:
            k["jours"].setdefault(jour, {})[x] = t
        elif ancien and x == "rentable":      # les cotes ont baissé avant le premier match : le ticket n'est plus proposé
            del k["jours"][jour][x]
    reel = {x["id"]: 0 if x["b"][0] > x["b"][1] else 1 if x["b"][0] == x["b"][1] else 2 for g in journal["jours"].values() for x in g}
    for g in k["jours"].values():
        for x, t in g.items():
            if t["r"]:
                continue
            for m in t["m"]:
                if m["id"] in reel:
                    m["ok"] = int(reel[m["id"]] == m["i"])
            etats = [m.get("ok") for m in t["m"]]
            if 0 in etats or all(etats):
                t["r"] = "p" if 0 in etats else "g"
                tot = k["total"][x]
                tot["n"] += 1
                tot["g"] += t["r"] == "g"
                tot["eur"] = round(tot["eur"] + (MISE * (t["c"] - 1) if t["r"] == "g" else -MISE), 2)
            elif max(lit_heure(m["q"]) for m in t["m"]) + timedelta(days=4) < maintenant:
                t["r"] = "a"                  # match reporté : ticket non compté
    limite = (maintenant - timedelta(days=GARDE)).date().isoformat()
    k["jours"] = {d: g for d, g in sorted(k["jours"].items()) if d >= limite and g}
    print("Tickets du jour :", {x: (t["site"], t["c"], t["p"], t["r"]) for x, t in k["jours"].get(jour, {}).items()}, k["total"])
    return journal
