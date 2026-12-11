import json, os, re
from datetime import datetime
from zoneinfo import ZoneInfo
import requests
from bs4 import BeautifulSoup

URL_ELEXYS = "https://elexys.be" + "/en/insights/ice-endex-belgian-power-base"
URL_GIE = "https://gie.eu"
F_HIST = "historique_cal_vdh.json"
F_HTML = "index.html"
HDR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/122.0.0.0"}

LOGO_SVG = '<svg width="56" height="48" viewBox="0 0 120 100" xmlns="http://w3.org"><path d="M12 28 L26 28 L38 74 L68 14 L74 17 L41 85 L31 85 L18 33 L12 33 Z" fill="#029CB1"/><text x="43" y="84" font-family="Georgia,serif" font-weight="bold" font-size="68" fill="#070533">dH</text><path d="M77 20 C83 20 86 25 84 31 C82 36 77 40 73 42 C76 37 77 33 76 30 C73 29 72 25 74 22 C75 20 76 20 77 20 Z" fill="#029CB1"/></svg>'

def tag(n, c, a=""):
    return f"<{n}{' '+a if a else ''}>{c}</{n}>"

def num(t):
    m = re.search(r"(\d+[.,]\d+|\d+)", str(t))
    return float(m.group(1).replace(",", ".")) if m else None

def lire_elec():
    r = requests.get(URL_ELEXYS, headers=HDR, timeout=15)
    r.raise_for_status()
    lignes = [t.strip() for t in BeautifulSoup(r.text, "html.parser").get_text("\n").split("\n") if t.strip()]
    res = {"year": [], "quarter": [], "month": []}
    for i, m in enumerate(lignes):
        if re.match(r"^(Cal-\d{2}|Q[1-4]-\d{2}|[A-Z][a-z]{2,3}-\d{2})$", m):
            v = lignes[i+1:i+8]
            if len(v) >= 3 and "€" in v[0]:
                it = {"p": m, "act": v[0], "val": num(v[0]), "vei": v[1], "var": v[2], "f5": f"{v[4]} - {v[3]}" if len(v)>4 else "-", "f1": f"{v[6]} - {v[5]}" if len(v)>6 else "-"}
                res["year" if m.startswith("Cal-") else "quarter" if m.startswith("Q") else "month"].append(it)
    return res

def lire_gaz():
    res = {}
    pays = {"EU": "Union Européenne", "BE": "Belgique", "DE": "Allemagne", "FR": "France", "NL": "Pays-Bas"}
    try:
        txt = BeautifulSoup(requests.get(URL_GIE, headers=HDR, timeout=15).text, "html.parser").get_text(" ", strip=True)
        for k, nom in pays.items():
            m = re.search(rf"\b{k}\b\s+([+-]?\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?\s*TWh)\s+stored\s+(\d+(?:\.\d+)?%)\s+full", txt)
            if m:
                res[k] = {"nom": nom, "tend": f"{m.group(1)}%", "vol": m.group(2), "pct": m.group(3), "num": float(m.group(3).replace("%", ""))}
    except Exception as e:
        print("GIE:", e)
    return res

def maj_histo(elec, gaz):
    now = datetime.now(ZoneInfo("Europe/Brussels"))
    dj, hs = now.strftime("%d/%m/%Y"), now.strftime("%H:%M")
    sess = "Matin" if now.hour < 13 else "Soir"
    hist = json.load(open(F_HIST, encoding="utf-8")) if os.path.exists(F_HIST) else []
    gp = lambda lst, n: next((x["act"] for x in lst if x["p"].lower() == n.lower()), "N/A")
    hist.insert(0, {"d": dj, "h": hs, "s": sess, "c27": gp(elec["year"], "Cal-27"), "q1": gp(elec["quarter"], "Q1-27"), "c28": gp(elec["year"], "Cal-28"), "c29": gp(elec["year"], "Cal-29"), "g": gaz.get("EU", {}).get("pct", "N/A")})
    hist = hist[:40]
    json.dump(hist, open(F_HIST, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return hist, dj, hs, sess

def tbl(ent, rows):
    return tag("table", tag("thead", tag("tr", "".join(tag("th", h) for h in ent))) + tag("tbody", "".join(tag("tr", "".join(tag("td", c) for c in r)) for r in rows)))

def executer():
    elec, gaz = lire_elec(), lire_gaz()
    hist, dj, hs, sess = maj_histo(elec, gaz)

    cartes = [tag("div", tag("div", f"{it['p']} • Belgian Power Base", "class='ct'") + tag("div", f"{it['act']} /MWh", "class='cp'") + tag("div", f"Veille : {it['vei']} | Var : {it['var']}", "class='cs'"), f"class='card' style='border-top-color:{'#029CB1' if i==0 else '#070533'}'") for i, it in enumerate(elec["year"][:3])]
    blocs_gaz = [tag("div", tag("div", tag("b", f"{gaz[k]['nom']} ({k})") + tag("span", gaz[k]["pct"], "class='gp'"), "class='gh'") + tag("div", tag("div", "", f"class='pf' style='width:{min(gaz[k]['num'],100)}%'"), "class='pb'") + tag("div", f"Stock : {gaz[k]['vol']} • Var : {gaz[k]['tend']}", "class='gm'"), "class='gi'") for k in ["EU", "BE", "DE", "FR", "NL"] if k in gaz]

    t_cal = tbl(["Contrat", "Cotation", "Veille", "Var. J/J", "Fourchette 5j", "Fourchette 1 an"], [[tag("b", x["p"]), tag("b", x["act"]), x["vei"], x["var"], x["f5"], x["f1"]] for x in elec["year"]])
    t_trim = tbl(["Trimestre", "Cotation", "Veille", "Var. J/J"], [[tag("b", x["p"]), tag("b", x["act"]), x["vei"], x["var"]] for x in elec["quarter"]])
    t_mois = tbl(["Mois", "Cotation", "Veille", "Var. J/J"], [[tag("b", x["p"]), tag("b", x["act"]), x["vei"], x["var"]] for x in elec["month"]])
    t_hist = tbl(["Date", "Session", "Cal-27", "Q1-27", "Cal-28", "Cal-29", "Stock Gaz EU"], [[f"{x['d']} ({x['h']})", x["s"], tag("b", x["c27"]), x["q1"], x["c28"], x["c29"], x["g"]] for x in hist])

    hr = list(reversed(hist))
    ci = elec["quarter"] + elec["month"]
    cfg1 = {"type": "line", "data": {"labels": [f"{x['d'][:5]} {x['s']}" for x in hr], "datasets": [
        {"label": "Cal-27", "data": [num(x["c27"]) for x in hr], "borderColor": "#029CB1", "backgroundColor": "#029CB1", "borderWidth": 3, "tension": 0.25},
        {"label": "Q1-27", "data": [num(x["q1"]) for x in hr], "borderColor": "#F59E0B", "backgroundColor": "#F59E0B", "borderWidth": 2, "borderDash": [5, 5], "tension": 0.25},
        {"label": "Cal-28", "data": [num(x["c28"]) for x in hr], "borderColor": "#070533", "backgroundColor": "#070533", "borderWidth": 2.5, "tension": 0.25},
        {"label": "Cal-29", "data": [num(x["c29"]) for x in hr], "borderColor": "#10B981", "backgroundColor": "#10B981", "borderWidth": 2.5, "tension": 0.25}
    ]}, "options": {"responsive": True, "plugins": {"legend": {"position": "bottom"}}}}
    cfg2 = {"type": "bar", "data": {"labels": [x["p"] for x in ci], "datasets": [{"label": "€/MWh", "data": [x["val"] for x in ci], "backgroundColor": ["#029CB1"]*len(elec["quarter"]) + ["#070533"]*len(elec["month"]), "borderRadius": 5}]}, "options": {"responsive": True, "plugins": {"legend": {"display": False}}}}
    js = f"new Chart(document.getElementById('c1'),{json.dumps(cfg1)});new Chart(document.getElementById('c2'),{json.dumps(cfg2)});"

    css = ":root{--c:#029CB1;--n:#070533;--bg:#F5F8FA;--w:#FFF;--bd:#E2E8F0}*{box-sizing:border-box;margin:0;padding:0}body{font-family:'Avenir','Helvetica Neue',Helvetica,Arial,sans-serif;background:var(--bg);color:var(--n);line-height:1.4;padding:20px}.wrap{max-width:1080px;margin:0 auto}header{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;background:var(--w);padding:18px 24px;border-radius:8px;border-left:6px solid var(--c);box-shadow:0 2px 8px rgba(7,5,51,.05);margin-bottom:20px;gap:12px}.hl{display:flex;align-items:center;gap:15px}h1{font-size:1.3rem}.sub{font-size:.88rem;color:var(--c);font-weight:600}.ts{text-align:right;font-size:.85rem;color:#4A5568}.grid3{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:16px;margin-bottom:20px}.card,.box{background:var(--w);padding:20px;border-radius:8px;box-shadow:0 2px 8px rgba(7,5,51,.05)}.card{border-top:4px solid var(--n)}.ct{font-size:.9rem;font-weight:600;color:#4A5568;margin-bottom:6px}.cp{font-size:1.85rem;font-weight:700}.cs{margin-top:6px;font-size:.86rem;color:#4A5568}.box{margin-bottom:20px}h2{font-size:1.08rem;margin-bottom:14px;padding-bottom:6px;border-bottom:2px solid var(--c);display:inline-block}.ggrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(185px,1fr));gap:14px}.gi{border:1px solid var(--bd);border-radius:6px;padding:12px;background:#FAFCFD}.gh{display:flex;justify-content:space-between;font-size:.9rem;margin-bottom:8px}.gp{font-weight:700;color:var(--c)}.pb{width:100%;height:8px;background:#E2E8F0;border-radius:4px;overflow:hidden;margin-bottom:8px}.pf{height:100%;background:linear-gradient(90deg,var(--n),var(--c))}.gm{font-size:.8rem;color:#555}table{width:100%;border-collapse:collapse;font-size:.9rem}th{background:var(--n);color:var(--w);text-align:left;padding:9px 12px}td{padding:8px 12px;border-bottom:1px solid var(--bd)}tr:hover td{background:#F0F8FA}.cols2{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:20px}footer{text-align:center;font-size:.8rem;color:#718096;margin-top:8px}"
    hdr = tag("header", tag("div", LOGO_SVG + tag("div", tag("h1", "Marchés Énergie — Futures Cal & Stocks Gaz EU") + tag("div", "Vents d'Houyet • Tableau de suivi interne", "class='sub'")), "class='hl'") + tag("div", f"Relevé : {dj} à {hs}<br>Session : {sess}", "class='ts'"))
    g_bloc = tag("div", tag("div", tag("h2", "Évolution des cotations (Historique)") + tag("canvas", "", "id='c1'"), "class='box'") + tag("div", tag("h2", "Courbe à terme : Trimestres (Cyan) & Mois (Bleu nuit)") + tag("canvas", "", "id='c2'"), "class='box'"), "class='cols2'")
    corps = hdr + tag("div", "".join(cartes), "class='grid3'") + tag("div", tag("h2", "Réserves de gaz naturel en Europe (GIE AGSI+)") + tag("div", "".join(blocs_gaz) or "Indisponible", "class='ggrid'"), "class='box'") + tag("div", tag("h2", "Futures Annuels — Belgian Power Base (Cal)") + t_cal, "class='box'") + tag("div", tag("div", tag("h2", "Futures Trimestriels (Quarters)") + t_trim, "class='box'") + tag("div", tag("h2", "Futures Mensuels (Months)") + t_mois, "class='box'"), "class='cols2'") + g_bloc + tag("div", tag("h2", "Historique des relevés (Matin / Soir)") + t_hist, "class='box'") + tag("footer", "Vents d'Houyet SC fs — Usage interne • Sources : ICE Endex / Elexys & GIE AGSI+")

    script_cdn = '<script src="https://jsdelivr.net"></script>'
    page = f"<!DOCTYPE html><html lang='fr'><head><meta charset='UTF-8'><meta name='viewport' content='width=device-width,initial-scale=1.0'><title>Marchés Énergie — Vents d'Houyet</title>{script_cdn}<style>{css}</style></head><body><div class='wrap'>{corps}</div><script>{js}</script></body></html>"
    open(F_HTML, "w", encoding="utf-8").write(page)
    print("OK:", dj, hs)

executer()


