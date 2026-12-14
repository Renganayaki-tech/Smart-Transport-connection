import { useEffect, useState } from 'react'
import { UserRound, RefreshCw, CheckCircle, XCircle, Search, UserPlus, Users } from 'lucide-react'
import {
  getBusinesses, getDriverBusinessAssociations,
  approveDriverAssociation, deactivateDriverAssociation,
  rejectDriverAssociation, getVerifiedDriverDirectory,
  inviteDriverToBusiness,
} from './api/auth'
import './BusinessDrivers.css'

const tabs = [
  { id: 'REQUESTS', label: 'Driver Requests' },
  { id: 'HIRE', label: 'Hire a Driver' },
  { id: 'INVITATIONS', label: 'Hiring Invitations' },
  { id: 'ACTIVE', label: 'Active Drivers' },
]

export default function BusinessDrivers({ accessToken }) {
  const [businesses, setBusinesses] = useState([])
  const [associations, setAssociations] = useState([])
  const [drivers, setDrivers] = useState([])
  const [activeTab, setActiveTab] = useState('REQUESTS')
  const [selectedBusiness, setSelectedBusiness] = useState('')
  const [search, setSearch] = useState('')
  const [modal, setModal] = useState(null)
  const [reason, setReason] = useState('')
  const [loading, setLoading] = useState(true)
  const [searching, setSearching] = useState(false)
  const [processingId, setProcessingId] = useState('')
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  async function loadData() {
    try {
      setLoading(true)
      setError('')
      const [businessResponse, associationResponse] = await Promise.all([
        getBusinesses(accessToken), getDriverBusinessAssociations(accessToken),
      ])
      const businessList = businessResponse.businesses || businessResponse.business || []
      const associationList = Array.isArray(associationResponse) ? associationResponse : associationResponse.associations || []
      setBusinesses(businessList)
      setAssociations(associationList)
      setSelectedBusiness((current) => current || businessList[0]?.id || '')
    } catch (err) {
      setError(err.message || 'Unable to load driver information.')
    } finally { setLoading(false) }
  }

  useEffect(() => {
    if (accessToken) {
      // Initial API synchronization for this page.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      loadData()
    }
  }, [accessToken])

  async function searchDrivers(value = search) {
    try {
      setSearching(true)
      setError('')
      const response = await getVerifiedDriverDirectory(accessToken, value)
      setDrivers(Array.isArray(response) ? response : response.drivers || [])
    } catch (err) { setError(err.message || 'Unable to search verified drivers.') }
    finally { setSearching(false) }
  }

  useEffect(() => {
    if (activeTab === 'HIRE') {
      // Fetch directory data when the user opens the hiring tab.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      searchDrivers('')
    }
  }, [activeTab])


  const requests = associations.filter((a) => a.status === 'PENDING' && (a.initiated_by || 'DRIVER') === 'DRIVER')
  const invitations = associations.filter((a) => a.status === 'PENDING' && a.initiated_by === 'BUSINESS_OWNER')
  const activeAssociations = associations.filter((a) => a.status === 'ACTIVE')

  function businessName(id) { return businesses.find((b) => b.id === id)?.business_name || 'Business' }

  async function approve(id) {
    try {
      setProcessingId(id); setError(''); setSuccess('')
      await approveDriverAssociation(id, accessToken)
      setSuccess('Driver request approved.')
      await loadData()
    } catch (err) { setError(err.message || 'Unable to approve request.') }
    finally { setProcessingId('') }
  }

  function openReasonModal(action, association) {
    setReason('')
    setModal({ action, association })
  }

  async function submitReason() {
    if (!reason.trim()) { setError('Please enter a reason before continuing.'); return }
    const { action, association } = modal
    try {
      setProcessingId(association.id); setError(''); setSuccess('')
      if (action === 'REJECT') await rejectDriverAssociation(association.id, accessToken, reason.trim())
      else await deactivateDriverAssociation(association.id, accessToken, reason.trim())
      setSuccess(action === 'REJECT' ? 'Request rejected.' : 'Driver association deactivated.')
      setModal(null); setReason('')
      await loadData()
    } catch (err) { setError(err.message || 'Action could not be completed.') }
    finally { setProcessingId('') }
  }

  async function sendInvitation(driver) {
    if (!selectedBusiness) { setError('Select a business first.'); return }
    try {
      setProcessingId(driver.id); setError(''); setSuccess('')
      await inviteDriverToBusiness(selectedBusiness, driver.id, accessToken)
      setSuccess(`Hiring invitation sent to ${driver.full_name}.`)
      setDrivers((current) => current.filter((item) => item.id !== driver.id))
      await loadData()
    } catch (err) { setError(err.message || 'Unable to send hiring invitation.') }
    finally { setProcessingId('') }
  }

  if (loading) return <section className="business-drivers-page"><p className="business-drivers-loading">Loading drivers...</p></section>

  return (
    <section className="business-drivers-page">
      <header className="business-drivers-header">
        <div className="business-drivers-title"><div className="business-drivers-icon"><Users size={26} /></div><div><h2>Drivers</h2><p>Manage driver requests, hiring invitations and active drivers</p></div></div>
        <button type="button" className="business-drivers-refresh" onClick={loadData}><RefreshCw size={18} /> Refresh</button>
      </header>
      {error && <div className="business-drivers-message error" role="alert">{error}</div>}
      {success && <div className="business-drivers-message success" role="status">{success}</div>}

      <div className="business-drivers-stats">
        <button onClick={() => setActiveTab('REQUESTS')} className={activeTab === 'REQUESTS' ? 'selected' : ''}><strong>{requests.length}</strong><span>Join Requests</span></button>
        <button onClick={() => setActiveTab('INVITATIONS')} className={activeTab === 'INVITATIONS' ? 'selected' : ''}><strong>{invitations.length}</strong><span>Hiring Invitations</span></button>
        <button onClick={() => setActiveTab('ACTIVE')} className={activeTab === 'ACTIVE' ? 'selected' : ''}><strong>{activeAssociations.length}</strong><span>Active Drivers</span></button>
        <button onClick={() => setActiveTab('HIRE')} className={activeTab === 'HIRE' ? 'selected' : ''}><strong><UserPlus size={23}/></strong><span>Hire a Driver</span></button>
      </div>

      <div className="business-drivers-tabs" role="tablist">
        {tabs.map((tab) => <button key={tab.id} role="tab" aria-selected={activeTab === tab.id} className={activeTab === tab.id ? 'active' : ''} onClick={() => { setActiveTab(tab.id); setError(''); }}>{tab.label}</button>)}
      </div>

      {activeTab === 'HIRE' && <div className="business-hire-panel">
        <div className="business-hire-controls">
          <label>Business<select value={selectedBusiness} onChange={(e) => setSelectedBusiness(e.target.value)}><option value="">Select business</option>{businesses.map((b) => <option key={b.id} value={b.id}>{b.business_name}</option>)}</select></label>
          </div>
        <div className="business-driver-search"><Search size={18}/><input value={search} placeholder="Search verified drivers by name" onChange={(e) => setSearch(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && searchDrivers(search)}/><button type="button" onClick={() => searchDrivers(search)} disabled={searching}>{searching ? 'Searching…' : 'Search'}</button></div>
        {drivers.length === 0 ? <div className="business-drivers-empty"><UserRound size={38}/><h3>No verified drivers found</h3><p>Search for drivers whose latest required documents are verified.</p></div> : <div className="business-drivers-list">{drivers.map((driver) => <article className="business-driver-card" key={driver.id}><div className="business-driver-card-header"><div className="business-driver-avatar"><UserRound size={22}/></div><div className="business-driver-info"><h3>{driver.full_name}</h3><p className="driver-id">Verified driver · ID: {driver.id}</p></div><span className="driver-association-status active">VERIFIED</span></div><div className="business-driver-actions"><button type="button" className="approve-driver-button" disabled={!selectedBusiness || processingId === driver.id} onClick={() => sendInvitation(driver)}><UserPlus size={16}/>{processingId === driver.id ? 'Sending…' : 'Send Hiring Invitation'}</button></div></article>)}</div>}
      </div>}

      {activeTab === 'REQUESTS' && (requests.length === 0 ? <Empty title="No pending join requests" description="Driver-initiated requests will appear here."/> : <AssociationCards items={requests} businessName={businessName} processingId={processingId} onApprove={approve} onReject={(a) => openReasonModal('REJECT', a)} />)}
      {activeTab === 'INVITATIONS' && (invitations.length === 0 ? <Empty title="No pending hiring invitations" description="Invitations you send to verified drivers will appear here."/> : <AssociationCards items={invitations} businessName={businessName} processingId={processingId} />)}
      {activeTab === 'ACTIVE' && (activeAssociations.length === 0 ? <Empty title="No active drivers" description="Approved requests and accepted hiring invitations appear here."/> : <AssociationCards items={activeAssociations} businessName={businessName} processingId={processingId} onDeactivate={(a) => openReasonModal('DEACTIVATE', a)} />)}
      {modal && <div className="business-driver-modal-backdrop" role="presentation" onMouseDown={(e) => e.target === e.currentTarget && setModal(null)}><div className="business-driver-modal" role="dialog" aria-modal="true" aria-labelledby="driver-modal-title"><h3 id="driver-modal-title">{modal.action === 'REJECT' ? 'Reject Driver Request' : 'Deactivate Driver'}</h3><p>{modal.action === 'REJECT' ? 'This request will be marked as rejected. The reason will be recorded.' : 'This driver association will be deactivated. Active trips may prevent this action.'}</p><label>Reason <span>*</span><textarea value={reason} onChange={(e) => { setReason(e.target.value); setError('') }} rows={4} placeholder="Enter the reason…" maxLength={500}/></label>{error && <div className="business-drivers-message error">{error}</div>}<div className="business-driver-modal-actions"><button type="button" className="modal-cancel" onClick={() => setModal(null)}>Cancel</button><button type="button" className="modal-confirm" disabled={!reason.trim() || processingId === modal.association.id} onClick={submitReason}>{processingId === modal.association.id ? 'Processing…' : modal.action === 'REJECT' ? 'Reject Request' : 'Deactivate Driver'}</button></div></div></div>}
    </section>
  )
}

function AssociationCards({ items, businessName, processingId, onApprove, onReject, onDeactivate }) {
  return <div className="business-drivers-list">{items.map((association) => <article className="business-driver-card" key={association.id}><div className="business-driver-card-header"><div className="business-driver-avatar"><UserRound size={22}/></div><div className="business-driver-info"><h3>Driver</h3><p className="driver-id">ID: {association.driver}</p></div><span className={`driver-association-status ${association.status.toLowerCase()}`}>{association.status}</span></div><div className="business-driver-details"><div><span>Business</span><strong>{businessName(association.business)}</strong></div><div><span>Association type</span><strong>{association.initiated_by === 'BUSINESS_OWNER' ? 'Hiring invitation' : 'Join request'}</strong></div>{association.created_at && <div><span>Created</span><strong>{new Date(association.created_at).toLocaleDateString()}</strong></div>}{association.status_reason && <div className="full-width"><span>Reason</span><strong>{association.status_reason}</strong></div>}</div>{(onApprove || onReject || onDeactivate) && <div className="business-driver-actions">{onApprove && <button type="button" className="approve-driver-button" disabled={processingId === association.id} onClick={() => onApprove(association.id)}><CheckCircle size={16}/>{processingId === association.id ? 'Processing…' : 'Approve'}</button>}{onReject && <button type="button" className="reject-driver-button" disabled={processingId === association.id} onClick={() => onReject(association)}><XCircle size={16}/>Reject</button>}{onDeactivate && <button type="button" className="deactivate-driver-button" disabled={processingId === association.id} onClick={() => onDeactivate(association)}><XCircle size={16}/>Deactivate</button>}</div>}</article>)}</div>
}

function Empty({ title, description }) { return <div className="business-drivers-empty"><UserRound size={40}/><h3>{title}</h3><p>{description}</p></div> }
