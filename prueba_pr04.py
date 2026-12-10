"""PR-04: mide el tiempo de las búsquedas con 10.000 facturas de prueba.

Cómo usarlo (Windows, en la carpeta de la aplicación: la que tiene facturas.py y database.py):

    python prueba_pr04.py
    python prueba_pr04.py --n 10000 --repeticiones 5

Su base real NO se modifica: el script trabaja sobre una copia temporal de el_mana.db
(si no existe, crea una base vacía de prueba) y la borra al terminar.

Mide la consulta y el cálculo de totales (lo que hace la pestaña Facturas al buscar).
No incluye el tiempo de dibujar las filas en pantalla.
Guarda el resultado en resultado_pr04.txt para tomarle la captura.
"""
import argparse
import platform
import random
import shutil
import sqlite3
import statistics
import sys
import tempfile
import time
from datetime import date, datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

import database  # noqa: E402
import facturas  # noqa: E402

LIMITE_S = 3.0  # RNF-02: búsqueda en menos de 3 segundos


def preparar_copia(carpeta_tmp: Path) -> Path:
    """Apunta la aplicación a una copia temporal de la base."""
    original = AQUI / "el_mana.db"
    copia = carpeta_tmp / "el_mana_prueba.db"
    if original.exists():
        shutil.copy2(original, copia)
    database.DB_PATH = copia  # database.db() usa esta ruta
    database.init_db()        # crea tablas e índices si faltan
    return copia


def cargar_facturas(n: int, semilla: int = 2026):
    """Inserta n facturas sintéticas en la copia. Devuelve datos para armar las consultas."""
    rnd = random.Random(semilla)
    proveedores = [
        (str(rnd.randint(800_000_000, 999_999_999)), f"Proveedor {i:03d} S.A.S.")
        for i in range(400)
    ]
    hoy = date.today()
    ahora = datetime.now().isoformat(timespec="seconds")
    filas = []
    for i in range(n):
        nit, razon = rnd.choice(proveedores)
        valor = float(rnd.randint(50_000, 5_000_000))
        iva = round(valor * 0.19, 2)
        filas.append((
            rnd.choice(facturas.TIPOS), f"P{i:06d}",
            (hoy - timedelta(days=rnd.randint(0, 1095))).isoformat(),
            nit, razon, rnd.choice(facturas.CATEGORIAS),
            valor, 19.0, iva, round(valor + iva, 2), "prueba-pr04", ahora,
        ))
    with database.db() as conn:
        conn.executemany(
            """INSERT INTO facturas (tipo, numero, fecha_emision, nit, razon_social, categoria,
               valor_antes_iva, iva_porcentaje, iva, total, creado_por, creado_en)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            filas,
        )
    return proveedores


def contar_facturas() -> int:
    with database.db() as conn:
        return conn.execute("SELECT COUNT(*) FROM facturas").fetchone()[0]


def medir(filtros: dict, repeticiones: int):
    tiempos = []
    for _ in range(repeticiones):
        t0 = time.perf_counter()
        filas = facturas.buscar_facturas(filtros)
        facturas.totales_facturas(filas)
        tiempos.append(time.perf_counter() - t0)
    return len(filas), tiempos


def main():
    ap = argparse.ArgumentParser(description="PR-04: tiempo de búsqueda con muchas facturas")
    ap.add_argument("--n", type=int, default=10_000, help="facturas de prueba a crear (por defecto 10000)")
    ap.add_argument("--repeticiones", type=int, default=5, help="veces que se repite cada consulta")
    args = ap.parse_args()

    hoy = date.today()
    fmt = lambda d: d.strftime("%d/%m/%Y")
    with tempfile.TemporaryDirectory() as tmp:
        preparar_copia(Path(tmp))
        t0 = time.perf_counter()
        proveedores = cargar_facturas(args.n)
        t_carga = time.perf_counter() - t0
        total = contar_facturas()

        consultas = [
            ("Por NIT o cédula", {"nit": proveedores[0][0]}),
            ("Por razón social (parcial)", {"razon_social": "Proveedor 07"}),
            ("Por número de factura", {"numero": f"P{args.n // 2:06d}"}),
            ("Por rango de fechas (últimos 30 días)", {"desde": fmt(hoy - timedelta(days=30)), "hasta": fmt(hoy)}),
            ("Con filtros combinados", {"tipo": "compra", "categoria": "fertilizantes",
                                        "desde": fmt(hoy - timedelta(days=180)), "hasta": fmt(hoy)}),
        ]

        lineas = [
            "PR-04: tiempo de respuesta de las búsquedas",
            f"Fecha de la prueba: {datetime.now():%d/%m/%Y %H:%M}",
            f"Equipo: {platform.system()} {platform.release()} | Python {platform.python_version()} | SQLite {sqlite3.sqlite_version}",
            f"Facturas en la base de prueba: {total:,}".replace(",", "."),
            f"Carga de las facturas de prueba: {t_carga:.2f} s",
            f"Cada consulta se repite {args.repeticiones} veces. Límite RNF-02: menos de {LIMITE_S:.0f} s.",
            "",
            f"{'Consulta':<40}{'Resultados':>11}{'Mediana (s)':>13}{'Máximo (s)':>12}  Cumple",
            "-" * 86,
        ]
        todo_ok = True
        for nombre, filtros in consultas:
            n_res, t = medir(filtros, args.repeticiones)
            ok = max(t) < LIMITE_S
            todo_ok &= ok
            lineas.append(f"{nombre:<40}{n_res:>11}{statistics.median(t):>13.3f}{max(t):>12.3f}  {'Sí' if ok else 'NO'}")
        lineas += ["", "Resultado: " + ("CUMPLE el requisito RNF-02 en todas las consultas." if todo_ok else "NO cumple en alguna consulta.")]

    texto = "\n".join(lineas)
    print(texto)
    (AQUI / "resultado_pr04.txt").write_text(texto + "\n", encoding="utf-8")
    print("\nGuardado en resultado_pr04.txt")


if __name__ == "__main__":
    main()
