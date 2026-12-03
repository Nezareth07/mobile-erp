import { createPortal } from 'react-dom'
import { formatCurrency, receiptNumber } from '../format'
import type { BusinessInfo, Sale } from '../types/sale'

// 80 mm thermal receipt (XPOS T86LR and similar: 72 mm printable width).
//
// Rendered through a portal straight into <body>, next to the app root,
// so the print stylesheet in index.css can hide the whole app with
// `body > :not(.sale-receipt-root)` and print only this node. Using
// display:none (instead of visibility) keeps the hidden app from taking
// up paper on a continuous roll. On screen the node is never shown.
//
// This is a sale receipt, NOT a DIAN electronic invoice -- the footer says
// so explicitly.

const dateTimeFormatter = new Intl.DateTimeFormat('es-CO', {
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
})

export interface SaleReceiptProps {
  sale: Sale
  business: BusinessInfo
}

export function SaleReceipt({ sale, business }: SaleReceiptProps) {
  const itemCount = sale.lines.reduce((sum, line) => sum + line.quantity, 0)

  return createPortal(
    <div className="sale-receipt-root" data-testid="sale-receipt">
      <div className="sale-receipt">
        <header className="receipt-center">
          <p className="receipt-title">{business.name}</p>
          {business.tax_id ? <p>NIT: {business.tax_id}</p> : null}
          {business.address ? <p>{business.address}</p> : null}
          {business.phone ? <p>Tel: {business.phone}</p> : null}
          {business.email ? <p>{business.email}</p> : null}
        </header>

        <hr />

        <p className="receipt-center receipt-strong">COMPROBANTE DE VENTA</p>
        <p className="receipt-center">No. {receiptNumber(sale.id)}</p>
        {sale.status === 'cancelled' ? (
          <p className="receipt-center receipt-strong">*** ANULADA ***</p>
        ) : null}

        <hr />

        <p>Fecha: {dateTimeFormatter.format(new Date(sale.sale_date))}</p>
        <p>Sucursal: {sale.location.name}</p>
        <p>Cliente: {sale.customer.name}</p>

        <hr />

        {sale.lines.map((line) => (
          <div key={line.id} className="receipt-line">
            <p className="receipt-strong">{line.product.name}</p>
            {line.imei ? <p>IMEI: {line.imei}</p> : null}
            <p className="receipt-row">
              <span>
                {line.quantity} x {formatCurrency(line.unit_price)}
              </span>
              <span>{formatCurrency(line.subtotal)}</span>
            </p>
          </div>
        ))}

        <hr />

        <p className="receipt-row">
          <span>Artículos</span>
          <span>{itemCount}</span>
        </p>
        <p className="receipt-row receipt-total">
          <span>TOTAL</span>
          <span>{formatCurrency(sale.total_amount)}</span>
        </p>

        {sale.notes ? (
          <>
            <hr />
            <p>Notas: {sale.notes}</p>
          </>
        ) : null}

        <hr />

        <footer className="receipt-center">
          {business.receipt_footer ? <p>{business.receipt_footer}</p> : null}
          <p className="receipt-small">
            Este documento no es una factura electrónica de venta.
          </p>
        </footer>
      </div>
    </div>,
    document.body,
  )
}
