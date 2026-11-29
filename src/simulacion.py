"""Réplica en Python de las operaciones de Silver (deduplicación, integridad y MERGE).

Sirve para calcular en local los resultados ESPERADOS. No es una prueba de Spark.

Uso: python src/simulacion.py
"""
import json
import re
from collections import Counter
from pathlib import Path

if __package__ in (None, ""):
    import sys
    sys.path.append(str(Path(__file__).resolve().parents[1]))
from src.limpieza import CLAVES, huella, limpiar

ORDEN = ("clientes", "productos", "pedidos")
FICHEROS = {"clientes": "clientes.csv", "productos": "productos.csv", "pedidos": "pedidos.json"}


def leer_bruto(carpeta, entidad):
    """Devuelve (cabecera, líneas) igual que Bronze, sin las copias exactas de la cabecera."""
    contenido = (Path(carpeta) / FICHEROS[entidad]).read_bytes().decode("utf-8")
    lineas = re.split(r"\r\n|\r|\n", contenido)
    if lineas and lineas[-1] == "":
        lineas.pop()
    if entidad == "pedidos":
        return None, lineas
    cabecera = lineas[0].lstrip("﻿")
    return cabecera, [x for x in lineas if x.lstrip("﻿") != cabecera]


def procesar_lote(estado, carpeta):
    """Aplica un lote sobre el estado de Silver. Devuelve (métricas, rechazos)."""
    metricas, rechazos = {}, {}
    for entidad in ORDEN:
        cabecera, lineas = leer_bruto(carpeta, entidad)
        correctos, malos, avisos = [], [], 0
        for linea in lineas:
            r = limpiar(entidad, linea, cabecera)
            v, motivos = r["valores"], list(r["motivos"])
            if entidad == "pedidos" and v:
                for ref in ("clientes", "productos"):
                    clave = v.get(CLAVES[ref])
                    if clave and clave not in estado[ref]:
                        motivos.append(f"{ref[:-1]}_desconocido")
            if motivos:
                malos.append((linea, motivos))
            else:
                correctos.append(v)
                avisos += bool(r["avisos"])

        unicos = {}
        for v in correctos:
            k = v[CLAVES[entidad]]
            orden = (v["fecha_actualizacion"], huella(v))
            if k not in unicos or orden > unicos[k][0]:
                unicos[k] = (orden, v)
        for k, (_, v) in unicos.items():  # MERGE SCD1
            actual = estado[entidad].get(k)
            if actual is None or v["fecha_actualizacion"] > actual["fecha_actualizacion"]:
                estado[entidad][k] = v

        metricas[entidad] = {"leidos": len(lineas), "rechazados": len(malos),
                             "duplicados": len(correctos) - len(unicos),
                             "validos_unicos": len(unicos), "filas_con_avisos": avisos,
                             "total_silver": len(estado[entidad])}
        rechazos[entidad] = malos
    return metricas, rechazos


def estado_vacio():
    return {e: {} for e in ORDEN}


if __name__ == "__main__":
    datos = Path(__file__).resolve().parents[1] / "data" / "sample"
    estado = estado_vacio()
    informe = {}
    for lote in ("lote_01", "lote_02"):
        metricas, rechazos = procesar_lote(estado, datos / lote)
        motivos = Counter(m for lista in rechazos.values() for _, ms in lista for m in ms)
        informe[lote] = {"metricas": metricas, "motivos_de_rechazo": dict(sorted(motivos.items()))}
    print(json.dumps(informe, indent=2, ensure_ascii=False))
