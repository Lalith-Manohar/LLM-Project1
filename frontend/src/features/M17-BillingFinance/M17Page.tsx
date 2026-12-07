// M17 Billing & Finance: manages immutable INR invoices, idempotent payment recording,
// credit notes, refunds, and financial reconciliation KPIs.
import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import {
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  ErrorState,
  Input,
  LoadingSpinner,
  Modal,
  PageHeader,
  Select,
  StatusBadge,
  Table,
  type TableColumn,
} from '@/components/shared'
import { useWorkspace } from '@/contexts/WorkspaceContext'
import { listProducts } from '@/features/M01-ProductManagement/services/m01Api'
import type { Product } from '@/features/M01-ProductManagement/types'
import { m03Api } from '@/features/M03-CustomerManagement/services/m03Api'
import type { Customer } from '@/features/M03-CustomerManagement/types'
import { listReturns } from '@/features/M16-ReturnIntelligence/services/m16Api'
import type { ReturnRecord } from '@/features/M16-ReturnIntelligence/types'
import {
  createCreditNote,
  createInvoice,
  createRefund,
  formatM17ApiError,
  getFinanceSettings,
  getInvoice,
  getReconciliation,
  listCreditNotes,
  listInvoices,
  listRefunds,
  recordPayment,
  updateFinanceSettings,
} from './services/m17Api'
import type {
  CreditNote,
  FinanceReconciliationResponse,
  Invoice,
  InvoicePaymentStatus,
  PaymentMethod,
  RefundRecord,
} from './types'

type M17Tab = 'invoices' | 'credit-notes' | 'refunds' | 'settings'

const ALLOWED_FINANCE_WORKSPACES = new Set(['store_manager', 'finance_staff'])

const PAYMENT_STATUS_BADGE: Record<
  InvoicePaymentStatus,
  { label: string; variant: 'success' | 'warning' | 'danger' | 'neutral' | 'info' }
> = {
  unpaid: { label: 'Unpaid', variant: 'danger' },
  partially_paid: { label: 'Partially Paid', variant: 'warning' },
  paid: { label: 'Paid', variant: 'success' },
  partially_credited: { label: 'Partially Credited', variant: 'info' },
  fully_credited: { label: 'Fully Credited', variant: 'neutral' },
  refunded: { label: 'Refunded', variant: 'neutral' },
}

function makeIdemKey(prefix: string): string {
  const rand =
    typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
  return `${prefix}-${rand}`
}

export function M17Page() {
  const { activeWorkspace } = useWorkspace()
  const hasAccess = ALLOWED_FINANCE_WORKSPACES.has(activeWorkspace)
  const isStoreManager = activeWorkspace === 'store_manager'

  const [activeTab, setActiveTab] = useState<M17Tab>('invoices')
  const [recon, setRecon] = useState<FinanceReconciliationResponse | null>(null)
  const [invoices, setInvoices] = useState<Invoice[]>([])
  const [invTotal, setInvTotal] = useState(0)
  const [invPage, setInvPage] = useState(1)
  const [invTotalPages, setInvTotalPages] = useState(0)

  const [creditNotes, setCreditNotes] = useState<CreditNote[]>([])
  const [refunds, setRefunds] = useState<RefundRecord[]>([])

  const [searchFilter, setSearchFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')

  const [customers, setCustomers] = useState<Customer[]>([])
  const [products, setProducts] = useState<Product[]>([])
  const [eligibleReturns, setEligibleReturns] = useState<ReturnRecord[]>([])

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  // Detail & Payment Modal
  const [detailInv, setDetailInv] = useState<Invoice | null>(null)
  const [payAmount, setPayAmount] = useState('')
  const [payMethod, setPayMethod] = useState<PaymentMethod>('bank_transfer')
  const [payRef, setPayRef] = useState('')
  const [payIdemKey, setPayIdemKey] = useState<string | null>(null)
  const [paySubmitting, setPaySubmitting] = useState(false)
  const [payError, setPayError] = useState<string | null>(null)
  const [paySuccess, setPaySuccess] = useState<string | null>(null)

  // Create Invoice Modal
  const [invModalOpen, setInvModalOpen] = useState(false)
  const [newCustomerId, setNewCustomerId] = useState('')
  const [newProductId, setNewProductId] = useState('')
  const [newQty, setNewQty] = useState('1')
  const [newUnitPrice, setNewUnitPrice] = useState('')
  const [invSubmitting, setInvSubmitting] = useState(false)
  const [invError, setInvError] = useState<string | null>(null)

  // Credit Note Modal
  const [cnModalOpen, setCnModalOpen] = useState(false)
  const [cnInvoiceId, setCnInvoiceId] = useState('')
  const [cnReturnId, setCnReturnId] = useState('')
  const [cnAmount, setCnAmount] = useState('')
  const [cnReason, setCnReason] = useState('')
  const [cnSubmitting, setCnSubmitting] = useState(false)
  const [cnError, setCnError] = useState<string | null>(null)

  // Refund Modal
  const [refModalOpen, setRefModalOpen] = useState(false)
  const [refCreditNoteId, setRefCreditNoteId] = useState('')
  const [refAmount, setRefAmount] = useState('')
  const [refMethod, setRefMethod] = useState<PaymentMethod>('bank_transfer')
  const [refIdemKey, setRefIdemKey] = useState<string | null>(null)
  const [refSubmitting, setRefSubmitting] = useState(false)
  const [refError, setRefError] = useState<string | null>(null)

  // Tax Settings
  const [taxRate, setTaxRate] = useState('0.00')
  const [taxSaving, setTaxSaving] = useState(false)
  const [taxError, setTaxError] = useState<string | null>(null)
  const [taxSuccess, setTaxSuccess] = useState<string | null>(null)

  const customerNameMap = useMemo(() => {
    const map = new Map<number, string>()
    for (const c of customers) map.set(c.id, c.customer_name)
    return map
  }, [customers])

  const loadReferenceData = useCallback(async () => {
    if (!hasAccess) return
    try {
      const [custRes, prodRes, retRes] = await Promise.all([
        m03Api.listCustomers({ page: 1, page_size: 100, is_active: true }, activeWorkspace),
        listProducts({ page: 1, page_size: 100, is_active: true }, activeWorkspace),
        listReturns({ page: 1, page_size: 100 }, activeWorkspace),
      ])
      setCustomers(custRes.items)
      setProducts(prodRes.items)
      setEligibleReturns(
        retRes.items.filter((r) => r.return_status === 'completed' && r.invoice_id !== null)
      )
    } catch {
      // Non-fatal
    }
  }, [hasAccess, activeWorkspace])

  const loadFinanceData = useCallback(async () => {
    if (!hasAccess) {
      setLoading(false)
      setError(null)
      return
    }
    if (dateFrom && dateTo && dateFrom > dateTo) {
      setError('Date From cannot be after Date To.')
      setLoading(false)
      return
    }
    setLoading(true)
    setError(null)
    try {
      const [reconRes, invRes, cnRes, refRes, setRes] = await Promise.all([
        getReconciliation({ date_from: dateFrom || undefined, date_to: dateTo || undefined }, activeWorkspace),
        listInvoices(
          {
            page: invPage,
            page_size: 25,
            search: searchFilter.trim() || undefined,
            payment_status: (statusFilter || undefined) as InvoicePaymentStatus | undefined,
            date_from: dateFrom || undefined,
            date_to: dateTo || undefined,
          },
          activeWorkspace
        ),
        listCreditNotes({ page: 1, page_size: 50 }, activeWorkspace),
        listRefunds({ page: 1, page_size: 50 }, activeWorkspace),
        getFinanceSettings(activeWorkspace),
      ])
      setRecon(reconRes)
      setInvoices(invRes.items)
      setInvTotal(invRes.total)
      setInvTotalPages(invRes.total_pages)
      setCreditNotes(cnRes.items)
      setRefunds(refRes.items)
      setTaxRate(setRes.default_tax_rate)
    } catch (err) {
      setError(formatM17ApiError(err).message)
    } finally {
      setLoading(false)
    }
  }, [hasAccess, invPage, searchFilter, statusFilter, dateFrom, dateTo, activeWorkspace])

  useEffect(() => {
    void loadReferenceData()
  }, [loadReferenceData])

  useEffect(() => {
    void loadFinanceData()
  }, [loadFinanceData])

  async function handleOpenInvoiceDetail(inv: Invoice) {
    setDetailInv(inv)
    setPayAmount('')
    setPayRef('')
    setPayIdemKey(null)
    setPayError(null)
    setPaySuccess(null)
    try {
      const fresh = await getInvoice(inv.id, activeWorkspace)
      setDetailInv(fresh)
    } catch {
      // Keep row snapshot if refresh fails
    }
  }

  async function handleCreateInvoice(e: FormEvent) {
    e.preventDefault()
    setInvError(null)
    const cid = Number(newCustomerId)
    const pid = Number(newProductId)
    const qtyNum = Number(newQty)
    if (!Number.isInteger(cid) || cid <= 0) {
      setInvError('Please select a customer.')
      return
    }
    if (!Number.isInteger(pid) || pid <= 0) {
      setInvError('Please select a product.')
      return
    }
    if (!Number.isFinite(qtyNum) || qtyNum <= 0) {
      setInvError('Quantity must be positive.')
      return
    }

    setInvSubmitting(true)
    try {
      await createInvoice(
        {
          customer_id: cid,
          items: [
            {
              product_id: pid,
              quantity: newQty.trim(),
              unit_price: newUnitPrice.trim() || null,
            },
          ],
        },
        activeWorkspace
      )
      setInvModalOpen(false)
      void loadFinanceData()
    } catch (err) {
      setInvError(formatM17ApiError(err).message)
    } finally {
      setInvSubmitting(false)
    }
  }

  async function handleRecordPayment(e: FormEvent) {
    e.preventDefault()
    if (!detailInv) return
    setPayError(null)
    setPaySuccess(null)
    const amtNum = Number(payAmount)
    if (!Number.isFinite(amtNum) || amtNum <= 0) {
      setPayError('Payment amount must be positive.')
      return
    }

    const activeKey = payIdemKey ?? makeIdemKey(`pay-${detailInv.id}`)
    if (!payIdemKey) setPayIdemKey(activeKey)

    setPaySubmitting(true)
    try {
      const recorded = await recordPayment(
        detailInv.id,
        {
          amount: payAmount.trim(),
          payment_method: payMethod,
          payment_reference: payRef.trim() || null,
          idempotency_key: activeKey,
        },
        activeWorkspace
      )
      setPaySuccess(`Payment ${recorded.currency_code} ${recorded.amount} recorded.`)
      setPayAmount('')
      setPayRef('')
      setPayIdemKey(null)
      const fresh = await getInvoice(detailInv.id, activeWorkspace)
      setDetailInv(fresh)
      void loadFinanceData()
    } catch (err) {
      setPayError(formatM17ApiError(err).message)
    } finally {
      setPaySubmitting(false)
    }
  }

  async function handleCreateCreditNote(e: FormEvent) {
    e.preventDefault()
    setCnError(null)
    const iid = Number(cnInvoiceId)
    if (!Number.isInteger(iid) || iid <= 0) {
      setCnError('Please select an invoice.')
      return
    }
    if (!cnReason.trim()) {
      setCnError('Reason is required.')
      return
    }
    const rid = cnReturnId ? Number(cnReturnId) : null
    if (!rid && (!cnAmount.trim() || Number(cnAmount) <= 0)) {
      setCnError('Provide a positive amount or select a completed M16 return.')
      return
    }

    setCnSubmitting(true)
    try {
      await createCreditNote(
        {
          invoice_id: iid,
          return_id: rid,
          amount: rid ? null : cnAmount.trim(),
          reason: cnReason.trim(),
        },
        activeWorkspace
      )
      setCnModalOpen(false)
      setCnReason('')
      setCnAmount('')
      setCnReturnId('')
      void loadFinanceData()
    } catch (err) {
      setCnError(formatM17ApiError(err).message)
    } finally {
      setCnSubmitting(false)
    }
  }

  async function handleCreateRefund(e: FormEvent) {
    e.preventDefault()
    setRefError(null)
    const cn = creditNotes.find((c) => String(c.id) === refCreditNoteId)
    if (!cn) {
      setRefError('Please select a credit note.')
      return
    }
    if (!refAmount.trim() || Number(refAmount) <= 0) {
      setRefError('Refund amount must be positive.')
      return
    }

    const activeKey = refIdemKey ?? makeIdemKey(`ref-${cn.id}`)
    if (!refIdemKey) setRefIdemKey(activeKey)

    setRefSubmitting(true)
    try {
      await createRefund(
        {
          invoice_id: cn.invoice_id,
          credit_note_id: cn.id,
          amount: refAmount.trim(),
          refund_method: refMethod,
          idempotency_key: activeKey,
        },
        activeWorkspace
      )
      setRefModalOpen(false)
      setRefAmount('')
      setRefIdemKey(null)
      void loadFinanceData()
    } catch (err) {
      setRefError(formatM17ApiError(err).message)
    } finally {
      setRefSubmitting(false)
    }
  }

  async function handleUpdateTaxSettings(e: FormEvent) {
    e.preventDefault()
    setTaxError(null)
    setTaxSuccess(null)
    const num = Number(taxRate)
    if (!Number.isFinite(num) || num < 0 || num > 100) {
      setTaxError('Default tax rate must be between 0.00 and 100.00.')
      return
    }
    setTaxSaving(true)
    try {
      const updated = await updateFinanceSettings({ default_tax_rate: taxRate.trim() }, activeWorkspace)
      setTaxRate(updated.default_tax_rate)
      setTaxSuccess('Default tax rate updated for future invoices.')
    } catch (err) {
      setTaxError(formatM17ApiError(err).message)
    } finally {
      setTaxSaving(false)
    }
  }

  const invoiceColumns: TableColumn<Invoice>[] = [
    {
      key: 'invoice_number',
      header: 'Invoice #',
      render: (row) => (
        <div>
          <div className="font-mono font-semibold">{row.invoice_number}</div>
          <div className="text-xs text-slate-500">{row.invoice_date}</div>
        </div>
      ),
    },
    {
      key: 'customer_id',
      header: 'Customer',
      render: (row) =>
        row.billing_snapshot?.customer_name ||
        customerNameMap.get(row.customer_id) ||
        `Customer #${row.customer_id}`,
    },
    {
      key: 'grand_total',
      header: 'Grand Total',
      render: (row) => (
        <span className="font-mono font-medium">
          {row.currency_code} {row.grand_total}
        </span>
      ),
    },
    {
      key: 'amount_paid',
      header: 'Paid',
      render: (row) => (
        <span className="font-mono">
          {row.currency_code} {row.amount_paid}
        </span>
      ),
    },
    {
      key: 'payment_status',
      header: 'Status',
      render: (row) => {
        const b = PAYMENT_STATUS_BADGE[row.payment_status]
        return <StatusBadge variant={b.variant}>{b.label}</StatusBadge>
      },
    },
    {
      key: 'actions',
      header: 'Actions',
      render: (row) => (
        <Button type="button" size="sm" variant="secondary" onClick={() => void handleOpenInvoiceDetail(row)}>
          View / Pay
        </Button>
      ),
    },
  ]

  if (!hasAccess) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="M17 — Billing & Finance"
          description="Immutable INR invoices, centralized tax configuration, payments, credit notes, and refunds."
        />
        <Card>
          <CardContent className="py-8 text-sm text-amber-800 dark:text-amber-200">
            Access restricted: switch to <strong>Store Manager (Admin)</strong> or{' '}
            <strong>Finance Staff</strong> to access Billing & Finance.
          </CardContent>
        </Card>
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="M17 — Billing & Finance"
        description="Immutable INR invoices, DDR-04 tax settings, payments, M16 return credit notes, and refunds."
        actions={
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              onClick={() => {
                setInvError(null)
                setNewCustomerId(customers[0] ? String(customers[0].id) : '')
                setNewProductId(products[0] ? String(products[0].id) : '')
                setNewQty('1')
                setNewUnitPrice('')
                setInvModalOpen(true)
              }}
            >
              + New Invoice
            </Button>
          </div>
        }
      />

      {recon && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          <Card>
            <CardContent className="pt-4">
              <div className="text-xs text-slate-500">Total Invoiced ({recon.currency_code})</div>
              <div className="font-mono text-xl font-semibold">{recon.total_invoiced}</div>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="pt-4">
              <div className="text-xs text-slate-500">Total Paid</div>
              <div className="font-mono text-xl font-semibold text-emerald-600">{recon.total_paid}</div>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="pt-4">
              <div className="text-xs text-slate-500">Total Credited</div>
              <div className="font-mono text-xl font-semibold text-indigo-600">{recon.total_credited}</div>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="pt-4">
              <div className="text-xs text-slate-500">Total Refunded</div>
              <div className="font-mono text-xl font-semibold text-rose-600">{recon.total_refunded}</div>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="pt-4">
              <div className="text-xs text-slate-500">Outstanding Collectible</div>
              <div className="font-mono text-xl font-semibold">{recon.outstanding_collectible_balance}</div>
            </CardContent>
          </Card>
        </div>
      )}

      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-2 dark:border-slate-800">
        <Button
          type="button"
          size="sm"
          variant={activeTab === 'invoices' ? 'primary' : 'secondary'}
          onClick={() => setActiveTab('invoices')}
        >
          Invoices ({invTotal})
        </Button>
        <Button
          type="button"
          size="sm"
          variant={activeTab === 'credit-notes' ? 'primary' : 'secondary'}
          onClick={() => setActiveTab('credit-notes')}
        >
          Credit Notes ({creditNotes.length})
        </Button>
        <Button
          type="button"
          size="sm"
          variant={activeTab === 'refunds' ? 'primary' : 'secondary'}
          onClick={() => setActiveTab('refunds')}
        >
          Refunds ({refunds.length})
        </Button>
        <Button
          type="button"
          size="sm"
          variant={activeTab === 'settings' ? 'primary' : 'secondary'}
          onClick={() => setActiveTab('settings')}
        >
          Tax Settings
        </Button>
      </div>

      {loading ? (
        <div className="flex justify-center py-10">
          <LoadingSpinner label="Loading finance records..." />
        </div>
      ) : error ? (
        <ErrorState message={error} onRetry={() => void loadFinanceData()} />
      ) : (
        <>
          {activeTab === 'invoices' && (
            <Card>
              <CardHeader>
                <CardTitle>Customer Invoices</CardTitle>
                <CardDescription>Search by invoice number or filter by status and date.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-5">
                  <Input
                    label="Search Invoice #"
                    aria-label="Search Invoice"
                    placeholder="INV-2026-..."
                    value={searchFilter}
                    onChange={(e) => {
                      setSearchFilter(e.target.value)
                      setInvPage(1)
                    }}
                  />
                  <Select
                    label="Status"
                    aria-label="Filter Payment Status"
                    value={statusFilter}
                    onChange={(e) => {
                      setStatusFilter(e.target.value)
                      setInvPage(1)
                    }}
                    options={[
                      { value: '', label: 'All Statuses' },
                      { value: 'unpaid', label: 'Unpaid' },
                      { value: 'partially_paid', label: 'Partially Paid' },
                      { value: 'paid', label: 'Paid' },
                      { value: 'partially_credited', label: 'Partially Credited' },
                      { value: 'fully_credited', label: 'Fully Credited' },
                      { value: 'refunded', label: 'Refunded' },
                    ]}
                  />
                  <Input
                    label="Date From"
                    type="date"
                    value={dateFrom}
                    onChange={(e) => {
                      setDateFrom(e.target.value)
                      setInvPage(1)
                    }}
                  />
                  <Input
                    label="Date To"
                    type="date"
                    value={dateTo}
                    onChange={(e) => {
                      setDateTo(e.target.value)
                      setInvPage(1)
                    }}
                  />
                  <div className="flex items-end">
                    <Button
                      type="button"
                      variant="secondary"
                      onClick={() => {
                        setSearchFilter('')
                        setStatusFilter('')
                        setDateFrom('')
                        setDateTo('')
                        setInvPage(1)
                      }}
                    >
                      Clear
                    </Button>
                  </div>
                </div>

                {invoices.length === 0 ? (
                  <EmptyState title="No invoices found" description="Create an invoice or adjust filters." />
                ) : (
                  <>
                    <Table columns={invoiceColumns} data={invoices} getRowKey={(r) => r.id} />
                    <div className="flex items-center justify-between text-xs text-slate-500">
                      <span>
                        Page {invPage} of {Math.max(1, invTotalPages)} ({invTotal} total)
                      </span>
                      <div className="flex gap-2">
                        <Button
                          type="button"
                          size="sm"
                          variant="secondary"
                          disabled={invPage <= 1}
                          onClick={() => setInvPage((p) => Math.max(1, p - 1))}
                        >
                          Previous
                        </Button>
                        <Button
                          type="button"
                          size="sm"
                          variant="secondary"
                          disabled={invPage >= invTotalPages}
                          onClick={() => setInvPage((p) => p + 1)}
                        >
                          Next
                        </Button>
                      </div>
                    </div>
                  </>
                )}
              </CardContent>
            </Card>
          )}

          {activeTab === 'credit-notes' && (
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <div>
                    <CardTitle>Credit Notes</CardTitle>
                    <CardDescription>Issued against invoices or completed M16 returns.</CardDescription>
                  </div>
                  <Button
                    type="button"
                    size="sm"
                    onClick={() => {
                      setCnError(null)
                      setCnInvoiceId(invoices[0] ? String(invoices[0].id) : '')
                      setCnModalOpen(true)
                    }}
                  >
                    + Issue Credit Note
                  </Button>
                </div>
              </CardHeader>
              <CardContent>
                {creditNotes.length === 0 ? (
                  <EmptyState title="No credit notes" description="Issue a credit note when needed." />
                ) : (
                  <div className="overflow-x-auto">
                    <table className="min-w-full divide-y divide-slate-200 text-xs dark:divide-slate-800">
                      <thead className="bg-slate-50 dark:bg-slate-900">
                        <tr>
                          <th className="px-3 py-2 text-left">Credit Note #</th>
                          <th className="px-3 py-2 text-left">Invoice</th>
                          <th className="px-3 py-2 text-left">Return</th>
                          <th className="px-3 py-2 text-right">Amount</th>
                          <th className="px-3 py-2 text-left">Reason</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                        {creditNotes.map((cn) => (
                          <tr key={cn.id}>
                            <td className="px-3 py-2 font-mono font-semibold">{cn.credit_note_number}</td>
                            <td className="px-3 py-2 font-mono">Invoice #{cn.invoice_id}</td>
                            <td className="px-3 py-2 font-mono">
                              {cn.return_id ? `Return #${cn.return_id}` : '—'}
                            </td>
                            <td className="px-3 py-2 text-right font-mono">
                              {cn.currency_code} {cn.amount}
                            </td>
                            <td className="px-3 py-2">{cn.reason}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </CardContent>
            </Card>
          )}

          {activeTab === 'refunds' && (
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <div>
                    <CardTitle>Refunds</CardTitle>
                    <CardDescription>Cash/bank disbursements bounded by issued credit notes.</CardDescription>
                  </div>
                  <Button
                    type="button"
                    size="sm"
                    onClick={() => {
                      setRefError(null)
                      setRefIdemKey(null)
                      setRefCreditNoteId(creditNotes[0] ? String(creditNotes[0].id) : '')
                      setRefModalOpen(true)
                    }}
                  >
                    + Record Refund
                  </Button>
                </div>
              </CardHeader>
              <CardContent>
                {refunds.length === 0 ? (
                  <EmptyState title="No refunds recorded" description="Record a refund against a credit note." />
                ) : (
                  <div className="overflow-x-auto">
                    <table className="min-w-full divide-y divide-slate-200 text-xs dark:divide-slate-800">
                      <thead className="bg-slate-50 dark:bg-slate-900">
                        <tr>
                          <th className="px-3 py-2 text-left">Refund #</th>
                          <th className="px-3 py-2 text-left">Credit Note</th>
                          <th className="px-3 py-2 text-left">Method</th>
                          <th className="px-3 py-2 text-right">Amount</th>
                          <th className="px-3 py-2 text-left">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                        {refunds.map((rf) => (
                          <tr key={rf.id}>
                            <td className="px-3 py-2 font-mono font-semibold">{rf.refund_number}</td>
                            <td className="px-3 py-2 font-mono">CN #{rf.credit_note_id}</td>
                            <td className="px-3 py-2">{rf.refund_method}</td>
                            <td className="px-3 py-2 text-right font-mono">
                              {rf.currency_code} {rf.amount}
                            </td>
                            <td className="px-3 py-2">
                              <StatusBadge variant="success">{rf.refund_status}</StatusBadge>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </CardContent>
            </Card>
          )}

          {activeTab === 'settings' && (
            <Card>
              <CardHeader>
                <CardTitle>DDR-04 Centralized Tax Settings</CardTitle>
                <CardDescription>
                  Updates apply to future invoices only; previously issued invoices preserve frozen tax values.
                </CardDescription>
              </CardHeader>
              <CardContent>
                {!isStoreManager && (
                  <div className="mb-4 rounded border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-200">
                    Read-only view: switch to <strong>Store Manager (Admin)</strong> to modify default tax rate.
                  </div>
                )}
                {taxError && (
                  <div className="mb-3 rounded border border-red-300 bg-red-50 p-2 text-sm text-red-800">
                    {taxError}
                  </div>
                )}
                {taxSuccess && (
                  <div className="mb-3 rounded border border-emerald-300 bg-emerald-50 p-2 text-sm text-emerald-800">
                    {taxSuccess}
                  </div>
                )}
                <form onSubmit={handleUpdateTaxSettings} className="flex flex-wrap items-end gap-3">
                  <Input
                    label="Default Tax Rate (%)"
                    aria-label="Default Tax Rate"
                    value={taxRate}
                    disabled={!isStoreManager || taxSaving}
                    onChange={(e) => setTaxRate(e.target.value)}
                  />
                  <Button type="submit" disabled={!isStoreManager || taxSaving}>
                    {taxSaving ? 'Saving...' : 'Save Tax Rate'}
                  </Button>
                </form>
              </CardContent>
            </Card>
          )}
        </>
      )}

      {/* Create Invoice Modal */}
      <Modal open={invModalOpen} onClose={() => setInvModalOpen(false)} title="Create INR Invoice">
        <form onSubmit={handleCreateInvoice} className="space-y-3">
          {invError && (
            <div className="rounded border border-red-300 bg-red-50 p-2 text-sm text-red-800">{invError}</div>
          )}
          <Select
            label="Customer"
            aria-label="Invoice Customer"
            value={newCustomerId}
            onChange={(e) => setNewCustomerId(e.target.value)}
            options={[
              { value: '', label: 'Select active customer...' },
              ...customers.map((c) => ({ value: String(c.id), label: `${c.customer_name} (#${c.id})` })),
            ]}
          />
          <Select
            label="Product"
            aria-label="Invoice Product"
            value={newProductId}
            onChange={(e) => setNewProductId(e.target.value)}
            options={[
              { value: '', label: 'Select product...' },
              ...products.map((p) => ({
                value: String(p.id),
                label: `${p.stock_code} — ${p.description} (INR ${p.current_unit_price})`,
              })),
            ]}
          />
          <div className="grid grid-cols-2 gap-3">
            <Input
              label="Quantity"
              aria-label="Invoice Quantity"
              value={newQty}
              onChange={(e) => setNewQty(e.target.value)}
            />
            <Input
              label="Unit Price (optional)"
              aria-label="Invoice Unit Price"
              placeholder="Catalog price"
              value={newUnitPrice}
              onChange={(e) => setNewUnitPrice(e.target.value)}
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setInvModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={invSubmitting}>
              {invSubmitting ? 'Creating...' : 'Create Invoice'}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Invoice Detail & Record Payment Modal */}
      <Modal
        open={detailInv !== null}
        onClose={() => setDetailInv(null)}
        title={detailInv ? `Invoice ${detailInv.invoice_number}` : 'Invoice Detail'}
      >
        {detailInv && (
          <div className="space-y-4 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-2 dark:border-slate-800">
              <div>
                <div>
                  <strong>{detailInv.billing_snapshot?.customer_name}</strong> | Date:{' '}
                  <span className="font-mono">{detailInv.invoice_date}</span>
                </div>
                <div className="text-slate-500">
                  {detailInv.billing_snapshot?.billing_address}, {detailInv.billing_snapshot?.city}
                </div>
              </div>
              <div className="flex items-center gap-2">
                <StatusBadge variant={PAYMENT_STATUS_BADGE[detailInv.payment_status].variant}>
                  {PAYMENT_STATUS_BADGE[detailInv.payment_status].label}
                </StatusBadge>
                <Button type="button" size="sm" variant="secondary" onClick={() => window.print()}>
                  Print
                </Button>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 dark:divide-slate-800">
                <thead className="bg-slate-50 dark:bg-slate-900">
                  <tr>
                    <th className="px-2 py-1.5 text-left">Item</th>
                    <th className="px-2 py-1.5 text-right">Qty</th>
                    <th className="px-2 py-1.5 text-right">Unit Price</th>
                    <th className="px-2 py-1.5 text-right">Total</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                  {detailInv.items.map((it) => (
                    <tr key={it.id}>
                      <td className="px-2 py-1.5">{it.description}</td>
                      <td className="px-2 py-1.5 text-right font-mono">{it.quantity}</td>
                      <td className="px-2 py-1.5 text-right font-mono">{it.unit_price}</td>
                      <td className="px-2 py-1.5 text-right font-mono">{it.line_total}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="grid grid-cols-4 gap-2 rounded bg-slate-50 p-2 font-mono dark:bg-slate-900">
              <div>Subtotal: {detailInv.subtotal}</div>
              <div>
                Tax ({detailInv.tax_rate}%): {detailInv.tax_amount}
              </div>
              <div>
                Grand Total: <strong>{detailInv.grand_total}</strong>
              </div>
              <div>
                Paid: <strong>{detailInv.amount_paid}</strong>
              </div>
            </div>

            <form onSubmit={handleRecordPayment} className="space-y-2 border-t border-slate-200 pt-3 dark:border-slate-800">
              <div className="font-semibold">Record Payment</div>
              {payError && (
                <div className="rounded border border-red-300 bg-red-50 p-2 text-red-800">{payError}</div>
              )}
              {paySuccess && (
                <div className="rounded border border-emerald-300 bg-emerald-50 p-2 text-emerald-800">
                  {paySuccess}
                </div>
              )}
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                <Input
                  label="Amount"
                  aria-label="Payment Amount"
                  value={payAmount}
                  onChange={(e) => {
                    setPayAmount(e.target.value)
                    setPayIdemKey(null)
                  }}
                />
                <Select
                  label="Method"
                  aria-label="Payment Method"
                  value={payMethod}
                  onChange={(e) => {
                    setPayMethod(e.target.value as PaymentMethod)
                    setPayIdemKey(null)
                  }}
                  options={[
                    { value: 'bank_transfer', label: 'Bank Transfer' },
                    { value: 'cash', label: 'Cash' },
                    { value: 'card_manual', label: 'Card (Manual)' },
                    { value: 'cheque', label: 'Cheque' },
                    { value: 'other', label: 'Other' },
                  ]}
                />
                <Input
                  label="Reference (optional)"
                  aria-label="Payment Reference"
                  value={payRef}
                  onChange={(e) => {
                    setPayRef(e.target.value)
                    setPayIdemKey(null)
                  }}
                />
              </div>
              <div className="flex justify-end">
                <Button type="submit" size="sm" disabled={paySubmitting}>
                  {paySubmitting ? 'Recording...' : 'Record Payment'}
                </Button>
              </div>
            </form>
          </div>
        )}
      </Modal>

      {/* Create Credit Note Modal */}
      <Modal open={cnModalOpen} onClose={() => setCnModalOpen(false)} title="Issue Credit Note">
        <form onSubmit={handleCreateCreditNote} className="space-y-3">
          {cnError && (
            <div className="rounded border border-red-300 bg-red-50 p-2 text-sm text-red-800">{cnError}</div>
          )}
          <Select
            label="Invoice"
            aria-label="Credit Note Invoice"
            value={cnInvoiceId}
            onChange={(e) => setCnInvoiceId(e.target.value)}
            options={[
              { value: '', label: 'Select invoice...' },
              ...invoices.map((i) => ({
                value: String(i.id),
                label: `${i.invoice_number} (${i.currency_code} ${i.grand_total})`,
              })),
            ]}
          />
          <Select
            label="Completed M16 Return (optional)"
            aria-label="Credit Note Return"
            value={cnReturnId}
            onChange={(e) => {
              const val = e.target.value
              setCnReturnId(val)
              const ret = eligibleReturns.find((r) => String(r.id) === val)
              if (ret) {
                if (ret.invoice_id) setCnInvoiceId(String(ret.invoice_id))
                setCnAmount(ret.total_refund_amount)
              }
            }}
            options={[
              { value: '', label: 'None (Manual Credit Note)' },
              ...eligibleReturns.map((r) => ({
                value: String(r.id),
                label: `${r.return_number} — Invoice #${r.invoice_id} (${r.currency_code} ${r.total_refund_amount})`,
              })),
            ]}
          />
          <Input
            label="Amount (INR)"
            aria-label="Credit Note Amount"
            disabled={Boolean(cnReturnId)}
            value={cnAmount}
            onChange={(e) => setCnAmount(e.target.value)}
          />
          <Input
            label="Reason"
            aria-label="Credit Note Reason"
            value={cnReason}
            onChange={(e) => setCnReason(e.target.value)}
          />
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setCnModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={cnSubmitting}>
              {cnSubmitting ? 'Issuing...' : 'Issue Credit Note'}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Record Refund Modal */}
      <Modal open={refModalOpen} onClose={() => setRefModalOpen(false)} title="Record Refund">
        <form onSubmit={handleCreateRefund} className="space-y-3">
          {refError && (
            <div className="rounded border border-red-300 bg-red-50 p-2 text-sm text-red-800">{refError}</div>
          )}
          <Select
            label="Credit Note"
            aria-label="Refund Credit Note"
            value={refCreditNoteId}
            onChange={(e) => {
              setRefCreditNoteId(e.target.value)
              setRefIdemKey(null)
            }}
            options={[
              { value: '', label: 'Select credit note...' },
              ...creditNotes.map((c) => ({
                value: String(c.id),
                label: `${c.credit_note_number} — Invoice #${c.invoice_id} (${c.currency_code} ${c.amount})`,
              })),
            ]}
          />
          <Input
            label="Refund Amount (INR)"
            aria-label="Refund Amount"
            value={refAmount}
            onChange={(e) => {
              setRefAmount(e.target.value)
              setRefIdemKey(null)
            }}
          />
          <Select
            label="Refund Method"
            aria-label="Refund Method"
            value={refMethod}
            onChange={(e) => {
              setRefMethod(e.target.value as PaymentMethod)
              setRefIdemKey(null)
            }}
            options={[
              { value: 'bank_transfer', label: 'Bank Transfer' },
              { value: 'cash', label: 'Cash' },
              { value: 'card_manual', label: 'Card (Manual)' },
              { value: 'cheque', label: 'Cheque' },
              { value: 'other', label: 'Other' },
            ]}
          />
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setRefModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={refSubmitting}>
              {refSubmitting ? 'Recording...' : 'Record Refund'}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
