# -*- coding: utf-8 -*-
"""
Centinela Drones - entrenamiento y prueba "sin ver el futuro".

1. Arma una fila por municipio y dia con las 32 variables (solo informacion hasta ese dia)
   y la etiqueta: hubo ataque con dron reportado en ese municipio AL DIA SIGUIENTE.
2. Prueba mes a mes: para predecir cada mes, entrena solo con los meses anteriores.
3. Compara contra reglas simples (persistencia, historial anual).
4. Entrena el modelo final con todo y lo guarda en modelo.json (arboles de LightGBM en JSON).

Uso:  python entrenar.py --serie serie.json --salida . --prueba-desde 2026-04-01
"""
import argparse
import json
import math
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import lightgbm as lgb

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nucleo as n  # noqa: E402

PARAMS = dict(objective="binary", learning_rate=0.01, num_leaves=7, min_data_in_leaf=200,
              feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1, lambda_l2=5.0,
              verbose=-1, seed=7, num_threads=2)


def armar_filas(S, k0, k1):
    X, y, kk, cc = [], [], [], []
    for k in range(k0, k1):
        for c in S.L.cods:
            X.append(S.variables(c, k))
            y.append(S.ind[c][k + 1])
            kk.append(k)
            cc.append(c)
    return np.asarray(X, dtype=np.float32), np.asarray(y, dtype=np.int8), np.asarray(kk), np.asarray(cc)


def auc(y, s):
    orden = np.argsort(s, kind="mergesort")
    r = np.empty(len(s)); r[orden] = np.arange(1, len(s) + 1)
    # empates: rango promedio
    _, inv, cnt = np.unique(s, return_inverse=True, return_counts=True)
    suma = np.bincount(inv, weights=r); r = (suma / cnt)[inv]
    p = y.sum(); q = len(y) - p
    return float((r[y == 1].sum() - p * (p + 1) / 2) / (p * q)) if p and q else float("nan")


def precision_media(y, s):
    o = np.argsort(-s, kind="mergesort"); yy = y[o]
    tp = np.cumsum(yy); prec = tp / np.arange(1, len(yy) + 1)
    return float((prec * yy).sum() / max(1, yy.sum()))


def ranking(y, s, kk, K):
    """captura@K: de los ataques, cuantos estaban en el top-K del dia anterior. precision@K: aciertos / K."""
    cap, tot, prec = 0, 0, []
    for k in np.unique(kk):
        i = np.where(kk == k)[0]
        top = i[np.argsort(-s[i], kind="mergesort")[:K]]
        cap += int(y[top].sum()); tot += int(y[i].sum())
        prec.append(y[top].sum() / K)
    return cap / max(1, tot), float(np.mean(prec)), tot


def isotonica(p, y, bins=40):
    """Calibracion isotonica (PAV) sobre cuantiles: devuelve puntos (x, y)."""
    o = np.argsort(p); p, y = p[o], y[o]
    grupos = np.array_split(np.arange(len(p)), bins)
    xs = [float(p[g].mean()) for g in grupos if len(g)]
    ys = [float(y[g].mean()) for g in grupos if len(g)]
    w = [len(g) for g in grupos if len(g)]
    bloques = [[ys[i], w[i], [i]] for i in range(len(ys))]
    i = 0
    while i < len(bloques) - 1:
        if bloques[i][0] > bloques[i + 1][0]:
            a, b = bloques[i], bloques[i + 1]
            tw = a[1] + b[1]
            bloques[i] = [(a[0] * a[1] + b[0] * b[1]) / tw, tw, a[2] + b[2]]
            del bloques[i + 1]
            i = max(0, i - 1)
        else:
            i += 1
    yy = [0.0] * len(xs)
    for v, _, idx in bloques:
        for j in idx:
            yy[j] = v
    return {"x": [round(v, 6) for v in xs], "y": [round(v, 6) for v in yy]}


def platt(p, y):
    """Calibracion de Platt sobre el logit: p_cal = 1/(1+exp(-(a*logit(p)+b))). Conserva el orden."""
    z = np.log(np.clip(p, 1e-7, 1 - 1e-7) / (1 - np.clip(p, 1e-7, 1 - 1e-7)))
    a, b = 1.0, 0.0
    for _ in range(100):
        q = 1 / (1 + np.exp(-(a * z + b)))
        g = np.array([((q - y) * z).sum(), (q - y).sum()])
        w = q * (1 - q)
        H = np.array([[(w * z * z).sum(), (w * z).sum()], [(w * z).sum(), w.sum()]]) + 1e-6 * np.eye(2)
        paso = np.linalg.solve(H, g)
        a, b = a - paso[0], b - paso[1]
        if np.abs(paso).max() < 1e-8:
            break
    return {"a": round(float(a), 6), "b": round(float(b), 6)}


def entrenar(X, y, n_arboles=None):
    if n_arboles is None:
        corte = int(len(y) * 0.85)
        dt = lgb.Dataset(X[:corte], y[:corte]); dv = lgb.Dataset(X[corte:], y[corte:])
        b = lgb.train(PARAMS, dt, 1500, valid_sets=[dv],
                      callbacks=[lgb.early_stopping(100, verbose=False)])
        n_arboles = max(50, b.best_iteration)
    return lgb.train(PARAMS, lgb.Dataset(X, y), n_arboles), n_arboles


def exportar(booster):
    def limpiar(nodo):
        if "leaf_value" in nodo:
            return {"leaf_value": round(nodo["leaf_value"], 7)}
        return {"split_feature": nodo["split_feature"], "threshold": nodo["threshold"],
                "decision_type": nodo["decision_type"],
                "left_child": limpiar(nodo["left_child"]), "right_child": limpiar(nodo["right_child"])}
    return [limpiar(t["tree_structure"]) for t in booster.dump_model()["tree_info"]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--serie", required=True)
    ap.add_argument("--salida", default=".")
    ap.add_argument("--prueba-desde", default="2026-04-01")
    ap.add_argument("--desde-filas", default="2025-03-01", help="primer dia con filas (antes solo da historia)")
    ap.add_argument("--adoptar-si-no-empeora", action="store_true",
                    help="solo reemplaza modelo.json si la captura de la prueba no baja mas de 3 puntos")
    args = ap.parse_args()
    t0 = time.time()

    L = n.Lugares()
    obj = json.load(open(args.serie, encoding="utf-8"))
    inicio = date.fromisoformat(obj["inicio"])
    fin = max(date.fromisoformat(d) for d in obj["conteos"])
    S = n.Serie(L, inicio, fin, n.json_a_conteos(obj["conteos"]))
    S.precalcular_vecinos()
    k0 = (date.fromisoformat(args.desde_filas) - inicio).days
    X, y, kk, cc = armar_filas(S, k0, S.T - 1)
    print("filas %d, positivos %d (%.3f%%), %.0f s" % (len(y), y.sum(), 100 * y.mean(), time.time() - t0), flush=True)

    # ---------------- prueba mes a mes sin ver el futuro ----------------
    dia_obj = np.array([S.dias[k + 1] for k in kk])           # dia que se predice
    mes = np.array([d.strftime("%Y-%m") for d in dia_obj])
    meses = sorted(m for m in set(mes) if m >= args.prueba_desde[:7])
    p_oof = np.full(len(y), np.nan)
    por_mes = []
    for m in meses:
        tr = np.where(mes < m)[0]
        te = np.where(mes == m)[0]
        b, nb = entrenar(X[tr], y[tr])
        p_oof[te] = b.predict(X[te])
        c20, p10, tot = ranking(y[te], p_oof[te], kk[te], 20)
        por_mes.append({"mes": m, "ataques": int(y[te].sum()), "captura_top20": round(c20, 3),
                        "auc": round(auc(y[te], p_oof[te]), 3), "arboles": nb})
        print("  ", por_mes[-1], flush=True)
    te = np.where(~np.isnan(p_oof))[0]
    yt, kt, Xt = y[te], kk[te], X[te]
    V = {v: i for i, v in enumerate(n.VARIABLES)}
    candidatos = {
        "modelo": p_oof[te],
        "persistencia (repetir lo de la última semana)": Xt[:, V["dron_7d"]] + 0.1 * Xt[:, V["dron_365d"]] + 0.02 * Xt[:, V["vecinos40_30d"]],
        "historial del último año": Xt[:, V["dron_365d"]] + 0.01 * Xt[:, V["conflicto_365d"]],
    }
    comparacion = {}
    for nombre, s in candidatos.items():
        res = {"auc": round(auc(yt, s), 3), "precision_media": round(precision_media(yt, s), 3)}
        for K in (10, 20, 50):
            cap, prec, tot = ranking(yt, s, kt, K)
            res["captura_top%d" % K] = round(cap, 3)
            res["precision_top%d" % K] = round(prec, 3)
        res["ataques"] = tot
        comparacion[nombre] = res
        print(nombre, res, flush=True)

    # calibracion con las predicciones fuera de muestra
    cal = platt(p_oof[te], yt.astype(float))
    z = np.log(np.clip(p_oof[te], 1e-7, 1 - 1e-7) / (1 - np.clip(p_oof[te], 1e-7, 1 - 1e-7)))
    pc = 1 / (1 + np.exp(-(cal["a"] * z + cal["b"])))
    print("calibracion", cal, "prob. media predicha %.5f vs real %.5f" % (pc.mean(), yt.mean()), flush=True)
    # umbrales: ALTO ~ los 10 mas altos de un dia tipico, MEDIO ~ los 40 primeros, BAJO ~ los 120 primeros
    dias_prueba = len(np.unique(kt))
    def umbral_para(prom_por_dia):
        q = 1 - prom_por_dia * dias_prueba / len(pc)
        return float(np.quantile(pc, q))
    umbrales = {"alto": round(umbral_para(10), 5), "medio": round(umbral_para(40), 5), "bajo": round(umbral_para(120), 5)}
    niveles = {}
    for nombre, lo, hi in (("ALTO", umbrales["alto"], 9), ("MEDIO", umbrales["medio"], umbrales["alto"]),
                           ("BAJO", umbrales["bajo"], umbrales["medio"]), ("MINIMO", -1, umbrales["bajo"])):
        i = (pc >= lo) & (pc < hi)
        niveles[nombre] = {"predicciones": int(i.sum()), "con_ataque": int(yt[i].sum()),
                           "porcentaje": round(100 * float(yt[i].mean()), 2) if i.any() else None,
                           "parte_de_los_ataques": round(100 * float(yt[i].sum()) / max(1, yt.sum()), 1)}
    print("niveles:", niveles, flush=True)

    # ---------------- modelo final con todo el historial ----------------
    b, nb = entrenar(X, y)
    arboles = exportar(b)
    x0 = X[-1].tolist()
    p_lgb = float(b.predict(X[-1:])[0])
    p_py = n.predecir({"tipo": "arboles", "arboles": arboles}, x0)
    assert abs(p_lgb - p_py) < 1e-4, (p_lgb, p_py)
    imp = b.feature_importance("gain"); imp = imp / imp.sum()
    importancia = sorted(({"variable": v, "nombre": n.NOMBRES_VARIABLES[v], "peso": round(float(w) * 100, 1)}
                          for v, w in zip(n.VARIABLES, imp)), key=lambda d: -d["peso"])
    metricas = {
        "entrenado": date.today().isoformat(), "datos_hasta": fin.isoformat(),
        "filas": int(len(y)), "ataques_en_datos": int(y.sum()), "arboles": nb,
        "prueba": {"desde": meses[0] if meses else None, "dias": int(dias_prueba), "ataques": int(yt.sum()),
                   "comparacion": comparacion, "por_mes": por_mes, "niveles": niveles},
        "umbrales": umbrales, "importancia": importancia,
    }
    modelo = {"tipo": "arboles", "version": date.today().isoformat(), "variables": n.VARIABLES,
              "arboles": arboles, "calibracion": cal, "umbrales": umbrales}
    sal = Path(args.salida)
    captura = (niveles["ALTO"]["con_ataque"] + niveles["MEDIO"]["con_ataque"]) / max(1, int(yt.sum()))
    metricas["captura_alto_medio"] = round(captura, 3)
    if args.adoptar_si_no_empeora and (sal / "metricas.json").exists():
        vieja = json.loads((sal / "metricas.json").read_text(encoding="utf-8")).get("captura_alto_medio", 0)
        if captura < vieja - 0.03:
            print("El modelo nuevo captura %.1f%% contra %.1f%% del actual: se conserva el actual." % (100 * captura, 100 * vieja))
            (sal / "modelo_candidato.json").write_text(json.dumps(modelo, separators=(",", ":")), encoding="utf-8")
            return
    (sal / "modelo.json").write_text(json.dumps(modelo, separators=(",", ":")), encoding="utf-8")
    (sal / "metricas.json").write_text(json.dumps(metricas, ensure_ascii=False, indent=1), encoding="utf-8")
    print("listo en %.0f s" % (time.time() - t0))


if __name__ == "__main__":
    main()
