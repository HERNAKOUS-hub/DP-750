<h1 align="center">Ventas y pedidos: de datos caóticos a data marts fiables</h1>

<p align="center">
  <strong>Pipeline de ingeniería de datos en Databricks con arquitectura Medallion, carga incremental, calidad y gobierno</strong><br/>
  Desde exportaciones CSV y JSON deliberadamente muy sucias hasta tres data marts verificados.
</p>

<p align="center"><em>Autor: [Tu nombre] · Proyecto final DP-750</em></p>

---

## Descripción general

Una empresa ficticia recibe clientes, productos y pedidos de sistemas que no coinciden en nada: codificación rota, JSON cortado, páginas de error dentro de los datos, cabeceras que cambian entre cargas, importes en formatos mezclados, duplicados y versiones que se contradicen. El pipeline **conserva cada línea recibida**, **corrige solo lo que tiene una interpretación clara**, **rechaza el resto indicando el motivo** y publica ventas por mes, producto y cliente.

Todos los datos son sintéticos y reproducibles. Los correos usan `example.com`.

### Stack tecnológico

| Fase | Tecnología | Propósito |
|---|---|---|
| Generación de datos | Python (semilla fija) | Crear una verdad limpia y ensuciarla de forma controlada |
| Almacenamiento | Unity Catalog, volumen y tablas Delta administradas | Organización y gobierno |
| Procesamiento | PySpark y UDF sobre reglas en Python puro | Limpieza, reglas, deduplicación y `MERGE` |
| Orquestación | Lakeflow Jobs sobre serverless | 5 tareas dependientes, con parámetros y un reintento |
| Despliegue | Databricks Asset Bundle y CLI | Reproducir el Job desde el repositorio |
| Gobierno | `GRANT`/`REVOKE`, etiquetas, máscara de columna y linaje | Acceso a Gold y protección del correo |
| Pruebas | `unittest` en local y notebook de verificación | Comprobar reglas y resultados |

---

## Arquitectura de extremo a extremo

```mermaid
flowchart TB
    subgraph F0["Fase 0: datos sintéticos"]
        GEN["src/generar_datos.py<br/>lote_01 · lote_02 · lote_03_error"]
    end
    subgraph F1["Lakeflow Job en Databricks serverless"]
        T0["00 preparar<br/>esquemas, volumen y copia del lote"]
        T1["01 ingestar<br/>valida cabeceras<br/>Bronze: 817 líneas de pedidos"]
        T2["02 limpiar<br/>reglas, integridad, deduplicación y MERGE"]
        SIL[("Silver<br/>65 clientes · 15 productos · 560 pedidos")]
        REJ[("rechazos: 146<br/>metricas_calidad")]
        T3["03 publicar"]
        GOLD[("Gold<br/>ventas_mensuales<br/>ventas_producto<br/>ventas_cliente")]
        T4["04 verificar"]
        T0 --> T1 --> T2
        T2 --> SIL --> T3 --> GOLD --> T4
        T2 --> REJ --> T4
    end
    GEN --> T0
    GOLD --> GOV["Gobierno<br/>GRANT a analistas · máscara del correo"]
```

![Arquitectura](docs/arquitectura.png)

---

## Cifras clave

Obtenidas en Databricks tras cargar `lote_01` y `lote_02`. Incluyen clientes, productos y pedidos salvo que se indique.

| Métrica | Valor | Detalle |
|---|---:|---|
| Líneas evaluadas | **954** | Sin contar cabeceras |
| Rechazadas | **146** | Guardadas con la línea original y sus motivos |
| Duplicadas o superadas dentro de un lote | **113** | Copias exactas, reformateadas y versiones antiguas |
| Válidas únicas por lote | **695** | 954 = 146 + 113 + 695 |
| Pedidos en Silver | **560** | 500 iniciales + 60 nuevos |
| Pedidos actualizados por el lote 2 | **20** | Mediante `MERGE` |
| Cambios en pedidos al repetir el lote 2 | **0** | 0 insertados y 0 actualizados |
| Importe en Gold, sin cancelados | **751.566,41 €** | Datos sintéticos |

---

## Orden de ejecución, paso a paso

### Fase 0: datos en bruto

| Lote | Propósito | Problemas |
|---|---|---|
| [lote_01](data/sample/lote_01) | Carga inicial | BOM, mojibake, caracteres invisibles, alias de columnas, JSON truncado, HTML, ocho formatos de fecha, duplicados |
| [lote_02](data/sample/lote_02) | Carga incremental | Otro separador y orden, columna de más, cambios, reenvíos y versiones antiguas que llegan tarde |
| [lote_03_error](data/sample/lote_03_error) | Fallo provocado | Falta la columna `email` |

![Muestra de datos en bruto](docs/capturas/local_datos_sucios.png)

### Fase 1: preparar ([00_setup](notebooks/00_setup.py))
Crea `ventas_bronze`, `ventas_silver`, `ventas_gold` y el volumen `ventas_bronze.landing`, y copia el lote.

### Fase 2: Bronze ([01_ingesta](notebooks/01_ingesta.py))
Valida las columnas obligatorias antes de escribir y guarda **una fila de texto por línea recibida**, con lote, fichero y momento de ingesta.

### Fase 3: Silver ([02_limpieza](notebooks/02_limpieza.py))
1. Aplica [las reglas](src/limpieza.py): corrige formatos y rechaza lo ambiguo.
2. Comprueba que cada pedido referencie un cliente y un producto existentes.
3. Deduplica por clave de negocio, conservando la versión más reciente.
4. Aplica `MERGE` (SCD tipo 1): un dato antiguo nunca pisa uno nuevo.
5. Guarda rechazos y métricas.

![Motivos de rechazo](docs/capturas/evidencia_rechazos.png)

### Fase 4: Gold ([03_transformacion](notebooks/03_transformacion.py))
Tres data marts: [ventas por mes, producto y cliente](docs/capturas/evidencia_gold.png).

### Fase 5: verificación ([04_validacion](notebooks/04_validacion.py))
Comprueba unicidad, integridad, balance de filas y totales, y compara las métricas con [las esperadas](data/esperado.json). Si algo falla, el Job falla.

### Resultado de las ejecuciones

![Ejecuciones del Job](docs/capturas/evidencia_ejecuciones.png)

![Totales e historial de Delta](docs/capturas/evidencia_incremental.png)

### Fase 6: gobierno ([03_seguridad.sql](sql/03_seguridad.sql))
Comentarios, etiquetas, `GRANT`, `REVOKE` y máscara del correo.

![Permisos y máscara](docs/capturas/evidencia_gobierno.png)

> Las imágenes tituladas «imagen generada» se construyen a partir de respuestas reales de Databricks obtenidas por CLI. **No son capturas de la consola.**

---

## Visualización como grafo (adicional)

Los 560 pedidos de Silver representados como grafo: clientes, pedidos, productos, categorías y países.

![Grafo de ventas y pedidos](docs/grafo.png)

**649 nodos y 1.199 relaciones.** Aparecen 64 de los 65 clientes porque solo se incluyen los que tienen pedidos; `N/D` es un país desconocido. La imagen se genera con Python (NetworkX, NumPy y Pillow) a partir de datos exportados de Databricks: **no es una captura de Neo4j**. No es un bloque DP-750.

```bash
python grafo/exportar.py <perfil> <id_warehouse>   # actualiza grafo/grafo.csv
python grafo/dibujar.py                            # genera docs/grafo.png
```

Para explorarlo en Neo4j (no probado): copiar [grafo.csv](grafo/grafo.csv) a la carpeta `import` de una base vacía y ejecutar [cargar_neo4j.cypher](grafo/cargar_neo4j.cypher).

---

## Objetos en Unity Catalog

Catálogo `workspace` (parámetro `catalogo`). Todos los objetos son **administrados**.

| Capa | Esquema | Volumen | Tablas |
|---|---|---|---|
| Bronze | `ventas_bronze` | `landing` | `clientes_raw`, `productos_raw`, `pedidos_raw` |
| Silver | `ventas_silver` | | `clientes`, `productos`, `pedidos`, `rechazos`, `metricas_calidad` |
| Gold | `ventas_gold` | | `ventas_mensuales`, `ventas_producto`, `ventas_cliente` |

## Bloques DP-750

| Bloque | Implementado |
|---|---|
| A. Entorno y Unity Catalog | Cómputo justificado, objetos y convenciones |
| B. Seguridad y gobierno | Permisos, etiquetas, máscara y linaje; probado con una sola identidad |
| C. Ingesta y transformación | CSV y JSON, tipos, nulos, duplicados, joins y agregaciones |
| D. Delta e incremental | Medallion, `MERGE`, SCD tipo 1 |
| E. Calidad | Reglas, rechazos, métricas y pruebas |
| F. Orquestación | Job, dependencias, reintento, caso de error e historial |
| H. Reproducibilidad | Git, parámetros, pruebas y Asset Bundle |

El bloque G (optimización) no está implementado.

---

## Estructura del repositorio

```text
├── data/
│   ├── sample/                # Tres lotes de datos en bruto (se conservan byte a byte)
│   └── esperado.json          # Métricas esperadas, calculadas en local
├── docs/
│   ├── proyecto.md / .pdf     # Documentación completa
│   ├── arquitectura.png
│   ├── capturas/              # Imágenes de evidencias
│   ├── evidencias*.json       # Respuestas reales de Databricks
│   ├── recoger_evidencias.py  # Consulta resultados por CLI
│   ├── aplicar_gobierno.py    # Ejecuta el SQL de gobierno (modifica permisos)
│   ├── construir.py           # Genera diagrama, imágenes y PDF
│   └── diapositivas.py        # Genera la presentación
├── grafo/                     # Visualización adicional: datos, dibujo y carga en Neo4j
├── jobs/configuracion.md      # Job: interfaz y bundle
├── notebooks/                 # 00 preparar → 04 verificar
├── presentation/              # Presentación en PDF
├── sql/03_seguridad.sql
├── src/                       # Reglas, generador y simulación local
├── tests/test_calidad.py
├── databricks.yml             # Asset Bundle
└── requirements.txt
```

---

## Reproducirlo

### 1. En local, sin Spark
```bash
python src/generar_datos.py
python -m unittest discover -s tests -v
python src/simulacion.py
```
Estas pruebas cubren las reglas y simulan la deduplicación y el `MERGE`; no prueban Spark.

### 2. En Databricks con la CLI
Requiere la Databricks CLI autenticada con tu propia cuenta (perfil, en el ejemplo, `dp750`).
```bash
databricks bundle validate -p dp750
databricks bundle deploy -p dp750
databricks bundle run pipeline_ventas -p dp750 --params lote=lote_01
databricks bundle run pipeline_ventas -p dp750 --params lote=lote_02
databricks bundle run pipeline_ventas -p dp750 --params lote=lote_03_error   # debe fallar
```
Ejecutar los lotes en ese orden sobre tablas nuevas. Se probó con la CLI 1.28.0 y la variable de entorno `DATABRICKS_BUNDLE_ENGINE=direct`.

Sin CLI: clonar como **Git folder** y crear el Job según [jobs/configuracion.md](jobs/configuracion.md).

### 3. Gobierno
Crear a mano los grupos de cuenta `analistas` y `administradores_ventas` y ejecutar [sql/03_seguridad.sql](sql/03_seguridad.sql). Modifica permisos.

### 4. Evidencias y documentos
```bash
python docs/recoger_evidencias.py <perfil> <id_warehouse>
python docs/construir.py
```
En Windows, usar `PYTHONUTF8=1` para las consultas. Arrancan el SQL warehouse: apagarlo al terminar. `construir.py` requiere Pillow, reportlab y las fuentes de Windows.

---

## Limitaciones

- No se ha probado en un clúster clásico.
- El acceso no se ha probado con identidades distintas: los grupos no tienen miembros.
- SCD tipo 1: no se guarda historia.
- Si cambian las reglas, hay que reconstruir Silver: el `MERGE` no corrige filas con la misma fecha.
- Gold se recalcula completo en cada ejecución.
- No se admiten campos CSV con saltos de línea. Se supone UTF-8.

## Documentación y presentación

- [Documentación técnica en PDF](docs/proyecto.pdf) ([fuente](docs/proyecto.md))
- [Presentación del proyecto](presentation/dp750-presentacion.pdf)
