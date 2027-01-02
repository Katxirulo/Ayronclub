"""Actualiza el dashboard del Ayron Club con los datos de la Real Federación Cántabra de Fútbol.

La federación corta si se le piden más de unas 10 páginas seguidas, así que cada ejecución hace como
mucho MAX_PETICIONES y elige las más urgentes (partidos que acaban de terminar, actas pendientes...).
cron-job.org lanza el workflow cada 15 minutos, así que en unas pocas pasadas se completa todo.

Por cada equipo se usan cuatro páginas:
  - ficha de grupo: calendario completo del equipo con fechas, horas y resultados, y su posición
  - página de la jornada: campo, hora, estado y código del acta del partido del Ayron
  - acta del partido: goleadores
  - clasificación del grupo
Todo se guarda en data/club.json, que es lo que lee la página.
"""
import json
import re
import time
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

RAIZ = Path(__file__).resolve().parent.parent
FICHERO_EQUIPOS = RAIZ / "equipos.json"
FICHERO_DATOS = RAIZ / "data" / "club.json"
B = "https://www.rfcf.es/pnfg/NPcd/"
TEMPORADA = "22"
MADRID = ZoneInfo("Europe/Madrid")

MAX_PETICIONES = 8          # por ejecución (la federación corta hacia la petición 11)
PAUSA = 9                   # segundos entre peticiones
# Duración aproximada de cada partido, para saber cuándo pedir el acta
DURACION = {"F11": 100, "F8": 60, "Sala": 50}

S = requests.Session()
S.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "es-ES,es;q=0.9",
})


class Bloqueado(Exception):
    pass


peticiones = 0


def descargar(url, valida, motivo):
    """Una petición, con pausa. Si la federación responde vacío (ha cortado), se para la ejecución."""
    global peticiones
    if peticiones >= MAX_PETICIONES:
        raise Bloqueado("límite de peticiones de esta ejecución")
    peticiones += 1
    time.sleep(PAUSA)
    try:
        r = S.get(url, timeout=30)
    except requests.RequestException as e:
        raise Bloqueado(f"{motivo}: error de red {e}")
    if r.status_code != 200 or len(r.text) < 3000:
        raise Bloqueado(f"{motivo}: la federación ha respondido {r.status_code} con {len(r.text)} bytes")
    soup = BeautifulSoup(r.text, "lxml")
    if not valida(soup):
        print(f"  ({motivo}: la página no tiene lo esperado)")
        return None
    return soup


# ---------------------------------------------------------------------------- utilidades
def limpio(t):
    return re.sub(r"\s+", " ", t or "").strip()


def norm(t):
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().upper()
    t = t.replace("'", '"').replace("“", '"').replace("”", '"')
    return limpio(t)


def es_nuestro(nombre, equipo):
    """'AYRON CLUB "B"' es nuestro equipo "B"; 'AYRON CLUB' (sin letra) es el senior o veteranos."""
    return norm(nombre) == norm(equipo)


def q(h):
    return {k.lower(): v[0] for k, v in parse_qs(urlparse(h).query).items()}


def fecha_iso(t):
    m = re.search(r"\b(\d{1,2})[-/](\d{1,2})[-/](\d{4})\b", t or "")
    return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}" if m else ""


def hora_txt(t):
    m = re.search(r"\b([01]?\d|2[0-3])[:.]([0-5]\d)\b", t or "")
    return f"{int(m.group(1)):02d}:{m.group(2)}" if m else ""


def inicio(p):
    if not p.get("fecha"):
        return None
    try:
        return datetime.strptime(p["fecha"] + " " + (p.get("hora") or "12:00"), "%Y-%m-%d %H:%M").replace(tzinfo=MADRID)
    except ValueError:
        return None


def ahora():
    return datetime.now(MADRID)


def hace(ts, **kw):
    """True si la marca de tiempo ts (ISO) es más antigua que el intervalo, o no existe."""
    if not ts:
        return True
    return ahora() - datetime.fromisoformat(ts) > timedelta(**kw)


def marca():
    return ahora().isoformat(timespec="seconds")


def cuadrar(p):
    """Da el acta por buena solo si hay resultado oficial y sus goles coinciden con él.
    La federación publica el acta con alineaciones antes de apuntar los goles: si no cuadra, se volverá a leer."""
    goles = p.get("goles")
    if goles is None:
        return
    antes = p.get("acta_ok")
    cuenta = [sum(1 for g in goles if g["lado"] == x) for x in "LV"]
    p["acta_ok"] = p.get("gl") is not None and all(g["lado"] for g in goles) and cuenta == [p["gl"], p["gv"]]
    if p["acta_ok"]:
        return
    if antes:                                # se había dado por buena: se vuelve a pedir cuanto antes
        p.pop("visto_acta", None)
    if not goles:                            # acta sin goles apuntados: no es un 0-0
        for k in ("goles", "gl_acta", "gv_acta"):
            p.pop(k, None)


def reprogramado(p):
    """El partido aplazado ya tiene fecha nueva. La federación deja puesto el aviso de la suspensión
    anterior, así que se guarda ese texto en susp_nota para no volver a tomarlo por un aplazamiento."""
    if p.get("estado") == "aplazado" and p.get("nota"):
        p["susp_nota"] = p["nota"]
    p.pop("estado", None); p.pop("nota", None)


# ---------------------------------------------------------------------------- lectores
def leer_grupo(eq, d):
    """Busca el grupo de esta temporada del equipo (solo si falta en equipos.json)."""
    url = f"{B}NFG_VisCompeticiones_Equipo?cod_primaria=1000123&codequipo={eq['codigo_equipo']}&codtemporada={TEMPORADA}"
    d["visto_grupo"] = marca()
    soup = descargar(url, lambda s: True, f"grupo {eq['categoria']}")
    grupos = [int(q(a["href"])["codgrupo"]) for a in soup.find_all("a", href=True)
              if q(a["href"]).get("codgrupo", "").isdigit()] if soup else []
    if grupos:
        eq["CodGrupo"] = str(max(grupos))
        print(f"  {eq['categoria']} {eq['equipo']}: grupo {eq['CodGrupo']}")
        return True
    return False


def leer_ficha(eq, d):
    """Calendario completo del equipo y su fila de la clasificación."""
    url = f"{B}NFG_VisCompeticiones_Grupo?cod_primaria=1000123&codequipo={eq['codigo_equipo']}&codgrupo={eq['CodGrupo']}"
    soup = descargar(url, lambda s: len((s.find("main") or s).find_all("table")) >= 2, f"ficha {eq['categoria']}")
    if soup is None:
        return
    main = soup.find("main") or soup
    tablas = main.find_all("table")
    fila = [limpio(c.get_text(" ")) for c in tablas[0].find_all("tr")[-1].find_all(["td", "th"])]
    if len(fila) >= 12 and fila[0].isdigit():
        d["posicion"], d["puntos"], d["jugados"] = int(fila[0]), int(fila[2]), int(fila[3])
    previos = {p["j"]: p for p in d.get("partidos", [])}
    partidos = []
    for tr in tablas[1].find_all("tr")[1:]:
        tds = tr.find_all("td")
        if len(tds) < 3 or not limpio(tds[0].get_text()).isdigit():
            continue
        j = int(limpio(tds[0].get_text()))
        h5 = [limpio(h.get_text(" ")) for h in tds[1].find_all("h5")]
        if len(h5) < 2:
            continue
        local, visitante = h5[0], h5[1]
        cuando = h5[2] if len(h5) > 2 else ""
        p = dict(previos.get(j, {}))
        cambio_dia = p.get("fecha") and fecha_iso(cuando) and p["fecha"] != fecha_iso(cuando)
        p.update({"j": j, "local": local, "visitante": visitante, "casa": es_nuestro(local, eq["equipo"]),
                  "fecha": fecha_iso(cuando) or p.get("fecha", "")})
        if hora_txt(cuando) or cambio_dia:
            p["hora"] = hora_txt(cuando)
        if cambio_dia:                       # aplazado a otro día: campo y acta se vuelven a mirar
            reprogramado(p)
            for k in ("campo", "acta", "visto_jornada", "estado", "nota", "goles", "acta_ok", "gl_acta", "gv_acta"):
                p.pop(k, None)
        bs = [limpio(b.get_text()) for b in tds[2].find_all("b")]
        if len(bs) >= 2 and bs[0].isdigit() and bs[1].isdigit():
            gl, gv = int(bs[0]), int(bs[1])
            if (p.get("gl"), p.get("gv")) != (gl, gv):
                d["resultado_nuevo"] = True
            p["gl"], p["gv"] = gl, gv
        else:
            p.pop("gl", None); p.pop("gv", None)
        cuadrar(p)
        partidos.append(p)
    if partidos:
        d["partidos"] = partidos
    d["visto_ficha"] = marca()
    print(f"  ficha {eq['categoria']} {eq['equipo']}: {len(partidos)} partidos, {d.get('posicion')}º con {d.get('puntos')} puntos")


def leer_jornada(eq, d, p):
    """Campo, hora, estado y código de acta del partido del Ayron en esa jornada."""
    url = (f"{B}NFG_CmpJornada?cod_primaria=1000120&CodCompeticion={eq['CodCompeticion']}&CodGrupo={eq['CodGrupo']}"
           f"&CodTemporada={TEMPORADA}&CodJornada={p['j']}&Sch_Tipo_Juego=")
    soup = descargar(url, lambda s: re.search(r"Jornada\s+\d+", s.get_text(" ")) is not None,
                     f"jornada {p['j']} {eq['categoria']}")
    p["visto_jornada"] = marca()
    if soup is None:
        return
    main = soup.find("main") or soup
    for sp in main.select("span.horario"):
        fila = sp.find_parent("tr")
        if not fila:
            continue
        nombres = [limpio(a.get_text(" ")) for a in fila.find_all("a", href=re.compile("NFG_VisEquipos"))]
        if len(nombres) < 2 or not any(es_nuestro(n, eq["equipo"]) for n in nombres[:2]):
            continue
        tabla = fila.find_parent("table")
        escudos = [img.get("src", "") for img in fila.select("img.escudo_widget2")]
        if len(escudos) >= 2:
            p["escudo_local"], p["escudo_visitante"] = escudos[0], escudos[1]
        horarios = [limpio(x.get_text()) for x in fila.select("span.horario")]
        f = next((fecha_iso(x) for x in horarios if fecha_iso(x)), "")
        h = next((hora_txt(x) for x in horarios if hora_txt(x) and not fecha_iso(x)), "")
        empezado = inicio(p) is not None and inicio(p) <= ahora()
        if f and (not empezado or f != p.get("fecha")):   # una vez empezado no se toca la hora (la federación la cambia)
            if p.get("fecha") and f != p["fecha"]:
                reprogramado(p)
            p["fecha"] = f
            if h:
                p["hora"] = h
        campo = tabla.find("a", href=re.compile("NFG_VisCampos")) if tabla else None
        if campo:
            p["campo"] = limpio(campo.get_text(" "))
        a = (tabla or fila).find("a", href=re.compile(r"CodActa=\d+", re.I))
        if a:
            p["acta"] = re.search(r"CodActa=(\d+)", a["href"], re.I).group(1)
        txt = norm((tabla or fila).get_text(" "))
        aviso = (tabla or fila).find(attrs={"onmouseover": re.compile("showhint")})
        nota = limpio(re.sub(r"^showhint\('|',\s*this\)$", "", aviso["onmouseover"])) if aviso else ""
        if re.search(r"EN JUEGO|DESCANSO|DIRECTO", txt):
            p["estado"] = "en_juego"
        elif nota and nota == p.get("susp_nota"):       # aviso antiguo: ya tiene fecha nueva
            p.pop("estado", None); p.pop("nota", None)
            m = re.search(r"\w*(APLAZAD|SUSPENDID)\w*", txt)
            print(f"  (aviso de suspensión antiguo; en el texto: {m.group(0) if m else 'nada'})")
        elif re.search(r"APLAZAD|SUSPENDID", txt) or (aviso and re.search(r"SUSPEN|APLAZ", norm(aviso["onmouseover"]))):
            p["estado"] = "aplazado"
            if nota:
                p["nota"] = nota
        else:
            p.pop("estado", None)
        print(f"  jornada {p['j']} {eq['categoria']}: {p.get('fecha')} {p.get('hora', '')} {p.get('campo', '')} acta {p.get('acta', '-')} {p.get('estado', '')}")
        return
    print(f"  jornada {p['j']} {eq['categoria']}: no aparece el partido del Ayron")


def leer_acta(eq, p):
    """Goleadores del partido (los de propia puerta cuentan para el rival)."""
    url = f"{B}NFG_CmpPartido?cod_primaria=1000120&CodActa={p['acta']}&cod_acta={p['acta']}"
    soup = descargar(url, lambda s: s.select_one(".font_widgetL") is not None, f"acta {p['acta']}")
    p["visto_acta"] = marca()
    if soup is None:
        return
    main = soup.find("main") or soup
    jugadores = {"L": set(), "V": set()}
    lado_bloques = []
    for bloque in main.select("div.dashboard-stat"):
        if not bloque.select_one(".visual i.fa-users"):
            continue
        titulo = limpio(bloque.select_one(".number").get_text() if bloque.select_one(".number") else "")
        lado = "L" if norm(titulo) == norm(p["local"]) else "V" if norm(titulo) == norm(p["visitante"]) else None
        if lado is None:
            lado = "L" if not lado_bloques else "V"
        lado_bloques.append(lado)
        for tabla in bloque.find_all("table"):
            for tr in tabla.find_all("tr"):
                tds = tr.find_all("td")
                if len(tds) >= 2:
                    jugadores[lado].add(limpio(tds[1].get_text()))
    titulares = sum(len(v) for v in jugadores.values())
    goles = []
    bloque_goles = next((b for b in main.select("div.dashboard-stat")
                         if limpio(b.select_one(".number").get_text() if b.select_one(".number") else "") == "Goles"), None)
    if bloque_goles:
        for tr in bloque_goles.select("table tr"):
            celda = tr.select_one("td.font_responsive")
            icono = tr.select_one("a.lgol, a[title]")
            if not celda or not icono:
                continue
            minuto = celda.select_one(".font-blue")
            mn = re.sub(r"\D", "", minuto.get_text()) if minuto else ""
            if minuto:
                minuto.extract()
            jugador = limpio(celda.get_text())
            titulo = norm(icono.get("title", ""))
            estilo = icono.find("i").get("style", "") if icono.find("i") else ""
            tipo = "propia" if ("PROPIA" in titulo or "red" in estilo) else "penalti" if "PENALTI" in titulo else "normal"
            lado = "L" if jugador in jugadores["L"] else "V" if jugador in jugadores["V"] else None
            if tipo == "propia" and lado:
                lado = "V" if lado == "L" else "L"
            goles.append({"min": int(mn) if mn else None, "jugador": jugador, "lado": lado, "tipo": tipo})
    if titulares == 0:
        print(f"  acta {p['acta']}: aún sin alineaciones")
        return
    p["goles"] = goles
    if p.get("estado") == "aplazado":       # si hay acta con alineaciones, el partido se ha jugado
        p.pop("estado", None); p.pop("nota", None)
    cuenta = [sum(1 for g in goles if g["lado"] == "L"), sum(1 for g in goles if g["lado"] == "V")]
    if p.get("gl") is None and all(g["lado"] for g in goles):
        p["gl_acta"], p["gv_acta"] = cuenta
    cuadrar(p)
    print(f"  acta {p['acta']} {eq['categoria']}: {len(goles)} goles {cuenta} {'(cuadra)' if p['acta_ok'] else '(pendiente de cuadrar)'}")


def leer_clasificacion(eq, d):
    url = (f"{B}NFG_VisClasificacion?cod_primaria=1000120&codcompeticion={eq['CodCompeticion']}"
           f"&codgrupo={eq['CodGrupo']}&codtemporada={TEMPORADA}")
    soup = descargar(url, lambda s: len((s.find("main") or s).find_all("table")) >= 1, f"clasificación {eq['categoria']}")
    d["visto_clasificacion"] = marca()
    d.pop("resultado_nuevo", None)
    if soup is None:
        return
    main = soup.find("main") or soup
    goles = {}
    filas = []
    for tabla in main.find_all("table"):
        for tr in tabla.find_all("tr"):
            tds = tr.find_all("td")
            c = [limpio(x.get_text(" ")) for x in tds]
            if len(c) >= 16 and c[1].isdigit():                       # tabla completa (casa/fuera/goles)
                goles[norm(c[2])] = (int(c[12] or 0), int(c[13] or 0))
            elif len(c) >= 9 and c[1].isdigit() and c[3].isdigit():   # tabla resumida
                color = (tds[0].get("style") or "").lower()
                zona = "asc" if re.search(r"#(5fcb5b|04b431|00ff00|008000)", color) else \
                       "desc" if re.search(r"#(f[0-9a-f]{5}|e[0-9a-f]{5}|ff0000)", color) and "fff" not in color else ""
                filas.append({"pos": int(c[1]), "equipo": c[2], "pts": int(c[3]), "pj": int(c[4] or 0),
                              "g": int(c[5] or 0), "e": int(c[6] or 0), "p": int(c[7] or 0),
                              "ultimos": c[8].split(), "zona": zona})
    for f in filas:
        f["gf"], f["gc"] = goles.get(norm(f["equipo"]), (None, None))
    m = re.search(r"(\d+)\s*ascensos?", main.get_text(" "))
    n = re.search(r"(\d+)\s*descensos?", main.get_text(" "))
    if filas:
        d["clasificacion"] = {"filas": filas, "ascensos": int(m.group(1)) if m else None,
                              "descensos": int(n.group(1)) if n else None}
    print(f"  clasificación {eq['categoria']}: {len(filas)} equipos")


# ---------------------------------------------------------------------------- qué toca hacer
def refresco_clasificacion(partidos):
    """Cada cuánto releer la clasificación. Los resultados de los rivales también la cambian, así que en
    fin de semana, o si el Ayron juega ayer/hoy/mañana, se relee cada 90 minutos; el resto, una vez al día."""
    hoy = ahora().date()
    jornada = hoy.weekday() >= 5 or any(
        inicio(p) is not None and abs((inicio(p).date() - hoy).days) <= 1 for p in partidos)
    return {"minutes": 90} if jornada and ahora().hour >= 10 else {"hours": 24}


def tareas(equipos, datos):
    """Lista de (prioridad, descripción, función) ordenada: lo más urgente primero."""
    t = []
    hoy = ahora().date()
    for eq in equipos:
        cod = eq["codigo_equipo"]
        d = datos.setdefault(cod, {})
        if not eq.get("CodGrupo"):
            if hace(d.get("visto_grupo"), hours=6):
                t.append((50, f"grupo {eq['categoria']}", lambda eq=eq, d=d: leer_grupo(eq, d)))
            continue
        dur = timedelta(minutes=DURACION.get(eq.get("modalidad"), 90))
        partidos = d.get("partidos", [])
        if not partidos:
            t.append((5, f"ficha {eq['categoria']}", lambda eq=eq, d=d: leer_ficha(eq, d)))
            continue
        for p in partidos:
            ini = inicio(p)
            if ini is None:
                continue
            fin = ini + dur
            dias = (ini.date() - hoy).days
            # 1) partido terminado hoy/ayer sin resultado en la ficha
            if p.get("gl") is None and ahora() > fin and ahora() - fin < timedelta(days=3) \
                    and hace(d.get("visto_ficha"), minutes=120 if p.get("estado") == "aplazado" else 25):
                t.append((1, f"ficha (resultado) {eq['categoria']}", lambda eq=eq, d=d: leer_ficha(eq, d)))
            # 2) acta (goleadores): cuando ya ha terminado y hay código de acta
            if p.get("acta") and not p.get("acta_ok") and ahora() > fin and ahora() - fin < timedelta(days=4) \
                    and hace(p.get("visto_acta"), minutes=20 if ahora() - fin < timedelta(hours=4) else 60):
                t.append((0 if p.get("gl") is not None else 2, f"acta J{p['j']} {eq['categoria']}",
                          lambda eq=eq, p=p: leer_acta(eq, p)))
            # 3) página de la jornada: campo y código de acta de los partidos de esta semana
            if -3 <= dias <= 7 and p.get("estado") != "aplazado" or (p.get("estado") == "aplazado" and -1 <= dias <= 14):
                falta = not p.get("campo") or (not p.get("acta") and ahora() > ini - timedelta(hours=2)) \
                    or (0 <= dias <= 3 and p.get("gl") is None and hace(p.get("visto_jornada"), hours=12))  # cambios de campo u hora
                if falta:
                    espera = timedelta(minutes=30) if abs(dias) <= 1 else timedelta(hours=8)
                    if hace(p.get("visto_jornada"), seconds=espera.total_seconds()):
                        t.append((3 if abs(dias) <= 1 else 20, f"jornada J{p['j']} {eq['categoria']}",
                                  lambda eq=eq, d=d, p=p: leer_jornada(eq, d, p)))
        # 4) goleadores del último partido jugado (el que sale en «Anterior»/«Actual»), aunque sea antiguo
        jugados = [p for p in partidos if p.get("gl") is not None]
        if jugados:
            p = max(jugados, key=lambda x: x["j"])
            if not p.get("acta_ok"):
                if not p.get("acta") and hace(p.get("visto_jornada"), hours=6):
                    t.append((25, f"jornada J{p['j']} {eq['categoria']}", lambda eq=eq, d=d, p=p: leer_jornada(eq, d, p)))
                elif p.get("acta") and hace(p.get("visto_acta"), hours=12 if p.get("goles") else 2):
                    t.append((24, f"acta J{p['j']} {eq['categoria']}", lambda eq=eq, p=p: leer_acta(eq, p)))
        if d.get("resultado_nuevo") and hace(d.get("visto_clasificacion"), minutes=20):
            t.append((4, f"clasificación (resultado nuevo) {eq['categoria']}", lambda eq=eq, d=d: leer_clasificacion(eq, d)))
        elif not d.get("clasificacion") or hace(d.get("visto_clasificacion"), **refresco_clasificacion(partidos)):
            t.append((30, f"clasificación {eq['categoria']}", lambda eq=eq, d=d: leer_clasificacion(eq, d)))
        if hace(d.get("visto_ficha"), hours=20):
            t.append((40, f"ficha {eq['categoria']}", lambda eq=eq, d=d: leer_ficha(eq, d)))
    # una sola tarea por descripción, en orden de prioridad (a igualdad, el orden de los equipos)
    vistas, salida = set(), []
    for pr, desc, f in sorted(t, key=lambda x: x[0]):
        if desc not in vistas:
            vistas.add(desc)
            salida.append((pr, desc, f))
    return salida


def main():
    equipos = json.loads(FICHERO_EQUIPOS.read_text(encoding="utf-8"))
    todo = json.loads(FICHERO_DATOS.read_text(encoding="utf-8")) if FICHERO_DATOS.exists() else {}
    datos = todo.get("equipos", {})
    for d in datos.values():
        for p in d.get("partidos", []):
            cuadrar(p)
    hechas = 0
    try:
        while True:
            lista = tareas(equipos, datos)
            if not lista:
                print("No queda nada pendiente.")
                break
            pr, desc, f = lista[0]
            print(f"[{pr}] {desc}")
            f()
            hechas += 1
    except Bloqueado as e:
        print(f"Fin de esta ejecución: {e}")
    finally:
        FICHERO_EQUIPOS.write_text(json.dumps(equipos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        salida = {"actualizado": marca(), "equipos": datos,
                  "club": [{k: eq.get(k) for k in ("orden", "categoria", "equipo", "modalidad", "codigo_equipo")} for eq in equipos]}
        FICHERO_DATOS.parent.mkdir(exist_ok=True)
        FICHERO_DATOS.write_text(json.dumps(salida, ensure_ascii=False, indent=1), encoding="utf-8")
        pend = tareas(equipos, datos)
        print(f"Hechas {hechas} tareas con {peticiones} peticiones. Pendientes: {len(pend)}"
              + (f" (siguiente: {pend[0][1]})" if pend else ""))


if __name__ == "__main__":
    main()
