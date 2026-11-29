# Databricks notebook source
# MAGIC %md
# MAGIC # 00 - Preparación
# MAGIC Crea esquemas y un volumen administrado, y copia los ficheros de un lote al volumen.

# COMMAND ----------

import os
import shutil

dbutils.widgets.text("catalogo", "workspace")
dbutils.widgets.text("lote", "lote_01")
catalogo = dbutils.widgets.get("catalogo")
lote = dbutils.widgets.get("lote")

# COMMAND ----------

for capa in ("bronze", "silver", "gold"):
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {catalogo}.ventas_{capa}")
spark.sql(f"CREATE VOLUME IF NOT EXISTS {catalogo}.ventas_bronze.landing")

# COMMAND ----------

# La ruta es relativa a la carpeta notebooks/ del repositorio
origen = os.path.abspath(f"../data/sample/{lote}")
destino = f"/Volumes/{catalogo}/ventas_bronze/landing/{lote}"

if not os.path.isdir(origen):
    raise FileNotFoundError(f"No existe el lote: {origen}")

os.makedirs(destino, exist_ok=True)
for fichero in os.listdir(origen):
    shutil.copyfile(f"{origen}/{fichero}", f"{destino}/{fichero}")

display(dbutils.fs.ls(destino))
