-- Gobierno (bloque B). Ejecutar sentencia a sentencia, DESPUÉS del pipeline.
-- Requisitos: ser propietario de los objetos y que exista el grupo `analistas`
-- (grupo de la cuenta). Cambiar `workspace` si se usa otro catálogo.

-- 1. Metadatos
COMMENT ON TABLE workspace.ventas_gold.ventas_cliente IS 'Ventas por cliente, sin pedidos cancelados. Datos sintéticos.';
ALTER TABLE workspace.ventas_gold.ventas_cliente ALTER COLUMN email COMMENT 'Correo sintético; se trata como dato personal.';

-- Etiquetas de gobierno (si el workspace las permite)
ALTER TABLE workspace.ventas_gold.ventas_cliente SET TAGS ('capa' = 'gold', 'datos' = 'sinteticos');
ALTER TABLE workspace.ventas_gold.ventas_cliente ALTER COLUMN email SET TAGS ('sensibilidad' = 'pii');

-- 2. Mínimo privilegio: los analistas solo leen Gold
GRANT USE CATALOG ON CATALOG workspace TO `analistas`;
GRANT USE SCHEMA ON SCHEMA workspace.ventas_gold TO `analistas`;
GRANT SELECT ON SCHEMA workspace.ventas_gold TO `analistas`;
SHOW GRANTS ON SCHEMA workspace.ventas_gold;

-- Demostración de REVOKE (volver a conceder después si se necesita)
REVOKE SELECT ON SCHEMA workspace.ventas_gold FROM `analistas`;
SHOW GRANTS ON SCHEMA workspace.ventas_gold;
GRANT SELECT ON SCHEMA workspace.ventas_gold TO `analistas`;

-- 3. Máscara de columna: solo `administradores_ventas` ve el correo completo
CREATE OR REPLACE FUNCTION workspace.ventas_gold.mascara_email(email STRING)
RETURNS STRING
RETURN CASE WHEN is_account_group_member('administradores_ventas') THEN email
            ELSE regexp_replace(email, '^[^@]+', '***') END;

ALTER TABLE workspace.ventas_gold.ventas_cliente
ALTER COLUMN email SET MASK workspace.ventas_gold.mascara_email;

SELECT cliente_id, email FROM workspace.ventas_gold.ventas_cliente LIMIT 5;

-- El linaje se revisa en Catalog Explorer > ventas_cliente > Lineage.
