import { useEffect, useState, useRef } from 'react'
import { Truck, Plus, RefreshCw, Trash2, FileText, Upload } from 'lucide-react'
import { getBusinesses, getVehicles, createVehicle, deactivateVehicle } from './api/auth'
import './BusinessVehicles.css'

const initialForm = {
  business: '',
  vehicle_number: '',
  vehicle_type: 'LORRY',
  other_vehicle_type: '',
  load_capacity_tonnes: '',
  permit_type: 'NATIONAL',
  other_permit_type: '',
  insurance_provider: '',
  insurance_policy_number: '',
  insurance_expiry_date: '',
}

const vehicleTypes = [
  { value: 'LORRY', label: 'Lorry' },
  { value: 'MINI_TRUCK', label: 'Mini Truck' },
  { value: 'TRAILER', label: 'Trailer' },
  { value: 'CONTAINER', label: 'Container' },
  { value: 'TIPPER', label: 'Tipper' },
  { value: 'TANKER', label: 'Tanker' },
  { value: 'OTHER', label: 'Other' },
]

const permitTypes = [
  { value: 'NATIONAL', label: 'National' },
  { value: 'STATE', label: 'State' },
  { value: 'LOCAL', label: 'Local' },
  { value: 'GOODS_CARRIAGE', label: 'Goods Carriage' },
  { value: 'OTHER', label: 'Other' },
]

function latestDocumentForType(documentList, type) {
  return documentList
    .filter((item) => item.document_type === type)
    .sort((a, b) => {
      const dateDiff = new Date(b.uploaded_at || 0) - new Date(a.uploaded_at || 0)
      if (dateDiff !== 0) return dateDiff
      return String(b.id || '').localeCompare(String(a.id || ''), undefined, { numeric: true })
    })[0] || null
}

export default function BusinessVehicles({ accessToken }) {
  const [businesses, setBusinesses] = useState([])
  const [vehicles, setVehicles] = useState([])

  const [form, setForm] = useState(initialForm)
  const [showForm, setShowForm] = useState(false)

  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)

  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [selectedVehicle, setSelectedVehicle] = useState(null)
  const [documents, setDocuments] = useState([])
  const [documentType, setDocumentType] = useState('RC')
  const [documentExpiry, setDocumentExpiry] = useState('')
  const [insuranceProvider, setInsuranceProvider] = useState('')
  const [insurancePolicyNumber, setInsurancePolicyNumber] = useState('')
  const [documentFile, setDocumentFile] = useState(null)
  const [uploadingDocument, setUploadingDocument] = useState(false)
  const [documentError, setDocumentError] = useState('')
  const [documentSuccess, setDocumentSuccess] = useState('')
  const documentFileInputRef = useRef(null)

  async function loadData() {
    try {
      setLoading(true)
      setError('')

      const [businessResponse, vehicleResponse] = await Promise.all([
        getBusinesses(accessToken),
        getVehicles(accessToken),
      ])

      const businessList =
        businessResponse.businesses ||
        businessResponse.business ||
        []

      const vehicleList =
        vehicleResponse.vehicles || []

      setBusinesses(businessList)
      setVehicles(vehicleList)

      setForm((current) => ({
        ...current,
        business:
          current.business ||
          businessList[0]?.id ||
          '',
      }))
    } catch (err) {
      setError(err.message || 'Unable to load business vehicles.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (accessToken) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      loadData()
    }
  }, [accessToken])

  function handleChange(event) {
    const { name, value } = event.target

    setForm((current) => ({
      ...current,
      [name]: value,
    }))

    setError('')
    setSuccess('')
  }

  async function handleSubmit(event) {
    event.preventDefault()

    try {
      setSaving(true)
      setError('')
      setSuccess('')

      const payload = {
        business: form.business,
        vehicle_number: form.vehicle_number
          .replace(/[\s-]+/g, '')
          .toUpperCase(),
        vehicle_type: form.vehicle_type,
        other_vehicle_type:
          form.vehicle_type === 'OTHER'
            ? form.other_vehicle_type.trim()
            : '',
        load_capacity_tonnes:
          Number(form.load_capacity_tonnes),
        permit_type: form.permit_type,
        other_permit_type:
          form.permit_type === 'OTHER'
            ? form.other_permit_type.trim()
            : '',
      }

      await createVehicle(accessToken, payload)

      setSuccess('Vehicle registered successfully.')

      setForm({
        ...initialForm,
        business: form.business,
      })

      setShowForm(false)

      await loadData()
    } catch (err) {
      setError(err.message || 'Unable to register vehicle.')
    } finally {
      setSaving(false)
    }
  }

  async function handleDeactivate(vehicleId) {
    const confirmed = window.confirm(
      'Are you sure you want to deactivate this vehicle?'
    )

    if (!confirmed) return

    try {
      setError('')
      setSuccess('')

      await deactivateVehicle(accessToken, vehicleId)

      setSuccess('Vehicle deactivated successfully.')

      await loadData()
    } catch (err) {
      setError(err.message || 'Unable to deactivate vehicle.')
    }
  }

  async function openDocuments(vehicle) {
    setSelectedVehicle(vehicle)
    setDocuments([])
    setDocumentFile(null)
    setDocumentError('')
    setDocumentSuccess('')
    setError('')
    try {
      const response = await fetch(`/api/vehicles/${vehicle.id}/documents/`, { headers: { Authorization: `Bearer ${accessToken}`, Accept: 'application/json' } })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Unable to load vehicle documents.')
      setDocuments(Array.isArray(data) ? data : data.documents || data.results || [])
    } catch (err) { setError(err.message || 'Unable to load vehicle documents.') }
  }

  async function uploadBusinessDocument(event) {
    event.preventDefault()
    setDocumentError('')
    setDocumentSuccess('')
    if (!selectedVehicle || !documentFile) return
    if (documentFile.size > 5 * 1024 * 1024) { setDocumentError('File size must not exceed 5 MB.'); return }
    const extension = documentFile.name.split('.').pop()?.toLowerCase()
    const header = new Uint8Array(await documentFile.slice(0, 8).arrayBuffer())
    const bytes = new Uint8Array(await documentFile.slice(Math.max(0, documentFile.size - 1024)).arrayBuffer())
    const tailText = new TextDecoder().decode(bytes)
    const isPdf = extension === 'pdf' && documentFile.type === 'application/pdf' && header[0] === 0x25 && header[1] === 0x50 && header[2] === 0x44 && header[3] === 0x46 && tailText.includes('%%EOF')
    const isJpeg = ['jpg', 'jpeg'].includes(extension) && ['image/jpeg', 'image/jpg'].includes(documentFile.type) && header[0] === 0xFF && header[1] === 0xD8 && header[2] === 0xFF
    const isPng = extension === 'png' && documentFile.type === 'image/png' && header[0] === 0x89 && header[1] === 0x50 && header[2] === 0x4E && header[3] === 0x47 && header[4] === 0x0D && header[5] === 0x0A && header[6] === 0x1A && header[7] === 0x0A
    if (!(isPdf || isJpeg || isPng)) { setDocumentError('Invalid file. Upload a genuine PDF, JPG/JPEG or PNG file.'); return }
    const body = new FormData()
    body.append('document_type', documentType)
    body.append('document_file', documentFile)
    if (documentType === 'INSURANCE') {
      if (!insuranceProvider.trim() || !insurancePolicyNumber.trim() || !documentExpiry) {
        setDocumentError('Insurance provider, policy number and expiry date are required.')
        return
      }
      body.append('insurance_provider', insuranceProvider.trim())
      body.append('insurance_policy_number', insurancePolicyNumber.trim())
      body.append('expiry_date', documentExpiry)
    } else if (documentExpiry) {
      body.append('expiry_date', documentExpiry)
    }
    setUploadingDocument(true); setError(''); setSuccess(''); setDocumentError('')
    try {
      const response = await fetch(`/api/vehicles/${selectedVehicle.id}/documents/`, { method: 'POST', headers: { Authorization: `Bearer ${accessToken}` }, body })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || Object.values(data).flat().map(value => Array.isArray(value) ? value.join(' ') : String(value)).join(' ') || 'Document upload failed.')
      await openDocuments(selectedVehicle)
      await loadData()
      setDocumentFile(null); setDocumentExpiry('')
      if (documentType === 'INSURANCE') {
        setInsuranceProvider('')
        setInsurancePolicyNumber('')
      }
      if (documentFileInputRef.current) documentFileInputRef.current.value = ''
      setDocumentSuccess('Document uploaded successfully. It is awaiting Admin verification.')
    } catch (err) { setDocumentError(err.message || 'Document upload failed.') }
    finally { setUploadingDocument(false) }
  }

  async function viewDocument(doc) {
    const tab = window.open('', '_blank')
    if (!tab) { setError('Please allow pop-ups to view documents.'); return }
    tab.document.write('Loading document…')
    try {
      const response = await fetch(`/api/vehicles/documents/${doc.id}/download/`, { headers: { Authorization: `Bearer ${accessToken}` } })
      if (!response.ok) throw new Error('Unable to open document.')
      const blob = await response.blob()
      const url = URL.createObjectURL(blob)
      tab.location.href = url
      window.setTimeout(() => URL.revokeObjectURL(url), 60000)
    } catch (err) { tab.close(); setError(err.message || 'Unable to open document.') }
  }

  async function downloadDocument(doc) {
    try {
      const response = await fetch(`/api/vehicles/documents/${doc.id}/download/`, { headers: { Authorization: `Bearer ${accessToken}` } })
      if (!response.ok) throw new Error('Unable to download document.')
      const blob = await response.blob(); const url = URL.createObjectURL(blob)
      const link = document.createElement('a'); link.href = url; link.download = doc.document_file_name || 'vehicle-document'; link.click(); URL.revokeObjectURL(url)
    } catch (err) { setError(err.message) }
  }

  if (loading) {
    return (
      <section className="business-vehicles-page">
        <p className="business-vehicles-loading">
          Loading business vehicles...
        </p>
      </section>
    )
  }

  return (
    <section className="business-vehicles-page">
      <div className="business-vehicles-header">
        <div className="business-vehicles-title">
          <div className="business-vehicles-icon">
            <Truck size={26} />
          </div>

          <div>
            <h2>Business Vehicles</h2>
            <p>Manage vehicles owned by your business</p>
          </div>
        </div>

        <div className="business-vehicles-actions">
          <button
            type="button"
            className="business-vehicles-refresh"
            onClick={loadData}
          >
            <RefreshCw size={18} />
          </button>

          <button
            type="button"
            className="business-vehicles-add"
            onClick={() => setShowForm((current) => !current)}
          >
            <Plus size={18} />
            {showForm ? 'Close Form' : 'Add Vehicle'}
          </button>
        </div>
      </div>

      {error && (
        <div className="business-vehicles-message error">
          {error}
        </div>
      )}

      {success && (
        <div className="business-vehicles-message success">
          {success}
        </div>
      )}

      {businesses.length === 0 && (
        <div className="business-vehicles-empty">
          <h3>No Business Profile</h3>
          <p>
            Create your Business Profile before registering business vehicles.
          </p>
        </div>
      )}

      {showForm && businesses.length > 0 && (
        <div className="business-vehicles-form-card">
          <h3>Register Business Vehicle</h3>

          <form onSubmit={handleSubmit}>
            <div className="business-vehicles-grid">
              <div className="business-vehicles-field full-width">
                <label>Business *</label>

                <select
                  name="business"
                  value={form.business}
                  onChange={handleChange}
                  required
                >
                  {businesses.map((business) => (
                    <option
                      key={business.id}
                      value={business.id}
                    >
                      {business.business_name}
                    </option>
                  ))}
                </select>
              </div>

              <div className="business-vehicles-field">
                <label>Vehicle Registration Number *</label>

                <input
                  name="vehicle_number"
                  value={form.vehicle_number}
                  onChange={handleChange}
                  placeholder="e.g. TN01AB1234"
                  required
                  maxLength={20}
                />
              </div>

              <div className="business-vehicles-field">
                <label>Vehicle Type *</label>

                <select
                  name="vehicle_type"
                  value={form.vehicle_type}
                  onChange={handleChange}
                  required
                >
                  {vehicleTypes.map((type) => (
                    <option key={type.value} value={type.value}>
                      {type.label}
                    </option>
                  ))}
                </select>
              </div>

              {form.vehicle_type === 'OTHER' && (
                <div className="business-vehicles-field full-width">
                  <label>Specify Vehicle Type *</label>

                  <input
                    name="other_vehicle_type"
                    value={form.other_vehicle_type}
                    onChange={handleChange}
                    required
                  />
                </div>
              )}

              <div className="business-vehicles-field">
                <label>Load Capacity (Tonnes) *</label>

                <input
                  name="load_capacity_tonnes"
                  type="number"
                  min="0.01"
                  step="0.01"
                  value={form.load_capacity_tonnes}
                  onChange={handleChange}
                  required
                />
              </div>

              <div className="business-vehicles-field">
                <label>Permit Type *</label>

                <select
                  name="permit_type"
                  value={form.permit_type}
                  onChange={handleChange}
                  required
                >
                  {permitTypes.map((type) => (
                    <option key={type.value} value={type.value}>
                      {type.label}
                    </option>
                  ))}
                </select>
              </div>

              {form.permit_type === 'OTHER' && (
                <div className="business-vehicles-field full-width">
                  <label>Specify Permit Type *</label>

                  <input
                    name="other_permit_type"
                    value={form.other_permit_type}
                    onChange={handleChange}
                    required
                  />
                </div>
              )}

            </div>

            <div className="business-vehicles-form-actions">
              <button
                type="button"
                className="business-vehicles-cancel"
                onClick={() => setShowForm(false)}
              >
                Cancel
              </button>

              <button
                type="submit"
                className="business-vehicles-submit"
                disabled={saving}
              >
                {saving ? 'Registering...' : 'Register Vehicle'}
              </button>
            </div>
          </form>
        </div>
      )}

      <div className="business-vehicles-summary">
        <strong>{vehicles.length}</strong>
        <span>Registered Vehicles</span>
      </div>

      {vehicles.length === 0 ? (
        <div className="business-vehicles-empty">
          <Truck size={40} />

          <h3>No Vehicles Registered</h3>

          <p>
            Add your first business-owned vehicle to get started.
          </p>
        </div>
      ) : (
        <div className="business-vehicles-list">
          {vehicles.map((vehicle) => (
            <article
              className="business-vehicle-card"
              key={vehicle.id}
            >
              <div className="business-vehicle-card-header">
                <div>
                  <h3>{vehicle.vehicle_number}</h3>

                  <p>
                    {vehicle.vehicle_type === 'OTHER'
                      ? vehicle.other_vehicle_type
                      : vehicleTypes.find(
                        (type) =>
                          type.value === vehicle.vehicle_type
                      )?.label || vehicle.vehicle_type}
                  </p>
                </div>

                <span
                  className={`vehicle-status ${vehicle.verification_status?.toLowerCase()}`}
                >
                  {vehicle.verification_status || 'PENDING'}
                </span>
              </div>

              <div className="business-vehicle-details">
                <div>
                  <span>Capacity</span>
                  <strong>
                    {vehicle.load_capacity_tonnes} tonnes
                  </strong>
                </div>

                <div>
                  <span>Permit</span>
                  <strong>
                    {vehicle.permit_type === 'OTHER'
                      ? vehicle.other_permit_type
                      : permitTypes.find(
                        (type) =>
                          type.value === vehicle.permit_type
                      )?.label || vehicle.permit_type}
                  </strong>
                </div>

                <div>
                  <span>Business</span>
                  <strong>
                    {businesses.find(
                      (business) =>
                        business.id === vehicle.business
                    )?.business_name || 'Business'}
                  </strong>
                </div>
              </div>

              {vehicle.verification_reason && <div className="business-vehicle-review-reason"><strong>Admin reason:</strong> {vehicle.verification_reason}</div>}
              {vehicle.reviewed_at && <p className="business-vehicle-review-date">Reviewed: {new Date(vehicle.reviewed_at).toLocaleString('en-IN')}</p>}
              <div className="business-vehicle-card-footer">
                <button type="button" className="business-vehicle-documents-button" onClick={() => openDocuments(vehicle)}><FileText size={16} /> Manage Documents</button>
                <button
                  type="button"
                  className="business-vehicle-deactivate"
                  onClick={() => handleDeactivate(vehicle.id)}
                >
                  <Trash2 size={16} />
                  Deactivate
                </button>
              </div>
            </article>
          ))}
        </div>
      )}

      {selectedVehicle && <div className="business-vehicle-doc-modal-backdrop" role="presentation" onClick={(event) => { if (event.target === event.currentTarget) setSelectedVehicle(null) }}>
        <section className="business-vehicle-document-panel" role="dialog" aria-modal="true" aria-label="Vehicle document management">
          <header className="business-vehicle-document-heading"><div><h3>Documents</h3><p>{selectedVehicle.vehicle_number}</p></div><button type="button" onClick={() => setSelectedVehicle(null)}>Close</button></header>
          <div className="business-vehicle-document-status-summary">
            {[['RC', 'Registration Certificate (RC)'], ['INSURANCE', 'Insurance'], ['PERMIT', 'Permit']].map(([type, label]) => { const doc = latestDocumentForType(documents, type); return <div className={`business-vehicle-doc-summary ${doc?.verification_status?.toLowerCase() || 'missing'}`} key={type}><span>{label}</span><strong>{doc?.verification_status || (type === 'PERMIT' ? 'OPTIONAL' : 'MISSING')}</strong></div> })}
          </div>
          <p className="business-vehicle-doc-note">
            <strong>RC and Insurance are mandatory. Permit is optional.</strong>
          </p>
          <form onSubmit={uploadBusinessDocument} className="business-vehicle-document-upload business-vehicle-document-upload-clean">
            <label>Document type<select value={documentType} onChange={e => setDocumentType(e.target.value)}><option value="RC">Registration Certificate (RC)</option><option value="INSURANCE">Insurance</option><option value="PERMIT">Permit (optional)</option></select></label>
            <label>Choose file<input ref={documentFileInputRef} type="file" accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png" required onChange={e => { setDocumentFile(e.target.files?.[0] || null); setDocumentError(''); setDocumentSuccess('') }} /><small>PDF, JPG or PNG · Max 5 MB</small></label>
            {documentType === 'INSURANCE' && <>
              <label>Insurance Provider<input value={insuranceProvider} required placeholder="Insurance company" onChange={e => setInsuranceProvider(e.target.value)} /></label>
              <label>Insurance Policy Number<input value={insurancePolicyNumber} required placeholder="Policy number" onChange={e => setInsurancePolicyNumber(e.target.value)} /></label>
              <label>Expiry date<input type="date" value={documentExpiry} required onChange={e => setDocumentExpiry(e.target.value)} /></label>
            </>}
            <button type="submit" disabled={uploadingDocument || !documentFile}><Upload size={15} />{uploadingDocument ? 'Uploading…' : latestDocumentForType(documents, documentType) ? 'Replace document' : 'Upload document'}</button>
          </form>
          {documentError && <div role="alert" className="business-vehicle-document-message error">{documentError}</div>}
          {documentSuccess && <div role="status" className="business-vehicle-document-message success">{documentSuccess}</div>}
          <div className="business-vehicle-document-cards">
            {[['RC', 'Registration Certificate (RC)', true], ['INSURANCE', 'Insurance', true], ['PERMIT', 'Permit', false]].map(([type, label, required]) => {
              const doc = latestDocumentForType(documents, type)
              if (!doc) return null
              return <article className="business-vehicle-document-card" key={type}>
                <div className="business-vehicle-document-card-title"><h4>{label}</h4><span className="latest-upload-badge">Latest upload</span></div>
                <p className="business-vehicle-document-filename">{doc.document_file_name || 'Uploaded document'}</p>
                <strong className={`vehicle-document-status ${doc.verification_status?.toLowerCase() || 'pending'}`}>{doc.verification_status || 'PENDING'}</strong>
                <p className="business-vehicle-document-date">Uploaded: {doc.uploaded_at ? new Date(doc.uploaded_at).toLocaleDateString('en-IN') : 'Date unavailable'}</p>
                {doc.expiry_date && <p className="business-vehicle-document-date">Expires: {new Date(doc.expiry_date).toLocaleDateString('en-IN')}</p>}
                {doc.rejection_reason && <p className="business-vehicle-document-rejection"><strong>Admin reason:</strong> {doc.rejection_reason}</p>}
                {doc.verified_at && <p className="business-vehicle-document-date">Reviewed: {new Date(doc.verified_at).toLocaleString('en-IN')}</p>}
                <div className="business-vehicle-document-actions"><button type="button" onClick={() => viewDocument(doc)}>View document</button><button type="button" onClick={() => downloadDocument(doc)}>Download</button></div>
              </article>
            })}
          </div>
        </section>
      </div>}
    </section>
  )
}