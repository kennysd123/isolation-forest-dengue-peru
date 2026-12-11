# Datos procesados (no versionados)

Ejecutar `notebooks/02_tratamiento_datos.ipynb` para obtener `dengue_distrito_semanal.csv`. El archivo procesado está ignorado por Git.

Los scripts de `src/` generan además, en esta carpeta (también ignorados por Git):

- `dengue_caracteristicas.csv`: malla distrito-semana con variables (`src/caracteristicas.py`).
- `puntajes_if.csv`: puntajes de Isolation Forest (`src/modelo_if.py`).
- `evaluacion_marcas.csv`: señales del modelo y alertas de los métodos de referencia (`src/evaluacion.py`).
