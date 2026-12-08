"""Poids officiels de l'Euro Stoxx 50 et leur dérive entre deux dates de publication.

Le fichier STOXX donne les poids de chaque titre en fin de trimestre (de fin 2017 à aujourd'hui).
Les titres y sont rangés sous des lignes de secteurs (ICB), et un titre peut apparaître deux fois
quand la classification a changé (2020) : on additionne donc les lignes par code SEDOL.
« - » signifie que le titre n'était pas dans l'indice à cette date.

Entre deux publications, l'indice ne change pas de composition : le poids de chaque titre
évolue avec son cours (« dérive ») :

    w_i(t) = w_i(t0) × P_i(t)/P_i(t0)  /  Σ_j w_j(t0) × P_j(t)/P_j(t0)
"""
import re

import numpy as np
import pandas as pd

from .univers import TICKER_DE_SEDOL


def _sedol(x):
    s = str(x).strip()
    if s.endswith(".0"):
        s = s[:-2]
    return s.zfill(6) if s.isdigit() else s


def lire_poids_officiels(fichier):
    """Lit le fichier STOXX et renvoie un tableau dates × tickers de poids (somme = 1 par date).

    Accepte aussi un CSV déjà converti (une ligne par date, une colonne par ticker Yahoo),
    tel que l'écrit ecrire_poids_csv().
    """
    if str(fichier).lower().endswith(".csv"):
        poids = pd.read_csv(fichier, index_col=0, parse_dates=True).fillna(0.0)
        return poids.div(poids.sum(axis=1), axis=0).sort_index()
    brut = pd.read_excel(fichier, header=None, dtype=object)
    ligne_entete = brut.index[brut.iloc[:, 1].astype(str).str.strip().eq("Symbol")][0]
    entete = brut.iloc[ligne_entete]
    colonnes_dates = {j: pd.to_datetime(re.sub(r"\s*Weight\s*$", "", str(v)), format="%d-%b-%Y")
                      for j, v in entete.items() if "Weight" in str(v)}

    lignes = []
    for _, l in brut.iloc[ligne_entete + 1:].iterrows():
        symbole, nom = l.iloc[1], l.iloc[0]
        if pd.isna(symbole) or str(nom).strip().lower().startswith("euro stoxx"):
            continue                                  # ligne de secteur ou ligne de l'indice
        for j, d in colonnes_dates.items():
            v = l.iloc[j]
            if isinstance(v, str) and v.strip() == "-" or pd.isna(v):
                continue
            lignes.append((_sedol(symbole), str(nom).strip(), d, float(v)))
    df = pd.DataFrame(lignes, columns=["sedol", "nom", "date", "poids"])

    inconnus = sorted(set(df["sedol"]) - set(TICKER_DE_SEDOL))
    if inconnus:
        noms = df.drop_duplicates("sedol").set_index("sedol").loc[inconnus, "nom"]
        raise KeyError("SEDOL absents de univers.CORRESPONDANCE (ajouter leur ticker Yahoo) :\n"
                       + "\n".join(f"  {s} : {n}" for s, n in noms.items()))
    df["ticker"] = df["sedol"].map(TICKER_DE_SEDOL)
    poids = df.pivot_table(index="date", columns="ticker", values="poids", aggfunc="sum").fillna(0.0)
    return poids.div(poids.sum(axis=1), axis=0).sort_index()


def ecrire_poids_csv(poids, fichier):
    """Enregistre les poids (dates × tickers) dans un CSV compact, en pourcentage."""
    (poids * 100).round(5).replace(0.0, np.nan).to_csv(fichier, float_format="%.5f")


def caler_sur_seances(dates, seances):
    """Associe à chaque date de publication la dernière séance de bourse disponible <= cette date."""
    seances = pd.DatetimeIndex(seances)
    res = {}
    for d in pd.DatetimeIndex(dates):
        avant = seances[seances <= d]
        if len(avant):
            res[d] = avant[-1]
    return res


def poids_derives(poids_officiels, prix):
    """Poids de l'indice à chaque séance : dernière publication, puis dérive avec les cours.

    Avant la première publication, les poids sont NaN. Un titre sans cours à la date de
    publication est retiré et les autres sont renormalisés (signalé dans l'attribut `manquants`).
    """
    titres = [t for t in poids_officiels.columns if t in prix.columns]
    P = prix[titres].ffill()
    calage = caler_sur_seances(poids_officiels.index, P.index)
    W = pd.DataFrame(np.nan, index=P.index, columns=poids_officiels.columns)
    manquants = {}
    pubs = sorted(calage.items(), key=lambda x: x[1])
    for k, (d_pub, s0) in enumerate(pubs):
        s1 = pubs[k + 1][1] if k + 1 < len(pubs) else None
        w0 = poids_officiels.loc[d_pub, titres]
        p0 = P.loc[s0]
        sans_prix = list(w0[(w0 > 0) & p0.isna()].index)
        if sans_prix:
            manquants[d_pub] = sans_prix
        w0 = w0.where(p0.notna(), 0.0)
        periode = P.index[(P.index >= s0) & ((P.index < s1) if s1 is not None else True)]
        rel = P.loc[periode].div(p0).fillna(1.0)          # cours relatif depuis la publication
        x = rel.mul(w0, axis=1)
        W.loc[periode, titres] = x.div(x.sum(axis=1), axis=0).values
        W.loc[periode, [t for t in W.columns if t not in titres]] = 0.0
    W.attrs["manquants"] = manquants
    return W


def rendement_indice_reconstitue(poids_jour, rendements):
    """Rendement de l'indice recalculé avec les poids officiels de la veille : Σ w_i,t-1 · r_i,t."""
    titres = [t for t in poids_jour.columns if t in rendements.columns]
    w = poids_jour[titres].shift(1).reindex(rendements.index)
    r = rendements[titres].fillna(0.0)
    return (w * r).sum(axis=1, min_count=1).where(w.notna().any(axis=1))
