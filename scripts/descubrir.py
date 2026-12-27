"""Descubre el grupo de esta temporada de cada equipo del Ayron Club en la RFCF y rellena equipos.json.
Se ejecuta a mano al empezar la temporada. Es reanudable: si la federación corta, se sigue donde se quedó."""
import json, re, time
from pathlib import Path
from urllib.parse import urljoin, urlparse, parse_qs
import requests
from bs4 import BeautifulSoup

B = "https://www.rfcf.es/pnfg/NPcd/"
TEMPORADA = "22"
RAIZ = Path(__file__).resolve().parent.parent
FICHERO = RAIZ / "equipos.json"
S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                  "Accept-Language": "es-ES,es;q=0.9"})

def get(url):
    for espera in (10, 90, 180):
        time.sleep(espera)
        try:
            r = S.get(url, timeout=30)
            if r.status_code == 200 and len(r.text) > 5000:
                return BeautifulSoup(r.text, "lxml")
            print(f"  respuesta vacía ({len(r.text)} bytes), se espera")
        except requests.RequestException as e:
            print("  error", e)
    return None

def q(h):
    return {k.lower(): v[0] for k, v in parse_qs(urlparse(h).query).items()}

equipos = json.loads(FICHERO.read_text(encoding="utf-8"))
pend = [e for e in equipos if not e.get("CodGrupo")]
print(f"Pendientes: {len(pend)} de {len(equipos)}")
for e in pend:
    url = f"{B}NFG_VisCompeticiones_Equipo?cod_primaria=1000123&codequipo={e['codigo_equipo']}&codtemporada={TEMPORADA}"
    sp = get(url)
    if sp is None:
        print("La federación ha dejado de responder; se sigue en la próxima ejecución."); break
    grupos = {}
    for a in sp.find_all("a", href=True):
        g = q(a["href"]).get("codgrupo")
        if g and g.isdigit():
            grupos[int(g)] = a["href"]
    if grupos:
        e["CodGrupo"] = str(max(grupos))
    print(f"{e['categoria']} ({e['equipo']}): grupo {e.get('CodGrupo')}")
    FICHERO.write_text(json.dumps(equipos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("Quedan sin grupo:", [e["categoria"] for e in equipos if not e.get("CodGrupo")])
