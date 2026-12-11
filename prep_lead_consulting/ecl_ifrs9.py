# Auteur : Sameve Eunice Milka SOKOU, décembre 2026
"""Cas test IFRS 9 : calcul des pertes de crédit attendues (ECL) sur un portefeuille fictif.

Étapes :
  1. génération d'un portefeuille fictif (avec anomalies volontaires) et d'un historique de notations ;
  2. contrôles de qualité puis nettoyage ;
  3. classement en Stage 1, 2, 3 ;
  4. PD : matrice de transition (chaîne de Markov) puis PD à 12 mois et à maturité ;
  5. ajustement prospectif (forward-looking) par scénarios macroéconomiques pondérés ;
  6. LGD et EAD (échéancier amorti) ;
  7. ECL, synthèse par stage et par segment, export Excel.

Lancement : python ecl_ifrs9.py
"""
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

from controles_qualite import nettoyer, rapport_qualite

RNG = np.random.default_rng(2027)
DATE_ARRETE = pd.Timestamp("2026-12-31")
SORTIES = Path(__file__).parent / "sorties"
NOTES = [1, 2, 3, 4, 5, 6, 7]          # 1 = meilleure note, 7 = la plus risquée
DEFAUT = 8                              # état absorbant

# --------------------------------------------------------------------------- #
# Hypothèses (à reprendre dans la note méthodologique)
# --------------------------------------------------------------------------- #
HYP = {
    "seuil_stage2_jours": 30,           # présomption réfutable IFRS 9 (B5.5.19)
    "seuil_stage3_jours": 90,           # présomption de défaut IFRS 9 (B5.5.37)
    "degradation_stage2_crans": 2,      # dégradation significative depuis l'octroi
    "rho_vasicek": 0.12,                # sensibilité des PD au facteur systémique
    "decote_garantie": {"Hypothèque": 0.40, "Nantissement": 0.30, "Aucune": 1.00},
    "lgd_non_garantie": {"Particuliers": 0.65, "PME": 0.55, "Grandes entreprises": 0.45},
    "lgd_plancher": 0.10,
    "scenarios": {                      # z > 0 = conjoncture favorable
        "Favorable": {"poids": 0.20, "z": 0.8},
        "Central": {"poids": 0.55, "z": 0.0},
        "Adverse": {"poids": 0.25, "z": -1.5},
    },
}

# Matrice « vraie » utilisée seulement pour simuler l'historique de notations
P_VRAIE = np.array([
    # 1     2     3     4     5     6     7     D
    [.900, .070, .020, .005, .003, .001, .000, .001],
    [.030, .880, .060, .020, .005, .002, .001, .002],
    [.005, .040, .860, .060, .020, .007, .003, .005],
    [.002, .010, .050, .830, .070, .020, .008, .010],
    [.001, .004, .015, .060, .800, .070, .025, .025],
    [.000, .002, .008, .020, .080, .760, .080, .050],
    [.000, .001, .004, .010, .030, .080, .720, .155],
    [0, 0, 0, 0, 0, 0, 0, 1.0],
])


# --------------------------------------------------------------------------- #
# 1. Données fictives
# --------------------------------------------------------------------------- #
def simuler_historique(n_emprunteurs=20000, n_annees=6) -> pd.DataFrame:
    """Panel annuel de notations (id, année, note), défaut absorbant."""
    etats = RNG.choice(NOTES, size=n_emprunteurs, p=[.08, .15, .25, .25, .15, .08, .04])
    lignes = []
    for an in range(n_annees):
        lignes.append(pd.DataFrame({"id": np.arange(n_emprunteurs), "annee": 2020 + an, "note": etats}))
        cumul = P_VRAIE[etats - 1].cumsum(axis=1)
        etats = 1 + (RNG.random((n_emprunteurs, 1)) > cumul).sum(axis=1)
    return pd.concat(lignes, ignore_index=True)


def simuler_portefeuille(n=2000) -> pd.DataFrame:
    seg = RNG.choice(["Particuliers", "PME", "Grandes entreprises"], size=n, p=[.55, .35, .10])
    montant = np.where(seg == "Particuliers", RNG.lognormal(15.5, 0.6, n),      # FCFA
              np.where(seg == "PME", RNG.lognormal(17.5, 0.7, n), RNG.lognormal(20, 0.6, n)))
    duree = np.where(seg == "Particuliers", RNG.integers(2, 8, n), RNG.integers(3, 11, n))
    age_jours = (RNG.uniform(0.02, 0.9, n) * duree * 365).astype(int)   # prêts non échus
    octroi = DATE_ARRETE - pd.to_timedelta(age_jours, unit="D")
    echeance = octroi + pd.to_timedelta(duree * 365, unit="D")
    taux = np.clip(RNG.normal(0.095, 0.02, n), 0.04, 0.18)
    note_octroi = RNG.choice(NOTES, size=n, p=[.08, .15, .25, .25, .15, .08, .04])
    choc = RNG.choice([-1, 0, 0, 0, 1, 1, 2, 3], size=n)
    note_actuelle = np.clip(note_octroi + choc, 1, 7)

    # Encours restant d'un prêt amortissable à annuités constantes
    ecoule = np.clip((DATE_ARRETE - octroi).days / 365, 0, duree)
    encours = montant * (1 - (1 + taux) ** -(duree - ecoule)) / (1 - (1 + taux) ** -duree)

    jours = np.where(RNG.random(n) < 0.80, 0, RNG.choice([15, 45, 75, 120, 200, 400], size=n))
    jours = np.where(note_actuelle >= 6, np.maximum(jours, RNG.choice([0, 35, 95], size=n)), jours)
    date_defaut = pd.Series(pd.NaT, index=range(n), dtype="datetime64[ns]")
    en_defaut = jours > 90
    date_defaut[en_defaut] = DATE_ARRETE - pd.to_timedelta(jours[en_defaut] - 90, unit="D")

    garantie = np.where(seg == "Particuliers", RNG.choice(["Hypothèque", "Aucune"], n, p=[.3, .7]),
                        RNG.choice(["Hypothèque", "Nantissement", "Aucune"], n, p=[.35, .35, .30]))
    valeur_garantie = np.where(garantie == "Aucune", 0, encours * RNG.uniform(0.5, 1.5, n))

    df = pd.DataFrame({
        "id_pret": [f"PR{i:05d}" for i in range(n)], "segment": seg,
        "montant_initial": montant.round(0), "encours": encours.round(0), "taux": taux.round(4),
        "date_octroi": octroi, "date_echeance": echeance, "note_octroi": note_octroi,
        "note_actuelle": note_actuelle, "jours_impayes": jours.astype(float),
        "restructure": RNG.random(n) < 0.03, "date_defaut": date_defaut,
        "type_garantie": garantie, "valeur_garantie": valeur_garantie.round(0),
    })

    # Anomalies volontaires, pour exercer la checklist
    df = pd.concat([df, df.sample(12, random_state=1)], ignore_index=True)          # doublons
    idx = RNG.choice(len(df), 40, replace=False)
    df.loc[idx[:10], "encours"] = np.nan
    df.loc[idx[10:15], "encours"] = -df.loc[idx[10:15], "montant_initial"]
    df.loc[idx[15:20], "date_defaut"] = df.loc[idx[15:20], "date_octroi"] - pd.Timedelta(days=200)
    df.loc[idx[20:30], "taux"] = np.nan
    df.loc[idx[30:35], "date_echeance"] = df.loc[idx[30:35], "date_octroi"] - pd.Timedelta(days=10)
    df.loc[idx[35:40], "jours_impayes"] = np.nan
    return df


# --------------------------------------------------------------------------- #
# 2. Matrice de transition et PD
# --------------------------------------------------------------------------- #
def matrice_transition(hist: pd.DataFrame) -> pd.DataFrame:
    """Méthode des cohortes : fréquence des passages d'une note à l'autre sur un an."""
    h = hist.sort_values(["id", "annee"]).copy()
    h["note_suivante"] = h.groupby("id")["note"].shift(-1)
    h = h.dropna(subset=["note_suivante"])
    h = h[h["note"] != DEFAUT]                       # le défaut ne repart pas
    comptes = pd.crosstab(h["note"], h["note_suivante"].astype(int)).reindex(
        index=NOTES, columns=NOTES + [DEFAUT], fill_value=0)
    m = comptes.div(comptes.sum(axis=1), axis=0)
    m.loc[DEFAUT] = 0.0
    m.loc[DEFAUT, DEFAUT] = 1.0
    m.columns = [f"vers_{c}" if c != DEFAUT else "vers_D" for c in m.columns]
    m.index = [f"de_{i}" if i != DEFAUT else "de_D" for i in m.index]
    return m


def pd_cumulees(m: pd.DataFrame, horizon: int) -> pd.DataFrame:
    """PD cumulée à t ans = colonne défaut de M^t (hypothèse de Markov homogène)."""
    M = m.values
    res, Mt = {}, np.eye(len(M))
    for t in range(1, horizon + 1):
        Mt = Mt @ M
        res[t] = Mt[:-1, -1]
    return pd.DataFrame(res, index=NOTES)


def ajuster_pd(pd_ttc, z, rho):
    """Passage d'une PD moyenne de cycle à une PD conditionnelle au scénario (Vasicek)."""
    pd_ttc = np.clip(pd_ttc, 1e-6, 1 - 1e-6)
    return norm.cdf((norm.ppf(pd_ttc) - np.sqrt(rho) * z) / np.sqrt(1 - rho))


# --------------------------------------------------------------------------- #
# 3. Staging, LGD, EAD, ECL
# --------------------------------------------------------------------------- #
def affecter_stage(df: pd.DataFrame) -> pd.Series:
    s3 = (df["jours_impayes"] > HYP["seuil_stage3_jours"]) | df["date_defaut"].notna()
    s2 = ((df["jours_impayes"] > HYP["seuil_stage2_jours"])
          | (df["note_actuelle"] - df["note_octroi"] >= HYP["degradation_stage2_crans"])
          | (df["note_actuelle"] >= 7) | df["restructure"])
    return pd.Series(np.select([s3, s2], [3, 2], 1), index=df.index)


def calculer_lgd(df: pd.DataFrame) -> pd.Series:
    recup = df["valeur_garantie"] * (1 - df["type_garantie"].map(HYP["decote_garantie"]))
    part_non_couverte = np.clip((df["encours"] - recup) / df["encours"], 0, 1)
    lgd = part_non_couverte * df["segment"].map(HYP["lgd_non_garantie"])
    return np.maximum(lgd, HYP["lgd_plancher"])


def ead_annuelle(encours, taux, annees_restantes, t):
    """Encours en début d'année t (t = 1, 2, ...) d'un prêt à annuités constantes."""
    n = np.maximum(annees_restantes, 1e-9)
    deja = t - 1
    ead = encours * (1 - (1 + taux) ** -(n - deja)) / (1 - (1 + taux) ** -n)
    return np.where(deja < n, ead, 0.0)


def ecl_scenario(df, pd_cum_note, horizon):
    """ECL d'un scénario donné : somme actualisée de PD marginale x LGD x EAD."""
    annees = np.ceil(df["annees_restantes"]).astype(int).clip(1, horizon).values
    note = df["note_actuelle"].values
    cum = pd_cum_note.loc[note].values                      # (n, horizon)
    marg = np.diff(np.hstack([np.zeros((len(df), 1)), cum]), axis=1)
    ecl = np.zeros(len(df))
    for t in range(1, horizon + 1):
        actif = (annees >= t) & ((df["stage"].values == 2) | (t == 1))   # Stage 1 : 12 mois seulement
        ead_t = ead_annuelle(df["encours"].values, df["taux"].values, df["annees_restantes"].values, t)
        actu = (1 + df["taux"].values) ** -t                # actualisation au TIE
        ecl += np.where(actif, marg[:, t - 1] * df["lgd"].values * ead_t * actu, 0)
    ecl = np.where(df["stage"].values == 3, df["lgd"].values * df["encours"].values, ecl)
    return ecl


def main():
    SORTIES.mkdir(exist_ok=True)

    brut = simuler_portefeuille()
    qualite = rapport_qualite(brut)
    pf = nettoyer(brut, DATE_ARRETE)
    print(f"Portefeuille : {len(brut)} lignes brutes, {len(pf)} après nettoyage\n")
    print(qualite[["controle", "nb_lignes"]].to_string(index=False), "\n")

    hist = simuler_historique()
    m = matrice_transition(hist)
    horizon = 10
    pd_ttc = pd_cumulees(m, horizon)
    print("PD à 12 mois estimées (moyenne de cycle) :")
    print((pd_ttc[1] * 100).round(2).rename("PD 12m %").to_string(), "\n")

    pf["annees_restantes"] = ((pf["date_echeance"] - DATE_ARRETE).dt.days / 365).clip(lower=0.25)
    pf["stage"] = affecter_stage(pf)
    pf["lgd"] = calculer_lgd(pf)

    # PD marginales TTC -> conditionnelles par scénario, puis recumul
    marg_ttc = pd_ttc.diff(axis=1)
    marg_ttc[1] = pd_ttc[1]
    survie = 1 - pd_ttc.shift(1, axis=1).fillna(0)
    pd_cond_ttc = marg_ttc / survie                         # PD de l'année t sachant la survie jusqu'à t-1
    resultats = {}
    for nom, sc in HYP["scenarios"].items():
        pd_cond = ajuster_pd(pd_cond_ttc.values, sc["z"], HYP["rho_vasicek"])
        cum = 1 - np.cumprod(1 - pd_cond, axis=1)
        resultats[nom] = ecl_scenario(pf, pd.DataFrame(cum, index=NOTES, columns=pd_ttc.columns), horizon)
        pf[f"ecl_{nom}"] = resultats[nom]
    pf["ecl"] = sum(sc["poids"] * pf[f"ecl_{nom}"] for nom, sc in HYP["scenarios"].items())

    synthese = pf.groupby(["segment", "stage"]).agg(
        nb=("id_pret", "count"), encours=("encours", "sum"), ecl=("ecl", "sum")).reset_index()
    synthese["taux_couverture_%"] = (100 * synthese["ecl"] / synthese["encours"]).round(2)
    par_stage = pf.groupby("stage").agg(nb=("id_pret", "count"), encours=("encours", "sum"),
                                        ecl=("ecl", "sum"))
    par_stage["taux_couverture_%"] = (100 * par_stage["ecl"] / par_stage["encours"]).round(2)
    scen = pd.DataFrame({"scenario": list(HYP["scenarios"]),
                         "poids": [s["poids"] for s in HYP["scenarios"].values()],
                         "ecl_totale": [resultats[k].sum() for k in HYP["scenarios"]]})

    fmt = lambda x: f"{x/1e6:,.1f} M"
    print("Synthèse par stage :")
    print(par_stage.to_string(formatters={"encours": fmt, "ecl": fmt}), "\n")
    print("Sensibilité aux scénarios :")
    print(scen.to_string(index=False, formatters={"ecl_totale": fmt}))
    print(f"\nECL pondérée : {fmt(pf['ecl'].sum())} FCFA, "
          f"soit {100 * pf['ecl'].sum() / pf['encours'].sum():.2f} % de l'encours")

    # Contrôles de cohérence du résultat
    assert (pf["ecl"] >= 0).all(), "ECL négative"
    assert (pf["ecl"] <= pf["encours"] + 1).all(), "ECL supérieure à l'encours"
    assert np.allclose(m.sum(axis=1), 1), "Lignes de la matrice de transition ≠ 1"
    c = par_stage["taux_couverture_%"]
    assert c.loc[1] < c.loc[2] < c.loc[3], "Couverture non croissante avec le stage"

    hyp = pd.DataFrame([(k, str(v)) for k, v in HYP.items()], columns=["hypothese", "valeur"])
    with pd.ExcelWriter(SORTIES / "Cas_IFRS9_ECL_portefeuille_fictif.xlsx") as xl:
        par_stage.reset_index().to_excel(xl, sheet_name="Synthese_stage", index=False)
        synthese.to_excel(xl, sheet_name="Synthese_segment", index=False)
        scen.to_excel(xl, sheet_name="Scenarios", index=False)
        (m.round(4)).to_excel(xl, sheet_name="Matrice_transition")
        (pd_ttc.round(4)).to_excel(xl, sheet_name="PD_cumulees_TTC")
        qualite.to_excel(xl, sheet_name="Controles_qualite", index=False)
        hyp.to_excel(xl, sheet_name="Hypotheses", index=False)
        pf.to_excel(xl, sheet_name="Portefeuille", index=False)
    print(f"\nExport : {SORTIES / 'Cas_IFRS9_ECL_portefeuille_fictif.xlsx'}")


if __name__ == "__main__":
    main()
