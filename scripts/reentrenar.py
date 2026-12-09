"""Reentrenamiento diario (madrugada, hora de Colombia).

Uso: python scripts/reentrenar.py --estado estado

- Estudia los días en vivo que ya tienen respuesta (hasta 14) y le agrega 10 árboles al modelo vigente,
  que corrigen sus errores recientes (boosting que arranca desde las predicciones del modelo vigente).
- Presenta un examen con el último día completo, que no usó para estudiar. El modelo vigente presenta el mismo.
- El candidato se queda solo si su acierto (CSI, alerta roja) no es menor y su AUC no baja más de 0,002.
"""
import argparse
import copy
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import modelo  # noqa: E402

ROJO = 0.34
COL = timezone(timedelta(hours=-5))
ARBOLES_NUEVOS = 10
MAX_ARBOLES = 450


def leer(ruta, defecto):
    try:
        with open(ruta) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return defecto


def escribir(ruta, obj):
    tmp = ruta + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, separators=(",", ":"))
    os.replace(tmp, ruta)


def cargar_dias(E, dias):
    X, y, w = [], [], []
    for d in dias:
        z = np.load(os.path.join(E, "filas", f"{d}.npz"))
        X.append(z["X"].astype(np.float64)); y.append(z["y"].astype(int)); w.append(z["w"].astype(np.float64))
    return np.vstack(X), np.concatenate(y), np.concatenate(w)


def csi(p, y, w):
    a = p >= ROJO
    tp, fp, fn = w[a & (y == 1)].sum(), w[a & (y == 0)].sum(), w[~a & (y == 1)].sum()
    return tp / max(1e-9, tp + fp + fn)


def auc(p, y, w):
    """AUC con pesos (Mann-Whitney; los empates cuentan la mitad)."""
    _, idx = np.unique(p, return_inverse=True)
    wp = np.bincount(idx, w * (y == 1))
    wn = np.bincount(idx, w * (y == 0))
    debajo = np.cumsum(wn) - wn
    return float(np.sum(wp * (debajo + 0.5 * wn)) / max(1e-12, wp.sum() * wn.sum()))


def exportar_lgb(bst):
    """Árboles de LightGBM al formato de data/modelo.json: [señal, umbral, faltante_a_la_izq, izq, der, hoja, valor]."""
    arboles = []
    for info in bst.dump_model()["tree_info"]:
        nodos = []

        def rec(n):
            i = len(nodos)
            nodos.append(None)
            if "split_index" not in n:
                nodos[i] = [0, 0.0, 0, 0, 0, 1, float(n["leaf_value"])]
                return i
            umbral = float(n["threshold"])
            if n.get("missing_type") == "NaN":
                ml = 1 if n["default_left"] else 0
            else:  # sin faltantes al entrenar: LightGBM trata el faltante como 0
                ml = 1 if 0.0 <= umbral else 0
            iz = rec(n["left_child"])
            de = rec(n["right_child"])
            nodos[i] = [int(n["split_feature"]), umbral, ml, iz, de, 0, 0.0]
            return i

        rec(info["tree_structure"])
        arboles.append(nodos)
    return arboles


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--estado", default="estado")
    ap.add_argument("--hoy", default=None, help="solo para pruebas: fecha YYYY-MM-DD")
    args = ap.parse_args()
    E = args.estado
    V = os.path.join(E, "vivo")
    inicio = time.time()
    hoy = args.hoy or datetime.now(COL).strftime("%Y-%m-%d")
    reent = leer(os.path.join(V, "reentrenos.json"), [])
    if any(x["fecha"].startswith(hoy) for x in reent):
        print("Ya se reentrenó hoy.")
        return
    ruta_m = os.path.join(E, "modelo_vivo.json")
    M = modelo.cargar(ruta_m)
    meta = leer(os.path.join(E, "meta.json"), {})
    version = int(M.get("version", 1))
    carpeta = os.path.join(E, "filas")
    dias = sorted(f[:10] for f in os.listdir(carpeta) if f.endswith(".npz") and f[:10] < hoy) if os.path.isdir(carpeta) else []
    fecha = f"{hoy}T12:00:00Z"

    if len(dias) < 2:
        print(f"Faltan días con respuesta ({len(dias)}); se necesita uno para estudiar y otro para el examen.")
        return
    examen, estudio = dias[-1], dias[:-1][-14:]
    if len(M["trees"]) >= MAX_ARBOLES:
        reent.append({"fecha": fecha, "version": version, "aceptado": False, "candidato": False,
                      "motivo": f"El modelo ya tiene {len(M['trees'])} árboles, el máximo. Sigue la versión {version}."})
        escribir(os.path.join(V, "reentrenos.json"), reent)
        return
    Xs, ys, ws = cargar_dias(E, estudio)
    Xe, ye, we = cargar_dias(E, [examen])
    if ys.sum() < 20 or ye.sum() < 5:
        reent.append({"fecha": fecha, "version": version, "aceptado": False, "candidato": False,
                      "motivo": f"Muy pocos rayos cerca de las subestaciones para estudiar ({int(ys.sum())}) o para el examen ({int(ye.sum())}). Sigue la versión {version}."})
        escribir(os.path.join(V, "reentrenos.json"), reent)
        print(reent[-1]["motivo"])
        return

    import lightgbm as lgb
    base = modelo.margen(M, Xs)
    params = {"objective": "binary", "learning_rate": 0.05, "num_leaves": 15,
              "min_data_in_leaf": 100 if len(ys) >= 5000 else 20, "lambda_l2": 1.0,
              "verbose": -1, "seed": 0, "deterministic": True, "num_threads": 2, "feature_pre_filter": False}
    ds = lgb.Dataset(Xs, ys, weight=ws, init_score=base, free_raw_data=False)
    bst = lgb.train(params, ds, num_boost_round=ARBOLES_NUEVOS)
    nuevos = exportar_lgb(bst)
    cand = copy.deepcopy(M)
    cand["trees"] = M["trees"] + nuevos
    cand["version"] = version + 1
    # comprobación: el formato exportado da lo mismo que LightGBM
    dif = np.abs(modelo.margen(cand, Xe) - (modelo.margen(M, Xe) + bst.predict(Xe, raw_score=True))).max()
    if dif > 1e-6:
        raise SystemExit(f"La exportación de los árboles no coincide (diferencia {dif}).")

    pv, pc = modelo.riesgo(M, Xe), modelo.riesgo(cand, Xe)
    cv, cc, av, ac = csi(pv, ye, we), csi(pc, ye, we), auc(pv, ye, we), auc(pc, ye, we)
    ok = cc >= cv and ac >= av - 0.002
    def f2(x): return f"{x:.3f}".replace(".", ",")
    filas = f"{len(ys):,}".replace(",", ".")
    motivo = (f"Estudió {len(estudio)} día{'s' if len(estudio) > 1 else ''} en vivo ({filas} filas) y presentó el examen del {examen}: "
              f"acierto (CSI) {f2(cv)} → {f2(cc)}, AUC {f2(av)} → {f2(ac)}. ")
    if ok:
        motivo += f"Aprobado: la versión {version + 1} reemplaza a la {version}."
        cand["meta"] = {**M.get("meta", {}), "reentrenado": hoy}
        escribir(ruta_m, cand)
        info = meta.get("modelo", {"datos": "2026-09-01 a 2026-12-08"})
        base_datos = info.get("datos", "2026-09-01 a 2026-12-08").split(" + ")[0]
        meta["modelo"] = {"version": version + 1, "arboles": len(cand["trees"]), "datos": f"{base_datos} + en vivo hasta {estudio[-1]}"}
        escribir(os.path.join(E, "meta.json"), meta)
    else:
        motivo += f"Rechazado: {'bajó el acierto' if cc < cv else 'bajó el AUC'}; sigue la versión {version}."
    reent.append({"fecha": fecha, "version": version + 1, "aceptado": bool(ok), "candidato": True,
                  "arboles": len(cand["trees"]), "motivo": motivo})
    escribir(os.path.join(V, "reentrenos.json"), reent)
    print(motivo, f"({time.time() - inicio:.1f} s)")


if __name__ == "__main__":
    main()
