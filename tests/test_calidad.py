"""Pruebas locales sin Spark.

- Unitarias: cada normalizador.
- Extremo a extremo (simulado): la limpieza de los datos sucios debe reconstruir
  EXACTAMENTE la verdad de la que partió el generador.

No prueban Spark, Delta, MERGE real ni Unity Catalog.

Uso: python -m unittest discover -s tests -v
"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))
from src import limpieza as L
from src.generar_datos import generar
from src.simulacion import estado_vacio, procesar_lote


class PruebasNormalizadores(unittest.TestCase):
    def test_identificadores(self):
        for sucio in ["C001", " c001 ", "C-001", "c_1", "​C001"]:
            self.assertEqual(L.identificador(sucio, "C", 3), "C001", repr(sucio))
        for malo in [None, "", "N/A", "X001", "C1000", "C", "C0 0x"]:
            self.assertIsNone(L.identificador(malo, "C", 3), repr(malo))

    def test_fechas(self):
        esperado = "2026-03-04 05:06:07"
        for sucio in [esperado, "2026-03-04T05:06:07Z", "2026/03/04 05:06:07",
                      "04/03/2026 05:06:07", "04-03-2026 05:06:07", "1772600767"]:
            self.assertEqual(L.fecha(sucio), esperado, sucio)
        for mala in ["31/31/2026 00:00:00", "2026-02-30 10:00:00", "ayer", "", None]:
            self.assertIsNone(L.fecha(mala), repr(mala))

    def test_dinero(self):
        for sucio, esperado in [("12,50", "12.50"), ("€12.50", "12.50"), ("12,50 €", "12.50"),
                                ("1.234,56 EUR", "1234.56"), ("1,234.56", "1234.56"), ("7", "7.00")]:
            self.assertEqual(str(L.dinero(sucio)[0]), esperado, sucio)
        self.assertEqual(L.dinero("$12.50"), (None, "moneda_no_soportada"))
        for malo in ["1,234", "gratis", "-1", "0", "NaN", "99999999", ""]:
            self.assertIsNone(L.dinero(malo)[0], malo)

    def test_cantidad(self):
        for sucio in ["3", " 3 ", "3.0", "3,00", "+3"]:
            self.assertEqual(L.cantidad(sucio), 3, sucio)
        for mala in ["0", "-3", "2.5", "dos", "999999", "1e3", None]:
            self.assertIsNone(L.cantidad(mala), repr(mala))

    def test_texto_y_nulos(self):
        self.assertEqual(L.texto("  JosÃ©   NÃºÃ±ez "), "José Núñez")
        for nulo in ["NULL", " n/a ", "-", "", "NaN", None]:
            self.assertIsNone(L.texto(nulo), repr(nulo))

    def test_lineas_rotas(self):
        for linea, motivo in [('{"a": ', "json_corrupto"), ("[1]", "json_no_es_objeto"),
                              ("   ", "linea_vacia")]:
            self.assertEqual(L.limpiar("pedidos", linea)["motivos"], [motivo])
        cab = "cliente_id,nombre,email,pais,fecha_actualizacion"
        self.assertEqual(L.limpiar("clientes", "C001,x", cab)["motivos"], ["num_columnas"])
        self.assertEqual(L.limpiar("clientes", 'C001,"abc,d', cab)["motivos"], ["csv_corrupto"])


class PruebasExtremoAExtremo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.datos = Path(cls.tmp.name)
        cls.verdad = generar(cls.datos)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def comparar(self, estado, esperado):
        for entidad, filas in esperado.items():
            self.assertEqual(sorted(estado[entidad]), sorted(filas), f"claves de {entidad}")
            for clave, fila in filas.items():
                self.assertEqual(estado[entidad][clave], fila, f"{entidad} {clave}")

    def comprobar_balance(self, metricas):
        for entidad, m in metricas.items():
            self.assertEqual(m["leidos"], m["rechazados"] + m["duplicados"] + m["validos_unicos"], entidad)

    def test_dos_cargas_reconstruyen_la_verdad(self):
        estado = estado_vacio()
        m1, _ = procesar_lote(estado, self.datos / "lote_01")
        self.comprobar_balance(m1)
        self.comparar(estado, self.verdad["lote_01"])
        m2, _ = procesar_lote(estado, self.datos / "lote_02")
        self.comprobar_balance(m2)
        self.comparar(estado, self.verdad["lote_02"])

    def test_reprocesar_no_cambia_nada(self):
        estado = estado_vacio()
        for lote in ("lote_01", "lote_02", "lote_02", "lote_01"):
            procesar_lote(estado, self.datos / lote)
        self.comparar(estado, self.verdad["lote_02"])

    def test_otras_semillas(self):
        """La limpieza no depende de la suerte de una semilla concreta."""
        for semilla in range(1, 26):
            with tempfile.TemporaryDirectory() as carpeta:
                verdad = generar(Path(carpeta), semilla)
                estado = estado_vacio()
                for lote in ("lote_01", "lote_02"):
                    procesar_lote(estado, Path(carpeta) / lote)
                    self.comparar(estado, verdad[lote])

    def test_lote_erroneo_no_tiene_email(self):
        cabecera = (self.datos / "lote_03_error" / "clientes.csv").read_text("utf-8").splitlines()[0]
        self.assertEqual(set(L.COLUMNAS["clientes"]) - set(L.columnas_cabecera(cabecera)), {"email"})


if __name__ == "__main__":
    unittest.main()
