"""Exporta desde Databricks los datos del grafo a grafo/grafo.csv (sin nombres ni correos).

Uso: python grafo/exportar.py <perfil> <id_warehouse>   (catálogo: workspace)
"""
import csv
import sys
from pathlib import Path

CARPETA = Path(__file__).resolve().parent
sys.path.append(str(CARPETA.parent / "docs"))
from recoger_evidencias import sql  # Lee perfil y warehouse de los argumentos

CONSULTA = """
SELECT p.pedido_id, p.estado, p.importe, p.cliente_id,
       coalesce(c.pais, 'Desconocido') AS pais,
       p.producto_id,
       coalesce(pr.categoria, 'Sin categoria') AS categoria
FROM workspace.ventas_silver.pedidos p
JOIN workspace.ventas_silver.clientes c USING (cliente_id)
JOIN workspace.ventas_silver.productos pr USING (producto_id)
ORDER BY p.pedido_id"""

if __name__ == "__main__":
    r = sql(CONSULTA)
    with (CARPETA / "grafo.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(r["columnas"])
        w.writerows(r["filas"])
    print(f"{len(r['filas'])} filas")
