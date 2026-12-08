"""Téléchargement et préparation des données : cours Yahoo Finance et poids officiels de l'indice.

- Cours de clôture de tous les titres passés par l'indice depuis fin 2017 et de ^STOXX50E,
  non ajustés des dividendes (l'indice est un indice prix : on reste cohérent avec lui).
  Les cotations hors zone euro sont converties en euros, la série de Linde est raccordée
  (voir univers.py).
- Poids officiels de l'Euro Stoxx 50 (fichier STOXX trimestriel), qui dérivent ensuite avec
  les cours d'une publication à la suivante (voir indice.py).

Si Yahoo ne répond pas, on relit la dernière copie locale. Sans copie locale, des cours
SIMULÉS sont générés pour que le code tourne quand même (et c'est signalé). Les poids
officiels, eux, viennent toujours du fichier STOXX.
"""
import logging
import os
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .indice import caler_sur_seances, lire_poids_officiels, poids_derives
from .univers import CHANGES, COMPOSANTS, DEVISES, INDICE, RACCORDS, SECTEURS

logging.getLogger("yfinance").setLevel(logging.CRITICAL)


@dataclass
class Donnees:
    prix: pd.DataFrame              # cours en euros : une colonne par titre + l'indice (NaN hors cotation)
    poids_officiels: pd.DataFrame   # poids publiés : une ligne par date de publication, une colonne par titre
    source: str                     # "yahoo", "cache" ou "simulation"
    exclus: list                    # titres sans aucun cours
    _poids_jour: pd.DataFrame = field(default=None, repr=False)

    @property
    def titres(self):
        return [c for c in self.prix.columns if c != INDICE]

    @property
    def rendements(self):
        return self.prix.pct_change(fill_method=None).iloc[1:]

    @property
    def poids_indice(self):
        """Poids de l'indice à chaque séance (publication officielle puis dérive avec les cours)."""
        if self._poids_jour is None:
            self._poids_jour = poids_derives(self.poids_officiels, self.prix)
        return self._poids_jour

    @property
    def dates_publication(self):
        """Séances correspondant aux dates de publication des poids officiels."""
        return pd.DatetimeIndex(sorted(caler_sur_seances(self.poids_officiels.index, self.prix.index).values()))

    def poids_indice_a(self, date):
        """Poids de l'indice à une séance donnée (seulement les titres présents dans l'indice)."""
        w = self.poids_indice.loc[pd.Timestamp(date)]
        return w[w > 0]


# ----------------------------------------------------------------------------- Yahoo
def tickers_a_telecharger():
    remplacants = [r[0] for r in RACCORDS.values()]
    return list(COMPOSANTS) + remplacants + list(CHANGES.values()) + [INDICE]


def telecharger_prix(tickers, debut, fin=None):
    import yfinance as yf
    brut = yf.download(tickers, start=debut, end=fin, auto_adjust=False,
                       progress=False, group_by="column", threads=True)
    prix = brut["Close"].copy()
    prix.index = pd.to_datetime(prix.index).tz_localize(None)
    return prix


def convertir_en_euros(brut):
    """Convertit les cotations en USD ou en pence, puis raccorde les séries (Linde)."""
    prix = brut.copy()
    changes = {dev: brut[t].ffill() for dev, t in CHANGES.items() if t in brut}

    def en_euros(serie, devise):
        if devise == "USD":
            return serie / changes["USD"]
        if devise == "GBp":
            return serie / 100 * changes["GBp"]
        return serie

    for t, dev in DEVISES.items():
        if t in prix and dev != "EUR":
            prix[t] = en_euros(brut[t], dev)
    for t, (remplacant, dev, depuis) in RACCORDS.items():
        if t not in prix or remplacant not in brut:
            continue
        r = en_euros(brut[remplacant], dev)
        vrai = prix[t].copy()
        jonction = vrai.loc[depuis:].first_valid_index()
        if jonction is None:
            continue
        avant = r.loc[:jonction]
        facteur = vrai.loc[jonction] / avant.ffill().iloc[-1]
        prix[t] = pd.concat([avant.iloc[:-1] * facteur, vrai.loc[jonction:]])
    return prix[[c for c in list(COMPOSANTS) + [INDICE] if c in prix]]


# ----------------------------------------------------------------------------- simulation
# Premières cotations de quelques titres, pour que la simulation ressemble au vrai historique
PREMIERES_COTATIONS = {"PRX.AS": "2019-09-11", "ADYEN.AS": "2018-06-13", "ENR.DE": "2020-09-28",
                       "UMG.AS": "2021-09-21"}


def simuler(poids_officiels, debut, fin=None, graine=42):
    """Cours SIMULÉS (modèle à facteurs) : uniquement si aucune donnée réelle n'est disponible.

    L'indice est recalculé avec les poids officiels qui dérivent, plus un petit bruit.
    """
    tickers = list(COMPOSANTS)
    rng = np.random.default_rng(graine)
    dates = pd.bdate_range(debut, fin or pd.Timestamp.today().normalize())
    n, T = len(tickers), len(dates)
    secteurs = pd.Series([SECTEURS[t] for t in tickers]).astype("category").cat.codes.values
    marche = rng.normal(0.0003, 0.011, T)
    fact_sect = rng.normal(0, 0.006, (T, secteurs.max() + 1))
    betas = rng.uniform(0.7, 1.3, n)
    alphas = rng.normal(0.0001, 0.0003, n)
    idio = rng.normal(0, 1, (T, n)) * rng.uniform(0.008, 0.016, n)
    r = alphas + marche[:, None] * betas + fact_sect[:, secteurs] + idio
    prix = pd.DataFrame(50 * np.exp(np.cumsum(r, axis=0)), index=dates, columns=tickers)
    for t, d in PREMIERES_COTATIONS.items():
        prix.loc[:pd.Timestamp(d) - pd.Timedelta(days=1), t] = np.nan
    W = poids_derives(poids_officiels, prix)
    r_ind = (W.shift(1) * prix.pct_change(fill_method=None)).sum(axis=1, min_count=1)
    r_ind = r_ind.fillna(pd.Series(marche, index=dates))          # avant la 1re publication
    r_ind += rng.normal(0, 0.0005, T)                               # petit écart de réplication
    r_ind.iloc[0] = 0
    prix[INDICE] = 3500 * (1 + r_ind).cumprod()
    return prix


# ----------------------------------------------------------------------------- chargement
def nettoyer(prix, trous_max=5):
    """Garde les séances où l'indice cote, bouche les petits trous, retire les titres sans cours."""
    prix = prix.sort_index()
    prix = prix[prix[INDICE].notna()]
    exclus = [c for c in prix.columns if c != INDICE and prix[c].notna().sum() == 0]
    prix = prix.drop(columns=exclus)
    # On ne bouche que les trous à l'intérieur de la période de cotation de chaque titre
    pendant = prix.ffill().notna() & prix.bfill().notna()
    prix = prix.ffill(limit=trous_max).where(pendant | prix.notna())
    return prix, exclus


def charger_donnees(debut, fin=None, dossier="data", maj=True, verbeux=True,
                    fichier_poids="indice/eurostoxx50_poids_officiels.xlsx"):
    """Charge les cours (Yahoo, sinon copie locale, sinon simulation) et les poids officiels."""
    dire = print if verbeux else (lambda *a: None)
    poids_off = lire_poids_officiels(fichier_poids)
    dire(f"Poids officiels : {len(poids_off)} publications, du {poids_off.index[0]:%d/%m/%Y} "
         f"au {poids_off.index[-1]:%d/%m/%Y}, {poids_off.shape[1]} titres différents.")
    f_prix = os.path.join(dossier, "prix.csv")

    prix, source = None, None
    if maj:
        try:
            brut = telecharger_prix(tickers_a_telecharger(), debut, fin)
            if brut.dropna(how="all").shape[0] < 250 or brut[INDICE].isna().all():
                raise RuntimeError("téléchargement incomplet")
            prix = convertir_en_euros(brut)
            os.makedirs(dossier, exist_ok=True)
            prix.to_csv(f_prix)
            source = "yahoo"
            dire(f"Cours téléchargés depuis Yahoo Finance ({len(prix)} séances, convertis en euros).")
        except Exception as e:
            dire(f"Téléchargement impossible ({e}).")
            prix = None
    if prix is None and os.path.exists(f_prix):
        prix = pd.read_csv(f_prix, index_col=0, parse_dates=True)
        prix = prix.loc[debut:fin] if fin else prix.loc[debut:]
        source = "cache"
        dire(f"Lecture de la copie locale {f_prix}.")
    if prix is None:
        dire("ATTENTION : aucune donnée réelle disponible, utilisation de cours SIMULÉS.")
        prix = simuler(poids_off, debut, fin)
        source = "simulation"

    prix, exclus = nettoyer(prix)
    if exclus:
        dire("Titres sans aucun cours (exclus) : " + ", ".join(exclus))
    donnees = Donnees(prix=prix, poids_officiels=poids_off, source=source, exclus=exclus)
    manquants = donnees.poids_indice.attrs.get("manquants", {})
    for d, ts in manquants.items():
        dire(f"Publication du {d:%d/%m/%Y} : pas de cours pour {', '.join(ts)} (poids redistribué).")
    derniere = poids_off.index[-1]
    if prix.index[-1] - derniere > pd.Timedelta(days=100):
        dire(f"Attention : les derniers poids officiels datent du {derniere:%d/%m/%Y}. "
             "Pensez à mettre à jour le fichier STOXX.")
    return donnees
