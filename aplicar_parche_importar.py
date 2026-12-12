"""Parche de la importación de Excel (se puede ejecutar varias veces sin problema):
  1. Busca los encabezados en las primeras 10 filas (la hoja semanal tiene un título encima) y lee todas las hojas.
  2. Al importar la hoja semanal, omite los registros que ya existen (mismo sitio, fecha, ingreso y gastos),
     para que importar el mismo Excel dos veces no duplique las cuentas.

Uso (en la carpeta del proyecto, donde está facturas.py):
    python aplicar_parche_importar.py
Guarda una copia de seguridad en facturas.py.bak antes de modificar.
"""
from pathlib import Path
import shutil, sys

ARCHIVO = Path("facturas.py")
texto = ARCHIVO.read_text(encoding="utf-8")
original = texto
cambios = []

# ---- Parte 1: encabezados en las primeras filas y todas las hojas ----
INICIO = "    wb = openpyxl.load_workbook(ruta, data_only=True)\n    ws = wb.active"
FIN = "def _norm(value):"
NUEVO = '''    wb = openpyxl.load_workbook(ruta, data_only=True)
    total = {"ok": 0, "errores": [], "modo": None, "usuario": usuario["usuario"], "omitidas": 0}
    for ws in wb.worksheets:
        filas = list(ws.iter_rows(values_only=True))
        hallado = _buscar_encabezados(filas)
        if hallado is None:
            continue
        inicio, headers = hallado
        filas = filas[inicio:]
        if _es_hoja_facturas(headers):
            res = _importar_facturas_excel(filas, headers, usuario)
        else:
            res = _importar_cuentas_excel(filas, usuario)
        total["ok"] += res["ok"]
        total["errores"] += res["errores"]
        total["omitidas"] += res.get("omitidas", 0)
        total["modo"] = res["modo"]
    if total["modo"] is None:
        raise ValueError(
            "No reconozco el Excel. Para facturas use columnas: tipo, numero, fecha, nit, razon social, categoria, valor. "
            "Para la hoja semanal: FECHAS, INGRESO, GASTOS."
        )
    if total["omitidas"]:
        total["errores"].append(f"Omitidos por ya existir: {total['omitidas']}")
    return total


def _buscar_encabezados(filas, max_filas=10):
    """Busca la fila de encabezados en las primeras filas (puede haber un título encima)."""
    for i, fila in enumerate(filas[:max_filas]):
        headers = [_norm(c) for c in fila]
        if _es_hoja_facturas(headers) or _es_hoja_semanal(headers):
            return i, headers
    return None


'''
if "_buscar_encabezados" not in texto:
    i = texto.find(INICIO)
elif '"omitidas": 0' not in texto:
    i = texto.find("    wb = openpyxl.load_workbook(ruta, data_only=True)")
else:
    i = None
if i is not None:
    j = texto.find(FIN, i)
    if i < 0 or j < 0:
        sys.exit("No encontré el bloque de importar_excel en facturas.py; no se cambió nada.")
    texto = texto[:i] + NUEVO + texto[j:]
    cambios.append("encabezados en las primeras filas y todas las hojas")

# ---- Parte 2: no duplicar cuentas ya importadas ----
if "existe = conn.execute" not in texto:
    a = '    sitio = "galeras"\n    ok = 0\n    with db() as conn:'
    b = '            guardar_cuenta(\n                conn,\n                {\n                    "sitio": sitio,'
    c = '    return {"ok": ok, "errores": [], "modo": "cuentas semanales", "usuario": usuario["usuario"]}'
    if texto.count(a) != 1 or texto.count(b) != 1 or texto.count(c) != 1:
        sys.exit("No encontré el bloque de la hoja semanal en facturas.py; no se cambió nada.")
    texto = texto.replace(a, '    sitio = "galeras"\n    ok = 0\n    omitidas = 0\n    with db() as conn:')
    texto = texto.replace(
        b,
        '            existe = conn.execute(\n'
        '                "SELECT 1 FROM cuentas WHERE sitio = ? AND fecha = ? AND ingreso = ? AND gastos = ?",\n'
        '                (sitio, fecha, ingreso, gastos),\n'
        '            ).fetchone()\n'
        '            if existe:\n'
        '                omitidas += 1\n'
        '                continue\n' + b,
    )
    texto = texto.replace(
        c,
        '    return {"ok": ok, "errores": [], "modo": "cuentas semanales", "usuario": usuario["usuario"], "omitidas": omitidas}',
    )
    cambios.append("omitir cuentas que ya existen")

if not cambios:
    sys.exit("El parche ya estaba aplicado. No se cambió nada.")
shutil.copy(ARCHIVO, "facturas.py.bak")
ARCHIVO.write_text(texto, encoding="utf-8")
print("Parche aplicado:", "; ".join(cambios))
print("Copia anterior: facturas.py.bak")
