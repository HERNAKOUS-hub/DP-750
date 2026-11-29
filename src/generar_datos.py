"""Genera datos sintéticos MUY sucios y reproducibles.

1. Crea una "verdad" limpia (lo que Silver debería reconstruir).
2. La ensucia de formas recuperables (formatos, espacios, codificación, alias...).
3. Inyecta basura irrecuperable, duplicados y versiones antiguas contradictorias.

Así las pruebas pueden comparar el resultado de la limpieza con la verdad, campo a campo.

Uso: python src/generar_datos.py
"""
import csv
import io
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

SALIDA = Path(__file__).resolve().parents[1] / "data" / "sample"
FMT = "%Y-%m-%d %H:%M:%S"
CARGA1, CARGA2, ANTIGUA = "2026-10-01 00:00:00", "2026-11-01 00:00:00", "2026-01-15 00:00:00"

VAR_PAIS = {"ES": ["ES", "es", " Es ", "ESP", "España", "espana", "Spain", "EspaÃ±a"],
            "MX": ["MX", "mx ", "MEX", "México", "mexico", "MÃ©xico"],
            "CO": ["CO", "col", "Colombia", " COLOMBIA "],
            "AR": ["AR", "arg", "Argentina"], "PE": ["PE", "per", "Perú", "peru"],
            "CL": ["CL", "chl", "Chile"]}
VAR_ESTADO = {"pendiente": ["pendiente", "PENDIENTE", " Pendiente ", "pending", "pdte"],
              "enviado": ["enviado", "ENVIADO", "Enviado\t", "shipped", "En camino"],
              "entregado": ["entregado", "Entregado", "delivered", "entregdo", "  ENTREGADO"],
              "cancelado": ["cancelado", "CANCELADO", "cancelled", "Anulado"]}
VAR_CATEGORIA = {"Informatica": ["Informatica", "INFORMÁTICA", " informática ", "IT"],
                 "Hogar": ["Hogar", "HOGAR ", "home"], "Oficina": ["Oficina", "oficina", "OFFICE"]}


def ensuciar_id(rnd, v):
    letra, numero = v[0], v[1:]
    return rnd.choice([v, v, v.lower(), f" {v} ", f"{letra}-{numero}",
                       f"{letra.lower()}_{int(numero)}", f"{v}\t", f"​{v}"])


def ensuciar_fecha(rnd, v):
    d = datetime.strptime(v, FMT)
    opciones = [v, f" {v} ", d.strftime("%Y-%m-%dT%H:%M:%S"), d.strftime("%Y-%m-%dT%H:%M:%SZ"),
                d.strftime("%Y/%m/%d %H:%M:%S"), d.strftime("%d/%m/%Y %H:%M:%S"),
                d.strftime("%d-%m-%Y %H:%M:%S"),
                str(int(d.replace(tzinfo=timezone.utc).timestamp()))]
    return rnd.choice(opciones)


def ensuciar_dinero(rnd, v):
    entero, dec = v.split(".")
    coma = f"{entero},{dec}"
    opciones = [v, coma, f"{coma} €", f"€{v}", f"{v} EUR", f"  {v}  "]
    if int(entero) >= 1000:
        miles = f"{int(entero):,}"
        opciones += [f"{miles}.{dec}", f"{miles.replace(',', '.')},{dec} EUR"]
    return rnd.choice(opciones)


def ensuciar_nombre(rnd, v):
    return rnd.choice([v, v.upper(), v.lower(), f"  {v}  ", v.replace(" ", "   "),
                       v.encode("utf-8").decode("latin-1"), f"​{v}"])


def ensuciar_cliente(rnd, c):
    correo = c["email"]
    if correo is not None:
        correo = rnd.choice([correo, correo.upper(), f"  {correo}  ", correo.replace("@", " @ ")])
    else:
        correo = rnd.choice(["", "NULL", "N/A", "cliente.arroba.example.com", "a@@example.com", "-"])
    return {"cliente_id": ensuciar_id(rnd, c["cliente_id"]),
            "nombre": ensuciar_nombre(rnd, c["nombre"]), "email": correo,
            "pais": rnd.choice(VAR_PAIS[c["pais"]]) if c["pais"] else rnd.choice(["??", "N/A", "Narnia"]),
            "fecha_actualizacion": ensuciar_fecha(rnd, c["fecha_actualizacion"])}


def ensuciar_producto(rnd, p):
    return {"producto_id": ensuciar_id(rnd, p["producto_id"]),
            "nombre": ensuciar_nombre(rnd, p["nombre"]),
            "categoria": rnd.choice(VAR_CATEGORIA[p["categoria"]]),
            "precio_lista": ensuciar_dinero(rnd, p["precio_lista"]),
            "fecha_actualizacion": ensuciar_fecha(rnd, p["fecha_actualizacion"])}


def ensuciar_pedido(rnd, o):
    n = int(o["cantidad"])
    precio = ensuciar_dinero(rnd, o["precio_unitario"])
    fila = {"pedido_id": ensuciar_id(rnd, o["pedido_id"]),
            "cliente_id": ensuciar_id(rnd, o["cliente_id"]),
            "producto_id": ensuciar_id(rnd, o["producto_id"]),
            "cantidad": rnd.choice([n, str(n), f" {n} ", f"{n}.0", f"{n},00", f"+{n}"]),
            "precio_unitario": rnd.choice([precio, precio, float(o["precio_unitario"])]),
            "estado": rnd.choice(VAR_ESTADO[o["estado"]]),
            "fecha_pedido": ensuciar_fecha(rnd, o["fecha_pedido"]),
            "fecha_actualizacion": ensuciar_fecha(rnd, o["fecha_actualizacion"])}
    if rnd.random() < 0.08:  # Claves con otros nombres (cambio de esquema)
        fila["id_pedido"] = fila.pop("pedido_id")
        fila["ClienteId"] = fila.pop("cliente_id")
    if rnd.random() < 0.10:  # Campos que nadie pidió
        fila[rnd.choice(["comentario", "debug", "tmp_col"])] = rnd.choice(
            ["revisar!!", {"a": [1, None]}, True, "' OR 1=1 --", "😀 urgente"])
    claves = list(fila)
    rnd.shuffle(claves)
    return {k: fila[k] for k in claves}


def linea_csv(valores, separador):
    buffer = io.StringIO()
    csv.writer(buffer, delimiter=separador, lineterminator="").writerow(valores)
    return buffer.getvalue()


def escribir(ruta, lineas):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(("\r\n".join(lineas) + "\r\n").encode("utf-8"))


def mezclar(rnd, lineas):
    lineas = list(lineas)
    rnd.shuffle(lineas)
    return lineas


def a_json(filas):
    return [json.dumps(f, ensure_ascii=False) for f in filas]


def basura_pedidos(rnd, base):
    """Filas irrecuperables: cada una parte de un pedido válido y rompe una cosa."""
    roturas = [
        ("pedido_id", [None, "", "N/A", "PEDIDO-??", "O123456789"]),
        ("cliente_id", [None, "null", "???", "Z001", "C999"]),
        ("producto_id", [None, "-", "PX", "P99"]),
        ("cantidad", [None, 0, -3, "dos", 2.5, 999999, "1e3", ""]),
        ("precio_unitario", [None, 0, -10.5, "gratis", "$12.50", "12.50 USD", "1,234", "NaN", 99999999]),
        ("estado", [None, "", "???", "perdido", "entregado/cancelado"]),
        ("fecha_pedido", [None, "31/31/2026 00:00:00", "2026-02-30 10:00:00", "ayer", "13-13-13",
                          "1999-01-01 00:00:00", "2099-12-31 00:00:00"]),
        ("fecha_actualizacion", [None, "", "pronto", "2025-01-01 00:00:00"]),
    ]
    filas, n = [], 90000
    for columna, valores in roturas:
        for valor in valores:
            n += 1
            fila = {**base, "pedido_id": f"O{n}"}
            fila[columna] = valor
            filas.append(fila)
    lineas = a_json(filas)
    lineas += [
        '{"pedido_id": "O99001", "cliente_id": "C001", "cantid',   # truncado
        "### EXPORT ERROR: connection reset by peer ###",
        "null", "[1, 2, 3]", '"solo un texto"', "{}", "", "      ",
        "<html><body>502 Bad Gateway</body></html>",
        "pedido_id,cliente_id,cantidad",                            # CSV colado en el JSON
        '{"pedido_id": "O99002",, "cantidad": 1}',
        "\x00\x00\x00",
    ]
    return lineas


def basura_clientes(separador, columnas):
    ok = {"cliente_id": "C900", "nombre": "Fantasma", "email": "f@example.com",
          "pais": "ES", "fecha_actualizacion": CARGA1}
    def fila(**cambios):
        d = {**ok, **cambios}
        return linea_csv([d.get(c, "BASURA") for c in columnas], separador)
    return [fila(cliente_id=""), fila(cliente_id="N/A"), fila(cliente_id="XYZ"),
            fila(fecha_actualizacion="nunca"),
            separador.join(["C901", "fila truncada"]),
            fila() + separador + "sobra" + separador + "y sobra",
            'C902' + separador + '"comillas sin cerrar' + separador + "x",
            separador * (len(columnas) - 1), "", "--- fin de pagina 1 ---"]


def generar(salida=SALIDA, semilla=750):
    """Escribe los lotes y devuelve la verdad esperada tras cada carga."""
    rnd = random.Random(semilla)
    nombres = ["José", "María", "Iñaki", "Lucía", "Andrés", "Sofía", "Raúl", "Elena", "Tomás", "Inés"]
    apellidos = ["Núñez", "Pérez", "García", "López", "Martín", "Díaz", "Muñoz", "Gómez"]

    def cliente(i, momento):
        return {"cliente_id": f"C{i:03d}", "nombre": f"{rnd.choice(nombres)} {rnd.choice(apellidos)}",
                "email": None if i % 11 == 0 else f"cliente{i}@example.com",
                "pais": None if i % 17 == 0 else rnd.choice(list(VAR_PAIS)),
                "fecha_actualizacion": momento}

    clientes = {c["cliente_id"]: c for c in (cliente(i, CARGA1) for i in range(1, 61))}
    productos = {}
    for i in range(1, 16):
        precio = rnd.uniform(1000, 3000) if i % 5 == 0 else rnd.uniform(5, 300)
        productos[f"P{i:02d}"] = {"producto_id": f"P{i:02d}", "nombre": f"Producto Modelo {i}",
                                  "categoria": list(VAR_CATEGORIA)[i % 3],
                                  "precio_lista": f"{precio:.2f}", "fecha_actualizacion": CARGA1}

    def pedido(n, inicio, dias):
        p = rnd.choice(list(productos.values()))
        momento = (inicio + timedelta(days=rnd.randrange(dias), seconds=rnd.randrange(86400))).strftime(FMT)
        return {"pedido_id": f"O{n:05d}", "cliente_id": rnd.choice(list(clientes)),
                "producto_id": p["producto_id"], "cantidad": str(rnd.randint(1, 5)),
                "precio_unitario": p["precio_lista"],
                "estado": rnd.choice(["pendiente", "enviado", "entregado"]),
                "fecha_pedido": momento, "fecha_actualizacion": momento}

    pedidos = {o["pedido_id"]: o for o in (pedido(n, datetime(2026, 7, 1), 90) for n in range(1, 501))}

    # ---------- Lote 1 ----------
    cols_c = ["cliente_id", "nombre", "email", "pais", "fecha_actualizacion"]
    filas = []
    for c in clientes.values():
        filas.append(linea_csv([ensuciar_cliente(rnd, c)[k] for k in cols_c], ","))
    for c in rnd.sample(list(clientes.values()), 12):   # duplicados reformateados
        filas.append(linea_csv([ensuciar_cliente(rnd, c)[k] for k in cols_c], ","))
    for c in rnd.sample(list(clientes.values()), 8):    # versiones viejas contradictorias
        vieja = {**c, "nombre": "Nombre Antiguo", "pais": "AR", "fecha_actualizacion": ANTIGUA}
        filas.append(linea_csv([ensuciar_cliente(rnd, vieja)[k] for k in cols_c], ","))
    cabecera = "﻿ Cliente_ID , Nombre ,E_Mail, País ,FECHA_ACTUALIZACION"
    lineas = mezclar(rnd, filas + basura_clientes(",", cols_c))
    lineas.insert(len(lineas) // 2, cabecera.lstrip("﻿"))  # cabecera repetida
    escribir(salida / "lote_01" / "clientes.csv", [cabecera] + lineas)

    cols_p = ["producto_id", "nombre", "categoria", "precio_lista", "fecha_actualizacion"]
    filas = [linea_csv([ensuciar_producto(rnd, p)[k] for k in cols_p], ";") for p in productos.values()]
    filas += [linea_csv([ensuciar_producto(rnd, p)[k] for k in cols_p], ";")
              for p in rnd.sample(list(productos.values()), 4)]
    filas += [f"P90;Sin precio;Hogar;;{CARGA1}", f"P91;Precio negativo;Hogar;-5,00;{CARGA1}",
              f"P92;En dólares;Hogar;$10.00;{CARGA1}", f";Sin id;Hogar;10.00;{CARGA1}",
              "P93;fila truncada", f"P94;;Hogar;10.00;{CARGA1}", ";;;;", ""]
    escribir(salida / "lote_01" / "productos.csv",
             ["ID_Producto;NOMBRE;Categoria;Precio_Lista;Updated_At"] + mezclar(rnd, filas))

    sucios = [ensuciar_pedido(rnd, o) for o in pedidos.values()]
    sucios += [dict(f) for f in rnd.sample(sucios, 40)]                 # duplicados exactos
    sucios += [ensuciar_pedido(rnd, o) for o in rnd.sample(list(pedidos.values()), 30)]  # reformateados
    for o in rnd.sample(list(pedidos.values()), 20):                    # versiones superadas
        # Se crea una versión actual y la original queda como versión antigua
        antigua = dict(o)
        nueva_fecha = (datetime.strptime(o["fecha_pedido"], FMT) + timedelta(hours=5)).strftime(FMT)
        o.update(estado="entregado", fecha_actualizacion=nueva_fecha)
        sucios = [s for s in sucios if _id(s) != o["pedido_id"]]
        sucios += [ensuciar_pedido(rnd, antigua), ensuciar_pedido(rnd, o)]
    base = pedidos["O00001"]
    escribir(salida / "lote_01" / "pedidos.json",
             mezclar(rnd, a_json(sucios) + basura_pedidos(rnd, base)))
    tras_lote_01 = _foto(clientes, productos, pedidos)

    # ---------- Lote 2: otro separador, otro orden, columna extra ----------
    modificados_c = rnd.sample(list(clientes.values()), 5)
    for c in modificados_c:
        c.update(pais="CL", fecha_actualizacion=CARGA2)
    nuevos_c = [cliente(i, CARGA2) for i in range(61, 66)]
    clientes.update({c["cliente_id"]: c for c in nuevos_c})
    cols_2 = ["email", "cliente_id", "telefono_basura", "pais", "nombre", "fecha_actualizacion"]

    def fila_c2(c):
        sucio = {**ensuciar_cliente(rnd, c), "telefono_basura": rnd.choice(["", "000", "llamar tarde"])}
        return linea_csv([sucio[k] for k in cols_2], "|")

    escribir(salida / "lote_02" / "clientes.csv",
             ["Correo|ID_Cliente|Telefono_Basura|Country|NOMBRE|updated_at"]
             + mezclar(rnd, [fila_c2(c) for c in modificados_c + nuevos_c]
                       + basura_clientes("|", cols_2)))
    escribir(salida / "lote_02" / "productos.csv", ["producto_id,nombre,categoria,precio_lista,fecha_actualizacion"])

    originales = list(pedidos.values())
    modificados = rnd.sample(originales, 20)
    viejos = [ensuciar_pedido(rnd, dict(o)) for o in modificados[:5]]    # llegan tarde y desfasados
    for o in modificados:
        o.update(estado="cancelado", fecha_actualizacion=CARGA2)
    intactos = rnd.sample([o for o in originales if o not in modificados], 30)
    nuevos = [pedido(n, datetime(2026, 10, 1), 28) for n in range(501, 561)]
    pedidos.update({o["pedido_id"]: o for o in nuevos})
    sucios = [ensuciar_pedido(rnd, o) for o in nuevos + modificados + intactos] + viejos
    escribir(salida / "lote_02" / "pedidos.json",
             mezclar(rnd, a_json(sucios) + basura_pedidos(rnd, nuevos[0])))
    tras_lote_02 = _foto(clientes, productos, pedidos)

    # ---------- Lote 3: roto a propósito (clientes sin la columna email) ----------
    escribir(salida / "lote_03_error" / "clientes.csv",
             ["cliente_id,nombre,pais,fecha_actualizacion", f"C001,Alguien,ES,{CARGA2}"])
    escribir(salida / "lote_03_error" / "productos.csv", [",".join(cols_p)])
    escribir(salida / "lote_03_error" / "pedidos.json", a_json(sucios[:3]))

    return {"lote_01": tras_lote_01, "lote_02": tras_lote_02}


def _id(fila):
    crudo = str(fila.get("pedido_id", fila.get("id_pedido")))
    return "O" + "".join(c for c in crudo if c.isdigit()).zfill(5)


def _foto(clientes, productos, pedidos):
    return {"clientes": {k: dict(v) for k, v in clientes.items()},
            "productos": {k: dict(v) for k, v in productos.items()},
            "pedidos": {k: dict(v) for k, v in pedidos.items()}}


if __name__ == "__main__":
    generar()
    print(f"Datos generados en {SALIDA}")
