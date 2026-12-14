import { useEffect, useMemo, useRef, useState } from 'react'
import { Truck, Plus, RefreshCw, Upload, FileText, CheckCircle2, Clock3 } from 'lucide-react'
import './Vehicles.css'

const API = '/api/vehicles/'
const REQUIRED_DOCS = [
  ['RC', 'Registration Certificate (RC)'],
  ['INSURANCE', 'Insurance'],
  ['PERMIT', 'Permit'],
]

async function api(endpoint, token, options = {}) {
  const headers = {
    Accept: 'application/json',
    ...(options.headers || {}),
  }
  if (token) headers.Authorization = `Bearer ${token}`

  const response = await fetch(`${API}${endpoint}`, { ...options, headers })
  const isJson = response.headers.get('content-type')?.includes('application/json')
  const data = isJson ? await response.json() : {}

  if (!response.ok) {
    const details = data.detail || Object.values(data).flat().join(' ')
    throw new Error(typeof details === 'string' && details ? details : `Request failed (${response.status})`)
  }
  return data
}

const vehicleTypes = [
  ['LORRY', 'Lorry'], ['MINI_TRUCK', 'Mini Truck'], ['TRAILER', 'Trailer'],
  ['CONTAINER', 'Container'], ['TIPPER', 'Tipper'], ['TANKER', 'Tanker'], ['OTHER', 'Other'],
]
const permitTypes = [
  ['NATIONAL', 'National'], ['STATE', 'State'], ['LOCAL', 'Local'],
  ['GOODS_CARRIAGE', 'Goods Carriage'], ['OTHER', 'Other'],
]

const initialForm = {
  vehicle_number: '',
  vehicle_type: 'LORRY',
  other_vehicle_type: '',
  load_capacity_tonnes: '',
  permit_type: 'LOCAL',
  other_permit_type: '',
}

function getDocumentType(doc) {
  return String(doc?.document_type || '').toUpperCase()
}

function statusClass(value) {
  return String(value || 'PENDING').toLowerCase().replaceAll(' ', '-')
}

export default function DriverVehicles({ accessToken }) {
  const [vehicles, setVehicles] = useState([])
  const [profile, setProfile] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [showForm, setShowForm] = useState(false)
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState('')
  const [selectedVehicle, setSelectedVehicle] = useState(null)
  const [documents, setDocuments] = useState([])
  const [docType, setDocType] = useState('RC')
  const [file, setFile] = useState(null)
  const [insuranceProvider, setInsuranceProvider] = useState('')
  const [insurancePolicyNumber, setInsurancePolicyNumber] = useState('')
  const [insuranceExpiryDate, setInsuranceExpiryDate] = useState('')
  const [uploading, setUploading] = useState(false)
  const fileInputRef = useRef(null)
  const [form, setForm] = useState(initialForm)

  async function refresh() {
    setLoading(true)
    setError('')
    try {
      const [list, driverResponse] = await Promise.all([
        api('list/', accessToken),
        fetch('/api/drivers/profile/', {
          headers: { Accept: 'application/json', Authorization: `Bearer ${accessToken}` },
        }),
      ])
      const driverData = await driverResponse.json()
      if (!driverResponse.ok) throw new Error(driverData.detail || 'Unable to load driver profile.')
      setVehicles(list.vehicles || list.results || [])
      setProfile(driverData)
    } catch (e) {
      setError(e.message || 'Unable to load vehicles.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { refresh() }, [accessToken])

  function change(key, value) {
    setForm(previous => ({ ...previous, [key]: value }))
  }

  async function submitVehicle(event) {
    event.preventDefault()
    setError('')
    setMessage('')
    if (!profile?.id) {
      setError('Your driver profile is required before registering a vehicle. Complete your profile first.')
      return
    }

    setSaving(true)
    try {
      const payload = {
        ...form,
        owner_driver: profile.id,
        load_capacity_tonnes: Number(form.load_capacity_tonnes),
      }
      const result = await api('create/', accessToken, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      const createdVehicle = result.vehicle || result
      setVehicles(previous => [createdVehicle, ...previous])
      setShowForm(false)
      setSelectedVehicle(createdVehicle)
      setDocuments([])
      setMessage('Vehicle registered. Upload RC, Insurance and Permit to complete its document checklist.')
      setForm(initialForm)
    } catch (e) {
      setError(e.message || 'Vehicle registration failed.')
    } finally {
      setSaving(false)
    }
  }

  async function openDocuments(vehicle) {
    setSelectedVehicle(vehicle)
    setDocuments([])
    setFile(null)
    setError('')
    setMessage('')
    try {
      const result = await api(`${vehicle.id}/documents/`, accessToken)
      setDocuments(Array.isArray(result) ? result : result.documents || result.results || [])
    } catch (e) {
      setError(e.message || 'Unable to load vehicle documents.')
    }
  }

  const uploadedTypes = useMemo(
    () => new Set(documents.map(getDocumentType)),
    [documents],
  )
  const missingDocs = REQUIRED_DOCS.filter(([type]) => !uploadedTypes.has(type))
  const allDocsUploaded = missingDocs.length === 0

  async function uploadDocument(event) {
    event.preventDefault()

    if (!file || !selectedVehicle) return

    // Maximum file size: 5 MB
    if (file.size > 5 * 1024 * 1024) {
      setError('File size must not exceed 5 MB.')
      return
    }

    // Check actual file contents, not just the filename
    const header = new Uint8Array(await file.slice(0, 8).arrayBuffer())

    const isPDF =
      header[0] === 0x25 &&
      header[1] === 0x50 &&
      header[2] === 0x44 &&
      header[3] === 0x46 &&
      header[4] === 0x2D

    const isJPG =
      header[0] === 0xFF &&
      header[1] === 0xD8 &&
      header[2] === 0xFF

    const isPNG =
      header[0] === 0x89 &&
      header[1] === 0x50 &&
      header[2] === 0x4E &&
      header[3] === 0x47 &&
      header[4] === 0x0D &&
      header[5] === 0x0A &&
      header[6] === 0x1A &&
      header[7] === 0x0A

    if (!isPDF && !isJPG && !isPNG) {
      setError('Invalid file. Only genuine PDF, JPG, JPEG and PNG files are allowed.')
      return
    }

    const body = new FormData()
    body.append('document_type', docType)
    body.append('document_file', file)

    if (docType === 'INSURANCE') {
      if (!insuranceProvider.trim() || !insurancePolicyNumber.trim() || !insuranceExpiryDate) {
        setError('Enter the insurance provider, policy number and expiry date before uploading.')
        return
      }
      body.append('insurance_provider', insuranceProvider.trim())
      body.append('insurance_policy_number', insurancePolicyNumber.trim())
      body.append('expiry_date', insuranceExpiryDate)
    }

    setUploading(true)
    setError('')
    setMessage('')

    try {
      await api(`${selectedVehicle.id}/documents/`, accessToken, {
        method: 'POST',
        body,
      })

      // Refresh from backend: its list endpoint returns only latest versions.
      const latestResult = await api(`${selectedVehicle.id}/documents/`, accessToken)
      const latestDocuments = Array.isArray(latestResult)
        ? latestResult
        : latestResult.documents || latestResult.results || []
      setDocuments(latestDocuments)

      // Refresh vehicle status so a reset to Pending is reflected.
      const vehicleResult = await api('list/', accessToken)
      const refreshedVehicles = vehicleResult.vehicles || vehicleResult.results || []
      setVehicles(refreshedVehicles)
      const refreshedSelectedVehicle = refreshedVehicles.find(item => item.id === selectedVehicle.id)
      if (refreshedSelectedVehicle) setSelectedVehicle(refreshedSelectedVehicle)

      setFile(null)
      if (fileInputRef.current) fileInputRef.current.value = ''
      if (docType === 'INSURANCE') {
        setInsuranceProvider('')
        setInsurancePolicyNumber('')
        setInsuranceExpiryDate('')
      }
      setMessage('Document uploaded successfully. Verification status is pending.')
    } catch (e) {
      setError(e.message || 'Document upload failed.')
    } finally {
      setUploading(false)
    }
  }


  async function openOrDownloadDocument(document, mode) {
    setError('')
    try {
      const response = await fetch(`${API}documents/${document.id}/download/`, {
        headers: { Authorization: `Bearer ${accessToken}` },
      })
      if (!response.ok) {
        let data = {}
        try { data = await response.json() } catch {}
        throw new Error(data.detail || 'Unable to retrieve document.')
      }
      const blob = await response.blob()
      const objectUrl = window.URL.createObjectURL(blob)

      if (mode === 'view') {
        const preview = window.open(objectUrl, '_blank')
        if (!preview) {
          window.URL.revokeObjectURL(objectUrl)
          throw new Error('Please allow pop-ups to view the document.')
        }
        window.setTimeout(() => window.URL.revokeObjectURL(objectUrl), 60000)
      } else {
        const link = document.createElement('a')
        link.href = objectUrl
        link.download = document.document_file_name || 'vehicle-document'
        document.body.appendChild(link)
        link.click()
        link.remove()
        window.setTimeout(() => window.URL.revokeObjectURL(objectUrl), 1000)
      }
    } catch (e) {
      setError(e.message || `Unable to ${mode} document.`)
    }
  }

  return (
    <section className="vehicles-page">
      <header className="vehicles-heading">
        <div>
          <h2>My Vehicles</h2>
          <p>Register and manage your vehicles.</p>
        </div>
        <div className="vehicles-heading-actions">
          <button className="vehicles-refresh" onClick={refresh} title="Refresh" aria-label="Refresh vehicles">
            <RefreshCw size={16} />
          </button>
          <button className="vehicles-primary" onClick={() => { setShowForm(value => !value); setSelectedVehicle(null) }}>
            <Plus size={16} /> {showForm ? 'Close' : 'Register vehicle'}
          </button>
        </div>
      </header>

      {error && <div className="vehicles-alert error" role="alert">{error}</div>}
      {message && <div className="vehicles-alert success" role="status">{message}</div>}

      {showForm && (
        <form className="vehicle-form" onSubmit={submitVehicle}>
          <h3>Register vehicle</h3>
          <div className="vehicle-form-grid">
            <label>Registration number
              <input required value={form.vehicle_number} onChange={event => change('vehicle_number', event.target.value.toUpperCase())} placeholder="e.g. TN01AB1234" />
            </label>
            <label>Vehicle type
              <select value={form.vehicle_type} onChange={event => change('vehicle_type', event.target.value)}>
                {vehicleTypes.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
            </label>
            {form.vehicle_type === 'OTHER' && <label>Specify vehicle type
              <input required value={form.other_vehicle_type} onChange={event => change('other_vehicle_type', event.target.value)} />
            </label>}
            <label>Load capacity (tonnes)
              <input required type="number" min="0.01" step="0.01" value={form.load_capacity_tonnes} onChange={event => change('load_capacity_tonnes', event.target.value)} placeholder="e.g. 5" />
            </label>
            <label>Permit type
              <select value={form.permit_type} onChange={event => change('permit_type', event.target.value)}>
                {permitTypes.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
            </label>
            {form.permit_type === 'OTHER' && <label>Specify permit type
              <input required value={form.other_permit_type} onChange={event => change('other_permit_type', event.target.value)} />
            </label>}
          </div>
          <p className="vehicle-help">Registering a vehicle does not make it eligible for assignment. Upload the three required documents and wait for Admin verification.</p>
          <button className="vehicles-primary" disabled={saving}>{saving ? 'Registering…' : 'Register vehicle'}</button>
        </form>
      )}

      {loading ? (
        <div className="vehicles-empty">Loading vehicles…</div>
      ) : vehicles.length === 0 ? (
        <div className="vehicles-empty">
          <Truck size={34} />
          <h3>No vehicles registered</h3>
          <p>Register your vehicle to begin its document verification.</p>
          <button className="vehicles-primary" onClick={() => setShowForm(true)}>Register your first vehicle</button>
        </div>
      ) : (
        <div className="vehicles-list">
          {vehicles.map(vehicle => (
            <article className="vehicle-card" key={vehicle.id}>
              <div className="vehicle-card-top">
                <div className="vehicle-icon"><Truck size={20} /></div>
                <div className="vehicle-card-title">
                  <h3>{vehicle.vehicle_number}</h3>
                  <p>{vehicle.other_vehicle_type || vehicleTypes.find(item => item[0] === vehicle.vehicle_type)?.[1] || vehicle.vehicle_type}</p>
                </div>
                <span className={`vehicle-status ${statusClass(vehicle.verification_status)}`}>{vehicle.verification_status || 'PENDING'}</span>
              </div>
              <div className="vehicle-details">
                <span><b>Capacity</b>{vehicle.load_capacity_tonnes} tonnes</span>
                <span><b>Permit</b>{vehicle.other_permit_type || permitTypes.find(item => item[0] === vehicle.permit_type)?.[1] || vehicle.permit_type}</span>
              </div>
              <button className="vehicle-secondary" onClick={() => openDocuments(vehicle)}>
                <FileText size={15} /> Manage documents
              </button>
            </article>
          ))}
        </div>
      )}

      {selectedVehicle && (
        <section className="vehicle-documents">
          <div className="vehicle-doc-heading">
            <div>
              <h3>Documents</h3>
              <p>{selectedVehicle.vehicle_number}</p>
            </div>
            <button className="vehicle-secondary" onClick={() => setSelectedVehicle(null)}>Close</button>
          </div>

          <div className="vehicle-doc-checklist">
            {REQUIRED_DOCS.map(([type, label]) => {
              const document = documents.find(item => getDocumentType(item) === type)
              const optional = type === 'PERMIT'
              const uploaded = Boolean(document)
              return (
                <div className={`vehicle-doc-check ${uploaded ? 'complete' : 'missing'}`} key={type}>
                  {uploaded ? <CheckCircle2 size={17} /> : <Clock3 size={17} />}
                  <span>{label}</span>
                  <strong>{uploaded
                    ? (document.verification_status || 'PENDING')
                    : (optional ? 'Optional' : 'Required')}</strong>
                </div>
              )
            })}
          </div>

          <form className="vehicle-doc-form" onSubmit={uploadDocument}>
            <label>Document type
              <select value={docType} onChange={event => setDocType(event.target.value)}>
                {REQUIRED_DOCS.map(([value, label]) => {
                  const existing = documents.find(item => getDocumentType(item) === value)
                  return <option key={value} value={value}>{label}</option>
                })}
              </select>
            </label>
            {docType === 'INSURANCE' && (
              <>
                <label>Insurance provider
                  <input required value={insuranceProvider} onChange={event => setInsuranceProvider(event.target.value)} placeholder="e.g. ABC General Insurance" />
                </label>
                <label>Insurance policy number
                  <input required value={insurancePolicyNumber} onChange={event => setInsurancePolicyNumber(event.target.value)} placeholder="Enter policy number" />
                </label>
                <label>Insurance expiry date
                  <input required type="date" min={new Date().toISOString().slice(0, 10)} value={insuranceExpiryDate} onChange={event => setInsuranceExpiryDate(event.target.value)} />
                </label>
              </>
            )}
            <label>Choose file
              <input ref={fileInputRef} required type="file" accept=".pdf,.jpg,.jpeg,.png" onChange={event => setFile(event.target.files?.[0] || null)} />
              <small>PDF, JPG or PNG. Use dummy files for testing.</small>
            </label>
            <button className="vehicles-primary" disabled={uploading || !file}>
              <Upload size={15} /> {uploading ? 'Uploading…' : (documents.some(item => getDocumentType(item) === docType) ? 'Replace document' : 'Upload')}
            </button>
          </form>

          {documents.length > 0 && (
            <div className="vehicle-doc-list">
              {REQUIRED_DOCS.map(([type, label]) => {
                const doc = documents.find(item => getDocumentType(item) === type)
                if (!doc) return null
                return (
                  <article className="vehicle-document-group" key={type}>
                    <div className="vehicle-document-info">
                      <div className="vehicle-document-heading">
                        <strong>{label}</strong>
                        <span className="vehicle-document-current">Latest upload</span>
                      </div>
                      <small>{doc.document_file_name || 'Uploaded document'}</small>
                      <small className={`vehicle-document-status ${statusClass(doc.verification_status)}`}>
                        {doc.verification_status || 'Status unavailable'}
                      </small>
                      <small>Uploaded: {doc.uploaded_at ? new Date(doc.uploaded_at).toLocaleDateString('en-IN') : 'Date unavailable'}</small>
                      {doc.rejection_reason && <small className="vehicle-document-rejection">Reason: {doc.rejection_reason}</small>}
                      <div className="vehicle-document-actions">
                        <button type="button" className="vehicle-secondary" onClick={() => openOrDownloadDocument(doc, 'view')}>View document</button>
                        <button type="button" className="vehicle-secondary" onClick={() => openOrDownloadDocument(doc, 'download')}>Download</button>
                      </div>
                    </div>
                  </article>
                )
              })}
            </div>
          )}
        </section>
      )}
    </section>
  )
}
