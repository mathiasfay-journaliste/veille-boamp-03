import os
import pandas as pd
import requests

API_URL = "https://boamp-datadila.opendatasoft.com/api/explore/v2.1/catalog/datasets/boamp/records"

def fetch_and_clean():
    os.makedirs("data", exist_ok=True)

    # Filtre sur le département 03 (Allier) et tri par date de parution décroissante
    params = {
        "where": "code_departement like '3'",
        "order_by": "dateparution DESC",
        "limit": 100,
    }

    response = requests.get(API_URL, params=params, timeout=30)
    response.raise_for_status()
    payload = response.json()

    results = payload.get("results", [])
    if not results:
        raise ValueError("Aucun marché retourné par l'API BOAMP.")

    df = pd.DataFrame(results)

    # Nettoyage des champs texte et sauts de ligne
    for col in df.select_dtypes(include="object").columns:
        df[col] = df[col].apply(
            lambda v: " ".join(str(v).split()) if isinstance(v, list) else str(v).replace("\n", " ").strip()
        )

    df.to_csv("data/boamp.csv", sep=";", index=False, encoding="utf-8")

    objet_series = df["objet"].str.lower() if "objet" in df.columns else pd.Series("", index=df.index)
    keywords = ["liquidation", "sans suite", "infructueux", "relance", "vichy", "sichon"]
    df["alerte_redac"] = objet_series.apply(lambda x: any(k in x for k in keywords))

    df.to_csv("data/boamp_trie.csv", sep=";", index=False, encoding="utf-8")
    print(f"{len(df)} marchés enregistrés. {df['alerte_redac'].sum()} alertes rédactionnelles détectées.")

if __name__ == "__main__":
    fetch_and_clean()
