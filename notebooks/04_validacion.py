# Databricks notebook source
# MAGIC %md
# MAGIC # 04 - Verificación
# MAGIC Si alguna comprobación falla, el notebook lanza un error y el Job queda en rojo.
# MAGIC También compara las métricas de Spark con las esperadas, calculadas en local sin Spark.

# COMMAND ----------

import json
import os

dbutils.widgets.text("catalogo", "workspace")
dbutils.widgets.text("lote", "lote_01")
catalogo = dbutils.widgets.get("catalogo")
lote = dbutils.widgets.get("lote")
silver = f"{catalogo}.ventas_silver"
gold = f"{catalogo}.ventas_gold"

# Cada consulta devuelve el número de problemas: lo correcto es 0.
COMPROBACIONES = {
    "pedido_id único": f"SELECT COUNT(*) - COUNT(DISTINCT pedido_id) FROM {silver}.pedidos",
    "cliente_id único": f"SELECT COUNT(*) - COUNT(DISTINCT cliente_id) FROM {silver}.clientes",
    "producto_id único": f"SELECT COUNT(*) - COUNT(DISTINCT producto_id) FROM {silver}.productos",
    "pedidos sin campos nulos ni valores inválidos": f"""
        SELECT COUNT(*) FROM {silver}.pedidos
        WHERE pedido_id IS NULL OR fecha_pedido IS NULL OR fecha_actualizacion IS NULL
           OR estado IS NULL OR cantidad IS NULL OR cantidad <= 0 OR importe IS NULL OR importe <= 0""",
    "sin pedidos huérfanos": f"""
        SELECT COUNT(*) FROM {silver}.pedidos p
        LEFT ANTI JOIN {silver}.clientes c ON p.cliente_id = c.cliente_id""",
    "leídos = rechazados + duplicados + válidos": f"""
        SELECT COUNT(*) FROM {silver}.metricas_calidad
        WHERE leidos <> rechazados + duplicados + validos_unicos""",
    "métricas de rechazo = filas en la tabla de rechazos": f"""
        SELECT COUNT(*) FROM {silver}.metricas_calidad m
        LEFT JOIN (SELECT lote, entidad, COUNT(*) n FROM {silver}.rechazos GROUP BY lote, entidad) r
          USING (lote, entidad)
        WHERE m.rechazados <> COALESCE(r.n, 0)""",
}

for mart in ("ventas_mensuales", "ventas_producto", "ventas_cliente"):
    COMPROBACIONES[f"total de {mart} = total de Silver"] = f"""
        SELECT CASE WHEN (SELECT SUM(importe_total) FROM {gold}.{mart})
                     <=> (SELECT SUM(importe) FROM {silver}.pedidos WHERE estado <> 'cancelado')
               THEN 0 ELSE 1 END"""

# COMMAND ----------

fallos = []
for nombre, consulta in COMPROBACIONES.items():
    problemas = spark.sql(consulta).first()[0]
    print(f"{'OK   ' if problemas == 0 else 'FALLO'} {nombre} ({problemas})")
    if problemas != 0:
        fallos.append(nombre)

# COMMAND ----------

with open(os.path.abspath("../data/esperado.json"), encoding="utf-8") as f:
    esperado = json.load(f)

if lote in esperado:
    filas = spark.sql(f"SELECT * FROM {silver}.metricas_calidad WHERE lote = :lote",
                      args={"lote": lote}).collect()
    obtenidas = {r["entidad"]: r.asDict() for r in filas}
    for entidad, valores in esperado[lote].items():
        real = {k: obtenidas.get(entidad, {}).get(k) for k in valores}
        correcto = real == valores
        print(f"{'OK   ' if correcto else 'FALLO'} {lote}/{entidad}: esperado {valores}, obtenido {real}")
        if not correcto:
            fallos.append(f"métricas de {entidad}")

assert not fallos, f"Comprobaciones fallidas: {fallos}"

# COMMAND ----------

display(spark.table(f"{silver}.metricas_calidad").orderBy("lote", "entidad"))

# COMMAND ----------

display(spark.sql(f"DESCRIBE HISTORY {silver}.pedidos"))
