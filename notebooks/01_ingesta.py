# Databricks notebook source
# MAGIC %md
# MAGIC # 01 - Ingesta a Bronze
# MAGIC Bronze guarda **cada línea tal cual llega**, como texto. Con datos tan sucios, interpretarlos
# MAGIC al leer perdería información (líneas truncadas, campos de más, claves renombradas).
# MAGIC Antes de escribir se valida que las cabeceras CSV contengan las columnas obligatorias.
# MAGIC Se puede repetir: cada lote reemplaza solo sus propias filas.

# COMMAND ----------

import os
import sys

from pyspark.sql import functions as F

sys.path.append(os.path.abspath(".."))
from src.limpieza import COLUMNAS, columnas_cabecera

dbutils.widgets.text("catalogo", "workspace")
dbutils.widgets.text("lote", "lote_01")
catalogo = dbutils.widgets.get("catalogo")
lote = dbutils.widgets.get("lote")
ruta = f"/Volumes/{catalogo}/ventas_bronze/landing/{lote}"

FICHEROS = {"clientes": "clientes.csv", "productos": "productos.csv", "pedidos": "pedidos.json"}

# COMMAND ----------

# Primero se validan TODOS los ficheros; solo después se escribe.
cabeceras = {}
for entidad, fichero in FICHEROS.items():
    if not os.path.isfile(f"{ruta}/{fichero}"):
        raise FileNotFoundError(f"Falta {fichero} en {ruta}")
    if entidad == "pedidos":
        cabeceras[entidad] = None
        continue
    with open(f"{ruta}/{fichero}", encoding="utf-8-sig") as f:
        cabecera = f.readline().rstrip("\r\n")
    columnas = columnas_cabecera(cabecera)
    faltan = set(COLUMNAS[entidad]) - set(columnas)
    if faltan:
        raise ValueError(f"Esquema incorrecto en {fichero} ({lote}). Faltan: {sorted(faltan)}")
    if len(columnas) != len(set(columnas)):
        raise ValueError(f"Columnas repetidas en {fichero} ({lote}): {columnas}")
    sobran = sorted(set(columnas) - set(COLUMNAS[entidad]))
    if sobran:
        print(f"AVISO {fichero}: columnas no esperadas, se conservan en Bronze y se ignoran: {sobran}")
    cabeceras[entidad] = cabecera

# COMMAND ----------

for entidad, fichero in FICHEROS.items():
    df = spark.read.text(f"{ruta}/{fichero}").select(
        F.col("value").alias("linea"),
        F.lit(cabeceras[entidad]).cast("string").alias("cabecera"),
        F.lit(lote).alias("_lote"),
        F.col("_metadata.file_path").alias("_fichero"),
        F.current_timestamp().alias("_ingestado_en"),
    )
    tabla = f"{catalogo}.ventas_bronze.{entidad}_raw"
    if spark.catalog.tableExists(tabla):
        spark.sql(f"DELETE FROM {tabla} WHERE _lote = :lote", args={"lote": lote})
    df.write.mode("append").saveAsTable(tabla)
    filas = spark.table(tabla).where(F.col("_lote") == lote)
    print(f"{tabla}: {filas.count()} líneas de {lote}")
    display(filas.select("linea").limit(20))
