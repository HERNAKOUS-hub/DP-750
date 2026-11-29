"""Dibuja el grafo de grafo.csv con NetworkX y Pillow en docs/grafo.png.

No usa Neo4j: reproduce los mismos nodos y relaciones que cargar_neo4j.cypher.
Uso: python grafo/dibujar.py
"""
import csv
from collections import Counter
from pathlib import Path

import networkx as nx
import numpy as np
from PIL import Image, ImageDraw, ImageFont

RAIZ = Path(__file__).resolve().parents[1]
COLORES = {"Pedido": "#57c7e3", "Cliente": "#8dcc93", "Producto": "#f79767",
           "Categoria": "#f16667", "Pais": "#ffc454"}
RADIOS = {"Pedido": 11, "Cliente": 20, "Producto": 34, "Categoria": 46, "Pais": 40}
ANCHO, ALTO, ESCALA = 2400, 1700, 2  # Se dibuja al doble para suavizar bordes


def construir():
    g = nx.Graph()
    with (RAIZ / "grafo" / "grafo.csv").open(encoding="utf-8") as f:
        for fila in csv.DictReader(f):
            ids = {t: (t, fila[c]) for t, c in (("Cliente", "cliente_id"), ("Pedido", "pedido_id"),
                                                ("Producto", "producto_id"),
                                                ("Categoria", "categoria"), ("Pais", "pais"))}
            g.add_nodes_from(ids.values())
            for a, b in (("Cliente", "Pedido"), ("Pedido", "Producto"),
                         ("Producto", "Categoria"), ("Cliente", "Pais")):
                g.add_edge(ids[a], ids[b])
    return g


def letra(tam, nombre="arial.ttf"):
    return ImageFont.truetype(f"C:/Windows/Fonts/{nombre}", tam)


def distribuir(g, semilla=750, pasos=600):
    """Algoritmo de fuerzas (Fruchterman-Reingold): los nodos se repelen y las aristas atraen."""
    nodos = list(g.nodes())
    indice = {n: i for i, n in enumerate(nodos)}
    a, b = np.array([(indice[u], indice[v]) for u, v in g.edges()]).T
    p = np.random.default_rng(semilla).random((len(nodos), 2))
    k = 1 / len(nodos) ** 0.5
    for paso in range(pasos):
        dif = p[:, None, :] - p[None, :, :]
        dist2 = np.maximum((dif ** 2).sum(-1), 1e-6)
        mov = (dif * (k * k / dist2)[..., None]).sum(1)          # repulsión
        d = p[a] - p[b]
        tira = d * (np.linalg.norm(d, axis=1) / k * 0.35)[:, None]  # atracción
        np.add.at(mov, a, -tira)
        np.add.at(mov, b, tira)
        mov -= (p - p.mean(0)) * 0.08                            # gravedad
        largo = np.maximum(np.linalg.norm(mov, axis=1), 1e-9)
        paso_max = 0.08 * (1 - paso / pasos) + 0.001
        p += mov / largo[:, None] * np.minimum(largo, paso_max)[:, None]
    return dict(zip(nodos, p))


def dibujar(g):
    pos = distribuir(g)
    xs, ys = zip(*pos.values())

    def punto(n):
        x, y = pos[n]
        return ((70 + (x - min(xs)) / (max(xs) - min(xs)) * (ANCHO - 140)) * ESCALA,
                (150 + (y - min(ys)) / (max(ys) - min(ys)) * (ALTO - 220)) * ESCALA)

    img = Image.new("RGB", (ANCHO * ESCALA, ALTO * ESCALA), "#282c34")
    d = ImageDraw.Draw(img)
    for a, b in g.edges():
        d.line([punto(a), punto(b)], fill="#5c6370", width=ESCALA)
    for n in sorted(g.nodes(), key=lambda n: RADIOS[n[0]]):
        (x, y), r = punto(n), RADIOS[n[0]] * ESCALA
        d.ellipse([x - r, y - r, x + r, y + r], fill=COLORES[n[0]], outline="#1b1e24",
                  width=2 * ESCALA)
        if n[0] != "Pedido":
            tam = {"Cliente": 11, "Producto": 18, "Categoria": 16, "Pais": 18}[n[0]]
            texto = "N/D" if n[1] == "Desconocido" else n[1]
            d.text((x, y), texto, font=letra(tam * ESCALA, "arialbd.ttf"), fill="#111418",
                   anchor="mm")

    d.text((40 * ESCALA, 40 * ESCALA), "Grafo de ventas y pedidos",
           font=letra(40 * ESCALA, "arialbd.ttf"), fill="white", anchor="lm")
    d.text((40 * ESCALA, 88 * ESCALA),
           f"{g.number_of_nodes()} nodos · {g.number_of_edges()} relaciones · datos de Databricks · "
           "imagen generada con Python (no es una captura de Neo4j)",
           font=letra(21 * ESCALA), fill="#abb2bf", anchor="lm")
    cuenta = Counter(n[0] for n in g.nodes())
    x = 1400
    for tipo, color in COLORES.items():
        d.ellipse([(x - 12) * ESCALA, 28 * ESCALA, (x + 12) * ESCALA, 52 * ESCALA], fill=color)
        etiqueta = f"{tipo} ({cuenta[tipo]})"
        d.text(((x + 20) * ESCALA, 40 * ESCALA), etiqueta, font=letra(20 * ESCALA), fill="white",
               anchor="lm")
        x += int(d.textlength(etiqueta, font=letra(20 * ESCALA)) / ESCALA) + 70
    img.resize((ANCHO, ALTO), Image.LANCZOS).save(RAIZ / "docs" / "grafo.png")
    return cuenta


if __name__ == "__main__":
    grafo = construir()
    print(dict(dibujar(grafo)), "nodos:", grafo.number_of_nodes(), "relaciones:", grafo.number_of_edges())
