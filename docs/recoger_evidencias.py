"""Consulta Databricks con la CLI oficial y guarda resultados reales en docs/evidencias.json.

Requiere la CLI autenticada. No guarda usuarios, direcciones ni identificadores del workspace.
Uso: python docs/recoger_evidencias.py <perfil> <id_warehouse> [catalogo]
"""
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

PERFIL, WAREHOUSE = sys.argv[1], sys.argv[2]
CATALOGO = sys.argv[3] if len(sys.argv) > 3 else "workspace"
S, G, B = (f"{CATALOGO}.ventas_{capa}" for capa in ("silver", "gold", "bronze"))


def cli(*args):
    r = subprocess.run(["databricks", *args, "-p", PERFIL, "-o", "json"],
                       capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise SystemExit(r.stderr)
    return json.loads(r.stdout)


def sql(consulta):
    cuerpo = {"warehouse_id": WAREHOUSE, "statement": consulta, "wait_timeout": "50s"}
    r = cli("api", "post", "/api/2.0/sql/statements", "--json", json.dumps(cuerpo))
    while r["status"]["state"] in ("PENDING", "RUNNING"):
        time.sleep(5)
        r = cli("api", "get", f"/api/2.0/sql/statements/{r['statement_id']}")
    if r["status"]["state"] != "SUCCEEDED":
        raise SystemExit(json.dumps(r["status"], indent=2))
    # Las sentencias DDL y GRANT no devuelven columnas
    columnas = [c["name"] for c in r.get("manifest", {}).get("schema", {}).get("columns", [])]
    return {"columnas": columnas, "filas": r.get("result", {}).get("data_array", [])}


CONSULTAS = {
    "metricas": f"""SELECT lote, entidad, leidos, rechazados, duplicados, validos_unicos, filas_con_avisos
                    FROM {S}.metricas_calidad ORDER BY lote, entidad""",
    "totales": f"""SELECT 'bronze pedidos_raw' AS tabla, COUNT(*) AS filas FROM {B}.pedidos_raw
        UNION ALL SELECT 'silver clientes', COUNT(*) FROM {S}.clientes
        UNION ALL SELECT 'silver productos', COUNT(*) FROM {S}.productos
        UNION ALL SELECT 'silver pedidos', COUNT(*) FROM {S}.pedidos
        UNION ALL SELECT 'silver rechazos', COUNT(*) FROM {S}.rechazos
        UNION ALL SELECT 'filas de lote_03_error en bronze', COUNT(*)
                  FROM {B}.pedidos_raw WHERE _lote = 'lote_03_error'""",
    "rechazos": f"""SELECT lote, motivo, COUNT(*) AS filas FROM
        (SELECT lote, explode(motivos) AS motivo FROM {S}.rechazos)
        GROUP BY lote, motivo ORDER BY lote, filas DESC, motivo""",
    "ventas_mensuales": f"SELECT * FROM {G}.ventas_mensuales ORDER BY mes",
    "ventas_producto": f"SELECT * FROM {G}.ventas_producto ORDER BY importe_total DESC LIMIT 8",
    "ventas_cliente": f"""SELECT cliente_id, pais, pedidos, importe_total
                          FROM {G}.ventas_cliente ORDER BY importe_total DESC LIMIT 8""",
    "historial": f"""SELECT version, operation,
        operationMetrics['numSourceRows'] AS origen,
        operationMetrics['numTargetRowsInserted'] AS insertadas,
        operationMetrics['numTargetRowsUpdated'] AS actualizadas
        FROM (DESCRIBE HISTORY {S}.pedidos) ORDER BY version""",
    "objetos": f"""SELECT table_schema, table_name, table_type FROM {CATALOGO}.information_schema.tables
        WHERE table_schema LIKE 'ventas_%' ORDER BY table_schema, table_name""",
}


def ejecuciones():
    nombre = "dp750_pipeline_ventas"
    trabajo = next(j for j in cli("jobs", "list") if j["settings"]["name"].endswith(nombre))
    filas = []
    resumen = cli("jobs", "list-runs", "--job-id", str(trabajo["job_id"]))
    for n, r in enumerate(sorted(resumen, key=lambda x: x["start_time"]), 1):
        detalle = cli("jobs", "get-run", str(r["run_id"]))
        lote = next((p.get("value", p.get("default")) for p in detalle.get("job_parameters", [])
                     if p["name"] == "lote"), "?")
        tareas = {t["task_key"]: t["state"].get("result_state", t["state"]["life_cycle_state"])
                  for t in detalle["tasks"]}
        filas.append([n, lote, r["state"].get("result_state", "?"),
                      round((r["end_time"] - r["start_time"]) / 1000),
                      *[tareas.get(k, "-") for k in
                        ("preparar", "ingestar", "limpiar", "publicar", "verificar")]])
    return {"columnas": ["ejecucion", "lote", "resultado", "segundos", "preparar", "ingestar",
                         "limpiar", "publicar", "verificar"], "filas": filas}


if __name__ == "__main__":
    resultado = {"recogido_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
                 "ejecuciones": ejecuciones()}
    for clave, consulta in CONSULTAS.items():
        resultado[clave] = sql(consulta)
    destino = Path(__file__).resolve().parent / "evidencias.json"
    destino.write_text(json.dumps(resultado, indent=2, ensure_ascii=False), encoding="utf-8")
    for clave, tabla in resultado.items():
        if isinstance(tabla, dict):
            print(f"== {clave}: {tabla['columnas']}")
            for fila in tabla["filas"]:
                print("  ", fila)
