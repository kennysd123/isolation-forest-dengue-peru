"""Brotes simulados (lógica de Bédubourg y Le Strat, 2017).

Uso (desde la raíz del repositorio; tarda unos 35 min):
    python src/brotes_simulados.py

Idea: en una serie real se suma un brote sintético de tamaño conocido. Como aquí la verdad
SÍ se conoce (la puso el script), se puede medir qué fracción de brotes detecta cada método.
Es la única métrica tipo sensibilidad del estudio; NO es una sensibilidad sobre brotes reales.

Diseño:
  - Distritos: los 8 de Ayacucho incluidos en la malla + 40 distritos del resto del país
    elegidos al azar (semilla 2026).
  - Semanas de inicio elegibles: filas puntuadas por A y B, años 2005-2024, el brote cabe en
    la ventana del distrito y ninguna de sus semanas era ya señal (IF A, IF B, Z o canal).
    15 inicios por distrito de Ayacucho y 4 por distrito del resto, al azar.
  - Brote: a cada semana del brote se le suman ceil(k * max(esperado, 1)) casos, con
    esperado = expm1(hist_media) (casos típicos de esa semana en los años previos),
    k = 2, 4, 8 y duración de 1, 2 o 3 semanas.
  - Tras sumar, se recalculan las variables del distrito con la misma función de caracteristicas.py
    (caracteristicas.calcular_variables). El contexto de otros distritos no cambia.
  - Se puntúa con los modelos A y B ya ajustados (semilla 0, como modelo_if.py) y se usa el umbral
    del 1 % superior del ajuste original.
  - Detectado: alguna semana del brote es señal (IF: 1 % superior y por encima de lo esperado;
    Z: z_hist en el 1 % superior; canal endémico: casos > media + 2 DE).
"""
from pathlib import Path
import math
import sys
import time

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import caracteristicas as C  # noqa: E402
import evaluacion as E  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATOS = ROOT / "data" / "processed"
RES = ROOT / "results" / "tables"

SEMILLA = 2026
K = [2, 4, 8]
DURACION = [1, 2, 3]
N_NACIONAL, INICIOS_AYA, INICIOS_NAC = 40, 15, 4
CONFIG = E.CONFIG


def main() -> None:
    t0 = time.time()
    rng = np.random.default_rng(SEMILLA)
    cal = C.calendario()
    agr = C.cargar()
    f = pd.read_csv(DATOS / "dengue_caracteristicas.csv", dtype={"ubigeo": str})
    f["log_casos_menos_media4"] = f["log_casos"] - f["media4_previa"]
    p = pd.read_csv(DATOS / "puntajes_if.csv", dtype={"ubigeo": str},
                    usecols=["ubigeo", "periodo", "A_s0", "B_s0"])
    marcas = pd.read_csv(DATOS / "evaluacion_marcas.csv", dtype={"ubigeo": str})
    f = f.merge(p, on=["ubigeo", "periodo"], validate="one_to_one").merge(
        marcas, on=["ubigeo", "periodo"], validate="one_to_one")

    # Modelos de modelo_if.py (semilla 0, principal) y umbrales del 1 % superior
    modelos, umbral = {}, {}
    for n, v in CONFIG.items():
        ok = f[v].notna().all(axis=1)
        modelos[n] = IsolationForest(n_estimators=300, max_samples=256, random_state=0, n_jobs=-1).fit(f.loc[ok, v])
        muestra = f[ok].sample(2000, random_state=SEMILLA)
        assert np.allclose(-modelos[n].score_samples(muestra[v]), muestra[f"{n}_s0"]), "no reproduce modelo_if.py"
        modelos[n].set_params(n_jobs=1)
        umbral[n] = f.loc[ok, f"{n}_s0"].quantile(0.99)
    b_ok = f[CONFIG["B"]].notna().all(axis=1)
    umbral["Z"] = f.loc[b_ok, "z_hist"].quantile(1 - 0.01)  # igual que Z_1pct de evaluacion.py (empates aparte)
    print("umbrales:", {k: round(v, 4) for k, v in umbral.items()})

    # Distritos
    ay = sorted(f.loc[f.departamento == "AYACUCHO", "ubigeo"].unique())
    resto = sorted(set(f.loc[b_ok & f.A_s0.notna(), "ubigeo"]) - set(ay))
    nac = list(rng.choice(resto, N_NACIONAL, replace=False))
    print(f"distritos: Ayacucho {len(ay)} | resto del país {len(nac)}")

    malla_cols = ["ubigeo", "periodo", "ano", "semana", "fecha_inicio", "sem53_2009", "casos_semanales",
                  "casos_graves", "casos_con_alarma", "casos_femeninos", "semana_sin_registro",
                  "departamento", "provincia", "distrito"]
    filas = []
    for grupo, lista, n_ini in (("Ayacucho", ay, INICIOS_AYA), ("Resto del país", nac, INICIOS_NAC)):
        for u in lista:
            serie = f[f.ubigeo == u].sort_values("periodo").reset_index(drop=True)
            marcada = (serie.A_senal | serie.B_senal | (serie.canal_alerta == 1)
                       | (serie.z_hist >= umbral["Z"])).to_numpy()
            puntuable = (serie[CONFIG["A"] + CONFIG["B"]].notna().all(axis=1) & serie.ano.between(2005, 2024)).to_numpy()
            elegibles = [i for i in range(len(serie) - max(DURACION) - 8)
                         if puntuable[i] and not marcada[i:i + max(DURACION)].any()]
            if not elegibles:
                print(f"  {u}: sin semanas elegibles")
                continue
            inicios = rng.choice(elegibles, min(n_ini, len(elegibles)), replace=False)
            for i in inicios:
                esperado = max(math.expm1(serie.loc[i, "hist_media"]), 1.0)
                for k in K:
                    extra = math.ceil(k * esperado)
                    for dur in DURACION:
                        sem = list(range(i, i + dur))
                        m = serie[malla_cols].copy()
                        m.loc[sem, "casos_semanales"] += extra
                        m.loc[sem, "semana_sin_registro"] = 0
                        v = C.calcular_variables(m, agr, cal)
                        v["otros_distritos_prov_activos"] = serie["otros_distritos_prov_activos"].to_numpy()
                        v["log_casos_menos_media4"] = v["log_casos"] - v["media4_previa"]
                        ventana = v.loc[sem]
                        enc = E.encima(ventana)
                        fila = {"grupo": grupo, "ubigeo": u, "distrito": serie.loc[i, "distrito"],
                                "ano": int(serie.loc[i, "ano"]), "semana": int(serie.loc[i, "semana"]),
                                "esperado": round(esperado, 2), "k": k, "duracion": dur, "casos_sumados_por_semana": extra}
                        for n, vars_ in CONFIG.items():
                            sc = -modelos[n].score_samples(ventana[vars_])
                            fila[f"IF_{n}"] = bool(((sc >= umbral[n]) & enc.to_numpy()).any())
                        fila["Z"] = bool((ventana.z_hist >= umbral["Z"]).any())
                        canal = E.canal_endemico(v).loc[sem, "canal_alerta"]
                        fila["canal"] = bool((canal == 1).any())
                        fila["canal_definido"] = bool(canal.notna().all())
                        # efecto colateral: semanas posteriores que pasan al 1 % superior de B
                        post = v.loc[i + dur:i + dur + 7]
                        post = post[post[CONFIG["B"]].notna().all(axis=1)]
                        sc_post = -modelos["B"].score_samples(post[CONFIG["B"]]) if len(post) else np.array([])
                        fila["B_post_1pct_nuevas"] = int(((sc_post >= umbral["B"])
                                                          & (serie.loc[post.index, "B_s0"] < umbral["B"]).to_numpy()).sum())
                        filas.append(fila)
            print(f"  {grupo} {u} listo ({len(filas)} escenarios, {time.time() - t0:.0f} s)", flush=True)

    sim = pd.DataFrame(filas)
    sim.to_csv(RES / "f4_brotes_simulados_detalle.csv", index=False)
    metodos = ["IF_A", "IF_B", "Z", "canal"]
    tasa = sim.groupby(["grupo", "k", "duracion"])[metodos].mean().mul(100).round(1)
    tasa["escenarios"] = sim.groupby(["grupo", "k", "duracion"]).size()
    tasa.to_csv(RES / "f4_brotes_simulados_deteccion.csv")
    print("\n== % de brotes simulados detectados ==")
    print(tasa.to_string())
    print("\n== Por grupo y k (todas las duraciones) ==")
    print(sim.groupby(["grupo", "k"])[metodos].mean().mul(100).round(1).to_string())
    print("\ncanal endémico definido en las semanas del brote:",
          sim.groupby("grupo").canal_definido.mean().mul(100).round(1).to_dict())
    print("semanas posteriores que pasan al 1 % superior de B (media por escenario):",
          sim.groupby("grupo").B_post_1pct_nuevas.mean().round(2).to_dict())

    # Tasa de señal basal en las semanas no simuladas de esos distritos (datos reales; NO son
    # falsas alarmas confirmadas, porque pueden ser brotes reales).
    base = f[f.ubigeo.isin(ay + nac) & b_ok & f.A_s0.notna()].copy()
    base["grupo"] = np.where(base.departamento == "AYACUCHO", "Ayacucho", "Resto del país")
    base["Z"] = base.z_hist >= umbral["Z"]
    base["canal"] = base.canal_alerta == 1
    basal = base.groupby("grupo")[["A_senal", "B_senal", "Z", "canal"]].mean().mul(100).round(2)
    basal.columns = metodos
    basal["semanas"] = base.groupby("grupo").size()
    basal.to_csv(RES / "f4_tasa_senal_basal.csv")
    print("\n== % de semanas reales con señal en esos distritos (tasa basal, no falsas alarmas confirmadas) ==")
    print(basal.to_string())
    print(f"\ntiempo total: {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
