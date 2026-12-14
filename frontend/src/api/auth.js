const API_BASE_URL = '/api'

// Convert a server response into JSON safely.
async function readResponse(response) {
  const text = await response.text()

  if (!text.trim()) return {}

  try {
    return JSON.parse(text)
  } catch {
    throw new Error(`Unexpected server response (${response.status}).`)
  }
}

// Extract validation messages from Django/DRF responses.
function collectMessages(value) {
  if (typeof value === 'string') return [value]

  if (Array.isArray(value)) {
    return value.flatMap(collectMessages)
  }

  if (value && typeof value === 'object') {
    return Object.values(value).flatMap(collectMessages)
  }

  return []
}

// Convert technical backend errors into user-friendly messages.
function getFriendlyError(data, fallback = 'Something went wrong. Please try again.') {
  const rawText = collectMessages(data).join(' ').toLowerCase()
    // Document upload errors
  if (rawText.includes('does not match its file extension')) {
    return 'This file is not a valid PDF or image. Please upload a genuine PDF, JPG, JPEG or PNG file.'
  }

  if (
    rawText.includes('only pdf') ||
    rawText.includes('unsupported file extension')
  ) {
    return 'Unsupported file format. Please upload PDF, JPG, JPEG or PNG.'
  }

  if (rawText.includes('5 mb or smaller')) {
    return 'File size must be 5 MB or smaller.'
  }

  if (rawText.includes('unsupported file content type')) {
    return 'This file type is not supported. Please upload PDF, JPG, JPEG or PNG.'
  }

  if (
    rawText.includes('valid phone number') ||
    rawText.includes('country code') ||
    rawText.includes('phone number')
  ) {
    return 'Please enter a valid mobile number with the correct country code.'
  }

  if (
    rawText.includes('too common') ||
    rawText.includes('entirely numeric') ||
    rawText.includes('too short') ||
    rawText.includes('password')
  ) {
    return 'Please choose a stronger password. Use at least 8 characters, including uppercase and lowercase letters, a number and a special character. Avoid common passwords.'
  }

  if (
    rawText.includes('already exists') ||
    rawText.includes('already registered') ||
    rawText.includes('unique')
  ) {
    return 'An account with these details already exists.'
  }

  if (rawText.includes('email')) {
    return 'Please enter a valid email address.'
  }

  if (rawText.includes('business_name')) {
    return 'Please enter a valid business name.'
  }

  if (rawText.includes('full_name')) {
    return 'Please enter your full name.'
  }

  if (rawText.includes('required')) {
    return 'Please fill in all required fields.'
  }

  return fallback
}

// Shared API request function.
async function apiRequest(endpoint, options = {}) {
  const response = await fetch(`${API_BASE_URL}${endpoint}`, options)
  const data = await readResponse(response)

  if (!response.ok) {
    throw new Error(
      getFriendlyError(
        data,
        data.detail || `Request failed (${response.status}).`
      )
    )
  }

  return data
}

// Login
export async function loginUser(identifier, password) {
  const data = await apiRequest('/accounts/login/', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
    },
    body: JSON.stringify({ identifier, password }),
  })

  if (!data.tokens?.access || !data.tokens?.refresh) {
    throw new Error('Authentication tokens were not returned.')
  }

  return data
}

// Register a new account
export async function registerUser(payload) {
  return apiRequest('/accounts/register/', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
    },
    body: JSON.stringify(payload),
  })
}

// Shared authenticated GET request
async function authenticatedGet(endpoint, accessToken) {
  return apiRequest(endpoint, {
    method: 'GET',
    headers: {
      Accept: 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
  })
}

// Shared authenticated POST request
async function authenticatedPost(endpoint, accessToken, payload) {
  return apiRequest(endpoint, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify(payload),
  })
}

// User profile
export async function getUserProfile(accessToken) {
  return authenticatedGet('/accounts/profile/', accessToken)
}

// Driver dashboard summary
export async function getDriverDashboard(accessToken) {
  return authenticatedGet('/dashboard/driver/', accessToken)
}
// Business Owner dashboard summary
export async function getDashboardSummary(accessToken) {
  return authenticatedGet('/dashboard/summary/', accessToken)
}

// Recent trips
export async function getRecentTrips(accessToken) {
  return authenticatedGet('/dashboard/recent-trips/', accessToken)
}

// Monthly report
export async function getMonthlyReport(accessToken) {
  return authenticatedGet('/dashboard/monthly-report/', accessToken)
}

// Create driver profile
export async function createDriverProfile(accessToken, payload) {
  return authenticatedPost('/drivers/profile/', accessToken, payload)
}

// Create business profile
export async function createBusiness(accessToken, payload) {
  return authenticatedPost('/businesses/create/', accessToken, payload)
}

// Get the logged-in user's driver profile
export async function getDriverProfile(accessToken) {
  return authenticatedGet('/drivers/profile/', accessToken)
}

// Get businesses owned by the logged-in user
export async function getBusinesses(accessToken) {
  return authenticatedGet('/businesses/list/', accessToken)
}
// Update an existing business profile using PATCH.
export async function updateBusiness(accessToken, businessId, payload) {
  return apiRequest(`/businesses/${businessId}/`, {
    method: 'PATCH',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify(payload),
  })
}


// Update an existing driver profile using PATCH.
export async function updateDriverProfile(accessToken, payload) {
  return apiRequest('/drivers/profile/', {
    method: 'PATCH',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify(payload),
  })
}

// Fetch documents uploaded by the logged-in driver.
export async function getDriverDocuments(accessToken) {
  return authenticatedGet('/drivers/documents/', accessToken)
}


export async function downloadDriverDocument(accessToken, documentId) {
  const response = await fetch(
    `${API_BASE_URL}/drivers/documents/${documentId}/download/`,
    {
      method: 'GET',
      headers: {
        Authorization: `Bearer ${accessToken}`,
      },
    }
  )

  if (!response.ok) {
    let errorData = {}

    try {
      errorData = await response.json()
    } catch {
      // Response may not contain JSON.
    }

    throw new Error(
      getFriendlyError(errorData, 'Unable to download this document.')
    )
  }

  return response.blob()
}

// Download a vehicle document (Admin or authorized vehicle owner).
export async function downloadVehicleDocument(accessToken, documentId) {
  const response = await fetch(
    `${API_BASE_URL}/vehicles/documents/${documentId}/download/`,
    {
      method: 'GET',
      headers: {
        Authorization: `Bearer ${accessToken}`,
      },
    }
  )

  if (!response.ok) {
    let errorData = {}

    try {
      errorData = await response.json()
    } catch {
      // Response may not contain JSON.
    }

    throw new Error(
      getFriendlyError(errorData, 'Unable to download this vehicle document.')
    )
  }

  return response.blob()
}

export async function verifyVehicleDocument(accessToken, documentId, payload) {
  return apiRequest(`/vehicles/documents/${documentId}/verify/`, {
    method: 'PATCH',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify(payload),
  })
}


// Upload a driver document.
export async function uploadDriverDocument(accessToken, formData) {
  return apiRequest('/drivers/documents/', {
    method: 'POST',
    headers: {
      Accept: 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
    body: formData,
  })
}

export async function getDriverBusinessAssociations(accessToken) {
  return authenticatedGet(
    '/drivers/business-associations/',
    accessToken
  )
}

export async function requestDriverBusinessAssociation(
  businessId,
  accessToken
) {
  return authenticatedPost(
    '/drivers/business-associations/',
    accessToken,
    { business: businessId }
  )
}
// Search active businesses in the public directory.
export async function getBusinessDirectory(accessToken, search = '') {
  const query = search.trim()
    ? `?search=${encodeURIComponent(search.trim())}`
    : ''

  return authenticatedGet(
    `/businesses/directory/${query}`,
    accessToken
  )
}

// Main Admin: fetch driver profiles and their latest submitted documents.
export async function getAdminDrivers(accessToken) {
  return authenticatedGet('/drivers/admin/drivers/', accessToken)
}

// Main Admin: business vehicles grouped by business and owner.
export async function getAdminBusinessVehicles(accessToken) {
  return authenticatedGet('/vehicles/admin/business-vehicles/', accessToken)
}

export async function verifyDriverDocument(accessToken, documentId, payload) {
  return apiRequest(`/drivers/documents/${documentId}/verify/`, {
    method: 'PATCH',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify(payload),
  })
}


// Get vehicles owned by the logged-in user.
export async function getVehicles(accessToken) {
  return authenticatedGet('/vehicles/list/', accessToken)
}

// Register a business-owned vehicle.
export async function createVehicle(accessToken, payload) {
  return authenticatedPost('/vehicles/create/', accessToken, payload)
}

// Deactivate a vehicle.
export async function deactivateVehicle(accessToken, vehicleId) {
  return apiRequest(`/vehicles/${vehicleId}/`, {
    method: 'DELETE',
    headers: {
      Accept: 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
  })
}

// Approve a pending driver-business association.
export async function approveDriverAssociation(
  associationId,
  accessToken
) {
  return apiRequest(
    `/drivers/business-associations/${associationId}/approve/`,
    {
      method: 'PATCH',
      headers: {
        Accept: 'application/json',
        Authorization: `Bearer ${accessToken}`,
      },
    }
  )
}

// Deactivate a driver-business association.
export async function deactivateDriverAssociation(
  associationId,
  accessToken,
  reason
) {
  return apiRequest(
    `/drivers/business-associations/${associationId}/deactivate/`,
    {
      method: 'PATCH',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
        Authorization: `Bearer ${accessToken}`,
      },
      body: JSON.stringify({
        status_reason: reason,
      }),
    }
  )
}

// Search verified drivers available for business hiring.
export async function getVerifiedDriverDirectory(accessToken, search = '') {
  const query = search.trim() ? `?search=${encodeURIComponent(search.trim())}` : ''
  return authenticatedGet(`/drivers/verified-directory/${query}`, accessToken)
}

// Business owner sends a hiring invitation tied to a business-owned vehicle.
export async function inviteDriverToBusiness(businessId, driverId, accessToken) {
  return authenticatedPost('/drivers/business-associations/', accessToken, {
    business: businessId,
    driver: driverId,
  })
}

export async function rejectDriverAssociation(associationId, accessToken, reason) {
  return apiRequest(`/drivers/business-associations/${associationId}/reject/`, {
    method: 'PATCH',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify({ status_reason: reason }),
  })
}

export async function respondToHiringInvitation(associationId, accessToken, action, reason = '') {
  return apiRequest(`/drivers/business-associations/${associationId}/invitation-response/`, {
    method: 'PATCH',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'application/json',
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify({ action, status_reason: reason }),
  })
}
