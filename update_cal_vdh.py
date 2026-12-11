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
LOGO_HTML = '<img src="logo_vdh.png" alt="Vents d\'Houyet" style="height:54px;width:auto;">'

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
    pal = ["#029CB1", "#FF6B00", "#7C3AED", "#059669", "#E11D48", "#2563EB", "#D97706", "#0D9488"]

    # Graphique 1 : Courbes SVG d'évolution historique
    series = [
        ("Cal-27", "#029CB1", [num(x["c27"]) for x in hr]),
        ("Q1-27", "#FF6B00", [num(x["q1"]) for x in hr]),
        ("Cal-28", "#7C3AED", [num(x["c28"]) for x in hr]),
        ("Cal-29", "#059669", [num(x["c29"]) for x in hr]),
    ]
    tous_pts = [v for _, _, vals in series for v in vals if v is not None] or [80, 200]
    ymin, ymax = min(tous_pts) * 0.95, max(tous_pts) * 1.05
    span = (ymax - ymin) or 1
    n_pts = max(len(hr), 1)
    svg1_elems = []
    for k in range(4):
        y_g = 20 + k * 55
        val_g = ymax - k * (span / 3)
        svg1_elems.append(f'<line x1="48" y1="{y_g}" x2="460" y2="{y_g}" stroke="#E2E8F0" stroke-dasharray="3,3"/>')
        svg1_elems.append(f'<text x="42" y="{y_g+4}" font-size="10" text-anchor="end" fill="#64748B">{val_g:.0f}€</text>')
    for idx, x in enumerate(hr):
        xp = 65 + (idx * 380 / max(n_pts - 1, 1)) if n_pts > 1 else 255
        svg1_elems.append(f'<text x="{xp:.1f}" y="205" font-size="10" text-anchor="middle" fill="#475569">{x["d"][:5]} {x["s"][0]}</text>')
    for nom_s, col_s, vals_s in series:
        coords = []
        for idx, val in enumerate(vals_s):
            if val is None:
                continue
            xp = 65 + (idx * 380 / max(n_pts - 1, 1)) if n_pts > 1 else 255
            yp = 185 - ((val - ymin) / span) * 165
            coords.append(f"{xp:.1f},{yp:.1f}")
            svg1_elems.append(f'<circle cx="{xp:.1f}" cy="{yp:.1f}" r="4.5" fill="{col_s}"/>')
            if n_pts <= 6:
                svg1_elems.append(f'<text x="{xp:.1f}" y="{yp-8:.1f}" font-size="10" font-weight="bold" text-anchor="middle" fill="{col_s}">{val:.1f}</text>')
        if len(coords) > 1:
            svg1_elems.append(f'<polyline fill="none" stroke="{col_s}" stroke-width="2.5" points="{" ".join(coords)}"/>')
    leg1 = "".join(f'<span style="display:inline-flex;align-items:center;gap:5px;margin-right:14px;font-size:12px;font-weight:600;color:{c}"><span style="width:12px;height:12px;border-radius:50%;background:{c};display:inline-block"></span>{n}</span>' for n, c, _ in series)
    svg_hist = f'<svg viewBox="0 0 480 220" style="width:100%;height:auto">{"".join(svg1_elems)}</svg><div style="margin-top:8px;text-align:center">{leg1}</div>'

    # Graphique 2 : Barres SVG Trimestres & Mois
    ci = elec["quarter"] + elec["month"]
    max_b = max([x["val"] for x in ci if x["val"]] or (1,)) * 1.12

    svg2_elems = []
    bw = 380 / max(len(ci), 1)
    for idx, it in enumerate(ci):
        val = it["val"] or 0
        col_b = pal[idx % len(pal)]
        bh = (val / max_b) * 160
        xb = 55 + idx * bw + bw * 0.15
        yb = 185 - bh
        w_bar = bw * 0.7
        svg2_elems.append(f'<rect x="{xb:.1f}" y="{yb:.1f}" width="{w_bar:.1f}" height="{bh:.1f}" rx="4" fill="{col_b}"/>')
        svg2_elems.append(f'<text x="{xb + w_bar/2:.1f}" y="{yb - 5:.1f}" font-size="10" font-weight="bold" text-anchor="middle" fill="{col_b}">{val:.1f}</text>')
        svg2_elems.append(f'<text x="{xb + w_bar/2:.1f}" y="203" font-size="10" font-weight="600" text-anchor="middle" fill="#070533">{it["p"]}</text>')
    svg_courbe = f'<svg viewBox="0 0 480 220" style="width:100%;height:auto">{"".join(svg2_elems)}</svg>'

    css = ":root{--c:#029CB1;--n:#070533;--bg:#F5F8FA;--w:#FFF;--bd:#E2E8F0}*{box-sizing:border-box;margin:0;padding:0}body{font-family:'Avenir','Helvetica Neue',Helvetica,Arial,sans-serif;background:var(--bg);color:var(--n);line-height:1.4;padding:20px}.wrap{max-width:1080px;margin:0 auto}header{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;background:var(--w);padding:18px 24px;border-radius:8px;border-left:6px solid var(--c);box-shadow:0 2px 8px rgba(7,5,51,.05);margin-bottom:20px;gap:12px}.hl{display:flex;align-items:center;gap:15px}h1{font-size:1.3rem}.sub{font-size:.88rem;color:var(--c);font-weight:600}.ts{text-align:right;font-size:.85rem;color:#4A5568}.grid3{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:16px;margin-bottom:20px}.card,.box{background:var(--w);padding:20px;border-radius:8px;box-shadow:0 2px 8px rgba(7,5,51,.05)}.card{border-top:4px solid var(--n)}.ct{font-size:.9rem;font-weight:600;color:#4A5568;margin-bottom:6px}.cp{font-size:1.85rem;font-weight:700}.cs{margin-top:6px;font-size:.86rem;color:#4A5568}.box{margin-bottom:20px}h2{font-size:1.08rem;margin-bottom:14px;padding-bottom:6px;border-bottom:2px solid var(--c);display:inline-block}.ggrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(185px,1fr));gap:14px}.gi{border:1px solid var(--bd);border-radius:6px;padding:12px;background:#FAFCFD}.gh{display:flex;justify-content:space-between;font-size:.9rem;margin-bottom:8px}.gp{font-weight:700;color:var(--c)}.pb{width:100%;height:8px;background:#E2E8F0;border-radius:4px;overflow:hidden;margin-bottom:8px}.pf{height:100%;background:linear-gradient(90deg,var(--n),var(--c))}.gm{font-size:.8rem;color:#555}table{width:100%;border-collapse:collapse;font-size:.9rem}th{background:var(--n);color:var(--w);text-align:left;padding:9px 12px}td{padding:8px 12px;border-bottom:1px solid var(--bd)}tr:hover td{background:#F0F8FA}.cols2{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:20px}footer{text-align:center;font-size:.8rem;color:#718096;margin-top:8px}"
    hdr = tag("header", tag("div", LOGO_HTML + tag("div", tag("h1", "Marchés Énergie — Futures Cal & Stocks Gaz EU") + tag("div", "Vents d'Houyet • Tableau de suivi interne", "class='sub'")), "class='hl'") + tag("div", f"Relevé : {dj} à {hs}<br>Session : {sess}", "class='ts'"))
    g_bloc = tag("div", tag("div", tag("h2", "Évolution des cotations (Historique)") + svg_hist, "class='box'") + tag("div", tag("h2", "Cotations Trimestrielles & Mensuelles (€/MWh)") + svg_courbe, "class='box'"), "class='cols2'")
    corps = hdr + tag("div", "".join(cartes), "class='grid3'") + tag("div", tag("h2", "Réserves de gaz naturel en Europe (GIE AGSI+)") + tag("div", "".join(blocs_gaz) or "Indisponible", "class='ggrid'"), "class='box'") + tag("div", tag("h2", "Futures Annuels — Belgian Power Base (Cal)") + t_cal, "class='box'") + tag("div", tag("div", tag("h2", "Futures Trimestriels (Quarters)") + t_trim, "class='box'") + tag("div", tag("h2", "Futures Mensuels (Months)") + t_mois, "class='box'"), "class='cols2'") + g_bloc + tag("div", tag("h2", "Historique des relevés (Matin / Soir)") + t_hist, "class='box'") + tag("footer", "Vents d'Houyet SC fs — Usage interne • Sources : ICE Endex / Elexys & GIE AGSI+")

    page = f"<!DOCTYPE html><html lang='fr'><head><meta charset='UTF-8'><meta name='viewport' content='width=device-width,initial-scale=1.0'><title>Marchés Énergie — Vents d'Houyet</title><style>{css}</style></head><body><div class='wrap'>{corps}</div></body></html>"
    open(F_HTML, "w", encoding="utf-8").write(page)
    print("OK:", dj, hs)

executer()

