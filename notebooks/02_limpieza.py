# Databricks notebook source
# MAGIC %md
# MAGIC # 02 - Silver: limpieza, reglas de calidad, rechazos, deduplicación y MERGE
# MAGIC Las reglas viven en `src/limpieza.py` y se aplican con una UDF. Se prefiere una UDF a funciones
# MAGIC nativas porque así las mismas reglas se prueban en local sin Spark. El coste es menor
# MAGIC rendimiento, asumible con este volumen.

# COMMAND ----------

import os
import sys

from delta.tables import DeltaTable
from pyspark import cloudpickle
from pyspark.sql import Window
from pyspark.sql import functions as F
from pyspark.sql import types as T

sys.path.append(os.path.abspath(".."))
from src import limpieza

# Envía el módulo junto con la UDF: los ejecutores no necesitan importarlo.
cloudpickle.register_pickle_by_value(limpieza)

dbutils.widgets.text("catalogo", "workspace")
dbutils.widgets.text("lote", "lote_01")
catalogo = dbutils.widgets.get("catalogo")
lote = dbutils.widgets.get("lote")
silver = f"{catalogo}.ventas_silver"

TIPOS = {"cantidad": "INT", "precio_unitario": "DECIMAL(10,2)", "precio_lista": "DECIMAL(10,2)",
         "fecha_pedido": "TIMESTAMP", "fecha_actualizacion": "TIMESTAMP"}

ESQUEMA_UDF = T.StructType([
    T.StructField("valores", T.MapType(T.StringType(), T.StringType())),
    T.StructField("motivos", T.ArrayType(T.StringType())),
    T.StructField("avisos", T.ArrayType(T.StringType())),
    T.StructField("huella", T.StringType()),
])


def crear_udf(entidad):
    def aplicar(linea, cabecera):
        r = limpieza.limpiar(entidad, linea, cabecera)
        return r["valores"], r["motivos"], r["avisos"], limpieza.huella(r["valores"])
    return F.udf(aplicar, ESQUEMA_UDF)


def merge_scd1(df, tabla, clave):
    """SCD tipo 1. Solo actualiza si el dato entrante es más reciente,
    así reprocesar un lote antiguo no pisa datos nuevos."""
    if not spark.catalog.tableExists(tabla):
        df.limit(0).write.saveAsTable(tabla)
    (DeltaTable.forName(spark, tabla).alias("t")
        .merge(df.alias("s"), f"t.{clave} = s.{clave}")
        .whenMatchedUpdateAll(condition="s.fecha_actualizacion > t.fecha_actualizacion")
        .whenNotMatchedInsertAll()
        .execute())


def reemplazar_lote(df, tabla, columna_lote="lote"):
    """Idempotente: borra lo que este lote hubiera escrito antes y lo vuelve a escribir."""
    if spark.catalog.tableExists(tabla):
        spark.sql(f"DELETE FROM {tabla} WHERE {columna_lote} = :lote", args={"lote": lote})
    df.write.mode("append").saveAsTable(tabla)

# COMMAND ----------

rechazos, metricas = [], []

# El orden importa: las dimensiones se cargan antes para comprobar la integridad de los pedidos.
for entidad in ("clientes", "productos", "pedidos"):
    clave = limpieza.CLAVES[entidad]
    columnas = limpieza.COLUMNAS[entidad]

    crudos = (spark.table(f"{catalogo}.ventas_bronze.{entidad}_raw")
              .where(F.col("_lote") == lote)
              # Las cabeceras (la real y sus copias) no son datos
              .where("cabecera IS NULL OR NOT (regexp_replace(linea, '^\\ufeff', '') <=> cabecera)"))

    evaluados = (crudos
                 .withColumn("r", crear_udf(entidad)("linea", "cabecera"))
                 .select("linea", "r.motivos", "r.avisos", "r.huella",
                         *[F.col("r.valores").getItem(c).alias(c) for c in columnas]))

    if entidad == "pedidos":
        for dimension, columna in (("clientes", "cliente_id"), ("productos", "producto_id")):
            ids = spark.table(f"{silver}.{dimension}").select(columna, F.lit(True).alias("_existe"))
            motivo = f"{dimension[:-1]}_desconocido"
            evaluados = (evaluados.join(ids, columna, "left")
                         .withColumn("motivos", F.when(
                             F.col(columna).isNotNull() & F.col("_existe").isNull(),
                             F.array_union("motivos", F.array(F.lit(motivo))))
                             .otherwise(F.col("motivos")))
                         .drop("_existe"))

    correctos = evaluados.where(F.size("motivos") == 0)
    ventana = Window.partitionBy(clave).orderBy(F.col("fecha_actualizacion").desc(), F.col("huella").desc())
    unicos = (correctos.withColumn("_n", F.row_number().over(ventana))
              .where("_n = 1")
              .select(*[F.col(c).cast(TIPOS.get(c, "STRING")).alias(c) for c in columnas]))
    if entidad == "pedidos":
        unicos = (unicos
                  .withColumn("importe", (F.col("cantidad") * F.col("precio_unitario")).cast("DECIMAL(12,2)"))
                  .withColumn("mes", F.date_format("fecha_pedido", "yyyy-MM")))

    leidos = crudos.count()
    n_rechazados = evaluados.where(F.size("motivos") > 0).count()
    n_unicos = unicos.count()
    n_avisos = correctos.where(F.size("avisos") > 0).count()
    metricas.append((lote, entidad, leidos, n_rechazados,
                     leidos - n_rechazados - n_unicos, n_unicos, n_avisos))

    rechazos.append(evaluados.where(F.size("motivos") > 0).select(
        F.lit(lote).alias("lote"), F.lit(entidad).alias("entidad"), "linea", "motivos"))

    merge_scd1(unicos, f"{silver}.{entidad}", clave)

# COMMAND ----------

todos = rechazos[0].unionByName(rechazos[1]).unionByName(rechazos[2])
reemplazar_lote(todos, f"{silver}.rechazos")

df_metricas = spark.createDataFrame(
    metricas,
    "lote STRING, entidad STRING, leidos LONG, rechazados LONG, duplicados LONG, "
    "validos_unicos LONG, filas_con_avisos LONG",
).withColumn("procesado_en", F.current_timestamp())
reemplazar_lote(df_metricas, f"{silver}.metricas_calidad")

# COMMAND ----------

display(df_metricas)

# COMMAND ----------

display(spark.table(f"{silver}.rechazos").where(F.col("lote") == lote)
        .select("entidad", F.explode("motivos").alias("motivo"))
        .groupBy("entidad", "motivo").count().orderBy("entidad", F.desc("count")))

# COMMAND ----------

display(spark.table(f"{silver}.rechazos").where(F.col("lote") == lote))
