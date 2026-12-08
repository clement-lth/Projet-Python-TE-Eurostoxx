"""Plateforme interactive : portefeuille benchmarké sur l'Euro Stoxx 50, avec ses poids officiels.

Deux façons de rester proche de l'indice, comparées à une date et dans le temps :
  A. contrainte de Tracking Error,
  B. contrainte d'écart de poids (± δ autour du poids officiel de chaque titre).
Les calculs viennent du même code que le projet (dossier src/), rééquilibrage trimestriel.

Lancement :  streamlit run app.py
"""
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import config
from src import optimisation
from src.backtest import backtester, dates_reequilibrage, indicateurs, parametres_a_date
from src.donnees import charger_donnees
from src.indice import rendement_indice_reconstitue
from src.univers import INDICE, NOMS, SECTEURS

PALETTE = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
GRIS = "#8a8984"
NOIR = "#0b0b0b"
COULEURS = {"Indice (poids officiels)": GRIS, "Méthode TE": PALETTE[0], "Méthode écart": PALETTE[1]}

st.set_page_config(page_title="Euro Stoxx 50 : gestion sous contrainte", layout="wide")


# =========================================================================== calculs en cache
@st.cache_resource(ttl=6 * 3600, show_spinner="Téléchargement des cours depuis Yahoo Finance…")
def donnees():
    return charger_donnees(config.DATE_DEBUT, dossier=config.DOSSIER_DONNEES, maj=True, verbeux=False,
                           fichier_poids=config.FICHIER_POIDS)


@st.cache_data(show_spinner="Optimisation à la date choisie…")
def calculer(date, te_max, delta, w_max, shrinkage, fenetre):
    D = donnees()
    p, exclus = parametres_a_date(D, date, fenetre=fenetre, shrinkage=shrinkage)
    w_te, ok_te = optimisation.optimiser_te(p, te_max, w_max)
    w_ec, ok_ec = optimisation.optimiser_ecart(p, delta)
    grille_te = tuple(np.round(np.arange(0.005, 0.0801, 0.005), 4))
    grille_ec = tuple(np.round(np.arange(0.0025, 0.0501, 0.0025), 4))
    front_te = pd.DataFrame(optimisation.frontiere_te(p, grille_te, w_max))
    front_ec = pd.DataFrame(optimisation.frontiere_ecart(p, grille_ec))
    front_mv = optimisation.frontiere_markowitz(p, w_max)
    rng = np.random.default_rng(42)
    W = rng.dirichlet(np.full(len(p.mu), 0.3), size=4000)
    alea = (W @ p.mu, np.sqrt(np.einsum("ij,jk,ik->i", W, p.Sigma, W)))
    return dict(p=p, exclus=exclus, w_te=w_te, ok_te=ok_te, w_ec=w_ec, ok_ec=ok_ec,
                front_te=front_te, front_ec=front_ec, front_mv=front_mv, alea=alea)


@st.cache_data(show_spinner="Backtest trimestriel en cours (une optimisation par trimestre)…")
def backtests(debut, te_max, delta, w_max, shrinkage, fenetre, frais_bp):
    D = donnees()
    commun = dict(w_max=w_max, shrinkage=shrinkage, fenetre=fenetre, frais_bp=frais_bp, debut=debut,
                  frequence="T")
    return {"Méthode TE": backtester(D, methode="te", te_max=te_max, **commun),
            "Méthode écart": backtester(D, methode="ecart", ecart_max=delta, **commun)}


def mise_en_forme(fig, x_pct=False, y_pct=False, hauteur=430):
    """Style commun : légende SOUS le graphique, pour qu'elle ne recouvre ni le titre
    ni la barre d'outils Plotly (affichée en haut à droite)."""
    fig.update_layout(
        height=hauteur, template="plotly_white",
        margin=dict(l=10, r=10, t=40, b=10),
        legend=dict(orientation="h", yanchor="top", y=-50 / hauteur, x=0, xanchor="left"),
        hoverlabel=dict(bgcolor="white"),
    )
    if x_pct:
        fig.update_xaxes(tickformat=".0%")
    if y_pct:
        fig.update_yaxes(tickformat=".0%")
    return fig


def afficher(fig, titre=None, x_pct=False, y_pct=False, hauteur=430):
    """Titre écrit par Streamlit au-dessus du graphique (et non dans Plotly), puis le graphique."""
    if titre:
        st.markdown(f"**{titre}**")
    st.plotly_chart(mise_en_forme(fig, x_pct, y_pct, hauteur), width="stretch",
                    config={"displaylogo": False})


# =========================================================================== données
D = donnees()
seances = D.prix.index
seances_ok = seances[config.FENETRE_ESTIMATION:]
seances_ok = seances_ok[seances_ok >= D.dates_publication[0]]
DATES = list(dates_reequilibrage(seances_ok, "T"))[::-1]           # fins de trimestre, la plus récente d'abord

# =========================================================================== barre latérale
with st.sidebar:
    st.header("Paramètres")
    st.subheader("Contraintes")
    te_max = st.slider("Tracking error maximale", 0.5, 8.0, config.TE_MAX * 100, 0.25,
                       format="%.2f %%") / 100
    delta = st.slider("Écart maximal par titre (δ)", 0.25, 5.0, config.ECART_MAX * 100, 0.25,
                      format="± %.2f pt") / 100
    w_max = st.slider("Poids maximum par titre", 11, 30, int(config.POIDS_MAX * 100), 1,
                      format="%d %%") / 100
    st.subheader("Estimation")
    shrinkage = st.slider(
        "Shrinkage vers le CAPM", 0.0, 1.0, config.SHRINKAGE_MU, 0.05,
        help="0 = moyenne historique pure. 1 = rendement implicite du CAPM (bêta × rendement de "
             "l'indice) : aucune vue, l'indice est impossible à battre en espérance.")
    annees = st.select_slider("Fenêtre d'estimation", [1, 1.5, 2, 3], value=2, format_func=lambda x: f"{x} an(s)")
    fenetre = int(annees * 252)
    st.subheader("Période")
    date = st.selectbox("Date d'analyse", DATES, format_func=lambda d: f"{d:%d/%m/%Y}")
    debut_bt = st.selectbox("Début du backtest", DATES[::-1], index=0, format_func=lambda d: f"{d:%d/%m/%Y}")
    frais_bp = st.number_input("Frais (points de base)", 0, 50, config.FRAIS_BP, 1)
    if st.button("Recharger les données"):
        donnees.clear()
        calculer.clear()
        backtests.clear()
        st.rerun()

# =========================================================================== en-tête
st.title("Euro Stoxx 50 : gestion sous contrainte")
st.caption("Univers : les 50 titres de l'indice à chaque date · Référence : poids officiels STOXX "
           "(publiés chaque trimestre, puis dérivés avec les cours) · Rééquilibrage trimestriel · "
           "Données : Yahoo Finance")

if D.source == "simulation":
    st.warning("Yahoo Finance est inaccessible : l'application affiche des **cours simulés** "
               "(les poids de l'indice, eux, sont les vrais). Les performances ne correspondent pas au marché réel.",
               icon="⚠️")
elif D.source == "cache":
    st.info("Yahoo Finance ne répond pas : utilisation de la dernière copie locale des cours.")

R = calculer(date, te_max, delta, w_max, shrinkage, fenetre)
p = R["p"]
titres = p.titres
noms = [NOMS[t] for t in titres]
if R["exclus"]:
    st.caption("Titres de l'indice écartés à cette date faute d'historique (poids redistribué) : "
               + ", ".join(NOMS[t] for t in R["exclus"]))

stats = {"Méthode TE": optimisation.statistiques(R["w_te"], p),
         "Méthode écart": optimisation.statistiques(R["w_ec"], p)}
st.markdown(f"#### Portefeuilles au {date:%d/%m/%Y}")
for nom, s in stats.items():
    k = st.columns(6)
    regle = f"TE ≤ {te_max:.2%}" if nom == "Méthode TE" else f"écart ≤ ±{delta:.2%}"
    k[0].markdown(f"**{nom}**  \n{regle}")
    k[1].metric("Rendement actif espéré", f"{s['rdt_actif']:+.2%}")
    k[2].metric("Tracking Error ex ante", f"{s['te']:.2%}")
    k[3].metric("Information ratio", f"{s['ir']:.2f}")
    k[4].metric("Bêta", f"{s['beta']:.2f}")
    k[5].metric("Titres détenus", f"{s['n_titres']}")
if not R["ok_te"]:
    st.error("Méthode TE : l'optimiseur n'a pas trouvé de solution, le portefeuille affiché est l'indice.")

onglets = st.tabs(["Portefeuilles", "Frontières", "Markowitz", "Backtest", "Indice", "Méthode"])

# --------------------------------------------------------------------------- 1. portefeuilles
with onglets[0]:
    poids = pd.DataFrame({
        "Ticker": titres, "Nom": noms, "Secteur": [SECTEURS[t] for t in titres],
        "Indice (poids officiels)": p.w_b, "Méthode TE": R["w_te"], "Méthode écart": R["w_ec"],
    })
    poids["Écart TE"] = poids["Méthode TE"] - poids["Indice (poids officiels)"]
    poids["Écart méthode écart"] = poids["Méthode écart"] - poids["Indice (poids officiels)"]
    cols = list(COULEURS)

    g, d = st.columns([3, 2])
    with g:
        top = poids.assign(m=poids[cols].max(axis=1)).sort_values("m").tail(30)
        fig = go.Figure()
        for c in cols:
            fig.add_bar(y=top["Nom"], x=top[c], name=c, orientation="h", marker_color=COULEURS[c],
                        hovertemplate="%{y} : %{x:.2%}<extra>" + c + "</extra>")
        fig.update_layout(barmode="group", bargap=0.2)
        afficher(fig, "Poids par titre", x_pct=True,
                 hauteur=max(500, 26 * len(top)))
    with d:
        sect = poids.groupby("Secteur")[cols].sum()
        ecarts = sect[cols[1:]].sub(sect[cols[0]], axis=0).sort_values("Méthode TE")
        fig = go.Figure()
        for c in cols[1:]:
            fig.add_bar(y=ecarts.index, x=ecarts[c], name=c, orientation="h", marker_color=COULEURS[c],
                        hovertemplate="%{y} : %{x:+.2%}<extra>" + c + "</extra>")
        fig.update_layout(barmode="group")
        afficher(fig, "Écart à l'indice par secteur", x_pct=True, hauteur=500)

    st.dataframe(
        poids.sort_values("Indice (poids officiels)", ascending=False).style.format(
            {c: "{:.2%}" for c in cols} | {"Écart TE": "{:+.2%}", "Écart méthode écart": "{:+.2%}"}),
        width="stretch", hide_index=True)
    st.download_button("Télécharger les poids (CSV)", poids.to_csv(index=False).encode("utf-8"),
                       f"poids_{date:%Y-%m-%d}.csv", "text/csv")

# --------------------------------------------------------------------------- 2. frontières
with onglets[1]:
    st.markdown("Chaque point est le meilleur portefeuille possible pour un niveau de contrainte. Pour les "
                "comparer, on calcule la **TE ex ante** de chacun, même pour la méthode d'écart. "
                "L'**information ratio** (rendement actif ÷ TE) mesure ce que rapporte chaque point de TE.")
    ft, fe = R["front_te"], R["front_ec"]
    g, d = st.columns(2)
    with g:
        fig = go.Figure()
        fig.add_scatter(x=ft["te"], y=ft["rdt_actif"], mode="lines+markers", name="Méthode TE",
                        line=dict(color=PALETTE[0], width=2), customdata=ft["contrainte"],
                        hovertemplate="TE max %{customdata:.1%}<br>TE %{x:.2%}<br>Rdt actif %{y:+.2%}<extra></extra>")
        fig.add_scatter(x=fe["te"], y=fe["rdt_actif"], mode="lines+markers", name="Méthode écart",
                        line=dict(color=PALETTE[1], width=2), marker=dict(symbol="square"), customdata=fe["contrainte"],
                        hovertemplate="δ ±%{customdata:.2%}<br>TE %{x:.2%}<br>Rdt actif %{y:+.2%}<extra></extra>")
        for nom, s, sym in [("Votre choix TE", stats["Méthode TE"], "circle"),
                            ("Votre choix écart", stats["Méthode écart"], "square")]:
            fig.add_scatter(x=[s["te"]], y=[s["rdt_actif"]], mode="markers", name=nom,
                            marker=dict(size=15, symbol=sym, color=PALETTE[3], line=dict(color="white", width=2)))
        fig.update_xaxes(title="Tracking Error ex ante")
        fig.update_yaxes(title="Rendement actif espéré")
        afficher(fig, "Rendement actif et tracking error", True, True)
    with d:
        fig = go.Figure()
        fig.add_scatter(x=fe["contrainte"], y=fe["te"], mode="lines+markers", name="TE impliquée par δ",
                        line=dict(color=PALETTE[1], width=2),
                        hovertemplate="δ ±%{x:.2%}<br>TE %{y:.2%}<extra></extra>")
        fig.update_xaxes(title="Écart maximal δ")
        fig.update_yaxes(title="Tracking Error ex ante")
        afficher(fig, "Tracking error selon δ", True, True)

# --------------------------------------------------------------------------- 3. Roll
with onglets[2]:
    st.markdown("Roll (1992) : maximiser le rendement actif sous contrainte de TE ne donne **pas** un "
                "portefeuille efficient au sens de Markowitz. À rendement égal, il porte plus de "
                "volatilité totale : le gérant gagne en performance relative au prix du risque absolu.")
    alea_r, alea_v = R["alea"]
    fm = R["front_mv"]
    ft = R["front_te"]
    fig = go.Figure()
    fig.add_scatter(x=alea_v, y=alea_r, mode="markers", name="Portefeuilles aléatoires",
                    marker=dict(size=3, color=GRIS, opacity=0.3), hoverinfo="skip")
    if len(fm):
        fig.add_scatter(x=fm[:, 0], y=fm[:, 1], mode="lines", name="Frontière efficiente",
                        line=dict(color=NOIR, width=2), hovertemplate="Vol %{x:.2%}<br>Rdt %{y:.2%}<extra></extra>")
    fig.add_scatter(x=ft["vol"], y=ft["rdt_espere"], mode="lines+markers", name="Optimum sous TE",
                    line=dict(color=PALETTE[0], width=2), customdata=ft["contrainte"],
                    hovertemplate="TE %{customdata:.1%}<br>Vol %{x:.2%}<br>Rdt %{y:.2%}<extra></extra>")
    fig.add_scatter(x=fe["vol"], y=fe["rdt_espere"], mode="lines+markers", name="Optimum sous écart",
                    line=dict(color=PALETTE[1], width=2), marker=dict(symbol="square"))
    vol_b = float(np.sqrt(p.w_b @ p.Sigma @ p.w_b))
    fig.add_scatter(x=[vol_b], y=[float(p.w_b @ p.mu)], mode="markers", name="Euro Stoxx 50 (poids officiels)",
                    marker=dict(symbol="star", size=18, color=PALETTE[3], line=dict(color="white", width=1)))
    fig.update_xaxes(title="Volatilité")
    fig.update_yaxes(title="Rendement espéré")
    afficher(fig, "Rendement et volatilité", True, True, hauteur=550)

# --------------------------------------------------------------------------- 4. backtest
with onglets[3]:
    st.markdown(f"Du **{debut_bt:%d/%m/%Y}** à aujourd'hui, à chaque fin de trimestre : nouvel univers (la "
                f"composition officielle), nouvelle estimation sur {annees} an(s) de données passées, nouveau "
                f"portefeuille, ordres à la clôture avec {frais_bp} bp de frais. Entre deux trimestres, les poids "
                "dérivent avec les cours. Performance et TE réalisée mesurées contre l'Euro Stoxx 50 recalculé "
                "avec ses poids officiels (la même référence que la TE prévue).")
    res = backtests(debut_bt, te_max, delta, w_max, shrinkage, fenetre, frais_bp)
    r0 = res["Méthode TE"]
    if len(r0.r_port) < 40:
        st.info("Période trop courte : choisissez un début de backtest plus ancien.")
    else:
        g, d = st.columns(2)
        with g:
            fig = go.Figure()
            fig.add_scatter(x=r0.r_ind.index, y=(1 + r0.r_ind).cumprod() * 100, name="Euro Stoxx 50 (poids officiels)",
                            line=dict(color=NOIR, width=2.5))
            for nom, r in res.items():
                fig.add_scatter(x=r.r_port.index, y=(1 + r.r_port).cumprod() * 100, name=nom,
                                line=dict(color=COULEURS[nom], width=2))
            fig.update_traces(hovertemplate="%{x|%d/%m/%Y} : %{y:.1f}")
            afficher(fig, "Performance, base 100")
        with d:
            fig = go.Figure()
            for nom, r in res.items():
                surperf = (1 + r.r_port).cumprod() / (1 + r.r_ind).cumprod() - 1
                fig.add_scatter(x=surperf.index, y=surperf, name=nom, line=dict(color=COULEURS[nom], width=2),
                                hovertemplate="%{x|%d/%m/%Y} : %{y:+.2%}")
            fig.add_hline(y=0, line_color=GRIS)
            afficher(fig, "Surperformance cumulée", y_pct=True)

        g, d = st.columns(2)
        with g:
            fig = go.Figure()
            for nom, r in res.items():
                actif = r.r_port - r.r_ind
                fig.add_scatter(x=actif.index, y=actif.rolling(63).std() * np.sqrt(config.ANNUALISATION),
                                name=f"{nom} : réalisée", line=dict(color=COULEURS[nom], width=2),
                                hovertemplate="%{x|%d/%m/%Y} : %{y:.2%}")
                fig.add_scatter(x=r.ex_ante.index, y=r.ex_ante["te"], name=f"{nom} : prévue",
                                line=dict(color=COULEURS[nom], width=1.2, dash="dash", shape="hv"),
                                hovertemplate="%{x|%d/%m/%Y} : %{y:.2%}")
            afficher(fig, "Tracking error prévue et réalisée", y_pct=True)
        with d:
            fig = go.Figure()
            for nom, r in res.items():
                fig.add_bar(x=r.turnover.index[1:], y=r.turnover.iloc[1:], name=nom, marker_color=COULEURS[nom],
                            hovertemplate="%{x|%d/%m/%Y} : %{y:.1%}")
            fig.update_layout(barmode="group")
            afficher(fig, "Rotation à chaque rééquilibrage", y_pct=True)

        tableau = pd.DataFrame({nom: r.indicateurs() for nom, r in res.items()})
        tableau["Euro Stoxx 50 (poids officiels)"] = indicateurs(r0.r_ind, r0.r_ind)
        ratios = ["Information ratio", "Bêta réalisé", "Titres détenus (moyenne)"]
        st.dataframe(tableau.style.format("{:.2%}", subset=pd.IndexSlice[[i for i in tableau.index if i not in ratios], :])
                     .format("{:.2f}", subset=pd.IndexSlice[ratios, :]), width="stretch")
        if r0.exclus:
            st.caption("Titres de l'indice écartés faute d'historique : " +
                       "; ".join(f"{d:%d/%m/%Y} : {', '.join(NOMS[t] for t in ts)}" for d, ts in r0.exclus.items()))

# --------------------------------------------------------------------------- 5. indice officiel
with onglets[4]:
    P = D.poids_officiels
    W = D.poids_indice
    g, d = st.columns([3, 2])
    with g:
        wb = pd.Series(p.w_b, index=titres).sort_values()
        fig = go.Figure(go.Bar(y=[NOMS[t] for t in wb.index], x=wb.values, orientation="h",
                               marker_color=PALETTE[0], hovertemplate="%{y} : %{x:.2%}<extra></extra>"))
        fig.add_vline(x=0.10, line_dash="dash", line_color=GRIS, annotation_text="plafond 10 %")
        afficher(fig, f"Poids officiels au {date:%d/%m/%Y}", x_pct=True,
                 hauteur=max(500, 17 * len(wb)))
    with d:
        sect = P.T.groupby(pd.Series(SECTEURS)).sum().T
        fig = go.Figure()
        for s, col in zip(sect.columns, PALETTE + ["#52514e", "#104281", "#b0aea7"]):
            fig.add_scatter(x=sect.index, y=sect[s], name=s, stackgroup="un", line=dict(width=0.5, color=col),
                            hovertemplate="%{x|%d/%m/%Y} : %{y:.1%}<extra>" + s + "</extra>")
        afficher(fig, "Poids par secteur", y_pct=True, hauteur=500)

    choix = st.multiselect("Évolution des poids (trait : chaque jour, points : publications officielles)",
                           options=sorted(P.columns, key=lambda t: NOMS[t]),
                           default=list(P.iloc[-1].sort_values().index[-4:][::-1]), format_func=lambda t: NOMS[t])
    if choix:
        fig = go.Figure()
        for t, col in zip(choix, PALETTE * 3):
            fig.add_scatter(x=W.index, y=W[t], name=NOMS[t], line=dict(color=col, width=1.5),
                            hovertemplate="%{x|%d/%m/%Y} : %{y:.2%}")
            fig.add_scatter(x=P.index, y=P[t], mode="markers", marker=dict(color=col, size=6), showlegend=False,
                            hovertemplate="Publication %{x|%d/%m/%Y} : %{y:.2%}")
        afficher(fig, y_pct=True)

    r_all = D.rendements
    r_ref = rendement_indice_reconstitue(W, r_all).dropna()
    ecart = r_ref - r_all.loc[r_ref.index, INDICE]
    st.markdown(f"**Contrôle** : l'indice recalculé avec les poids officiels suit `^STOXX50E` avec une "
                f"Tracking Error de **{ecart.std() * np.sqrt(252):.2%}** par an.")
    fig = go.Figure()
    fig.add_scatter(x=r_ref.index, y=(1 + r_all.loc[r_ref.index, INDICE]).cumprod() * 100, name="^STOXX50E",
                    line=dict(color=NOIR, width=2.5))
    fig.add_scatter(x=r_ref.index, y=(1 + r_ref).cumprod() * 100, name="Recalculé avec les poids officiels",
                    line=dict(color=PALETTE[0], width=1.5))
    afficher(fig, "Indice publié et indice recalculé, base 100")

    present = P > 0
    lignes = []
    for avant, apres in zip(P.index[:-1], P.index[1:]):
        entrees = [NOMS[t] for t in P.columns if present.loc[apres, t] and not present.loc[avant, t]]
        sorties = [NOMS[t] for t in P.columns if present.loc[avant, t] and not present.loc[apres, t]]
        if entrees or sorties:
            lignes.append({"Publication": f"{apres:%d/%m/%Y}", "Entrées": ", ".join(entrees),
                           "Sorties": ", ".join(sorties)})
    st.markdown("**Entrées et sorties**")
    st.dataframe(pd.DataFrame(lignes), width="stretch", hide_index=True)

# --------------------------------------------------------------------------- 6. méthode
with onglets[5]:
    st.markdown(r"""
**Référence.** Les poids officiels $w_b$ de l'Euro Stoxx 50 sont publiés par STOXX à chaque fin de trimestre.
Entre deux publications, la composition ne change pas et chaque poids dérive avec le cours du titre :
$w_{i,t} \propto w_{i,t_0}\,P_{i,t}/P_{i,t_0}$. À chaque date, l'univers est la composition de l'indice.

**Méthode A, Tracking Error.** Battre l'indice avec un risque relatif borné :

$$\max_{w}\; w^\top\mu \quad \text{s.c.}\quad TE(w)=\sqrt{(w-w_b)^\top\Sigma\,(w-w_b)}\le TE^{*},\quad \textstyle\sum_i w_i = 1,\quad 0\le w_i\le w_{\max}$$

Résolution : SLSQP (`scipy`) avec gradients analytiques, en partant de l'indice lui-même (TE nulle).

**Méthode B, écart de poids.** Chaque titre reste à $\pm\delta$ de son poids officiel :

$$\max_{w}\; w^\top\mu \quad \text{s.c.}\quad |w_i-w_{b,i}|\le\delta,\quad \textstyle\sum_i w_i = 1,\quad w_i\ge 0$$

C'est un programme linéaire, résolu exactement (HiGHS).

**Rendements espérés** : moyenne historique rétrécie vers le CAPM, $\mu_i = (1-s)\,\bar r_i + s\,\beta_i\,\mu_b$.

**Backtest** : rééquilibrage à chaque fin de trimestre (dates des poids officiels), estimation sur les
données passées uniquement, frais sur le montant échangé, dérive des poids entre deux dates.

**Performance réalisée** : mesurée contre l'indice recalculé avec les poids officiels, la même
référence que la TE prévue (la série publiée `^STOXX50E` sert seulement de contrôle).

**Données** : cours de clôture Yahoo Finance non ajustés des dividendes (l'indice `^STOXX50E` est un
indice prix), convertis en euros pour les titres qui ne sont plus cotés en euros sur Yahoo (CRH, Flutter, Unibail,
Unilever, et Linde avant octobre 2018) : on garde ces titres, qui pesaient jusqu'à 10 % de l'indice,
plutôt que de déformer la référence en les retirant.
""")
