"""Guarda unas páginas de ejemplo de la federación para desarrollar los lectores (uso puntual)."""
import time, requests
from pathlib import Path
S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36", "Accept-Language": "es-ES,es;q=0.9"})
B = "https://www.rfcf.es/pnfg/NPcd/"
D = Path(__file__).resolve().parent.parent / "muestras"; D.mkdir(exist_ok=True)
for nombre, u in [
    ("ficha.html", B + "NFG_VisCompeticiones_Grupo?cod_primaria=1000123&codequipo=1180&codgrupo=22595783"),
    ("clasificacion.html", B + "NFG_VisClasificacion?cod_primaria=1000120&codcompeticion=22595782&codgrupo=22595783&codtemporada=22"),
    ("jornada.html", B + "NFG_CmpJornada?cod_primaria=1000120&CodCompeticion=22595782&CodGrupo=22595783&CodTemporada=22&CodJornada=15&Sch_Tipo_Juego="),
]:
    time.sleep(10)
    r = S.get(u, timeout=30)
    print(nombre, r.status_code, len(r.text))
    (D / nombre).write_text(r.text, encoding="utf-8")
