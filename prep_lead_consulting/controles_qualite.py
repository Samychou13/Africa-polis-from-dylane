# Auteur : Sameve Eunice Milka SOKOU, décembre 2026
"""Contrôles de qualité à lancer sur toute base de prêts avant modélisation.

Chaque contrôle renvoie le nombre de lignes concernées et un exemple d'identifiants,
pour pouvoir documenter l'anomalie dans la note méthodologique.
"""
import numpy as np
import pandas as pd


def _ligne(nom, masque, df, regle):
    ids = df.loc[masque, "id_pret"].astype(str).head(5).tolist()
    return {"controle": nom, "nb_lignes": int(masque.sum()),
            "part_%": round(100 * masque.mean(), 2), "exemples": ", ".join(ids),
            "traitement": regle}


def rapport_qualite(df: pd.DataFrame) -> pd.DataFrame:
    """Applique la checklist et renvoie un tableau de synthèse."""
    c = []
    c.append(_ligne("Doublons sur id_pret", df.duplicated("id_pret", keep="first"), df,
                    "Garder la première occurrence"))
    for col in ["encours", "taux", "date_octroi", "date_echeance", "jours_impayes"]:
        c.append(_ligne(f"Valeur manquante : {col}", df[col].isna(), df,
                        "Exclure si clé, sinon imputer et le signaler"))
    c.append(_ligne("Encours négatif ou nul", df["encours"] <= 0, df, "Exclure"))
    c.append(_ligne("Encours > montant octroyé", df["encours"] > df["montant_initial"] * 1.05, df,
                    "Vérifier avec le métier (capitalisation d'intérêts ?)"))
    c.append(_ligne("Taux hors [0 % ; 30 %]", (df["taux"] < 0) | (df["taux"] > 0.30), df,
                    "Vérifier ; plafonner si erreur de saisie"))
    c.append(_ligne("Échéance avant octroi", df["date_echeance"] <= df["date_octroi"], df, "Exclure"))
    c.append(_ligne("Défaut daté avant octroi", df["date_defaut"] < df["date_octroi"], df,
                    "Corriger la date de défaut ou exclure"))
    c.append(_ligne("Jours d'impayés > 90 sans date de défaut",
                    (df["jours_impayes"] > 90) & df["date_defaut"].isna(), df,
                    "Incohérence de statut : forcer le défaut"))
    q1, q3 = df["encours"].quantile([0.25, 0.75])
    seuil = q3 + 3 * (q3 - q1)
    c.append(_ligne(f"Encours aberrant (> Q3 + 3 IQR = {seuil:,.0f})", df["encours"] > seuil, df,
                    "Contrôle manuel, ne pas exclure d'office (grands comptes)"))
    return pd.DataFrame(c)


def nettoyer(df: pd.DataFrame, date_arrete) -> pd.DataFrame:
    """Applique les règles de traitement décrites dans rapport_qualite."""
    d = df.drop_duplicates("id_pret", keep="first").copy()
    d = d.dropna(subset=["encours", "date_octroi", "date_echeance"])
    d = d[(d["encours"] > 0) & (d["date_echeance"] > d["date_octroi"])]
    d.loc[d["date_defaut"] < d["date_octroi"], "date_defaut"] = pd.NaT
    d["jours_impayes"] = d["jours_impayes"].fillna(0)
    d["taux"] = d["taux"].fillna(d.groupby("segment")["taux"].transform("median"))
    force = (d["jours_impayes"] > 90) & d["date_defaut"].isna()
    d.loc[force, "date_defaut"] = pd.Timestamp(date_arrete) - pd.to_timedelta(d.loc[force, "jours_impayes"] - 90, unit="D")
    return d.reset_index(drop=True)
