import { Link, useParams } from 'react-router-dom'
import { isAxiosError } from 'axios'
import { ArrowLeft, Printer } from 'lucide-react'
import { PageHeader } from '../../components/layout/PageHeader'
import { Badge } from '../../components/ui/Badge'
import type { BadgeVariant } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { Table } from '../../components/ui/Table'
import type { TableColumn } from '../../components/ui/Table'
import { Skeleton } from '../../components/ui/Skeleton'
import { EmptyState } from '../../components/feedback/EmptyState'
import { SaleReceipt } from './components/SaleReceipt'
import {
  useBusinessInfoQuery,
  usePrintSaleReceipt,
  useSaleQuery,
} from './hooks/useSales'
import { extractErrorDetail, isForbidden, isNotFound } from './errors'
import { formatCurrency, formatDate, receiptNumber } from './format'
import type { SaleLine, SaleStatus } from './types/sale'

const STATUS_LABELS: Record<SaleStatus, string> = {
  confirmed: 'Confirmada',
  cancelled: 'Cancelada',
}

function statusVariant(status: SaleStatus): BadgeVariant {
  return status === 'confirmed' ? 'success' : 'danger'
}

// The backend reports printer problems in English for logs/Swagger; the
// shop staff get a Spanish message with what to check.
function printErrorMessage(error: unknown): string {
  const status = isAxiosError(error) ? error.response?.status : undefined

  if (status === 503) {
    return 'No se pudo imprimir: la impresora no está disponible. Revisa que esté encendida, conectada y con papel.'
  }
  if (status === 400) {
    return 'No se pudo imprimir: no hay una impresora configurada en el sistema.'
  }
  return extractErrorDetail(error, 'No se pudo imprimir el comprobante.')
}

export function SaleDetailPage() {
  const { saleId } = useParams<{ saleId: string }>()
  const id = saleId ?? ''

  const saleQuery = useSaleQuery(id)
  const sale = saleQuery.data

  const businessQuery = useBusinessInfoQuery()
  const business = businessQuery.data
  const printMutation = usePrintSaleReceipt()
  const canPrint = Boolean(sale && business) && !printMutation.isPending

  // With a receipt printer configured on the backend, the receipt is sent
  // straight to it (ESC/POS, auto-cut, no dialog). Otherwise fall back to
  // the browser print dialog with the 80 mm HTML receipt below.
  function handlePrint() {
    if (!sale || !business) return

    if (business.direct_printing) {
      printMutation.mutate(sale.id)
    } else {
      window.print()
    }
  }

  const forbidden = isForbidden(saleQuery.error)
  const notFound = isNotFound(saleQuery.error)

  const columns: TableColumn<SaleLine>[] = [
    {
      key: 'product',
      header: 'Producto',
      render: (row) => `${row.product.name} (${row.product.sku})`,
    },
    { key: 'quantity', header: 'Cantidad', render: (row) => String(row.quantity) },
    {
      key: 'unit_price',
      header: 'Precio unitario',
      render: (row) => formatCurrency(row.unit_price),
    },
    {
      key: 'subtotal',
      header: 'Subtotal',
      render: (row) => formatCurrency(row.subtotal),
    },
    {
      key: 'imei',
      header: 'IMEI',
      render: (row) => row.imei ?? '—',
    },
  ]

  return (
    <>
      <Link
        to="/ventas"
        className="inline-flex items-center gap-1 text-sm text-ink-muted hover:text-ink"
      >
        <ArrowLeft size={16} aria-hidden="true" />
        Volver a Ventas
      </Link>

      <PageHeader
        className="mt-2"
        title={sale ? `Venta a ${sale.customer.name}` : 'Detalle de venta'}
        description={
          sale
            ? `${receiptNumber(sale.id)} · ${formatDate(sale.sale_date)}`
            : undefined
        }
        actions={
          sale ? (
            <Button
              type="button"
              variant="secondary"
              disabled={!canPrint}
              onClick={handlePrint}
            >
              <Printer size={16} aria-hidden="true" />
              {printMutation.isPending ? 'Imprimiendo…' : 'Imprimir comprobante'}
            </Button>
          ) : undefined
        }
      />

      {sale && business && !business.direct_printing ? (
        <SaleReceipt sale={sale} business={business} />
      ) : null}

      {printMutation.isSuccess ? (
        <p role="status" className="mt-2 text-sm text-success">
          Comprobante enviado a la impresora.
        </p>
      ) : null}

      {printMutation.isError ? (
        <p role="alert" className="mt-2 text-sm text-danger">
          {printErrorMessage(printMutation.error)}
        </p>
      ) : null}

      {sale && businessQuery.isError ? (
        <p role="alert" className="mt-2 text-sm text-danger">
          No se pudieron cargar los datos del negocio para el comprobante.
        </p>
      ) : null}

      <div className="mt-4">
        {saleQuery.isPending ? (
          <Skeleton className="h-32 w-full" />
        ) : forbidden ? (
          <EmptyState
            title="No tienes permiso para ver esta venta"
            description="Contacta a un administrador si crees que esto es un error."
          />
        ) : notFound ? (
          <EmptyState title="Venta no encontrada" />
        ) : saleQuery.isError ? (
          <EmptyState title="No se pudo cargar la venta" />
        ) : sale ? (
          <>
            <Card className="p-5">
              <div className="flex flex-wrap items-center gap-6">
                <div>
                  <p className="text-xs font-medium text-ink-muted">Estado</p>
                  <Badge variant={statusVariant(sale.status)}>
                    {STATUS_LABELS[sale.status]}
                  </Badge>
                </div>
                <div>
                  <p className="text-xs font-medium text-ink-muted">Ubicación</p>
                  <p className="text-sm text-ink">{sale.location.name}</p>
                </div>
                <div>
                  <p className="text-xs font-medium text-ink-muted">Total</p>
                  <p className="text-lg font-semibold text-ink">
                    {formatCurrency(sale.total_amount)}
                  </p>
                </div>
                <div>
                  <p className="text-xs font-medium text-ink-muted">Utilidad</p>
                  <p className="text-lg font-semibold text-ink">
                    {formatCurrency(sale.profit)}
                  </p>
                </div>
              </div>
              {sale.notes ? (
                <p className="mt-4 text-sm text-ink-muted">{sale.notes}</p>
              ) : null}
            </Card>

            <Card className="mt-4 p-5">
              <h2 className="text-sm font-semibold text-ink">Líneas</h2>
              <div className="mt-3">
                <Table
                  columns={columns}
                  rows={sale.lines}
                  rowKey={(row) => row.id}
                />
              </div>
            </Card>
          </>
        ) : null}
      </div>
    </>
  )
}
