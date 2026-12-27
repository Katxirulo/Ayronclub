"""Descubre los equipos del Ayron Club en la RFCF y la competición y grupo de cada uno.
Lee la ficha del club, entra en cada equipo y en sus competiciones, y guarda data/equipos_rfcf.json.
Solo se ejecuta a mano (al empezar la temporada o si cambia algún equipo)."""
import json, re, time
from pathlib import Path
from urllib.parse import urljoin, urlparse, parse_qs
import requests
from bs4 import BeautifulSoup

BASE = "https://www.rfcf.es/pnfg/NPcd/"
CLUB = BASE + "NFG_VerClub?cod_primaria=1000118&codigo_club=1046"
S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                  "Accept-Language": "es-ES,es;q=0.9"})
OUT = Path(__file__).resolve().parent.parent / "data" / "equipos_rfcf.json"
limpio = lambda t: re.sub(r"\s+", " ", t or "").strip()

def get(url):
    for intento in range(3):
        time.sleep(10 if intento == 0 else 90)
        try:
            r = S.get(url, timeout=30)
            if r.status_code == 200 and len(r.text) > 5000:
                return BeautifulSoup(r.text, "lxml")
            print(f"  respuesta rara {r.status_code} {len(r.text)}")
        except requests.RequestException as e:
            print("  error", e)
    raise RuntimeError("no responde " + url)

def hrefs(soup, url):
    out = []
    for a in soup.find_all("a", href=True):
        h = a["href"]
        m = re.search(r"['\"]([^'\"]*NFG_[^'\"]+)['\"]", h) if h.startswith("javascript") else None
        out.append((limpio(a.get_text(" ")), urljoin(url, m.group(1) if m else h)))
    return out

def q(url):
    return {k.lower(): v[0] for k, v in parse_qs(urlparse(url).query).items()}

previos = {e["codigo_equipo"]: e for e in json.loads(OUT.read_text(encoding="utf-8"))} if OUT.exists() else {}
club = get(CLUB)
equipos = []
for texto, h in hrefs(club, CLUB):
    if "NFG_VisEquipos" in h and "AYRON" in texto.upper():
        cod = q(h).get("codigo_equipo")
        if cod and cod not in [e["codigo_equipo"] for e in equipos]:
            equipos.append(previos.get(cod) or {"nombre": texto, "codigo_equipo": cod, "url_equipo": h})
print(f"Equipos en la ficha del club: {len(equipos)}")

def guardar():
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(equipos, ensure_ascii=False, indent=2), encoding="utf-8")

for e in equipos:
    if e.get("CodCompeticion"):
        print(f"{e['nombre']} | {e['categoria']} | ya descubierto: {e['CodCompeticion']} / {e['CodGrupo']}")
        continue
    try:
        if not e.get("url_competiciones"):
            sp = get(e["url_equipo"])
            txt = limpio((sp.find("main") or sp).get_text(" "))
            m = re.search(r"Categor[ií]a:\s*(.+?)\s+(?:Ficha de Competici|Correspondencia|Equipaci)", txt)
            e["categoria"] = m.group(1) if m else e.get("categoria", "")
            comp = [h for t, h in hrefs(sp, e["url_equipo"]) if "VisCompeticiones_Equipo" in h]
            if not comp:
                print(f"{e['nombre']} | {e['categoria']} | sin enlace de competiciones"); guardar(); continue
            e["url_competiciones"] = comp[0]; guardar()
        if not e.get("url_grupo"):
            sc = get(e["url_competiciones"])
            grupos = {}
            for t, h in hrefs(sc, e["url_competiciones"]):
                g = q(h).get("codgrupo")
                if g and g.isdigit():
                    grupos[int(g)] = (t, h)
            if not grupos:
                print(f"{e['nombre']} | {e['categoria']} | sin grupos"); guardar(); continue
            g = max(grupos)                      # el grupo más reciente es el de esta temporada
            e["CodGrupo"], e["url_grupo"], e["texto_grupo"] = str(g), grupos[g][1], grupos[g][0]
            print(f"  enlace del grupo: {grupos[g][0]} -> {grupos[g][1]}")
            p0 = q(grupos[g][1])
            if p0.get("codcompeticion"):
                e["CodCompeticion"], e["CodTemporada"] = p0["codcompeticion"], p0.get("codtemporada", "")
            guardar()
        if not e.get("CodCompeticion"):
            sg = get(e["url_grupo"])
            for t, h in hrefs(sg, e["url_grupo"]):
                p = q(h)
                if p.get("codgrupo") == e["CodGrupo"] and p.get("codcompeticion"):
                    e["CodCompeticion"], e["CodTemporada"] = p["codcompeticion"], p.get("codtemporada", "")
                    break
        print(f"{e['nombre']} | {e['categoria']} | comp {e.get('CodCompeticion')} grupo {e.get('CodGrupo')} | {e.get('texto_grupo','')}")
    except RuntimeError as ex:
        print("CORTADO:", ex); guardar(); break
    guardar()
guardar()
print("Guardado", OUT)
