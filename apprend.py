"""Apprentissage continu : après chaque journée, les poids du modèle sont corrigés avec les matchs joués.

Point de départ : régression de Poisson sur 12 458 matchs des cinq grands championnats, jusqu'à mai 2026.
Ensuite, chaque match joué depuis DEBUT corrige les poids (mise à jour bayésienne). Testé sur les saisons 2021 à 2025 :
gain de 0,00044 ± 0,00033 en log-vraisemblance 1N2 par rapport aux poids figés. Tout est recalculé à chaque passage :
il n'y a pas d'état à conserver.
"""
import math
from datetime import date
import numpy as np
import modele

DEBUT = date(2026, 7, 1)
SOUPLESSE = 0.5      # < 1 : apprend un peu plus vite que ne le voudrait la théorie
DEPART = np.array([-0.86678, -0.87114, 0.36651, 0.40931, 0.18386, 0.13434, 0.17989])
PRECISION = np.array([[19136.0, 0.0, 9125.68, 30896.12, 50282.85, 349.88, 2447.68], [0.0, 15822.0, 4368.02, 22649.26, 38610.89, 29.63, 1976.4], [9125.68, 4368.02, 8874.03, 23202.9, 36374.67, 458.18, 5861.9], [30896.12, 22649.26, 23202.9, 84398.4, 137872.01, 800.03, 9634.86], [50282.85, 38610.89, 36374.67, 137872.01, 227840.35, 1152.06, 13666.37], [349.88, 29.63, 458.18, 800.03, 1152.06, 513.8, 506.3], [2447.68, 1976.4, 5861.9, 9634.86, 13666.37, 506.3, 7624.04]])


def corrige(x, y, p0=DEPART, precision=PRECISION):
    """x : (n, 2, 7) signaux, y : (n, 2) buts."""
    b, pr = p0.copy(), precision * SOUPLESSE
    x, y = x.reshape(-1, x.shape[2]), y.reshape(-1)
    for _ in range(8):
        mu = np.exp(x @ b)
        b = b + np.linalg.solve(x.T @ (x * mu[:, None]) + pr, x.T @ (y - mu) - pr @ (b - p0))
    return b


def perte(b, x, buts):
    q = modele.probabilites(*np.exp(x @ b))
    return -math.log(q["p1"] if buts[0] > buts[1] else q["pn"] if buts[0] == buts[1] else q["p2"])


def apprends(liste, aujourdhui, debut=DEBUT, p0=DEPART, precision=PRECISION):
    """liste : objets Pays. Renvoie ([(jour, poids)], résumé). Chaque semaine n'utilise que les matchs d'avant."""
    lignes = []
    for pays in liste:
        for r in pays.x:
            if r["div"] or r["date"] < debut or r["date"] >= aujourdhui:
                continue
            p = pays.prepare(r["date"])
            if not p:
                continue
            try:
                lignes.append((r["date"].toordinal(), pays.signaux(p, r["dom"], r["ext"]), (r["FTHG"], r["FTAG"])))
            except ValueError:
                pass
    lignes.sort(key=lambda z: z[0])
    suite = [(0, p0)]
    if not lignes:
        return suite, None
    j = np.array([z[0] for z in lignes]); x = np.array([z[1] for z in lignes]); y = np.array([z[2] for z in lignes], float)
    for t in range(int(j[0]) + 7, aujourdhui.toordinal() + 7, 7):
        t = min(t, aujourdhui.toordinal())
        q = j < t
        suite.append((t, corrige(x[q], y[q], p0, precision)))
    jours = np.array([s[0] for s in suite])
    d = np.array([perte(p0, x[k], y[k]) - perte(suite[np.searchsorted(jours, j[k], "right") - 1][1], x[k], y[k]) for k in range(len(j))])
    marge = 1.96 * d.std() / math.sqrt(len(d))
    fin = suite[-1][1]
    ok = bool(d.mean() > -marge and np.abs(fin - p0).max() < 0.3 and np.isfinite(fin).all())
    resume = {"n": len(j), "semaine": int((j >= aujourdhui.toordinal() - 7).sum()), "gain": round(float(d.mean()), 5), "marge": round(marge, 5),
              "actif": ok, "avant": [round(float(v), 4) for v in p0], "apres": [round(float(v), 4) for v in fin]}
    return (suite if ok else [(0, p0)]), resume
