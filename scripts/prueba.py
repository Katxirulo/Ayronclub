import re, time, requests
from collections import defaultdict
from bs4 import BeautifulSoup
S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36", "Accept-Language": "es-ES,es;q=0.9"})
B = "https://www.rfcf.es/pnfg/NPcd/"
for u in [B + "NFG_VisCompeticiones_Grupo?&cod_primaria=1000123&codequipo=6211972&codgrupo=22595822",
          B + "NFG_VisClasificacion?cod_primaria=1000120&codgrupo=22595822&codjornada=14",
          B + "NFG_VisClasificacion?cod_primaria=1000120&codcompeticion=22595821&codgrupo=22595822&codtemporada=22"]:
    time.sleep(12)
    r = S.get(u, timeout=30)
    sp = BeautifulSoup(r.text, "lxml")
    main = sp.find("main") or sp
    t = re.sub(r"\s+", " ", main.get_text(" "))
    print("=====", u, r.status_code, len(r.text))
    print("TEXTO:", t[:900])
    tipos = defaultdict(list)
    for a in main.find_all("a", href=True):
        h = a["href"]; m = re.search(r"(NFG_\w+)", h)
        if m and len(tipos[m.group(1)]) < 3: tipos[m.group(1)].append(h)
    for k, v in tipos.items(): print("  H", k, v)
    if "Grupo?" in u:
        fila = main.find("a", href=re.compile("CodActa|cod_acta", re.I))
        if fila:
            tr = fila.find_parent("tr"); print("  FILA HTML:", str(tr)[:1500])
