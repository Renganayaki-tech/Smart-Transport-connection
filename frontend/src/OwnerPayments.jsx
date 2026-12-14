import { useCallback, useEffect, useMemo, useState } from 'react'
import './OwnerPayments.css'

const TRIPS_API = '/api/trips/'
const FINANCIALS_API = '/api/financials/'
const paymentMethods = [
  ['CASH', 'Cash'], ['UPI', 'UPI'], ['BANK_TRANSFER', 'Bank transfer'],
  ['CHEQUE', 'Cheque'], ['OTHER', 'Other'],
]
const recipientTypes = [['BUSINESS', 'Business'], ['DRIVER', 'Driver'], ['OTHER', 'Other']]
const money = value => value == null ? '—' : Number(value).toLocaleString('en-IN', {
  style: 'currency', currency: 'INR', maximumFractionDigits: 2,
})
const asList = data => Array.isArray(data) ? data : data?.results || data?.trips || []

async function apiRequest(url, token, options = {}) {
  const response = await fetch(url, {
    ...options,
    headers: {
      Accept: 'application/json',
      Authorization: `Bearer ${token}`,
      ...(options.body ? { 'Content-Type': 'application/json' } : {}),
      ...options.headers,
    },
  })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    const message = typeof data === 'object'
      ? Object.values(data).flat().join(' ')
      : 'Request failed.'
    throw new Error(message || `Request failed (${response.status}).`)
  }
  return data
}

export default function OwnerPayments({ accessToken }) {
  const [trips, setTrips] = useState([])
  const [selectedTrip, setSelectedTrip] = useState('')
  const [summary, setSummary] = useState(null)
  const [loadingTrips, setLoadingTrips] = useState(true)
  const [loadingSummary, setLoadingSummary] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [expenseClaims, setExpenseClaims] = useState([])
  const [expenseLoading, setExpenseLoading] = useState(true)
  const [expenseSaving, setExpenseSaving] = useState(false)
  const [selectedDriver, setSelectedDriver] = useState('')
  const [reimbursementForm, setReimbursementForm] = useState({ amount: '', payment_date: new Date().toISOString().slice(0, 10), payment_method: 'CASH', reference_note: '' })
  const [form, setForm] = useState({
    amount: '', payment_date: new Date().toISOString().slice(0, 10),
    payment_method: 'CASH', payer_name: '', payer_contact: '',
    recipient_type: 'BUSINESS', recipient_driver: '', recipient_name: '',
    received_on_behalf_of_business: false, reference: '', notes: '',
  })

  const trip = useMemo(() => trips.find(item => String(item.id) === selectedTrip), [trips, selectedTrip])

  const loadTrips = useCallback(async () => {
    setLoadingTrips(true); setError('')
    try {
      const data = await apiRequest(TRIPS_API, accessToken)
      const items = asList(data)
      setTrips(items)
      if (!selectedTrip && items.length) setSelectedTrip(String(items[0].id))
    } catch (e) { setError(e.message) }
    finally { setLoadingTrips(false) }
  }, [accessToken, selectedTrip])

  const loadSummary = useCallback(async () => {
    if (!selectedTrip) { setSummary(null); return }
    setLoadingSummary(true); setError('')
    try {
      const data = await apiRequest(`${FINANCIALS_API}trips/${selectedTrip}/summary/`, accessToken)
      setSummary(data)
    } catch (e) { setSummary(null); setError(e.message) }
    finally { setLoadingSummary(false) }
  }, [accessToken, selectedTrip])

  useEffect(() => { void loadTrips() }, [loadTrips])
  useEffect(() => { void loadSummary() }, [loadSummary])

  const loadExpenseClaims = useCallback(async () => {
    setExpenseLoading(true)
    try {
      const data = await apiRequest('/api/expenses/claims/', accessToken)
      setExpenseClaims(asList(data))
    } catch (e) { setError(e.message) }
    finally { setExpenseLoading(false) }
  }, [accessToken])

  useEffect(() => { void loadExpenseClaims() }, [loadExpenseClaims])

  const driverReimbursementSummaries = useMemo(() => {
    const drivers = new Map()
    for (const claim of expenseClaims) {
      const driverId = String(claim.submitted_by || '')
      if (!driverId) continue
      const approvedItems = (claim.items || []).filter(item => item.status === 'APPROVED' && item.paid_by === 'DRIVER')
      if (!approvedItems.length) continue
      if (!drivers.has(driverId)) drivers.set(driverId, {
        id: driverId, name: claim.driver_name || 'Driver', approved: 0, reimbursed: 0, outstandingItems: [],
      })
      const driver = drivers.get(driverId)
      for (const item of approvedItems) {
        const reimbursed = (claim.reimbursement_history || [])
          .filter(record => String(record.expense) === String(item.id))
          .reduce((sum, record) => sum + Number(record.amount || 0), 0)
        const balance = Math.max(0, Number(item.amount || 0) - reimbursed)
        driver.approved += Number(item.amount || 0)
        driver.reimbursed += reimbursed
        if (balance > 0) driver.outstandingItems.push({ claim, item, balance })
      }
    }
    return [...drivers.values()].map(driver => ({ ...driver, balance: driver.outstandingItems.reduce((sum, entry) => sum + entry.balance, 0) }))
      .filter(driver => driver.balance > 0)
      .sort((a, b) => a.name.localeCompare(b.name))
  }, [expenseClaims])

  const selectedDriverSummary = driverReimbursementSummaries.find(driver => String(driver.id) === selectedDriver)

  async function recordReimbursement(event) {
    event.preventDefault()
    if (!selectedDriverSummary) { setError('Select a driver with an approved reimbursement balance.'); return }
    const totalAmount = Number(reimbursementForm.amount)
    if (!(totalAmount > 0) || totalAmount > selectedDriverSummary.balance) {
      setError(`Enter an amount greater than ₹0 and no more than ${money(selectedDriverSummary.balance)}.`)
      return
    }
    setExpenseSaving(true); setError(''); setMessage('')
    try {
      // Allocate the driver's total payment across their approved expense balances.
      // The backend's existing per-expense endpoint enforces approval and balance limits.
      let remaining = Math.round(totalAmount * 100) / 100
      for (const entry of selectedDriverSummary.outstandingItems) {
        if (remaining <= 0) break
        const portion = Math.min(remaining, Math.round(entry.balance * 100) / 100)
        if (portion <= 0) continue
        await apiRequest(`/api/expenses/${entry.item.id}/reimbursements/`, accessToken, {
          method: 'POST', body: JSON.stringify({
            amount: portion.toFixed(2), payment_date: reimbursementForm.payment_date,
            payment_method: reimbursementForm.payment_method, reference_note: reimbursementForm.reference_note,
          }),
        })
        remaining = Math.round((remaining - portion) * 100) / 100
      }
      setMessage(`Driver-wise reimbursement recorded (${money(totalAmount)} for ${selectedDriverSummary.name}).`)
      setReimbursementForm(current => ({ ...current, amount: '', reference_note: '' }))
      await loadExpenseClaims()
    } catch (e) {
      setError(`${e.message} If some allocations were already recorded, refresh the page to see the updated balance.`)
      await loadExpenseClaims()
    } finally { setExpenseSaving(false) }
  }

  function update(field, value) { setForm(current => ({ ...current, [field]: value })) }

  async function submit(event) {
    event.preventDefault()
    if (!selectedTrip) { setError('Select a trip first.'); return }
    if (form.recipient_type === 'DRIVER' && !form.recipient_driver) {
      setError('Enter the Driver Profile ID for the driver who received this payment.')
      return
    }
    setSaving(true); setError(''); setMessage('')
    const payload = {
      amount: form.amount, payment_date: form.payment_date, payment_method: form.payment_method,
      payer_name: form.payer_name, payer_contact: form.payer_contact,
      recipient_type: form.recipient_type,
      ...(form.recipient_type === 'DRIVER' ? { recipient_driver: form.recipient_driver } : {}),
      recipient_name: form.recipient_name,
      received_on_behalf_of_business: form.received_on_behalf_of_business,
      reference: form.reference, notes: form.notes,
    }
    try {
      const result = await apiRequest(`${FINANCIALS_API}trips/${selectedTrip}/payments/`, accessToken, {
        method: 'POST', body: JSON.stringify(payload),
      })
      setMessage(`Payment recorded successfully (${money(result.amount)}).`)
      setForm(current => ({ ...current, amount: '', payer_name: '', payer_contact: '', recipient_driver: '', recipient_name: '', reference: '', notes: '' }))
      await loadSummary()
    } catch (e) { setError(e.message) }
    finally { setSaving(false) }
  }

  const customer = summary?.customer || {}
  const tripLabel = item => `${item.pickup_location || 'Pickup'} → ${item.drop_location || 'Drop'} · ${item.customer_name || 'Customer'} · ${String(item.id).slice(0, 8)}`
  return <main className="owner-payments">
    <header className="op-heading">
      <div><h1>Payments</h1><p>Record customer rent collections and review trip balances.</p></div>
      <button className="op-secondary" type="button" onClick={() => { void loadTrips(); void loadSummary() }}>Refresh</button>
    </header>

    {error && <div className="op-alert op-error" role="alert">{error}</div>}
    {message && <div className="op-alert op-success" role="status">{message}</div>}

    <section className="op-panel">
      <label className="op-field op-trip-select">Select trip
        <select value={selectedTrip} onChange={e => setSelectedTrip(e.target.value)} disabled={loadingTrips}>
          <option value="">{loadingTrips ? 'Loading trips…' : 'Choose a trip'}</option>
          {trips.map(item => <option key={item.id} value={item.id}>{tripLabel(item)}</option>)}
        </select>
      </label>
      {trip && <p className="op-trip-meta">Status: <strong>{trip.status || '—'}</strong> · Trip ID: <code>{trip.id}</code></p>}
      {loadingSummary ? <p className="op-muted">Loading financial summary…</p> : summary ? <div className="op-metrics">
        <article><span>Agreed rent</span><strong>{money(customer.agreed_rent)}</strong></article>
        <article><span>Adjusted rent</span><strong>{money(customer.adjusted_rent)}</strong></article>
        <article><span>Collections</span><strong>{money(customer.net_collections)}</strong></article>
        <article><span>Outstanding</span><strong>{money(customer.outstanding)}</strong></article>
        <article><span>Customer refunds</span><strong>{money(customer.total_refunds)}</strong></article>
        <article><span>Customer credit</span><strong>{money(customer.customer_credit)}</strong></article>
      </div> : !loadingTrips && selectedTrip ? <p className="op-muted">Financial summary is not available.</p> : null}
    </section>

    <section className="op-panel">
      <div className="op-section-title"><div><h2>Record customer payment</h2><p>Enter a payment received for the selected trip.</p></div></div>
      <form className="op-form" onSubmit={submit}>
        <label className="op-field">Amount (₹)<input required type="number" min="0.01" step="0.01" value={form.amount} onChange={e => update('amount', e.target.value)} placeholder="0.00" /></label>
        <label className="op-field">Payment date<input required type="date" max={new Date().toISOString().slice(0,10)} value={form.payment_date} onChange={e => update('payment_date', e.target.value)} /></label>
        <label className="op-field">Payment method<select value={form.payment_method} onChange={e => update('payment_method', e.target.value)}>{paymentMethods.map(([v,l]) => <option key={v} value={v}>{l}</option>)}</select></label>
        <label className="op-field">Payer name<input value={form.payer_name} onChange={e => update('payer_name', e.target.value)} maxLength={150} placeholder="Customer / payer" /></label>
        <label className="op-field">Payer contact<input value={form.payer_contact} onChange={e => update('payer_contact', e.target.value)} maxLength={30} placeholder="Phone (optional)" /></label>
        <label className="op-field">Payment recipient<select value={form.recipient_type} onChange={e => update('recipient_type', e.target.value)}>{recipientTypes.map(([v,l]) => <option key={v} value={v}>{l}</option>)}</select></label>
        {form.recipient_type === 'DRIVER' && <label className="op-field">Recipient Driver Profile ID<input required value={form.recipient_driver} onChange={e => update('recipient_driver', e.target.value)} placeholder="Driver profile UUID" /></label>}
        {form.recipient_type === 'OTHER' && <label className="op-field">Recipient name<input required value={form.recipient_name} onChange={e => update('recipient_name', e.target.value)} placeholder="Recipient name" /></label>}
        {form.recipient_type === 'DRIVER' && <label className="op-check"><input type="checkbox" checked={form.received_on_behalf_of_business} onChange={e => update('received_on_behalf_of_business', e.target.checked)} /> Received by driver on behalf of business</label>}
        <label className="op-field">Reference number<input value={form.reference} onChange={e => update('reference', e.target.value)} maxLength={100} placeholder="Transaction / cheque reference" /></label>
        <label className="op-field op-wide">Notes<textarea rows={3} value={form.notes} onChange={e => update('notes', e.target.value)} placeholder="Optional details" /></label>
        <div className="op-actions op-wide"><button className="op-primary" disabled={saving || !selectedTrip}>{saving ? 'Recording…' : 'Record payment'}</button></div>
      </form>
    </section>

    <section className="op-panel">
      <div className="op-section-title"><div><h2>Driver Expense Reimbursements</h2></div></div>
      {expenseLoading ? <p className="op-muted">Loading approved driver expenses…</p> : driverReimbursementSummaries.length === 0 ? <p className="op-muted">No drivers have approved expenses awaiting reimbursement.</p> : (
        <>
          <div className="op-reimbursement-driver-list">
            <div className="op-reimbursement-driver-header"><span>Driver</span><span>Total approved</span><span>Reimbursed</span><span>Outstanding</span></div>
            {driverReimbursementSummaries.map(driver => <button type="button" className={`op-reimbursement-driver-row${selectedDriver === String(driver.id) ? ' is-selected' : ''}`} key={driver.id} onClick={() => { setSelectedDriver(String(driver.id)); setReimbursementForm(current => ({ ...current, amount: driver.balance.toFixed(2) })) }}>
              <strong>{driver.name}</strong><span>{money(driver.approved)}</span><span>{money(driver.reimbursed)}</span><strong>{money(driver.balance)}</strong>
            </button>)}
          </div>
          <form className="op-form" onSubmit={recordReimbursement}>
            <label className="op-field op-wide">Driver to reimburse<select required value={selectedDriver} onChange={e => { const driver = driverReimbursementSummaries.find(x => String(x.id) === e.target.value); setSelectedDriver(e.target.value); setReimbursementForm(current => ({ ...current, amount: driver ? driver.balance.toFixed(2) : '' })) }}>
              <option value="">Select a driver</option>
              {driverReimbursementSummaries.map(driver => <option key={driver.id} value={driver.id}>{driver.name} · Approved {money(driver.approved)} · Paid {money(driver.reimbursed)} · Due {money(driver.balance)}</option>)}
            </select></label>
            {selectedDriverSummary && <div className="op-metrics op-wide"><article><span>Total approved expenses</span><strong>{money(selectedDriverSummary.approved)}</strong></article><article><span>Already reimbursed</span><strong>{money(selectedDriverSummary.reimbursed)}</strong></article><article><span>Outstanding balance</span><strong>{money(selectedDriverSummary.balance)}</strong></article></div>}
            <label className="op-field">Payment amount (₹)<input required type="number" min="0.01" step="0.01" max={selectedDriverSummary?.balance || undefined} value={reimbursementForm.amount} onChange={e => setReimbursementForm(current => ({ ...current, amount: e.target.value }))} placeholder="0.00" /></label>
            <label className="op-field">Payment date<input required type="date" max={new Date().toISOString().slice(0,10)} value={reimbursementForm.payment_date} onChange={e => setReimbursementForm(current => ({ ...current, payment_date: e.target.value }))} /></label>
            <label className="op-field">Payment method<select value={reimbursementForm.payment_method} onChange={e => setReimbursementForm(current => ({ ...current, payment_method: e.target.value }))}>{paymentMethods.map(([v,l]) => <option key={v} value={v}>{l}</option>)}</select></label>
            <label className="op-field">Reference / transaction note<input maxLength={255} value={reimbursementForm.reference_note} onChange={e => setReimbursementForm(current => ({ ...current, reference_note: e.target.value }))} placeholder="UPI reference, cheque no. (optional)" /></label>
            <div className="op-actions op-wide"><button className="op-primary" disabled={expenseSaving || !selectedDriverSummary}>{expenseSaving ? 'Recording…' : 'Record driver reimbursement'}</button></div>
          </form>
        </>
      )}
    </section>
  </main>
}
