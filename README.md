# Veille & analyse BOAMP — Dépôt de test (`26-118718`)

Ce dépôt de test est configuré pour récupérer, structurer et examiner un marché public précis :

- **Avis BOAMP** : [`26-118718`](https://www.boamp.fr/pages/avis/?q=idweb:%2226-118718%22) — *Déconstruction de l'immeuble 24 rue d'Allier - Moulins* (Ville de Moulins)

## Structure du dépôt

```text
.
├── .github/workflows/fetch_boamp.yml   # Mise à jour automatique du marché ciblé
├── config/target.json                  # Identifiant BOAMP ciblé (26-118718)
├── data/boamp_26-118718.csv            # Export tabulaire de l'avis
├── marches/
│   └── 26-118718_ville-moulins_deconstruction-de-l-immeuble-24-rue-d-allier/
│       ├── avis/                       # Avis BOAMP brut (JSON formaté)
│       ├── documents/                  # Pièces du marché (RC téléchargé + DCE à compléter)
│       ├── metadata.json               # Métadonnées normalisées
│       ├── fiche.md                    # Fiche synthétique générée automatiquement
│       └── analyse.md                  # Analyse rédactionnelle & points de vigilance
└── scripts/fetch_marche.py             # Script autonome de collecte et génération du dossier
```

## Exécution locale

```bash
python scripts/fetch_marche.py
```

Pour cibler un autre avis lors d'un test :

```bash
python scripts/fetch_marche.py --idweb <IDWEB>
```
