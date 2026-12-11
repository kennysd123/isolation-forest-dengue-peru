"""Evaluación sin etiquetas de los puntajes de Isolation Forest.

Uso (desde la raíz del repositorio; tarda unos 2 min):
    python src/evaluacion.py

Entradas (solo lectura):
    data/processed/puntajes_if.csv            (src/modelo_if.py)
    data/processed/dengue_caracteristicas.csv (src/caracteristicas.py)
Salidas:
    results/tables/f4_*.csv y data/processed/evaluacion_marcas.csv

Criterio de señal: son "señales para revisión" solo las observaciones del
1 % superior del puntaje que están POR ENCIMA de lo esperado (z_hist > 0, o, sin historia,
log_casos > media4_previa). Las caídas se describen aparte.

No hay etiquetas reales: no se calculan precisión, recall ni F1 sobre los datos reales.
Una señal estadística no es un brote confirmado.
"""
from itertools import combinations
from pathlib import Path
import sys

import numpy as np
import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
DATOS = ROOT / "data" / "processed"
RES = ROOT / "results" / "tables"

CONFIG = {
    "A": ["log_casos", "media4_previa", "acum_anual_previo", "otros_distritos_prov_activos"],
    "B": ["z_hist", "log_casos_menos_media4", "cambio_semanal", "otros_distritos_prov_activos"],
}
CANAL_MAX, CANAL_MIN = 7, 5  # OMS (2009): promedio de los últimos 5 a 7 años, ±2 DE
SIVIA = "050407"


def encima(d: pd.DataFrame) -> pd.Series:
    """Por encima de lo esperado: z_hist > 0; sin historia, casos sobre la media de 4 semanas previas."""
    return (d["z_hist"] > 0) | (d["z_hist"].isna() & (d["log_casos"] > d["media4_previa"]))


def canal_endemico(m: pd.DataFrame) -> pd.DataFrame:
    """Media y DE de los casos de la misma semana epidemiológica en los 5-7 años previos con dato
    del distrito (shift(1): no usa el año actual). Alerta: casos > media + 2 DE y casos > 0."""
    o = m.sort_values(["ubigeo", "semana", "ano"])
    g = o.groupby(["ubigeo", "semana"], sort=False)["casos_semanales"]
    previa = g.shift(1)
    grupos = [o["ubigeo"], o["semana"]]
    media = previa.groupby(grupos).transform(lambda s: s.rolling(CANAL_MAX, min_periods=CANAL_MIN).mean())
    de = previa.groupby(grupos).transform(lambda s: s.rolling(CANAL_MAX, min_periods=CANAL_MIN).std())
    r = pd.DataFrame({"canal_media": media, "canal_de": de}).reindex(m.index)
    r["canal_umbral"] = r["canal_media"] + 2 * r["canal_de"]
    r["canal_alerta"] = ((m["casos_semanales"] > r["canal_umbral"]) & (m["casos_semanales"] > 0)).astype(float)
    r.loc[r["canal_media"].isna(), "canal_alerta"] = np.nan
    return r


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a | b else np.nan


def top(s: pd.Series, k: int) -> set:
    return set(s.nlargest(k).index)


def main() -> None:
    RES.mkdir(parents=True, exist_ok=True)
    p = pd.read_csv(DATOS / "puntajes_if.csv", dtype={"ubigeo": str})
    f = pd.read_csv(DATOS / "dengue_caracteristicas.csv", dtype={"ubigeo": str},
                    usecols=["ubigeo", "periodo", "log_casos", "media4_previa", "z_hist", "cambio_semanal",
                             "acum_anual_previo", "otros_distritos_prov_activos", "hist_media", "hist_de"])
    d = p.merge(f, on=["ubigeo", "periodo"], how="left", validate="one_to_one")
    d["log_casos_menos_media4"] = d["log_casos"] - d["media4_previa"]
    d["encima"] = encima(d)
    d = pd.concat([d, canal_endemico(d)], axis=1)
    assert len(d) == 410_814

    # ------------------------------------------------------------ 1. señales y caídas
    print("== 1. Señales (1 % superior y por encima de lo esperado) ==")
    resumen = []
    for n in CONFIG:
        sup = d[d[f"{n}_anomala_01"] == 1]
        sen, caida = sup[sup.encima], sup[~sup.encima]
        d[f"{n}_senal"] = (d[f"{n}_anomala_01"] == 1) & d.encima
        resumen.append({"config": n, "filas_puntuadas": int(d[f"{n}_s0"].notna().sum()),
                        "uno_pct_superior": len(sup), "senales_subida": len(sen), "caidas": len(caida),
                        "pct_subida": round(100 * len(sen) / len(sup), 1),
                        "senales_2023_2024_pct": round(100 * sen.ano.isin([2023, 2024]).mean(), 1),
                        "distritos_con_senal": sen.ubigeo.nunique(),
                        "senales_ayacucho": int((sen.departamento == "AYACUCHO").sum()),
                        "caidas_sin_registro_pct": round(100 * caida.semana_sin_registro.mean(), 1)})
        cols = ["ano", "semana", "departamento", "provincia", "distrito", "casos_semanales",
                "z_hist", "cambio_semanal", f"{n}_s0", f"{n}_rango"]
        sen.sort_values(f"{n}_rango")[cols].to_csv(RES / f"f4_senales_{n}.csv", index=False)
        caida.sort_values(f"{n}_rango")[cols + ["semana_sin_registro"]].to_csv(RES / f"f4_caidas_{n}.csv", index=False)
    res = pd.DataFrame(resumen)
    res.to_csv(RES / "f4_resumen_senales.csv", index=False)
    print(res.to_string(index=False))
    f3 = pd.read_csv(RES / "f3_resumen_1pct.csv").set_index("config")
    for n in CONFIG:  # cuadre con el resumen de modelo_if.py
        assert res.set_index("config").loc[n, "uno_pct_superior"] == f3.loc[n, "anomalas_1pct"]

    por_anio = pd.DataFrame({f"{n}_senales": d[d[f"{n}_senal"]].groupby("ano").size() for n in CONFIG})
    por_anio["filas_B"] = d[d.B_s0.notna()].groupby("ano").size()
    por_anio = por_anio.fillna(0).astype(int)
    por_anio.to_csv(RES / "f4_senales_por_anio.csv")

    # ------------------------------------------------------------ 2. estabilidad
    print("\n== 2. Estabilidad ==")
    est = []
    for n in CONFIG:
        ok = d[d[f"{n}_s0"].notna()]
        k1 = int(round(0.01 * len(ok)))
        rangos = ok[[f"{n}_s{s}" for s in range(10)]].rank()
        rho = np.corrcoef(rangos.to_numpy().T)[np.triu_indices(10, 1)]
        t100 = [len(top(ok[f"{n}_s{a}"], 100) & top(ok[f"{n}_s{b}"], 100)) for a, b in combinations(range(10), 2)]
        j1 = [jaccard(top(ok[f"{n}_s{a}"], k1), top(ok[f"{n}_s{b}"], k1)) for a, b in combinations(range(10), 2)]
        est.append({"config": n, "comparacion": "semillas 0-9 (45 pares)",
                    "spearman_min": rho.min(), "spearman_media": rho.mean(),
                    "top100_comun_min": min(t100), "top100_comun_media": np.mean(t100),
                    "jaccard_1pct_min": min(j1), "jaccard_1pct_media": np.mean(j1)})
        for v in (f"{n}_n100_m256", f"{n}_n300_m4096", f"{n}_hasta2022"):
            rho_v = ok[[f"{n}_s0", v]].rank().corr().iloc[0, 1]
            t = len(top(ok[f"{n}_s0"], 100) & top(ok[v], 100))
            j = jaccard(top(ok[f"{n}_s0"], k1), top(ok[v], k1))
            est.append({"config": n, "comparacion": f"s0 vs {v}", "spearman_min": rho_v, "spearman_media": rho_v,
                        "top100_comun_min": t, "top100_comun_media": t, "jaccard_1pct_min": j, "jaccard_1pct_media": j})
    ab = d[d.A_s0.notna() & d.B_s0.notna()]
    k1 = int(round(0.01 * len(ab)))
    est.append({"config": "A vs B", "comparacion": "s0, filas comunes",
                "spearman_min": ab[["A_s0", "B_s0"]].rank().corr().iloc[0, 1], "spearman_media": np.nan,
                "top100_comun_min": len(top(ab.A_s0, 100) & top(ab.B_s0, 100)), "top100_comun_media": np.nan,
                "jaccard_1pct_min": jaccard(top(ab.A_s0, k1), top(ab.B_s0, k1)), "jaccard_1pct_media": np.nan})
    est = pd.DataFrame(est)
    est.to_csv(RES / "f4_estabilidad.csv", index=False)
    print(est.round(3).to_string(index=False))

    # ------------------------------------------------------------ 3. métodos de referencia
    print("\n== 3. Comparación con puntuación Z y canal endémico (filas puntuadas por B) ==")
    b = d[d.B_s0.notna()].copy()
    k1 = int(round(0.01 * len(b)))
    conjuntos = {
        "IF_B_senal": set(b.index[b.B_senal]),
        "IF_A_senal": set(b.index[b.A_senal]),
        "Z_1pct": top(b.z_hist, k1),
        "canal_alerta": set(b.index[b.canal_alerta == 1]),
    }
    filas = []
    for x, y in combinations(conjuntos, 2):
        X, Y = conjuntos[x], conjuntos[y]
        filas.append({"metodo_1": x, "metodo_2": y, "n_1": len(X), "n_2": len(Y), "en_ambos": len(X & Y),
                      "pct_de_1_en_2": round(100 * len(X & Y) / len(X), 1),
                      "pct_de_2_en_1": round(100 * len(X & Y) / len(Y), 1),
                      "jaccard": round(jaccard(X, Y), 3)})
    comp = pd.DataFrame(filas)
    comp.to_csv(RES / "f4_comparacion_metodos.csv", index=False)
    print(f"filas con canal endémico definido: {int(b.canal_alerta.notna().sum())} de {len(b)}")
    print(comp.to_string(index=False))
    for k in (100, 1000):
        print(f"top-{k} común IF-B vs Z: {len(top(b.B_s0, k) & top(b.z_hist, k))}")
    # dónde caen las alertas del canal en el ranking de B
    alert = b[b.canal_alerta == 1]
    pct = 100 * alert.B_rango / len(b)
    print("alertas del canal según percentil de rango en B: "
          f"top 1 % {(pct <= 1).mean():.1%} | top 5 % {(pct <= 5).mean():.1%} | top 10 % {(pct <= 10).mean():.1%}")

    # ------------------------------------------------------------ 4. eventos documentados
    print("\n== 4. Eventos citados en el PDF ==")
    sv = d[(d.ubigeo == SIVIA) & (((d.ano == 2022) & (d.semana >= 48)) | ((d.ano == 2023) & (d.semana <= 10)))]
    nA, nB = d.A_s0.notna().sum(), d.B_s0.notna().sum()
    sv = sv.assign(A_pct_rango=(100 * sv.A_rango / nA).round(1), B_pct_rango=(100 * sv.B_rango / nB).round(1),
                   z_pct_rango=(100 * b.z_hist.rank(ascending=False).reindex(sv.index) / len(b)).round(1))
    cols = ["ano", "semana", "casos_semanales", "z_hist", "cambio_semanal", "A_rango", "A_pct_rango",
            "B_rango", "B_pct_rango", "z_pct_rango", "canal_media", "canal_umbral", "canal_alerta", "A_senal", "B_senal"]
    sv[cols].to_csv(RES / "f4_evento_sivia_2023.csv", index=False)
    print("Sivia (Huanta), 2022 SE48 a 2023 SE10:")
    print(sv[cols].round(2).to_string(index=False))

    print("\nEpidemia de 2023: peso de 2023 en las señales frente a su peso en las filas puntuadas")
    for n in CONFIG:
        ok = d[d[f"{n}_s0"].notna()]
        print(f"{n}: 2023 es {ok.ano.eq(2023).mean():.1%} de las filas y {ok[ok[f'{n}_senal']].ano.eq(2023).mean():.1%} de las señales")
    s23 = d[(d.ano == 2023)]
    dep23 = pd.DataFrame({f"{n}_senales_2023": s23[s23[f"{n}_senal"]].groupby("departamento").size() for n in CONFIG})
    dep23["canal_alertas_2023"] = s23[s23.canal_alerta == 1].groupby("departamento").size()
    dep23 = dep23.fillna(0).astype(int).sort_values("B_senales_2023", ascending=False)
    dep23.to_csv(RES / "f4_senales_2023_por_departamento.csv")
    print(dep23.head(10).to_string())

    # ------------------------------------------------------------ 6. top-20 y Ayacucho
    print("\n== 6. Por qué es inusual cada observación del top 20 (percentil de cada variable) ==")
    for n, vars_ in CONFIG.items():
        ok = d[d[f"{n}_s0"].notna()]
        perc = ok[vars_].rank(pct=True).mul(100).round(1).add_suffix("_pctl")
        t20 = ok.nsmallest(20, f"{n}_rango")
        t20 = t20[["ano", "semana", "departamento", "distrito", "casos_semanales"] + vars_].join(perc)
        t20.to_csv(RES / f"f4_top20_explicacion_{n}.csv", index=False)
        print(f"-- {n}: mediana del percentil de cada variable en el top 20 --")
        print(t20[[c for c in t20 if c.endswith("_pctl")]].median().to_string())

    ay = d[d.departamento == "AYACUCHO"]
    print("\nAyacucho: señales y alertas por año")
    tab = pd.DataFrame({"filas": ay.groupby("ano").size(), "casos": ay.groupby("ano").casos_semanales.sum(),
                        "A_senales": ay[ay.A_senal].groupby("ano").size(),
                        "B_senales": ay[ay.B_senal].groupby("ano").size(),
                        "B_caidas": ay[(ay.B_anomala_01 == 1) & ~ay.encima].groupby("ano").size(),
                        "canal_definido": ay[ay.canal_alerta.notna()].groupby("ano").size(),
                        "canal_alertas": ay[ay.canal_alerta == 1].groupby("ano").size()}).fillna(0).astype(int)
    tab.to_csv(RES / "f4_ayacucho_por_anio.csv")
    print(tab.to_string())
    ay_c = ay[ay.canal_alerta == 1][["ano", "semana", "provincia", "distrito", "casos_semanales",
                                     "canal_umbral", "B_rango", "B_senal"]]
    ay_c.to_csv(RES / "f4_ayacucho_alertas_canal.csv", index=False)
    print("\nAyacucho: alertas del canal endémico y su rango en B")
    print(ay_c.round(1).to_string(index=False))

    d[["ubigeo", "periodo", "encima", "A_senal", "B_senal", "canal_media", "canal_de", "canal_umbral",
       "canal_alerta"]].to_csv(DATOS / "evaluacion_marcas.csv", index=False)


if __name__ == "__main__":
    main()
