"""Genera el diagrama, las imágenes de evidencias, el PDF y (con diapositivas.py) la presentación.

Requiere Pillow y reportlab. Uso: python docs/construir.py
Las capturas docs/capturas/databricks_*.png se incorporan automáticamente.
"""
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image as Figura, PageBreak, Paragraph, Preformatted,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

DOCS = Path(__file__).resolve().parent
RAIZ = DOCS.parent
CAPTURAS = DOCS / "capturas"
FUENTES = Path("C:/Windows/Fonts")
sys.path.append(str(RAIZ))
from src.simulacion import estado_vacio, procesar_lote
from diapositivas import diapositivas

AZUL, TINTA = "#14375e", "#1d2733"


def letra(tam, nombre="arial.ttf"):
    return ImageFont.truetype(str(FUENTES / nombre), tam)


def diagrama():
    img = Image.new("RGB", (1800, 760), "white")
    d = ImageDraw.Draw(img)

    def caja(x, y, ancho, alto, titulo, texto, color):
        d.rounded_rectangle([x, y, x + ancho, y + alto], 18, fill=color, outline=AZUL, width=3)
        d.text((x + ancho / 2, y + 38), titulo, font=letra(30, "arialbd.ttf"), fill=TINTA, anchor="mm")
        d.multiline_text((x + ancho / 2, y + 66 + (alto - 66) / 2), texto, font=letra(23), fill=TINTA,
                         anchor="mm", align="center", spacing=10)

    def flecha(x1, y1, x2, y2):
        d.line([x1, y1, x2, y2], fill=AZUL, width=5)
        punta = ([(x2, y2), (x2 - 16, y2 - 10), (x2 - 16, y2 + 10)] if y1 == y2
                 else [(x2, y2), (x2 - 10, y2 - 16), (x2 + 10, y2 - 16)])
        d.polygon(punta, fill=AZUL)

    d.rounded_rectangle([20, 20, 1780, 110], 14, fill=AZUL)
    d.text((900, 65), "Lakeflow Job:  preparar → ingestar → limpiar → publicar → verificar",
           font=letra(32, "arialbd.ttf"), fill="white", anchor="mm")
    cajas = [(20, "Origen", "CSV y JSON\nsintéticos\nmuy sucios", "#eef1f5"),
             (320, "Volumen", "landing/\nuna carpeta\npor lote", "#eef1f5"),
             (620, "Bronze", "*_raw\nuna fila por línea\nrecibida", "#f3dfc8"),
             (920, "Silver", "limpieza y reglas\nintegridad\ndeduplicación\nMERGE SCD1", "#e1e6ec"),
             (1220, "Gold", "ventas_mensuales\nventas_producto\nventas_cliente", "#f8eab4"),
             (1520, "Consumo", "analistas\n(GRANT sobre Gold\ny máscara)", "#dcefe0")]
    for x, titulo, texto, color in cajas:
        caja(x, 180, 260, 240, titulo, texto, color)
    for x, *_ in cajas[:-1]:
        flecha(x + 260, 300, x + 300, 300)
    flecha(1050, 420, 1050, 520)
    caja(870, 520, 360, 170, "Control de calidad", "rechazos con motivo\nmetricas_calidad", "#f7d9d9")
    d.text((20, 720), "Unity Catalog (objetos administrados)  ·  Cómputo serverless  ·  "
                      "Código en Git y Asset Bundle", font=letra(26), fill=TINTA, anchor="lm")
    img.save(DOCS / "arquitectura.png")


def imagen_texto(titulo, texto, destino):
    fuente = letra(20, "consola.ttf")
    lineas = [x[:112] for x in texto.rstrip().split("\n")]
    img = Image.new("RGB", (1300, 90 + 28 * len(lineas)), "#101820")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 1300, 55], fill=AZUL)
    d.text((20, 28), titulo, font=letra(23, "arialbd.ttf"), fill="white", anchor="lm")
    for i, linea in enumerate(lineas):
        d.text((20, 72 + 28 * i), linea, font=fuente, fill="#e6edf3")
    img.save(destino)


def evidencias_locales():
    CAPTURAS.mkdir(exist_ok=True)
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
                       cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise SystemExit("Las pruebas fallan; no se genera el documento:\n" + r.stderr)
    imagen_texto("Pruebas locales sin Spark (salida de unittest)", r.stderr,
                 CAPTURAS / "local_pruebas.png")

    muestra = []
    for fichero in ("clientes.csv", "productos.csv", "pedidos.json"):
        crudo = (RAIZ / "data/sample/lote_01" / fichero).read_bytes().decode("utf-8").split("\r\n")
        muestra.append(f"--- lote_01/{fichero} ---")
        elegidas = crudo[:7]
        if fichero == "pedidos.json":
            elegidas += [x for x in crudo[7:] if 0 < len(x) < 90][:7]
        muestra += [repr(x)[1:-1] for x in elegidas]
    imagen_texto("Datos en bruto (los caracteres invisibles se muestran escapados)",
                 "\n".join(muestra), CAPTURAS / "local_datos_sucios.png")

    estado, filas = estado_vacio(), []
    for lote in ("lote_01", "lote_02"):
        _, rechazos = procesar_lote(estado, RAIZ / "data/sample" / lote)
        cuenta = Counter(m for lista in rechazos.values() for _, ms in lista for m in ms)
        maximo = max(cuenta.values())
        filas.append(f"--- {lote} ---")
        filas += [f"{m:<24}{n:>4}  {'█' * round(30 * n / maximo)}" for m, n in cuenta.most_common()]
    imagen_texto("Motivos de rechazo (simulación local en Python)", "\n".join(filas),
                 CAPTURAS / "local_rechazos.png")


def evidencias_databricks():
    """Imágenes generadas desde respuestas reales de Databricks (docs/evidencias.json)."""
    datos = json.loads((DOCS / "evidencias.json").read_text(encoding="utf-8"))

    def bloque(clave, titulo, solo=None):
        t = datos[clave]
        indices = [t["columnas"].index(c) for c in solo] if solo else range(len(t["columnas"]))
        filas = [[t["columnas"][i] for i in indices]]
        filas += [["-" if f[i] is None else str(f[i]) for i in indices] for f in t["filas"]]
        anchos = [max(len(f[i]) for f in filas) for i in range(len(filas[0]))]
        lineas = ["  ".join(v.ljust(a) for v, a in zip(f, anchos)) for f in filas]
        return [f"--- {titulo} ---", *lineas, ""]

    imagenes = {
        "ejecuciones": bloque("ejecuciones", "Ejecuciones del Job",
                              ["ejecucion", "lote", "resultado", "segundos"])
                       + bloque("ejecuciones", "Estado de cada tarea",
                                ["ejecucion", "preparar", "ingestar", "limpiar", "publicar", "verificar"]),
        "metricas": bloque("metricas", "ventas_silver.metricas_calidad"),
        "rechazos": bloque("rechazos", "Rechazos por lote y motivo"),
        "incremental": bloque("totales", "Totales") + bloque("historial", "DESCRIBE HISTORY pedidos"),
        "gold": bloque("ventas_mensuales", "ventas_mensuales")
                + bloque("ventas_producto", "ventas_producto (8 primeros)")
                + bloque("ventas_cliente", "ventas_cliente (8 primeros)"),
        "objetos": bloque("objetos", "information_schema.tables"),
    }
    for nombre, lineas in imagenes.items():
        imagen_texto(f"Databricks · consulta por CLI {datos['recogido_utc']} UTC · imagen generada",
                     "\n".join(lineas), CAPTURAS / f"evidencia_{nombre}.png")


def evidencia_gobierno():
    datos = json.loads((DOCS / "evidencias_gobierno.json").read_text(encoding="utf-8"))
    lineas, grants = [], 0
    for paso in datos["pasos"]:
        s = " ".join(paso["sentencia"].split())
        if s.startswith(("(antes)", "SHOW", "REVOKE", "SELECT")) or s.startswith("GRANT SELECT"):
            lineas.append("> " + s)
            lineas += ["    " + "  ".join(str(v) for v in f) for f in paso["resultado"]["filas"]]
    lineas += ["", "Máscara registrada:"]
    lineas += ["    " + "  ".join(f) for f in datos["mascaras"]["filas"]]
    imagen_texto(f"Databricks · SQL ejecutado por CLI {datos['aplicado_utc']} UTC · imagen generada",
                 "\n".join(lineas), CAPTURAS / "evidencia_gobierno.png")


def fuentes_pdf():
    for nombre, fichero in (("Arial", "arial.ttf"), ("Arial-Bold", "arialbd.ttf"),
                            ("Arial-Italic", "ariali.ttf"), ("Arial-BoldItalic", "arialbi.ttf"),
                            ("Consolas", "consola.ttf")):
        pdfmetrics.registerFont(TTFont(nombre, str(FUENTES / fichero)))
    pdfmetrics.registerFontFamily("Arial", normal="Arial", bold="Arial-Bold",
                                  italic="Arial-Italic", boldItalic="Arial-BoldItalic")


def estilos():
    e = getSampleStyleSheet()
    for nombre in ("Normal", "Title", "Heading1", "Heading2", "Heading3"):
        e[nombre].fontName = "Arial" if nombre == "Normal" else "Arial-Bold"
        e[nombre].textColor = colors.HexColor(TINTA if nombre == "Normal" else AZUL)
    for nombre in ("Heading1", "Heading2", "Heading3"):
        e[nombre].keepWithNext = 1
    e["Normal"].fontSize, e["Normal"].leading = 10, 14
    e["Normal"].spaceAfter = 5
    e.add(ParagraphStyle("Celda", parent=e["Normal"], fontSize=8.5, leading=11, spaceAfter=0))
    e.add(ParagraphStyle("Codigo", fontName="Consolas", fontSize=7.8, leading=10,
                         backColor=colors.HexColor("#f0f3f6"), borderPadding=6,
                         leftIndent=6, spaceBefore=6, spaceAfter=12))
    return e


def en_linea(texto):
    texto = escape(texto)
    texto = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", texto)
    return re.sub(r"`(.+?)`", r"<font name='Consolas'>\1</font>", texto)


def figura(ruta, ancho_max, alto_max):
    ancho, alto = Image.open(ruta).size
    escala = min(ancho_max / ancho, alto_max / alto)
    return Figura(str(ruta), ancho * escala, alto * escala)


def tabla(filas, ancho, e):
    datos = [[Paragraph(en_linea(c), e["Celda"]) for c in f] for f in filas]
    n = len(filas[0])
    pesos = [max(6, min(45, max(len(f[i]) for f in filas))) for i in range(n)]
    t = Table(datos, colWidths=[ancho * p / sum(pesos) for p in pesos], repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), .4, colors.HexColor("#b8c2cc")),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dbe5ef")),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return t


def convertir(markdown, ancho, e):
    salida, lineas, i = [], markdown.split("\n"), 0
    while i < len(lineas):
        x = lineas[i]
        if x.startswith("```"):
            bloque = []
            i += 1
            while not lineas[i].startswith("```"):
                bloque.append(lineas[i])
                i += 1
            salida.append(Preformatted("\n".join(bloque), e["Codigo"]))
        elif x.startswith("|"):
            filas = []
            while i < len(lineas) and lineas[i].startswith("|"):
                celdas = [c.strip() for c in lineas[i].strip("|").split("|")]
                if not all(set(c) <= {"-", ":"} for c in celdas):
                    filas.append(celdas)
                i += 1
            salida += [tabla(filas, ancho, e), Spacer(1, 8)]
            continue
        elif x.startswith("!["):
            salida += [figura(DOCS / re.search(r"\((.+)\)", x).group(1), ancho, 20 * cm), Spacer(1, 8)]
        elif x.startswith("### "):
            salida.append(Paragraph(en_linea(x[4:]), e["Heading3"]))
        elif x.startswith("## "):
            salida.append(Paragraph(en_linea(x[3:]), e["Heading1"]))
        elif x.startswith("> "):
            salida.append(Paragraph(f"<i>{en_linea(x[2:])}</i>", e["Normal"]))
        elif x.startswith("- "):
            salida.append(Paragraph(en_linea(x[2:]), e["Normal"], bulletText="•"))
        elif x.strip():
            salida.append(Paragraph(en_linea(x), e["Normal"]))
        i += 1
    return salida


def pie(lienzo, doc):
    lienzo.setFont("Arial", 8)
    lienzo.drawRightString(doc.pagesize[0] - 2 * cm, 1.1 * cm, f"Página {doc.page}")


def documento():
    e = estilos()
    fuente = (DOCS / "proyecto.md").read_text(encoding="utf-8")
    capturas = sorted(CAPTURAS.glob("databricks_*.png"))
    if capturas:
        bloque = "\n".join(f"**{c.stem}**\n![{c.stem}](capturas/{c.name})" for c in capturas)
    else:
        bloque = "> **PENDIENTE:** todavía no se han añadido capturas de la consola. Ver el anexo A."
    fuente = fuente.replace("{{CAPTURAS_DATABRICKS}}", bloque)
    cabecera, resto_doc = fuente.split("\n## Índice", 1)
    indice, cuerpo = resto_doc.split("\n## 1.", 1)
    titulo, resto = cabecera.split("\n", 1)
    ancho = A4[0] - 4 * cm
    portada = [Spacer(1, 4 * cm), Paragraph(titulo.lstrip("# "), e["Title"]), Spacer(1, 1 * cm)]
    portada += convertir(resto, ancho, e) + [PageBreak()]
    portada += convertir("## Índice" + indice, ancho, e) + [PageBreak()]
    SimpleDocTemplate(str(DOCS / "proyecto.pdf"), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                      title="Proyecto DP-750: ventas y pedidos").build(
        portada + convertir("## 1." + cuerpo, ancho, e), onLaterPages=pie)


if __name__ == "__main__":
    fuentes_pdf()
    diagrama()
    evidencias_locales()
    evidencias_databricks()
    evidencia_gobierno()
    documento()
    diapositivas()
    print("Generados: docs/arquitectura.png, docs/proyecto.pdf, presentation/dp750-presentacion.pdf")
