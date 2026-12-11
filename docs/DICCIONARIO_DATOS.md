# Diccionario de datos y trazabilidad

## Dataset fuente (CSV de vigilancia 2000–2024)

Columnas observadas: `departamento`, `provincia`, `distrito`, `localidad`, `enfermedad`, `ano`, `semana`, `diagnostic`, `diresa`, `ubigeo`, `localcod`, `edad`, `tipo_edad`, `sexo`.

- `ubigeo`: identificador territorial, leer como texto para conservar ceros iniciales.
- `ano`, `semana`: periodo epidemiológico; semana dentro de 1–53. Validado con la regla del calendario epidemiológico: la semana 53 de 2009 no corresponde al calendario y se marca (`sem53_2009`).
- `enfermedad`: formas clínicas encontradas: dengue sin signos de alarma, dengue con signos de alarma, dengue grave.
- `diagnostic`: código CIE (`A97.0`, `A97.1`, `A97.2`); no confundir con confirmación del caso.
- `tipo_edad`: se observaron `A`, `M`, `D`; convertir edad solo tras confirmar la codificación del campo.
- `sexo`: `F` y `M` en la exploración reportada.
- `localidad`, `localcod`, `diresa`: campos con valores faltantes; no son necesarios para la clave agregada.

## Dataset procesado — `dengue_distrito_semanal.csv`

| Campo | Descripción |
|---|---|
| `ubigeo` | Código de distrito, texto |
| `ano` | Año epidemiológico |
| `semana` | Semana epidemiológica |
| `casos_semanales` | Número de registros agrupados |
| `casos_graves` | Conteo con `enfermedad == DENGUE GRAVE` |
| `casos_con_alarma` | Conteo con `enfermedad == DENGUE CON SIGNOS DE ALARMA` |
| `casos_femeninos` | Conteo con `sexo == F` |
| `proporcion_graves` | `casos_graves / casos_semanales` |
| `proporcion_alarma` | `casos_con_alarma / casos_semanales` |
| `departamento` | Nombre geográfico |
| `provincia` | Nombre geográfico |
| `distrito` | Nombre geográfico |

## Interpretación y límites

Cada fila procesada indica una combinación distrito-año-semana **con al menos un registro**. No implica que semanas ausentes sean cero. La suma de `casos_semanales` conserva los registros validados; esta comprobación no sustituye auditorías de subregistro o calidad epidemiológica.

## Dataset de características — `dengue_caracteristicas.csv` (`src/caracteristicas.py`)

Una fila por distrito-semana dentro de la ventana activa del distrito (463 distritos con al menos 26 semanas con registro). Todas las variables usan solo semanas anteriores o la semana actual del mismo distrito.

| Campo | Descripción |
|---|---|
| `periodo` | Índice consecutivo de semana epidemiológica desde 2000 |
| `fecha_inicio` | Domingo de inicio de la semana |
| `sem53_2009` | Periodo de la semana 53 de 2009, conservado sin reasignar |
| `semana_sin_registro` | 1 si la semana no tenía registros y se completó con 0 |
| `log_casos` | log(1 + casos de la semana) |
| `lag1`, `lag2` | `log_casos` de 1 y 2 semanas antes |
| `media4_previa` | Media de `log_casos` en las 4 semanas anteriores |
| `cambio_semanal` | `log_casos` − `lag1` |
| `hist_media`, `hist_de` | Media y desviación de `log_casos` en la misma semana de los 3–5 años previos |
| `z_hist` | (`log_casos` − `hist_media`) / máx(`hist_de`, 0,25) |
| `log_casos_menos_media4` | `log_casos` − `media4_previa` |
| `acum_anual_previo` | log(1 + casos acumulados del año hasta la semana anterior) |
| `prop_graves`, `prop_alarma`, `prop_femenina` | Proporciones sobre los casos de la semana; 0 si no hubo casos |
| `otros_distritos_prov_activos` | Otros distritos de la misma provincia con registro en esa semana |

Los nombres de `departamento`, `provincia` y `distrito` provienen de la tabla de UBIGEO del INEI (2022).

## Puntajes — `puntajes_if.csv` (`src/modelo_if.py`)

| Campo | Descripción |
|---|---|
| `A_s0` … `A_s9`, `B_s0` … `B_s9` | Puntaje de anomalía (`-score_samples`) por configuración y semilla; la semilla 0 es la principal |
| `*_n100_m256`, `*_n300_m4096`, `*_hasta2022` | Puntajes de las variantes de parámetros y del ajuste hasta 2022 |
| `*_anomala_01`, `*_anomala_02`, `*_anomala_05` | 1 si el puntaje está en el 1 %, 2 % o 5 % superior |
| `*_rango` | Posición en el ranking del puntaje |

Una señal para revisión exige además que la semana esté por encima de lo esperado (`z_hist` > 0 o, sin historia, `log_casos` > `media4_previa`); ver `src/evaluacion.py`. Un puntaje alto no equivale a un brote confirmado.
