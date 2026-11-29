# Databricks notebook source
# MAGIC %md
# MAGIC # 03 - Gold: tres data marts
# MAGIC Se recalculan completos desde Silver: con este volumen es simple y evita desajustes.
# MAGIC Los pedidos cancelados no cuentan como venta.
# MAGIC `INSERT OVERWRITE` conserva la tabla, y con ella sus permisos y comentarios.

# COMMAND ----------

dbutils.widgets.text("catalogo", "workspace")
catalogo = dbutils.widgets.get("catalogo")
silver = f"{catalogo}.ventas_silver"
gold = f"{catalogo}.ventas_gold"

MARTS = {
    "ventas_mensuales": f"""
        SELECT mes, COUNT(*) AS pedidos, SUM(cantidad) AS unidades, SUM(importe) AS importe_total
        FROM {silver}.pedidos WHERE estado <> 'cancelado' GROUP BY mes""",
    "ventas_producto": f"""
        SELECT p.producto_id, pr.nombre, pr.categoria,
               SUM(p.cantidad) AS unidades, SUM(p.importe) AS importe_total
        FROM {silver}.pedidos p JOIN {silver}.productos pr USING (producto_id)
        WHERE p.estado <> 'cancelado' GROUP BY p.producto_id, pr.nombre, pr.categoria""",
    "ventas_cliente": f"""
        SELECT c.cliente_id, c.nombre, c.email, c.pais,
               COUNT(*) AS pedidos, SUM(p.importe) AS importe_total
        FROM {silver}.pedidos p JOIN {silver}.clientes c USING (cliente_id)
        WHERE p.estado <> 'cancelado' GROUP BY c.cliente_id, c.nombre, c.email, c.pais""",
}

# COMMAND ----------

for nombre, consulta in MARTS.items():
    tabla = f"{gold}.{nombre}"
    if spark.catalog.tableExists(tabla):
        spark.sql(f"INSERT OVERWRITE {tabla} {consulta}")
    else:
        spark.sql(f"CREATE TABLE {tabla} AS {consulta}")
    display(spark.table(tabla))
