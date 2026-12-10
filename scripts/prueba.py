"""Prueba día a día "sin ver el futuro" y modelo nuevo con todo el historial.

Uso: python scripts/prueba.py --hist hist --desde 2026-07-01 --salida salida

- Semana por semana, entrena un modelo SOLO con los días anteriores a esa semana y predice cada día de la semana.
  Así cada predicción se hace sin saber lo que iba a pasar, como si fuera en vivo.
- Compara cada día con lo que vio el satélite (rayo a menos de 15 km en los 30 minutos siguientes)
  y con la regla simple (rayo a menos de 20 km en los últimos 10 minutos).
- Al final entrena el modelo con todos los días y lo exporta en el formato de data/modelo.json.
Escribe salida/prueba/resumen.json, salida/prueba/AAAA-MM.json (alertas día por día) y salida/modelo_nuevo.json.
"""
import argparse
import json
import os
import sys
from datetime import datetime, timedelta

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import modelo  # noqa: E402
import rasgos  # noqa: E402
from reentrenar import auc, exportar_lgb  # noqa: E402

ROJO, AMARILLO = 0.34, 0.07
PARAMS = {"objective": "binary", "learning_rate": 0.05, "num_leaves": 15, "min_data_in_leaf": 100, "lambda_l2": 1.0,
          "verbose": -1, "seed": 0, "deterministic": True, "num_threads": 4}
RONDAS = 300


def entrenar(X, y, w):
    import lightgbm as lgb
    return lgb.train(PARAMS, lgb.Dataset(X, y, weight=w), num_boost_round=RONDAS)


def conteo(a, y, w):
    return [round(float(w[a & (y == 1)].sum())), round(float(w[a & (y == 0)].sum())), round(float(w[~a & (y == 1)].sum()))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hist", default="hist")
    ap.add_argument("--desde", default="2026-07-01")
    ap.add_argument("--salida", default="salida")
    ap.add_argument("--sitio", default=".")
    a = ap.parse_args()
    v1 = json.load(open(os.path.join(a.sitio, "data/modelo.json")))
    os.makedirs(os.path.join(a.salida, "prueba"), exist_ok=True)
    dias = sorted(f[:10] for f in os.listdir(a.hist) if f.endswith(".npz"))
    Z = {d: dict(np.load(os.path.join(a.hist, f"{d}.npz"))) for d in dias}
    print(f"{len(dias)} días: {dias[0]} a {dias[-1]}; filas: {sum(len(z['y']) for z in Z.values()):,}")
    pegar = lambda ds, k: np.concatenate([Z[d][k] for d in ds])  # noqa: E731
    r20 = [rasgos.NOMBRES.index("n_0_10km_10m"), rasgos.NOMBRES.index("n_10_20km_10m")]

    prueba = [d for d in dias if d >= a.desde]
    porDia, meses, semanas = [], {}, []
    inicio = datetime.strptime(prueba[0], "%Y-%m-%d")
    while True:
        fin = inicio + timedelta(days=7)
        sem = [d for d in prueba if inicio.strftime("%Y-%m-%d") <= d < fin.strftime("%Y-%m-%d")]
        if not sem:
            if inicio.strftime("%Y-%m-%d") > prueba[-1]:
                break
            inicio = fin; continue
        antes = [d for d in dias if d < sem[0]]
        bst = entrenar(pegar(antes, "X"), pegar(antes, "y"), pegar(antes, "w"))
        semanas.append({"desde": sem[0], "hasta": sem[-1], "dias_entrenamiento": len(antes), "entrenado_hasta": antes[-1]})
        for d in sem:
            z = Z[d]
            p = bst.predict(z["X"])
            y, w = z["y"].astype(int), z["w"].astype(float)
            regla = (z["X"][:, r20].sum(1) > 0)
            r, am = p >= ROJO, p >= AMARILLO
            porDia.append({"fecha": d, "casos": round(float(w[y == 1].sum())), "rojo": conteo(r, y, w), "amarillo": conteo(am, y, w),
                           "regla": conteo(regla, y, w), "auc": round(auc(p, y, w), 4), "entrenado_hasta": antes[-1]})
            k = am | (y == 1)
            lvl = np.where(r, 2, np.where(am, 1, 0))
            filas = [[int(t), int(si), int(l), int(round(pp * 1000)), int(yy), (round(float(dd), 1) if dd < 999 else None)]
                     for t, si, l, pp, yy, dd in zip(z["t"][k], z["si"][k], lvl[k], p[k], y[k], z["da"][k])]
            meses.setdefault(d[:7], {})[d] = filas
            x = porDia[-1]
            print(f"{d}: casos {x['casos']}, CSI rojo {csi(x['rojo']):.3f}, regla {csi(x['regla']):.3f}", flush=True)
        inicio = fin

    tot = lambda k: [sum(x[k][i] for x in porDia) for i in range(3)]  # noqa: E731
    resumen = {"desde": prueba[0], "hasta": prueba[-1], "dias": len(porDia), "historial_desde": dias[0],
               "umbral_rojo": ROJO, "umbral_amarillo": AMARILLO, "rojo": tot("rojo"), "amarillo": tot("amarillo"),
               "regla": tot("regla"), "por_dia": porDia, "semanas": semanas,
               "metodo": "Cada semana se entrena un modelo nuevo solo con los días anteriores y se prueba con los 7 días siguientes, sin ver lo que iba a pasar."}
    resumen["csi_rojo"], resumen["csi_regla"] = round(csi(resumen["rojo"]), 4), round(csi(resumen["regla"]), 4)
    with open(os.path.join(a.salida, "prueba", "resumen.json"), "w") as f:
        json.dump(resumen, f, separators=(",", ":"))
    for m, v in meses.items():
        with open(os.path.join(a.salida, "prueba", f"{m}.json"), "w") as f:
            json.dump(v, f, separators=(",", ":"))
    print("CSI rojo total", resumen["csi_rojo"], "regla", resumen["csi_regla"])

    # modelo final con todo el historial
    bst = entrenar(pegar(dias, "X"), pegar(dias, "y"), pegar(dias, "w"))
    M = {"features": v1["features"], "base": 0.0, "version": int(v1.get("version", 1)) + 1, "trees": exportar_lgb(bst),
         "meta": {**v1.get("meta", {}), "datos": f"{dias[0]} a {dias[-1]}", "dias": len(dias),
                  "csi_prueba": resumen["csi_rojo"], "csi_regla": resumen["csi_regla"]}}
    Xc = Z[dias[-1]]["X"][:2000]
    dif = np.abs(modelo.margen(M, Xc) - bst.predict(Xc, raw_score=True)).max()
    assert dif < 1e-6, f"exportación no coincide: {dif}"
    with open(os.path.join(a.salida, "modelo_nuevo.json"), "w") as f:
        json.dump(M, f, separators=(",", ":"))
    print("Modelo nuevo:", len(M["trees"]), "árboles")


def csi(c):
    return c[0] / max(1, c[0] + c[1] + c[2])


if __name__ == "__main__":
    main()
