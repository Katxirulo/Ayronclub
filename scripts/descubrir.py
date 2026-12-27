"""Descubre los equipos del Ayron Club en la web de la RFCF y sus códigos de competición y grupo.
Parte de la jornada del Alevín B (grupo conocido), sigue los enlaces del Ayron (equipo -> club)
y guarda en data/descubrir.json lo que encuentra. Solo se ejecuta a mano."""
import json, re, time
from pathlib import Path
from urllib.parse import urljoin, urlparse, parse_qs
import requests
from bs4 import BeautifulSoup

BASE = "https://www.rfcf.es/pnfg/NPcd/"
INICIO = BASE + ("NFG_CmpJornada?cod_primaria=1000120&CodCompeticion=22595821&CodGrupo=22595822"
                 "&CodTemporada=22&CodJornada=9&Sch_Tipo_Juego=")
S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                  "Accept-Language": "es-ES,es;q=0.9"})
OUT = Path(__file__).resolve().parent.parent / "data" / "descubrir.json"

def get(url):
    time.sleep(6)
    r = S.get(url, timeout=30)
    print(f"GET {url} -> {r.status_code} {len(r.text)} bytes")
    return BeautifulSoup(r.text, "lxml")

def enlaces(soup, url):
    out = []
    for a in soup.find_all("a", href=True):
        h = a["href"]
        if h.startswith("javascript") or h.startswith("#"):
            m = re.search(r"['\"]([^'\"]*NFG_[^'\"]+)['\"]", h + " " + a.get("onclick", ""))
            if not m:
                continue
            h = m.group(1)
        out.append({"texto": re.sub(r"\s+", " ", a.get_text(" ", strip=True))[:120], "href": urljoin(url, h)})
    for el in soup.find_all(attrs={"onclick": True}):
        m = re.search(r"['\"]([^'\"]*NFG_[^'\"]+)['\"]", el["onclick"])
        if m:
            out.append({"texto": re.sub(r"\s+", " ", el.get_text(" ", strip=True))[:120], "href": urljoin(url, m.group(1))})
    return out

def es_ayron(e):
    return "AYRON" in e["texto"].upper() or "AYRON" in e["href"].upper()

resultado = {"paginas": []}
visitadas, cola = set(), [(INICIO, 0)]
while cola and len(visitadas) < 12:
    url, nivel = cola.pop(0)
    if url in visitadas:
        continue
    visitadas.add(url)
    try:
        soup = get(url)
    except Exception as ex:
        print("  error", ex); continue
    es = enlaces(soup, url)
    titulo = soup.title.get_text(strip=True) if soup.title else ""
    texto = re.sub(r"\s+", " ", (soup.find("main") or soup).get_text(" "))[:1500]
    tipos = sorted({urlparse(e["href"]).path.rsplit("/", 1)[-1] for e in es if "NFG_" in e["href"]})
    ay = [e for e in es if es_ayron(e)]
    comp = [e for e in es if "CodCompeticion" in e["href"] or "cod_competicion" in e["href"].lower()]
    resultado["paginas"].append({"url": url, "titulo": titulo, "tipos_enlace": tipos, "enlaces_ayron": ay,
                                 "enlaces_competicion": comp[:80], "texto": texto})
    print(f"  tipos de enlace: {tipos}")
    for e in ay[:20]:
        print(f"  AYRON: {e['texto']} -> {e['href']}")
    if nivel < 2:
        for e in ay:
            p = urlparse(e["href"]).path.rsplit("/", 1)[-1]
            if any(k in p for k in ("Equipo", "Club", "Clb", "Eqp")) and e["href"] not in visitadas:
                cola.append((e["href"], nivel + 1))
        if nivel == 1:
            for e in es:
                p = urlparse(e["href"]).path.rsplit("/", 1)[-1]
                if "Club" in p and e["href"] not in visitadas:
                    cola.append((e["href"], nivel + 1))

OUT.parent.mkdir(exist_ok=True)
OUT.write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
print("Guardado", OUT)
