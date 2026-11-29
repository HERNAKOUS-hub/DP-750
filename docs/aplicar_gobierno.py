"""Ejecuta sql/03_seguridad.sql sentencia a sentencia y guarda las evidencias.

Modifica permisos. Requiere ser propietario y que existan los grupos.
Uso: python docs/aplicar_gobierno.py <perfil> <id_warehouse>   (catálogo: workspace)
"""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from recoger_evidencias import sql  # Lee perfil y warehouse de los argumentos

DOCS = Path(__file__).resolve().parent
MUESTRA = "SELECT cliente_id, email FROM workspace.ventas_gold.ventas_cliente ORDER BY cliente_id LIMIT 5"


def ocultar(valor):
    """Quita identificadores del workspace y correos de usuarios (no los sintéticos)."""
    if valor is None:
        return None
    valor = re.sub(r"_workspace_users_workspace_\d+", "[usuarios del workspace]", valor)
    return re.sub(r"[\w.+-]+@(?!example\.com)[\w-]+\.[\w.-]+", "[usuario]", valor)


def limpiar(tabla):
    return {"columnas": tabla["columnas"],
            "filas": [[ocultar(v) for v in fila] for fila in tabla["filas"]]}


def sentencias():
    texto = (DOCS.parent / "sql" / "03_seguridad.sql").read_text(encoding="utf-8")
    sin_comentarios = "\n".join(x for x in texto.splitlines() if not x.lstrip().startswith("--"))
    return [s.strip() for s in re.split(r";\s*(?:\n|$)", sin_comentarios) if s.strip()]


if __name__ == "__main__":
    pasos = [{"sentencia": "(antes) muestra del correo", "resultado": limpiar(sql(MUESTRA))}]
    for s in sentencias():
        r = limpiar(sql(s))
        pasos.append({"sentencia": s, "resultado": r})
        print("OK ", " ".join(s.split())[:110])
        if s.upper().startswith(("SHOW", "SELECT")):
            for fila in r["filas"]:
                print("     ", fila)
    comprobaciones = {
        "etiquetas": """SELECT column_name, tag_name, tag_value FROM workspace.information_schema.column_tags
            WHERE schema_name = 'ventas_gold' ORDER BY 1, 2""",
        "mascaras": """SELECT table_name, column_name, mask_name FROM workspace.information_schema.column_masks
            WHERE table_schema = 'ventas_gold'""",
        "permisos_finales": "SHOW GRANTS ON SCHEMA workspace.ventas_gold",
    }
    salida = {"aplicado_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"), "pasos": pasos}
    for nombre, consulta in comprobaciones.items():
        salida[nombre] = limpiar(sql(consulta))
        print("==", nombre, salida[nombre])
    (DOCS / "evidencias_gobierno.json").write_text(
        json.dumps(salida, indent=2, ensure_ascii=False), encoding="utf-8")
