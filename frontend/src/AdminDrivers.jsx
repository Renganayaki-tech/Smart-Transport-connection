import { useCallback, useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { CheckCircle2, RefreshCw, FileText, Eye, Download, X, ShieldCheck, ShieldX } from 'lucide-react'
import {
  getAdminDrivers,
  getAdminBusinessVehicles,
  verifyDriverDocument,
  verifyVehicleDocument,
  downloadDriverDocument,
  downloadVehicleDocument,
} from './api/auth'
import './AdminDrivers.css'


function latestDocuments(documents = []) {
  const latest = new Map()
  documents.forEach((doc) => {
    if (!latest.has(doc.document_type)) latest.set(doc.document_type, doc)
  })
  return [...latest.values()]
}

function latestVehicleDocuments(documents = []) {
  const sortedDocuments = [...documents].sort(
    (a, b) => new Date(b.uploaded_at) - new Date(a.uploaded_at)
  )

  const latest = new Map()

  sortedDocuments.forEach((doc) => {
    if (!latest.has(doc.document_type)) {
      latest.set(doc.document_type, doc)
    }
  })

  return [...latest.values()]
}

const documentLabels = {
  DRIVING_LICENCE: 'Driving Licence',
  AADHAAR: 'Identity Document (Aadhaar)',
  PAN: 'PAN Card',

  RC: 'Registration Certificate (RC)',
  INSURANCE: 'Insurance',
  PERMIT: 'Permit',
  OWNERSHIP_AUTHORIZATION: 'Ownership Authorization',
}

export default function AdminDrivers({ accessToken }) {
  const [drivers, setDrivers] = useState([])
  const [businessVehicleGroups, setBusinessVehicleGroups] = useState([])
  const [expandedBusinessId, setExpandedBusinessId] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [actionId, setActionId] = useState(null)
  const [reviewDoc, setReviewDoc] = useState(null)
  const [vehicleReviewDoc, setVehicleReviewDoc] = useState(null)
  const [vehicleDecision, setVehicleDecision] = useState('')
  const [vehicleRejectionReason, setVehicleRejectionReason] = useState('')
  const [vehicleReviewError, setVehicleReviewError] = useState('')
  const [decision, setDecision] = useState('')
  const [rejectionReason, setRejectionReason] = useState('')
  const [expiryDate, setExpiryDate] = useState('')
  const [licenceClasses, setLicenceClasses] = useState('')
  const [modalError, setModalError] = useState('')
  const [activeSection, setActiveSection] = useState('drivers')
  const [searchTerm, setSearchTerm] = useState('')
  const [statusFilter, setStatusFilter] = useState('ALL')
  const [currentPage, setCurrentPage] = useState(1)
  const [pageSize] = useState(10)
  const loadDrivers = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [data, businessData] = await Promise.all([
        getAdminDrivers(accessToken),
        getAdminBusinessVehicles(accessToken),
      ])
      setDrivers(Array.isArray(data) ? data : data.results || [])
      setBusinessVehicleGroups(Array.isArray(businessData) ? businessData : businessData.results || [])
    } catch (err) {
      setError(err.message || 'Unable to load driver records.')
    } finally {
      setLoading(false)
    }
  }, [accessToken])

  // Data loading is intentionally triggered when the token changes.
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => { loadDrivers() }, [loadDrivers])
  // Reset pagination when the filter/section changes.
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setCurrentPage(1)
  }, [searchTerm, statusFilter, activeSection])

  function closeReview() {
    setReviewDoc(null)
    setDecision('')
    setRejectionReason('')
    setExpiryDate('')
    setLicenceClasses('')
    setModalError('')
  }

  // Opens the protected driver document in a separate browser tab
  async function viewDocument(document) {
    // Open the tab immediately so the browser doesn't block it
    const newTab = window.open('', '_blank')

    if (!newTab) {
      setError('Please allow pop-ups for ManiLoad to view documents.')
      return
    }

    newTab.document.write('Loading document...')

    try {
      const blob = await downloadDriverDocument(accessToken, document.id)
      const url = URL.createObjectURL(blob)

      newTab.location.href = url

      // Release browser memory after some time
      window.setTimeout(() => URL.revokeObjectURL(url), 60000)
    } catch (err) {
      newTab.close()
      setError(err.message || 'Unable to open document.')
    }
  }

  // Opens the approval/rejection form
  function openReview(document) {
    setReviewDoc(document)
    setDecision('')
    setRejectionReason('')
    setExpiryDate(document.expiry_date || '')
    setLicenceClasses((document.licence_classes || []).join(', '))
    setModalError('')
  }

  async function handleDownload(document) {
    try {
      const blob = await downloadDriverDocument(accessToken, document.id)
      const url = URL.createObjectURL(blob)
      const link = window.document.createElement('a')
      link.href = url
      link.download = document.document_file_name || 'driver-document'
      window.document.body.appendChild(link)
      link.click()
      link.remove()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (err) {
      setError(err.message || 'Document download failed.')
    }
  }
  // Opens a protected vehicle document in a new browser tab.
  async function viewVehicleDocument(document) {
    const newTab = window.open('', '_blank')

    if (!newTab) {
      setError('Please allow pop-ups for ManiLoad to view documents.')
      return
    }

    newTab.document.write('Loading document...')

    try {
      const blob = await downloadVehicleDocument(accessToken, document.id)
      const url = URL.createObjectURL(blob)

      newTab.location.href = url

      window.setTimeout(() => URL.revokeObjectURL(url), 60000)
    } catch (err) {
      newTab.close()
      setError(err.message || 'Unable to open vehicle document.')
    }
  }

  // Downloads a protected vehicle document to the user's computer.
  async function downloadVehicleDocumentFile(document) {
    try {
      const blob = await downloadVehicleDocument(accessToken, document.id)
      const url = URL.createObjectURL(blob)

      const link = window.document.createElement('a')
      link.href = url
      link.download = document.document_file_name || 'vehicle-document'

      window.document.body.appendChild(link)
      link.click()
      link.remove()

      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (err) {
      setError(err.message || 'Vehicle document download failed.')
    }
  }
  function openVehicleReview(document) {
    setVehicleReviewDoc(document)
    setVehicleDecision('')
    setVehicleRejectionReason('')
    setVehicleReviewError('')
  }

  function closeVehicleReview() {
    setVehicleReviewDoc(null)
    setVehicleDecision('')
    setVehicleRejectionReason('')
    setVehicleReviewError('')
  }

  async function submitVehicleDecision() {
    if (!vehicleReviewDoc || !vehicleDecision) return

    if (
      vehicleDecision === 'REJECTED' &&
      !vehicleRejectionReason.trim()
    ) {
      setVehicleReviewError('Please provide a rejection reason.')
      return
    }

    const payload = {
      verification_status: vehicleDecision,
      rejection_reason:
        vehicleDecision === 'REJECTED'
          ? vehicleRejectionReason.trim()
          : '',
    }

    try {
      setActionId(vehicleReviewDoc.id)
      setVehicleReviewError('')

      await verifyVehicleDocument(
        accessToken,
        vehicleReviewDoc.id,
        payload
      )

      closeVehicleReview()
      await loadDrivers()
    } catch (err) {
      setVehicleReviewError(
        err.message || 'Unable to update vehicle document.'
      )
    } finally {
      setActionId(null)
    }
  }

  async function submitDecision() {
    if (!reviewDoc || !decision) return
    const payload = decision === 'REJECTED'
      ? { verification_status: 'REJECTED', rejection_reason: rejectionReason.trim() }
      : { verification_status: 'VERIFIED', rejection_reason: '' }

    if (decision === 'REJECTED' && !rejectionReason.trim()) {
      setModalError('Please enter a rejection reason before rejecting this document.')
      return
    }
    if (decision === 'VERIFIED' && reviewDoc.document_type === 'DRIVING_LICENCE') {
      if (!expiryDate) {
        setModalError('Please enter the driving licence expiry date.')
        return
      }
      const classes = licenceClasses.split(',').map((item) => item.trim().toUpperCase()).filter(Boolean)
      if (!classes.length) {
        setModalError('Please enter at least one verified licence class.')
        return
      }
      payload.expiry_date = expiryDate
      payload.licence_classes = classes
    }

    try {
      setActionId(reviewDoc.id)
      setModalError('')
      await verifyDriverDocument(accessToken, reviewDoc.id, payload)
      closeReview()
      await loadDrivers()
    } catch (err) {
      setModalError(err.message || 'Unable to update verification status.')
    } finally {
      setActionId(null)
    }
  }

  const pendingCount = drivers.reduce((count, driver) => count + latestDocuments(driver.documents).filter((doc) => doc.verification_status === 'PENDING').length, 0)
  const vehicles = drivers.flatMap((driver) =>
    (driver.vehicles || []).map((vehicle) => ({
      ...vehicle,
      driver_name: driver.full_name,
      driver_phone: driver.phone_number,
      driver_registered_at: driver.created_at,
    }))
  )
  const normalizedSearch = searchTerm.trim().toLowerCase()

  const filteredDrivers = drivers.filter((driver) => {
    const name = (driver.full_name || '').toLowerCase()
    const phone = (driver.phone_number || '').toLowerCase()

    const matchesSearch =
      name.includes(normalizedSearch) ||
      phone.includes(normalizedSearch)

    const documents = latestDocuments(driver.documents)

    const matchesStatus =
      statusFilter === 'ALL' ||
      documents.some(
        (doc) => doc.verification_status === statusFilter
      )

    return matchesSearch && matchesStatus
  })

  const filteredVehicles = vehicles.filter((vehicle) => {
    const number = (vehicle.vehicle_number || '').toLowerCase()
    const driverName = (vehicle.driver_name || '').toLowerCase()
    const phone = (vehicle.driver_phone || '').toLowerCase()

    const matchesSearch =
      number.includes(normalizedSearch) ||
      driverName.includes(normalizedSearch) ||
      phone.includes(normalizedSearch)

    const documents = latestVehicleDocuments(vehicle.documents || [])

    const matchesStatus =
      statusFilter === 'ALL' ||
      documents.some(
        (doc) => doc.verification_status === statusFilter
      )

    return matchesSearch && matchesStatus
  })
  const totalRecords =
    activeSection === 'drivers'
      ? filteredDrivers.length
      : filteredVehicles.length

  const totalPages = Math.max(
    1,
    Math.ceil(totalRecords / pageSize)
  )

  const startIndex = (currentPage - 1) * pageSize
  const endIndex = startIndex + pageSize

  const paginatedDrivers = filteredDrivers.slice(
    startIndex,
    endIndex
  )

  const paginatedVehicles = filteredVehicles.slice(
    startIndex,
    endIndex
  )

  const pendingVehicleCount = vehicles.reduce(
    (count, vehicle) =>
      count +
      latestVehicleDocuments(vehicle.documents || []).filter(
        (doc) => doc.verification_status === 'PENDING'
      ).length,
    0
  )
  return (
    <section className="admin-drivers-page">
      <div className="admin-drivers-heading">
        <div>
          <h2>
            {activeSection === 'drivers'
              ? 'Driver Verification'
              : activeSection === 'vehicles' ? 'Driver Vehicle Verification' : 'Business Vehicle Verification'}
          </h2>
          <p>
            {activeSection === 'drivers'
              ? 'Review driver profiles and submitted documents.'
              : activeSection === 'vehicles' ? 'Review driver-owned vehicle details and documents.' : 'Review business owners, their businesses, vehicles and submitted documents.'}
          </p>
        </div>

        <button
          className="admin-refresh-button"
          onClick={loadDrivers}
          disabled={loading}
        >
          <RefreshCw size={16} />
          {loading ? 'Loading…' : 'Refresh'}
        </button>
      </div>

      <div className="admin-verification-tabs">
        <button
          className={activeSection === 'drivers' ? 'active' : ''}
          onClick={() => setActiveSection('drivers')}
        >
          Driver Verification
          <span>{pendingCount}</span>
        </button>

        <button
          className={activeSection === 'vehicles' ? 'active' : ''}
          onClick={() => setActiveSection('vehicles')}
        >
          Vehicle Verification
          <span>{pendingVehicleCount}</span>
        </button>
        <button
          className={activeSection === 'businessVehicles' ? 'active' : ''}
          onClick={() => setActiveSection('businessVehicles')}
        >
          Business Vehicle Verification
          <span>{businessVehicleGroups.reduce((count, group) => count + (group.vehicles || []).reduce((n, vehicle) => n + latestVehicleDocuments(vehicle.documents || []).filter(doc => doc.verification_status === 'PENDING').length, 0), 0)}</span>
        </button>
      </div>
      <div className="admin-search-container">
        <input
          type="text"
          value={searchTerm}
          onChange={(e) => setSearchTerm(e.target.value)}
          placeholder={
            activeSection === 'drivers'
              ? 'Search driver name or phone number...'
              : activeSection === 'vehicles' ? 'Search vehicle number, driver name, or phone...' : 'Search business name, owner, phone, or vehicle number...'
          }
        />

        {searchTerm && (
          <button
            type="button"
            onClick={() => setSearchTerm('')}
            className="admin-search-clear"
          >
            Clear
          </button>
        )}
      </div>
      <div className="admin-status-filters">
        {['ALL', 'PENDING', 'VERIFIED', 'REJECTED'].map((status) => (
          <button
            key={status}
            type="button"
            className={`admin-filter-btn ${statusFilter === status ? 'active' : ''
              }`}
            onClick={() => setStatusFilter(status)}
          >
            {status === 'ALL' ? 'All' : status}
          </button>
        ))}
      </div>
      <div className="admin-summary-card">
        <strong>
          {activeSection === 'drivers'
            ? pendingCount
            : activeSection === 'vehicles' ? pendingVehicleCount : businessVehicleGroups.reduce((count, group) => count + (group.vehicles || []).reduce((n, vehicle) => n + latestVehicleDocuments(vehicle.documents || []).filter(doc => doc.verification_status === 'PENDING').length, 0), 0)}
        </strong>
        <span>
          {activeSection === 'drivers'
            ? 'Pending driver document reviews'
            : activeSection === 'vehicles' ? 'Pending driver vehicle document reviews' : 'Pending business vehicle document reviews'}
        </span>
      </div>
      {activeSection === 'drivers' && (
        <>
          {error && <div className="admin-error-message">{error}</div>}
          {loading ? <p className="admin-loading">Loading drivers…</p> : filteredDrivers.length === 0 ? <p className="admin-empty">No driver profiles found.</p> : (
            <div className="admin-driver-list">
              {paginatedDrivers.map((driver) => {
                const docs = latestDocuments(driver.documents)
                return <article className="admin-driver-card" key={driver.id}>
                  <div className="admin-driver-info">
                    <div className="admin-driver-avatar">{driver.full_name?.[0]?.toUpperCase() || 'D'}</div>
                    <div className="admin-driver-details"><h3>{driver.full_name || 'Driver'}</h3><p>{driver.phone_number || 'No phone'} · {driver.email || 'No email'}</p><small>Registered {new Date(driver.created_at).toLocaleDateString()}</small></div>
                    <span className={`admin-driver-status ${driver.is_registration_ready ? 'ready' : 'pending'}`}>{driver.is_registration_ready ? 'Eligible' : 'Not verified'}</span>
                  </div>
                  <div className="admin-document-list">
                    {docs.length === 0 ? <p className="admin-empty">No documents uploaded yet.</p> : docs.map((doc) => (
                      <div className="admin-document-row" key={doc.id}>
                        <div className="admin-document-title"><FileText size={18} /><div><strong>{documentLabels[doc.document_type] || doc.document_type}</strong><small>{doc.document_file_name || 'Uploaded document'}</small></div></div>
                        <span className={`admin-doc-status ${(doc.verification_status || 'pending').toLowerCase()}`}>{doc.verification_status || 'PENDING'}</span>
                        <div className="admin-document-actions">
                          <button
                            className="admin-doc-view"
                            onClick={() => viewDocument(doc)}
                          >
                            <Eye size={16} /> View Document
                          </button>

                          {doc.verification_status === 'PENDING' && (
                            <button
                              className="admin-review-button"
                              onClick={() => openReview(doc)}
                            >
                              <CheckCircle2 size={16} /> Review
                            </button>
                          )}

                          <button
                            className="admin-doc-download"
                            onClick={() => handleDownload(doc)}
                          >
                            <Download size={16} /> Download
                          </button>
                        </div>
                        {doc.verification_status === 'REJECTED' && doc.rejection_reason && <small className="admin-rejection-reason">Reason: {doc.rejection_reason}</small>}
                      </div>
                    ))}
                  </div>
                </article>
              })}
            </div>
          )}
        </>
      )}
      {activeSection === 'vehicles' && (
        <>
          {error && <div className="admin-error-message">{error}</div>}

          {loading ? (
            <p className="admin-loading">Loading vehicles…</p>
          ) : filteredVehicles.length === 0 ? (
            <p className="admin-empty">No vehicles found.</p>
          ) : (
            <div className="admin-vehicle-list">
              {paginatedVehicles.map((vehicle) => (
                <article className="admin-vehicle-card" key={vehicle.id}>
                  <div className="admin-vehicle-card-header">
                    <div>
                      <h3>{vehicle.vehicle_number}</h3>
                      <p>
                        {vehicle.vehicle_type?.replaceAll('_', ' ')}
                        {vehicle.load_capacity_tonnes
                          ? ` · ${vehicle.load_capacity_tonnes} tonnes`
                          : ''}
                      </p>
                    </div>
                  </div>

                  <div className="admin-vehicle-owner-info">
                    <p>
                      <strong>Owner / Driver:</strong>{' '}
                      {vehicle.driver_name || 'Unknown'}
                    </p>

                    <p>
                      <strong>Phone:</strong>{' '}
                      {vehicle.driver_phone || 'Not available'}
                    </p>

                    <p>
                      <strong>Driver registered:</strong>{' '}
                      {vehicle.driver_registered_at
                        ? new Date(
                          vehicle.driver_registered_at
                        ).toLocaleDateString()
                        : 'Not available'}
                    </p>
                  </div>

                  <div className="admin-vehicle-doc-summary">
                    {latestVehicleDocuments(vehicle.documents || []).map((doc) => (
                      <div className="admin-vehicle-doc-chip" key={doc.id}>
                        <span>
                          {documentLabels[doc.document_type] ||
                            doc.document_type}
                        </span>

                        <span
                          className={`admin-doc-status ${(doc.verification_status || 'pending').toLowerCase()
                            }`}
                        >
                          {doc.verification_status || 'PENDING'}
                        </span>
                      </div>
                    ))}
                  </div>

                  <div className="admin-vehicle-documents">
                    {latestVehicleDocuments(vehicle.documents || []).map((doc) => (
                      <div className="admin-document-row" key={doc.id}>
                        <div className="admin-document-title">
                          <FileText size={18} />

                          <div>
                            <strong>
                              {documentLabels[doc.document_type] ||
                                doc.document_type}
                            </strong>

                            <small>
                              {doc.document_file_name ||
                                'Uploaded document'}
                            </small>
                          </div>
                        </div>

                        <span
                          className={`admin-doc-status ${(doc.verification_status || 'pending').toLowerCase()
                            }`}
                        >
                          {doc.verification_status || 'PENDING'}
                        </span>

                        <div className="admin-document-actions">
                          {doc.verification_status === 'PENDING' && (
                            <button
                              className="admin-review-button"
                              onClick={() => openVehicleReview(doc)}
                            >
                              <ShieldCheck size={16} />
                              Review
                            </button>
                          )}
                          <button
                            className="admin-doc-view"
                            onClick={() => viewVehicleDocument(doc)}
                          >
                            <Eye size={16} />
                            View
                          </button>

                          <button
                            className="admin-doc-download"
                            onClick={() => downloadVehicleDocumentFile(doc)}
                          >
                            <Download size={16} />
                            Download
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                </article>
              ))}
            </div>
          )}
        </>
      )}
      {activeSection === 'businessVehicles' && (
        <>
          {error && <div className="admin-error-message">{error}</div>}
          {loading ? <p className="admin-loading">Loading business vehicles…</p> : businessVehicleGroups.filter((business) => {
            const businessText = [business.business_name, business.owner_name, business.owner_phone, business.owner_email, business.phone_number, ...(business.vehicles || []).map(vehicle => vehicle.vehicle_number)].join(' ').toLowerCase()
            const searchMatch = businessText.includes(normalizedSearch)
            const allDocs = (business.vehicles || []).flatMap(vehicle => latestVehicleDocuments(vehicle.documents || []))
            const statusMatch = statusFilter === 'ALL' || allDocs.some(doc => doc.verification_status === statusFilter)
            return searchMatch && statusMatch
          }).length === 0 ? <p className="admin-empty">No business vehicle submissions found.</p> : (
            <div className="admin-business-vehicle-groups">
              {businessVehicleGroups.filter((business) => {
                const businessText = [business.business_name, business.owner_name, business.owner_phone, business.owner_email, business.phone_number, ...(business.vehicles || []).map(vehicle => vehicle.vehicle_number)].join(' ').toLowerCase()
                const allDocs = (business.vehicles || []).flatMap(vehicle => latestVehicleDocuments(vehicle.documents || []))
                return businessText.includes(normalizedSearch) && (statusFilter === 'ALL' || allDocs.some(doc => doc.verification_status === statusFilter))
              }).map(business => {
                const pending = (business.vehicles || []).reduce((count, vehicle) => count + latestVehicleDocuments(vehicle.documents || []).filter(doc => doc.verification_status === 'PENDING').length, 0)
                return <article className="admin-business-group-card" key={business.id}>
                  <button type="button" className="admin-business-group-header" onClick={() => setExpandedBusinessId(current => current === business.id ? null : business.id)}>
                    <div><h3>{business.business_name}</h3><p>Owner: {business.owner_name || 'Name unavailable'} · {business.owner_phone || business.phone_number || 'Phone unavailable'}</p><small>{business.owner_email || business.email || 'Email unavailable'}{business.city ? ` · ${business.city}` : ''}</small></div>
                    <div className="admin-business-group-counts"><span>{(business.vehicles || []).length} vehicles</span><span className={pending ? 'pending' : 'clear'}>{pending} pending documents</span><strong>{expandedBusinessId === business.id ? '−' : '+'}</strong></div>
                  </button>
                  {expandedBusinessId === business.id && <div className="admin-business-vehicle-expanded">
                    <div className="admin-business-owner-details"><strong>Business contact</strong><p>{business.phone_number || 'Phone unavailable'} · {business.email || 'Email unavailable'}</p><p>{[business.address, business.city, business.state, business.pincode].filter(Boolean).join(', ') || 'Address unavailable'}</p></div>
                    {(business.vehicles || []).map(vehicle => <article className="admin-business-vehicle-item" key={vehicle.id}>
                      <div className="admin-business-vehicle-title"><div><h4>{vehicle.vehicle_number}</h4><small>{vehicle.vehicle_type?.replaceAll('_', ' ')}{vehicle.load_capacity_tonnes ? ` · ${vehicle.load_capacity_tonnes} tonnes` : ''}</small></div><span className={`admin-doc-status ${(vehicle.verification_status || 'pending').toLowerCase()}`}>{vehicle.verification_status || 'PENDING'}</span></div>
                      {vehicle.verification_reason && <p className="admin-business-vehicle-reason"><strong>Vehicle review reason:</strong> {vehicle.verification_reason}</p>}
                      <div className="admin-business-vehicle-docs">{latestVehicleDocuments(vehicle.documents || []).map(doc => <div className="admin-document-row" key={doc.id}><div className="admin-document-title"><FileText size={18}/><div><strong>{documentLabels[doc.document_type] || doc.document_type}</strong><small>{doc.document_file_name || 'Uploaded document'}</small></div></div><span className={`admin-doc-status ${(doc.verification_status || 'pending').toLowerCase()}`}>{doc.verification_status || 'PENDING'}</span><div className="admin-document-actions">{doc.verification_status === 'PENDING' && <button className="admin-review-button" onClick={() => openVehicleReview({ ...doc, business_name: business.business_name, vehicle_number: vehicle.vehicle_number, business_owner_name: business.owner_name })}><ShieldCheck size={16}/> Review</button>}<button className="admin-doc-view" onClick={() => viewVehicleDocument(doc)}><Eye size={16}/> View</button><button className="admin-doc-download" onClick={() => downloadVehicleDocumentFile(doc)}><Download size={16}/> Download</button></div>{doc.rejection_reason && <small className="admin-rejection-reason">Reason: {doc.rejection_reason}</small>}</div>)}</div>
                    </article>)}
                  </div>}
                </article>
              })}
            </div>
          )}
        </>
      )}

      {!loading && activeSection !== 'businessVehicles' && totalRecords > 0 && (
        <div className="admin-pagination">
          <span className="admin-pagination-info">
            Showing {startIndex + 1}–{Math.min(endIndex, totalRecords)} of {totalRecords}
          </span>

          <div className="admin-pagination-buttons">
            <button
              type="button"
              disabled={currentPage === 1}
              onClick={() => setCurrentPage((page) => page - 1)}
            >
              Previous
            </button>

            <span className="admin-page-number">
              Page {currentPage} of {totalPages}
            </span>

            <button
              type="button"
              disabled={currentPage >= totalPages}
              onClick={() => setCurrentPage((page) => page + 1)}
            >
              Next
            </button>
          </div>
        </div>
      )}


      {reviewDoc && createPortal(
        <div className="admin-review-overlay" role="presentation" onClick={(event) => { if (event.target === event.currentTarget) closeReview() }}>
          <section className="admin-review-modal" role="dialog" aria-modal="true" aria-labelledby="admin-review-title">
            <header className="admin-review-modal-header"><div><span className="admin-review-eyebrow">DOCUMENT REVIEW</span><h2 id="admin-review-title">{documentLabels[reviewDoc.document_type] || reviewDoc.document_type}</h2><p>{reviewDoc.document_file_name || 'Uploaded document'}</p></div><button className="admin-modal-close" onClick={closeReview} aria-label="Close review"><X /></button></header>
            <div className="admin-review-preview-message">
              <FileText size={24} />


              <button
                className="admin-doc-view"
                onClick={() => viewDocument(reviewDoc)}
              >
                <Eye size={16} /> Open Document 
              </button>
            </div>
            <div className="admin-review-meta"><span><strong>Driver:</strong> {reviewDoc.driver_name || reviewDoc.full_name || 'Driver'}</span><span><strong>Status:</strong> {reviewDoc.verification_status || 'PENDING'}</span></div>
            {reviewDoc.verification_status === 'PENDING' && <div className="admin-review-decision">
              <div className="admin-decision-buttons"><button className={`admin-approve-choice ${decision === 'VERIFIED' ? 'selected' : ''}`} onClick={() => { setDecision('VERIFIED'); setModalError('') }}><ShieldCheck size={18} /> Approve document</button><button className={`admin-reject-choice ${decision === 'REJECTED' ? 'selected' : ''}`} onClick={() => { setDecision('REJECTED'); setModalError('') }}><ShieldX size={18} /> Reject document</button></div>
              {decision === 'REJECTED' && <label className="admin-rejection-field">Rejection reason <span>*</span><textarea value={rejectionReason} onChange={(e) => setRejectionReason(e.target.value)} placeholder="Explain what is incorrect or missing so the driver can fix it." rows={3} /></label>}
              {decision === 'VERIFIED' && reviewDoc.document_type === 'DRIVING_LICENCE' && <div className="admin-licence-fields"><label>Licence expiry date <span>*</span><input type="date" value={expiryDate} onChange={(e) => setExpiryDate(e.target.value)} /></label><label>Verified licence classes <span>*</span><input value={licenceClasses} onChange={(e) => setLicenceClasses(e.target.value)} placeholder="Example: LMV, HMV" /><small>Enter class codes separated by commas.</small></label></div>}
              {modalError && <div className="admin-error-message">{modalError}</div>}
              <footer className="admin-review-footer"><button className="admin-review-cancel" onClick={closeReview}>Cancel</button><button className="admin-review-submit" disabled={!decision || actionId === reviewDoc.id} onClick={submitDecision}>{actionId === reviewDoc.id ? 'Saving…' : decision === 'REJECTED' ? 'Confirm rejection' : decision === 'VERIFIED' ? 'Confirm approval' : 'Select a decision'}</button></footer>
            </div>}
            {reviewDoc.verification_status !== 'PENDING' && <div className="admin-review-final-status"><strong>Already reviewed:</strong> {reviewDoc.verification_status}{reviewDoc.rejection_reason ? ` — ${reviewDoc.rejection_reason}` : ''}</div>}
          </section>
        </div>,
        document.body
      )}
      {vehicleReviewDoc && createPortal(
        <div
          className="admin-review-overlay"
          role="presentation"
          onClick={(event) => {
            if (event.target === event.currentTarget) {
              closeVehicleReview()
            }
          }}
        >
          <section
            className="admin-review-modal"
            role="dialog"
            aria-modal="true"
          >
            <header className="admin-review-modal-header">
              <div>
                <span className="admin-review-eyebrow">
                  VEHICLE DOCUMENT REVIEW
                </span>

                <h2>
                  {documentLabels[vehicleReviewDoc.document_type] ||
                    vehicleReviewDoc.document_type}
                </h2>

                <p>
                  {vehicleReviewDoc.document_file_name ||
                    'Uploaded document'}
                </p>
              </div>

              <button
                className="admin-modal-close"
                onClick={closeVehicleReview}
                aria-label="Close review"
              >
                <X />
              </button>
            </header>

            <div className="admin-review-meta">
              {vehicleReviewDoc.business_name && <span><strong>Business:</strong> {vehicleReviewDoc.business_name}</span>}
              {vehicleReviewDoc.vehicle_number && <span><strong>Vehicle:</strong> {vehicleReviewDoc.vehicle_number}</span>}
              {vehicleReviewDoc.business_owner_name && <span><strong>Owner:</strong> {vehicleReviewDoc.business_owner_name}</span>}
              <span><strong>Status:</strong> {vehicleReviewDoc.verification_status}</span>
            </div>
            <div className="admin-review-preview-message">
              <FileText size={24} />
              <button className="admin-doc-view" onClick={() => viewVehicleDocument(vehicleReviewDoc)}><Eye size={16}/> Open document</button>
              <button className="admin-doc-download" onClick={() => downloadVehicleDocumentFile(vehicleReviewDoc)}><Download size={16}/> Download</button>
            </div>

            <div className="admin-review-decision">
              <div className="admin-decision-buttons">
                <button
                  className={`admin-approve-choice ${vehicleDecision === 'VERIFIED' ? 'selected' : ''
                    }`}
                  onClick={() => {
                    setVehicleDecision('VERIFIED')
                    setVehicleReviewError('')
                  }}
                >
                  <ShieldCheck size={18} />
                  Approve document
                </button>

                <button
                  className={`admin-reject-choice ${vehicleDecision === 'REJECTED' ? 'selected' : ''
                    }`}
                  onClick={() => {
                    setVehicleDecision('REJECTED')
                    setVehicleReviewError('')
                  }}
                >
                  <ShieldX size={18} />
                  Reject document
                </button>
              </div>

              {vehicleDecision === 'REJECTED' && (
                <label className="admin-rejection-field">
                  Rejection reason <span>*</span>

                  <textarea
                    value={vehicleRejectionReason}
                    onChange={(event) =>
                      setVehicleRejectionReason(event.target.value)
                    }
                    placeholder="Explain what is incorrect or missing."
                    rows={3}
                  />
                </label>
              )}

              {vehicleReviewError && (
                <div className="admin-error-message">
                  {vehicleReviewError}
                </div>
              )}

              <footer className="admin-review-footer">
                <button
                  className="admin-review-cancel"
                  onClick={closeVehicleReview}
                >
                  Cancel
                </button>

                <button
                  className="admin-review-submit"
                  disabled={
                    !vehicleDecision ||
                    actionId === vehicleReviewDoc.id
                  }
                  onClick={submitVehicleDecision}
                >
                  {actionId === vehicleReviewDoc.id
                    ? 'Saving…'
                    : vehicleDecision === 'REJECTED'
                      ? 'Confirm rejection'
                      : vehicleDecision === 'VERIFIED'
                        ? 'Confirm approval'
                        : 'Select a decision'}
                </button>
              </footer>
            </div>
          </section>
        </div>,
        document.body
      )}
    </section>
  )
}
