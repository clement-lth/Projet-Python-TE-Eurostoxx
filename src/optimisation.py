"""Construction du portefeuille : deux façons de rester proche de l'indice.

Dans les deux cas, w_b désigne les poids OFFICIELS de l'Euro Stoxx 50 à la date du calcul.

Méthode "te" (Tracking Error)
    max  w'μ     s.c.  TE(w) = sqrt((w - w_b)'Σ(w - w_b)) <= TE_max,  Σ w = L,  0 <= w_i <= w_max
    Problème non linéaire (contrainte quadratique) : résolu avec SLSQP (scipy).

Méthode "ecart" (écart de poids à l'indice)
    max  w'μ     s.c.  |w_i - L·w_b,i| <= δ,  Σ w = L,  w_i >= 0
    Problème linéaire : résolu exactement avec linprog (méthode HiGHS).

L est le niveau d'investissement (1 = 100 % investi, > 1 = levier financé à taux nul).
"""
import numpy as np
from scipy.optimize import linprog, minimize


# ----------------------------------------------------------------------------- mesures ex ante
def te_carre(w, p):
    a = w - p.w_b
    return float(a @ p.Sigma @ a)


def tracking_error(w, p):
    """Tracking Error ex ante contre l'indice aux poids officiels : sqrt((w - w_b)'Σ(w - w_b))."""
    return float(np.sqrt(max(te_carre(w, p), 0.0)))


def statistiques(w, p):
    te = tracking_error(w, p)
    actif = float((w - p.w_b) @ p.mu)
    return {
        "rdt_espere": float(w @ p.mu),
        "rdt_actif": actif,
        "te": te,
        "ir": actif / te if te > 0 else np.nan,
        "vol": float(np.sqrt(w @ p.Sigma @ w)),
        "beta": float(w @ p.beta),
        "n_titres": int((w > 1e-4).sum()),
    }


# ----------------------------------------------------------------------------- méthode TE
def _contrainte_somme(n, L):
    return {"type": "eq", "fun": lambda w: w.sum() - L, "jac": lambda w: np.ones(n)}


def min_tracking_error(p, w_max=1.0, investissement=1.0):
    """Portefeuille le plus proche de l'indice (réplication) : TE minimale.

    Si les poids officiels respectent les contraintes (100 % investi, w_b <= w_max), c'est
    l'indice lui-même, de TE nulle. Sinon (levier, plafond plus bas), on optimise.
    """
    n = len(p.mu)
    x0 = np.clip(investissement * p.w_b, 0, w_max)
    if abs(investissement - 1) < 1e-12 and np.all(p.w_b <= w_max + 1e-12):
        return p.w_b.copy()
    x0 = x0 * investissement / x0.sum()
    res = minimize(lambda w: te_carre(w, p), x0,
                   jac=lambda w: 2 * p.Sigma @ (w - p.w_b),
                   bounds=[(0, w_max)] * n, constraints=[_contrainte_somme(n, investissement)],
                   method="SLSQP", options={"maxiter": 1000, "ftol": 1e-14})
    return res.x


def optimiser_te(p, te_max, w_max=0.15, investissement=1.0, x0=None):
    """Rendement espéré maximal sous contrainte de Tracking Error."""
    n = len(p.mu)
    if x0 is None:
        x0 = min_tracking_error(p, w_max, investissement)
    if tracking_error(x0, p) > te_max:
        # TE_max plus basse que la TE minimale atteignable : on rend la réplication
        return x0, False
    contraintes = [
        _contrainte_somme(n, investissement),
        {"type": "ineq",
         "fun": lambda w: te_max**2 - te_carre(w, p),
         "jac": lambda w: -2 * p.Sigma @ (w - p.w_b)},
    ]
    res = minimize(lambda w: -(w @ p.mu), x0, jac=lambda w: -p.mu,
                   bounds=[(0, w_max)] * n, constraints=contraintes,
                   method="SLSQP", options={"maxiter": 2000, "ftol": 1e-12})
    w = np.clip(res.x, 0, None)
    w *= investissement / w.sum()
    # SLSQP signale parfois un échec alors que la solution respecte les contraintes :
    # on juge sur le respect effectif de la contrainte de TE.
    ok = tracking_error(w, p) <= te_max * 1.001 and w @ p.mu >= x0 @ p.mu
    return (w if ok else x0), bool(ok)


# ----------------------------------------------------------------------------- méthode écart de poids
def optimiser_ecart(p, ecart_max, investissement=1.0, w_indice=None):
    """Rendement espéré maximal avec chaque poids à ± ecart_max de son poids officiel.

    Programme linéaire : la solution surpondère au maximum les titres au meilleur μ
    et sous-pondère au maximum ceux au plus mauvais μ.
    """
    w_ref = investissement * np.asarray(p.w_b if w_indice is None else w_indice, dtype=float)
    bornes = list(zip(np.maximum(0, w_ref - ecart_max), w_ref + ecart_max))
    res = linprog(-p.mu, A_eq=np.ones((1, len(p.mu))), b_eq=[investissement],
                  bounds=bornes, method="highs")
    if not res.success:
        return w_ref, False
    return res.x, True


# ----------------------------------------------------------------------------- aiguillage
def construire(p, methode, te_max=0.02, ecart_max=0.02, w_max=0.15, investissement=1.0):
    """Construit le portefeuille selon la méthode choisie ("te" ou "ecart")."""
    if methode == "te":
        return optimiser_te(p, te_max, w_max, investissement)
    if methode == "ecart":
        return optimiser_ecart(p, ecart_max, investissement)
    raise ValueError(f"méthode inconnue : {methode}")


# ----------------------------------------------------------------------------- frontières (analyse)
def frontiere_te(p, grille, w_max=0.15, investissement=1.0):
    """Meilleur portefeuille pour chaque TE de la grille."""
    w0 = min_tracking_error(p, w_max, investissement)
    lignes = []
    for te in grille:
        w, ok = optimiser_te(p, te, w_max, investissement, x0=w0)
        lignes.append({"contrainte": te, "ok": ok, **statistiques(w, p)})
    return lignes


def frontiere_ecart(p, grille, investissement=1.0):
    """Meilleur portefeuille pour chaque écart de poids maximal de la grille."""
    lignes = []
    for d in grille:
        w, ok = optimiser_ecart(p, d, investissement)
        lignes.append({"contrainte": d, "ok": ok, **statistiques(w, p)})
    return lignes


def min_variance(p, rdt_cible=None, w_max=1.0):
    """Frontière de Markowitz (pour comparaison) : variance minimale à rendement donné."""
    n = len(p.mu)
    cons = [_contrainte_somme(n, 1.0)]
    if rdt_cible is not None:
        cons.append({"type": "eq", "fun": lambda w: w @ p.mu - rdt_cible, "jac": lambda w: p.mu})
    res = minimize(lambda w: w @ p.Sigma @ w, np.full(n, 1 / n), jac=lambda w: 2 * p.Sigma @ w,
                   bounds=[(0, w_max)] * n, constraints=cons, method="SLSQP",
                   options={"maxiter": 1000, "ftol": 1e-12})
    return res.x, res.success


def rendement_max_atteignable(mu, w_max):
    """Rendement maximal d'un portefeuille 100 % investi avec w_i <= w_max (on remplit les meilleurs)."""
    w, reste = np.zeros(len(mu)), 1.0
    for i in np.argsort(mu)[::-1]:
        w[i] = min(w_max, reste)
        reste -= w[i]
        if reste <= 1e-12:
            break
    return float(w @ mu)


def frontiere_markowitz(p, w_max, n_points=30):
    w_mv, _ = min_variance(p, None, w_max)
    cibles = np.linspace(w_mv @ p.mu, rendement_max_atteignable(p.mu, w_max) - 1e-4, n_points)
    pts = []
    for cible in cibles:
        w, ok = min_variance(p, cible, w_max)
        if ok:
            pts.append((float(np.sqrt(w @ p.Sigma @ w)), float(w @ p.mu)))
    return np.array(pts)
