#!/usr/bin/env python3
"""
Récupère un marché public précis sur l'API BOAMP, crée son sous-dossier dédié
dans `marches/` avec ses métadonnées, son avis brut, sa fiche de synthèse et
ses documents publics (ex. Règlement de Consultation si accessible sans
authentification ni CAPTCHA).
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

BOAMP_API_URL = (
    "https://boamp-datadila.opendatasoft.com/api/explore/v2.1/catalog/datasets/boamp/records"
)
USER_AGENT = "veille-boamp-03/1.0 (+https://github.com/mathiasfay-journaliste/veille-boamp-03)"


def slugify(text: str, max_len: int = 55) -> str:
    normalized = unicodedata.normalize("NFKD", text or "")
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")
    return slug[:max_len].rstrip("-") or "marche"


def parse_json_field(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, str):
        value = value.strip()
        if value.startswith("{") or value.startswith("["):
            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return value
    return value


def http_get_bytes(url: str, timeout: int = 30) -> tuple[bytes, dict[str, str]]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        headers = {k.lower(): v for k, v in resp.headers.items()}
        return resp.read(), headers


def http_post_bytes(
    url: str, data: dict[str, str], timeout: int = 30
) -> tuple[bytes, dict[str, str]]:
    encoded = urllib.parse.urlencode(data).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=encoded,
        headers={
            "User-Agent": USER_AGENT,
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        headers = {k.lower(): v for k, v in resp.headers.items()}
        return resp.read(), headers


def fetch_boamp_record(idweb: str) -> dict[str, Any]:
    params = urllib.parse.urlencode({"where": f'idweb="{idweb}"', "limit": 5})
    url = f"{BOAMP_API_URL}?{params}"
    raw, _ = http_get_bytes(url)
    payload = json.loads(raw.decode("utf-8"))
    results = payload.get("results", [])
    if not results:
        raise ValueError(f"Aucun avis trouvé sur l'API BOAMP pour idweb={idweb!r}")
    return results[0]


def extract_metadata(record: dict[str, Any]) -> dict[str, Any]:
    donnees = parse_json_field(record.get("donnees"))
    gestion = parse_json_field(record.get("gestion"))

    meta: dict[str, Any] = {
        "idweb": record.get("idweb"),
        "objet": record.get("objet"),
        "acheteur": {
            "nom": record.get("nomacheteur"),
            "siret": None,
            "ville": None,
            "code_postal": None,
            "contact_nom": None,
            "contact_email": None,
            "contact_tel": None,
        },
        "famille": record.get("famille"),
        "famille_libelle": record.get("famille_libelle"),
        "nature": record.get("nature"),
        "nature_libelle": record.get("nature_libelle"),
        "procedure": record.get("procedure_libelle") or record.get("type_procedure"),
        "type_marche": record.get("type_marche"),
        "descripteurs": record.get("descripteur_libelle"),
        "departements": record.get("code_departement"),
        "date_parution": record.get("dateparution"),
        "date_fin_diffusion": record.get("datefindiffusion"),
        "date_limite_reponse": record.get("datelimitereponse"),
        "url_avis_boamp": record.get("url_avis")
        or f"https://www.boamp.fr/pages/avis/?q=idweb:{record.get('idweb')}",
        "url_profil_acheteur": None,
        "identifiant_interne": None,
        "cpv_principal": None,
        "lieu_execution": None,
        "duree_mois": None,
        "allotissement": None,
        "tranches": None,
        "variantes": None,
        "visite_site": None,
        "criteres_attribution": None,
        "capacite_eco_fin": None,
        "capacite_tech": None,
        "infos_complementaires": None,
        "titulaire": record.get("titulaire"),
        "annonces_liees": record.get("annonce_lie"),
        "schema": record.get("source_schema"),
    }

    # Extraction spécifique FNSimple (schéma BOAMP 3.2.5)
    if isinstance(donnees, dict) and isinstance(donnees.get("FNSimple"), dict):
        fns = donnees["FNSimple"]
        org = fns.get("organisme") or {}
        initial = fns.get("initial") or {}
        comm = initial.get("communication") or {}
        proc = initial.get("procedure") or {}
        nat = initial.get("natureMarche") or {}
        comp = initial.get("informComplementaire") or {}

        meta["acheteur"].update(
            {
                "nom": org.get("nomOfficiel") or meta["acheteur"]["nom"],
                "siret": org.get("codeIdentificationNational"),
                "ville": org.get("ville"),
                "code_postal": org.get("cp"),
                "contact_nom": comm.get("nomContact"),
                "contact_email": comm.get("adresseMailContact"),
                "contact_tel": comm.get("telContact"),
            }
        )
        meta["url_profil_acheteur"] = comm.get("urlProfilAch")
        meta["identifiant_interne"] = comm.get("identifiantInterne")

        cpv_obj = (nat.get("codeCPV") or {}).get("objetPrincipal") or {}
        meta["cpv_principal"] = cpv_obj.get("classPrincipale")
        meta["lieu_execution"] = nat.get("lieuExecution")
        meta["duree_mois"] = nat.get("dureeMois")

        if isinstance(nat.get("lotsMarche"), dict):
            meta["allotissement"] = "oui" in nat["lotsMarche"]
        if isinstance(nat.get("tranches"), dict):
            meta["tranches"] = "oui" in nat["tranches"]
        if isinstance(proc.get("variantes"), dict):
            meta["variantes"] = "oui" in proc["variantes"]

        if isinstance(comp.get("oui"), dict):
            meta["visite_site"] = comp["oui"].get("visiteDetail") or "Oui"
        meta["infos_complementaires"] = comp.get("autresInformComplementaire")

        meta["criteres_attribution"] = proc.get("criteresAttrib")
        meta["capacite_eco_fin"] = proc.get("capaciteEcoFin")
        meta["capacite_tech"] = proc.get("capaciteTech")

    meta["_gestion_present"] = bool(gestion)
    return meta


def try_fetch_public_documents(
    url_profil: str | None, docs_dir: Path
) -> list[dict[str, str]]:
    """
    Tente de récupérer les documents en accès libre direct (sans authentification
    ni CAPTCHA) depuis le profil acheteur — par exemple le Règlement de
    Consultation (RC) sur e-marchespublics.com.
    """
    downloaded: list[dict[str, str]] = []
    if not url_profil:
        return downloaded

    try:
        html_bytes, _ = http_get_bytes(url_profil, timeout=30)
        html_text = html_bytes.decode("utf-8", errors="ignore")
    except Exception as exc:
        print(f"[info] Impossible de lire la page profil acheteur ({exc})")
        return downloaded

    # Détection du formulaire public de téléchargement du RC (e-marchespublics.com)
    if 'name="telecharger_rc"' in html_text:
        id_match = re.search(r'name="id_procedure"\s+value="([^"]+)"', html_text)
        src_match = re.search(r'name="source"\s+value="([^"]+)"', html_text)
        if id_match:
            parsed = urllib.parse.urlparse(url_profil)
            post_url = f"{parsed.scheme}://{parsed.netloc}/pack/recherche/avisdetails/"
            form_data = {
                "id_procedure": id_match.group(1),
                "source": src_match.group(1) if src_match else "emp",
                "onglet": "rc",
                "telecharger_rc": "Téléchargez le règlement de consultation",
            }
            try:
                content, headers = http_post_bytes(post_url, form_data, timeout=30)
                ctype = headers.get("content-type", "")
                if content.startswith(b"%PDF") or "pdf" in ctype.lower():
                    filename = "reglement_consultation.pdf"
                    disp = headers.get("content-disposition", "")
                    fn_match = re.search(r'filename="?([^";]+)"?', disp)
                    if fn_match:
                        raw_name = Path(fn_match.group(1)).name
                        if raw_name.lower().endswith(".pdf"):
                            filename = slugify(Path(raw_name).stem, max_len=60) + ".pdf"
                    out_path = docs_dir / filename
                    out_path.write_bytes(content)
                    downloaded.append(
                        {
                            "fichier": filename,
                            "type": "Règlement de Consultation (RC)",
                            "source": url_profil,
                            "taille_octets": str(len(content)),
                        }
                    )
                    print(f"[ok] Document public téléchargé : {filename} ({len(content)} octets)")
                elif content.startswith(b"PK\x03\x04"):
                    filename = "reglement_consultation.zip"
                    out_path = docs_dir / filename
                    out_path.write_bytes(content)
                    downloaded.append(
                        {
                            "fichier": filename,
                            "type": "Règlement de Consultation (archive ZIP)",
                            "source": url_profil,
                            "taille_octets": str(len(content)),
                        }
                    )
                    print(f"[ok] Archive publique téléchargée : {filename} ({len(content)} octets)")
            except Exception as exc:
                print(f"[info] Téléchargement du RC non disponible ({exc})")

    return downloaded


def render_fiche_md(meta: dict[str, Any], docs: list[dict[str, str]]) -> str:
    ach = meta["acheteur"]
    yes_no = lambda v: "Oui" if v is True else ("Non" if v is False else "Non précisé")

    lines = [
        f"# Marché public `{meta['idweb']}` — {meta['objet']}",
        "",
        "## Synthèse",
        "",
        f"- **Identifiant BOAMP** : `{meta['idweb']}`",
        f"- **Référence interne acheteur** : `{meta['identifiant_interne'] or 'Non précisée'}`",
        f"- **Acheteur** : {ach['nom']} (SIRET `{ach['siret'] or 'n/a'}`, {ach['code_postal'] or ''} {ach['ville'] or ''})",
        f"- **Contact** : {ach['contact_nom'] or 'n/a'} — {ach['contact_email'] or 'n/a'} — {ach['contact_tel'] or 'n/a'}",
        f"- **Nature / Famille** : {meta['nature_libelle']} ({meta['famille_libelle']})",
        f"- **Procédure** : {meta['procedure']}",
        f"- **Type de marché** : {', '.join(meta['type_marche']) if isinstance(meta['type_marche'], list) else meta['type_marche']}",
        f"- **Code CPV principal** : `{meta['cpv_principal'] or 'Non précisé'}`",
        f"- **Lieu d'exécution** : {meta['lieu_execution'] or 'Non précisé'}",
        f"- **Durée estimée** : {meta['duree_mois']} mois" if meta["duree_mois"] else "- **Durée estimée** : Non précisée",
        f"- **Allotissement** : {yes_no(meta['allotissement'])} | **Tranches** : {yes_no(meta['tranches'])} | **Variantes** : {yes_no(meta['variantes'])}",
        "",
        "## Calendrier",
        "",
        f"- **Date de parution** : `{meta['date_parution']}`",
        f"- **Date limite de remise des offres** : `{meta['date_limite_reponse']}`",
        f"- **Date de fin de diffusion** : `{meta['date_fin_diffusion']}`",
        "",
        "## Critères d'attribution",
        "",
        meta["criteres_attribution"] or "_Non précisés dans l'avis._",
        "",
        "## Qualifications et capacités exigées",
        "",
        "### Capacité économique et financière",
        meta["capacite_eco_fin"] or "_Non précisée._",
        "",
        "### Capacités techniques et qualifications professionnelles",
        meta["capacite_tech"] or "_Non précisées._",
        "",
        "## Visite sur site & renseignements complémentaires",
        "",
        f"- **Visite sur site** : {meta['visite_site'] or 'Non précisée'}",
        f"- **Infos complémentaires** : {meta['infos_complementaires'] or 'Aucune'}",
        "",
        "## Liens et documents",
        "",
        f"- **Avis BOAMP** : {meta['url_avis_boamp']}",
        f"- **Profil acheteur / DCE** : {meta['url_profil_acheteur'] or 'Non précisé'}",
        "",
    ]

    if docs:
        lines.append("### Pièces récupérées automatiquement dans `documents/`")
        lines.append("")
        for d in docs:
            lines.append(
                f"- `{d['fichier']}` — {d['type']} ({int(d['taille_octets']):,} octets)".replace(
                    ",", " "
                )
            )
    else:
        lines.append(
            "_Aucune pièce PDF publique téléchargée automatiquement ; déposer le DCE complet dans `documents/`._"
        )

    lines.append("")
    return "\n".join(lines)


def render_documents_readme(meta: dict[str, Any], docs: list[dict[str, str]]) -> str:
    lines = [
        f"# Documents du marché `{meta['idweb']}`",
        "",
        f"**Objet** : {meta['objet']}  ",
        f"**Profil acheteur / DCE** : {meta['url_profil_acheteur'] or 'Non précisé'}",
        "",
        "## Pièces présentes dans ce dossier",
        "",
    ]
    if docs:
        for d in docs:
            lines.append(f"- `{d['fichier']}` — {d['type']}")
    else:
        lines.append("- _(Aucune pièce téléchargée automatiquement pour l'instant)_")

    lines.extend(
        [
            "",
            "## Comment compléter le dossier (DCE complet)",
            "",
            "Le DCE complet (CCTP, CCAP, BPU/DPGF, plans, diagnostics amiante, etc.) est hébergé sur le profil acheteur :",
            f"1. Ouvrir {meta['url_profil_acheteur'] or meta['url_avis_boamp']}",
            "2. Télécharger l'archive du DCE (accès anonyme ou compte entreprise sur la plateforme).",
            "3. Placer les pièces utiles (PDF, DOCX, XLSX) dans ce dossier `documents/` pour analyse.",
            "",
        ]
    )
    return "\n".join(lines)


def write_flat_csv(record: dict[str, Any], csv_path: Path) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(record.keys())
    clean_row = {}
    for k, v in record.items():
        if isinstance(v, (dict, list)):
            clean_row[k] = json.dumps(v, ensure_ascii=False)
        elif v is None:
            clean_row[k] = ""
        else:
            clean_row[k] = str(v).replace("\n", " ").strip()

    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, delimiter=";")
        writer.writeheader()
        writer.writerow(clean_row)


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    target_cfg = repo_root / "config" / "target.json"

    default_idweb = "26-118718"
    if target_cfg.exists():
        default_idweb = json.loads(target_cfg.read_text(encoding="utf-8")).get(
            "idweb", default_idweb
        )

    parser = argparse.ArgumentParser(
        description="Récupère un marché BOAMP précis et construit son dossier d'analyse."
    )
    parser.add_argument("--idweb", default=default_idweb, help="Identifiant BOAMP (ex. 26-118718)")
    parser.add_argument(
        "--skip-docs",
        action="store_true",
        help="Ne pas tenter de télécharger les pièces publiques du profil acheteur.",
    )
    args = parser.parse_args()

    record = fetch_boamp_record(args.idweb)
    meta = extract_metadata(record)

    folder_name = (
        f"{meta['idweb']}_{slugify(meta['acheteur']['nom'] or '', 25)}_"
        f"{slugify(meta['objet'] or '', 45)}"
    )
    marche_dir = repo_root / "marches" / folder_name
    avis_dir = marche_dir / "avis"
    docs_dir = marche_dir / "documents"
    avis_dir.mkdir(parents=True, exist_ok=True)
    docs_dir.mkdir(parents=True, exist_ok=True)

    # 1. Sauvegarde de l'avis brut enrichi (JSON lisible)
    raw_pretty = dict(record)
    raw_pretty["donnees"] = parse_json_field(record.get("donnees"))
    raw_pretty["gestion"] = parse_json_field(record.get("gestion"))
    nature_slug = slugify(meta.get("nature_libelle") or "avis", 30)
    (avis_dir / f"{meta['idweb']}_{nature_slug}.json").write_text(
        json.dumps(raw_pretty, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # 2. Export CSV à plat dans data/
    write_flat_csv(record, repo_root / "data" / f"boamp_{meta['idweb']}.csv")

    # 3. Récupération éventuelle des documents publics
    docs: list[dict[str, str]] = []
    if not args.skip_docs:
        docs = try_fetch_public_documents(meta.get("url_profil_acheteur"), docs_dir)

    meta["documents_locaux"] = docs

    # 4. Métadonnées normalisées, fiche synthétique et README documents
    (marche_dir / "metadata.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (marche_dir / "fiche.md").write_text(
        render_fiche_md(meta, docs), encoding="utf-8"
    )
    (docs_dir / "README.md").write_text(
        render_documents_readme(meta, docs), encoding="utf-8"
    )

    # 5. Gabarit analyse.md (non écrasé s'il existe déjà)
    analyse_path = marche_dir / "analyse.md"
    if not analyse_path.exists():
        analyse_path.write_text(
            f"# Analyse — {meta['idweb']} ({meta['objet']})\n\n"
            "_Compléter ici les notes d'analyse après lecture de l'avis et des pièces du DCE._\n",
            encoding="utf-8",
        )

    print(f"[ok] Dossier généré : {marche_dir.relative_to(repo_root)}")


if __name__ == "__main__":
    main()
