"""Backtest glissant de la stratégie, avec rééquilibrage trimestriel et frais.

À chaque date de rééquilibrage t (par défaut la dernière séance de chaque trimestre, date à
laquelle STOXX publie les poids officiels) :
  1. l'univers est la composition officielle de l'indice en t ;
  2. on estime μ, Σ, c, σ_b² sur les FENETRE_ESTIMATION séances qui précèdent (t incluse) ;
  3. on construit le portefeuille cible (méthode "te" ou "ecart") autour des poids officiels ;
  4. on passe les ordres au cours de clôture de t, en payant FRAIS_BP sur le montant échangé.
Entre deux rééquilibrages, les poids du portefeuille ET ceux de l'indice dérivent avec les
cours (aucune transaction). La performance est mesurée contre l'indice recalculé avec ses
poids officiels, la même référence que celle de la TE prévue. Aucune information postérieure à t n'est utilisée pour décider en t.
"""
import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

import config
from . import estimation, optimisation
from .indice import rendement_indice_reconstitue
from .univers import INDICE


# ----------------------------------------------------------------------------- calendrier
def dates_reequilibrage(index, frequence="T", decalage=0):
    """Dates de rééquilibrage parmi les séances de `index`.

    frequence : "T" (trimestriel : dernière séance de mars, juin, septembre et décembre,
                c'est-à-dire les dates des poids officiels), "Q" (première séance du trimestre),
                "M" (mois), "W" (semaine) ou "kW" / "kM" (toutes les k semaines / k mois).
    decalage  : pour "T", nombre de séances APRÈS la fin du trimestre (0 = date officielle) ;
                pour les autres, 0 = première séance de la période, 1 = deuxième, etc.
    """
    index = pd.DatetimeIndex(index)
    if frequence == "T":
        trimestres = index.to_period("Q")
        dates = []
        for q in trimestres.unique():
            pos = np.flatnonzero(trimestres == q)[-1]
            # le dernier trimestre des données n'est retenu que s'il est terminé
            fin = q.end_time.normalize()
            dernier_ouvre = pd.bdate_range(fin - pd.Timedelta(days=7), fin)[-1]
            if pos == len(index) - 1 and index[pos] < dernier_ouvre - pd.offsets.BDay(1):
                continue
            if pos + decalage < len(index):
                dates.append(index[pos + decalage])
        return pd.DatetimeIndex(dates)
    m = re.fullmatch(r"(\d*)([MWQ])", frequence)
    if not m:
        raise ValueError(f"fréquence inconnue : {frequence}")
    pas = int(m.group(1) or 1)
    periodes = index.to_period(m.group(2))
    dates = []
    for i, (_, groupe) in enumerate(pd.Series(index, index=periodes).groupby(level=0)):
        if i % pas == 0 and len(groupe) > decalage:
            dates.append(groupe.iloc[decalage])
    return pd.DatetimeIndex(dates)


def est_jour_de_reequilibrage(date, index, frequence="T", decalage=0):
    return pd.Timestamp(date) in set(dates_reequilibrage(index, frequence, decalage))


# ----------------------------------------------------------------------------- univers à une date
def univers_a_date(donnees, date, fenetre=config.FENETRE_ESTIMATION,
                   historique_min=config.HISTORIQUE_MIN):
    """Titres de l'indice à `date` ayant assez d'historique, et leurs poids officiels (somme = 1).

    Renvoie (titres, w_b, exclus). Les titres de l'indice sans assez de cours sur la fenêtre
    (introduction en bourse récente) sont exclus et leur poids est redistribué aux autres.
    """
    date = pd.Timestamp(date)
    w = donnees.poids_indice_a(date)
    r = donnees.rendements.loc[:date].iloc[-fenetre:]
    nb = r.reindex(columns=w.index).notna().sum()
    garde = nb[nb >= min(historique_min, len(r))].index
    exclus = [t for t in w.index if t not in garde]
    w = w[garde]
    return list(w.index), w / w.sum(), exclus


def parametres_a_date(donnees, date, fenetre=config.FENETRE_ESTIMATION, cov=config.COVARIANCE,
                      rendements=config.RENDEMENTS_ESPERES, shrinkage=config.SHRINKAGE_MU,
                      ic=config.IC_MOMENTUM):
    """Paramètres estimés avec les seules données disponibles à `date`, sur l'univers du jour."""
    titres, w_b, exclus = univers_a_date(donnees, date, fenetre)
    r = donnees.rendements.loc[:date].iloc[-fenetre:][titres + [INDICE]]
    p = estimation.estimer(r, w_b.values, cov, rendements, shrinkage, ic, config.ANNUALISATION)
    return p, exclus


def portefeuille_a_date(donnees, date, methode=config.METHODE, te_max=config.TE_MAX,
                        ecart_max=config.ECART_MAX, w_max=config.POIDS_MAX,
                        investissement=config.INVESTISSEMENT, fenetre=config.FENETRE_ESTIMATION,
                        cov=config.COVARIANCE, rendements=config.RENDEMENTS_ESPERES,
                        shrinkage=config.SHRINKAGE_MU, ic=config.IC_MOMENTUM):
    """Portefeuille cible calculé avec les seules données disponibles à `date`.

    Renvoie (w, w_b, p, ok) : poids du portefeuille et poids officiels, dans l'ordre de p.titres.
    """
    p, _ = parametres_a_date(donnees, date, fenetre, cov, rendements, shrinkage, ic)
    w, ok = optimisation.construire(p, methode, te_max, ecart_max, w_max, investissement)
    return w, p.w_b, p, ok


# ----------------------------------------------------------------------------- backtest
@dataclass
class Resultat:
    r_port: pd.Series                 # rendement journalier du portefeuille (net de frais)
    r_ind: pd.Series                  # rendement journalier du benchmark : l'Euro Stoxx 50 recalculé
                                      # avec ses poids officiels (référence de toutes les mesures)
    r_stoxx: pd.Series                # rendement de la série publiée ^STOXX50E (pour contrôle)
    poids: pd.DataFrame               # poids cibles à chaque rééquilibrage (tous les titres)
    poids_indice: pd.DataFrame        # poids officiels à chaque rééquilibrage
    turnover: pd.Series               # montant échangé / valeur du portefeuille
    frais: pd.Series                  # frais payés / valeur du portefeuille
    ex_ante: pd.DataFrame             # statistiques ex ante à chaque rééquilibrage
    exclus: dict = field(default_factory=dict)    # titres de l'indice écartés faute d'historique
    reglages: dict = field(default_factory=dict)

    def indicateurs(self):
        return indicateurs(self.r_port, self.r_ind, self.turnover, self.frais, self.poids)


def backtester(donnees, methode=config.METHODE, te_max=config.TE_MAX, ecart_max=config.ECART_MAX,
               w_max=config.POIDS_MAX, investissement=config.INVESTISSEMENT,
               frequence=config.FREQUENCE, decalage=config.DECALAGE,
               fenetre=config.FENETRE_ESTIMATION, cov=config.COVARIANCE,
               rendements=config.RENDEMENTS_ESPERES, shrinkage=config.SHRINKAGE_MU,
               ic=config.IC_MOMENTUM, frais_bp=config.FRAIS_BP, debut=None, fin=None):
    reglages = {k: v for k, v in locals().items() if k != "donnees"}
    R = donnees.rendements
    titres = donnees.titres
    if fin is not None:
        R = R.loc[:fin]
    besoin = max(fenetre, 252 if rendements == "momentum" else 0)
    premiere_pub = donnees.dates_publication[0]
    dates_ok = R.index[besoin:]
    dates_ok = dates_ok[dates_ok >= premiere_pub]
    if debut is not None:
        dates_ok = dates_ok[dates_ok >= pd.Timestamp(debut)]
    dates_reeq = dates_reequilibrage(dates_ok, frequence, decalage)
    if len(dates_reeq) == 0:
        raise ValueError("historique trop court pour lancer le backtest")

    # On calcule d'abord les portefeuilles cibles (vecteurs sur tous les titres)
    cibles, ref, stats, exclus = {}, {}, [], {}
    for d in dates_reeq:
        p, ex = parametres_a_date(donnees, d, fenetre, cov, rendements, shrinkage, ic)
        w, ok = optimisation.construire(p, methode, te_max, ecart_max, w_max, investissement)
        cibles[d] = pd.Series(w, index=p.titres).reindex(titres, fill_value=0.0).values
        ref[d] = pd.Series(p.w_b, index=p.titres).reindex(titres, fill_value=0.0).values
        stats.append({"date": d, "ok": ok, **optimisation.statistiques(w, p)})
        if ex:
            exclus[d] = ex

    # Puis on fait vivre le portefeuille jour après jour
    jours = R.index[R.index > dates_reeq[0]]
    rend = R.loc[jours, titres].fillna(0.0).values
    # h = montant investi dans chaque titre, cash = liquidités (négatives en cas de levier)
    valeur = 1.0
    r_port, turnover, frais = [], {}, {}
    w0 = cibles[dates_reeq[0]]
    turnover[dates_reeq[0]] = np.abs(w0).sum()
    frais[dates_reeq[0]] = turnover[dates_reeq[0]] * frais_bp / 1e4
    valeur *= 1 - frais[dates_reeq[0]]
    h, cash = w0 * valeur, valeur * (1 - w0.sum())
    prochaines = set(dates_reeq[1:])
    for k, jour in enumerate(jours):
        avant = valeur
        h = h * (1 + rend[k])
        valeur = h.sum() + cash
        if jour in prochaines:
            w = cibles[jour]
            echange = np.abs(w * valeur - h).sum() / valeur
            cout = echange * frais_bp / 1e4
            turnover[jour], frais[jour] = echange, cout
            valeur *= 1 - cout
            h, cash = w * valeur, valeur * (1 - w.sum())
        r_port.append(valeur / avant - 1)

    # Benchmark : l'indice recalculé avec les poids officiels, la même référence que la TE prévue.
    # (Si un jour n'a pas de poids, ce qui ne devrait pas arriver, on prend ^STOXX50E.)
    r_stoxx = R.loc[jours, INDICE]
    r_ref = rendement_indice_reconstitue(donnees.poids_indice, R).reindex(jours).fillna(r_stoxx)
    return Resultat(
        r_port=pd.Series(r_port, index=jours, name="portefeuille"),
        r_ind=r_ref.rename("indice_poids_officiels"),
        r_stoxx=r_stoxx.rename("stoxx50e"),
        poids=pd.DataFrame(cibles, index=titres).T,
        poids_indice=pd.DataFrame(ref, index=titres).T,
        turnover=pd.Series(turnover, name="turnover"),
        frais=pd.Series(frais, name="frais"),
        ex_ante=pd.DataFrame(stats).set_index("date"),
        exclus=exclus,
        reglages=reglages,
    )


# ----------------------------------------------------------------------------- indicateurs
def drawdown_max(r):
    v = (1 + r).cumprod()
    return float((v / v.cummax() - 1).min())


def indicateurs(r_port, r_ind, turnover=None, frais=None, poids=None, ann=config.ANNUALISATION):
    """Indicateurs de performance réalisés (ex post)."""
    actif = r_port - r_ind
    annees = len(r_port) / ann
    te = actif.std() * np.sqrt(ann)
    res = {
        "Rendement annualisé": (1 + r_port).prod() ** (1 / annees) - 1,
        "Rendement indice": (1 + r_ind).prod() ** (1 / annees) - 1,
        "Volatilité": r_port.std() * np.sqrt(ann),
        "Rendement actif": actif.mean() * ann,
        "Tracking Error réalisée": te,
        "Information ratio": actif.mean() * ann / te if te > 0 else np.nan,
        "Bêta réalisé": np.cov(r_port, r_ind)[0, 1] / r_ind.var(),
        "Drawdown max": drawdown_max(r_port),
    }
    if turnover is not None:
        res["Turnover annuel"] = turnover.iloc[1:].sum() / annees
    if frais is not None:
        res["Frais annuels"] = frais.sum() / annees
    if poids is not None:
        res["Titres détenus (moyenne)"] = (poids > 1e-4).sum(axis=1).mean()
    return res
