// Ejecutar en una base de datos Neo4j VACÍA, sentencia a sentencia.
// Antes, copiar grafo.csv a la carpeta "import" de la base de datos.

CREATE CONSTRAINT cliente_id IF NOT EXISTS FOR (n:Cliente) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT pedido_id IF NOT EXISTS FOR (n:Pedido) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT producto_id IF NOT EXISTS FOR (n:Producto) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT categoria_id IF NOT EXISTS FOR (n:Categoria) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT pais_id IF NOT EXISTS FOR (n:Pais) REQUIRE n.id IS UNIQUE;

LOAD CSV WITH HEADERS FROM 'file:///grafo.csv' AS f
MERGE (c:Cliente {id: f.cliente_id})
MERGE (o:Pedido {id: f.pedido_id})
  SET o.estado = f.estado, o.importe = toFloat(f.importe)
MERGE (p:Producto {id: f.producto_id})
MERGE (cat:Categoria {id: f.categoria})
MERGE (pa:Pais {id: f.pais})
MERGE (c)-[:HIZO]->(o)
MERGE (o)-[:CONTIENE]->(p)
MERGE (p)-[:EN_CATEGORIA]->(cat)
MERGE (c)-[:VIVE_EN]->(pa);

// Recuento de nodos por tipo
MATCH (n) RETURN labels(n)[0] AS tipo, count(*) AS nodos ORDER BY tipo;

// Grafo completo (subir los límites de visualización si aparece recortado)
MATCH camino = ()-[]->() RETURN camino;
