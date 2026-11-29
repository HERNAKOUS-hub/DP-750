"""Presentación 16:9 en PDF: fondo oscuro, tarjetas y cifras grandes.

Las fuentes tipográficas las registra construir.py.
"""
import json
from pathlib import Path

from PIL import Image
from reportlab.lib.colors import HexColor, white
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

DOCS = Path(__file__).resolve().parent
AUTOR = "[Tu nombre]"
W, H = 960, 540

FONDO, PANEL, TEXTO = HexColor("#0f1c24"), HexColor("#f4f1ea"), HexColor("#1b2a33")
SUAVE = HexColor("#a9bcc4")
BRONCE, PLATA, ORO, VERDE, ROJO = (HexColor(c) for c in
                                   ("#c98a55", "#9fb3c2", "#e0b84c", "#5fb38a", "#d96c5f"))


def parrafo(c, texto, x, y, ancho, tam=14, color=TEXTO, negrita=False, centrado=False):
    """Dibuja texto con ajuste de línea desde arriba (y) y devuelve su altura."""
    estilo = ParagraphStyle("p", fontName="Arial-Bold" if negrita else "Arial", fontSize=tam,
                            leading=tam * 1.3, textColor=color, alignment=1 if centrado else 0)
    p = Paragraph(texto, estilo)
    _, alto = p.wrap(ancho, H)
    p.drawOn(c, x, y - alto)
    return alto


def base(c, titulo, subtitulo=None):
    c.setFillColor(FONDO)
    c.rect(0, 0, W, H, stroke=0, fill=1)
    for i, color in enumerate((BRONCE, PLATA, ORO)):  # Motivo Medallion
        c.setFillColor(color)
        c.rect(48 + i * 34, H - 34, 28, 6, stroke=0, fill=1)
    parrafo(c, titulo, 48, H - 46, W - 96, 30, white, True)
    if subtitulo:
        parrafo(c, subtitulo, 48, H - 90, W - 96, 14, SUAVE)
    parrafo(c, f"{AUTOR} · Proyecto final DP-750", 48, 28, 500, 9, SUAVE)
    c.setFillColor(SUAVE)
    c.setFont("Arial", 9)
    c.drawRightString(W - 48, 18, str(c.getPageNumber()))


def tarjetas(c, elementos, y, alto):
    """elementos: lista de (color, cifra o None, título, texto)."""
    hueco, ancho_total = 18, W - 96
    ancho = (ancho_total - hueco * (len(elementos) - 1)) / len(elementos)
    for i, (color, cifra, titulo, texto) in enumerate(elementos):
        x = 48 + i * (ancho + hueco)
        c.setFillColor(PANEL)
        c.roundRect(x, y, ancho, alto, 10, stroke=0, fill=1)
        c.setFillColor(color)
        c.rect(x + 16, y + alto - 12, ancho - 32, 5, stroke=0, fill=1)
        cursor = y + alto - 28
        if cifra:
            cursor -= parrafo(c, cifra, x + 14, cursor, ancho - 28, 36, TEXTO, True) + 6
        cursor -= parrafo(c, titulo, x + 14, cursor, ancho - 28, 15, TEXTO, True) + 8
        parrafo(c, texto, x + 14, cursor, ancho - 28, 12)


def imagen(c, ruta, x, y, ancho, alto):
    w, h = Image.open(ruta).size
    escala = min(ancho / w, alto / h)
    c.drawImage(str(ruta), x + (ancho - w * escala) / 2, y + (alto - h * escala) / 2,
                w * escala, h * escala)


def tabla(c, filas, x, y, anchos, alto_fila=30, tam=13):
    for n, fila in enumerate(filas):
        yy = y - n * alto_fila
        c.setFillColor(ORO if n == 0 else PANEL)
        c.rect(x, yy - alto_fila + 3, sum(anchos), alto_fila - 3, stroke=0, fill=1)
        xx = x
        for celda, ancho in zip(fila, anchos):
            parrafo(c, celda, xx + 10, yy - 5, ancho - 16, tam, TEXTO, n == 0)
            xx += ancho


def destacado(c, texto, y, color=ORO):
    parrafo(c, texto, 48, y, W - 96, 22, color, True, True)


def diapositivas():
    datos = json.loads((DOCS / "evidencias.json").read_text(encoding="utf-8"))
    meses = datos["ventas_mensuales"]["filas"]
    destino = DOCS.parent / "presentation"
    destino.mkdir(exist_ok=True)
    c = canvas.Canvas(str(destino / "dp750-presentacion.pdf"), pagesize=(W, H))
    c.setTitle("Ventas y pedidos: de datos caóticos a data marts fiables")

    # 1. Portada
    base(c, "")
    parrafo(c, "Ventas y pedidos", 48, 400, W - 96, 52, white, True, True)
    parrafo(c, "De datos caóticos a data marts fiables", 48, 325, W - 96, 24, ORO, False, True)
    parrafo(c, "CSV y JSON  →  Bronze  →  Silver  →  Gold", 48, 240, W - 96, 18, SUAVE, False, True)
    parrafo(c, AUTOR, 48, 160, W - 96, 18, white, True, True)
    c.showPage()

    base(c, "Fuentes de datos", "Datos sintéticos y reproducibles de una empresa ficticia")
    tarjetas(c, [(BRONCE, "3", "Ficheros por lote", "Clientes y productos en CSV; pedidos en JSON por líneas."),
                 (PLATA, "3", "Lotes", "Carga inicial, carga incremental y un lote roto a propósito."),
                 (ORO, "954", "Líneas evaluadas", "En los dos lotes correctos, sin contar cabeceras."),
                 (ROJO, "146", "Rechazadas", "Cada una con su línea original y sus motivos.")], 170, 230)
    destacado(c, "Ningún dato personal real", 125)
    c.showPage()

    base(c, "Así llegan los datos", "Muestra real de los ficheros; lo invisible se muestra escapado")
    imagen(c, DOCS / "capturas" / "local_datos_sucios.png", 48, 48, W - 96, 380)
    c.showPage()

    base(c, "Arquitectura")
    imagen(c, DOCS / "arquitectura.png", 40, 70, W - 80, 360)
    c.showPage()

    base(c, "Bronze: no se pierde ninguna línea", "01_ingesta valida las cabeceras antes de escribir")
    tarjetas(c, [(BRONCE, None, "Texto sin interpretar", "Una fila por línea recibida, aunque esté truncada o sea HTML."),
                 (BRONCE, None, "Trazabilidad", "Lote, fichero, cabecera y momento de ingesta."),
                 (BRONCE, None, "Repetible", "Al reprocesar un lote se reemplazan solo sus filas.")], 240, 160)
    c.setFillColor(HexColor("#071016"))
    c.roundRect(48, 90, W - 96, 110, 8, stroke=0, fill=1)
    c.setFillColor(HexColor("#e6edf3"))
    c.setFont("Consolas", 15)
    for i, linea in enumerate(['df = spark.read.text(f"{ruta}/{fichero}").select(',
                               '    F.col("value").alias("linea"),',
                               '    F.lit(lote).alias("_lote"),',
                               '    F.col("_metadata.file_path").alias("_fichero"), ...)']):
        c.drawString(68, 172 - i * 22, linea)
    c.showPage()

    base(c, "Silver: corregir sin adivinar", "Las mismas reglas se prueban en local y se ejecutan en Databricks")
    tarjetas(c, [(VERDE, None, "Se normaliza", "12,50 €  y  €12.50<br/>c_1 → C001<br/>shipped → enviado<br/>JosÃ© → José"),
                 (ROJO, None, "Se rechaza", "1,234 (ambiguo)<br/>precios en dólares<br/>“dos” como cantidad<br/>30 de febrero"),
                 (ORO, None, "Se avisa", "Un correo inválido o un país desconocido quedan nulos sin perder al cliente.")], 150, 250)
    destacado(c, "Leídos = rechazados + duplicados + válidos únicos", 110)
    c.showPage()

    base(c, "Motivos de rechazo", "Pedidos, clientes y productos; resultado obtenido en Databricks")
    totales = {}
    for _, motivo, filas in datos["rechazos"]["filas"]:
        totales[motivo] = totales.get(motivo, 0) + int(filas)
    principales = sorted(totales.items(), key=lambda x: (-x[1], x[0]))[:8]
    for i, (motivo, n) in enumerate(principales):
        y = 390 - i * 42
        parrafo(c, motivo, 48, y + 18, 200, 14, white)
        c.setFillColor(ROJO)
        largo = 600 * n / principales[0][1]
        c.rect(260, y, largo, 22, stroke=0, fill=1)
        parrafo(c, str(n), 270 + largo, y + 19, 60, 14, white, True)
    parrafo(c, "8 motivos más frecuentes. Una fila puede tener varios.", 48, 60, 600, 11, SUAVE)
    c.showPage()

    base(c, "Carga incremental con MERGE", "SCD tipo 1: solo se actualiza si el dato entrante es más reciente")
    tarjetas(c, [(PLATA, "500", "Lote 1", "Pedidos insertados."),
                 (ORO, "60 + 20", "Lote 2", "60 nuevos y 20 actualizados; 30 reenvíos no cambian."),
                 (VERDE, "0", "Lote 2 repetido", "Ni inserciones ni actualizaciones en pedidos.")], 180, 220)
    destacado(c, "560 pedidos, comprobados en el historial de Delta", 135)
    c.showPage()

    base(c, "Evidencia: totales e historial de Delta", "Imagen generada desde consultas reales; no es una captura")
    imagen(c, DOCS / "capturas" / "evidencia_incremental.png", 48, 48, W - 96, 370)
    c.showPage()

    base(c, "Gold: tres data marts", "Los pedidos cancelados no cuentan como venta")
    tabla(c, [["Mes", "Pedidos", "Unidades", "Importe (€)"]] + meses, 48, 400, [180, 100, 100, 160], 34, 15)
    tarjetas_y = [("ventas_mensuales", "Evolución por mes"), ("ventas_producto", "Producto y categoría"),
                  ("ventas_cliente", "Cliente y país")]
    for i, (nombre, texto) in enumerate(tarjetas_y):
        y = 336 - i * 84
        c.setFillColor(PANEL)
        c.roundRect(640, y, 272, 68, 8, stroke=0, fill=1)
        parrafo(c, nombre, 656, y + 56, 244, 16, TEXTO, True)
        parrafo(c, texto, 656, y + 30, 244, 12)
    c.showPage()

    base(c, "Los pedidos como grafo", "Visualización adicional generada con datos de Databricks; "
                                    "no es una captura de Neo4j")
    imagen(c, DOCS / "grafo.png", 48, 46, W - 96, 386)
    c.showPage()

    base(c, "Orquestación con Lakeflow Jobs", "preparar → ingestar → limpiar (1 reintento) → publicar → verificar")
    estados = {"SUCCESS": "correcta", "FAILED": "FALLA", "UPSTREAM_FAILED": "no se ejecuta"}
    filas = [["Lote", "preparar", "ingestar", "limpiar", "publicar", "verificar"]]
    filas += [[f[1]] + [estados.get(x, x) for x in f[4:]] for f in datos["ejecuciones"]["filas"]]
    tabla(c, filas, 48, 390, [189, 135, 135, 135, 135, 135], 38, 14)
    destacado(c, "lote_03_error: “Esquema incorrecto en clientes.csv. Faltan: ['email']”", 150, ROJO)
    c.showPage()

    base(c, "Gobierno con Unity Catalog", "Aplicado y comprobado con una sola identidad")
    tarjetas(c, [(VERDE, None, "Permisos", "GRANT sobre Gold a analistas. REVOKE retira SELECT y un nuevo GRANT lo devuelve."),
                 (ORO, None, "Máscara", "Fuera de administradores_ventas el correo se ve como ***@example.com."),
                 (PLATA, None, "Metadatos", "Comentarios y etiquetas, incluida sensibilidad=pii."),
                 (BRONCE, None, "Linaje", "ventas_cliente procede de clientes y pedidos de Silver.")], 170, 230)
    destacado(c, "La máscara se mantuvo al volver a ejecutar el Job", 125)
    c.showPage()

    base(c, "Pruebas y reproducibilidad")
    tarjetas(c, [(VERDE, "10", "Pruebas locales", "Reglas y recorrido simulado, sin Spark."),
                 (ORO, "25", "Semillas adicionales", "La limpieza reconstruye los datos originales campo a campo."),
                 (PLATA, "1", "Asset Bundle", "Define el Job y permite desplegarlo desde el repositorio.")], 170, 230)
    destacado(c, "Las métricas de Databricks coincidieron con las previstas", 125)
    c.showPage()

    base(c, "Limitaciones y conclusiones")
    tarjetas(c, [(ROJO, None, "Por demostrar", "Acceso con dos identidades y ejecución en clúster clásico."),
                 (ORO, None, "Diseño", "SCD1 no guarda historia. Cambiar reglas exige reconstruir Silver."),
                 (PLATA, None, "Fuera de alcance", "No se ha medido rendimiento (bloque G).")], 210, 190)
    destacado(c, "Limpiar también es saber qué rechazar y dejar constancia del motivo", 155)
    c.showPage()
    c.save()
