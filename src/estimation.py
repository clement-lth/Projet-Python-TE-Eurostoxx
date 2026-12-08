"""Estimation des paramètres utilisés par l'optimiseur, sur une fenêtre de rendements passés.

Tout est annualisé. Le benchmark est l'Euro Stoxx 50 avec ses poids officiels w_b : la
Tracking Error d'un portefeuille w est la volatilité de son rendement actif (w - w_b)'R :

    TE²(w) = (w - w_b)' Σ (w - w_b)

avec Σ la covariance des actions de l'indice à la date considérée. On estime aussi la série
de l'indice ^STOXX50E elle-même, pour les bêtas et le rendement de marché du CAPM.

Certains titres ont moins d'historique que la fenêtre (introductions en bourse récentes) :
les moyennes et covariances sont alors calculées sur les séances disponibles (covariance
« par paires »), puis la matrice est corrigée pour rester semi-définie positive.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .univers import INDICE


@dataclass
class Parametres:
    titres: list
    w_b: np.ndarray       # poids officiels de l'indice (titres de l'univers, somme = 1)
    mu: np.ndarray        # rendements espérés des actions
    mu_b: float           # rendement espéré de l'indice ^STOXX50E
    Sigma: np.ndarray     # covariance des actions
    c: np.ndarray         # covariance action / indice
    var_b: float          # variance de l'indice
    beta: np.ndarray      # bêta de chaque action contre l'indice


def rendre_psd(S, plancher=1e-10):
    """Matrice semi-définie positive la plus proche (valeurs propres négatives ramenées au plancher)."""
    S = (S + S.T) / 2
    vp, vecp = np.linalg.eigh(S)
    if vp.min() >= plancher:
        return S
    S2 = vecp @ np.diag(np.clip(vp, plancher, None)) @ vecp.T
    return (S2 + S2.T) / 2


def ledoit_wolf(X):
    """Covariance de Ledoit et Wolf (2004) : mélange de la covariance empirique et d'une
    cible diagonale, avec l'intensité optimale. Plus stable quand il y a beaucoup de titres.
    Les rendements manquants sont remplacés par la moyenne du titre (écart nul)."""
    X = np.asarray(X, dtype=float)
    X = X - np.nanmean(X, axis=0)
    X = np.nan_to_num(X, nan=0.0)
    T, N = X.shape
    S = X.T @ X / T
    m = np.trace(S) / N
    cible = m * np.eye(N)
    d2 = np.sum((S - cible) ** 2) / N
    # (1/T²) Σ_t ||x_t x_t' - S||² , écrit sans boucle
    b2_barre = (np.sum(np.sum(X**2, axis=1) ** 2) - T * np.sum(S**2)) / (T**2 * N)
    b2 = min(b2_barre, d2)
    intensite = b2 / d2 if d2 > 0 else 0.0
    return intensite * cible + (1 - intensite) * S, intensite


def covariance(r, methode="echantillon"):
    if methode == "echantillon":
        if r.notna().all().all():
            return r.cov().values
        return rendre_psd(r.cov(min_periods=20).fillna(0.0).values)
    if methode == "ledoit_wolf":
        return ledoit_wolf(r.values)[0]
    raise ValueError(f"méthode de covariance inconnue : {methode}")


def score_momentum(r):
    """Momentum 12-1 : rendement des 12 derniers mois en excluant le dernier mois.
    Un titre sans 12 mois d'historique reçoit un score neutre (0)."""
    if len(r) < 252:
        raise ValueError("le momentum demande au moins 252 séances d'historique")
    fenetre = r.iloc[-252:-21]
    cumul = (1 + fenetre.fillna(0)).prod() - 1
    complet = fenetre.notna().mean() > 0.9
    z = (cumul - cumul[complet].mean()) / cumul[complet].std()
    return z.where(complet, 0.0)


def estimer(r, w_b, cov="echantillon", rendements="historique", shrinkage=0.5, ic=0.05, ann=252):
    """Estime les paramètres sur la fenêtre de rendements journaliers `r` (actions + indice).

    w_b : poids officiels des titres de `r` (dans le même ordre), renormalisés à 1.
    """
    titres = [c for c in r.columns if c != INDICE]
    cols = titres + [INDICE]
    V = covariance(r[cols], cov) * ann
    Sigma, c, var_b = V[:-1, :-1], V[:-1, -1], V[-1, -1]
    beta = c / var_b
    mu_b = r[INDICE].mean() * ann

    if rendements == "historique":
        # Moyenne historique rétrécie vers le rendement CAPM (bêta × rendement de l'indice)
        mu_hist = r[titres].mean().values * ann
        mu = (1 - shrinkage) * mu_hist + shrinkage * beta * mu_b
    elif rendements == "momentum":
        # Règle de Grinold : alpha = IC × volatilité spécifique × score
        vol_spec = np.sqrt(np.clip(np.diag(Sigma) - beta**2 * var_b, 1e-8, None))
        alpha = ic * vol_spec * score_momentum(r[titres]).values
        mu = beta * mu_b + alpha
    else:
        raise ValueError(f"méthode de rendements espérés inconnue : {rendements}")

    w_b = np.asarray(w_b, dtype=float)
    return Parametres(titres=titres, w_b=w_b / w_b.sum(), mu=mu, mu_b=float(mu_b), Sigma=Sigma,
                      c=c, var_b=float(var_b), beta=beta)
