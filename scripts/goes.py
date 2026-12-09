"""Acceso a los datos públicos del GOES-19 en AWS (sin cuenta ni llaves).

- GLM-L2-LCFA: destellos (rayos), un archivo cada 20 s.
- ABI-L2-CMIPF banda 13: temperatura del tope de las nubes, disco completo cada 10 min.
- ABI-L2-DSIF: índices de estabilidad del aire (CAPE, LI, KI, TT, SI), cada 10 min.
"""
import io
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import h5py
import numpy as np

B = "https://noaa-goes19.s3.amazonaws.com/"
CAJA = (-4.3, 12.6, -79.2, -66.8)  # lat mín, lat máx, lon mín, lon máx
# Rejilla regular de 0,03° sobre la caja (la misma de nubes.png)
GW, GH = 413, 563
GLON = CAJA[2] + (np.arange(GW) + 0.5) * (CAJA[3] - CAJA[2]) / GW
GLAT = CAJA[1] - (np.arange(GH) + 0.5) * (CAJA[1] - CAJA[0]) / GH


def _get(url, intentos=4):
    for i in range(intentos):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return r.read()
        except Exception:
            if i == intentos - 1:
                raise
            time.sleep(1.5 * (i + 1))


def listar(prefijo):
    claves, token = [], None
    while True:
        url = B + f"?list-type=2&prefix={prefijo}" + (f"&continuation-token={urllib.parse.quote(token)}" if token else "")
        xml = _get(url).decode()
        claves += re.findall(r"<Key>([^<]+)</Key>", xml)
        m = re.search(r"<NextContinuationToken>([^<]+)</NextContinuationToken>", xml)
        if not m:
            return claves
        token = m.group(1)


def t_inicio(clave):
    """Hora de inicio del archivo (segundos Unix) a partir de su nombre."""
    s = re.search(r"_s(\d{4})(\d{3})(\d{2})(\d{2})(\d{2})(\d)", clave)
    y, j, h, mi, se, _ = (int(x) for x in s.groups())
    d = datetime(y, 1, 1, tzinfo=timezone.utc).timestamp() + (j - 1) * 86400
    return int(d + h * 3600 + mi * 60 + se)


def t_fin(clave):
    s = re.search(r"_e(\d{4})(\d{3})(\d{2})(\d{2})(\d{2})(\d)", clave)
    y, j, h, mi, se, _ = (int(x) for x in s.groups())
    d = datetime(y, 1, 1, tzinfo=timezone.utc).timestamp() + (j - 1) * 86400
    return int(d + h * 3600 + mi * 60 + se)


def _horas(desde, hasta):
    t = int(desde // 3600) * 3600
    while t <= hasta:
        d = datetime.fromtimestamp(t, timezone.utc)
        yield d.year, d.timetuple().tm_yday, d.hour
        t += 3600


def claves_producto(producto, desde, hasta, filtro=None):
    """Claves del producto cuyo inicio está en [desde, hasta)."""
    out = []
    for y, j, h in _horas(desde, hasta):
        for k in listar(f"{producto}/{y}/{j:03d}/{h:02d}/"):
            if filtro and filtro not in k:
                continue
            if desde <= t_inicio(k) < hasta:
                out.append(k)
    return sorted(out, key=t_inicio)


# ---------------- GLM ----------------
def _sin_signo(d):
    v = d[()].astype(np.int64)
    if str(d.attrs.get("_Unsigned", b"")).strip("b'") == "true":
        v = np.where(v < 0, v + 65536, v)
    return v


def leer_glm(clave):
    """Destellos dentro de la caja: columnas t (inicio del archivo), lat, lon, energía en fJ."""
    datos = _get(B + clave)
    with h5py.File(io.BytesIO(datos), "r") as h:
        lat, lon = h["flash_lat"][()], h["flash_lon"][()]
        e = h["flash_energy"]
        energia = (_sin_signo(e) * float(e.attrs["scale_factor"][0]) + float(e.attrs["add_offset"][0])) * 1e15
    dentro = (lat >= CAJA[0]) & (lat <= CAJA[1]) & (lon >= CAJA[2]) & (lon <= CAJA[3])
    n = int(dentro.sum())
    return np.column_stack([np.full(n, t_inicio(clave), float), lat[dentro], lon[dentro], energia[dentro]])


def leer_glm_varios(claves, hilos=16):
    if not claves:
        return np.zeros((0, 4))
    with ThreadPoolExecutor(hilos) as ex:
        partes = list(ex.map(leer_glm, claves))
    return np.vstack(partes)


# ---------------- ABI: proyección geoestacionaria ----------------
def _latlon_a_xy(lat, lon, p):
    """Ángulos de barrido (rad) del ABI para puntos lat/lon (fórmula de la guía GOES-R PUG)."""
    H = p["h"] + p["a"]
    a, b, lon0 = p["a"], p["b"], np.radians(p["lon0"])
    phi, lam = np.radians(lat), np.radians(lon)
    e2 = (a * a - b * b) / (a * a)
    phic = np.arctan((b * b) / (a * a) * np.tan(phi))
    rc = b / np.sqrt(1 - e2 * np.cos(phic) ** 2)
    sx = H - rc * np.cos(phic) * np.cos(lam - lon0)
    sy = -rc * np.cos(phic) * np.sin(lam - lon0)
    sz = rc * np.sin(phic)
    y = np.arctan(sz / sx)
    x = np.arcsin(-sy / np.sqrt(sx * sx + sy * sy + sz * sz))
    return x, y


def _proy(h):
    g = h["goes_imager_projection"].attrs
    return {"h": float(g["perspective_point_height"][0]), "a": float(g["semi_major_axis"][0]),
            "b": float(g["semi_minor_axis"][0]), "lon0": float(g["longitude_of_projection_origin"][0])}


def _ejes(h):
    xs = h["x"][()] * float(h["x"].attrs["scale_factor"][0]) + float(h["x"].attrs["add_offset"][0])
    ys = h["y"][()] * float(h["y"].attrs["scale_factor"][0]) + float(h["y"].attrs["add_offset"][0])
    return xs, ys


def _indices(h, lat, lon):
    xs, ys = _ejes(h)
    x, y = _latlon_a_xy(lat, lon, _proy(h))
    ix = np.clip(np.rint((x - xs[0]) / (xs[1] - xs[0])).astype(int), 0, len(xs) - 1)
    iy = np.clip(np.rint((y - ys[0]) / (ys[1] - ys[0])).astype(int), 0, len(ys) - 1)
    return iy, ix


def _xy_a_latlon(X, Y, p):
    """Inverso de _latlon_a_xy: centro de cada píxel del ABI en lat/lon (NaN fuera del disco)."""
    H = p["h"] + p["a"]
    a, b, l0 = p["a"], p["b"], np.radians(p["lon0"])
    A = np.sin(X) ** 2 + np.cos(X) ** 2 * (np.cos(Y) ** 2 + a * a / (b * b) * np.sin(Y) ** 2)
    Bq = -2 * H * np.cos(X) * np.cos(Y)
    C = H * H - a * a
    with np.errstate(invalid="ignore"):
        rs = (-Bq - np.sqrt(Bq * Bq - 4 * A * C)) / (2 * A)
        sx, sy, sz = rs * np.cos(X) * np.cos(Y), -rs * np.sin(X), rs * np.cos(X) * np.sin(Y)
        lat = np.degrees(np.arctan(a * a / (b * b) * sz / np.sqrt((H - sx) ** 2 + sy * sy)))
        lon = np.degrees(l0 - np.arctan(sy / (H - sx)))
    return lat, lon


def _recorte(h):
    """Filas y columnas del disco completo que cubren la caja con 1° de margen, y su lat/lon."""
    LA, LO = np.meshgrid(np.linspace(CAJA[0] - 1, CAJA[1] + 1, 80), np.linspace(CAJA[2] - 1, CAJA[3] + 1, 80), indexing="ij")
    iy, ix = _indices(h, LA, LO)
    y0, y1, x0, x1 = iy.min(), iy.max() + 1, ix.min(), ix.max() + 1
    xs, ys = _ejes(h)
    X, Y = np.meshgrid(xs[x0:x1], ys[y0:y1])
    lat, lon = _xy_a_latlon(X, Y, _proy(h))
    return (y0, y1, x0, x1), lat, lon


def _escalar(d, sl):
    raw = d[sl].astype(np.int64)
    falta = d.attrs["_FillValue"][0]
    if raw.min() < 0:  # int16 sin signo
        raw = np.where(raw < 0, raw + 65536, raw)
        falta = int(falta) + 65536 if int(falta) < 0 else int(falta)
    v = raw * float(d.attrs["scale_factor"][0]) + float(d.attrs["add_offset"][0])
    return np.where(raw == falta, np.nan, v)


def leer_nubes(clave):
    """Banda 13 (K) en los píxeles nativos de 2 km alrededor de Colombia, más la rejilla de 0,03° para el mapa."""
    datos = _get(B + clave)
    with h5py.File(io.BytesIO(datos), "r") as h:
        (y0, y1, x0, x1), lat, lon = _recorte(h)
        bt = _escalar(h["CMI"], np.s_[y0:y1, x0:x1])
        LA, LO = np.meshgrid(GLAT, GLON, indexing="ij")
        iy, ix = _indices(h, LA, LO)
        rejilla = bt[np.clip(iy - y0, 0, y1 - y0 - 1), np.clip(ix - x0, 0, x1 - x0 - 1)].astype(np.float32)
    return {"bt": bt.ravel(), "lat": lat.ravel(), "lon": lon.ravel(), "rejilla": rejilla}


def leer_dsi(clave):
    """CAPE, LI, KI, TT, SI en los píxeles nativos de 10 km alrededor de Colombia (NaN donde hay nubes)."""
    datos = _get(B + clave)
    with h5py.File(io.BytesIO(datos), "r") as h:
        (y0, y1, x0, x1), lat, lon = _recorte(h)
        out = {"lat": lat.ravel(), "lon": lon.ravel()}
        for k in ["CAPE", "LI", "KI", "TT", "SI"]:
            out[k.lower()] = _escalar(h[k], np.s_[y0:y1, x0:x1]).ravel()
    return out


def nubes_png(bt):
    """Codifica la rejilla en gris: v = (K - 180) / 0,55; 255 = sin dato (como lo lee app.js)."""
    from PIL import Image
    v = np.clip(np.rint((bt - 180) / 0.55), 0, 254)
    v = np.where(np.isnan(bt), 255, v).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(v, "L").save(buf, "PNG", optimize=True)
    return buf.getvalue()
