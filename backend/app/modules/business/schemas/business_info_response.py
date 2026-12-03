from pydantic import BaseModel


class BusinessInfoResponse(BaseModel):
    name: str
    tax_id: str | None
    address: str | None
    phone: str | None
    email: str | None
    receipt_footer: str | None
    # True cuando hay una impresora configurada (BUSINESS__PRINTER_NAME):
    # el frontend imprime enviando el comprobante al backend en vez de
    # abrir la ventana de impresion del navegador.
    direct_printing: bool
