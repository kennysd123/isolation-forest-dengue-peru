# CSV original (no versionado)

Descargar `datos_abiertos_vigilancia_dengue_2000_2024.csv` desde https://www.datosabiertos.gob.pe/dataset/vigilancia-epidemiol%C3%B3gica-de-dengue  y colocarlo en esta carpeta.

El CSV está ignorado por Git. No modificar el archivo original.

## Tabla de UBIGEO del INEI (para los nombres geográficos)

`src/caracteristicas.py` toma los nombres de departamento, provincia y distrito de la tabla oficial del INEI, porque en el CSV de vigilancia la letra Ñ aparece dañada.

1. Descargar https://www.inei.gob.pe/media/DATOS_ABIERTOS/UBIGEOS/UBIGEOS_2022_1891_distritos.zip (INEI, publicado el 06-09-2023, licencia ODbL; ficha en https://www.datosabiertos.gob.pe).
2. Extraer `UBIGEOS_2022_1891_distritos.csv` en esta carpeta. El archivo usa codificación latin1 y separador `;`.
