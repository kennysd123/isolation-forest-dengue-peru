"""Figuras de la evaluación.

Uso (desde la raíz del repositorio):
    python src/figuras.py

f4_ayacucho_senales.png   casos semanales de los 8 distritos de Ayacucho y señales de IF-B
f4_brotes_simulados.png    % de brotes simulados detectados por método y tamaño (si existe la tabla)
"""
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
DATOS = ROOT / "data" / "processed"
TABLAS = ROOT / "results" / "tables"
RES = ROOT / "results" / "figures"

AZUL, AZUL_OSCURO = "#257de0", "#0e3d7e"
SERIES = {"IF_B": "#257de0", "IF_A": "#f47230", "Z": "#00b894", "canal": "#f2a600"}  # orden categórico fijo
NOMBRES = {"IF_B": "IF config. B", "IF_A": "IF config. A", "Z": "Puntuación Z", "canal": "Canal endémico"}
TEXTO, TEXTO2, GRILLA = "#1f1f1f", "#6b6b6b", "#e6e6e6"

plt.rcParams.update({"font.size": 9, "axes.edgecolor": GRILLA, "axes.labelcolor": TEXTO2,
                     "xtick.color": TEXTO2, "ytick.color": TEXTO2, "axes.spines.top": False,
                     "axes.spines.right": False})


def ayacucho() -> None:
    f = pd.read_csv(DATOS / "dengue_caracteristicas.csv", dtype={"ubigeo": str},
                    usecols=["ubigeo", "periodo", "fecha_inicio", "casos_semanales", "departamento", "provincia", "distrito"])
    m = pd.read_csv(DATOS / "evaluacion_marcas.csv", dtype={"ubigeo": str}, usecols=["ubigeo", "periodo", "B_senal"])
    d = f[f.departamento == "AYACUCHO"].merge(m, on=["ubigeo", "periodo"])
    d["fecha_inicio"] = pd.to_datetime(d.fecha_inicio)
    orden = d.groupby("distrito").casos_semanales.sum().sort_values(ascending=False).index
    fig, ejes = plt.subplots(4, 2, figsize=(9, 8), sharex=True)
    for ax, dist in zip(ejes.flat, orden):
        s = d[d.distrito == dist].sort_values("fecha_inicio")
        ax.plot(s.fecha_inicio, s.casos_semanales, color=AZUL, lw=1.2)
        sen = s[s.B_senal]
        ax.scatter(sen.fecha_inicio, sen.casos_semanales, s=36, color=AZUL_OSCURO, edgecolor="white",
                   linewidth=1.5, zorder=3, label="Señal IF-B (subida)")
        ax.set_title(f"{dist.title()} ({s.provincia.iloc[0].title()}) · {len(sen)} señal{'' if len(sen) == 1 else 'es'}",
                     loc="left", fontsize=9, color=TEXTO)
        ax.grid(axis="y", color=GRILLA, lw=0.6)
        ax.set_ylim(bottom=0)
    for ax in ejes[:, 0]:
        ax.set_ylabel("casos por semana")
    ejes.flat[0].legend(frameon=False, loc="upper left", fontsize=8)
    fig.suptitle("Ayacucho: casos semanales de dengue por distrito y señales de Isolation Forest (config. B), "
                 "2015–2024", x=0.01, ha="left", fontsize=10, color=TEXTO)
    fig.text(0.01, 0.005, "Señal = 1 % superior del puntaje y por encima de lo esperado. Una señal estadística "
             "no es un brote confirmado. Fuente: datos abiertos de vigilancia del dengue 2000–2024.",
             fontsize=7.5, color=TEXTO2)
    fig.tight_layout(rect=(0, 0.02, 1, 0.97))
    fig.savefig(RES / "f4_ayacucho_senales.png", dpi=200)
    print("figura:", RES / "f4_ayacucho_senales.png")


def simulados() -> None:
    ruta = TABLAS / "f4_brotes_simulados_detalle.csv"
    if not ruta.exists():
        print("sin tabla de brotes simulados; se omite la figura")
        return
    sim = pd.read_csv(ruta)
    fig, ejes = plt.subplots(1, 2, figsize=(9, 3.6), sharey=True)
    for ax, grupo in zip(ejes, ["Ayacucho", "Resto del país"]):
        t = sim[sim.grupo == grupo].groupby("k")[list(SERIES)].mean().mul(100)
        for met, color in SERIES.items():
            ax.plot(t.index, t[met], color=color, lw=2, marker="o", ms=6, mec="white", mew=1.5)
        # etiquetas directas separadas al menos 7 puntos porcentuales para que no se monten
        fin = sorted(((t[m].iloc[-1], m) for m in SERIES), reverse=True)
        pos, prev = {}, None
        for y, met in fin:
            y_lab = y if prev is None else min(y, prev - 7)
            pos[met], prev = y_lab, y_lab
        for met in SERIES:
            ax.annotate(f"{NOMBRES[met]} ({t[met].iloc[-1]:.0f} %)", (t.index[-1], t[met].iloc[-1]),
                        xytext=(t.index[-1] + 0.4, pos[met]), textcoords="data", va="center",
                        fontsize=8, color=TEXTO)
        n = sim[sim.grupo == grupo].groupby(["ubigeo", "ano", "semana"]).ngroups
        ax.set_title(f"{grupo} ({n} inicios × 3 tamaños × 3 duraciones)", loc="left", fontsize=9, color=TEXTO)
        ax.set_xticks([2, 4, 8], ["×2", "×4", "×8"])
        ax.set_xlim(1.5, 11.5)
        ax.set_ylim(0, 100)
        ax.grid(axis="y", color=GRILLA, lw=0.6)
        ax.set_xlabel("casos sumados por semana (múltiplo de lo esperado)")
    ejes[0].set_ylabel("% de brotes simulados detectados")
    fig.suptitle("Detección de brotes simulados por método (1–3 semanas)", x=0.01, ha="left", fontsize=10, color=TEXTO)
    fig.text(0.01, 0.01, "Brotes sintéticos sumados a series reales: la verdad es conocida solo porque es simulada. "
             "No es una sensibilidad sobre brotes reales.", fontsize=7.5, color=TEXTO2)
    fig.tight_layout(rect=(0, 0.04, 1, 0.95))
    fig.savefig(RES / "f4_brotes_simulados.png", dpi=200)
    print("figura:", RES / "f4_brotes_simulados.png")


if __name__ == "__main__":
    RES.mkdir(parents=True, exist_ok=True)
    ayacucho()
    simulados()
