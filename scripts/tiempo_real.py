"""Corrida en vivo de Centinela (cada 10 minutos en GitHub Actions).

Uso: python scripts/tiempo_real.py --sitio . --estado estado

- Baja solo los archivos del GLM que salieron desde la última vez.
- Calcula las 34 señales de las 382 subestaciones para cada paso de 10 min nuevo y aplica el modelo vigente.
- Media hora después anota si de verdad cayó un rayo a menos de 15 km (verificación y filas para reentrenar).
- Escribe estado/vivo/*.json y nubes.png, que la página lee en data/vivo/.
"""
import argparse
import json
import os
import shutil
import sys
import time
from datetime import datetime, timedelta, timezone

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import goes  # noqa: E402
import modelo  # noqa: E402
import rasgos  # noqa: E402

ROJO, AMARILLO = 0.34, 0.07
VENTANA_RAYOS = 3 * 3600 + 900   # rayos que se guardan en el estado
MAX_PASOS = 12                   # si GitHub se atrasó, rellena hasta 2 horas de pasos
COL = timezone(timedelta(hours=-5))


def leer(ruta, defecto):
    try:
        with open(ruta) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return defecto


def escribir(ruta, obj):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    tmp = ruta + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, separators=(",", ":"))
    os.replace(tmp, ruta)


def dia_col(t):
    return datetime.fromtimestamp(t, COL).strftime("%Y-%m-%d")


def hora_imagen(t):
    """Imagen horaria que ya estaba disponible en t (se cuenta 10 minutos después de tomada)."""
    return int((t - 660) // 3600) * 3600


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sitio", default=".")
    ap.add_argument("--estado", default="estado")
    ap.add_argument("--ahora", type=float, default=None, help="solo para pruebas: hora Unix simulada")
    args = ap.parse_args()
    E = args.estado
    V = os.path.join(E, "vivo")
    os.makedirs(V, exist_ok=True)
    inicio = time.time()
    ahora = args.ahora or inicio

    subs = leer(os.path.join(args.sitio, "data/subs.json"), None)
    S = rasgos.Subestaciones(subs)
    ruta_modelo = os.path.join(E, "modelo_vivo.json")
    if not os.path.exists(ruta_modelo):
        shutil.copy(os.path.join(args.sitio, "data/modelo.json"), ruta_modelo)
    M = modelo.cargar(ruta_modelo)
    meta = leer(os.path.join(E, "meta.json"), {})
    base = modelo.cargar(os.path.join(args.sitio, "data/modelo.json"))
    if int(base.get("version", 1)) > int(meta.get("modelo_base", 1)):
        # llegó un modelo nuevo entrenado con más historial (scripts/prueba.py): se pone en uso
        shutil.copy(os.path.join(args.sitio, "data/modelo.json"), ruta_modelo)
        M = base
        bm = base.get("meta", {})
        meta["modelo_base"] = int(base["version"])
        meta["modelo"] = {"version": int(base["version"]), "arboles": len(base["trees"]), "datos": bm.get("datos", "")}
        rr = leer(os.path.join(V, "reentrenos.json"), [])
        rr.append({"fecha": datetime.now(COL).strftime("%Y-%m-%dT12:00:00Z"), "version": int(base["version"]), "aceptado": True, "candidato": True,
                   "arboles": len(base["trees"]), "motivo": f"Modelo nuevo entrenado con {bm.get('dias', '?')} días ({bm.get('datos', '')}). "
                   f"En la prueba día a día sin ver el futuro su acierto (CSI) fue {str(bm.get('csi_prueba', '?')).replace('.', ',')}, "
                   f"contra {str(bm.get('csi_regla', '?')).replace('.', ',')} de la regla de 20 km."})
        escribir(os.path.join(V, "reentrenos.json"), rr)
        print("Modelo nuevo en uso: versión", base["version"])
    info_modelo = meta.get("modelo", {"version": M.get("version", 1), "arboles": len(M["trees"]),
                                      "datos": "2026-09-01 a 2026-12-08"})

    # ---------- 1. rayos nuevos del GLM ----------
    ruta_r = os.path.join(E, "rayos.npy")
    R = np.load(ruta_r) if os.path.exists(ruta_r) else np.zeros((0, 4))
    vistos = set(meta.get("vistos", []))
    desde = max(ahora - VENTANA_RAYOS, meta.get("glm_hasta", ahora - 3900) - 900)
    claves = [k for k in goes.claves_producto("GLM-L2-LCFA", desde, ahora) if k not in vistos]
    if args.ahora:
        claves = [k for k in claves if goes.t_fin(k) <= ahora]
    nuevos = goes.leer_glm_varios(claves)
    R = np.vstack([R, nuevos]) if len(nuevos) else R
    vistos |= set(claves)
    todos = sorted(vistos, key=goes.t_inicio)
    # el GLM llega cada 20 s; un archivo que salga tarde se recoge en la siguiente corrida
    glm_hasta = max([goes.t_fin(k) for k in todos], default=0)
    if not todos:
        print("Sin archivos del GLM todavía.")
        return
    corte = ahora - VENTANA_RAYOS
    R = R[R[:, 0] >= corte]
    vistos = [k for k in todos if goes.t_inicio(k) >= corte]
    print(f"GLM: {len(claves)} archivos nuevos, {len(nuevos)} rayos; completo hasta "
          f"{datetime.fromtimestamp(glm_hasta, COL):%H:%M:%S} (hora Colombia)")

    # ---------- 2. pasos de 10 minutos por calcular ----------
    t_ult = int(glm_hasta // 600) * 600
    t_prev = meta.get("t", 0)
    pasos = [t for t in range(max(t_prev + 600, t_ult - (MAX_PASOS - 1) * 600), t_ult + 1, 600)]
    if t_prev == 0:
        pasos = [t_ult]

    cache_n = meta.get("cache_nubes", {})
    cache_d = meta.get("cache_dsi", {})

    def nubes_hora(H):
        k = str(H)
        if k not in cache_n:
            try:
                cl = goes.claves_producto("ABI-L2-CMIPF", H, H + 120, "M6C13")
                if not cl:
                    return None, None
                cache_n[k] = {"scan": goes.t_inicio(cl[0]), "v": rasgos.estad_nubes(S, goes.leer_nubes(cl[0])).round(3).tolist()}
            except Exception as e:  # sin nubes el modelo sigue con las demás señales
                print("Nubes no disponibles:", e)
                return None, None
        x = cache_n[k]
        return (np.array(x["v"], float), x["scan"]) if x else (None, None)

    def dsi_hora(H):
        k = str(H)
        if k not in cache_d:
            try:
                cl = goes.claves_producto("ABI-L2-DSIF", H, H + 120)
                if not cl:
                    return None, None
                cache_d[k] = {"scan": goes.t_inicio(cl[0]), "v": rasgos.estad_dsi(S, goes.leer_dsi(cl[0])).round(4).tolist()}
            except Exception as e:
                print("Estabilidad no disponible:", e)
                return None, None
        x = cache_d[k]
        return (np.array(x["v"], float), x["scan"]) if x else (None, None)

    regs = {}

    def registro(dia):
        """Registro permanente del día: [t, subestación, nivel, riesgo x1000, rayos <20 km, resultado (-1 pendiente, 0 no, 1 sí), km del rayo]."""
        if dia not in regs:
            regs[dia] = leer(os.path.join(V, "registro", f"{dia}.json"), [])
        return regs[dia]

    ruta_p = os.path.join(E, "pendientes.npz")
    pend = dict(np.load(ruta_p)) if os.path.exists(ruta_p) else {}
    hist = leer(os.path.join(V, "historial.json"), [])
    alertas = leer(os.path.join(V, "alertas.json"), [])
    ahora_json = None
    fuentes = {}
    for t in pasos:
        H = hora_imagen(t)
        na, sn = nubes_hora(H)
        nb, _ = nubes_hora(H - 3600)
        d, sd = dsi_hora(H)
        X = rasgos.vector(S, t, R, na, nb, d)
        p = modelo.riesgo(M, X)
        lvl = np.where(p >= ROJO, 2, np.where(p >= AMARILLO, 1, 0))
        n20, dmin = rasgos.resumen_rayos(S, t, R)
        pend[f"X_{t}"], pend[f"p_{t}"] = X.astype(np.float32), p.astype(np.float32)
        n10 = int(np.count_nonzero((R[:, 0] >= t - 600) & (R[:, 0] < t)))
        hist = [h for h in hist if h[0] != t] + [[t, int((lvl == 2).sum()), int((lvl == 1).sum()), n10, round(float(p.max()), 3)]]
        for i in np.nonzero(lvl)[0]:
            alertas.append([t, int(i), int(lvl[i]), int(round(p[i] * 1000)), int(n20[i])])
        reg = registro(dia_col(t))
        reg[:] = [r for r in reg if r[0] != t]
        reg += [[t, int(i), int(lvl[i]), int(round(p[i] * 1000)), int(n20[i]), -1, None] for i in np.nonzero(lvl)[0]]
        fuentes = {"glm": int(glm_hasta), "nubes": sn, "estabilidad": sd}
        print(f"{datetime.fromtimestamp(t, COL):%d/%m %H:%M}: {int((lvl == 2).sum())} en rojo, {int((lvl == 1).sum())} en amarillo")
        ahora_json = {"t": t, "subs": [[int(round(p[i] * 1000)), int(lvl[i]), int(n20[i]), round(float(dmin[i]), 1)] for i in range(len(p))]}

    # ---------- 3. verificar predicciones con respuesta ----------
    ver = leer(os.path.join(V, "verificacion.json"), {})
    nuevas_filas = {}
    rng = np.random.default_rng(int(glm_hasta))
    for k in sorted([k for k in pend if k.startswith("X_")], key=lambda k: int(k[2:])):
        tp_ = int(k[2:])
        if tp_ + 1800 > glm_hasta:
            continue
        X, p = pend.pop(k), pend.pop(f"p_{tp_}")
        if tp_ < ahora - VENTANA_RAYOS + 1800:   # demasiado viejo, ya no hay rayos para responder
            continue
        da = rasgos.respuesta(S, tp_, R)
        y = (da < 15).astype(int)
        dia = dia_col(tp_)
        reg = registro(dia)
        n20 = {r[1]: r[4] for r in reg if r[0] == tp_}
        reg[:] = [r for r in reg if r[0] != tp_]
        nv = np.where(p >= ROJO, 2, np.where(p >= AMARILLO, 1, 0))
        # alertas con su resultado, y los rayos que cayeron sin alerta (fallas)
        reg += [[tp_, int(i), int(nv[i]), int(round(float(p[i]) * 1000)), int(n20.get(int(i), 0)), int(y[i]),
                 round(float(da[i]), 1) if da[i] < 80 else None] for i in np.nonzero((nv > 0) | (y == 1))[0]]
        v = ver.setdefault(dia, {"filas": 0, "positivas": 0, "rojo": [0, 0, 0], "amarillo": [0, 0, 0]})
        v["filas"] += len(y)
        v["positivas"] += int(y.sum())
        for nombre, u in (("rojo", ROJO), ("amarillo", AMARILLO)):
            a = p >= u
            v[nombre] = [v[nombre][0] + int((a & (y == 1)).sum()), v[nombre][1] + int((a & (y == 0)).sum()),
                         v[nombre][2] + int((~a & (y == 1)).sum())]
        # filas para reentrenar: todas las positivas y el 15 % de las negativas (con más peso)
        tomar = (y == 1) | (rng.random(len(y)) < 0.15)
        w = np.where(y == 1, 1.0, 1 / 0.15)
        f = nuevas_filas.setdefault(dia, [[], [], [], []])
        f[0].append(X[tomar]); f[1].append(y[tomar]); f[2].append(w[tomar]); f[3].append(np.full(tomar.sum(), tp_))
    for dia, (Xs, ys, ws, ts) in nuevas_filas.items():
        ruta = os.path.join(E, "filas", f"{dia}.npz")
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        viejo = dict(np.load(ruta)) if os.path.exists(ruta) else {"X": np.zeros((0, 34), np.float32), "y": np.zeros(0, np.int8), "w": np.zeros(0, np.float32), "t": np.zeros(0, np.int64)}
        np.savez_compressed(ruta, X=np.vstack([viejo["X"]] + Xs).astype(np.float32), y=np.concatenate([viejo["y"]] + ys).astype(np.int8),
                            w=np.concatenate([viejo["w"]] + ws).astype(np.float32), t=np.concatenate([viejo["t"]] + ts).astype(np.int64))
    # guarda 21 días de filas y de verificación
    lim = dia_col(ahora - 21 * 86400)
    for fn in os.listdir(os.path.join(E, "filas")) if os.path.isdir(os.path.join(E, "filas")) else []:
        if fn[:10] < lim:
            os.remove(os.path.join(E, "filas", fn))
    ver = {k: v for k, v in ver.items() if k >= lim}

    # ---------- 4. imagen de nubes más reciente para el mapa ----------
    ir = meta.get("ir")
    try:
        cl = goes.claves_producto("ABI-L2-CMIPF", ahora - 3600, ahora, "M6C13")
        cl = [k for k in cl if goes.t_fin(k) + 30 <= ahora]
        if cl and (not ir or goes.t_inicio(cl[-1]) != ir["scan"]):
            nub = goes.leer_nubes(cl[-1])
            with open(os.path.join(V, "nubes.png"), "wb") as f:
                f.write(goes.nubes_png(nub["rejilla"]))
            sc = goes.t_inicio(cl[-1])
            ir = {"n": 1, "w": goes.GW, "h": goes.GH, "lon0": goes.CAJA[2], "lon1": goes.CAJA[3], "lat0": goes.CAJA[0],
                  "lat1": goes.CAJA[1], "scan": sc, "src": f"data/vivo/nubes.png?v={sc}"}
    except Exception as e:  # el mapa sigue con la imagen anterior
        print("Imagen de nubes no disponible:", e)

    # ---------- 5. escribir lo que lee la página ----------
    if ahora_json:
        t = ahora_json["t"]
        sel = (R[:, 0] >= t - 3600) & (R[:, 0] < glm_hasta)
        ray = R[sel]
        ahora_json.update({
            "generado": int(time.time()) if not args.ahora else int(ahora), "datos_hasta": int(glm_hasta),
            "modelo": info_modelo, "umbrales": {"rojo": ROJO, "amarillo": AMARILLO},
            "fuentes": {**fuentes, "imagen": ir["scan"] if ir else None},
            "n_rayos_hora": int(np.count_nonzero((ray[:, 0] < t))),
            "rayos": [[int(a - t), round(float(b), 3), round(float(c), 3)] for a, b, c, _ in ray[np.argsort(ray[:, 0], kind="stable")]],
            "ir": {**ir, "t": [ir["scan"] - t]} if ir else None,
        })
        # orden de campos como el original
        orden = ["t", "generado", "datos_hasta", "modelo", "umbrales", "fuentes", "subs", "n_rayos_hora", "rayos", "ir"]
        escribir(os.path.join(V, "ahora.json"), {k: ahora_json[k] for k in orden})
        meta["t"] = t
    # registro permanente (no se borra) e índice de días
    indice = leer(os.path.join(V, "registro", "dias.json"), {})
    for dia, reg in regs.items():
        reg.sort(key=lambda r: (r[0], -r[3]))
        escribir(os.path.join(V, "registro", f"{dia}.json"), reg)
        c = lambda f: sum(1 for r in reg if f(r))  # noqa: E731
        indice[dia] = {"rojas": c(lambda r: r[2] == 2), "amarillas": c(lambda r: r[2] == 1),
                       "rojas_si": c(lambda r: r[2] == 2 and r[5] == 1), "rojas_no": c(lambda r: r[2] == 2 and r[5] == 0),
                       "fallas": c(lambda r: r[2] == 0), "pendientes": c(lambda r: r[5] == -1)}
    if regs:
        escribir(os.path.join(V, "registro", "dias.json"), indice)
    hist = [h for h in hist if h[0] > ahora - 30 * 86400]
    alertas = [a for a in alertas if a[0] > ahora - 2 * 86400]
    escribir(os.path.join(V, "historial.json"), hist)
    escribir(os.path.join(V, "alertas.json"), alertas)
    escribir(os.path.join(V, "verificacion.json"), ver)
    if not os.path.exists(os.path.join(V, "reentrenos.json")):
        escribir(os.path.join(V, "reentrenos.json"), [])

    # ---------- 6. guardar el estado ----------
    np.save(ruta_r, R)
    np.savez_compressed(ruta_p, **pend) if pend else (os.path.exists(ruta_p) and os.remove(ruta_p))
    hmin = hora_imagen(ahora) - 3 * 3600
    meta.update({"glm_hasta": int(glm_hasta), "vistos": vistos, "ir": ir, "modelo": info_modelo,
                 "cache_nubes": {k: v for k, v in cache_n.items() if int(k) >= hmin},
                 "cache_dsi": {k: v for k, v in cache_d.items() if int(k) >= hmin}})
    escribir(os.path.join(E, "meta.json"), meta)
    print(f"Listo en {time.time() - inicio:.1f} s. Pasos calculados: {len(pasos)}.")


if __name__ == "__main__":
    main()
