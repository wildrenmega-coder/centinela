# -*- coding: utf-8 -*-
"""
Centinela Drones - corrida en vivo (cada 15 minutos en GitHub Actions). Solo libreria estandar.

1. Lee lo nuevo de varias fuentes a la vez:
   - sitemaps de noticias de Blu Radio, Noticias RCN, El Tiempo, Caracol Radio, Vanguardia y Proclama del Cauca
   - RSS de 17 medios nacionales y regionales
   - GDELT 1.0 (eventos de conflicto del dia anterior, una vez al dia)
   - Open-Meteo (rafagas y lluvia, para la ventana de vuelo)
2. Suma todo en la serie diaria por municipio (estado/serie.json).
3. Calcula las 32 variables de hoy y aplica el modelo: probabilidad de ataque con dron
   en las proximas 24 h para los 1.122 municipios.
4. Verifica las predicciones de dias anteriores contra los ataques que de verdad se reportaron.
5. Escribe estado/vivo.json, que la pagina lee directamente.

Uso: python drones/vivo.py --estado estado
"""
import argparse
import gzip
import html
import io
import json
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import nucleo as n  # noqa: E402

UA = "Mozilla/5.0 (CentinelaDrones/2.0; proyecto academico Universidad de Pamplona)"
MESES_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
            "October", "November", "December"]
CLAVE_URL = re.compile(r"(dron|ataque|atac|hostig|combate|enfrent|explosiv|granada|eln|disidenc|farc|clan-del-golfo|"
                       r"paro-armado|desplaz|confina|militar|soldado|policia|ejercito|bombarde|operativo|operacion|"
                       r"asesin|masacre|amenaz|atentado|guerrill|frente|catatumbo|cauca)")
FEEDS = [
    ("El Tiempo", "https://www.eltiempo.com/rss/colombia.xml"),
    ("El Tiempo Justicia", "https://www.eltiempo.com/rss/justicia.xml"),
    ("Semana", "https://www.semana.com/arc/outboundfeeds/rss/?outputType=xml"),
    ("Semana Nacion", "https://www.semana.com/arc/outboundfeeds/rss/category/nacion/?outputType=xml"),
    ("Infobae Colombia", "https://www.infobae.com/arc/outboundfeeds/rss/category/colombia/"),
    ("Caracol Radio", "https://caracol.com.co/arc/outboundfeeds/rss/?outputType=xml"),
    ("El Colombiano", "https://www.elcolombiano.com/rss/colombia.xml"),
    ("El Colombiano Antioquia", "https://www.elcolombiano.com/rss/antioquia.xml"),
    ("Vanguardia", "https://www.vanguardia.com/arc/outboundfeeds/rss/?outputType=xml"),
    ("El Pais Cali", "https://www.elpais.com.co/arc/outboundfeeds/rss/?outputType=xml"),
    ("La Opinion Cucuta", "https://laopinion.co/rss.xml"),
    ("Proclama del Cauca", "https://proclamadelpacifico.com/feed/"),
    ("El Heraldo", "https://www.elheraldo.co/arc/outboundfeeds/rss/?outputType=xml"),
    ("El Universal", "https://www.eluniversal.com.co/arc/outboundfeeds/rss/?outputType=xml"),
    ("La Silla Vacia", "https://www.lasillavacia.com/feed/"),
    ("El Nuevo Siglo", "https://www.elnuevosiglo.com.co/rss.xml"),
    ("Las2orillas", "https://www.las2orillas.co/feed/"),
]
RAFAGA_OK, RAFAGA_MAX = 8.0, 14.0     # m/s (un Mavic 3 resiste hasta 12 m/s)
LLUVIA_OK, LLUVIA_MAX = 0.2, 4.0      # mm/h
N_CLIMA = 60                          # municipios con mas riesgo a los que se les calcula el clima


def ahora():
    return datetime.now(n.TZ)


def get(url, timeout=40, intentos=3):
    err = None
    for i in range(intentos):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                b = r.read()
            if url.endswith(".gz") or b[:2] == b"\x1f\x8b":
                b = gzip.decompress(b)
            return b
        except Exception as e:
            err = e
            if getattr(e, "code", 0) in (404, 410):
                break
            time.sleep(2 + 3 * i)
    raise err


def leer_json(ruta, defecto):
    try:
        return json.loads(Path(ruta).read_text(encoding="utf-8"))
    except Exception:
        return defecto


def escribir_json(ruta, obj, compacto=True):
    Path(ruta).write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) if compacto
                          else json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def url_clave(u):
    return re.sub(r"^https?://(www\.)?", "", (u or "").split("?")[0].split("#")[0].rstrip("/")).lower()

# --------------------------------------------------------------------------
# Fuentes
# --------------------------------------------------------------------------

def sitemaps_del_dia(hoy):
    ayer = hoy - timedelta(days=1)
    lst = [
        ("Blu Radio", "https://www.bluradio.com/sitemap-%s.xml" % hoy.strftime("%Y%m")),
        ("Noticias RCN", "https://www.noticiasrcn.com/sitemaps/recent_articles.xml.gz"),
        ("El Tiempo", "https://www.eltiempo.com/sitemap-google-news.xml"),
        ("Caracol Radio", "https://caracol.com.co/arc/outboundfeeds/news-sitemap/latest/?outputType=xml"),
        ("Caracol Radio hoy", "https://caracol.com.co/arc/outboundfeeds/news-sitemap/%s/?outputType=xml" % hoy.isoformat()),
        ("Vanguardia", "https://www.vanguardia.com/arc/outboundfeeds/sitemap/latest/?outputType=xml"),
        ("Vanguardia hoy", "https://www.vanguardia.com/arc/outboundfeeds/sitemap/%s/?outputType=xml" % hoy.isoformat()),
    ]
    if hoy.day <= 2:  # cambio de mes: revisar tambien el mes anterior
        lst.append(("Blu Radio", "https://www.bluradio.com/sitemap-%s.xml" % ayer.strftime("%Y%m")))
    return lst


def ultimo_sitemap_proclama():
    xml = get("https://proclamadelpacifico.com/sitemap_index.xml").decode("utf-8", "ignore")
    posts = re.findall(r"<loc>(https://proclamadelpacifico\.com/post-sitemap\d*\.xml)</loc>", xml)
    return posts[-1] if posts else None


def leer_sitemap(medio, url):
    xml = get(url).decode("utf-8", "ignore")
    out = []
    for bloque in re.findall(r"<url>(.*?)</url>", xml, re.S):
        loc = re.search(r"<loc>([^<]+)</loc>", bloque)
        f = re.search(r"<(?:news:publication_date|lastmod)>([^<]+)<", bloque)
        tit = re.search(r"<news:title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</news:title>", bloque, re.S)
        if loc and f and CLAVE_URL.search(loc.group(1).lower()):
            out.append({"url": loc.group(1).strip(), "fecha": f.group(1).strip(), "medio": medio,
                        "titulo": html.unescape(tit.group(1)).strip() if tit else ""})
    return out


def leer_rss(medio, url):
    crudo = get(url)
    out = []
    try:
        items = ET.fromstring(crudo).iter("item")
        datos = [(it.findtext("title") or "", it.findtext("link") or "", it.findtext("description") or "",
                  it.findtext("pubDate") or "") for it in items]
    except ET.ParseError:
        txt = crudo.decode("utf-8", "ignore")
        datos = []
        for b in re.findall(r"<item>(.*?)</item>", txt, re.S):
            g = lambda t: (re.search(r"<%s[^>]*>(.*?)</%s>" % (t, t), b, re.S) or [None, ""])[1]
            datos.append((g("title"), g("link"), g("description"), g("pubDate")))
    for tit, link, desc, fecha in datos:
        limpio = lambda s: " ".join(html.unescape(re.sub(r"<[^>]+>|<!\[CDATA\[|\]\]>", " ", s or "")).split())
        try:
            d = parsedate_to_datetime(fecha.strip()).astimezone(n.TZ).isoformat()
        except Exception:
            d = ahora().isoformat()
        out.append({"url": limpio(link), "fecha": d, "medio": medio, "titulo": limpio(tit), "resumen": limpio(desc)[:300]})
    return out


def leer_gdelt1(dia):
    b = get("http://data.gdeltproject.org/events/%s.export.CSV.zip" % dia.strftime("%Y%m%d"), timeout=120)
    z = zipfile.ZipFile(io.BytesIO(b))
    return z.read(z.namelist()[0]).decode("utf-8", "ignore")

# --------------------------------------------------------------------------
# Clima: ventana de vuelo
# --------------------------------------------------------------------------

def ventana_vuelo(cods, L, estado_dir):
    ruta = estado_dir / "clima.json"
    cache = leer_json(ruta, {})
    try:
        edad = (ahora() - datetime.fromisoformat(cache["t"])).total_seconds() / 3600
    except Exception:
        edad = 99
    faltan = [c for c in cods if c not in cache.get("datos", {})]
    nota = "copia de hace %.1f h" % edad
    if edad >= 3 or faltan:
        try:
            datos = {}
            for i in range(0, len(cods), 50):
                lote = cods[i:i + 50]
                q = {"latitude": ",".join("%.4f" % L.m[c]["lat"] for c in lote),
                     "longitude": ",".join("%.4f" % L.m[c]["lon"] for c in lote),
                     "hourly": "wind_gusts_10m,precipitation", "wind_speed_unit": "ms",
                     "timezone": "America/Bogota", "forecast_days": "3"}
                r = json.loads(get("https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(q)))
                if isinstance(r, dict):
                    if r.get("error"):
                        raise RuntimeError(r.get("reason"))
                    r = [r]
                for c, d in zip(lote, r):
                    datos[c] = {"t": d["hourly"]["time"], "g": d["hourly"]["wind_gusts_10m"], "p": d["hourly"]["precipitation"]}
            cache = {"t": ahora().isoformat(timespec="minutes"), "datos": datos}
            escribir_json(ruta, cache)
            nota = "descargado"
        except Exception as e:
            nota = "sin conexion (%s)" % str(e)[:60]
            if edad > 48:
                return {}, nota
    res = {}
    hora = ahora().strftime("%Y-%m-%dT%H:00")
    for c in cods:
        h = cache.get("datos", {}).get(c)
        if not h:
            continue
        i0 = next((k for k, t in enumerate(h["t"]) if t >= hora), None)
        if i0 is None:
            continue
        horas = []
        for k in range(i0, min(i0 + 24, len(h["t"]))):
            g, p = h["g"][k] or 0, h["p"][k] or 0
            fv = 1.0 if g <= RAFAGA_OK else max(0.0, 1 - (g - RAFAGA_OK) / (RAFAGA_MAX - RAFAGA_OK))
            fl = 1.0 if p <= LLUVIA_OK else max(0.1, 1 - 0.9 * (p - LLUVIA_OK) / (LLUVIA_MAX - LLUVIA_OK))
            horas.append(round(fv * fl, 2))
        if horas:
            res[c] = {"ventana": round(sum(horas) / len(horas), 2), "horas": horas, "desde": h["t"][i0][11:13],
                      "rafaga_max": round(max(h["g"][i0:i0 + 24]), 1), "lluvia": round(sum(h["p"][i0:i0 + 24]), 1)}
    return res, nota

# --------------------------------------------------------------------------
# Explicacion simple de cada prediccion
# --------------------------------------------------------------------------

def razones(x):
    V = {v: i for i, v in enumerate(n.VARIABLES)}
    r = []
    if x[V["dron_hoy"]]:
        r.append("ataque con dron reportado hoy")
    elif x[V["dron_3d"]]:
        r.append("ataque con dron en los últimos 3 días")
    if x[V["dron_30d"]] >= 2:
        r.append("%d días con ataque en el último mes" % x[V["dron_30d"]])
    elif x[V["dron_90d"]] >= 1 and not x[V["dron_3d"]]:
        r.append("%d ataque(s) en los últimos 90 días" % x[V["dron_90d"]])
    if x[V["vecinos40_7d"]]:
        r.append("%d ataque(s) a menos de 40 km esta semana" % x[V["vecinos40_7d"]])
    if x[V["operativos_3d"]] or x[V["vecinos_operativos_7d"]] >= 2:
        r.append("operativos militares recientes en la zona")
    if x[V["combates_7d"]] or x[V["ataques_armados_7d"]]:
        r.append("combates u otros ataques esta semana")
    if x[V["amenazas_7d"]]:
        r.append("amenazas, paro armado o desplazamiento")
    if x[V["depto_7d"]] >= 3:
        r.append("%d ataques en el departamento esta semana" % x[V["depto_7d"]])
    return r[:4]

# --------------------------------------------------------------------------
# Principal
# --------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--estado", required=True)
    args = ap.parse_args()
    E = Path(args.estado)
    E.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    hoy = ahora().date()
    L = n.Lugares()

    serie_obj = leer_json(E / "serie.json", {"inicio": "2025-01-01", "conteos": {}})
    conteos = n.json_a_conteos(serie_obj["conteos"])
    vistos = leer_json(E / "vistos.json", {})
    recientes = leer_json(E / "recientes.json", [])        # noticias de ataques con dron (para la pagina)
    meta = leer_json(E / "meta.json", {})
    fuentes = []

    def procesar(item, origen):
        clave = url_clave(item["url"]) or n.norm(item.get("titulo", ""))[:120]
        if not clave or clave in vistos:
            return 0
        try:
            dia = n.a_dia_cot(item["fecha"])
        except Exception:
            dia = hoy
        if dia > hoy or dia < hoy - timedelta(days=30):
            return 0
        texto = n.norm(" ".join([item.get("titulo", ""), item.get("resumen", "")])) or n.texto_de_url(item["url"])
        # el titulo trae mas informacion que la URL; si no nombra municipio, se intenta con la URL
        r = n.contar_noticia(texto, dia.isoformat(), L, conteos)
        if r and not r[1] and item.get("titulo"):
            texto_url = n.texto_de_url(item["url"])
            r2 = n.clasificar(texto_url) and L.en_texto(texto_url)
            if r2:
                for c in r2:
                    for cat in r[0]:
                        n.sumar(conteos, dia.isoformat(), c, cat)
                r = (r[0], r2)
        elif r is None and not item.get("titulo"):
            r = None
        vistos[clave] = dia.isoformat()
        if r and "dron" in r[0]:
            recientes.append({"titulo": item.get("titulo") or texto, "url": item["url"], "medio": origen,
                              "fecha": item["fecha"][:16], "dia": dia.isoformat(),
                              "municipios": [{"cod": c, "nombre": L.m[c]["nombre"], "depto": L.m[c]["departamento"]}
                                             for c in r[1]]})
        return 1 if r else 0

    # 1) sitemaps de noticias
    lista = sitemaps_del_dia(hoy)
    try:
        p = ultimo_sitemap_proclama()
        if p:
            lista.append(("Proclama del Cauca", p))
    except Exception:
        pass
    for medio, u in lista:
        try:
            items = leer_sitemap(medio, u)
            rel = sum(procesar(it, medio) for it in items)
            fuentes.append({"fuente": medio + " (sitemap)", "ok": True, "items": len(items), "nuevas": rel})
        except Exception as e:
            fuentes.append({"fuente": medio + " (sitemap)", "ok": False, "error": str(e)[:80]})

    # 2) RSS
    for medio, u in FEEDS:
        try:
            items = leer_rss(medio, u)
            rel = sum(procesar(it, medio) for it in items)
            fuentes.append({"fuente": medio, "ok": True, "items": len(items), "nuevas": rel})
        except Exception as e:
            fuentes.append({"fuente": medio, "ok": False, "error": str(e)[:80]})

    # 3) GDELT 1.0: dias completos pendientes (normalmente solo ayer)
    ultimo = date.fromisoformat(meta.get("gdelt_ultimo", (hoy - timedelta(days=2)).isoformat()))
    gd_ok, gd_n = True, 0
    d = ultimo + timedelta(days=1)
    while d < hoy and gd_ok:
        try:
            ids = set()
            for line in leer_gdelt1(d).split("\n"):
                f = line.split("\t")
                if len(f) != 58:
                    continue
                r = n.fila_gdelt1(f, L)
                if r and f[0] not in ids:
                    ids.add(f[0]); n.sumar(conteos, r[0], r[1], "gdc"); gd_n += 1
                if f[51] == "CO" or ".co/" in f[57]:
                    u = f[57]
                    if n.RE_DRON.search(n.texto_de_url(u)):
                        procesar({"url": u, "fecha": "%s-%s-%s" % (f[56][:4], f[56][4:6], f[56][6:8])}, "GDELT")
            meta["gdelt_ultimo"] = d.isoformat()
            d += timedelta(days=1)
        except Exception as e:
            gd_ok = False
            fuentes.append({"fuente": "GDELT", "ok": False, "error": "%s: %s" % (d, str(e)[:60])})
    if gd_ok:
        fuentes.append({"fuente": "GDELT", "ok": True, "items": gd_n, "nota": "al día hasta " + meta.get("gdelt_ultimo", "")})

    # limpiar memoria de URLs (45 dias) y noticias recientes (10 dias)
    corte = (hoy - timedelta(days=45)).isoformat()
    vistos = {k: v for k, v in vistos.items() if v >= corte}
    vistas_r, rec = set(), []
    for x in sorted(recientes, key=lambda x: x["fecha"], reverse=True):
        k = n.norm(x["titulo"])[:80]
        if x["dia"] >= (hoy - timedelta(days=10)).isoformat() and k not in vistas_r:
            vistas_r.add(k); rec.append(x)
    recientes = rec[:150]

    # 4) variables de hoy y modelo
    inicio = date.fromisoformat(serie_obj["inicio"])
    S = n.Serie(L, inicio, hoy, conteos)
    k = S.T - 1
    modelo = leer_json(E / "modelo.json", None) or leer_json(AQUI / "modelo.json", None)
    U = modelo["umbrales"]
    filas = []
    for c in L.cods:
        x = S.variables(c, k)
        p = n.predecir(modelo, x)
        nivel = "ALTO" if p >= U["alto"] else "MEDIO" if p >= U["medio"] else "BAJO" if p >= U["bajo"] else "MINIMO"
        filas.append((p, c, nivel, x))
    filas.sort(key=lambda t: -t[0])

    # 5) clima para los de mayor riesgo
    clima, nota_clima = ventana_vuelo([c for _, c, _, _ in filas[:N_CLIMA]], L, E)
    fuentes.append({"fuente": "Open-Meteo", "ok": bool(clima), "items": len(clima), "nota": nota_clima})

    # 6) guardar la prediccion de hoy y verificar las anteriores
    pred = leer_json(E / "predicciones.json", {})
    pred[hoy.isoformat()] = {
        "hora": ahora().strftime("%H:%M"),
        "alto": [c for p, c, nv, _ in filas if nv == "ALTO"],
        "medio": [c for p, c, nv, _ in filas if nv == "MEDIO"],
        "top": {c: round(p, 4) for p, c, _, _ in filas[:150]},
    }
    pred = {d: v for d, v in pred.items() if d >= (hoy - timedelta(days=120)).isoformat()}
    ver = {"dias": 0, "ataques": 0, "en_alto": 0, "en_alto_o_medio": 0, "alertas_alto": 0, "alto_con_ataque": 0}
    detalle = []
    for d_iso, v in sorted(pred.items()):
        d = date.fromisoformat(d_iso)
        if d >= hoy - timedelta(days=1):
            continue  # todavia no se puede juzgar (falta el dia siguiente completo)
        sig = (d + timedelta(days=1)).isoformat()
        atac = {c for (dd, c, cat) in conteos if dd == sig and cat == "dron"}
        alto, medio = set(v["alto"]), set(v["medio"])
        ver["dias"] += 1
        ver["ataques"] += len(atac)
        ver["en_alto"] += len(atac & alto)
        ver["en_alto_o_medio"] += len(atac & (alto | medio))
        ver["alertas_alto"] += len(alto)
        ver["alto_con_ataque"] += len(alto & atac)
        detalle.append({"dia": sig, "ataques": len(atac), "previstos": len(atac & (alto | medio)),
                        "municipios": [L.m[c]["nombre"] + ("*" if c in alto | medio else "") for c in sorted(atac)]})
    if ver["ataques"]:
        ver["captura"] = round(100 * ver["en_alto_o_medio"] / ver["ataques"], 1)
    if ver["alertas_alto"]:
        ver["precision_alto"] = round(100 * ver["alto_con_ataque"] / ver["alertas_alto"], 1)
    ver["detalle"] = detalle[-30:]

    # 7) salida para la pagina
    nac24 = {c for (dd, c, cat) in conteos if cat == "dron" and dd >= (hoy - timedelta(days=1)).isoformat()}
    nac7 = {(dd, c) for (dd, c, cat) in conteos if cat == "dron" and dd >= (hoy - timedelta(days=6)).isoformat()}
    municipios = []
    for p, c, nivel, x in filas:
        if nivel == "MINIMO" and not x[0] and len(municipios) >= 200:
            continue
        m = L.m[c]
        item = {"cod": c, "n": m["nombre"], "d": m["departamento"], "lat": m["lat"], "lon": m["lon"],
                "p": round(p, 4), "nivel": nivel, "hoy": int(x[0]), "d7": int(x[2]), "d30": int(x[3]),
                "v7": int(x[8]), "razones": razones(x)}
        if c in clima:
            item["clima"] = clima[c]
        municipios.append(item)
    vivo = {
        "generado": ahora().strftime("%Y-%m-%d %H:%M"), "modelo": modelo.get("version"),
        "umbrales": U, "resumen": {
            "alto": sum(1 for f in filas if f[2] == "ALTO"), "medio": sum(1 for f in filas if f[2] == "MEDIO"),
            "bajo": sum(1 for f in filas if f[2] == "BAJO"), "municipios_con_ataque_24h": len(nac24),
            "ataques_7d": len(nac7)},
        "municipios": municipios, "recientes": recientes[:60], "verificacion": ver, "fuentes": fuentes,
        "segundos": round(time.time() - t0, 1),
    }
    escribir_json(E / "vivo.json", vivo)
    escribir_json(E / "serie.json", {"inicio": serie_obj["inicio"], "conteos": n.conteos_a_json(conteos)})
    escribir_json(E / "vistos.json", vistos)
    escribir_json(E / "recientes.json", recientes)
    escribir_json(E / "predicciones.json", pred)
    escribir_json(E / "meta.json", meta)
    print("Listo en %.0f s. ALTO: %s" % (time.time() - t0, ", ".join(
        "%s (%.0f%%)" % (L.m[c]["nombre"], 100 * p) for p, c, nv, _ in filas if nv == "ALTO")))
    for f in fuentes:
        if not f["ok"]:
            print("  fuente con problemas:", f)


if __name__ == "__main__":
    main()
