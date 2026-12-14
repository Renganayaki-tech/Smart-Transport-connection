import { useEffect, useMemo, useState } from 'react'
import { createPortal } from 'react-dom'
import { Search, Plus, RefreshCw, Truck, MapPin, CalendarDays, X, Eye, Filter, Building2, Clock3 } from 'lucide-react'
import './TripsWorkspace.css'

const API = '/api/trips/'
const BUSINESS_API = '/api/businesses/list/'
const statuses = ['DRAFT', 'ASSIGNED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED']
const statusLabel = { DRAFT: 'Draft', ASSIGNED: 'Assigned', IN_PROGRESS: 'In progress', COMPLETED: 'Completed', CANCELLED: 'Cancelled' }
const money = value => new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(Number(value || 0))
const date = value => value ? new Date(value).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' }) : '—'
const emptyForm = { business: '', customer_name: '', customer_phone: '', pickup_location: '', drop_location: '', goods_description: '', load_quantity: '', quantity_unit: 'TONNES', load_weight_tonnes: '', agreed_rent: '', start_date: '', start_time: '', end_date: '', end_time: '', notes: '' }

async function request(url, token, options = {}) {
  const response = await fetch(url, { ...options, headers: { Accept: 'application/json', ...(options.body ? { 'Content-Type': 'application/json' } : {}), Authorization: `Bearer ${token}`, ...options.headers } })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    const messages = Object.values(data || {}).flat().filter(Boolean)
    throw new Error(data.detail || messages.join(' ') || `Request failed (${response.status})`)
  }
  return data
}
function list(data) { return Array.isArray(data) ? data : data.results || [] }
function splitLocalDateTime(value) {
  if (!value) return { date: '', time: '' }
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) return { date: '', time: '' }
  const pad = number => String(number).padStart(2, '0')
  return {
    date: `${parsed.getFullYear()}-${pad(parsed.getMonth() + 1)}-${pad(parsed.getDate())}`,
    time: `${pad(parsed.getHours())}:${pad(parsed.getMinutes())}`,
  }
}
function localDateTime(dateValue, timeValue) {
  if (!dateValue || !timeValue) return ''
  const value = new Date(`${dateValue}T${timeValue}:00`)
  return Number.isNaN(value.getTime()) ? '' : value.toISOString()
}

export default function TripsWorkspace({ accessToken, role = 'BUSINESS_OWNER', historyOnly = false }) {
  const [trips, setTrips] = useState([])
  const [businesses, setBusinesses] = useState([])
  const [loading, setLoading] = useState(true)
  const [businessLoading, setBusinessLoading] = useState(false)
  const [error, setError] = useState('')
  const [formError, setFormError] = useState('')
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState('ALL')
  const [selected, setSelected] = useState(null)
  const [showForm, setShowForm] = useState(false)
  const [editingTrip, setEditingTrip] = useState(null)
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState('')
  const [form, setForm] = useState(emptyForm)
  const [assignmentOpen, setAssignmentOpen] = useState(false)
  const [assignmentOptions, setAssignmentOptions] = useState([])
  const [assignmentDriver, setAssignmentDriver] = useState('')
  const [assignmentVehicle, setAssignmentVehicle] = useState('')
  const [assignmentLoading, setAssignmentLoading] = useState(false)
  const [assignmentError, setAssignmentError] = useState('')
  const [confirmCancelTrip, setConfirmCancelTrip] = useState(null)

  const isAdmin = role === 'ADMIN'
  const isDriver = role === 'DRIVER'
  const canManage = role === 'BUSINESS_OWNER'
  const endpoint = isAdmin ? `${API}admin/` : isDriver ? `${API}driver/` : API
  const pageTitle = historyOnly ? 'Trip History' : isAdmin ? 'Manage Trips' : isDriver ? 'My Trips' : 'Trips'
  const pageDescription = historyOnly ? 'Review completed and cancelled trips from your trip records.' : isAdmin ? 'Monitor trip activity across all registered businesses.' : isDriver ? 'View trips assigned to you and their latest status.' : 'Create, assign and manage your business trips from one place.'

  async function load() {
    setLoading(true); setError('')
    try { setTrips(list(await request(endpoint, accessToken))) }
    catch (exception) { setError(exception.message) }
    finally { setLoading(false) }
  }

  async function loadBusinesses() {
    setBusinessLoading(true); setFormError('')
    try {
      const response = await request(BUSINESS_API, accessToken)
      const owned = list(response.businesses ?? response).filter(item => item.is_active !== false)
      setBusinesses(owned)
      if (owned.length === 1) setForm(current => ({ ...current, business: String(owned[0].id) }))
    } catch (exception) {
      setFormError(`Could not load your businesses: ${exception.message}`)
    } finally { setBusinessLoading(false) }
  }

  useEffect(() => { load() }, [accessToken, endpoint])
  useEffect(() => {
    if (!showForm) return undefined
    loadBusinesses()
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const onKeyDown = event => { if (event.key === 'Escape' && !saving) setShowForm(false) }
    window.addEventListener('keydown', onKeyDown)
    return () => { document.body.style.overflow = previousOverflow; window.removeEventListener('keydown', onKeyDown) }
  }, [showForm])

  const historyStatuses = ['COMPLETED', 'CANCELLED']
  const pageTrips = historyOnly ? trips.filter(trip => historyStatuses.includes(trip.status)) : trips
  const filtered = useMemo(() => pageTrips.filter(trip => (historyOnly ? (filter === 'ALL' || trip.status === filter) : (filter === 'ALL' || trip.status === filter)) && (`${trip.customer_name || ''} ${trip.pickup_location || ''} ${trip.drop_location || ''} ${trip.goods_description || ''} ${trip.business_name || ''} ${trip.id || ''}`).toLowerCase().includes(query.toLowerCase())), [pageTrips, filter, query, historyOnly])
  const counts = useMemo(() => Object.fromEntries(statuses.map(status => [status, trips.filter(trip => trip.status === status).length])), [trips])

  function updateForm(field, value) { setForm(current => ({ ...current, [field]: value })) }

  async function create(event) {
    event.preventDefault(); setSaving(true); setFormError('')
    const start = localDateTime(form.start_date, form.start_time)
    const end = localDateTime(form.end_date, form.end_time)
    if (!form.business) { setFormError('Please select a business.'); setSaving(false); return }
    if (!start || !end) { setFormError('Please enter both a date and time for the planned start and end.'); setSaving(false); return }
    if (new Date(end) <= new Date(start)) { setFormError('Planned end must be later than planned start.'); setSaving(false); return }
    try {
      const payload = {
        business: form.business,
        customer_name: form.customer_name.trim(),
        customer_phone: form.customer_phone.trim(),
        pickup_location: form.pickup_location.trim(),
        drop_location: form.drop_location.trim(),
        goods_description: form.goods_description.trim(),
        load_quantity: Number(form.load_quantity),
        quantity_unit: form.quantity_unit,
        load_weight_tonnes: ['BAGS', 'PIECES', 'OTHER'].includes(form.quantity_unit) && form.load_weight_tonnes ? Number(form.load_weight_tonnes) : null,
        agreed_rent: Number(form.agreed_rent),
        planned_start_datetime: start,
        planned_end_datetime: end,
        notes: form.notes.trim(),
      }
      await request(editingTrip ? `${API}${editingTrip.id}/` : API, accessToken, { method: editingTrip ? 'PATCH' : 'POST', body: JSON.stringify(payload) })
      setShowForm(false); setEditingTrip(null); setForm(emptyForm)
      setMessage(editingTrip ? 'Draft trip updated successfully.' : 'Trip created successfully.')
      setSelected(null); await load()
    } catch (exception) { setFormError(exception.message) }
    finally { setSaving(false) }
  }

  function openEditDraft(trip) {
    const start = splitLocalDateTime(trip.planned_start_datetime)
    const end = splitLocalDateTime(trip.planned_end_datetime)
    setEditingTrip(trip)
    setForm({
      business: String(trip.business || trip.business_id || ''),
      customer_name: trip.customer_name || '',
      customer_phone: trip.customer_phone || '',
      pickup_location: trip.pickup_location || '',
      drop_location: trip.drop_location || '',
      goods_description: trip.goods_description || '',
      load_quantity: String(trip.load_quantity ?? ''),
      quantity_unit: trip.quantity_unit || 'TONNES',
      load_weight_tonnes: String(trip.load_weight_tonnes ?? ''),
      agreed_rent: String(trip.agreed_rent ?? ''),
      start_date: start.date,
      start_time: start.time,
      end_date: end.date,
      end_time: end.time,
      notes: trip.notes || '',
    })
    setFormError('')
    setSelected(null)
    setShowForm(true)
  }

  async function changeStatus(trip, status) {
    try { await request(`${API}${trip.id}/status/`, accessToken, { method: 'POST', body: JSON.stringify({ status }) }); setMessage(`Trip marked ${statusLabel[status].toLowerCase()}.`); setSelected(null); await load() }
    catch (exception) { setError(exception.message) }
  }

  async function openAssignment(trip) {
    setAssignmentOpen(true); setAssignmentLoading(true); setAssignmentError('');
    setAssignmentDriver(''); setAssignmentVehicle('');
    try {
      const data = await request(`${API}${trip.id}/assignment-options/`, accessToken);
      setAssignmentOptions(data.drivers || []);
    } catch (exception) { setAssignmentError(exception.message); setAssignmentOptions([]) }
    finally { setAssignmentLoading(false) }
  }

  async function submitAssignment() {
    if (!assignmentDriver || !assignmentVehicle || !selected) { setAssignmentError('Select both a driver and a vehicle.'); return }
    setAssignmentLoading(true); setAssignmentError('');
    try {
      await request(`${API}${selected.id}/assign/`, accessToken, { method: 'POST', body: JSON.stringify({ driver: assignmentDriver, vehicle: assignmentVehicle }) });
      setAssignmentOpen(false); setSelected(null); setMessage('Trip assigned successfully.'); await load();
    } catch (exception) { setAssignmentError(exception.message) }
    finally { setAssignmentLoading(false) }
  }

  const selectedAssignmentDriver = assignmentOptions.find(item => item.id === assignmentDriver)
  const assignmentDialog = assignmentOpen ? createPortal(
    <div className="tw-overlay" onMouseDown={event => event.target === event.currentTarget && !assignmentLoading && setAssignmentOpen(false)}>
      <div className="tw-modal tw-detail tw-assignment-modal">
        <div className="tw-modal-head"><div><span className="tw-eyebrow">TRIP ASSIGNMENT</span><h2>Choose driver and vehicle</h2><p>Only currently eligible combinations are listed.</p></div><button type="button" className="tw-icon-btn" onClick={() => setAssignmentOpen(false)} aria-label="Close assignment"><X /></button></div>
        {assignmentError && <div className="tw-error" role="alert">{assignmentError}</div>}
        {assignmentLoading && !assignmentOptions.length ? <div className="tw-state">Checking driver and vehicle eligibility…</div> : <div className="tw-form-grid">
          <label className="tw-wide">Eligible driver<select value={assignmentDriver} onChange={event => { setAssignmentDriver(event.target.value); setAssignmentVehicle('') }}><option value="">Select driver</option>{assignmentOptions.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
          <label className="tw-wide">Approved vehicle<select value={assignmentVehicle} onChange={event => setAssignmentVehicle(event.target.value)} disabled={!selectedAssignmentDriver}><option value="">Select vehicle</option>{(selectedAssignmentDriver?.vehicles || []).map(vehicle => <option key={vehicle.id} value={vehicle.id}>{vehicle.vehicle_number} · {vehicle.vehicle_type} · {vehicle.load_capacity_tonnes} tonnes · {vehicle.ownership}</option>)}</select></label>
          {!assignmentLoading && !assignmentOptions.length && <p className="tw-field-help tw-wide">No driver/vehicle combination currently meets the association, document, licence, approval, capacity and schedule checks.</p>}
        </div>}
        <div className="tw-modal-actions"><button type="button" className="tw-btn tw-btn-light" onClick={() => setAssignmentOpen(false)} disabled={assignmentLoading}>Close</button><button type="button" className="tw-btn tw-btn-primary" onClick={submitAssignment} disabled={assignmentLoading || !assignmentDriver || !assignmentVehicle}>{assignmentLoading ? 'Assigning…' : 'Assign trip'}</button></div>
      </div>
    </div>, document.body
  ) : null

  const formDialog = showForm && canManage && !historyOnly ? createPortal(
    <div className="tw-overlay tw-form-overlay" onMouseDown={event => event.target === event.currentTarget && !saving && setShowForm(false)}>
      <form className="tw-modal tw-create-modal" onSubmit={create}>
        <div className="tw-modal-head tw-sticky-modal-head">
          <div><span className="tw-eyebrow">FLEET OPERATIONS · NEW RECORD</span><h2>{editingTrip ? 'Edit draft trip' : 'Create a new trip'}</h2><p>Enter the customer, load and planned schedule details.</p></div>
          <button type="button" className="tw-icon-btn" onClick={() => setShowForm(false)} disabled={saving} aria-label="Close create trip form"><X /></button>
        </div>
        {formError && <div className="tw-error tw-form-error" role="alert">{formError}</div>}
        <div className="tw-form-section"><div className="tw-form-section-title"><Building2 size={17} /> Business and customer</div>
          <div className="tw-form-grid">
            <label className="tw-wide">Business<select required value={form.business} onChange={event => updateForm('business', event.target.value)} disabled={businessLoading || businesses.length === 0}><option value="">{businessLoading ? 'Loading your businesses…' : businesses.length ? 'Select a business' : 'No active business found'}</option>{businesses.map(business => <option key={business.id} value={business.id}>{business.business_name}{business.city ? ` · ${business.city}` : ''}</option>)}</select><small className="tw-field-help">Choose the business responsible for this trip. Its ID is filled automatically.</small></label>
            <label>Customer name<input required maxLength="150" value={form.customer_name} onChange={event => updateForm('customer_name', event.target.value)} placeholder="Enter customer name" /></label>
            <label>Customer phone<input type="tel" maxLength="20" value={form.customer_phone} onChange={event => updateForm('customer_phone', event.target.value)} placeholder="Optional contact number" /></label>
          </div>
        </div>
        <div className="tw-form-section"><div className="tw-form-section-title"><Truck size={17} /> Load and route</div>
          <div className="tw-form-grid">
            <label className="tw-wide">Goods description<input required maxLength="255" value={form.goods_description} onChange={event => updateForm('goods_description', event.target.value)} placeholder="e.g. Textile boxes" /></label>
            <label>Pickup location<input required value={form.pickup_location} onChange={event => updateForm('pickup_location', event.target.value)} placeholder="e.g. Chennai" /></label>
            <label>Drop location<input required value={form.drop_location} onChange={event => updateForm('drop_location', event.target.value)} placeholder="e.g. Coimbatore" /></label>
            <label>Quantity<input type="number" min="0.01" step="0.01" required value={form.load_quantity} onChange={event => updateForm('load_quantity', event.target.value)} placeholder="Enter quantity" /></label>
            <label>Unit<select value={form.quantity_unit} onChange={event => updateForm('quantity_unit', event.target.value)}>{['TONNES', 'KG', 'BAGS', 'PIECES', 'OTHER'].map(unit => <option key={unit} value={unit}>{unit}</option>)}</select></label>
            {['BAGS', 'PIECES', 'OTHER'].includes(form.quantity_unit) && <label>Total load weight (tonnes)<input type="number" min="0.001" step="0.001" value={form.load_weight_tonnes || ''} onChange={event => updateForm('load_weight_tonnes', event.target.value)} placeholder="Required before assignment" /></label>}
            <label className="tw-wide">Agreed rent (₹)<input type="number" min="0" step="0.01" required value={form.agreed_rent} onChange={event => updateForm('agreed_rent', event.target.value)} placeholder="Enter agreed trip rent" /></label>
          </div>
        </div>
        <div className="tw-form-section"><div className="tw-form-section-title"><CalendarDays size={17} /> Planned schedule</div>
          <div className="tw-form-grid tw-schedule-grid">
            <label>Planned start date<input type="date" required value={form.start_date} onChange={event => updateForm('start_date', event.target.value)} /></label>
            <label>Planned start time<input type="time" required value={form.start_time} onChange={event => updateForm('start_time', event.target.value)} /></label>
            <label>Planned end date<input type="date" required min={form.start_date || undefined} value={form.end_date} onChange={event => updateForm('end_date', event.target.value)} /></label>
            <label>Planned end time<input type="time" required value={form.end_time} onChange={event => updateForm('end_time', event.target.value)} /></label>
          </div>
          <p className="tw-field-help tw-schedule-help"><Clock3 size={14} /> End date and time must be later than the start date and time.</p>
        </div>
        <div className="tw-form-section"><div className="tw-form-section-title">Additional notes</div><div className="tw-form-grid"><label className="tw-wide">Notes<textarea rows="3" value={form.notes} onChange={event => updateForm('notes', event.target.value)} placeholder="Optional instructions or trip notes" /></label></div></div>
        <div className="tw-modal-actions tw-sticky-modal-actions"><button type="button" className="tw-btn tw-btn-light" onClick={() => setShowForm(false)} disabled={saving}>Cancel</button><button className="tw-btn tw-btn-primary" disabled={saving || businessLoading || businesses.length === 0}>{saving ? (editingTrip ? 'Saving…' : 'Creating…') : (editingTrip ? 'Save changes' : 'Create Draft trip')}</button></div>
      </form>
    </div>, document.body
  ) : null

  const cancelConfirmDialog = confirmCancelTrip ? createPortal(
    <div className="tw-overlay tw-confirm-overlay" onMouseDown={event => event.target === event.currentTarget && setConfirmCancelTrip(null)}>
      <section className="tw-modal tw-confirm-modal" role="dialog" aria-modal="true" aria-labelledby="tw-cancel-title">
        <div className="tw-confirm-icon"><X size={22} /></div>
        <h2 id="tw-cancel-title">Cancel this trip?</h2>
        <p>This trip will be marked as cancelled and moved to Trip History. You can’t undo this action.</p>
        <div className="tw-modal-actions">
          <button type="button" className="tw-btn tw-btn-light" onClick={() => setConfirmCancelTrip(null)}>Keep trip</button>
          <button type="button" className="tw-btn tw-btn-danger" onClick={() => { const trip = confirmCancelTrip; setConfirmCancelTrip(null); changeStatus(trip, 'CANCELLED') }}>Yes, cancel trip</button>
        </div>
      </section>
    </div>, document.body
  ) : null

  const detailDialog = selected ? createPortal(
    <div className="tw-overlay" onMouseDown={event => event.target === event.currentTarget && setSelected(null)}><div className="tw-modal tw-detail"><div className="tw-modal-head"><div><span className="tw-eyebrow">TRIP DETAILS</span><h2>{selected.customer_name}</h2><p>Trip #{String(selected.id).toUpperCase()}</p></div><button type="button" className="tw-icon-btn" onClick={() => setSelected(null)} aria-label="Close trip details"><X /></button></div><div className="tw-detail-grid">{[['Business', selected.business_name || '—'], ['Status', statusLabel[selected.status] || selected.status], ['Assigned driver', selected.assigned_driver_name || 'Not assigned'], ['Assigned vehicle', selected.assigned_vehicle_number || 'Not assigned'], ['Pickup', selected.pickup_location], ['Drop', selected.drop_location], ['Goods', selected.goods_description], ['Quantity', `${selected.load_quantity} ${selected.quantity_unit}`], ['Agreed rent', money(selected.agreed_rent)], ['Start', date(selected.planned_start_datetime)], ['End', date(selected.planned_end_datetime)], ['Approved expenses', money(selected.total_trip_expense)]].map(([key, value]) => <div key={key}><small>{key}</small><strong>{value || '—'}</strong></div>)}</div>{canManage && <div className="tw-modal-actions"> {selected.status === 'DRAFT' && <>
      <button type="button" className="tw-btn tw-btn-light" onClick={() => openEditDraft(selected)}>Edit Draft</button>
      <button type="button" className="tw-btn tw-btn-primary" onClick={() => openAssignment(selected)}>Assign driver & vehicle</button>
      <button type="button" className="tw-btn tw-btn-danger" onClick={() => setConfirmCancelTrip(selected)}>Cancel trip</button>
    </>}{selected.status === 'ASSIGNED' && <><button type="button" className="tw-btn tw-btn-light" onClick={() => openAssignment(selected)}>Reassign</button><button type="button" className="tw-btn tw-btn-danger" onClick={() => setConfirmCancelTrip(selected)}>Cancel trip</button><button type="button" className="tw-btn tw-btn-primary" onClick={() => changeStatus(selected, 'IN_PROGRESS')}>Start trip</button></>}{selected.status === 'IN_PROGRESS' && <button type="button" className="tw-btn tw-btn-primary" onClick={() => changeStatus(selected, 'COMPLETED')}>Mark completed</button>}</div>}</div></div>, document.body
  ) : null


  return (
    <section className="tw-page">

      {/* PAGE HEADING */}
      <div className="tw-heading">
        <div className="tw-heading-copy">
          <h1>{pageTitle}</h1>
          <p>{pageDescription}</p>
        </div>

        <div className="tw-actions">
          <button className="tw-btn tw-btn-light" onClick={load}>
            <RefreshCw size={16} /> Refresh
          </button>
          {canManage && !historyOnly && (
            <button
              className="tw-btn tw-btn-primary"
              onClick={() => {
                setEditingTrip(null);
                setForm(emptyForm);
                setFormError('');
                setShowForm(true);
              }}
            >
              <Plus size={17} /> Create trip
            </button>
          )}
        </div>
      </div>

      {/* NOTIFICATIONS */}
      {cancelConfirmDialog}

      {message && (
        <div className="tw-success">
          {message}
          <button onClick={() => setMessage('')}>
            <X size={14} />
          </button>
        </div>
      )}

      {error && <div className="tw-error">{error}</div>}

      {/* TRIP STATISTICS */}
      <div className={`tw-stats ${historyOnly ? 'tw-history-stats' : ''}`}>
        <article>
          <span>{historyOnly ? 'Historical trips' : 'Total trips'}</span>
          <strong>{historyOnly ? pageTrips.length : trips.length}</strong>
          <small>
            {historyOnly
              ? 'Completed and cancelled records'
              : 'All records available to you'}
          </small>
        </article>

        <article>
          <span>{historyOnly ? 'Completed' : 'Active'}</span>
          <strong>
            {historyOnly
              ? counts.COMPLETED || 0
              : (counts.ASSIGNED || 0) + (counts.IN_PROGRESS || 0)}
          </strong>
          <small>
            {historyOnly ? 'Successfully completed' : 'Assigned and in progress'}
          </small>
        </article>

        <article>
          <span>{historyOnly ? 'Cancelled' : 'Completed'}</span>
          <strong>
            {historyOnly ? counts.CANCELLED || 0 : counts.COMPLETED || 0}
          </strong>
          <small>
            {historyOnly ? 'Cancelled records' : 'Successfully completed'}
          </small>
        </article>

        {!historyOnly && (
          <article>
            <span>Drafts</span>
            <strong>{counts.DRAFT || 0}</strong>
            <small>Awaiting assignment</small>
          </article>
        )}
      </div>

      {/* SEARCH AND FILTER */}
      <div className="tw-toolbar">
        <div className="tw-search">
          <Search size={17} />
          <input
            value={query}
            onChange={event => setQuery(event.target.value)}
            placeholder="Search customer, route or trip ID"
          />
        </div>

        <div className="tw-filter">
          <Filter size={16} />
          <select
            value={filter}
            onChange={event => setFilter(event.target.value)}
          >
            <option value="ALL">
              {historyOnly ? 'All history' : 'All statuses'}
            </option>

            {(historyOnly ? historyStatuses : statuses).map(status => (
              <option key={status} value={status}>
                {statusLabel[status]}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* TRIP LIST */}
      {loading ? (
        <div className="tw-state">Loading trips…</div>
      ) : filtered.length === 0 ? (
        <div className="tw-empty">
          <Truck size={30} />
          <h3>No trips found</h3>

          <p>
            {query || filter !== 'ALL'
              ? 'Try changing your search or filter.'
              : historyOnly
                ? 'Completed and cancelled trips will appear here.'
                : canManage
                  ? 'Create your first trip to get started.'
                  : 'Trips assigned to you will appear here.'}
          </p>

          {canManage && !historyOnly && (
            <button
              className="tw-btn tw-btn-primary"
              onClick={() => {
                setEditingTrip(null);
                setForm(emptyForm);
                setFormError('');
                setShowForm(true);
              }}
            >
              <Plus size={16} /> Create trip
            </button>
          )}
        </div>
      ) : (
        <>
          {/* DESKTOP TABLE */}
          <div className="tw-table-wrap">
            <table className="tw-table">
              <thead>
                <tr>
                  <th>Trip / Customer</th>
                  {isAdmin && <th>Business</th>}
                  <th>Route</th>
                  <th>Schedule</th>
                  <th>Rent</th>
                  <th>Status</th>
                  <th></th>
                </tr>
              </thead>

              <tbody>
                {filtered.map(trip => (
                  <tr key={trip.id}>
                    <td>
                      <strong>{trip.customer_name}</strong>
                      <small>
                        #{String(trip.id).slice(0, 8).toUpperCase()}
                      </small>
                      {trip.driver && <small>Driver: {trip.assigned_driver_name || 'Name unavailable'}</small>}
                      {trip.vehicle && <small>Vehicle: {trip.assigned_vehicle_number || 'Number unavailable'}</small>}
                    </td>

                    {isAdmin && (
                      <td>
                        <strong>
                          {trip.business_name || 'Business name unavailable'}
                        </strong>
                      </td>
                    )}

                    <td>
                      <span>{trip.pickup_location}</span>
                      <small>↓ {trip.drop_location}</small>
                    </td>

                    <td>{date(trip.planned_start_datetime)}</td>
                    <td><strong>{money(trip.agreed_rent)}</strong></td>

                    <td>
                      <span className={`tw-status tw-${trip.status.toLowerCase()}`}>
                        {statusLabel[trip.status] || trip.status}
                      </span>
                    </td>

                    <td>
                      <button
                        className="tw-icon-btn"
                        onClick={() => setSelected(trip)}
                        aria-label="View trip"
                      >
                        <Eye size={17} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* MOBILE CARDS */}
          <div className="tw-cards">
            {filtered.map(trip => (
              <article className="tw-trip-card" key={trip.id}>
                <div className="tw-card-top">
                  <span className={`tw-status tw-${trip.status.toLowerCase()}`}>
                    {statusLabel[trip.status] || trip.status}
                  </span>

                  <small>
                    #{String(trip.id).slice(0, 8).toUpperCase()}
                  </small>
                </div>

                <h3>{trip.customer_name}</h3>

                {isAdmin && (
                  <p className="tw-admin-business">
                    <Building2 size={14} />
                    {trip.business_name || 'Business name unavailable'}
                  </p>
                )}

                <div className="tw-route">
                  <MapPin size={16} />
                  <span>
                    {trip.pickup_location}
                    <b> → </b>
                    {trip.drop_location}
                  </span>
                </div>

                <div className="tw-card-meta">
                  <span>
                    <CalendarDays size={15} />
                    {date(trip.planned_start_datetime)}
                  </span>

                  <strong>{money(trip.agreed_rent)}</strong>
                </div>

                <button
                  className="tw-btn tw-btn-light tw-full"
                  onClick={() => setSelected(trip)}
                >
                  View details
                </button>
              </article>
            ))}
          </div>
        </>
      )}

      {/* MODALS */}
      {formDialog}
      {detailDialog}
      {assignmentDialog}

    </section>
  );
}
