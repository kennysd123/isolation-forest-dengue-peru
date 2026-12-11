# Plan de trabajo — Isolation Forest dengue Perú

## Fase 1 — Exploración (completada)
- Notebook 01: 1 029 421 registros, 14 columnas, periodo 2000–2024.
- Revisiones de faltantes, categorías, duplicados exactos, distribución nacional y análisis de Ayacucho.

## Fase 2 — Tratamiento inicial (completada)
- Notebook 02: validación de `ubigeo`, `ano`, `semana`; estandarización textual.
- Agregación por `(ubigeo, ano, semana)` y unión geográfica validada.
- Salida: 81 196 observaciones, 12 columnas, suma de conteos igual al total validado.

## Fase 3 — Ingeniería de características (completada) · `src/caracteristicas.py`
- Calendario epidemiológico (semanas de domingo a sábado; la semana 1 es la primera con al menos 4 días de enero). Con esa regla, 2009 tiene 52 semanas: los registros en semana 53 de 2009 se conservan como un periodo propio marcado (`sem53_2009`), sin reasignarlos.
- Malla distrito-semana: distritos con al menos 26 semanas con registro (463). Las semanas sin registro se completan con 0 **solo dentro de la ventana activa** de cada distrito y se marcan con `semana_sin_registro`; fuera de esa ventana no se asume ningún valor. Resultado: 410 814 observaciones, 80,6 % completadas con 0, y 1 025 020 registros conservados (99,57 %).
- Variables calculadas solo con semanas anteriores: rezagos, media de las 4 semanas previas, cambio semanal, historia de la misma semana en los 3–5 años previos (`z_hist`, con piso de 0,25 para la desviación), acumulado anual previo, proporciones y distritos activos en la misma provincia.
- Nombres geográficos tomados de la tabla de UBIGEO del INEI, porque en el CSV la Ñ aparece dañada.
- `tests/test_sin_fuga.py`: recalcula las variables con datos truncados en cada semana y comprueba que no cambian.

**Criterio de aceptación:** cumplido. No hay duplicados en la clave, no hay fuga de información, y la regla de semanas faltantes está justificada y probada.

## Fase 4 — Isolation Forest (completada) · `src/modelo_if.py`
- Configuración A (absoluta): `log_casos`, `media4_previa`, `acum_anual_previo`, `otros_distritos_prov_activos`.
- Configuración B (relativa al historial del distrito, **principal**): `z_hist`, `log_casos_menos_media4`, `cambio_semanal`, `otros_distritos_prov_activos`.
- Parámetros: 300 árboles, `max_samples=256` y semillas 0–9. Variantes: (100, 256), (300, 4096) y ajuste solo hasta 2022.
- Puntaje = `-score_samples` (mayor = más inusual). En lugar de fijar `contamination`, se usan los cuantiles 0,99, 0,98 y 0,95 del puntaje.
- Parámetros, semillas y versiones del entorno se guardan en `results/tables/f3_parametros.json`.

**Criterio de aceptación:** cumplido. El modelo es reproducible, hay puntajes por distrito-semana y las decisiones están documentadas.

## Fase 5 — Evaluación, interpretación e informe (evaluación completada; informe en curso)
Evaluación sin etiquetas: `src/evaluacion.py`, `src/brotes_simulados.py` y `src/figuras.py`.
- **Señal para revisión** = observación del 1 % superior del puntaje **y** por encima de lo esperado para el distrito. Las caídas se describen aparte.
- **Estabilidad:** entre semillas, entre variantes y frente al ajuste hasta 2022.
- **Comparación con métodos de referencia:** puntuación Z y canal endémico (media ± 2 DE de la misma semana en los 5–7 años previos; OMS, 2009, p. 73).
- **Eventos documentados:** el brote de Sivia, notificado en diciembre de 2022 (CDC Perú, 2023), y la epidemia de 2023.
- **Brotes simulados:** se suman casos ×2, ×4 y ×8 sobre lo esperado durante 1–3 semanas, en Ayacucho y en el resto del país. Es la única tasa de detección del estudio.
- **Ayacucho** e interpretación del top 20.
- No se calculan precisión, recall ni F1 sobre datos reales, porque no hay etiquetas. Una señal estadística no es un brote confirmado.

**Pendiente:**
1. Revisión de las señales por personal de vigilancia.
2. Redacción final del informe (APA 7).
3. Opcional: notebooks 03–05 que llamen a `src/`.

**Trabajo futuro:**
- Curvas de exceso de masa y masa-volumen (Goix, 2016) para comparar puntuadores.
- Datos de 2025–2026 como contraste prospectivo.
