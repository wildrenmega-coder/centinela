"""Las 34 señales por subestación, con las mismas reglas del entrenamiento.

Distancias en km con una proyección plana fija (111,2 km por grado y cos 4,5° en longitud).
El tiempo se cuenta en bloques de 10 minutos: en el momento t solo entra lo que pasó antes de t.
"""
import numpy as np


KX = 111.2 * np.cos(np.radians(4.5))
KY = 111.2
ANILLOS = [(0, 10), (10, 20), (20, 40), (40, 80)]
NOMBRES = ["n_0_10km_10m", "n_0_10km_30m", "n_0_10km_60m", "n_10_20km_10m", "n_10_20km_30m", "n_10_20km_60m",
           "n_20_40km_10m", "n_20_40km_30m", "n_20_40km_60m", "n_40_80km_10m", "n_40_80km_30m", "n_40_80km_60m",
           "dist_min_30m", "acercamiento_km", "dist_centro_tormenta", "dist_proyectada_30m", "velocidad_acercamiento_kmh",
           "region_30m", "energia_40km_30m", "nube_min_10km", "nube_min_25km", "nube_min_50km", "frac_fria_25km",
           "frac_muy_fria_25km", "nube_media_25km", "enfriamiento_60m", "enfriamiento_10km_60m", "cape", "li", "ki", "tt",
           "si", "hora_sin", "hora_cos"]


def xy(lat, lon):
    return np.asarray(lon) * KX, np.asarray(lat) * KY


class Subestaciones:
    def __init__(self, subs):
        self.lat = np.array([s["lat"] for s in subs])
        self.lon = np.array([s["lon"] for s in subs])
        self.x, self.y = xy(self.lat, self.lon)
        self._vec = {}

    def vecinos(self, lat, lon, radio):
        """Para cada subestación, índices y distancias de los píxeles a menos de `radio` km (se guarda por rejilla)."""
        k = (len(lat), radio, float(np.nanmean(lat)))
        if k not in self._vec:
            from scipy.spatial import cKDTree
            px, py = xy(lat, lon)
            ok = np.isfinite(px) & np.isfinite(py)
            idx = np.nonzero(ok)[0]
            arbol = cKDTree(np.column_stack([px[idx], py[idx]]))
            out = []
            for x0, y0, cerca in zip(self.x, self.y, arbol.query_ball_point(np.column_stack([self.x, self.y]), radio)):
                j = idx[np.array(cerca, int)]
                out.append((j, np.hypot(px[j] - x0, py[j] - y0)))
            self._vec[k] = out
        return self._vec[k]


def estad_nubes(S, nub):
    """Por subestación: mínimo a 10, 25 y 50 km; fracción < 235 K y < 220 K y media a 25 km (píxeles de 2 km)."""
    o = np.full((len(S.x), 6), np.nan)
    if nub is None:
        return o
    bt = nub["bt"]
    for i, (j, d) in enumerate(S.vecinos(nub["lat"], nub["lon"], 50)):
        v = bt[j]
        ok = ~np.isnan(v)
        for c, r in enumerate((10, 25, 50)):
            m = ok & (d < r)
            if m.any():
                o[i, c] = v[m].min()
        m = ok & (d < 25)
        if m.any():
            o[i, 3], o[i, 4], o[i, 5] = np.mean(v[m] < 235), np.mean(v[m] < 220), v[m].mean()
    return o


def estad_dsi(S, dsi):
    """Por subestación: promedio de CAPE, LI, KI, TT y SI en los píxeles despejados a menos de 60 km."""
    o = np.full((len(S.x), 5), np.nan)
    if dsi is None:
        return o
    for i, (j, d) in enumerate(S.vecinos(dsi["lat"], dsi["lon"], 60)):
        for c, k in enumerate(["cape", "li", "ki", "tt", "si"]):
            v = dsi[k][j]
            v = v[np.isfinite(v)]
            if len(v):
                o[i, c] = v.mean()
    return o


def _glm(S, t, R):
    """Señales del GLM. R: columnas t, lat, lon, energía (fJ)."""
    n = len(S.x)
    f = {k: np.zeros(n) for k in NOMBRES[:19]}
    for k in ["acercamiento_km", "dist_centro_tormenta", "dist_proyectada_30m", "velocidad_acercamiento_kmh"]:
        f[k][:] = np.nan
    f["dist_min_30m"][:] = 200
    R = R[(R[:, 0] >= t - 3600) & (R[:, 0] < t)]
    if len(R):
        rx, ry = xy(R[:, 1], R[:, 2])
        edad = t - R[:, 0]  # segundos, 1..3600
        for i in range(n):
            dx, dy = rx - S.x[i], ry - S.y[i]
            d = np.hypot(dx, dy)
            c = d < 150
            if not c.any():
                continue
            d_, e_, dx_, dy_, en = d[c], edad[c], dx[c], dy[c], R[c, 3]
            for a, b in ANILLOS:
                m = (d_ >= a) & (d_ < b)
                for w in (10, 30, 60):
                    f[f"n_{a}_{b}km_{w}m"][i] = np.count_nonzero(m & (e_ <= w * 60))
            u30 = e_ <= 1800
            if (u30 & (d_ < 80)).any():
                f["dist_min_30m"][i] = d_[u30 & (d_ < 80)].min()
            a10 = (e_ <= 600) & (d_ < 80)
            p40 = (e_ > 600) & (e_ <= 2400) & (d_ < 80)
            if a10.any() and p40.any():
                f["acercamiento_km"][i] = d_[a10].mean() - d_[p40].mean()
            A = (e_ <= 600) & (d_ < 60)
            Bm = (e_ > 1200) & (e_ <= 1800) & (d_ < 60)
            if A.any():
                ax, ay = dx_[A].mean(), dy_[A].mean()
                f["dist_centro_tormenta"][i] = np.hypot(ax, ay)
                if Bm.any():
                    bx, by = dx_[Bm].mean(), dy_[Bm].mean()
                    f["dist_proyectada_30m"][i] = np.hypot(ax + (ax - bx) * 1.5, ay + (ay - by) * 1.5)
                    f["velocidad_acercamiento_kmh"][i] = (np.hypot(bx, by) - np.hypot(ax, ay)) * 3
            f["region_30m"][i] = np.count_nonzero(u30)
            f["energia_40km_30m"][i] = np.log1p(en[u30 & (d_ < 40)].sum())
    return f


def vector(S, t, R, nubes_ahora, nubes_antes, dsi):
    """Matriz (subestaciones x 34) en el orden de NOMBRES.
    nubes_*: salida de estad_nubes (imagen de la hora y la de una hora antes); dsi: salida de estad_dsi."""
    n = len(S.x)
    f = _glm(S, t, R)
    a = nubes_ahora if nubes_ahora is not None else np.full((n, 6), np.nan)
    b = nubes_antes if nubes_antes is not None else np.full((n, 6), np.nan)
    for c, k in enumerate(["nube_min_10km", "nube_min_25km", "nube_min_50km", "frac_fria_25km", "frac_muy_fria_25km", "nube_media_25km"]):
        f[k] = a[:, c]
    f["enfriamiento_60m"] = a[:, 1] - b[:, 1]
    f["enfriamiento_10km_60m"] = a[:, 0] - b[:, 0]
    d = dsi if dsi is not None else np.full((n, 5), np.nan)
    for c, k in enumerate(["cape", "li", "ki", "tt", "si"]):
        f[k] = d[:, c]
    h = ((t / 3600.0) - 5) % 24  # hora de Colombia
    f["hora_sin"] = np.full(n, np.sin(2 * np.pi * h / 24))
    f["hora_cos"] = np.full(n, np.cos(2 * np.pi * h / 24))
    return np.column_stack([f[k] for k in NOMBRES]).astype(np.float64)


def etiqueta(S, t, R):
    """1 si cayó al menos un rayo a menos de 15 km en los 30 minutos siguientes a t."""
    R = R[(R[:, 0] >= t) & (R[:, 0] < t + 1800)]
    y = np.zeros(len(S.x), int)
    if len(R):
        rx, ry = xy(R[:, 1], R[:, 2])
        for i in range(len(S.x)):
            y[i] = np.any(np.hypot(rx - S.x[i], ry - S.y[i]) < 15)
    return y


def resumen_rayos(S, t, R):
    """Para el panel: rayos a menos de 20 km en 30 min y distancia al más cercano (200 si ninguno a <80 km)."""
    R = R[(R[:, 0] >= t - 1800) & (R[:, 0] < t)]
    n = np.zeros(len(S.x), int)
    d = np.full(len(S.x), 200.0)
    if len(R):
        rx, ry = xy(R[:, 1], R[:, 2])
        for i in range(len(S.x)):
            dd = np.hypot(rx - S.x[i], ry - S.y[i])
            n[i] = np.count_nonzero(dd < 20)
            if (dd < 80).any():
                d[i] = dd.min()
    return n, d


def respuesta(S, t, R):
    """Distancia (km) del rayo más cercano en los 30 minutos siguientes a t (inf si ninguno a menos de 80 km)."""
    R = R[(R[:, 0] >= t) & (R[:, 0] < t + 1800)]
    d = np.full(len(S.x), np.inf)
    if len(R):
        rx, ry = xy(R[:, 1], R[:, 2])
        for i in range(len(S.x)):
            dd = np.hypot(rx - S.x[i], ry - S.y[i])
            if (dd < 80).any():
                d[i] = dd.min()
    return d
