import { useCallback, useEffect, useState } from 'react'
import { RefreshCw, Wallet } from 'lucide-react'
import './DriverPayments.css'

function formatRupees(value) {
  const amount = Number(value)
  if (!Number.isFinite(amount)) return '—'
  return amount.toLocaleString('en-IN', {
    style: 'currency',
    currency: 'INR',
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })
}

export default function DriverPayments({ accessToken }) {
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [expenseClaims, setExpenseClaims] = useState([])
  const [expenseError, setExpenseError] = useState('')

  const loadExpenseReimbursements = useCallback(async () => {
    if (!accessToken) return
    setExpenseError('')
    setLoading(true)
    try {
      const response = await fetch('/api/expenses/driver-my-claims/', { headers: { Accept: 'application/json', Authorization: `Bearer ${accessToken}` } })
      const data = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(typeof data === 'object' ? Object.values(data).flat().join(' ') : 'Unable to load reimbursement history.')
      setExpenseClaims(Array.isArray(data) ? data : data.results || [])
    } catch (err) { setExpenseError(err.message || 'Unable to load reimbursement history.') }
    finally { setLoading(false); setRefreshing(false) }
  }, [accessToken])

  useEffect(() => { void loadExpenseReimbursements() }, [loadExpenseReimbursements])
  const refreshReimbursements = () => { setRefreshing(true); void loadExpenseReimbursements() }

  const reimbursementTransactions = expenseClaims.flatMap(claim => (claim.reimbursement_history || []).map(record => ({ ...record, driverClaim: claim })))
    .sort((a, b) => String(b.payment_date || '').localeCompare(String(a.payment_date || '')))
  const totalReimbursed = reimbursementTransactions.reduce((sum, record) => sum + Number(record.amount || 0), 0)
  const totalApproved = expenseClaims.reduce((sum, claim) => sum + Number(claim.approved_amount || 0), 0)
  const reimbursementBalance = expenseClaims.reduce((sum, claim) => sum + Number(claim.balance_due || 0), 0)

  return (
    <main className="driver-payments-page">
      <header className="dp-heading">
        <div>
          <h1>My Payments</h1>
          <p>View approved expense reimbursements and payments recorded by your business owner.</p>
        </div>
        <button
          type="button"
          className="dp-refresh"
          onClick={refreshReimbursements}
          disabled={loading || refreshing}
        >
          <RefreshCw size={17} className={refreshing ? 'dp-spin' : ''} />
          {refreshing ? 'Refreshing…' : 'Refresh'}
        </button>
      </header>

      {loading && <section className="dp-panel dp-loading" aria-live="polite"><span className="dp-loader" /><p>Loading reimbursement history…</p></section>}

      <section className="dp-summary-panel dp-reimbursement-panel">
        <div className="dp-panel-title"><span className="dp-icon-wrap"><Wallet size={20} /></span><div><h2>Expense Reimbursements</h2><p>Payments your business owner recorded for approved expense claims.</p></div></div>
        {expenseError && <div className="dp-alert dp-alert-error" role="alert">{expenseError}</div>}
        <div className="dp-metrics">
          <article className="dp-metric dp-blue"><span className="dp-metric-label">Approved expenses</span><strong>{formatRupees(totalApproved)}</strong><p>Total approved amount</p></article>
          <article className="dp-metric dp-green"><span className="dp-metric-label">Reimbursements received</span><strong>{formatRupees(totalReimbursed)}</strong><p>Actual payments recorded by owner</p></article>
          <article className="dp-metric dp-amber"><span className="dp-metric-label">Pending reimbursement</span><strong>{formatRupees(reimbursementBalance)}</strong><p>Approved amount not yet reimbursed</p></article>
        </div>
        <div className="dp-reimbursement-history">
          <h3>Reimbursement payment history</h3>
          {reimbursementTransactions.length === 0 ? <p>No reimbursement payments have been recorded yet.</p> : <div className="dp-history-table-wrap"><table className="dp-history-table"><thead><tr><th>Payment date</th><th>Expense</th><th>Method</th><th>Reference</th><th>Amount</th></tr></thead><tbody>{reimbursementTransactions.map(record => {
            const expense = (record.driverClaim.items || []).find(item => String(item.id) === String(record.expense))
            return <tr key={record.id}><td>{record.payment_date || '—'}</td><td>{expense ? `${expense.category_display || expense.category}${expense.description ? ` · ${expense.description}` : ''}` : 'Expense claim'}</td><td>{record.payment_method || '—'}</td><td>{record.reference_note || '—'}</td><td>{formatRupees(record.amount)}</td></tr>
          })}</tbody></table></div>}
        </div>
      </section>
    </main>
  )
}
