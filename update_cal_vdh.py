import json, os, re
from datetime import datetime
import requests, pandas as pd
from bs4 import BeautifulSoup

URL_ELEXYS = "https://elexys.be" + "/en/insights/ice-endex-belgian-power-base"
URL_GIE = "https://gie.eu"
F_HIST = "historique_cal_vdh.json"
F_HTML = "index.html"
LOGO = "https://wixstatic.com" + "/media/b12448_25c8baa6e1bc4eb9b4e39bf271204a94~mv2.png"
HDR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/122.0.0.0"}

def tag(nom, contenu, attr=""):
    a = f" {attr}" if attr else ""
    return f"<{nom}{a}>{contenu}</{nom}>"

def lire_elec():
    r = requests.get(URL_ELEXYS, headers=HDR, timeout=15)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    lignes = [t.strip() for t in soup.get_text("\n").split("\n") if t.strip()]
    res = {"year": [], "quarter": [], "month": []}

    for i, mot in enumerate(lignes):
        if re.match(r"^(Cal-\d{2}|Q[1-4]-\d{2}|[A-Z][a-z]{2,3}-\d{2})$", mot):
            vals = lignes[i+1:i+8]
            if len(vals) >= 3 and "€" in vals[0]:
                item = {
                    "p": mot,
                    "act": vals[0],
                    "vei": vals[1],
                    "var": vals[2],
                    "f5": f"{vals[4]} - {vals[3]}" if len(vals) > 4 else "-",
                    "f1": f"{vals[6]} - {vals[5]}" if len(vals) > 6 else "-"
                }
                if mot.startswith("Cal-"):
                    res["year"].append(item)
                elif mot.startswith("Q"):
                    res["quarter"].append(item)
                else:
                    res["month"].append(item)
    return res

def lire_gaz():
    res = {}
    pays = {"EU": "Union Européenne", "BE": "Belgique", "DE": "Allemagne", "FR": "France", "NL": "Pays-Bas"}
    try:
        r = requests.get(URL_GIE, headers=HDR, timeout=15)
        txt = BeautifulSoup(r.text, "html.parser").get_text(" ", strip=True)
        for k, nom in pays.items():
            m = re.search(rf"\b{k}\b\s+([+-]?\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?\s*TWh)\s+stored\s+(\d+(?:\.\d+)?%)\s+full", txt)
            if m:
                res[k] = {"nom": nom, "tend": f"{m.group(1)}%", "vol": m.group(2), "pct": m.group(3), "num": float(m.group(3).replace("%", ""))}
    except Exception as e:
        print("Info GIE:", e)
    return res

def maj_histo(elec, gaz):
    now = datetime.now()
    dj, hs = now.strftime("%d/%m/%Y"), now.strftime("%H:%M")
    sess = "Matin" if now.hour < 13 else "Soir"
    hist = json.load(open(F_HIST, encoding="utf-8")) if os.path.exists(F_HIST) else []
    get_p = lambda lst, n: next((x["act"] for x in lst if x["p"].lower() == n.lower()), "N/A")
    hist.insert(0, {"d": dj, "h": hs, "s": sess, "c27": get_p(elec["year"], "Cal-27"), "q1": get_p(elec["quarter"], "Q1-27"), "c28": get_p(elec["year"], "Cal-28"), "c29": get_p(elec["year"], "Cal-29"), "g": gaz.get("EU", {}).get("pct", "N/A")})
    hist = hist[:40]
    json.dump(hist, open(F_HIST, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return hist, dj, hs, sess

def faire_table(entetes, lignes):
    th = "".join(tag("th", h) for h in entetes)
    tb = "".join(tag("tr", "".join(tag("td", c) for c in row)) for row in lignes)
    return tag("table", tag("thead", tag("tr", th)) + tag("tbody", tb))

def executer():
    elec, gaz = lire_elec(), lire_gaz()
    hist, dj, hs, sess = maj_histo(elec, gaz)

    cartes = []
    for i, it in enumerate(elec["year"][:3]):
        c_top = "#029CB1" if i == 0 else "#070533"
        cartes.append(tag("div", tag("div", f"{it['p']} • Belgian Power Base", "class='ct'") + tag("div", f"{it['act']} /MWh", "class='cp'") + tag("div", f"Veille : {it['vei']} | Var : {it['var']}", "class='cs'"), f"class='card' style='border-top-color:{c_top}'"))

    blocs_gaz = []
    for k in ["EU", "BE", "DE", "FR", "NL"]:
        if k in gaz:
            g = gaz[k]
            barre = tag("div", tag("div", "", f"class='pf' style='width:{min(g['num'],100)}%'"), "class='pb'")
            blocs_gaz.append(tag("div", tag("div", tag("b", f"{g['nom']} ({k})") + tag("span", g["pct"], "class='gp'"), "class='gh'") + barre + tag("div", f"Stock : {g['vol']} • Var : {g['tend']}", "class='gm'"), "class='gi'"))

    t_cal = faire_table(["Contrat", "Cotation", "Veille", "Var. J/J", "Fourchette 5j", "Fourchette 1 an"], [[tag("b", x["p"]), tag("b", x["act"]), x["vei"], x["var"], x["f5"], x["f1"]] for x in elec["year"]])
    t_trim = faire_table(["Trimestre", "Cotation", "Veille", "Var. J/J"], [[tag("b", x["p"]), tag("b", x["act"]), x["vei"], x["var"]] for x in elec["quarter"]])
    t_mois = faire_table(["Mois", "Cotation", "Veille", "Var. J/J"], [[tag("b", x["p"]), tag("b", x["act"]), x["vei"], x["var"]] for x in elec["month"]])
    t_hist = faire_table(["Date", "Session", "Cal-27", "Q1-27", "Cal-28", "Cal-29", "Stock Gaz EU"], [[f"{x['d']} ({x['h']})", x["s"], tag("b", x["c27"]), x["q1"], x["c28"], x["c29"], x["g"]] for x in hist])

    css = ":root{--c:#029CB1;--n:#070533;--bg:#F5F8FA;--w:#FFF;--bd:#E2E8F0}*{box-sizing:border-box;margin:0;padding:0}body{font-family:'Avenir','Helvetica Neue',Helvetica,Arial,sans-serif;background:var(--bg);color:var(--n);line-height:1.4;padding:20px}.wrap{max-width:1080px;margin:0 auto}header{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;background:var(--w);padding:18px 24px;border-radius:8px;border-left:6px solid var(--c);box-shadow:0 2px 8px rgba(7,5,51,.05);margin-bottom:20px;gap:12px}.hl{display:flex;align-items:center;gap:15px}.hl img{height:46px}h1{font-size:1.3rem}.sub{font-size:.88rem;color:var(--c);font-weight:600}.ts{text-align:right;font-size:.85rem;color:#4A5568}.grid3{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:16px;margin-bottom:20px}.card,.box{background:var(--w);padding:20px;border-radius:8px;box-shadow:0 2px 8px rgba(7,5,51,.05)}.card{border-top:4px solid var(--n)}.ct{font-size:.9rem;font-weight:600;color:#4A5568;margin-bottom:6px}.cp{font-size:1.85rem;font-weight:700}.cs{margin-top:6px;font-size:.86rem;color:#4A5568}.box{margin-bottom:20px}h2{font-size:1.08rem;margin-bottom:14px;padding-bottom:6px;border-bottom:2px solid var(--c);display:inline-block}.ggrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(185px,1fr));gap:14px}.gi{border:1px solid var(--bd);border-radius:6px;padding:12px;background:#FAFCFD}.gh{display:flex;justify-content:space-between;font-size:.9rem;margin-bottom:8px}.gp{font-weight:700;color:var(--c)}.pb{width:100%;height:8px;background:#E2E8F0;border-radius:4px;overflow:hidden;margin-bottom:8px}.pf{height:100%;background:linear-gradient(90deg,var(--n),var(--c))}.gm{font-size:.8rem;color:#555}table{width:100%;border-collapse:collapse;font-size:.9rem}th{background:var(--n);color:var(--w);text-align:left;padding:9px 12px}td{padding:8px 12px;border-bottom:1px solid var(--bd)}tr:hover td{background:#F0F8FA}.cols2{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:20px}footer{text-align:center;font-size:.8rem;color:#718096;margin-top:8px}"

    hdr_html = tag("header", tag("div", f"<img src='{LOGO}' alt='VdH'>" + tag("div", tag("h1", "Marchés Énergie — Futures Cal & Stocks Gaz EU") + tag("div", "Vents d'Houyet • Tableau de suivi interne", "class='sub'")), "class='hl'") + tag("div", f"Relevé : {dj} à {hs}<br>Session : {sess}", "class='ts'"))
    corps = hdr_html + tag("div", "".join(cartes), "class='grid3'") + tag("div", tag("h2", "Réserves de gaz naturel en Europe (GIE AGSI+)") + tag("div", "".join(blocs_gaz) or "Indisponible", "class='ggrid'"), "class='box'") + tag("div", tag("h2", "Futures Annuels — Belgian Power Base (Cal)") + t_cal, "class='box'") + tag("div", tag("div", tag("h2", "Futures Trimestriels (Quarters)") + t_trim, "class='box'") + tag("div", tag("h2", "Futures Mensuels (Months)") + t_mois, "class='box'"), "class='cols2'") + tag("div", tag("h2", "Historique des relevés (Matin / Soir)") + t_hist, "class='box'") + tag("footer", "Vents d'Houyet SC fs — Usage interne • Sources : ICE Endex / Elexys & GIE AGSI+")

    page = f"<!DOCTYPE html><html lang='fr'><head><meta charset='UTF-8'><meta name='viewport' content='width=device-width,initial-scale=1.0'><title>Marchés Énergie — Vents d'Houyet</title><style>{css}</style></head><body><div class='wrap'>{corps}</div></body></html>"
    open(F_HTML, "w", encoding="utf-8").write(page)
    print("OK:", dj, hs)

executer()
