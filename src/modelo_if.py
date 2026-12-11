"""Isolation Forest con las configuraciones A (absoluta) y B (relativa al distrito).

Uso (desde la raíz del repositorio; tarda unos 12 min):
    python src/modelo_if.py

Entrada:  data/processed/dengue_caracteristicas.csv (src/caracteristicas.py)
Salidas:  data/processed/puntajes_if.csv            (puntajes por distrito-semana)
          results/tables/f3_parametros.json          (parámetros, semillas, versiones)
          results/tables/f3_*.csv                    (resúmenes)

Puntaje: anomalia = -score_samples(X). Más alto = más inusual. Se analiza el ranking;
`contamination` solo define etiquetas binarias como cuantiles del puntaje (0,99 / 0,98 / 0,95),
lo que equivale a fijar el umbral `offset_` de scikit-learn sin reentrenar.
"""
from pathlib import Path
import json
import platform
import sys

import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import IsolationForest

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
ENTRADA = ROOT / "data" / "processed" / "dengue_caracteristicas.csv"
SALIDA = ROOT / "data" / "processed" / "puntajes_if.csv"
RES = ROOT / "results" / "tables"

CONFIG = {
    "A": ["log_casos", "media4_previa", "acum_anual_previo", "otros_distritos_prov_activos"],
    "B": ["z_hist", "log_casos_menos_media4", "cambio_semanal", "otros_distritos_prov_activos"],
    "B_alarma": ["z_hist", "log_casos_menos_media4", "cambio_semanal", "otros_distritos_prov_activos", "prop_alarma"],
}
PRINCIPAL = dict(n_estimators=300, max_samples=256)
VARIANTES = [dict(n_estimators=100, max_samples=256), dict(n_estimators=300, max_samples=4096)]
SEMILLAS = list(range(10))
CONTAMINACION = [0.01, 0.02, 0.05]


def puntuar(X: np.ndarray, semilla: int, n_estimators: int, max_samples: int, X_eval=None) -> np.ndarray:
    m = IsolationForest(n_estimators=n_estimators, max_samples=max_samples,
                        random_state=semilla, n_jobs=-1).fit(X)
    return -m.score_samples(X if X_eval is None else X_eval)


def main() -> None:
    RES.mkdir(parents=True, exist_ok=True)
    d = pd.read_csv(ENTRADA, dtype={"ubigeo": str})
    d["log_casos_menos_media4"] = d["log_casos"] - d["media4_previa"]
    claves = ["ubigeo", "periodo", "ano", "semana", "departamento", "provincia", "distrito",
              "casos_semanales", "casos_graves", "casos_con_alarma", "semana_sin_registro", "sem53_2009"]
    out = d[claves].copy()
    registro = {"fecha": "2026-12-11", "python": platform.python_version(), "sklearn": sklearn.__version__,
                "pandas": pd.__version__, "numpy": np.__version__, "principal": PRINCIPAL,
                "variantes": VARIANTES, "semillas": SEMILLAS, "contaminacion_cuantiles": CONTAMINACION,
                "configuraciones": CONFIG, "filas": {}}

    for nombre, vars_ in CONFIG.items():
        ok = d[vars_].notna().all(axis=1).to_numpy()
        X = d.loc[ok, vars_].to_numpy()
        registro["filas"][nombre] = int(ok.sum())
        semillas = SEMILLAS if nombre in ("A", "B") else [0]
        for s in semillas:
            col = f"{nombre}_s{s}"
            out[col] = np.nan
            out.loc[ok, col] = puntuar(X, s, **PRINCIPAL)
        # reproducibilidad: misma semilla, mismo puntaje
        assert np.array_equal(puntuar(X, 0, **PRINCIPAL), out.loc[ok, f"{nombre}_s0"].to_numpy())
        if nombre in ("A", "B"):
            for v in VARIANTES:
                out.loc[ok, f"{nombre}_n{v['n_estimators']}_m{v['max_samples']}"] = puntuar(X, 0, **v)
            # sensibilidad temporal: ajuste en 2000-2022, puntaje sobre todo el periodo
            entren = ok & (d["ano"] <= 2022).to_numpy()
            out.loc[ok, f"{nombre}_hasta2022"] = puntuar(d.loc[entren, vars_].to_numpy(), 0, **PRINCIPAL, X_eval=X)
            sc = out.loc[ok, f"{nombre}_s0"]
            for c in CONTAMINACION:
                out.loc[ok, f"{nombre}_anomala_{int(c*100):02d}"] = (sc >= sc.quantile(1 - c)).astype(int)
            out.loc[ok, f"{nombre}_rango"] = sc.rank(ascending=False, method="min")
        print(f"configuración {nombre}: {ok.sum()} filas puntuadas")

    out.to_csv(SALIDA, index=False, encoding="utf-8")
    (RES / "f3_parametros.json").write_text(json.dumps(registro, indent=2, ensure_ascii=False), encoding="utf-8")

    # ------------------------------------------------------------- resúmenes
    cols = ["ano", "semana", "departamento", "provincia", "distrito", "casos_semanales"]
    for n in ("A", "B"):
        top = out.sort_values(f"{n}_s0", ascending=False).head(20)[cols + [f"{n}_s0"]]
        top.to_csv(RES / f"f3_top20_{n}.csv", index=False)
        print(f"\n== Top 20 configuración {n} (semilla 0) ==")
        print(top.round(3).to_string(index=False))

    filas = []
    for n in ("A", "B"):
        m = out[out[f"{n}_anomala_01"] == 1]
        filas.append({"config": n, "anomalas_1pct": len(m),
                      "pct_en_2023_2024": round(100 * m.ano.isin([2023, 2024]).mean(), 1),
                      "pct_semanas_sin_registro": round(100 * m.semana_sin_registro.mean(), 1),
                      "departamentos": m.departamento.nunique(),
                      "ayacucho": int((m.departamento == "AYACUCHO").sum()),
                      "piura": int((m.departamento == "PIURA").sum())})
    res = pd.DataFrame(filas)
    res.to_csv(RES / "f3_resumen_1pct.csv", index=False)
    print("\n== Observaciones en el 1 % superior ==")
    print(res.to_string(index=False))

    print("\n== Sensibilidad temporal: % de 2023-2024 dentro del 1 % superior ==")
    for n in ("A", "B"):
        for c in (f"{n}_s0", f"{n}_hasta2022"):
            sc = out[c]
            top = out[sc >= sc.quantile(0.99)]
            print(f"{c:12s}: {round(100 * top.ano.isin([2023, 2024]).mean(), 1)} %")

    ay = out[out.departamento == "AYACUCHO"]
    print("\n== Ayacucho: observaciones en el 1 % superior por año ==")
    print(pd.DataFrame({n: ay[ay[f"{n}_anomala_01"] == 1].groupby("ano").size() for n in ("A", "B")})
          .fillna(0).astype(int).to_string())


if __name__ == "__main__":
    main()
