"""Modèle v3 : buts + tirs cadrés + tirs + avantage du terrain + Elo, deux divisions par pays.

Chaque signal donne un nombre attendu par équipe. Une régression de Poisson, réglée sur
les saisons 2019 à 2026 des cinq grands championnats, les combine en buts attendus. La page ajoute ensuite les absents et les cotes saisies.
"""
import math
from datetime import date
import numpy as np

# poids : base domicile, base extérieur, buts, tirs cadrés, tirs, avantage du terrain, Elo
POIDS = [-0.8477, -0.8521, 0.3736, 0.3985, 0.1814, 0.1335, 0.1875]
SUITE = None         # [(jour, poids)] appris en cours de saison, voir apprend.py


def poids_du(jour):
    """Poids connus ce jour-là : jamais ceux appris avec des matchs postérieurs."""
    return next((p for j, p in reversed(SUITE) if j <= jour), POIDS) if SUITE else POIDS


# signal : (colonnes, demi-vie en jours, prudence en matchs)
SIGNAUX = [(("FTHG", "FTAG"), 400, 4), (("HST", "AST"), 120, 3), (("HS", "AS"), 240, 1.5)]
RHO = -0.09          # correction des petits scores
HISTOIRE = 1100      # jours d'historique utilisés
NIVEAU_D2 = 0.8      # niveau supposé d'une équipe de deuxième division


class Pays:
    """matchs : liste triée de dicts {date, div (0 ou 1), dom, ext, FTHG, FTAG, HST, AST, HS, AS}"""

    def __init__(self, matchs):
        self.x = matchs = sorted(matchs, key=lambda r: r["date"])
        noms = sorted({r["dom"] for r in matchs} | {r["ext"] for r in matchs})
        self.i = {e: k for k, e in enumerate(noms)}
        self.n = len(noms)
        self.jour = np.array([r["date"].toordinal() for r in matchs])
        self.h = np.array([self.i[r["dom"]] for r in matchs])
        self.a = np.array([self.i[r["ext"]] for r in matchs])
        self.div = np.array([r["div"] for r in matchs])
        v = lambda c: np.array([np.nan if r.get(c) is None else r[c] for r in matchs], float)
        self.y = [(v(c[0]), v(c[1])) for c, _, _ in SIGNAUX]
        self.elo_apres = self._elo()
        self.memo = {}

    def _elo(self):
        """Elo après chaque match : liste de (jour, équipe, note), dans l'ordre."""
        note, suite = {}, []
        for r in self.x:
            for e in (r["dom"], r["ext"]):
                note.setdefault(e, 1500 - 200 * r["div"])
            ecart = r["FTHG"] - r["FTAG"]
            attendu = 1 / (1 + 10 ** (-(note[r["dom"]] + 65 - note[r["ext"]]) / 400))
            d = 20 * (1 + math.log1p(abs(ecart)) if ecart else 1) / 1.3 * (0.5 + 0.5 * np.sign(ecart) - attendu)
            note[r["dom"]] += d
            note[r["ext"]] -= d
            suite.append((r["date"].toordinal(), r["dom"], note[r["dom"]]))
            suite.append((r["date"].toordinal(), r["ext"], note[r["ext"]]))
        return suite

    def _forces(self, q, w, yh, ya, base, prudence):
        n, h, a, div = self.n, self.h[q], self.a[q], self.div[q]
        moy = lambda y: np.array([(w * y)[div == d].sum() / max(w[div == d].sum(), 1e-9) for d in (0, 1)])
        mh, ma = moy(yh), moy(ya)
        k = prudence * (mh[0] + ma[0]) / 2
        s = lambda i, v: np.bincount(i, v, n)
        pour, contre = s(h, w * yh) + s(a, w * ya), s(h, w * ya) + s(a, w * yh)
        att, dfs = base.copy(), 1 / base
        for _ in range(12):
            att = (pour + k * base) / (s(h, w * mh[div] * dfs[a]) + s(a, w * ma[div] * dfs[h]) + k)
            dfs = (contre + k / base) / (s(h, w * ma[div] * att[a]) + s(a, w * mh[div] * att[h]) + k)
        return mh[0], ma[0], att, dfs

    def prepare(self, jour):
        if jour not in self.memo:
            self.memo[jour] = self._prepare(jour)
        return self.memo[jour]

    def _prepare(self, jour):
        """Calcule les forces avec les seuls matchs joués avant `jour`."""
        j = jour.toordinal()
        q = np.where((self.jour < j) & (self.jour > j - HISTOIRE))[0]
        if len(q) < 100 or not (self.div[q] == 0).any():
            return None
        n, h, a = self.n, self.h, self.a
        w = 0.5 ** ((j - self.jour[q]) / 240)
        poids = np.bincount(h[q], w, n) + np.bincount(a[q], w, n)
        en_d2 = np.bincount(h[q], w * self.div[q], n) + np.bincount(a[q], w * self.div[q], n)
        base = NIVEAU_D2 ** np.divide(en_d2, poids, out=np.ones(n), where=poids > 0)
        f = []
        for (yh, ya), (_, vie, prudence) in zip(self.y, SIGNAUX):
            ok = q[~(np.isnan(yh[q]) | np.isnan(ya[q]))]
            f.append(self._forces(ok, 0.5 ** ((j - self.jour[ok]) / vie), yh[ok], ya[ok], base, prudence) if len(ok) > 100 else None)
        mh, ma, att, dfs = f[0]
        r = q[self.div[q] == 0]
        w = 0.5 ** ((j - self.jour[r]) / 400)
        yh, ya = self.y[0]
        ecart = (yh[r] - mh * att[h[r]] * dfs[a[r]]) - (ya[r] - ma * att[a[r]] * dfs[h[r]])
        terrain = np.bincount(h[r], w * ecart, n) / (np.bincount(h[r], w, n) + 15)
        note = {}
        for d, e, v in self.elo_apres:
            if d >= j:
                break
            note[e] = v
        vus = np.bincount(h[q], minlength=n) + np.bincount(a[q], minlength=n)
        return {"f": f, "terrain": terrain, "note": note, "vus": vus, "jour": j}

    def signaux(self, p, dom, ext):
        """Deux lignes (domicile, extérieur) de sept signaux, dans l'ordre des poids."""
        d, e = self.i[dom], self.i[ext]
        sig = []
        for s in p["f"]:
            if s is None:            # tirs absents : on se rabat sur rien plutôt que d'inventer
                raise ValueError("statistiques de tirs manquantes")
            mh, ma, att, dfs = s
            sig.append((math.log(mh * att[d] * dfs[e]), math.log(ma * att[e] * dfs[d])))
        t = p["terrain"][d]
        elo = (p["note"].get(dom, 1500) - p["note"].get(ext, 1500)) / 400
        return [[1.0, 0.0] + [z[0] for z in sig] + [t, elo], [0.0, 1.0] + [z[1] for z in sig] + [-t, -elo]]

    def buts(self, p, dom, ext):
        c = poids_du(p["jour"])
        return tuple(math.exp(sum(a * b for a, b in zip(c, x))) for x in self.signaux(p, dom, ext))


def explique(pays, p, dom, ext, jour):
    """Part de chaque facteur (valeurs de Shapley) et statistiques de la saison des deux clubs."""
    d, e = pays.i[dom], pays.i[ext]
    c = poids_du(p["jour"])
    ecarts = []
    for k, (mh, ma, att, dfs) in enumerate(p["f"]):
        ecarts.append((c[2 + k] * math.log(att[d] * dfs[e]), c[2 + k] * math.log(att[e] * dfs[d])))
    t = c[5] * p["terrain"][d]
    elo = c[6] * (p["note"].get(dom, 1500) - p["note"].get(ext, 1500)) / 400
    groupes = {"buts": ecarts[0], "tirs": tuple(a + b for a, b in zip(ecarts[1], ecarts[2])), "terrain": (t, -t), "elo": (elo, -elo)}
    final = [math.log(x) for x in pays.buts(p, dom, ext)]
    depart = [final[k] - sum(g[k] for g in groupes.values()) for k in (0, 1)]
    noms = list(groupes)

    def proba(masque):
        x = [math.exp(depart[k] + sum(groupes[n][k] for i, n in enumerate(noms) if masque >> i & 1)) for k in (0, 1)]
        g = probabilites(*x)
        return g["p1"], g["p2"]
    val = [proba(m) for m in range(16)]
    parts = {}
    for i, n in enumerate(noms):
        s = [0.0, 0.0]
        for m in range(16):
            if not m >> i & 1:
                k = bin(m).count("1")
                w = math.factorial(k) * math.factorial(3 - k) / 24
                for z in (0, 1):
                    s[z] += w * (val[m | 1 << i][z] - val[m][z])
        parts[n] = [round(v, 4) for v in s]
    debut = date(jour.year if jour.month >= 7 else jour.year - 1, 7, 1)
    saison = [r for r in pays.x if debut <= r["date"] < jour]
    division = {}
    for r in saison:
        division[r["dom"]] = division[r["ext"]] = r["div"]

    def club(nom):
        x = [(r, r["dom"] == nom) for r in saison if nom in (r["dom"], r["ext"])]
        if not x:
            return None
        moy = lambda a, b: round(float(np.mean([v for v in (r[a] if h else r[b] for r, h in x) if v is not None] or [0])), 2)
        rivaux = sorted((q for q, v in division.items() if v == division[nom]), key=lambda q: -p["note"].get(q, 1500))
        forme = "".join("N" if r["FTHG"] == r["FTAG"] else "V" if (r["FTHG"] > r["FTAG"]) == h else "D" for r, h in x[-5:])
        return {"n": len(x), "bp": moy("FTHG", "FTAG"), "bc": moy("FTAG", "FTHG"), "tp": moy("HST", "AST"), "tc": moy("AST", "HST"),
                "elo": round(p["note"].get(nom, 1500)), "rang": rivaux.index(nom) + 1, "sur": len(rivaux), "div": division[nom], "forme": forme}
    return {"depart": [round(v, 4) for v in val[0]], "parts": parts, "clubs": [club(dom), club(ext)]}


def probabilites(l, m, rho=RHO):
    k = np.arange(11)
    fac = np.array([math.factorial(i) for i in k], float)
    g = np.outer(np.exp(-l) * l ** k / fac, np.exp(-m) * m ** k / fac)
    g[0, 0] *= 1 - l * m * rho; g[0, 1] *= 1 + l * rho; g[1, 0] *= 1 + m * rho; g[1, 1] *= 1 - rho
    g /= g.sum()
    i, j = np.indices(g.shape)
    s = lambda c: float(g[c].sum())
    top = np.argsort(-g, axis=None)[:3]
    return {"p1": s(i > j), "pn": s(i == j), "p2": s(i < j), "plus25": s(i + j > 2), "deux": s((i > 0) & (j > 0)),
            "scores": [[f"{x // 11}-{x % 11}", float(g.flat[x])] for x in top]}


def hors_marge(cotes):
    s = sum(1 / c for c in cotes)
    return [1 / c / s for c in cotes]


def verifie(pays, debut, fin=None):
    """Rejoue les matchs de première division avec les seules infos d'avant leur jour."""
    jour = p = None
    n = ok = dom = 0
    annonce = logm = logc = 0.0
    nc = okc = okmc = 0
    paris = []
    for r in pays.x:
        if r["div"] or r["date"] < debut or (fin and r["date"] > fin):
            continue
        if r["date"] != jour:
            jour, p = r["date"], pays.prepare(r["date"])
        if not p:
            continue
        x = probabilites(*pays.buts(p, r["dom"], r["ext"]))
        q = [x["p1"], x["pn"], x["p2"]]
        reel = 0 if r["FTHG"] > r["FTAG"] else 1 if r["FTHG"] == r["FTAG"] else 2
        bon = q.index(max(q)) == reel
        n += 1; ok += bon; dom += reel == 0; annonce += max(q)
        c = r.get("cotes")
        if c:
            z = hors_marge(c)
            nc += 1; okmc += bon; okc += z.index(max(z)) == reel
            logm -= math.log(q[reel]); logc -= math.log(z[reel])
            paris += [(c[k] - 1 if k == reel else -1) for k in range(3) if q[k] * c[k] > 1.05]
    if not n:
        return None
    return {"n": n, "juste": ok / n, "annonce": annonce / n, "domicile": dom / n, "nc": nc,
            "juste_modele": okmc / nc if nc else None, "juste_cotes": okc / nc if nc else None,
            "log_modele": logm / nc if nc else None, "log_cotes": logc / nc if nc else None,
            "paris": len(paris), "rendement": sum(paris) / len(paris) if paris else None}
