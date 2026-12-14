import { useCallback, useEffect, useMemo, useState } from 'react'
import './DriverExpenses.css'

const API = '/api/expenses/'
const money = value =>
  `₹${Number(value || 0).toLocaleString('en-IN', {
    maximumFractionDigits: 2,
  })}`

export default function OwnerExpenses({ accessToken }) {
  const [claims, setClaims] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [rejectingClaim, setRejectingClaim] = useState(null)
  const [rejectionReason, setRejectionReason] = useState('')
  const [rejectionError, setRejectionError] = useState('')

  const headers = useMemo(
    () => ({
      Authorization: `Bearer ${accessToken}`,
      Accept: 'application/json',
    }),
    [accessToken]
  )

  const load = useCallback(async () => {
    setLoading(true)
    setError('')

    try {
      const response = await fetch(`${API}claims/`, { headers })
      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Could not load claims.')
      }

      setClaims(Array.isArray(data) ? data : data.results || [])
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }, [headers])

  useEffect(() => {
    void load()
  }, [load]) // eslint-disable-line react-hooks/set-state-in-effect

  async function review(claim, decision, rejection_reason = '') {
    setError('')
    setMessage('')

    try {
      const response = await fetch(
        `${API}claims/${claim.id}/${decision}/`,
        {
          method: 'POST',
          headers: {
            ...headers,
            'Content-Type': 'application/json',
          },
          body:
            decision === 'reject'
              ? JSON.stringify({ rejection_reason })
              : '{}',
        }
      )

      const data = await response.json()

      if (!response.ok) {
        throw new Error(
          typeof data === 'object'
            ? Object.values(data).flat().join(' ')
            : `Unable to ${decision} claim.`
        )
      }

      setMessage(`Trip claim ${decision}ed.`)
      await load()
      return true
    } catch (e) {
      setError(e.message)
      return false
    }
  }
  async function submitRejection() {
    const reason = rejectionReason.trim()

    if (!reason) {
      setRejectionError('Please enter a reason for rejection.')
      return
    }

    const success = await review(
      rejectingClaim,
      'reject',
      reason
    )

    if (success) {
      setRejectingClaim(null)
      setRejectionReason('')
      setRejectionError('')
    }
  }

  const pending = claims.filter(
    claim => claim.status === 'PENDING'
  ).length

  return (
    <main className="driver-expenses">
      <header className="expense-heading">
        <div>
          <h1>Expenses</h1>
          <p>
            Review and manage expense claims for each trip
          </p>
        </div>

        <button className="expense-refresh" onClick={load}>
          Refresh
        </button>
      </header>

      <div className="expense-stat-grid">
        <article>
          <span>Total claims</span>
          <strong>{claims.length}</strong>
        </article>

        <article>
          <span>Awaiting review</span>
          <strong>{pending}</strong>
        </article>

        <article>
          <span>Approved</span>
          <strong>
            {claims.filter(c => c.status === 'APPROVED').length}
          </strong>
        </article>

        <article>
          <span>Rejected</span>
          <strong>
            {claims.filter(c => c.status === 'REJECTED').length}
          </strong>
        </article>
      </div>

      {error && (
        <p className="expense-alert error" role="alert">
          {error}
        </p>
      )}

      {message && (
        <p className="expense-alert success" role="status">
          {message}
        </p>
      )}

      <section className="expense-panel">
        <h2>Driver trip claims</h2>

        {loading ? (
          <p>Loading claims…</p>
        ) : !claims.length ? (
          <p>No driver claims found.</p>
        ) : (
          claims.map(claim => (
            <div className="expense-trip-group" key={claim.id}>
              <h3>
                <span>
                  {claim.trip_label || `Trip ${claim.trip}`}
                  {' · '}
                  {claim.expense_date}
                </span>

                <span
                  className={`expense-status ${String(
                    claim.status
                  ).toLowerCase()}`}
                >
                  {claim.status}
                </span>
              </h3>

              <div className="expense-help">
                <div>
                  <strong>Driver:</strong>{' '}
                  {claim.driver_name || 'Driver name unavailable'}
                </div>

                <div>
                  <strong>Trip ID:</strong>{' '}
                  {claim.trip || 'Trip ID unavailable'}
                </div>

                <div>
                  Claimed {money(claim.claimed_amount)}
                  {' · '}
                  Approved {money(claim.approved_amount)}
                  {' · '}
                  Reimbursed {money(claim.reimbursed_amount)}
                  {' · '}
                  Balance due {money(claim.balance_due)}
                </div>
              </div>

              <div className="expense-table-wrap">
                <table className="expense-table">
                  <thead>
                    <tr>
                      <th>Category</th>
                      <th>Description</th>
                      <th>Claimed</th>
                      <th>Item status</th>
                      <th>Receipt</th>
                    </tr>
                  </thead>

                  <tbody>
                    {(claim.items || []).map(item => (
                      <tr key={item.id}>
                        <td>
                          {item.category_display || item.category}
                        </td>

                        <td>{item.description || '—'}</td>

                        <td>{money(item.amount)}</td>

                        <td>
                          {item.status_display || item.status}
                        </td>

                        <td>
                          {item.receipt_available ? 'Attached' : '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {claim.status === 'PENDING' && (
                <div
                  className="expense-review-actions"
                  style={{ marginTop: 12 }}
                >
                  <button
                    className="expense-approve"
                    onClick={() => review(claim, 'approve')}
                  >
                    Approve
                  </button>

                  <button
                    className="expense-reject"
                    onClick={() => {
                      setRejectingClaim(claim)
                      setRejectionReason('')
                      setRejectionError('')
                    }}
                  >
                    Reject
                  </button>
                </div>
              )}

              {claim.rejection_reason && (
                <p className="expense-help">
                  Review note: {claim.rejection_reason}
                </p>
              )}
            </div>
          ))
        )}
      </section>
      {rejectingClaim && (
        <div
          className="expense-modal-overlay"
          onClick={() => setRejectingClaim(null)}
        >
          <div
            className="expense-rejection-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="rejection-modal-title"
            onClick={e => e.stopPropagation()}
          >
            <div className="expense-modal-header">
              <div className="expense-modal-icon">!</div>

              <div>
                <h2 id="rejection-modal-title">
                  Reject trip claim
                </h2>
                <p>
                  This action will reject the entire expense claim.
                </p>
              </div>
            </div>

            <div className="expense-modal-details">
              <p>
                <strong>Driver:</strong>{' '}
                {rejectingClaim.driver_name || 'Unknown driver'}
              </p>

              <p>
                <strong>Trip:</strong>{' '}
                {rejectingClaim.trip_label || 'Trip details unavailable'}
              </p>

              <p>
                <strong>Claimed amount:</strong>{' '}
                {money(rejectingClaim.claimed_amount)}
              </p>
            </div>

            <label
              className="expense-rejection-label"
              htmlFor="rejection-reason"
            >
              Reason for rejection <span>*</span>
            </label>

            <textarea
              id="rejection-reason"
              className="expense-rejection-textarea"
              placeholder="Explain why this claim is being rejected..."
              value={rejectionReason}
              onChange={e => {
                setRejectionReason(e.target.value)
                setRejectionError('')
              }}
              rows={4}
              maxLength={500}
            />

            <div className="expense-rejection-footer">
              <span>{rejectionReason.length}/500 characters</span>
            </div>

            {rejectionError && (
              <p className="expense-modal-error" role="alert">
                {rejectionError}
              </p>
            )}

            <div className="expense-modal-actions">
              <button
                className="expense-modal-cancel"
                onClick={() => setRejectingClaim(null)}
              >
                Cancel
              </button>

              <button
                className="expense-modal-confirm"
                onClick={submitRejection}
                disabled={!rejectionReason.trim()}
              >
                Reject claim
              </button>
            </div>
          </div>
        </div>
      )}
    </main>
  )
}