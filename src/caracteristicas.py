"""Malla distrito-semana y variables temporales sin fuga de información.

Uso (desde la raíz del repositorio):
    python src/caracteristicas.py

Entradas (solo lectura):
    data/processed/dengue_distrito_semanal.csv        (salida de NB02)
    data/dataset/UBIGEOS_2022_1891_distritos.csv      (INEI, nombres; ver data/dataset/README.md)
Salida:
    data/processed/dengue_caracteristicas.csv

Decisiones metodológicas aplicadas:
  1. Semanas ausentes: 0 solo dentro de la ventana activa del distrito, con marca
     `semana_sin_registro`.
  2. Umbral: distritos con >= 26 semanas con registro.
  3. Semana 53 de 2009: se marca (`sem53_2009`) y se conserva como un periodo propio
     entre 2009-52 y 2010-1, solo en los distritos que la tienen; no se reasigna.
  4. Nombres geográficos tomados de la tabla UBIGEO del INEI (la Ñ del CSV está dañada).

Regla de no fuga: cada variable de la fila t usa solo filas del mismo distrito con
periodo < t (o la propia t para el conteo observado), y para el contexto territorial,
otros distritos en la misma semana t.
"""
from datetime import date, timedelta
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CSV_AGR = ROOT / "data" / "processed" / "dengue_distrito_semanal.csv"
CSV_INEI = ROOT / "data" / "dataset" / "UBIGEOS_2022_1891_distritos.csv"
SALIDA = ROOT / "data" / "processed" / "dengue_caracteristicas.csv"

UMBRAL_SEMANAS = 26
HIST_MAX_ANIOS, HIST_MIN_ANIOS = 5, 3
DE_MINIMA = 0.25  # piso de la desviación (escala log1p) para que z no explote con historia constante

VARIABLES = [
    "log_casos", "lag1", "lag2", "media4_previa", "cambio_semanal",
    "hist_media", "hist_de", "z_hist", "acum_anual_previo",
    "prop_graves", "prop_alarma", "prop_femenina", "otros_distritos_prov_activos",
]


def inicio_semana1(anio: int) -> date:
    d = date(anio, 1, 4)
    return d - timedelta(days=(d.weekday() + 1) % 7)


def calendario() -> pd.DataFrame:
    """Periodos válidos 2000-2024 más el periodo marcado 2009-53, con índice consecutivo."""
    filas = []
    for a in range(2000, 2025):
        n = (inicio_semana1(a + 1) - inicio_semana1(a)).days // 7
        filas += [(a, s, inicio_semana1(a) + timedelta(weeks=s - 1), False) for s in range(1, n + 1)]
        if a == 2009:
            filas.append((2009, 53, inicio_semana1(2010), True))
    cal = pd.DataFrame(filas, columns=["ano", "semana", "fecha_inicio", "sem53_2009"])
    cal["periodo"] = np.arange(len(cal))
    return cal


def cargar() -> pd.DataFrame:
    agr = pd.read_csv(CSV_AGR, dtype={"ubigeo": "string"})
    assert len(agr) == 81_196 and agr["casos_semanales"].sum() == 1_029_421
    inei = pd.read_csv(CSV_INEI, sep=";", encoding="latin1", dtype=str).dropna(subset=["IDDIST"])
    inei = inei.rename(columns={"IDDIST": "ubigeo", "NOMBDEP": "departamento",
                                "NOMBPROV": "provincia", "NOMBDIST": "distrito"})
    agr = agr.drop(columns=["departamento", "provincia", "distrito"]).merge(
        inei[["ubigeo", "departamento", "provincia", "distrito"]], on="ubigeo",
        how="left", validate="many_to_one")
    assert agr["distrito"].notna().all(), "UBIGEO sin correspondencia en la tabla INEI"
    return agr


def construir_malla(agr: pd.DataFrame, cal: pd.DataFrame) -> pd.DataFrame:
    obs = agr.merge(cal[["ano", "semana", "periodo"]], on=["ano", "semana"], how="left", validate="many_to_one")
    assert obs["periodo"].notna().all()
    n_sem = obs.groupby("ubigeo")["periodo"].nunique()
    elegidos = n_sem[n_sem >= UMBRAL_SEMANAS].index
    obs = obs[obs["ubigeo"].isin(elegidos)]

    ventanas = obs.groupby("ubigeo")["periodo"].agg(["min", "max"])
    p_2009_53 = int(cal.loc[cal.sem53_2009, "periodo"].iloc[0])
    con_2009_53 = set(obs.loc[obs.periodo == p_2009_53, "ubigeo"])
    partes = []
    for u, (pmin, pmax) in ventanas.iterrows():
        per = np.arange(pmin, pmax + 1)
        if u not in con_2009_53:
            per = per[per != p_2009_53]  # 2009-53 no es una semana real: no se rellena
        partes.append(pd.DataFrame({"ubigeo": u, "periodo": per}))
    malla = pd.concat(partes, ignore_index=True)

    malla = malla.merge(cal, on="periodo", how="left")
    cols = ["ubigeo", "periodo", "casos_semanales", "casos_graves", "casos_con_alarma", "casos_femeninos"]
    malla = malla.merge(obs[cols], on=["ubigeo", "periodo"], how="left", validate="one_to_one")
    malla["semana_sin_registro"] = malla["casos_semanales"].isna().astype(int)
    for c in cols[2:]:
        malla[c] = malla[c].fillna(0).astype(int)
    geo = agr.drop_duplicates("ubigeo").set_index("ubigeo")[["departamento", "provincia", "distrito"]]
    malla = malla.join(geo, on="ubigeo")
    return malla.sort_values(["ubigeo", "periodo"]).reset_index(drop=True)


def calcular_variables(malla: pd.DataFrame, agr_completo: pd.DataFrame, cal: pd.DataFrame) -> pd.DataFrame:
    """Calcula las variables. `malla` debe estar ordenada por ubigeo y periodo."""
    m = malla.copy()
    g = m.groupby("ubigeo", sort=False)
    m["log_casos"] = np.log1p(m["casos_semanales"])
    m["lag1"] = g["log_casos"].shift(1)
    m["lag2"] = g["log_casos"].shift(2)
    m["media4_previa"] = g["log_casos"].transform(lambda s: s.shift(1).rolling(4, min_periods=4).mean())
    m["cambio_semanal"] = m["log_casos"] - m["lag1"]

    # Historia de la misma semana epidemiológica en años anteriores (estilo canal endémico).
    h = m.sort_values(["ubigeo", "semana", "ano"]).groupby(["ubigeo", "semana"], sort=False)["log_casos"]
    previa = h.shift(1)
    grupos = [m.loc[previa.index, "ubigeo"], m.loc[previa.index, "semana"]]
    m["hist_media"] = previa.groupby(grupos).transform(
        lambda s: s.rolling(HIST_MAX_ANIOS, min_periods=HIST_MIN_ANIOS).mean())
    m["hist_de"] = previa.groupby(grupos).transform(
        lambda s: s.rolling(HIST_MAX_ANIOS, min_periods=HIST_MIN_ANIOS).std())
    m["z_hist"] = (m["log_casos"] - m["hist_media"]) / np.maximum(m["hist_de"], DE_MINIMA)

    # Casos acumulados en el año epidemiológico hasta la semana anterior.
    acum = m.groupby(["ubigeo", "ano"], sort=False)["casos_semanales"].transform(lambda s: s.cumsum().shift(1, fill_value=0))
    m["acum_anual_previo"] = np.log1p(acum)

    casos = m["casos_semanales"].replace(0, np.nan)
    m["prop_graves"] = (m["casos_graves"] / casos).fillna(0)
    m["prop_alarma"] = (m["casos_con_alarma"] / casos).fillna(0)
    m["prop_femenina"] = (m["casos_femeninos"] / casos).fillna(0)

    # Contexto territorial de la misma semana: otros distritos de la provincia con registro
    # (sobre el agregado completo, sin umbral; misma semana, no usa semanas futuras).
    ctx = agr_completo.merge(cal[["ano", "semana", "periodo"]], on=["ano", "semana"])
    ctx["prov"] = ctx["ubigeo"].str[:4]
    activos = ctx.groupby(["prov", "periodo"])["ubigeo"].nunique().rename("activos_prov")
    m["prov"] = m["ubigeo"].str[:4]
    m = m.join(activos, on=["prov", "periodo"])
    m["activos_prov"] = m["activos_prov"].fillna(0)
    m["otros_distritos_prov_activos"] = m["activos_prov"] - (m["semana_sin_registro"] == 0).astype(int)
    return m.drop(columns=["prov", "activos_prov"])


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    cal = calendario()
    agr = cargar()
    malla = construir_malla(agr, cal)
    out = calcular_variables(malla, agr, cal)
    assert not out.duplicated(["ubigeo", "periodo"]).any()
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(SALIDA, index=False, encoding="utf-8")
    print("filas:", len(out), "| distritos:", out.ubigeo.nunique(),
          "| semanas completadas con 0:", int(out.semana_sin_registro.sum()),
          "| registros:", int(out.casos_semanales.sum()),
          "| filas 2009-53:", int(out.sem53_2009.sum()))
    print("faltantes por variable (inicio de serie o historia < 3 años):")
    print(out[VARIABLES].isna().sum().to_string())
    print("salida:", SALIDA)


if __name__ == "__main__":
    main()
