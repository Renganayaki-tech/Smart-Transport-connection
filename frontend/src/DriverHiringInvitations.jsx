import { useEffect, useState } from 'react'
import { BellRing, CheckCircle, XCircle, RefreshCw } from 'lucide-react'
import { getDriverBusinessAssociations, respondToHiringInvitation } from './api/auth'
import './BusinessDrivers.css'

export default function DriverHiringInvitations({ accessToken }) {
  const [items, setItems] = useState([])
  const [view, setView] = useState('PENDING')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState('')
  const [modal, setModal] = useState(null)
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  async function load() {
    try {
      setLoading(true); setError('')
      const data = await getDriverBusinessAssociations(accessToken)
      const associations = Array.isArray(data) ? data : data.associations || []
      setItems(associations.filter((item) => item.initiated_by === 'BUSINESS_OWNER' || item.status !== 'PENDING'))
    } catch (e) { setError(e.message || 'Unable to load invitations.') }
    finally { setLoading(false) }
  }
  useEffect(() => {
    if (accessToken) {
      // Initial synchronization with the invitation API.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      load()
    }
  }, [accessToken])

  async function accept(item) {
    try { setBusy(item.id); setError(''); setSuccess(''); await respondToHiringInvitation(item.id, accessToken, 'ACCEPT'); setSuccess('Hiring invitation accepted.'); await load() }
    catch (e) { setError(e.message || 'Could not accept invitation.') }
    finally { setBusy('') }
  }
  async function reject() {
    if (!reason.trim()) { setError('Please enter a reason.'); return }
    try { setBusy(modal.id); setError(''); await respondToHiringInvitation(modal.id, accessToken, 'REJECT', reason.trim()); setSuccess('Invitation declined.'); setModal(null); setReason(''); await load() }
    catch (e) { setError(e.message || 'Could not decline invitation.') }
    finally { setBusy('') }
  }
  if (loading) return <section className="business-drivers-page"><p>Loading hiring invitations…</p></section>
  return <section className="business-drivers-page">
    <header className="business-drivers-header"><div className="business-drivers-title"><div className="business-drivers-icon"><BellRing size={25}/></div><div><h2>Hiring Invitations</h2><p>Review invitations from transport businesses</p></div></div><button className="business-drivers-refresh" onClick={load}><RefreshCw size={18}/> Refresh</button></header>
    {error && <div className="business-drivers-message error">{error}</div>}{success && <div className="business-drivers-message success">{success}</div>}
    <div className="business-drivers-tabs"><button className={view === 'PENDING' ? 'active' : ''} onClick={() => setView('PENDING')}>Pending Invitations</button><button className={view === 'HISTORY' ? 'active' : ''} onClick={() => setView('HISTORY')}>Connection History</button></div>
    {items.filter(item => view === 'PENDING' ? item.status === 'PENDING' && item.initiated_by === 'BUSINESS_OWNER' : item.status !== 'PENDING').length === 0 ? <div className="business-drivers-empty"><BellRing size={40}/><h3>{view === 'PENDING' ? 'No pending invitations' : 'No connection history yet'}</h3><p>{view === 'PENDING' ? 'Business-owner hiring invitations will appear here.' : 'Rejected or deactivated connections will appear here with their reasons.'}</p></div> : <div className="business-drivers-list">{items.filter(item => view === 'PENDING' ? item.status === 'PENDING' && item.initiated_by === 'BUSINESS_OWNER' : item.status !== 'PENDING').map((item) => <article className="business-driver-card" key={item.id}><div className="business-driver-card-header"><div className="business-driver-avatar"><BellRing size={21}/></div><div className="business-driver-info"><h3>Business Hiring Invitation</h3><p className="driver-id">Business: {item.business_name || item.business}</p></div><span className={`driver-association-status ${item.status.toLowerCase()}`}>{item.status}</span></div>{(view === 'HISTORY' || item.status_reason || item.updated_at) && <div className="business-driver-details"><div><span>Connection Status</span><strong>{item.status}</strong></div>{item.status_reason && <div className="full-width"><span>Reason provided by business</span><strong>{item.status_reason}</strong></div>}{item.updated_at && <div><span>Status updated</span><strong>{new Date(item.updated_at).toLocaleString('en-IN')}</strong></div>}{item.created_at && <div><span>Request / invitation date</span><strong>{new Date(item.created_at).toLocaleString('en-IN')}</strong></div>}</div>}{view === 'PENDING' && <div className="business-driver-actions"><button className="approve-driver-button" disabled={busy === item.id} onClick={() => accept(item)}><CheckCircle size={16}/>{busy === item.id ? 'Processing…' : 'Accept Invitation'}</button><button className="reject-driver-button" disabled={busy === item.id} onClick={() => {setModal(item);setReason('')}}><XCircle size={16}/>Decline</button></div>}{view === 'HISTORY' && <p className="business-driver-history-note">This record is retained for your reference. Contact the business if you need clarification.</p>}</article>)}</div>}
    {modal && <div className="business-driver-modal-backdrop"><div className="business-driver-modal" role="dialog" aria-modal="true"><h3>Decline Hiring Invitation</h3><p>Please provide a reason for declining this invitation.</p><label>Reason <span>*</span><textarea rows={4} value={reason} onChange={(e) => {setReason(e.target.value);setError('')}} placeholder="Enter reason…"/></label>{error && <div className="business-drivers-message error">{error}</div>}<div className="business-driver-modal-actions"><button className="modal-cancel" onClick={() => setModal(null)}>Cancel</button><button className="modal-confirm" disabled={!reason.trim() || busy === modal.id} onClick={reject}>{busy === modal.id ? 'Processing…' : 'Decline Invitation'}</button></div></div></div>}
  </section>
}
