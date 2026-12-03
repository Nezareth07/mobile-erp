<#
.SYNOPSIS
  Instala la impresora termica de comprobantes (XPOS T86LR u otra POS80 por
  USB) usando el driver "Generic / Text Only" que ya trae Windows.

.DESCRIPTION
  No descarga nada. Busca el puerto USB de la impresora, instala el driver
  generico y crea la impresora con el nombre indicado. MobileERP le envia
  el comprobante en ESC/POS (modo RAW), asi que no necesita el driver del
  fabricante.

  Despues de ejecutarlo, en backend/.env debe quedar:
      BUSINESS__PRINTER_NAME=<el mismo nombre>
  y hay que reiniciar el backend.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\scripts\instalar-impresora.ps1

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\scripts\instalar-impresora.ps1 -Nombre "Caja 1" -Puerto USB002
#>
param(
    [string]$Nombre = "XPOS T86LR",
    # Si se omite, se usa el primer puerto USB de impresora que tenga Windows.
    [string]$Puerto
)

$ErrorActionPreference = "Stop"
$driver = "Generic / Text Only"

if (Get-Printer -Name $Nombre -ErrorAction SilentlyContinue) {
    Write-Host "La impresora '$Nombre' ya existe. No se cambio nada." -ForegroundColor Yellow
    Get-Printer -Name $Nombre | Select-Object Name, DriverName, PortName, PrinterStatus | Format-Table -AutoSize
    exit 0
}

if (-not $Puerto) {
    $usbPorts = @(Get-PrinterPort | Where-Object Name -like "USB*" | Sort-Object Name)
    if ($usbPorts.Count -eq 0) {
        Write-Host "No se encontro ningun puerto USB de impresora." -ForegroundColor Red
        Write-Host "Conecta la impresora por USB, enciendela y vuelve a ejecutar este script."
        exit 1
    }
    if ($usbPorts.Count -gt 1) {
        Write-Host "Hay varios puertos USB de impresora: $($usbPorts.Name -join ', ')" -ForegroundColor Yellow
        Write-Host "Se usara $($usbPorts[0].Name). Si no es el correcto, ejecuta de nuevo con -Puerto <nombre>."
    }
    $Puerto = $usbPorts[0].Name
}

Write-Host "Instalando driver '$driver' (incluido en Windows)..."
Add-PrinterDriver -Name $driver

Write-Host "Creando impresora '$Nombre' en el puerto $Puerto..."
Add-Printer -Name $Nombre -DriverName $driver -PortName $Puerto

Get-Printer -Name $Nombre | Select-Object Name, DriverName, PortName, PrinterStatus | Format-Table -AutoSize
Write-Host "Listo. Ahora pon BUSINESS__PRINTER_NAME=$Nombre en backend/.env y reinicia el backend." -ForegroundColor Green
