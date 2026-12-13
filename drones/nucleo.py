# -*- coding: utf-8 -*-
"""
Centinela Drones - nucleo comun (solo libreria estandar).

Lo usan igual el entrenamiento (entrenar.py) y la corrida en vivo (vivo.py), para que las
variables se calculen exactamente de la misma forma en las dos partes.
"""
import csv
import math
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

AQUI = Path(__file__).resolve().parent
TZ = timezone(timedelta(hours=-5), "COT")   # Colombia no tiene horario de verano


def norm(txt):
    txt = unicodedata.normalize("NFKD", txt or "").encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", txt.lower()).split())


def texto_de_url(url):
    """'.../nacion/ataque-con-drones-en-abrego-norte-de-santander-rg10' -> texto normalizado"""
    ruta = re.sub(r"^https?://[^/]+", "", (url or "").split("?")[0])
    partes = [p for p in ruta.split("/") if p]
    if not partes:
        return ""
    slug = max(reversed(partes), key=lambda p: p.count("-"))   # el tramo con mas guiones es el titulo
    slug = re.sub(r"\.(html?|php)$", "", slug)
    return norm(slug.replace("-", " ").replace("_", " "))


def a_dia_cot(fecha_iso):
    """'2026-11-02T04:59:45-05:00', '2026-11-02T18:57:59.750Z', '2026-11-02' -> date en hora de Colombia"""
    s = fecha_iso.strip()
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?)?\s*(Z|[+-]\d{2}:?\d{2})?", s)
    if not m:
        raise ValueError("fecha no reconocida: %r" % fecha_iso)
    y, mo, d, hh, mi, ss, zona = m.groups()
    if hh is None:
        return date(int(y), int(mo), int(d))
    if zona is None:
        tz = TZ
    elif zona == "Z":
        tz = timezone.utc
    else:
        z = zona.replace(":", "")
        tz = timezone((1 if z[0] == "+" else -1) * timedelta(hours=int(z[1:3]), minutes=int(z[3:5])))
    dt = datetime(int(y), int(mo), int(d), int(hh), int(mi), int(ss or 0), tzinfo=tz)
    return dt.astimezone(TZ).date()


def km(lat1, lon1, lat2, lon2):
    r = math.radians
    a = math.sin(r(lat2 - lat1) / 2) ** 2 + math.cos(r(lat1)) * math.cos(r(lat2)) * math.sin(r(lon2 - lon1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(a))

# --------------------------------------------------------------------------
# Departamentos
# --------------------------------------------------------------------------
DEPTO_ALIAS = {
    "Amazonas": ["amazonas"], "Antioquia": ["antioquia", "bajocauca", "antioqueno"], "Arauca": ["arauca"],
    "San Andrés y Providencia": ["san andres y providencia"], "Atlántico": ["atlantico"], "Bogotá D.C.": ["bogota"],
    "Bolívar": ["bolivar"], "Boyacá": ["boyaca"], "Caldas": ["caldas"], "Caquetá": ["caqueta"], "Casanare": ["casanare"],
    "Cauca": ["cauca"], "Cesar": ["cesar"], "Chocó": ["choco"], "Cundinamarca": ["cundinamarca"], "Córdoba": ["cordoba"],
    "Guainía": ["guainia"], "Guaviare": ["guaviare"], "Huila": ["huila"], "La Guajira": ["guajira"], "Magdalena": ["magdalena"],
    "Meta": ["del meta", "en el meta", "meta departamento"], "Nariño": ["narino"],
    "Norte de Santander": ["norte de santander", "catatumbo"], "Putumayo": ["putumayo"], "Quindío": ["quindio"],
    "Risaralda": ["risaralda"], "Santander": ["santandereano"], "Sucre": ["sucre departamento", "del sucre"],
    "Tolima": ["tolima"], "Valle del Cauca": ["valle"], "Vaupés": ["vaupes"], "Vichada": ["vichada"],
}
_DEPTO_RE = {d: re.compile(r"\b(" + "|".join(re.escape(a) for a in al) + r")\b") for d, al in DEPTO_ALIAS.items()}


def deptos_en(t):
    t = " " + t + " "
    t = t.replace("valle del cauca", " valle ").replace("bajo cauca", " bajocauca ").replace("simon bolivar", " ")
    t = t.replace("norte de santander", " nortedesantander ").replace(" santander de quilichao", " quilichao ")
    hallados = {d for d, rx in _DEPTO_RE.items() if rx.search(t)}
    if "nortedesantander" in t or "catatumbo" in t:
        hallados.add("Norte de Santander")
    if re.search(r"\bsantander\b", t):
        hallados.add("Santander")
    return hallados

# --------------------------------------------------------------------------
# Municipios
# --------------------------------------------------------------------------
RE_PREP = r"\b(en|municipio de|zona rural de|area rural de|casco urbano de|corregimiento de|vereda de|desde)\s+"
CAPITALES = {"54001", "76001", "19001", "27001", "81001", "95001", "05001", "11001", "52001", "13001", "08001", "68001"}


class Lugares:
    def __init__(self, archivo=AQUI / "municipios.csv"):
        self.m = {}
        with open(archivo, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                r["lat"], r["lon"] = float(r["lat"]), float(r["lon"])
                r["zona_caliente"] = int(r["zona_caliente"])
                r["alias"] = r["alias"].split("|")
                r["re"] = re.compile(r"\b(" + "|".join(re.escape(a) for a in r["alias"]) + r")\b")
                r["re_prep"] = re.compile(RE_PREP + r"(" + "|".join(re.escape(a) for a in r["alias"]) + r")\b")
                dep = norm(r["departamento"]).replace("bogota d c", "bogota")
                r["re_tras"] = re.compile(r"\b(" + "|".join(re.escape(a) for a in r["alias"]) + r")\s+(" + re.escape(dep) +
                                          (r"|valle" if dep == "valle del cauca" else "") + r")\b")
                self.m[r["cod"]] = r
        self.cods = sorted(self.m)
        self.por_alias = {}
        for c, r in self.m.items():
            for a in r["alias"]:
                self.por_alias.setdefault(a, []).append(c)
        orden = sorted(self.por_alias, key=len, reverse=True)
        self.re_todos = re.compile(r"\b(" + "|".join(re.escape(a) for a in orden) + r")\b")
        self.por_depto = {}
        for c, r in self.m.items():
            self.por_depto.setdefault(r["departamento"], []).append(c)
        self._vecinos()

    def _vecinos(self):
        cods = self.cods
        self.v40 = {c: [] for c in cods}
        self.v100 = {c: [] for c in cods}
        for i, a in enumerate(cods):
            ma = self.m[a]
            for b in cods[i + 1:]:
                mb = self.m[b]
                if abs(ma["lat"] - mb["lat"]) > 1 or abs(ma["lon"] - mb["lon"]) > 1:
                    continue
                d = km(ma["lat"], ma["lon"], mb["lat"], mb["lon"])
                if d <= 40:
                    self.v40[a].append(b); self.v40[b].append(a)
                elif d <= 100:
                    self.v100[a].append(b); self.v100[b].append(a)

    def mas_cercano(self, lat, lon, max_km=25):
        mejor, dmin = None, max_km
        for c, r in self.m.items():
            if abs(r["lat"] - lat) > 0.5 or abs(r["lon"] - lon) > 0.5:
                continue
            d = km(lat, lon, r["lat"], r["lon"])
            if d < dmin:
                mejor, dmin = c, d
        return mejor

    def en_texto(self, t):
        """Codigos de los municipios nombrados en el texto normalizado t."""
        candidatos = []
        for mt in self.re_todos.finditer(t):
            for c in self.por_alias[mt.group(1)]:
                if c not in candidatos:
                    candidatos.append(c)
        if not candidatos:
            return []
        deps = deptos_en(t)
        hallados = []
        for c in candidatos:
            r = self.m[c]
            regla = r["regla"]
            if r["alias"][0] == norm(r["departamento"]):
                # municipio con el mismo nombre de su departamento (Narino, Arauca): solo si se dice "municipio de X"
                ok = bool(re.search(r"\b(municipio|casco urbano|ciudad) de " + re.escape(r["alias"][0]) + r"\b", t))
            elif regla == "sola" or r["re_tras"].search(t):   # "granada meta", "suarez cauca"
                ok = True
            elif r["departamento"] in deps:
                ok = True
            elif regla == "depto_o_en":
                ok = not deps and bool(r["re_prep"].search(t))
            else:
                ok = False
            if ok:
                hallados.append(c)
        # mismo nombre en varios departamentos: quedarse con los del departamento citado
        if len(hallados) > 1:
            por_nombre = {}
            for c in hallados:
                por_nombre.setdefault(self.m[c]["alias"][0], []).append(c)
            hallados = []
            for lista in por_nombre.values():
                if len(lista) > 1:
                    lista = [c for c in lista if self.m[c]["departamento"] in deps] or \
                            [c for c in lista if self.m[c]["zona_caliente"]][:1]
                hallados.extend(lista)
        # "Santa Rosa, sur de Bolivar" es Santa Rosa del Sur, no el Santa Rosa del norte de Bolivar
        if "13683" in hallados and re.search(r"\b(sur|eln|magdalena medio|serrania de san lucas)\b", t):
            hallados = [c for c in hallados if c != "13683"] + (["13688"] if "13688" not in hallados else [])
        # varias ciudades: las capitales suelen ser el lugar desde donde habla una autoridad
        if len(hallados) > 1:
            hallados = [c for c in hallados if c not in CAPITALES] or hallados
        return hallados

# --------------------------------------------------------------------------
# Clasificacion de noticias (titulo, resumen o URL)
# --------------------------------------------------------------------------
RE_DRON = re.compile(r"\b(dron|drones|uav|aeronaves? no tripuladas?|multirrotor\w*|cuadricoptero\w*)\b")
RE_GOLPE = re.compile(
    r"\b(atac\w*|ataque\w*|explosiv\w*|artefacto\w*|granada\w*|hostig\w*|lanz\w*|bomba\w*|deton\w*|"
    r"herid\w*|muert\w*|muere\w*|murio|asesin\w*|impact\w*|arremet\w*|neutraliz\w*|derrib\w*|atentado\w*|"
    r"cayeron|cayo|victima\w*|ofensiva)\b")
RE_NO_ATAQUE = re.compile(r"\b(incaut\w*|decomis\w*|allanamiento\w*|show|espectaculo|luces|fumigacion|agricol\w*|"
                          r"domicilio\w*|curso\w*|regulacion|registro|antidron\w*)\b")
RE_EXTRANJERO = re.compile(r"\b(ucrania\w*|rusia|ruso\w*|israel\w*|gaza|iran|libano|haiti|sudan|myanmar|siria)\b")
RE_OPER = re.compile(r"\b(operativo\w*|operacion\w*|ofensiva\w*|bombardeo\w*|despliegue\w*|intervencion militar|"
                     r"golpe contundente|neutralizado\w*|abatido\w*)\b")
RE_FUERZA = re.compile(r"\b(ejercito|militar\w*|fuerza publica|tropas|soldados|armada|fuerzas militares|infanteria|"
                       r"policia\w*|bombardeo\w*)\b")
RE_COMB = re.compile(r"\b(combate\w*|enfrentamiento\w*|choques armados|cruce de disparos|fuego cruzado)\b")
RE_ATQ = re.compile(r"\b(ataque\w*|atentado\w*|hostigamiento\w*|hostigaron|explosivo\w*|granada\w*|carro bomba|moto bomba|"
                    r"cilindro\w*|emboscada\w*|francotirador\w*)\b")
RE_BLANCO = re.compile(r"\b(policia\w*|estacion\w*|base\w*|batallon\w*|militar\w*|soldado\w*|ejercito|cai|uniformado\w*|"
                       r"patrulla\w*|comando\w*|canton\w*)\b")
RE_AMEN = re.compile(r"\b(paro armado|amenaza\w*|confinamiento\w*|confinad\w*|desplazamiento\w*|desplazad\w*|"
                     r"toque de queda|panfleto\w*|extorsion\w*)\b")


def clasificar(t):
    """Devuelve el conjunto de categorias de una noticia (texto normalizado)."""
    cats = set()
    if RE_DRON.search(t) and RE_GOLPE.search(t) and not RE_NO_ATAQUE.search(t):
        cats.add("dron")
    if RE_OPER.search(t) and RE_FUERZA.search(t):
        cats.add("oper")
    if RE_COMB.search(t):
        cats.add("comb")
    if "dron" not in cats and RE_ATQ.search(t) and RE_BLANCO.search(t):
        cats.add("atq")
    if RE_AMEN.search(t):
        cats.add("amen")
    return cats


def es_extranjera(t):
    return bool(RE_EXTRANJERO.search(t))

# --------------------------------------------------------------------------
# Serie diaria y variables del modelo
# --------------------------------------------------------------------------
CATS = ["dron", "oper", "comb", "atq", "amen", "gdc"]

VARIABLES = [
    "dron_hoy", "dron_3d", "dron_7d", "dron_30d", "dron_90d", "dron_365d", "log_dias_desde_ultimo",
    "vecinos40_3d", "vecinos40_7d", "vecinos40_30d", "vecinos100_7d", "vecinos100_30d",
    "depto_7d", "depto_30d", "nacional_7d",
    "operativos_3d", "operativos_7d", "vecinos_operativos_7d",
    "combates_7d", "ataques_armados_7d", "ataques_armados_30d", "amenazas_7d", "amenazas_30d",
    "vecinos_conflicto_7d", "conflicto_365d",
    "gdelt_7d", "gdelt_30d", "vecinos_gdelt_7d", "gdelt_365d",
    "dia_sem_sin", "dia_sem_cos", "luna",
    "dron_14d", "dron_decay2", "dron_decay7", "vecinos40_hoy", "vecinos40_decay3",
    "depto_3d", "depto_365d", "nacional_hoy",
]

NOMBRES_VARIABLES = {
    "dron_hoy": "Ataque con dron hoy en el municipio",
    "dron_3d": "Días con ataque con dron (3 días)",
    "dron_7d": "Días con ataque con dron (7 días)",
    "dron_30d": "Días con ataque con dron (30 días)",
    "dron_90d": "Días con ataque con dron (90 días)",
    "dron_365d": "Días con ataque con dron (1 año)",
    "log_dias_desde_ultimo": "Días desde el último ataque",
    "vecinos40_3d": "Ataques en municipios a menos de 40 km (3 días)",
    "vecinos40_7d": "Ataques a menos de 40 km (7 días)",
    "vecinos40_30d": "Ataques a menos de 40 km (30 días)",
    "vecinos100_7d": "Ataques a 40-100 km (7 días)",
    "vecinos100_30d": "Ataques a 40-100 km (30 días)",
    "depto_7d": "Ataques en el departamento (7 días)",
    "depto_30d": "Ataques en el departamento (30 días)",
    "nacional_7d": "Ataques en todo el país (7 días)",
    "operativos_3d": "Operativos militares (3 días)",
    "operativos_7d": "Operativos militares (7 días)",
    "vecinos_operativos_7d": "Operativos a menos de 40 km (7 días)",
    "combates_7d": "Combates (7 días)",
    "ataques_armados_7d": "Otros ataques a la fuerza pública (7 días)",
    "ataques_armados_30d": "Otros ataques a la fuerza pública (30 días)",
    "amenazas_7d": "Amenazas, paro armado o desplazamiento (7 días)",
    "amenazas_30d": "Amenazas, paro armado o desplazamiento (30 días)",
    "vecinos_conflicto_7d": "Conflicto a menos de 40 km (7 días)",
    "conflicto_365d": "Noticias de conflicto en el último año",
    "gdelt_7d": "Eventos de conflicto en GDELT (7 días)",
    "gdelt_30d": "Eventos de conflicto en GDELT (30 días)",
    "vecinos_gdelt_7d": "Eventos GDELT a menos de 40 km (7 días)",
    "gdelt_365d": "Eventos de conflicto en GDELT (1 año)",
    "dia_sem_sin": "Día de la semana", "dia_sem_cos": "Día de la semana", "luna": "Fase de la luna",
    "dron_14d": "Días con ataque con dron (14 días)",
    "dron_decay2": "Ataques recientes (pesa más lo de hoy y ayer)",
    "dron_decay7": "Ataques recientes (memoria de una semana)",
    "vecinos40_hoy": "Ataques hoy a menos de 40 km",
    "vecinos40_decay3": "Ataques recientes a menos de 40 km",
    "depto_3d": "Ataques en el departamento (3 días)",
    "depto_365d": "Ataques en el departamento (1 año)",
    "nacional_hoy": "Ataques en todo el país hoy",
}


def luna_iluminada(d):
    """Fraccion iluminada de la luna la noche del dia d (0 = luna nueva, 1 = llena)."""
    ref = datetime(2000, 1, 6, 18, 14, tzinfo=timezone.utc)
    t = datetime(d.year, d.month, d.day, 23, 0, tzinfo=TZ)
    fase = ((t - ref).total_seconds() / 86400 / 29.530588853) % 1
    return (1 - math.cos(2 * math.pi * fase)) / 2


class Serie:
    """Conteos diarios por municipio y categoria, con sumas acumuladas para ventanas rapidas."""

    def __init__(self, lugares, inicio, fin, conteos):
        # conteos: {(dia_iso, cod, cat): n}
        self.L = lugares
        self.inicio = inicio
        self.T = (fin - inicio).days + 1
        self.dias = [inicio + timedelta(days=k) for k in range(self.T)]
        idx = {d.isoformat(): k for k, d in enumerate(self.dias)}
        base = {c: {cat: [0] * self.T for cat in CATS} for c in lugares.cods}
        for (dia, cod, cat), n in conteos.items():
            k = idx.get(dia)
            if k is None or cod not in base or cat not in base[cod]:
                continue
            base[cod][cat][k] += n
        # el dron cuenta dias-con-ataque (varias noticias del mismo dia = 1)
        for c in base:
            base[c]["dron"] = [1 if x > 0 else 0 for x in base[c]["dron"]]
        self.ind = {c: base[c]["dron"] for c in base}
        self.acum = {}
        for c in base:
            self.acum[c] = {}
            for cat, serie in base[c].items():
                a, s = [0], 0
                for x in serie:
                    s += x
                    a.append(s)
                self.acum[c][cat] = a
        nac = [sum(self.ind[c][k] for c in base) for k in range(self.T)]
        a, s = [0], 0
        for x in nac:
            s += x
            a.append(s)
        self.acum_nac = a
        self.acum_dep = {}
        for dep, cods in lugares.por_depto.items():
            serie = [sum(self.ind[c][k] for c in cods) for k in range(self.T)]
            a, s = [0], 0
            for x in serie:
                s += x
                a.append(s)
            self.acum_dep[dep] = a
        # dia del ultimo ataque hasta k (para "dias desde")
        self.ultimo = {}
        for c in base:
            u, lst = None, []
            for k, x in enumerate(self.ind[c]):
                if x:
                    u = k
                lst.append(u)
            self.ultimo[c] = lst

    def precalcular_vecinos(self):
        """Para entrenar rapido: series ya sumadas sobre los vecinos (mismo resultado que suma_vecinos)."""
        L = self.L
        self.acum_v = {}
        combos = [("v40", "dron"), ("v100", "dron"), ("v40", "oper"), ("v40", "comb"), ("v40", "atq"),
                  ("v40", "amen"), ("v40", "gdc")]
        for tipo, cat in combos:
            vec = L.v40 if tipo == "v40" else L.v100
            nz = {}
            for c in L.cods:
                a = self.acum[c][cat]
                nz[c] = [(k, a[k + 1] - a[k]) for k in range(self.T) if a[k + 1] != a[k]]
            res = {}
            for c in L.cods:
                tot = [0] * self.T
                for v in vec[c]:
                    for k, x in nz[v]:
                        tot[k] += x
                a, s = [0], 0
                for x in tot:
                    s += x
                    a.append(s)
                res[c] = a
            self.acum_v[(tipo, cat)] = res

    def _vec(self, c, tipo, cat, k, n):
        if hasattr(self, "acum_v"):
            a = self.acum_v[(tipo, cat)][c]
            return a[k + 1] - a[max(0, k + 1 - n)]
        return self.suma_vecinos(self.L.v40[c] if tipo == "v40" else self.L.v100[c], cat, k, n)

    def ventana(self, c, cat, k, n):
        a = self.acum[c][cat]
        return a[k + 1] - a[max(0, k + 1 - n)]

    def suma_vecinos(self, lista, cat, k, n):
        s = 0
        for v in lista:
            a = self.acum[v][cat]
            s += a[k + 1] - a[max(0, k + 1 - n)]
        return s

    def variables(self, c, k):
        """Variables del municipio c usando solo informacion hasta el dia k (inclusive)."""
        m = self.L.m[c]
        w = self.ventana
        u = self.ultimo[c][k]
        desde = (k - u) if u is not None else 400
        dep = self.acum_dep[m["departamento"]]
        dep7 = dep[k + 1] - dep[max(0, k - 6)] - w(c, "dron", k, 7)
        dep30 = dep[k + 1] - dep[max(0, k - 29)] - w(c, "dron", k, 30)
        nac7 = self.acum_nac[k + 1] - self.acum_nac[max(0, k - 6)]
        vv = self._vec
        conf_v = sum(vv(c, "v40", cat, k, 7) for cat in ("comb", "atq", "amen"))
        conf365 = sum(w(c, cat, k, 365) for cat in ("oper", "comb", "atq", "amen"))
        manana = self.dias[k] + timedelta(days=1)
        ds = manana.weekday()
        ind = self.ind[c]
        dec2 = sum(ind[k - j] * 0.5 ** (j / 2) for j in range(min(k + 1, 21)) if ind[k - j])
        dec7 = sum(ind[k - j] * 0.5 ** (j / 7) for j in range(min(k + 1, 60)) if ind[k - j])
        if hasattr(self, "acum_v"):
            a = self.acum_v[("v40", "dron")][c]
            vdia = [a[k + 1 - j] - a[k - j] for j in range(min(k + 1, 15))]
        else:
            vdia = [sum(self.ind[v][k - j] for v in self.L.v40[c]) for j in range(min(k + 1, 15))]
        vdec3 = sum(x * 0.5 ** (j / 3) for j, x in enumerate(vdia) if x)
        dep3 = dep[k + 1] - dep[max(0, k - 2)] - w(c, "dron", k, 3)
        dep365 = dep[k + 1] - dep[max(0, k - 364)] - w(c, "dron", k, 365)
        nac1 = self.acum_nac[k + 1] - self.acum_nac[k]
        return [
            w(c, "dron", k, 1), w(c, "dron", k, 3), w(c, "dron", k, 7), w(c, "dron", k, 30),
            w(c, "dron", k, 90), w(c, "dron", k, 365), math.log1p(min(desde, 400)),
            vv(c, "v40", "dron", k, 3), vv(c, "v40", "dron", k, 7),
            vv(c, "v40", "dron", k, 30), vv(c, "v100", "dron", k, 7),
            vv(c, "v100", "dron", k, 30),
            dep7, dep30, nac7 / 10.0,
            w(c, "oper", k, 3), w(c, "oper", k, 7), vv(c, "v40", "oper", k, 7),
            w(c, "comb", k, 7), w(c, "atq", k, 7), w(c, "atq", k, 30), w(c, "amen", k, 7), w(c, "amen", k, 30),
            conf_v, math.log1p(conf365),
            w(c, "gdc", k, 7), w(c, "gdc", k, 30), vv(c, "v40", "gdc", k, 7), math.log1p(w(c, "gdc", k, 365)),
            math.sin(2 * math.pi * ds / 7), math.cos(2 * math.pi * ds / 7), luna_iluminada(manana),
            w(c, "dron", k, 14), dec2, dec7, vdia[0] if vdia else 0, vdec3,
            dep3, dep365, nac1,
        ]

# --------------------------------------------------------------------------
# Modelo de arboles (LightGBM exportado a JSON) en Python puro
# --------------------------------------------------------------------------

def _hoja(nodo, x):
    while "leaf_value" not in nodo:
        v = x[nodo["split_feature"]]
        if nodo.get("decision_type", "<=") == "<=":
            ir_izq = v <= nodo["threshold"]
        else:
            ir_izq = v == nodo["threshold"]
        nodo = nodo["left_child"] if ir_izq else nodo["right_child"]
    return nodo["leaf_value"]


def predecir(modelo, x):
    if modelo["tipo"] == "logistica":
        z = modelo["intercepto"]
        for xi, mu, sd, b in zip(x, modelo["media"], modelo["desv"], modelo["coef"]):
            z += b * (xi - mu) / sd
    else:
        z = sum(_hoja(t, x) for t in modelo["arboles"])
    p = 1 / (1 + math.exp(-max(-35, min(35, z))))
    cal = modelo.get("calibracion")
    if cal and "a" in cal:            # Platt: conserva el orden de los municipios
        zz = cal["a"] * math.log(max(1e-7, min(1 - 1e-7, p)) / (1 - max(1e-7, min(1 - 1e-7, p)))) + cal["b"]
        return 1 / (1 + math.exp(-max(-35, min(35, zz))))
    if cal:                           # isotonica: puntos (p_modelo, p_real)
        xs, ys = cal["x"], cal["y"]
        if p <= xs[0]:
            return ys[0]
        for i in range(1, len(xs)):
            if p <= xs[i]:
                f = (p - xs[i - 1]) / (xs[i] - xs[i - 1] or 1)
                return ys[i - 1] + f * (ys[i] - ys[i - 1])
        return ys[-1]
    return p

# --------------------------------------------------------------------------
# De noticias y eventos a conteos diarios
# --------------------------------------------------------------------------

def sumar(conteos, dia, cod, cat, n=1):
    clave = (dia, cod, cat)
    conteos[clave] = conteos.get(clave, 0) + n


def contar_noticia(texto, dia_iso, L, conteos):
    """Clasifica una noticia y suma sus categorias en los municipios que nombra.
    Devuelve (categorias, codigos) o None si no es relevante."""
    cats = clasificar(texto)
    if not cats:
        return None
    cods = L.en_texto(texto)
    if not cods and es_extranjera(texto):
        return None
    for c in cods:
        for cat in cats:
            sumar(conteos, dia_iso, c, cat)
    return cats, cods


def fila_gdelt1(f, L):
    """Fila de GDELT 1.0 (58 columnas). Devuelve (dia_iso, cod) si es un evento de conflicto material
    ubicado en una ciudad colombiana, si no None."""
    if len(f) != 58 or f[51] != "CO" or f[29] != "4" or f[49] != "4":
        return None
    try:
        lat, lon = float(f[53]), float(f[54])
    except ValueError:
        return None
    cod = L.mas_cercano(lat, lon, 25)
    if not cod:
        return None
    d = f[56]
    return "%s-%s-%s" % (d[:4], d[4:6], d[6:8]), cod


def conteos_a_json(conteos):
    out = {}
    for (dia, cod, cat), n in conteos.items():
        out.setdefault(dia, {}).setdefault(cod, {})[cat] = n
    return out


def json_a_conteos(obj):
    return {(dia, cod, cat): n for dia, mm in obj.items() for cod, cc in mm.items() for cat, n in cc.items()}
