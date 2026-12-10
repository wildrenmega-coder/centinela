"""Calcula, día por día, las 34 señales y la respuesta real para fechas pasadas (para probar y entrenar).

Uso: python scripts/historico.py --desde 2026-06-01 --hasta 2026-06-08 --salida hist
Escribe hist/AAAA-MM-DD.npz por día (hora de Colombia), cada 10 minutos y para las 382 subestaciones.
Se guardan todas las filas con tormenta cerca (rayos a menos de 80 km en la última hora, nubes de tormenta
o rayo en los 30 minutos siguientes) y una muestra del 10 % de las demás, con peso 10.
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import goes  # noqa: E402
import rasgos  # noqa: E402

COL = timezone(timedelta(hours=-5))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--desde", required=True)
    ap.add_argument("--hasta", required=True, help="incluido")
    ap.add_argument("--salida", default="hist")
    ap.add_argument("--sitio", default=".")
    ap.add_argument("--pasos", type=int, default=144, help="solo para pruebas")
    a = ap.parse_args()
    os.makedirs(a.salida, exist_ok=True)
    S = rasgos.Subestaciones(json.load(open(os.path.join(a.sitio, "data/subs.json"))))
    d = datetime.strptime(a.desde, "%Y-%m-%d").replace(tzinfo=COL)
    fin = datetime.strptime(a.hasta, "%Y-%m-%d").replace(tzinfo=COL)
    nubes, dsi = {}, {}

    def hora(H):
        if H not in nubes:
            try:
                k = goes.claves_producto("ABI-L2-CMIPF", H, H + 120, "M6C13")
                nubes[H] = rasgos.estad_nubes(S, goes.leer_nubes(k[0])) if k else None
            except Exception as e:
                print("nubes", H, e); nubes[H] = None
            try:
                k = goes.claves_producto("ABI-L2-DSIF", H, H + 120)
                dsi[H] = rasgos.estad_dsi(S, goes.leer_dsi(k[0])) if k else None
            except Exception as e:
                print("dsi", H, e); dsi[H] = None
        return nubes[H], dsi[H]

    ix = {k: i for i, k in enumerate(rasgos.NOMBRES)}
    n60 = [ix[f"n_{x}_{y}km_60m"] for x, y in rasgos.ANILLOS]
    rng = np.random.default_rng(0)
    while d <= fin:
        dia = d.strftime("%Y-%m-%d")
        ruta = os.path.join(a.salida, f"{dia}.npz")
        if os.path.exists(ruta):
            d += timedelta(days=1); continue
        t0 = int(d.timestamp()); ini = time.time()
        R = goes.leer_glm_varios(goes.claves_producto("GLM-L2-LCFA", t0 - 3660, t0 + 86400 + 1860), 32)
        if len(R) == 0:
            print(dia, "sin datos del GLM"); d += timedelta(days=1); continue
        Xs, ys, ws, ts, sis, das = [], [], [], [], [], []
        for t in range(t0, t0 + 600 * a.pasos, 600):
            H = int((t - 660) // 3600) * 3600
            na, dd = hora(H)
            nb, _ = hora(H - 3600)
            X = rasgos.vector(S, t, R, na, nb, dd)
            da = rasgos.respuesta(S, t, R)
            y = (da < 15).astype(np.int8)
            cerca = (X[:, n60].sum(1) > 0) | (np.nan_to_num(X[:, ix["frac_fria_25km"]]) > 0) | (y == 1) | (da < 80)
            otra = ~cerca & (rng.random(len(y)) < 0.10)
            k = cerca | otra
            Xs.append(X[k]); ys.append(y[k]); ws.append(np.where(cerca, 1.0, 10.0)[k]); ts.append(np.full(k.sum(), t))
            sis.append(np.nonzero(k)[0]); das.append(np.minimum(da, 999)[k])
        np.savez_compressed(ruta, X=np.vstack(Xs).astype(np.float32), y=np.concatenate(ys), w=np.concatenate(ws).astype(np.float32),
                            t=np.concatenate(ts).astype(np.int64), si=np.concatenate(sis).astype(np.int16), da=np.concatenate(das).astype(np.float32))
        for H in [h for h in nubes if h < t0 - 7200]:
            nubes.pop(H, None); dsi.pop(H, None)
        print(f"{dia}: {len(R)} rayos, {sum(len(v) for v in ys)} filas, {int(sum(v.sum() for v in ys))} con rayo, {time.time() - ini:.0f} s", flush=True)
        d += timedelta(days=1)


if __name__ == "__main__":
    main()
