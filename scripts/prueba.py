import re, time, requests
from bs4 import BeautifulSoup
S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36", "Accept-Language": "es-ES,es;q=0.9"})
B = "https://www.rfcf.es/pnfg/NPcd/"
for u in [B + "NFG_VisCompeticiones_Grupo?&cod_primaria=1000123&codequipo=1180&codgrupo=22595783",
          B + "NFG_CmpJornada?cod_primaria=1000120&CodGrupo=22595783&CodJornada=1&Sch_Tipo_Juego=",
          B + "NFG_VisClasificacion?cod_primaria=1000120&codgrupo=22595783"]:
    time.sleep(10)
    r = S.get(u, timeout=30)
    sp = BeautifulSoup(r.text, "lxml")
    t = re.sub(r"\s+", " ", (sp.find("main") or sp).get_text(" "))
    print("=====", u, r.status_code, len(r.text))
    print("TEXTO:", t[:700])
    hs = sorted({a["href"] for a in sp.find_all("a", href=True) if "NFG_" in a["href"] and ("rup" in a["href"] or "ompet" in a["href"])})
    for h in hs[:40]: print("  H", h)
