import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { SaleDetailPage } from './SaleDetailPage'
import { formatCurrency } from './format'

const BASE_URL = 'http://localhost:8000/api/v1'
const NON_BREAKING_SPACE = String.fromCharCode(0xa0)

function currencyText(value: string | number): string {
  return formatCurrency(value).split(NON_BREAKING_SPACE).join(' ')
}

const server = setupServer(
  http.get(`${BASE_URL}/business/info`, () =>
    HttpResponse.json({
      name: 'Celulares Neza',
      tax_id: '900123456-7',
      address: 'Calle 10 # 5-20',
      phone: '3001234567',
      email: null,
      receipt_footer: 'Gracias por su compra',
      direct_printing: false,
    }),
  ),
  http.get(`${BASE_URL}/sales/:id`, ({ params }) => {
    if (params.id === 'missing') {
      return HttpResponse.json({ detail: 'Sale not found.' }, { status: 404 })
    }

    return HttpResponse.json({
      id: params.id,
      customer: { id: 'customer-1', name: 'Juan Pérez' },
      location: { id: 'loc-1', name: 'Tienda Principal', type: 'store' },
      status: 'confirmed',
      sale_date: '2026-08-01T00:00:00Z',
      total_amount: '650.00',
      total_cost: '450.00',
      profit: '200.00',
      notes: 'Venta de contado.',
      lines: [
        {
          id: 'line-1',
          product: { id: 'prod-1', name: 'iPhone 13', sku: 'IPH-13' },
          quantity: 1,
          unit_price: '500.00',
          unit_cost: '350.00',
          subtotal: '500.00',
          imei: '123456789012345',
        },
        {
          id: 'line-2',
          product: { id: 'prod-2', name: 'Cable USB-C', sku: 'CBL-USBC' },
          quantity: 15,
          unit_price: '10.00',
          unit_cost: '6.67',
          subtotal: '150.00',
          imei: null,
        },
      ],
      created_at: '2026-08-01T00:00:00Z',
      updated_at: '2026-08-01T00:00:00Z',
    })
  }),
)

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
afterEach(() => server.resetHandlers())
afterAll(() => server.close())

function renderDetailPage(saleId: string) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[`/ventas/${saleId}`]}>
        <Routes>
          <Route path="/ventas/:saleId" element={<SaleDetailPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('SaleDetailPage', () => {
  it('renders sale header and all lines with real data', async () => {
    // The print-only receipt is portaled into <body>, outside `container`,
    // so page assertions are scoped to the page itself.
    const { container } = renderDetailPage('sale-1')
    const page = within(container)

    expect(
      await page.findByText('Venta a Juan Pérez'),
    ).toBeInTheDocument()
    expect(page.getByText(currencyText('650.00'))).toBeInTheDocument()
    expect(page.getByText(currencyText('200.00'))).toBeInTheDocument()
    expect(page.getByText('Venta de contado.')).toBeInTheDocument()
    expect(page.getByText('iPhone 13 (IPH-13)')).toBeInTheDocument()
    expect(page.getByText('123456789012345')).toBeInTheDocument()
    expect(page.getByText('Cable USB-C (CBL-USBC)')).toBeInTheDocument()
  })

  it('renders a print receipt with store data, lines, IMEI and total, but no cost or profit', async () => {
    renderDetailPage('sale-1')

    const receipt = within(await screen.findByTestId('sale-receipt'))

    expect(receipt.getByText('Celulares Neza')).toBeInTheDocument()
    expect(receipt.getByText('NIT: 900123456-7')).toBeInTheDocument()
    expect(receipt.getByText('Calle 10 # 5-20')).toBeInTheDocument()
    expect(receipt.getByText('Tel: 3001234567')).toBeInTheDocument()
    expect(receipt.getByText('COMPROBANTE DE VENTA')).toBeInTheDocument()
    expect(receipt.getByText('No. V-SALE1')).toBeInTheDocument()
    expect(receipt.getByText('Cliente: Juan Pérez')).toBeInTheDocument()
    expect(receipt.getByText('Sucursal: Tienda Principal')).toBeInTheDocument()
    expect(receipt.getByText('iPhone 13')).toBeInTheDocument()
    expect(receipt.getByText('IMEI: 123456789012345')).toBeInTheDocument()
    expect(receipt.getByText('Cable USB-C')).toBeInTheDocument()
    expect(receipt.getByText('Artículos').nextSibling).toHaveTextContent('16')
    expect(receipt.getByText('TOTAL').nextSibling).toHaveTextContent(
      currencyText('650.00'),
    )
    expect(receipt.getByText('Notas: Venta de contado.')).toBeInTheDocument()
    expect(receipt.getByText('Gracias por su compra')).toBeInTheDocument()
    expect(
      receipt.getByText('Este documento no es una factura electrónica de venta.'),
    ).toBeInTheDocument()

    // Internal figures never reach the customer's receipt.
    expect(receipt.queryByText(currencyText('450.00'))).not.toBeInTheDocument()
    expect(receipt.queryByText(currencyText('200.00'))).not.toBeInTheDocument()
    // Empty store fields (email: null) are simply not printed.
    expect(receipt.queryByText(/@/)).not.toBeInTheDocument()
  })

  it('opens the browser print dialog from "Imprimir comprobante"', async () => {
    const printSpy = vi.spyOn(window, 'print').mockImplementation(() => {})
    const user = userEvent.setup()
    renderDetailPage('sale-1')

    await screen.findByTestId('sale-receipt')
    const button = screen.getByRole('button', { name: 'Imprimir comprobante' })
    expect(button).toBeEnabled()

    await user.click(button)

    expect(printSpy).toHaveBeenCalledTimes(1)
    printSpy.mockRestore()
  })

  it('sends the receipt to the backend printer (no dialog) when direct printing is configured', async () => {
    let printedSaleId: string | null = null
    server.use(
      http.get(`${BASE_URL}/business/info`, () =>
        HttpResponse.json({
          name: 'Celulares Neza',
          tax_id: null,
          address: null,
          phone: null,
          email: null,
          receipt_footer: null,
          direct_printing: true,
        }),
      ),
      http.post(`${BASE_URL}/printing/sales/:id/receipt`, ({ params }) => {
        printedSaleId = params.id as string
        return new HttpResponse(null, { status: 204 })
      }),
    )
    const printSpy = vi.spyOn(window, 'print').mockImplementation(() => {})
    const user = userEvent.setup()
    renderDetailPage('sale-1')

    const button = await screen.findByRole('button', {
      name: 'Imprimir comprobante',
    })
    await vi.waitFor(() => expect(button).toBeEnabled())
    // The HTML receipt is only for the browser-dialog fallback.
    expect(screen.queryByTestId('sale-receipt')).not.toBeInTheDocument()

    await user.click(button)

    expect(
      await screen.findByText('Comprobante enviado a la impresora.'),
    ).toBeInTheDocument()
    expect(printedSaleId).toBe('sale-1')
    expect(printSpy).not.toHaveBeenCalled()
    printSpy.mockRestore()
  })

  it('explains in Spanish when the printer is unavailable', async () => {
    server.use(
      http.get(`${BASE_URL}/business/info`, () =>
        HttpResponse.json({
          name: 'Celulares Neza',
          tax_id: null,
          address: null,
          phone: null,
          email: null,
          receipt_footer: null,
          direct_printing: true,
        }),
      ),
      http.post(`${BASE_URL}/printing/sales/:id/receipt`, () =>
        HttpResponse.json(
          { detail: "Printer 'XPOS T86LR' is not installed on this computer." },
          { status: 503 },
        ),
      ),
    )
    const user = userEvent.setup()
    renderDetailPage('sale-1')

    const button = await screen.findByRole('button', {
      name: 'Imprimir comprobante',
    })
    await vi.waitFor(() => expect(button).toBeEnabled())
    await user.click(button)

    expect(
      await screen.findByText(
        'No se pudo imprimir: la impresora no está disponible. Revisa que esté encendida, conectada y con papel.',
      ),
    ).toBeInTheDocument()
  })

  it('keeps the print button disabled when store data cannot be loaded', async () => {
    server.use(
      http.get(`${BASE_URL}/business/info`, () =>
        HttpResponse.json({ detail: 'boom' }, { status: 500 }),
      ),
    )
    renderDetailPage('sale-1')

    expect(
      await screen.findByText(
        'No se pudieron cargar los datos del negocio para el comprobante.',
      ),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Imprimir comprobante' }),
    ).toBeDisabled()
    expect(screen.queryByTestId('sale-receipt')).not.toBeInTheDocument()
  })

  it('shows a not-found state on a 404 from the backend', async () => {
    renderDetailPage('missing')

    expect(await screen.findByText('Venta no encontrada')).toBeInTheDocument()
  })

  it('shows a 403 empty state without permission', async () => {
    server.use(
      http.get(`${BASE_URL}/sales/:id`, () =>
        HttpResponse.json(
          { detail: 'You do not have permission to perform this action.' },
          { status: 403 },
        ),
      ),
    )
    renderDetailPage('sale-1')

    expect(
      await screen.findByText('No tienes permiso para ver esta venta'),
    ).toBeInTheDocument()
  })
})
