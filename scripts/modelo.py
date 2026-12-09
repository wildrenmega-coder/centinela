"""Recorre los árboles del modelo exportado (data/modelo.json) igual que el navegador."""
import json

import numpy as np


def cargar(ruta):
    with open(ruta) as f:
        return json.load(f)


def margen(m, X):
    X = np.asarray(X, float)
    s = np.full(len(X), float(m["base"]))
    for t in m["trees"]:
        T = np.asarray(t, float)
        fi, th, ml, l, r, hoja, val = (T[:, k] for k in range(7))
        fi, l, r = fi.astype(int), l.astype(int), r.astype(int)
        nodo = np.zeros(len(X), int)
        for _ in range(64):
            activo = hoja[nodo] == 0
            if not activo.any():
                break
            idx = np.nonzero(activo)[0]
            nd = nodo[idx]
            v = X[idx, fi[nd]]
            falta = np.isnan(v)
            izq = np.where(falta, ml[nd] == 1, v <= th[nd])
            nodo[idx] = np.where(izq, l[nd], r[nd])
        s += val[nodo]
    return s


def riesgo(m, X):
    return 1.0 / (1.0 + np.exp(-margen(m, X)))
