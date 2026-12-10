import pandas as pd
import requests

# API OpenData BOAMP : derniers avis concernant le département 03
API_URL = (
    "https://boamp-datadila.opendatasoft.com/api/explore/v2.1/catalog/datasets/"
    "boamp/exports/csv?where=code_departement%20like%20%223%22&order_by=dateparution%20DESC&limit=100"
)

def fetch_and_clean():
    response = requests.get(API_URL, timeout=30)
    response.raise_for_status()
    with open("data/boamp.csv", "wb") as f:
        f.write(response.content)

    df = pd.read_csv("data/boamp.csv", sep=";", quotechar='"', on_bad_lines="warn")
    df["objet_clean"] = df["objet"].astype(str).str.replace("\n", " ", regex=False).str.strip()

    # Détection des signaux faibles éditoriaux (liquidation, sans suite, relance)
    keywords = ["liquidation", "sans suite", "infructueux", "relance", "vichy", "sichon"]
    df["alerte_redac"] = df["objet_clean"].str.lower().apply(
        lambda x: any(k in x for k in keywords)
    )

    df.to_csv("data/boamp_trie.csv", sep=";", index=False)
    print(f"{len(df)} marchés enregistrés. {df['alerte_redac'].sum()} alertes rédactionnelles détectées.")

if __name__ == "__main__":
    fetch_and_clean()
