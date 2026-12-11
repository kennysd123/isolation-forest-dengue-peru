"""Prueba de no fuga temporal de las variables de src/caracteristicas.py.

Para una muestra de filas (distrito, periodo t), recalcula todas las variables usando
SOLO datos con periodo <= t (la malla del distrito y el agregado nacional truncados en t)
y comprueba que coinciden con las guardadas. Si alguna variable usara semanas futuras,
el valor truncado sería distinto.

Uso (desde la raíz del repositorio):
    python -m unittest discover -s tests -v
"""
from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import caracteristicas as C  # noqa: E402

N_MUESTRA = 150
SEMILLA = 2026


@unittest.skipUnless(C.CSV_AGR.exists() and C.CSV_INEI.exists(),
                     "faltan data/processed/dengue_distrito_semanal.csv o la tabla del INEI en data/dataset/")
class TestSinFuga(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cal = C.calendario()
        cls.agr = C.cargar()
        cls.agr_p = cls.agr.merge(cls.cal[["ano", "semana", "periodo"]], on=["ano", "semana"])
        cls.malla = C.construir_malla(cls.agr, cls.cal)
        cls.full = C.calcular_variables(cls.malla, cls.agr, cls.cal)
        rng = np.random.default_rng(SEMILLA)
        con = cls.full.index[cls.full.semana_sin_registro == 0]
        sin = cls.full.index[cls.full.semana_sin_registro == 1]
        cls.muestra = np.concatenate([rng.choice(con, N_MUESTRA // 2, replace=False),
                                      rng.choice(sin, N_MUESTRA // 2, replace=False)])

    def test_variables_usan_solo_pasado(self):
        for i in self.muestra:
            fila = self.full.loc[i]
            u, t = fila["ubigeo"], fila["periodo"]
            malla_t = self.malla[(self.malla.ubigeo == u) & (self.malla.periodo <= t)]
            agr_t = self.agr_p[self.agr_p.periodo <= t].drop(columns="periodo")
            rec = C.calcular_variables(malla_t, agr_t, self.cal)
            r = rec[rec.periodo == t].iloc[0]
            for v in C.VARIABLES:
                a, b = fila[v], r[v]
                if pd.isna(a) and pd.isna(b):
                    continue
                self.assertAlmostEqual(float(a), float(b), places=9,
                                       msg=f"{v} difiere en ubigeo={u}, periodo={t}")

    def test_malla_sin_duplicados_y_registros_conservados(self):
        self.assertFalse(self.full.duplicated(["ubigeo", "periodo"]).any())
        n_sem = self.agr_p.groupby("ubigeo")["periodo"].nunique()
        esperados = self.agr_p[self.agr_p.ubigeo.isin(n_sem[n_sem >= C.UMBRAL_SEMANAS].index)]
        self.assertEqual(int(self.full.casos_semanales.sum()), int(esperados.casos_semanales.sum()))

    def test_ceros_solo_dentro_de_la_ventana(self):
        bordes = self.full.groupby("ubigeo").agg(pmin=("periodo", "min"), pmax=("periodo", "max"))
        primeras = self.full.loc[self.full.groupby("ubigeo")["periodo"].idxmin()]
        ultimas = self.full.loc[self.full.groupby("ubigeo")["periodo"].idxmax()]
        self.assertTrue((primeras.semana_sin_registro == 0).all())
        self.assertTrue((ultimas.semana_sin_registro == 0).all())
        self.assertEqual(len(bordes), self.full.ubigeo.nunique())


if __name__ == "__main__":
    unittest.main()
