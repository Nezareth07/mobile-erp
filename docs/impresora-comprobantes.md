# Impresora de comprobantes (80 mm)

Guía para dejar lista la impresora térmica en el PC de la tienda. Probada con
la **XPOS T86LR** (USB + LAN, 80 mm). Debería servir para cualquier impresora
"POS80" compatible con ESC/POS.

> El comprobante **no es una factura electrónica DIAN**: así lo dice al pie.

## Cómo imprime MobileERP

- En el detalle de una venta, el botón **"Imprimir comprobante"** le pide al
  backend que mande la tirilla **directo a la impresora**, en ESC/POS. Se
  imprime con un clic, **sin ventana de impresión**, y la impresora **corta el
  papel sola**.
- Por eso **no hace falta el driver del fabricante**: basta el driver
  **"Generic / Text Only"**, que ya trae Windows.
- El backend tiene que correr **en el mismo PC** donde está conectada la
  impresora.
- Si `BUSINESS__PRINTER_NAME` queda vacío, el botón abre la ventana de
  impresión del navegador. Sirve como alternativa para una impresora que sí
  tenga su driver instalado.

## Instalación (una sola vez por PC)

1. Conecta la impresora por **USB**, enciéndela y ponle papel. Windows la
   detecta sola como "Printer POS80 Printer USB" en un puerto `USB001` (o
   `USB002`…).
2. En PowerShell, desde la carpeta del proyecto:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\instalar-impresora.ps1
   ```

   Crea la impresora **"XPOS T86LR"** con el driver genérico. Si tiene otro
   nombre o hay varias impresoras USB:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\instalar-impresora.ps1 -Nombre "Caja 1" -Puerto USB002
   ```

3. En `backend/.env`, pon el **mismo nombre** y los datos del negocio:

   ```dotenv
   BUSINESS__NAME=Nombre de la tienda
   BUSINESS__TAX_ID=900123456-7
   BUSINESS__ADDRESS=Calle 10 # 5-20
   BUSINESS__PHONE=3001234567
   BUSINESS__EMAIL=
   BUSINESS__RECEIPT_FOOTER=Gracias por su compra
   BUSINESS__PRINTER_NAME=XPOS T86LR
   ```

4. Instala la dependencia de impresión, solo si el venv se creó antes de esta
   función:

   ```powershell
   .\backend\venv\Scripts\python.exe -m pip install pywin32
   ```

5. **Reinicia el backend.** El `.env` solo se lee al arrancar.
6. Abre una venta y pulsa **"Imprimir comprobante"**.

## Qué sale en la tirilla

Nombre del negocio, NIT, dirección, teléfono y correo; "COMPROBANTE DE VENTA"
con su número (`V-XXXXXXXX`); fecha y hora de Colombia; sucursal; cliente; cada
producto con cantidad, precio y subtotal (más el IMEI en celulares);
cantidad de artículos y el TOTAL; las notas; el mensaje final y el aviso de
que no es factura electrónica. **Nunca** imprime costo ni ganancia.

Ancho: 48 caracteres por línea (fuente A en papel de 80 mm). Juego de
caracteres: PC850, que tiene tildes, ñ y ¿¡.

## Problemas comunes

| Mensaje en pantalla | Qué revisar |
|---|---|
| "la impresora no está disponible" | Que esté encendida, con papel y conectada. Que el nombre en `BUSINESS__PRINTER_NAME` sea **exactamente** el de Windows: `Get-Printer` en PowerShell lo muestra. |
| "no hay una impresora configurada" | Falta `BUSINESS__PRINTER_NAME` en `backend/.env`, o no se reinició el backend. |
| Salen caracteres raros en vez de tildes | La impresora no acepta la tabla PC850. Revisa en su manual qué tabla trae y ajusta `_CODE_PAGE_PC850` en `backend/app/modules/printing/services/receipt_builder.py`. |
| No corta el papel | Algunos modelos no tienen cortador. El comprobante sale igual; córtalo a mano. |

Para quitar la impresora de Windows:

```powershell
Remove-Printer -Name "XPOS T86LR"
```

## Por red (LAN)

La T86LR también tiene puerto de red. Por ahora MobileERP imprime por USB
(impresora de Windows). Imprimir por red sin instalar nada en Windows (ESC/POS
por TCP, puerto 9100) quedó como mejora futura.
