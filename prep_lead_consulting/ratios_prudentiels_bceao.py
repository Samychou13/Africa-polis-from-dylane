# Auteur : Sameve Eunice Milka SOKOU, décembre 2026
"""Ratios prudentiels d'une banque fictive de l'UMOA (dispositif Bâle II/III de la BCEAO).

Les seuils sont regroupés dans SEUILS : ils reprennent les niveaux cibles de fin de
période transitoire tels que je les ai notés, à confronter au texte officiel
(Dispositif prudentiel applicable aux établissements de crédit et aux compagnies
financières de l'UMOA, et instructions d'application) avant tout usage en mission.

Montants en millions de FCFA. Lancement : python ratios_prudentiels_bceao.py
"""
import pandas as pd

SEUILS = {  # à vérifier dans le texte BCEAO en vigueur
    "CET1": 0.075,              # 5 % + coussin de conservation 2,5 %
    "Tier 1": 0.085,            # 6 % + 2,5 %
    "Solvabilité globale": 0.115,  # 9 % + 2,5 %
    "Levier": 0.03,
    "LCR": 1.00,
    "NSFR": 1.00,
    "Division des risques": 0.25,  # grand risque max / fonds propres effectifs
}

# --------------------------------------------------------------------------- #
# Fonds propres
# --------------------------------------------------------------------------- #
FP = {
    "capital": 25_000, "primes": 2_000, "reserves": 14_000, "report_a_nouveau": 1_500,
    "resultat_net_non_distribue": 3_200,
    "immobilisations_incorporelles": -1_800, "impots_differes_actifs": -400,
    "participations_significatives_deduites": -600,
    "at1_instruments": 3_000,
    "t2_emprunts_subordonnes": 7_000, "t2_provisions_generales": 900,
}

# --------------------------------------------------------------------------- #
# Expositions (approche standard) : montant, pondération
# --------------------------------------------------------------------------- #
EXPOSITIONS = pd.DataFrame([
    ("Encaisse et BCEAO", 38_000, 0.00),
    ("Titres d'États UMOA en FCFA", 120_000, 0.00),
    ("Banques notées A", 22_000, 0.50),
    ("Grandes entreprises non notées", 160_000, 1.00),
    ("PME et clientèle de détail", 95_000, 0.75),
    ("Prêts immobiliers résidentiels garantis", 40_000, 0.35),
    ("Créances en souffrance nettes", 9_000, 1.50),
    ("Immobilisations corporelles", 14_000, 1.00),
    ("Autres actifs", 12_000, 1.00),
    ("Hors bilan (après facteurs de conversion)", 30_000, 1.00),
], columns=["poste", "exposition", "ponderation"])

PNB_3_ANS = [41_000, 44_500, 47_800]      # produit net bancaire des trois derniers exercices
RWA_MARCHE = 6_000

# --------------------------------------------------------------------------- #
# Liquidité
# --------------------------------------------------------------------------- #
HQLA = {"niveau_1": 70_000, "niveau_2a": 8_000, "niveau_2b": 3_000}
SORTIES_30J = pd.DataFrame([
    ("Dépôts de détail stables", 180_000, 0.05),
    ("Dépôts de détail moins stables", 90_000, 0.10),
    ("Dépôts opérationnels d'entreprises", 70_000, 0.25),
    ("Dépôts non opérationnels d'entreprises", 60_000, 0.40),
    ("Financements interbancaires < 30 j", 25_000, 1.00),
    ("Engagements de financement confirmés", 30_000, 0.10),
], columns=["poste", "montant", "taux_sortie"])
ENTREES_30J = pd.DataFrame([
    ("Remboursements de prêts clientèle", 40_000, 0.50),
    ("Prêts interbancaires < 30 j", 15_000, 1.00),
], columns=["poste", "montant", "taux_entree"])
ASF = pd.DataFrame([
    ("Fonds propres réglementaires", 0, 1.00),
    ("Dépôts de détail stables", 180_000, 0.95),
    ("Dépôts de détail moins stables", 90_000, 0.90),
    ("Dépôts d'entreprises < 1 an", 130_000, 0.50),
    ("Emprunts > 1 an", 20_000, 1.00),
], columns=["poste", "montant", "facteur"])
RSF = pd.DataFrame([
    ("Encaisse et réserves BCEAO", 38_000, 0.00),
    ("Titres d'États (niveau 1)", 120_000, 0.05),
    ("Prêts aux entreprises > 1 an", 160_000, 0.85),
    ("Prêts PME et détail", 95_000, 0.85),
    ("Prêts immobiliers garantis", 40_000, 0.65),
    ("Créances en souffrance", 9_000, 1.00),
    ("Immobilisations et autres actifs", 26_000, 1.00),
    ("Hors bilan", 30_000, 0.05),
], columns=["poste", "montant", "facteur"])

PLUS_GRAND_RISQUE = 11_500            # exposition nette sur le premier groupe de contreparties


def fonds_propres(fp):
    cet1 = sum(v for k, v in fp.items() if not k.startswith(("at1", "t2")))
    t1 = cet1 + fp["at1_instruments"]
    t2 = fp["t2_emprunts_subordonnes"] + fp["t2_provisions_generales"]
    return {"CET1": cet1, "AT1": fp["at1_instruments"], "Tier 1": t1, "Tier 2": t2, "Total": t1 + t2}


def rwa():
    credit = (EXPOSITIONS["exposition"] * EXPOSITIONS["ponderation"]).sum()
    operationnel = 12.5 * 0.15 * sum(p for p in PNB_3_ANS if p > 0) / len(PNB_3_ANS)  # indicateur de base
    return {"crédit": credit, "marché": RWA_MARCHE, "opérationnel": operationnel,
            "total": credit + RWA_MARCHE + operationnel}


def lcr():
    n2b = HQLA["niveau_2b"] * 0.50
    n2 = HQLA["niveau_2a"] * 0.85 + n2b
    n2 = min(n2, HQLA["niveau_1"] * 40 / 60)            # plafond 40 % du stock
    hqla = HQLA["niveau_1"] + n2
    sorties = (SORTIES_30J["montant"] * SORTIES_30J["taux_sortie"]).sum()
    entrees = (ENTREES_30J["montant"] * ENTREES_30J["taux_entree"]).sum()
    net = sorties - min(entrees, 0.75 * sorties)          # entrées plafonnées à 75 % des sorties
    return hqla, sorties, entrees, hqla / net


def main():
    fp = fonds_propres(FP)
    r = rwa()
    exposition_levier = EXPOSITIONS["exposition"].sum()
    hqla, s, e, ratio_lcr = lcr()
    ASF.loc[ASF["poste"] == "Fonds propres réglementaires", "montant"] = fp["Total"]  # une seule source
    asf = (ASF["montant"] * ASF["facteur"]).sum()
    rsf = (RSF["montant"] * RSF["facteur"]).sum()

    ratios = {
        "CET1": fp["CET1"] / r["total"],
        "Tier 1": fp["Tier 1"] / r["total"],
        "Solvabilité globale": fp["Total"] / r["total"],
        "Levier": fp["Tier 1"] / exposition_levier,
        "LCR": ratio_lcr,
        "NSFR": asf / rsf,
        "Division des risques": PLUS_GRAND_RISQUE / fp["Total"],
    }
    tab = pd.DataFrame({"ratio": list(ratios), "valeur_%": [round(100 * v, 2) for v in ratios.values()],
                        "seuil_%": [100 * SEUILS[k] for k in ratios]})
    tab["conforme"] = [(v <= SEUILS[k]) if k == "Division des risques" else (v >= SEUILS[k])
                       for k, v in ratios.items()]
    tab["marge_FP_ou_HQLA"] = [
        round(fp["CET1"] - SEUILS["CET1"] * r["total"]), round(fp["Tier 1"] - SEUILS["Tier 1"] * r["total"]),
        round(fp["Total"] - SEUILS["Solvabilité globale"] * r["total"]),
        round(fp["Tier 1"] - SEUILS["Levier"] * exposition_levier), round(hqla - (s - min(e, .75 * s))),
        round(asf - rsf), round(SEUILS["Division des risques"] * fp["Total"] - PLUS_GRAND_RISQUE)]

    print("Fonds propres (M FCFA) :", {k: round(v) for k, v in fp.items()})
    print("Actifs pondérés (M FCFA) :", {k: round(v) for k, v in r.items()}, "\n")
    print(tab.to_string(index=False))

    # Contrôles de cohérence
    assert fp["Tier 2"] <= fp["Tier 1"], "Tier 2 supérieur au Tier 1 : à plafonner"
    assert fp["CET1"] <= fp["Tier 1"] <= fp["Total"]

    # Stress simple : choc sur le coût du risque, imputé sur le CET1
    print("\nStress : pertes de crédit supplémentaires imputées au CET1")
    for choc in [0.02, 0.05, 0.08]:
        perte = choc * (EXPOSITIONS.loc[EXPOSITIONS["poste"].str.contains("entreprises|PME|immobiliers"), "exposition"].sum())
        cet1 = fp["CET1"] - perte
        rwa_s = r["total"] - perte                          # approximation : RWA réduits de la perte
        print(f"  perte de {100*choc:.0f} % sur clientèle : perte {perte:,.0f} M, "
              f"CET1 {100*cet1/rwa_s:.2f} % (seuil {100*SEUILS['CET1']:.1f} %)")


if __name__ == "__main__":
    main()
