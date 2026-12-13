# Centinela Drones

Pronóstico experimental, municipio por municipio, de **ataques con drones en Colombia para las próximas 24 horas**.
Se hace solo con datos públicos y se actualiza cada 15 minutos en GitHub Actions.

En vivo: https://wildrenmega-coder.github.io/centinela/drones/

> No detecta drones en tiempo real. Ninguna fuente pública puede hacerlo hoy en Colombia: hacen falta sensores en tierra.
> Lo que hace es **anticipar dónde es más probable el próximo ataque**, con el mismo principio de Centinela del rayo:
> variables + modelo + prueba sin ver el futuro + verificación en vivo.

## Cómo funciona

| Cada | Qué hace | Archivo |
|---|---|---|
| 15 min | Lee los sitemaps de noticias de Blu Radio, Noticias RCN, El Tiempo, Caracol Radio, Vanguardia y Proclama del Cauca, y los RSS de 17 medios. Clasifica cada noticia (ataque con dron, operativo, combate, otro ataque armado, amenaza o paro armado) y la ubica en uno de los 1.122 municipios | `vivo.py`, `nucleo.py` |
| 1 vez al día | Agrega los eventos de conflicto del día anterior de GDELT | `vivo.py` |
| 15 min | Calcula 40 variables por municipio y aplica el modelo: probabilidad de ataque en las próximas 24 h | `nucleo.py` |
| 3 h | Ráfagas y lluvia de Open-Meteo para los 60 municipios con más riesgo (ventana de vuelo) | `vivo.py` |
| Día siguiente | Compara cada predicción con los ataques que de verdad se reportaron (verificación en vivo) | `vivo.py` |
| Lunes 3:37 a. m. | Reentrena con los datos nuevos y solo cambia el modelo si la prueba no empeora | `entrenar.py` |

El estado (serie diaria desde 2025, URLs ya contadas, predicciones y modelo vigente) vive en la rama `estado-drones`, que se reescribe en cada corrida.
La página (`pagina/` → rama `gh-pages`, carpeta `drones/`) lee `vivo.json` y `metricas.json` directamente de esa rama.

## Las 40 variables

- **El municipio:** ataques con dron hoy, en 3, 7, 14, 30, 90 y 365 días, días desde el último y dos memorias con decaimiento (2 y 7 días).
- **Alrededor:** ataques a menos de 40 km (hoy, 3, 7 y 30 días, con decaimiento) y a 40–100 km (7 y 30 días).
- **Tendencia:** ataques en el departamento (3, 7, 30 y 365 días) y en todo el país (hoy y 7 días).
- **Conflicto:** operativos militares, combates, otros ataques a la fuerza pública, amenazas / paro armado / desplazamiento, en el municipio y alrededor.
- **GDELT:** eventos de conflicto material ubicados en el municipio y alrededor (7, 30 y 365 días).
- **Calendario:** día de la semana y fase de la luna.

## Datos de entrenamiento

Ataques con dron reportados entre enero de 2025 y diciembre de 2026: se tomaron de los sitemaps de 11 medios (Blu Radio, Noticias RCN,
El Tiempo, Caracol Radio, Vanguardia, W Radio, La Opinión, El Colombiano, Pulzo y Proclama del Cauca, más URLs de GDELT).
Cada noticia se ubica por el nombre del municipio en el título. Varias noticias del mismo ataque cuentan una sola vez (municipio + día).

**Límite honesto:** la etiqueta es “la prensa reportó un ataque con dron en ese municipio ese día”. Los ataques que no salen en las noticias,
o que salen sin nombrar el municipio, no cuentan. Por eso los totales son menores que las cifras oficiales del Ministerio de Defensa.

## Prueba

`entrenar.py` predice cada mes entrenando solo con los meses anteriores y compara contra dos reglas simples
(repetir lo de la última semana e historial del último año). Los resultados quedan en `metricas.json` y en la página.

## Reglas del proyecto

- No publica ubicaciones de bases o estaciones de policía, ni qué sitios tienen o no sistemas antidrones.
- Es una estimación académica, no una alerta oficial. En una emergencia: **123**.
