"""Limpieza y reglas de calidad en Python puro (única fuente de verdad).

Se usa desde Databricks como UDF y desde las pruebas locales sin Spark.

Principio: se corrige lo que tiene UNA sola interpretación razonable; lo ambiguo
no se adivina. Un MOTIVO rechaza la fila; un AVISO la acepta dejando el campo a NULL
(o señalando un problema menor).
"""
import csv
import hashlib
import json
import re
import unicodedata
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal

NULOS = {"", "null", "none", "n/a", "na", "nan", "-", "--", "?", "sin dato", "#n/a"}

COLUMNAS = {
    "clientes": ["cliente_id", "nombre", "email", "pais", "fecha_actualizacion"],
    "productos": ["producto_id", "nombre", "categoria", "precio_lista", "fecha_actualizacion"],
    "pedidos": ["pedido_id", "cliente_id", "producto_id", "cantidad", "precio_unitario",
                "estado", "fecha_pedido", "fecha_actualizacion"],
}
CLAVES = {"clientes": "cliente_id", "productos": "producto_id", "pedidos": "pedido_id"}

ALIAS = {
    "id_cliente": "cliente_id", "clienteid": "cliente_id",
    "id_producto": "producto_id", "productoid": "producto_id",
    "id_pedido": "pedido_id", "pedidoid": "pedido_id",
    "correo": "email", "e_mail": "email", "e-mail": "email",
    "country": "pais", "updated_at": "fecha_actualizacion",
}

FORMATOS_FECHA = [
    "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%SZ", "%Y/%m/%d %H:%M:%S",
    "%d/%m/%Y %H:%M:%S", "%d-%m-%Y %H:%M:%S",  # Convención: día antes que mes
]
FECHA_MIN = "2025-01-01 00:00:00"
FECHA_MAX = "2026-12-31 23:59:59"


def sin_acentos(texto):
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def _mapa(grupos):
    return {sin_acentos(v): destino for destino, variantes in grupos.items() for v in variantes}


ESTADOS = _mapa({
    "pendiente": ["pendiente", "pending", "pdte", "pdte."],
    "enviado": ["enviado", "shipped", "en camino"],
    "entregado": ["entregado", "delivered", "entregdo"],
    "cancelado": ["cancelado", "cancelled", "canceled", "anulado"],
})
PAISES = _mapa({
    "ES": ["es", "esp", "españa", "spain"], "MX": ["mx", "mex", "méxico"],
    "CO": ["co", "col", "colombia"], "AR": ["ar", "arg", "argentina"],
    "PE": ["pe", "per", "perú"], "CL": ["cl", "chl", "chile"],
})
CATEGORIAS = _mapa({
    "Informatica": ["informatica", "it"], "Hogar": ["hogar", "home"],
    "Oficina": ["oficina", "office"],
})


def texto(valor):
    """Repara texto: mojibake, caracteres invisibles, espacios y marcadores de nulo."""
    if valor is None:
        return None
    s = str(valor)
    if "Ã" in s:  # UTF-8 leído como Latin-1
        try:
            s = s.encode("latin-1").decode("utf-8")
        except UnicodeError:
            pass
    s = s.replace("﻿", "").replace("​", "")
    s = unicodedata.normalize("NFC", " ".join(s.split()))
    return None if s.lower() in NULOS else s


def identificador(valor, prefijo, ancho):
    """' c-1 ' -> 'C001'. Devuelve None si no es un identificador reconocible."""
    s = texto(valor)
    if s is None:
        return None
    m = re.fullmatch(prefijo + r"0*([0-9]+)", re.sub(r"[\s_\-]", "", s).upper())
    if not m or len(m.group(1)) > ancho:
        return None
    return prefijo + m.group(1).zfill(ancho)


def fecha(valor):
    s = texto(valor)
    if s is None:
        return None
    if re.fullmatch(r"[0-9]{10}", s):  # Segundos Unix en UTC
        return datetime.fromtimestamp(int(s), timezone.utc).strftime(FORMATOS_FECHA[0])
    for formato in FORMATOS_FECHA:
        try:
            return datetime.strptime(s, formato).strftime(FORMATOS_FECHA[0])
        except ValueError:
            pass
    return None


def dinero(valor):
    """Devuelve (Decimal o None, motivo o None). Solo admite euros."""
    s = texto(valor)
    if s is None:
        return None, "precio_invalido"
    if re.search(r"\$|usd|mxn|£|gbp", s, re.I):
        return None, "moneda_no_soportada"
    s = re.sub(r"€|eur|\s", "", s, flags=re.I)
    if re.fullmatch(r"[0-9]{1,3}(\.[0-9]{3})+,[0-9]{1,2}", s):      # 1.234,56
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"[0-9]{1,3}(,[0-9]{3})+\.[0-9]{1,2}", s):    # 1,234.56
        s = s.replace(",", "")
    elif re.fullmatch(r"[0-9]+,[0-9]{1,2}", s):                     # 12,50
        s = s.replace(",", ".")
    elif not re.fullmatch(r"[0-9]+(\.[0-9]{1,2})?", s):             # '1,234' es ambiguo
        return None, "precio_invalido"
    n = Decimal(s).quantize(Decimal("0.01"), ROUND_HALF_UP)
    if not 0 < n <= 10000:
        return None, "precio_invalido"
    return n, None


def cantidad(valor):
    s = texto(valor)
    if s is None or not re.fullmatch(r"\+?[0-9]+([.,]0+)?", s):
        return None
    n = int(re.split(r"[.,]", s)[0])
    return n if 1 <= n <= 100 else None


def buscar(valor, mapa):
    s = texto(valor)
    return None if s is None else mapa.get(sin_acentos(s.lower()))


def email(valor):
    s = texto(valor)
    if s is None:
        return None
    s = s.lower().replace(" ", "")
    return s if re.fullmatch(r"[a-z0-9._+\-]+@[a-z0-9\-]+(\.[a-z0-9\-]+)+", s) else None


def nombre(valor):
    s = texto(valor)
    if s is not None and (s.isupper() or s.islower()):
        return s.title()
    return s


def normalizar_columna(columna):
    c = columna.replace("﻿", "").strip().lower().replace(" ", "_")
    c = sin_acentos(c)
    return ALIAS.get(c, c)


def delimitador(cabecera):
    return max([",", ";", "|", "\t"], key=cabecera.count)


def columnas_cabecera(cabecera):
    return [normalizar_columna(c) for c in next(csv.reader([cabecera], delimiter=delimitador(cabecera)))]


def huella(valores):
    """Desempate determinista entre versiones con la misma fecha."""
    unido = "|".join(f"{k}={valores[k] or ''}" for k in sorted(valores))
    return hashlib.sha256(unido.encode("utf-8")).hexdigest()


def extraer(entidad, linea, cabecera):
    """Convierte una línea en bruto en un diccionario. Devuelve (dict, motivo)."""
    if linea is None or not linea.strip():
        return None, "linea_vacia"
    if entidad == "pedidos":
        try:
            obj = json.loads(linea.lstrip("﻿"), parse_float=str, parse_int=str)
        except (ValueError, RecursionError):
            return None, "json_corrupto"
        if not isinstance(obj, dict):
            return None, "json_no_es_objeto"
        return {normalizar_columna(k): (json.dumps(v) if isinstance(v, (dict, list, bool)) else v)
                for k, v in obj.items()}, None
    try:
        campos = next(csv.reader([linea], delimiter=delimitador(cabecera), strict=True))
    except csv.Error:
        return None, "csv_corrupto"
    nombres = columnas_cabecera(cabecera)
    if len(campos) != len(nombres):
        return None, "num_columnas"
    return dict(zip(nombres, campos)), None


def limpiar(entidad, linea, cabecera=None):
    """Devuelve {'valores': {col: str|None}, 'motivos': [...], 'avisos': [...]}."""
    crudo, error = extraer(entidad, linea, cabecera)
    if error:
        return {"valores": {}, "motivos": [error], "avisos": []}
    motivos, avisos, v = [], [], {}

    def obligatorio(columna, valor, motivo):
        v[columna] = valor
        if valor is None:
            motivos.append(motivo)

    def opcional(columna, valor, aviso):
        v[columna] = valor
        if valor is None:
            avisos.append(aviso)

    obligatorio("fecha_actualizacion", fecha(crudo.get("fecha_actualizacion")), "fecha_invalida")

    if entidad == "clientes":
        obligatorio("cliente_id", identificador(crudo.get("cliente_id"), "C", 3), "cliente_id_invalido")
        opcional("nombre", nombre(crudo.get("nombre")), "nombre_ausente")
        opcional("email", email(crudo.get("email")), "email_invalido")
        opcional("pais", buscar(crudo.get("pais"), PAISES), "pais_desconocido")
    elif entidad == "productos":
        obligatorio("producto_id", identificador(crudo.get("producto_id"), "P", 2), "producto_id_invalido")
        obligatorio("nombre", nombre(crudo.get("nombre")), "nombre_ausente")
        opcional("categoria", buscar(crudo.get("categoria"), CATEGORIAS), "categoria_desconocida")
        precio, motivo = dinero(crudo.get("precio_lista"))
        obligatorio("precio_lista", None if precio is None else str(precio), motivo)
    else:
        for columna, prefijo, ancho in (("pedido_id", "O", 5), ("cliente_id", "C", 3),
                                        ("producto_id", "P", 2)):
            obligatorio(columna, identificador(crudo.get(columna), prefijo, ancho), f"{columna}_invalido")
        n = cantidad(crudo.get("cantidad"))
        obligatorio("cantidad", None if n is None else str(n), "cantidad_invalida")
        precio, motivo = dinero(crudo.get("precio_unitario"))
        obligatorio("precio_unitario", None if precio is None else str(precio), motivo)
        obligatorio("estado", buscar(crudo.get("estado"), ESTADOS), "estado_invalido")
        f = fecha(crudo.get("fecha_pedido"))
        obligatorio("fecha_pedido", f, "fecha_invalida")
        actualizado = v["fecha_actualizacion"]
        if f and not FECHA_MIN <= f <= FECHA_MAX:
            motivos.append("fecha_fuera_de_rango")
        if f and actualizado and actualizado < f:
            motivos.append("fechas_incoherentes")

    if set(crudo) - set(COLUMNAS[entidad]):
        avisos.append("columnas_extra")
    return {"valores": {c: v.get(c) for c in COLUMNAS[entidad]},
            "motivos": sorted(set(motivos)), "avisos": avisos}
