# Centinela del rayo

Alerta temprana de rayos para las 382 subestaciones de alta tensión de Colombia, con el satélite GOES-19 y un modelo de árboles potenciados. Prototipo académico de Ingeniería Eléctrica, Universidad de Pamplona (2026). No es un sistema oficial de ningún operador de red.

En vivo: https://wildrenmega-coder.github.io/centinela/

## Cómo funciona en tiempo real

Todo corre gratis en GitHub, sin servidores propios:

| Cada | Qué hace | Archivo |
|---|---|---|
| 10 minutos | Baja los rayos nuevos del GLM, la imagen de nubes y los índices de estabilidad del GOES-19 (públicos en AWS), calcula las 34 señales de cada subestación y aplica el modelo | `scripts/tiempo_real.py` |
| 10 minutos | Media hora después de cada predicción anota si de verdad cayó un rayo a menos de 15 km | `scripts/tiempo_real.py` |
| Día (2:47 a. m.) | Agrega 10 árboles con los días en vivo y los deja solo si aprueban el examen con el último día | `scripts/reentrenar.py` |
| 10 minutos | `reloj.yml` lanza la corrida en vivo (el programador de GitHub a veces se atrasa; el `schedule` queda de respaldo) | `.github/workflows/reloj.yml` |
| Corrida | Guarda los datos en la rama `estado`; la página (GitHub Pages) los lee de ahí y se refresca sola cada minuto | `.github/workflows/centinela.yml` |

El estado (rayos de las últimas horas, predicciones pendientes, filas para reentrenar y el modelo vigente) vive en la rama `estado`, que se reescribe en cada corrida.

La página se publica desde la rama `gh-pages` (su propio flujo, `publicar.yml`, la sube a GitHub Pages en cada cambio). Para publicar un cambio de la página, copia `index.html`, `app.js`, `data/`, `img/` e `ir/` a esa rama.

Comprobado contra la primera corrida en vivo (9 dic 2026, 12:30 a 1:30 p. m.): las señales recalculadas dan el mismo semáforo en las 382 subestaciones y la misma verificación (41 casos con rayo; alerta roja 32 aciertos, 14 falsas alarmas, 9 fallas).

## Activarlo en un repositorio nuevo

1. El repositorio debe ser público (GitHub Pages y los minutos de Actions son gratis en repositorios públicos).
2. **Settings → Pages → Build and deployment → Source: GitHub Actions.**
3. La rama principal (Settings → General → Default branch) debe ser `main`: las tareas programadas solo corren desde ahí.
4. **Actions → Centinela en vivo → Run workflow** para la primera corrida (después corre sola cada 10 minutos).

## Prueba de 5 meses y modelo nuevo

`historico.yml` calcula en paralelo las señales de cada día desde el 1 de junio de 2026, prueba el modelo semana por semana sin ver el futuro (`scripts/prueba.py`) y entrena un modelo con todo el historial. Si la prueba sale bien, el modelo nuevo se pone en uso solo. Los resultados quedan en la página (Modelo y pruebas, e Historial de predicciones).

## Archivos

- `index.html`, `app.js`, `data/`, `img/`, `ir/`: la página.
- `scripts/goes.py`: lectura del GLM, la banda 13 del ABI y los índices de estabilidad.
- `scripts/rasgos.py`: las 34 señales, igual que en el entrenamiento.
- `scripts/modelo.py`: recorre los árboles de `data/modelo.json`.

Datos: NOAA GOES-19 (registry.opendata.aws/noaa-goes), OpenStreetMap, Natural Earth.
