"""Envia bytes crudos (ESC/POS) a una impresora instalada en Windows.

Funciona con el driver "Generic / Text Only" que trae Windows: el trabajo
se manda con tipo de datos RAW, asi que los bytes llegan intactos a la
impresora y ella interpreta los comandos ESC/POS (negrita, tamano, corte).

`pywin32` solo existe en Windows; se importa de forma diferida para que el
resto de la app (y los tests) funcionen igual en otros sistemas.
"""
import os
import site
import sys

from app.core.exceptions import ServiceUnavailableException


def _import_win32print():
    """pywin32 registra sus carpetas (win32, win32/lib) y sus DLL con el
    archivo `pywin32.pth` de site-packages. Cuando uvicorn corre con
    --reload en un venv de Windows, el proceso hijo arranca con el Python
    base: ve site-packages del venv pero NO procesa sus .pth, y el import
    falla con "No module named 'win32print'". Si pasa, se procesa ese .pth
    a mano con site.addsitedir y se reintenta."""
    try:
        import win32print

        return win32print
    except ImportError:
        for path in list(sys.path):
            if os.path.isfile(os.path.join(path, "pywin32.pth")):
                site.addsitedir(path)

        import win32print

        return win32print


def send_raw(printer_name: str, data: bytes, job_name: str) -> None:
    try:
        win32print = _import_win32print()
    except ImportError as exc:
        raise ServiceUnavailableException(
            "Direct printing is only available on Windows with pywin32 "
            f"installed ({exc})."
        ) from exc

    installed = {
        printer[2]
        for printer in win32print.EnumPrinters(
            win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
        )
    }
    if printer_name not in installed:
        raise ServiceUnavailableException(
            f"Printer '{printer_name}' is not installed on this computer."
        )

    try:
        handle = win32print.OpenPrinter(printer_name)
        try:
            win32print.StartDocPrinter(handle, 1, (job_name, None, "RAW"))
            try:
                win32print.StartPagePrinter(handle)
                win32print.WritePrinter(handle, data)
                win32print.EndPagePrinter(handle)
            finally:
                win32print.EndDocPrinter(handle)
        finally:
            win32print.ClosePrinter(handle)
    except win32print.error as exc:  # pywintypes.error
        raise ServiceUnavailableException(
            f"Could not print to '{printer_name}': {exc.strerror}"
        ) from exc
