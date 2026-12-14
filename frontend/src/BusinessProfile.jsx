import { useEffect, useState } from 'react'
import { Building2, Save, RefreshCw } from 'lucide-react'
import { getBusinesses, updateBusiness } from './api/auth'
import './BusinessProfile.css'

const emptyForm = {
  business_name: '',
  phone_number: '',
  email: '',
  address: '',
  city: '',
  state: '',
  pincode: '',
}

export default function BusinessProfile({ accessToken }) {
  const [business, setBusiness] = useState(null)
  const [form, setForm] = useState(emptyForm)

  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)

  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  async function loadBusiness() {
    try {
      setLoading(true)
      setError('')

      const response = await getBusinesses(accessToken)
      console.log('Business API response:', response)

      const businesses = response?.businesses || []

      if (!businesses.length) {
        setBusiness(null)
        setForm(emptyForm)
        return
      }

      // Currently display the first owned business.
      const selectedBusiness = businesses[0]

      setBusiness(selectedBusiness)

      setForm({
        business_name: selectedBusiness.business_name || '',
        phone_number: selectedBusiness.phone_number || '',
        email: selectedBusiness.email || '',
        address: selectedBusiness.address || '',
        city: selectedBusiness.city || '',
        state: selectedBusiness.state || '',
        pincode: selectedBusiness.pincode || '',
      })
    } catch (err) {
      setError(err.message || 'Unable to load business profile.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (accessToken) {
      loadBusiness()
    }
  }, [accessToken])

  function handleChange(event) {
    const { name, value } = event.target

    setForm((current) => ({
      ...current,
      [name]: value,
    }))

    setSuccess('')
  }

  async function handleSubmit(event) {
    event.preventDefault()

    if (!business?.id) {
      setError('Business profile not found.')
      return
    }

    try {
      setSaving(true)
      setError('')
      setSuccess('')

      const payload = {
        business_name: form.business_name.trim(),
        phone_number: form.phone_number.trim(),
        email: form.email.trim(),
        address: form.address.trim(),
        city: form.city.trim(),
        state: form.state.trim(),
        pincode: form.pincode.trim(),
      }

      await updateBusiness(
        accessToken,
        business.id,
        payload
      )

      setSuccess('Business profile updated successfully.')

      await loadBusiness()
    } catch (err) {
      setError(err.message || 'Unable to update business profile.')
    } finally {
      setSaving(false)
    }
  }

  if (loading) {
    return (
      <section className="business-profile-page">
        <div className="business-profile-loading">
          Loading business profile...
        </div>
      </section>
    )
  }

  if (!business) {
    return (
      <section className="business-profile-page">
        <div className="business-profile-empty">
          <Building2 size={42} />

          <h2>No Business Profile Found</h2>

          <p>
            Your account does not currently have an active business profile.
          </p>

          {error && <p className="business-profile-error">{error}</p>}
        </div>
      </section>
    )
  }

  return (
    <section className="business-profile-page">
      <div className="business-profile-header">
        <div className="business-profile-icon">
          <Building2 size={26} />
        </div>

        <div>
          <h2>Business Profile</h2>

          <p>
            Manage your transport business information.
          </p>
        </div>

        <button
          type="button"
          className="business-profile-refresh"
          onClick={loadBusiness}
          disabled={loading || saving}
          title="Refresh profile"
        >
          <RefreshCw size={18} />
        </button>
      </div>

      <div className="business-profile-card">
        {error && (
          <div className="business-profile-message error">
            {error}
          </div>
        )}

        {success && (
          <div className="business-profile-message success">
            {success}
          </div>
        )}

        <form onSubmit={handleSubmit}>
          <div className="business-profile-grid">
            <div className="business-profile-field full-width">
              <label htmlFor="business_name">
                Business Name *
              </label>

              <input
                id="business_name"
                name="business_name"
                value={form.business_name}
                onChange={handleChange}
                required
                maxLength={255}
                placeholder="Enter business name"
              />
            </div>

            <div className="business-profile-field">
              <label htmlFor="phone_number">
                Phone Number *
              </label>

              <input
                id="phone_number"
                name="phone_number"
                type="tel"
                value={form.phone_number}
                onChange={handleChange}
                required
                placeholder="Enter phone number"
              />
            </div>

            <div className="business-profile-field">
              <label htmlFor="email">
                Email Address
              </label>

              <input
                id="email"
                name="email"
                type="email"
                value={form.email}
                onChange={handleChange}
                placeholder="Enter email address"
              />
            </div>

            <div className="business-profile-field full-width">
              <label htmlFor="address">
                Business Address
              </label>

              <textarea
                id="address"
                name="address"
                value={form.address}
                onChange={handleChange}
                rows={3}
                placeholder="Enter business address"
              />
            </div>

            <div className="business-profile-field">
              <label htmlFor="city">
                City
              </label>

              <input
                id="city"
                name="city"
                value={form.city}
                onChange={handleChange}
                placeholder="Enter city"
              />
            </div>

            <div className="business-profile-field">
              <label htmlFor="state">
                State
              </label>

              <input
                id="state"
                name="state"
                value={form.state}
                onChange={handleChange}
                placeholder="Enter state"
              />
            </div>

            <div className="business-profile-field">
              <label htmlFor="pincode">
                PIN Code
              </label>

              <input
                id="pincode"
                name="pincode"
                value={form.pincode}
                onChange={handleChange}
                placeholder="Enter PIN code"
              />
            </div>
          </div>

          <div className="business-profile-actions">
            <button
              type="submit"
              className="business-profile-save"
              disabled={saving}
            >
              <Save size={18} />

              {saving
                ? 'Saving...'
                : 'Save Business Profile'}
            </button>
          </div>
        </form>
      </div>
    </section>
  )
}