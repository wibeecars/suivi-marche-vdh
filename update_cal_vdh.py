import json
import os
import re
from datetime import datetime
import requests
import pandas as pd
from bs4 import BeautifulSoup

# --- CONFIGURATION ---
URL_ELEXYS = "https://www.elexys.be/en/insights/ice-endex-belgian-power-base"
URL_GIE = "https://www.gie.eu/"
FICHIER_HISTORIQUE = "historique_cal_vdh.json"
FICHIER_HTML_SORTIE = "cal_vdh.html"
URL_LOGO_VDH = "https://wixstatic.com"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
}


def extraire_electricite():
    """Récupère les tableaux Year (Cal), Quarter (Q1-Q4) et Month (M+1..M+3) depuis Elexys."""
    rep = requests.get(URL_ELEXYS, headers=HEADERS, timeout=15)
    rep.raise_for_status()

    tables = pd.read_html(rep.text, decimal=",", thousands=".")
    donnees = {"year": [], "quarter": [], "month": []}

    for df in tables:
        df = df.fillna("")
        for _, row in df.iterrows():
            vals = [str(v).strip() for v in row.values if str(v).strip() != ""]
            if len(vals) < 4:
                continue

            produit = vals[0]
            entree = {
                "produit": produit,
                "aujourd_hui": vals[1],
                "veille": vals[2],
                "var_pct": vals[3],
                "high_5d": vals[4] if len(vals) > 4 else "-",
                "low_5d": vals[5] if len(vals) > 5 else "-",
                "high_1y": vals[6] if len(vals) > 6 else "-",
                "low_1y": vals[7] if len(vals) > 7 else "-",
            }

            if re.match(r"^Cal-\d{2}$", produit, re.IGNORECASE):
                donnees["year"].append(entree)
            elif re.match(r"^Q[1-4]-\d{2}$", produit, re.IGNORECASE):
                donnees["quarter"].append(entree)
            elif re.match(r"^[A-Za-z]{3,4}-\d{2}$", produit):
                donnees["month"].append(entree)

    return donnees


def extraire_reserves_gaz():
    """Récupère les niveaux de stockage de gaz (EU, BE, DE, FR, NL) depuis GIE AGSI+."""
    reserves = {}
    cibles = {"EU": "Union Européenne", "BE": "Belgique", "DE": "Allemagne", "FR": "France", "NL": "Pays-Bas"}

    try:
        rep = requests.get(URL_GIE, headers=HEADERS, timeout=15)
        rep.raise_for_status()
        soup = BeautifulSoup(rep.text, "html.parser")
        texte = soup.get_text(" ", strip=True)

        # Format affiché sur GIE : "EU -0.53 666.41 TWh stored 58.85% full"
        for code, nom in cibles.items():
            motif = rf"\b{code}\b\s+([+-]?\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?\s*TWh)\s+stored\s+(\d+(?:\.\d+)?%)\s+full"
            match = re.search(motif, texte)
            if match:
                reserves[code] = {
                    "nom": nom,
                    "tendance": f"{match.group(1)} %",
                    "volume": match.group(2),
                    "remplissage": match.group(3),
                    "valeur_num": float(match.group(3).replace("%", "")),
                }
    except Exception as e:
        print(f"Avertissement extraction gaz GIE : {e}")

    return reserves


def mettre_a_jour_historique(elec, gaz):
    """Conserve l'historique des relevés Matin / Soir dans un fichier JSON."""
    maintenant = datetime.now()
    date_jour = maintenant.strftime("%d/%m/%Y")
    heure_str = maintenant.strftime("%H:%M")
    session = "Matin" if maintenant.hour < 13 else "Soir"

    historique = []
    if os.path.exists(FICHIER_HISTORIQUE):
        with open(FICHIER_HISTORIQUE, "r", encoding="utf-8") as f:
            historique = json.load(f)

    def trouver_prix(liste, nom):
        for item in liste:
            if item["produit"].lower() == nom.lower():
                return item["aujourd_hui"]
        return "N/A"

    entree = {
        "date": date_jour,
        "heure": heure_str,
        "session": session,
        "cal27": trouver_prix(elec["year"], "Cal-27"),
        "cal28": trouver_prix(elec["year"], "Cal-28"),
        "cal29": trouver_prix(elec["year"], "Cal-29"),
        "q1_27": trouver_prix(elec["quarter"], "Q1-27"),
        "gaz_eu": gaz.get("EU", {}).get("remplissage", "N/A"),
    }

    historique.insert(0, entree)
    historique = historique[:40]  # 20 jours (matin + soir)

    with open(FICHIER_HISTORIQUE, "w", encoding="utf-8") as f:
        json.dump(historique, f, ensure_ascii=False, indent=2)

    return historique, date_jour, heure_str, session


def construire_lignes_tableau(items):
    lignes = ""
    for item in items:
        var = item["var_pct"]
        couleur = "#029CB1" if "-" in var else ("#C53030" if "+" in var else "#070533")
        lignes += f"""
        <tr>
            <td><strong>{item['produit']}</strong></td>
            <td><strong>{item['aujourd_hui']}</strong></td>
            <td>{item['veille']}</td>
            <td style="color:{couleur}; font-weight:600;">{var}</td>
            <td class="hide-mobile">{item['low_5d']} — {item['high_5d']}</td>
            <td class="hide-mobile">{item['low_1y']} — {item['high_1y']}</td>
        </tr>
        """
    return lignes or "<tr><td colspan='6'>Données momentanément indisponibles</td></tr>"


def generer_html(elec, gaz, historique, date_jour, heure_str, session):
    """Génère la page HTML interne aux couleurs de la charte graphique Vents d'Houyet."""

    # Cartes principales Cal-27 / Cal-28 / Cal-29
    cartes_cal = ""
    for idx, item in enumerate(elec["year"][:3]):
        bordure = "#029CB1" if idx == 0 else "#070533"
        cartes_cal += f"""
        <div class="card" style="border-top-color: {bordure};">
            <div class="card-title">{item['produit']} • Belgian Power Base</div>
            <div class="card-price">{item['aujourd_hui']} <span class="unit">/MWh</span></div>
            <div class="card-sub">Veille : {item['veille']} &nbsp;|&nbsp; Var : <strong>{item['var_pct']}</strong></div>
        </div>
        """

    # Bloc Réserves de Gaz en Europe (AGSI+)
    cartes_gaz = ""
    for code in ["EU", "BE", "DE", "FR", "NL"]:
        g = gaz.get(code)
        if not g:
            continue
        pct = g["valeur_num"]
        cartes_gaz += f"""
        <div class="gas-item">
            <div class="gas-header">
                <span><strong>{g['nom']} ({code})</strong></span>
                <span class="gas-pct">{g['remplissage']}</span>
            </div>
            <div class="progress-bg">
                <div class="progress-fill" style="width: {min(pct, 100)}%;"></div>
            </div>
            <div class="gas-meta">Stock : {g['volume']} &nbsp;•&nbsp; Var. jour : {g['tendance']}</div>
        </div>
        """

    lignes_year = construire_lignes_tableau(elec["year"])
    lignes_quarter = construire_lignes_tableau(elec["quarter"])
    lignes_month = construire_lignes_tableau(elec["month"])

    lignes_histo = ""
    for h in historique:
        badge_cls = "badge-matin" if h["session"] == "Matin" else "badge-soir"
        lignes_histo += f"""
        <tr>
            <td>{h['date']} ({h['heure']})</td>
            <td><span class="badge {badge_cls}">{h['session']}</span></td>
            <td><strong>{h['cal27']}</strong></td>
            <td>{h['q1_27']}</td>
            <td>{h['cal28']}</td>
            <td>{h['cal29']}</td>
            <td>{h['gaz_eu']}</td>
        </tr>
        """

    html = f"""<!DOCTYPE html>
<html lang="fr">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Tableau de Bord Marché Énergie — Vents d'Houyet</title>
    <style>
        /* Charte Graphique Vents d'Houyet :
           Pantone 312 C : #029CB1 (R2 V156 B177)
           Pantone 276 C : #070533 (R7 V5 B51)
           Typographie : Avenir / Helvetica Light
        */
        :root {{
            --vdh-cyan: #029CB1;
            --vdh-navy: #070533;
            --vdh-bg: #F5F8FA;
            --vdh-white: #FFFFFF;
            --vdh-border: #E2E8F0;
        }}
        * {{ box-sizing: border-box; margin: 0; padding: 0; }}
        body {{
            font-family: 'Avenir', 'Helvetica Neue', Helvetica, Arial, sans-serif;
            font-weight: 300;
            background-color: var(--vdh-bg);
            color: var(--vdh-navy);
            line-height: 1.4;
            padding: 20px;
        }}
        .container {{ max-width: 1080px; margin: 0 auto; }}
        header {{
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            justify-content: space-between;
            background: var(--vdh-white);
            padding: 18px 26px;
            border-radius: 8px;
            border-left: 6px solid var(--vdh-cyan);
            box-shadow: 0 2px 8px rgba(7, 5, 51, 0.05);
            margin-bottom: 22px;
            gap: 14px;
        }}
        .header-left {{ display: flex; align-items: center; gap: 16px; }}
        .header-left img {{ height: 46px; width: auto; }}
        h1 {{ font-size: 1.35rem; font-weight: 700; color: var(--vdh-navy); line-height: 1.15; }}
        .subtitle {{ font-size: 0.88rem; color: var(--vdh-cyan); font-weight: 600; margin-top: 3px; }}
        .timestamp {{ text-align: right; font-size: 0.85rem; color: #4A5568; }}

        .cards-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
            gap: 16px;
            margin-bottom: 22px;
        }}
        .card {{
            background: var(--vdh-white);
            padding: 20px;
            border-radius: 8px;
            border-top: 4px solid var(--vdh-navy);
            box-shadow: 0 2px 8px rgba(7, 5, 51, 0.05);
        }}
        .card-title {{ font-size: 0.9rem; font-weight: 600; color: #4A5568; margin-bottom: 6px; }}
        .card-price {{ font-size: 1.9rem; font-weight: 700; color: var(--vdh-navy); }}
