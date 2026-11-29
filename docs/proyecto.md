# Ventas y pedidos: de datos caóticos a data marts fiables

Proyecto final DP-750 · Azure Databricks Data Engineer Associate

Autor: [Tu nombre] · Fecha: [fecha de entrega]

| Campo | Detalle |
|---|---|
| Proyecto | Pipeline de ventas y pedidos |
| Dominio | Empresa ficticia de venta de productos |
| Arquitectura | CSV y JSON, volumen, Medallion (Bronze, Silver, Gold) y consumo gobernado |
| Entorno | Databricks Free Edition serverless, Unity Catalog, Delta Lake y Lakeflow Jobs |
| Desarrollo | Python, Asset Bundle, Databricks CLI y Git |

> **Estado de verificación.** El pipeline se ha ejecutado en Databricks con cómputo serverless: dos cargas, una repetición y un caso de error. El gobierno (bloque B) se ha aplicado y verificado con **una sola identidad**; no se ha probado el acceso con usuarios distintos. No se ha probado en un clúster clásico.

## Índice

| Sección | Contenido |
|---|---|
| 1 | Objetivo |
| 2 | Caso de uso y fuentes de datos |
| 3 | Arquitectura |
| 4 | Modelo, estructura y diccionario de datos |
| 5 | Bloques DP-750 implementados |
| 6 | Implementación: código y configuraciones |
| 7 | Calidad, seguridad y automatización |
| 8 | Ejecuciones y resultados |
| 9 | Problemas encontrados y soluciones |
| 10 | Limitaciones |
| 11 | Conclusiones |
| Anexo A | Guía de capturas |
| Anexo B | Orden de ejecución de principio a fin |

## 1. Objetivo

Diseñar una solución de ingeniería de datos que reciba exportaciones de ventas en muy mal estado y produzca tablas fiables para consumo, de forma que:

- ninguna línea recibida se pierda sin dejar rastro;
- ningún dato incorrecto llegue a las tablas de consumo según las reglas definidas;
- se pueda cargar de forma incremental y repetir una carga sin duplicar datos;
- el proceso esté orquestado, verificado, gobernado y se pueda reproducir desde el repositorio.

## 2. Caso de uso y fuentes de datos

Una empresa ficticia de venta de productos recibe tres ficheros por lote, exportados por sistemas que no se ponen de acuerdo en el formato. Dirección necesita ventas por mes, por producto y por cliente.

Todos los datos son **sintéticos**. Los genera `src/generar_datos.py` con una semilla fija (750), por lo que son reproducibles. Los correos usan el dominio reservado `example.com`. No hay datos personales reales.

| Fichero | Representa | Clave de negocio |
|---|---|---|
| clientes.csv | Maestro de clientes | cliente_id |
| productos.csv | Catálogo de productos y precios en euros | producto_id |
| pedidos.json | Un pedido de un producto por línea | pedido_id |

### 2.1 Cómo se fabrican los datos

El generador trabaja en tres pasos, y eso permite demostrar que la limpieza es correcta:

1. Crea una **verdad limpia**: lo que Silver debería reconstruir.
2. La ensucia de formas **recuperables**.
3. Añade **basura irrecuperable**, duplicados y versiones antiguas que contradicen a las actuales.

Las pruebas comparan el resultado de la limpieza con la verdad, campo a campo.

### 2.2 Lotes

| Lote | Propósito | Contenido |
|---|---|---|
| lote_01 | Carga inicial | 60 clientes, 15 productos y 500 pedidos válidos, ocultos entre suciedad |
| lote_02 | Carga incremental | 5 clientes modificados y 5 nuevos; 60 pedidos nuevos, 20 modificados, 30 reenviados sin cambios y 5 versiones antiguas que llegan tarde |
| lote_03_error | Demostración de fallo | clientes.csv sin la columna email |

### 2.3 Catálogo de suciedad: recuperable

| Problema | Ejemplos |
|---|---|
| Codificación | Marca BOM, texto UTF-8 leído como Latin-1 (JosÃ© en vez de José), caracteres invisibles de ancho cero |
| Cabeceras | Mayúsculas, espacios, acentos, alias (E_Mail, ID_Producto, updated_at), cabecera repetida en mitad del fichero |
| Cambio de esquema | Separador distinto según fichero y lote (coma, punto y coma, barra vertical), otro orden de columnas, columna telefono_basura |
| JSON | Claves renombradas (id_pedido, ClienteId), claves no esperadas con objetos, booleanos, emojis o texto malicioso; orden aleatorio |
| Identificadores | c001, C-001, c_1, con espacios, tabuladores o caracteres invisibles |
| Fechas | Ocho representaciones: ISO con T y Z, con barras, día/mes/año, con guiones y segundos Unix |
| Importes | 12,50 · €12.50 · 12,50 € · 12.50 EUR · 1.234,56 EUR · 1,234.56 · como texto o como número |
| Cantidades | Como número, texto, " 3 ", 3.0, 3,00, +3 |
| Categorías, países y estados | Mayúsculas, acentos, sinónimos en inglés, erratas conocidas (entregdo) |
| Nombres y correos | Todo en mayúsculas o minúsculas, espacios múltiples, espacios alrededor de la arroba |
| Duplicados | Exactos, y reformateados: mismo contenido escrito de otra forma |
| Versiones | Versiones antiguas y contradictorias de un mismo cliente o pedido |

### 2.4 Catálogo de suciedad: irrecuperable

| Problema | Ejemplos |
|---|---|
| Líneas rotas | JSON truncado, dobles comas, comillas CSV sin cerrar, filas cortadas o con campos de más |
| Contenido ajeno | Página HTML "502 Bad Gateway", mensaje de error del exportador, caracteres nulos, CSV dentro del JSON, pies de página |
| JSON válido que no es un pedido | null, listas, cadenas sueltas, objeto vacío |
| Claves | Vacías, "N/A", con prefijo erróneo, demasiado largas, referencias a clientes o productos inexistentes |
| Valores | Cantidad 0, negativa, "dos", 2.5 o 999999; precio "gratis", negativo, en dólares o ambiguo |
| Fechas | 31/31/2026, 30 de febrero, "ayer", años 1999 y 2099, actualización anterior al pedido |

## 3. Arquitectura

![Diagrama de arquitectura](arquitectura.png)

El diagrama refleja lo que contiene el código. No se usan servicios adicionales de Azure.

### 3.1 Elección del cómputo

| Opción | Valoración |
|---|---|
| Serverless para trabajos (elegida) | Disponible en Free Edition, sin crear ni apagar clústeres y adecuada para ejecuciones cortas |
| Job cluster clásico | Alternativa en trial o Azure: un solo nodo, Runtime LTS reciente y acceso compatible con Unity Catalog; se apaga al terminar |
| Clúster all-purpose | Útil para desarrollar, pero conviene evitarlo en el Job: requiere autoterminación y vigilar su coste |
| SQL warehouse | Apto para consultar Gold; no ejecuta los notebooks Python |

El pipeline se ha ejecutado en serverless. El código no utiliza RDD ni `cache()`, pero no se ha probado en un clúster clásico.

## 4. Modelo y estructura de los datos

### 4.1 Organización en Unity Catalog

| Objeto | Tipo | Contenido |
|---|---|---|
| catálogo `workspace` | Parámetro `catalogo` | Contenedor; se puede usar otro |
| ventas_bronze.landing | Volumen administrado | Ficheros recibidos, una carpeta por lote |
| ventas_bronze.*_raw | Tablas administradas | Una fila por línea recibida |
| ventas_silver.* | Tablas administradas | Datos tipados, rechazos y métricas |
| ventas_gold.* | Tablas administradas | Tres data marts |

**Convenciones:** minúsculas y `snake_case`; esquemas con prefijo `ventas_` y sufijo de capa; las tablas sin transformar terminan en `_raw`; las columnas técnicas empiezan por `_`.

**Administrados frente a externos:** todo es administrado. No hay ningún otro sistema que necesite acceder a los ficheros ni conservarlos al borrar una tabla.

**Por qué Medallion:** con datos así de sucios, conservar el original permite corregir una regla y reprocesar sin pedir de nuevo los ficheros.

### 4.2 Bronze

Las tres tablas (`clientes_raw`, `productos_raw`, `pedidos_raw`) comparten estructura.

| Columna | Tipo | Descripción |
|---|---|---|
| linea | STRING | Línea tal como llegó |
| cabecera | STRING | Cabecera CSV del fichero; nula en JSON |
| _lote | STRING | Lote de origen |
| _fichero | STRING | Ruta del fichero |
| _ingestado_en | TIMESTAMP | Momento de la ingesta |

### 4.3 Silver

| Tabla | Columnas |
|---|---|
| clientes | cliente_id, nombre, email, pais, fecha_actualizacion |
| productos | producto_id, nombre, categoria, precio_lista DECIMAL(10,2), fecha_actualizacion |
| pedidos | pedido_id, cliente_id, producto_id, cantidad INT, precio_unitario DECIMAL(10,2), estado, fecha_pedido, fecha_actualizacion, importe DECIMAL(12,2), mes |
| rechazos | lote, entidad, linea, motivos (lista) |
| metricas_calidad | lote, entidad, leidos, rechazados, duplicados, validos_unicos, filas_con_avisos, procesado_en |

`pedidos` es la tabla de hechos; `clientes` y `productos` son las dimensiones. Un pedido tiene un solo producto.

### 4.4 Gold: tres data marts

| Data mart | Grano | Medidas |
|---|---|---|
| ventas_mensuales | Un mes | pedidos, unidades, importe_total |
| ventas_producto | Un producto vendido | unidades, importe_total, con nombre y categoría |
| ventas_cliente | Un cliente con ventas | pedidos, importe_total, con nombre, correo y país |

Los pedidos cancelados no cuentan como venta.

### 4.5 Diccionario de datos de Silver

| Tabla y columna | Tipo | Descripción y regla |
|---|---|---|
| clientes.cliente_id | STRING | Clave de negocio, formato C000 |
| clientes.nombre | STRING | Nombre reparado; puede ser nulo |
| clientes.email | STRING | En minúsculas; nulo si no es válido |
| clientes.pais | STRING | ES, MX, CO, AR, PE o CL; nulo si se desconoce |
| clientes.fecha_actualizacion | TIMESTAMP | Versión del registro |
| productos.producto_id | STRING | Clave de negocio, formato P00 |
| productos.nombre | STRING | Obligatorio |
| productos.categoria | STRING | Informatica, Hogar u Oficina; nulo si se desconoce |
| productos.precio_lista | DECIMAL(10,2) | Euros, mayor que 0 y hasta 10000 |
| productos.fecha_actualizacion | TIMESTAMP | Versión del registro |
| pedidos.pedido_id | STRING | Clave de negocio, formato O00000 |
| pedidos.cliente_id | STRING | Referencia a clientes |
| pedidos.producto_id | STRING | Referencia a productos |
| pedidos.cantidad | INT | De 1 a 100 |
| pedidos.precio_unitario | DECIMAL(10,2) | Precio del pedido en euros |
| pedidos.estado | STRING | pendiente, enviado, entregado o cancelado |
| pedidos.fecha_pedido | TIMESTAMP | Entre 2025 y 2026 |
| pedidos.fecha_actualizacion | TIMESTAMP | No anterior a fecha_pedido |
| pedidos.importe | DECIMAL(12,2) | Derivada: cantidad por precio_unitario |
| pedidos.mes | STRING | Derivada de fecha_pedido, formato año-mes |
| rechazos.lote | STRING | Lote de origen |
| rechazos.entidad | STRING | clientes, productos o pedidos |
| rechazos.linea | STRING | Línea original rechazada |
| rechazos.motivos | ARRAY | Todos los motivos detectados en la evaluación |
| metricas_calidad.leidos | LONG | Líneas evaluadas, sin cabeceras |
| metricas_calidad.rechazados | LONG | Líneas rechazadas |
| metricas_calidad.duplicados | LONG | Copias y versiones superadas dentro del lote |
| metricas_calidad.validos_unicos | LONG | Claves válidas distintas del lote |
| metricas_calidad.filas_con_avisos | LONG | Filas válidas con avisos, antes de deduplicar |
| metricas_calidad.procesado_en | TIMESTAMP | Momento del cálculo |

`metricas_calidad` incluye además las columnas `lote` y `entidad`.

### 4.6 Diccionario de datos de Gold

| Tabla y columna | Descripción |
|---|---|
| ventas_mensuales.mes | Mes del pedido |
| ventas_mensuales.pedidos | Pedidos no cancelados |
| ventas_mensuales.unidades | Suma de cantidades |
| ventas_mensuales.importe_total | Suma de importes |
| ventas_producto.producto_id, nombre, categoria | Identificación del producto |
| ventas_producto.unidades, importe_total | Unidades e importe vendidos |
| ventas_cliente.cliente_id, nombre, pais | Identificación del cliente |
| ventas_cliente.email | Correo sintético, enmascarado según el grupo |
| ventas_cliente.pedidos, importe_total | Número de pedidos e importe |

## 5. Bloques DP-750 implementados

| Bloque | Qué se implementa | Dónde |
|---|---|---|
| A | Cómputo justificado, esquemas, volumen, tablas y convenciones | Secciones 3 y 4 |
| B | Comentarios, etiquetas, GRANT, REVOKE y máscara de columna | sql/03_seguridad.sql |
| C | Ingesta, tipos, nulos, duplicados y transformaciones | notebooks 01 a 03 |
| D | Medallion, MERGE, deduplicación y SCD tipo 1 | notebooks 02 y 03 |
| E | Reglas de calidad, rechazos, métricas y pruebas | src/limpieza.py y notebook 04 |
| F | Job con 5 tareas, dependencias, reintento y caso de error | databricks.yml |
| H (sin repositorio Git publicado) | Parámetros, pruebas, código reutilizable y Asset Bundle desplegado | src, tests y databricks.yml |

El bloque G (optimización) no se implementa: no se han hecho mediciones.

## 6. Implementación: código y configuraciones principales

### 6.1 Preparación (00_setup)

Crea los esquemas y el volumen si no existen y copia al volumen los ficheros del lote indicado.

### 6.2 Ingesta (01_ingesta)

Antes de escribir nada comprueba que estén los tres ficheros y que cada CSV tenga las columnas obligatorias, después de normalizar sus cabeceras. Las columnas de más generan un aviso. Cada fichero se lee como texto:

```
df = spark.read.text(f"{ruta}/{fichero}")
```

Leer directamente como CSV o JSON obligaría a decidir al principio qué hacer con las líneas rotas. Guardar texto permite auditar cada una.

### 6.3 Limpieza (02_limpieza)

Cada línea pasa por `limpiar(entidad, linea, cabecera)`, que devuelve valores, motivos de rechazo y avisos. Se ejecuta como UDF y el módulo se envía con ella:

```
cloudpickle.register_pickle_by_value(limpieza)
```

**Decisión:** las funciones nativas de Spark suelen rendir mejor que una UDF de Python. Se eligió la UDF para tener una sola implementación de las reglas, comprobable en local.

El orden es clientes, productos y pedidos, para poder comprobar la integridad referencial.

### 6.4 Deduplicación

Se conserva una fila por clave de negocio: la de `fecha_actualizacion` más reciente. Si empatan, decide una huella SHA-256 de los valores, así el resultado no depende del orden de lectura.

```
Window.partitionBy(clave).orderBy(F.col("fecha_actualizacion").desc(), F.col("huella").desc())
```

La métrica `duplicados` agrupa copias exactas, copias reformateadas y versiones superadas dentro del mismo lote.

### 6.5 Carga incremental con MERGE (SCD tipo 1)

```
.merge(df.alias("s"), f"t.{clave} = s.{clave}")
.whenMatchedUpdateAll(condition="s.fecha_actualizacion > t.fecha_actualizacion")
.whenNotMatchedInsertAll()
```

| Llega | Resultado |
|---|---|
| Clave nueva | Se inserta |
| Clave existente con fecha más reciente | Se actualiza |
| Mismo registro reenviado | No cambia |
| Versión antigua que llega tarde | No cambia |

En Bronze, rechazos y métricas, repetir un lote borra sus filas y las vuelve a escribir.

### 6.6 Data marts (03_transformacion)

Se recalculan completos con `INSERT OVERWRITE`, lo que conserva la tabla y sus permisos. Aplican filtrado, joins y agregaciones.

## 7. Calidad, seguridad y automatización

### 7.1 Principio de limpieza

Se corrige lo que tiene una sola interpretación razonable. Lo ambiguo no se adivina.

| Decisión | Motivo |
|---|---|
| 1,234 se rechaza | Puede ser mil doscientos treinta y cuatro, o uno con tres decimales |
| Precios en dólares se rechazan | No hay un tipo de cambio fiable |
| "dos" no se convierte en 2 | No se interpreta lenguaje libre |
| 04/03/2026 es 4 de marzo | Convención documentada de las fuentes sintéticas: día antes que mes |
| Los segundos Unix y la Z se tratan como UTC | Las fechas sin zona se suponen en la misma referencia |
| Un correo inválido queda nulo | No justifica rechazar al cliente y todos sus pedidos |

### 7.2 Reglas que rechazan una fila

| Motivo | Regla |
|---|---|
| linea_vacia, json_corrupto, json_no_es_objeto, csv_corrupto, num_columnas | La línea no se puede interpretar |
| cliente_id_invalido, producto_id_invalido, pedido_id_invalido | La clave no tiene un formato reconocible |
| cliente_desconocido, producto_desconocido | El pedido referencia una clave que no está en Silver |
| cantidad_invalida | Debe ser un entero entre 1 y 100 |
| precio_invalido, moneda_no_soportada | Importe en euros mayor que 0 y no superior a 10000 |
| estado_invalido | pendiente, enviado, entregado o cancelado, y sus sinónimos |
| fecha_invalida | La fecha no existe o su formato no se admite |
| fecha_fuera_de_rango | El pedido debe ser de 2025 o 2026 |
| fechas_incoherentes | La actualización no puede ser anterior al pedido |
| nombre_ausente | Obligatorio en productos |

Una fila puede tener varios motivos.

### 7.3 Avisos que no rechazan

`email_invalido`, `pais_desconocido`, `categoria_desconocida`, `nombre_ausente` (en clientes) y `columnas_extra`. Los campos afectados quedan nulos, salvo las columnas extra, que se ignoran.

### 7.4 Verificación automática (04_validacion)

El notebook comprueba unicidad de las tres claves, campos y valores de los pedidos, ausencia de pedidos huérfanos, que leídos = rechazados + duplicados + válidos, que los rechazos cuadren con sus métricas y que los totales de los tres data marts coincidan con Silver. Además compara las métricas de Spark con `data/esperado.json`. Si algo falla, el Job falla.

### 7.5 Seguridad y gobierno

Medidas aplicadas en Databricks con `docs/aplicar_gobierno.py`. Los grupos de cuenta `analistas` y `administradores_ventas` se crearon sin miembros. Los resultados están en la sección 8.5.

| Medida | Finalidad |
|---|---|
| Comentarios y etiquetas | Describir la tabla y marcar el correo como sensible |
| GRANT solo sobre Gold | Los analistas no leen Bronze ni Silver, salvo que tengan otros permisos |
| REVOKE | Demostrar que el acceso se puede retirar |
| Máscara sobre el correo | Solo el grupo administradores_ventas lo ve completo |
| Linaje | Revisarlo en Catalog Explorer |

La máscara se aplica a `ventas_gold.ventas_cliente`. Silver y Bronze conservan el correo y se protegen no concediendo acceso. Requiere ser propietario de los objetos y que existan los grupos. Para demostrar el efecto en dos identidades hacen falta dos usuarios.

No hay contraseñas, tokens ni cadenas de conexión en el repositorio.

### 7.6 Automatización

| Orden | Tarea | Notebook |
|---|---|---|
| 1 | preparar | 00_setup |
| 2 | ingestar | 01_ingesta |
| 3 | limpiar (1 reintento) | 02_limpieza |
| 4 | publicar | 03_transformacion |
| 5 | verificar | 04_validacion |

Parámetros: `catalogo` y `lote`. Solo se permite una ejecución simultánea. El estado y los logs se consultan en la pestaña Runs.

**Caso de error comprobado:** con `lote=lote_03_error`, `ingestar` falló con `ValueError: Esquema incorrecto en clientes.csv (lote_03_error). Faltan: ['email']` y las tres tareas siguientes quedaron en UPSTREAM_FAILED. En `pedidos_raw` no hay filas de ese lote. Los ficheros sí quedan en el volumen.

### 7.7 Pruebas y reproducibilidad

```
python src/generar_datos.py
python src/simulacion.py
python -m unittest discover -s tests -v
```

| Prueba | Qué demuestra en local |
|---|---|
| Normalizadores | Identificadores, fechas, importes, cantidades, nulos y líneas rotas |
| Dos cargas | El resultado coincide exactamente con la verdad |
| Reprocesado | Repetir lotes, incluso uno antiguo, no cambia el estado |
| 25 semillas | El resultado no depende de una única combinación de suciedad |
| Lote erróneo | Falta exactamente la columna email |

La simulación replica en Python la deduplicación y el MERGE: no prueba Spark. Spark y Delta se comprobaron con las ejecuciones de la sección 8.

Para desplegar: clonar el repositorio como Git folder y crear el Job (`jobs/configuracion.md`), o usar el Asset Bundle con la CLI. Los grupos de seguridad se crean a mano.

## 8. Ejecuciones y resultados

### 8.1 Ejecuciones del Job en Databricks

Resultados obtenidos con la CLI oficial (`docs/recoger_evidencias.py`) y guardados en `docs/evidencias.json`. Las imágenes de Databricks de esta sección **se generan a partir de esas respuestas; no son capturas de la consola**.

![Ejecuciones del Job](capturas/evidencia_ejecuciones.png)

La cuarta ejecución falla a propósito. Las duraciones son orientativas, no una medición de rendimiento.

### 8.2 Métricas de calidad

![Métricas de calidad](capturas/evidencia_metricas.png)

En leídos, rechazados, duplicados y válidos, las cifras coinciden con `data/esperado.json`, calculado antes en local. La tarea `verificar` hace esta comparación y terminó correctamente en las tres ejecuciones buenas.

![Motivos de rechazo](capturas/evidencia_rechazos.png)

### 8.3 Carga incremental e idempotencia

![Totales e historial de Delta](capturas/evidencia_incremental.png)

| Versión de pedidos | Ejecución | Insertadas | Actualizadas |
|---|---|---|---|
| 1 | lote_01 | 500 | 0 |
| 2 | lote_02 | 60 | 20 |
| 3 | lote_02 repetido | 0 | 0 |

La versión 0 es la creación de la tabla vacía. Quedan 560 pedidos.

### 8.4 Data marts y objetos de Unity Catalog

![Data marts](capturas/evidencia_gold.png)

![Objetos creados](capturas/evidencia_objetos.png)

### 8.5 Gobierno aplicado

![Evidencias de gobierno](capturas/evidencia_gobierno.png)

| Comprobación | Resultado |
|---|---|
| GRANT a analistas | USE SCHEMA y SELECT sobre ventas_gold |
| REVOKE de SELECT | Queda solo USE SCHEMA |
| GRANT de nuevo | Vuelve SELECT |
| Máscara | Antes se veía el correo sintético; después, el propietario ve ***@example.com por no estar en administradores_ventas |
| Etiquetas | capa y datos en la tabla; sensibilidad=pii en email |
| Job repetido después (lote_02) | Correcto; conserva máscara, etiquetas y permisos, con 560 pedidos |
| Linaje (system.access.table_lineage) | ventas_cliente procede de las tablas clientes y pedidos de Silver |

Esta quinta ejecución es posterior a las cuatro de la sección 8.1, cuyas evidencias e historial se recogieron antes.

**Alcance de la prueba:** demuestra la configuración y el efecto de la máscara sobre la identidad que consulta. No demuestra que un analista pueda leer Gold y no Silver, ni que un administrador vea el correo completo: los grupos no tienen miembros. El catálogo ya concedía USE CATALOG a los usuarios del workspace antes de este proyecto.

### 8.6 Visualización adicional: grafo de ventas

![Grafo de ventas y pedidos](grafo.png)

Representa los 560 pedidos de Silver con 649 nodos (560 pedidos, 64 clientes con pedidos, 15 productos, 3 categorías y 7 valores de país, incluido el desconocido) y 1199 relaciones: HIZO, CONTIENE, EN_CATEGORIA y VIVE_EN. No incluye nombres ni correos.

La imagen se genera con `grafo/dibujar.py` a partir de datos exportados de Databricks; **no es una captura de Neo4j**. `grafo/cargar_neo4j.cypher` permite cargar los mismos datos en Neo4j, aunque no se ha probado. Es un complemento visual y no un bloque DP-750.

### 8.7 Pruebas locales y datos de origen

![Salida de las pruebas locales](capturas/local_pruebas.png)

![Muestra de datos en bruto](capturas/local_datos_sucios.png)

### 8.8 Capturas de la consola

{{CAPTURAS_DATABRICKS}}

## 9. Problemas encontrados y soluciones

| Problema | Solución |
|---|---|
| No hay PySpark en el equipo de desarrollo | Reglas en Python puro, probadas en local; Spark y Delta verificados después en Databricks |
| Interpretar CSV y JSON al leer complica auditar líneas rotas | Bronze guarda cada línea como texto |
| Cabeceras distintas entre lotes | Normalización con alias, y cabecera guardada junto a cada línea |
| La consola de Databricks avisa de que no admite control automatizado del navegador | No se automatiza: se despliega, ejecuta y consulta con la CLI oficial, autorizada por el propietario de la cuenta |

## 10. Limitaciones

- No se admiten campos CSV con saltos de línea: cada línea es un registro.
- Se supone UTF-8. La reparación de texto cubre el caso de UTF-8 leído como Latin-1, no cualquier codificación.
- SCD tipo 1 no guarda historia. Una versión más reciente con un campo nulo sustituye el valor anterior.
- Un pedido rechazado por un cliente que llegue más tarde no se recupera solo: hay que reprocesar su lote.
- Si se cambia una regla y se reprocesa, el MERGE no corrige filas ya cargadas con la misma fecha, ni borra las que ahora se rechazarían. Haría falta reconstruir Silver.
- Cada tabla se actualiza por separado: si una tarea falla a mitad, hay que repetir el lote.
- Los datos son sintéticos y pequeños; no permiten sacar conclusiones de rendimiento.

## 11. Conclusiones

El diseño separa tres responsabilidades: conservar (Bronze), decidir (Silver) y servir (Gold). En local, la limpieza reconstruye exactamente los datos originales a partir de las fuentes sucias, y repetir cargas no altera el resultado simulado. La parte principal de la lección es que limpiar no consiste en forzar todos los valores: también hay que saber rechazar lo ambiguo y dejar constancia del motivo.

En Databricks, con cómputo serverless, las métricas coincidieron con las previstas, repetir una carga no insertó ni actualizó pedidos y la entrada incorrecta detuvo el Job en la ingesta. El gobierno quedó aplicado y la máscara se mantuvo al volver a ejecutar el Job. Como mejora, falta demostrar el acceso con identidades distintas.

## Anexo A. Guía de ejecución y capturas

Guardar cada imagen en `docs/capturas/` con el nombre indicado y ejecutar `python docs/construir.py`. Cada imagen se añade sola a la sección 8.8. Antes de capturar, apartar el cursor y ocultar el correo y otros datos de la cuenta.

| Archivo | Qué capturar |
|---|---|
| databricks_01_ingesta.png | Salida de 01_ingesta con el lote 1 |
| databricks_02_calidad_lote1.png | Métricas de 02_limpieza con el lote 1 |
| databricks_03_rechazos.png | Recuento por motivo de rechazo |
| databricks_04_gold.png | Los data marts |
| databricks_05_verificacion_lote1.png | Todas las comprobaciones en OK |
| databricks_06_verificacion_lote2.png | Métricas del lote 2 y 560 pedidos |
| databricks_07_historial.png | DESCRIBE HISTORY de pedidos |
| databricks_08_job_ok.png | Grafo del Job completado |
| databricks_09_job_error.png | Fallo con lote_03_error |
| databricks_10_runs.png | Historial de ejecuciones |
| databricks_11_catalogo.png | Esquemas y tablas en Catalog Explorer |
| databricks_12_permisos.png | SHOW GRANTS antes y después de REVOKE |
| databricks_13_mascara.png | Correo enmascarado |
| databricks_14_linaje.png | Linaje de ventas_cliente |

Las cargas ya están ejecutadas. Las salidas de los notebooks se consultan dentro de cada tarea de cada ejecución del Job.

## Anexo B. Orden de ejecución de principio a fin

| Paso | Dónde | Acción | Resultado |
|---|---|---|---|
| 1 | Local | python src/generar_datos.py | Tres lotes en data/sample |
| 2 | Local | python -m unittest discover -s tests -v | 10 pruebas correctas |
| 3 | CLI | databricks bundle validate y deploy | Job creado |
| 4 | CLI | Ejecutar el Job con lote_01 | 500 pedidos |
| 5 | CLI | Ejecutar con lote_02 | 560 pedidos |
| 6 | CLI | Repetir lote_02 | Sin inserciones ni actualizaciones en pedidos |
| 7 | CLI | Ejecutar con lote_03_error | Falla ingestar |
| 8 | Local y Databricks | python docs/recoger_evidencias.py | evidencias.json |
| 9 | Databricks | Crear grupos y aplicar el gobierno | Permisos, etiquetas y máscara |
| 10 | Local | python docs/construir.py | PDF y presentación |
| 11 | Databricks | Apagar el SQL warehouse | Sin cómputo de consultas activo |

Las cifras corresponden a tablas nuevas y a este orden de ejecución.
