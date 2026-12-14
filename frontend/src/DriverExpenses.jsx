import { useCallback, useEffect, useMemo, useState } from 'react'
import './DriverExpenses.css'

const API = '/api/expenses/'
const categories = [
  ['FUEL', 'Fuel'], ['TOLL', 'Toll'], ['FOOD', 'Food'], ['DRIVER_BATA', 'Driver Bata'],
  ['LOADING_UNLOADING', 'Loading / Unloading'], ['MAINTENANCE', 'Vehicle Repair'], ['PARKING', 'Parking'], ['OTHER', 'Miscellaneous'],
]
const methods = [['CASH', 'Cash'], ['UPI', 'UPI'], ['CARD', 'Card'], ['BANK_TRANSFER', 'Bank transfer'], ['OTHER', 'Other']]
const blankItem = () => ({ category: 'FUEL', amount: '', description: '' })
const money = value => `₹${Number(value || 0).toLocaleString('en-IN', { maximumFractionDigits: 2 })}`

export default function DriverExpenses({ accessToken }) {
  const [claims, setClaims] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [saving, setSaving] = useState(false)
  const [form, setForm] = useState({ trip: '', expense_date: new Date().toISOString().slice(0, 10), payment_method: 'CASH' })
  const [claimItems, setClaimItems] = useState([blankItem()])
  const headers = useMemo(() => ({ Authorization: `Bearer ${accessToken}`, Accept: 'application/json' }), [accessToken])

  const loadClaims = useCallback(async () => {
    setLoading(true); setError('')
    try {
      const response = await fetch(`${API}driver-my-claims/`, { headers })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Could not load claims.')
      setClaims(Array.isArray(data) ? data : data.results || [])
    } catch (e) { setError(e.message) } finally { setLoading(false) }
  }, [headers])
  useEffect(() => { void loadClaims() }, [loadClaims]) // eslint-disable-line react-hooks/set-state-in-effect

  const total = claimItems.reduce((sum, item) => sum + Number(item.amount || 0), 0)
  const updateItem = (index, key, value) => setClaimItems(old => old.map((item, i) => i === index ? { ...item, [key]: value } : item))

  async function submitClaim(event) {
    const formElement = event.currentTarget
    event.preventDefault()
    setSaving(true)
    setError('')
    setMessage('')
    const validItems = claimItems.filter(item => Number(item.amount) > 0)
    if (!validItems.length) { setError('Add at least one expense item with an amount greater than zero.'); setSaving(false); return }
    try {
      const body = new FormData()
      body.append('trip', form.trip); body.append('expense_date', form.expense_date)
      body.append('payment_method', form.payment_method); body.append('items', JSON.stringify(validItems))
      const receipt = event.currentTarget.elements.receipt.files[0]
      if (receipt) body.append('receipt', receipt)
      const response = await fetch(`${API}driver-submit-claim/`, { method: 'POST', headers: { Authorization: `Bearer ${accessToken}` }, body })
      const data = await response.json()
      if (!response.ok) throw new Error(typeof data === 'object' ? Object.values(data).flat().join(' ') : 'Claim submission failed.')
      setMessage(`Trip claim submitted. Claimed total: ${money(data.claimed_amount)}. It is awaiting owner review.`)
      setForm({ ...form, trip: '' })
      setClaimItems([blankItem()])
      formElement.reset()
      await loadClaims()
    } catch (e) { setError(e.message) } finally { setSaving(false) }
  }

  const statusCounts = status => claims.filter(claim => claim.status === status).length
  return <main className="driver-expenses">
    <header className="expense-heading"><div><h1>My Expenses</h1><p>Submit one claim for a trip, with multiple expense items.</p></div><button onClick={loadClaims} className="expense-refresh">Refresh</button></header>
    <div className="expense-stat-grid"><article><span>Total claims</span><strong>{claims.length}</strong></article><article><span>Pending</span><strong>{statusCounts('PENDING')}</strong></article><article><span>Approved</span><strong>{statusCounts('APPROVED')}</strong></article><article><span>Rejected</span><strong>{statusCounts('REJECTED')}</strong></article></div>
    {error && <p className="expense-alert error" role="alert">{error}</p>}{message && <p className="expense-alert success" role="status">{message}</p>}
    <section className="expense-panel"><h2>Trip Expense Reimbursement</h2><p className="expense-help">Submit expenses incurred during a trip for review and reimbursement. Multiple expense entries can be submitted for approval by the vehicle owner. Supporting receipts may be attached.</p>
      <form className="expense-form" onSubmit={submitClaim}>
        <label className="expense-wide">Trip ID<input required value={form.trip} onChange={e => setForm({ ...form, trip: e.target.value })} placeholder="Trip UUID" /></label>
        <label>Expense date<input required type="date" max={new Date().toISOString().slice(0, 10)} value={form.expense_date} onChange={e => setForm({ ...form, expense_date: e.target.value })} /></label>
        <label>Payment method<select value={form.payment_method} onChange={e => setForm({ ...form, payment_method: e.target.value })}>{methods.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <div className="expense-line-items expense-wide"><div className="expense-line-heading"><h3>Expense items</h3><button type="button" className="expense-add-line" onClick={() => setClaimItems(old => [...old, blankItem()])}>+ Add item</button></div>
          {claimItems.map((item, index) => <div className="expense-line" key={index}><label>Category<select value={item.category} onChange={e => updateItem(index, 'category', e.target.value)}>{categories.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label><label>Amount (₹)<input required type="number" min="0.01" step="0.01" value={item.amount} onChange={e => updateItem(index, 'amount', e.target.value)} /></label><label>Description<input value={item.description} onChange={e => updateItem(index, 'description', e.target.value)} placeholder="Optional details" /></label>{claimItems.length > 1 && <button type="button" className="expense-remove-line" onClick={() => setClaimItems(old => old.filter((_, i) => i !== index))} aria-label={`Remove item ${index + 1}`}>Remove</button>}</div>)}
          <div className="expense-claim-total"><span>Claim total</span><strong>{money(total)}</strong></div>
        </div>
        <label className="expense-wide">Receipt (optional: PDF or image; you may attach a photo)<input name="receipt" type="file" accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png" /></label>
        <button className="expense-submit" disabled={saving}>{saving ? 'Submitting…' : 'Submit Reimbursement claim'}</button>
      </form>
    </section>
    <section className="expense-panel"><h2>Claim history</h2>{loading ? <p>Loading claims…</p> : claims.length === 0 ? <p>No expense claims yet.</p> : claims.map(claim => <div className="expense-trip-group" key={claim.id}>
      <h3><span>Trip: {claim.trip_label || claim.trip} · {claim.expense_date}</span><span className={`expense-status ${String(claim.status).toLowerCase()}`}>{claim.status}</span></h3>
      <div className="expense-help">Claimed {money(claim.claimed_amount)} · Approved {money(claim.approved_amount)} · Reimbursed {money(claim.reimbursed_amount)} · Balance due {money(claim.balance_due)}</div>
      <div className="expense-table-wrap"><table className="expense-table"><thead><tr><th>Category</th><th>Description</th><th>Amount</th><th>Item status</th><th>Review note</th></tr></thead><tbody>{(claim.items || []).map(item => <tr key={item.id}><td>{item.category_display || item.category}</td><td>{item.description || '—'}</td><td>{money(item.amount)}</td><td>{item.status_display || item.status}</td><td>{item.rejection_reason || '—'}</td></tr>)}</tbody></table></div>
    </div>)}</section>
  </main>
}
