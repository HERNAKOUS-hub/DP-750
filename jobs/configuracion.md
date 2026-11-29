# Lakeflow Job `dp750_pipeline_ventas`

`preparar → ingestar → limpiar → publicar → verificar`

Parámetros del Job: `catalogo` (por defecto `workspace`) y `lote` (por defecto `lote_01`).

## Opción 1: desde la interfaz
1. **Jobs & Pipelines → Create → Job**.
2. Crear las 5 tareas de tipo *Notebook* con los notebooks `00` a `04`, cada una dependiente de la anterior.
3. Añadir los dos parámetros a nivel de Job.
4. En `limpiar`, configurar 1 reintento.
5. Opcional: programación diaria (dejarla en pausa) y notificación por correo en caso de fallo.

## Opción 2: Asset Bundle (requiere Databricks CLI autenticada)
    databricks bundle validate
    databricks bundle deploy
    databricks bundle run pipeline_ventas --params lote=lote_01

En modo `development`, el nombre del Job desplegado lleva un prefijo con el usuario.

## Cómputo
- **Serverless (por defecto):** no hay que crear ni apagar clústeres. Es la opción de la Free Edition.
- **Clúster clásico (trial o Azure):** en cada tarea, elegir un *job cluster* de un solo nodo, con un
  Runtime LTS reciente y modo de acceso compatible con Unity Catalog. El job cluster se apaga al
  terminar. Un clúster *all-purpose* sirve para desarrollar; configurarle autoterminación.

El código no usa RDD ni `cache()`, para que sea compatible con ambos.
Hay que ejecutarlo en cada tipo de cómputo antes de afirmar que funciona en él.

## Demostración
Ejecutar en este orden sobre tablas nuevas.

| Ejecución | `lote` | Resultado esperado |
|---|---|---|
| 1 | `lote_01` | Éxito. Silver: 60 clientes, 15 productos, 500 pedidos. Pedidos: 643 leídos, 59 rechazados, 84 duplicados |
| 2 | `lote_02` | Éxito. Silver: 65 clientes, 560 pedidos. Pedidos: 174 leídos, 59 rechazados, 5 duplicados |
| 3 | `lote_02` otra vez | Éxito y Silver sigue con 560 (idempotencia) |
| 4 | `lote_03_error` | Falla `ingestar` por falta de la columna `email`; las siguientes tareas no se ejecutan |

Las cifras completas están en `data/esperado.json`, y `verificar` las compara automáticamente.
En el lote 2 hay 110 pedidos únicos: 60 nuevos, 20 modificados y 30 reenviados sin cambios.

Para observar la ejecución: pestaña **Runs** del Job (estado, duración y logs de cada tarea).
