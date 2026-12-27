import re, time, requests
from bs4 import BeautifulSoup
S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36", "Accept-Language": "es-ES,es;q=0.9"})
time.sleep(5)
u = "https://www.rfcf.es/pnfg/NPcd/NFG_LstCompeticiones_Vis?cod_primaria=1000123"
r = S.get(u, timeout=30); sp = BeautifulSoup(r.text, "lxml")
print("=====", r.status_code, len(r.text))
for s in sp.find_all("select"):
    print("SELECT", s.get("name"), s.get("id"))
    for o in s.find_all("option"):
        print("  OPT", o.get("value"), "|", o.get_text(strip=True))
for sc in sp.find_all("script"):
    t = sc.get_text()
    if "rupo" in t or "ompeticion" in t:
        print("SCRIPT", re.sub(r"\s+", " ", t)[:1500])
