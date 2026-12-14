import { useEffect, useState } from 'react'
import { Sun, Moon } from 'lucide-react'
import DriverVehicles from './DriverVehicles'
import AdminDrivers from './AdminDrivers'
import BusinessProfile from './BusinessProfile'
import BusinessVehicles from './BusinessVehicles'
import BusinessDrivers from './BusinessDrivers'
import DriverHiringInvitations from './DriverHiringInvitations'
import TripsWorkspace from './TripsWorkspace'
import DriverExpenses from './DriverExpenses'
import OwnerExpenses from './OwnerExpenses'
import OwnerPayments from './OwnerPayments'
import DriverPayments from './DriverPayments'
import {
  Home,
  Truck,
  Receipt,
  UserRound,
  LogOut,
  Wallet,
  Building2,
  BellRing,
  FileCheck,
  MapPinned,
  History,
  TrendingUp,
  Hourglass,
  IndianRupee,
  Menu,
} from 'lucide-react'
import {
  loginUser,
  registerUser,
  createDriverProfile,
  createBusiness,
  getUserProfile,
  getDashboardSummary,
  getDriverDashboard,
  getRecentTrips,
  getMonthlyReport,
  getDriverProfile,
  getBusinesses,
  getDriverDocuments,
  uploadDriverDocument,
  downloadDriverDocument,
  updateDriverProfile,
  getDriverBusinessAssociations,
  getBusinessDirectory,
  requestDriverBusinessAssociation,
} from './api/auth'
import './App.css'

const metrics = [
  { key: 'total_trips', label: 'Total Trips', icon: Truck, color: 'purple', money: false },
  { key: 'revenue', label: 'Revenue', icon: TrendingUp, color: 'blue', money: true },
  { key: 'collections', label: 'Collections', icon: Wallet, color: 'green', money: true },
  { key: 'expenses', label: 'Approved Expenses', icon: Receipt, color: 'orange', money: true },
  { key: 'outstanding', label: 'Customer Outstanding', icon: Hourglass, color: 'purple', money: true },
  { key: 'net_profit', label: 'Net Profit', icon: IndianRupee, color: 'blue', money: true },
]

const navigationItems = [
  { label: 'Overview', icon: Home },
  { label: 'My Profile', icon: UserRound },
  { label: 'My Businesses', icon: Building2 },
  { label: 'Hiring Invitations', icon: BellRing },
  { label: 'My Vehicles', icon: Truck },
  { label: 'My Trips', icon: MapPinned },
  { label: 'Trip History', icon: History },
  { label: 'My Expenses', icon: Receipt },
  { label: 'My Payments', icon: Wallet },
]

const businessNavigationItems = [
  { label: 'Overview', icon: Home },
  { label: 'Business Profile', icon: Building2 },
  { label: 'Business Vehicles', icon: Truck },
  { label: 'Drivers', icon: UserRound },
  { label: 'Trips', icon: MapPinned },
  { label: 'Trip History', icon: History },
  { label: 'Expenses', icon: Receipt },
  { label: 'Payments', icon: Wallet },
]
function formatValue(value, money) {
  if (value === null || value === undefined) return '—'
  if (!money) return value

  return Number(value).toLocaleString('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 2,
  })
}

function getResponseList(data, key) {
  if (Array.isArray(data)) {
    return data
  }

  if (Array.isArray(data?.[key])) {
    return data[key]
  }

  if (Array.isArray(data?.results)) {
    return data.results
  }

  return []
}

function groupDriverDocuments(documents) {
  return documents.reduce((groups, document) => {
    const type = document.document_type

    if (!groups[type]) {
      groups[type] = []
    }

    groups[type].push(document)

    return groups
  }, {})
}
function getLatestDriverDocuments(documents) {
  const grouped = groupDriverDocuments(documents)

  return Object.values(grouped).map((versions) => {
    return versions.reduce((latest, current) => {
      return new Date(current.uploaded_at) >
        new Date(latest.uploaded_at)
        ? current
        : latest
    })
  })
}

function getDriverVerificationStatus(driverProfile, documents) {
  if (!driverProfile) return null

  // Documents are returned newest first.
  // Keep only the latest version of each document type.
  const latestDocuments = new Map()

  documents.forEach((document) => {
    if (!latestDocuments.has(document.document_type)) {
      latestDocuments.set(
        document.document_type,
        document
      )
    }
  })

  const latestStatuses = Array.from(latestDocuments.values())
    .map((document) => document.verification_status)

  if (latestStatuses.includes('REJECTED')) {
    return {
      label: 'Action required',
      className: 'action-required',
    }
  }

  if (latestStatuses.includes('PENDING')) {
    return {
      label: 'Verification pending',
      className: 'pending',
    }
  }

  if (driverProfile.is_registration_ready) {
    return {
      label: 'Verified',
      className: 'verified',
    }
  }

  return {
    label: 'Documents required',
    className: 'incomplete',
  }
}


function App() {

  const [showSplash, setShowSplash] = useState(false)

  // Authentication and registration state
  const [identifier, setIdentifier] = useState('')
  const [screen, setScreen] = useState('login')
  const [accountType, setAccountType] = useState('DRIVER')
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [phoneNumber, setPhoneNumber] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [businessName, setBusinessName] = useState('')
  const [businessPhone, setBusinessPhone] = useState('')
  const [businessCity, setBusinessCity] = useState('')
  const [registrationMessage, setRegistrationMessage] = useState('')

  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [showConfirmPassword, setShowConfirmPassword] = useState(false)

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  // Authenticated user and dashboard state
  const [accessToken, setAccessToken] = useState(null)
  const [user, setUser] = useState(null)
  const [dashboard, setDashboard] = useState(null)
  const [activeWorkspace, setActiveWorkspace] = useState('driver')

  const [driverDashboard, setDriverDashboard] = useState(null)
  const [driverExpenseClaims, setDriverExpenseClaims] = useState([])
  useEffect(() => {
    if (!accessToken || activeWorkspace !== 'driver') {
      setDriverExpenseClaims([])
      return
    }
    let cancelled = false
    const loadDriverExpenseClaims = async () => {
      try {
        const response = await fetch('/api/expenses/driver-my-claims/', {
          headers: { Accept: 'application/json', Authorization: `Bearer ${accessToken}` },
        })
        const data = await response.json().catch(() => ({}))
        if (!response.ok) throw new Error('Unable to load expense reimbursements.')
        if (!cancelled) setDriverExpenseClaims(Array.isArray(data) ? data : data.results || [])
      } catch (err) {
        if (!cancelled) setDriverExpenseClaims([])
      }
    }
    void loadDriverExpenseClaims()
    return () => { cancelled = true }
  }, [accessToken, activeWorkspace])

  const driverApprovedReimbursementTotal = driverExpenseClaims.reduce((sum, claim) => sum + Number(claim.approved_amount || 0), 0)
  const driverReimbursementReceivedTotal = driverExpenseClaims.reduce((sum, claim) => sum + Number(claim.reimbursed_amount || 0), 0)
  const driverReimbursementPendingTotal = driverExpenseClaims.reduce((sum, claim) => sum + Number(claim.balance_due || 0), 0)

  const [detectedAccountType, setDetectedAccountType] = useState(null)
  const activeNavigationItems =
    detectedAccountType === 'BUSINESS_OWNER'
      ? businessNavigationItems
      : navigationItems
  const [isAdmin, setIsAdmin] = useState(false)
  const [adminSection, setAdminSection] = useState('verification')

  const [displayName, setDisplayName] = useState('ManiLoad')
  // Driver profile and document state
  const [driverProfile, setDriverProfile] = useState(null)
  const [isEditingProfile, setIsEditingProfile] = useState(false)
  const [editFullName, setEditFullName] = useState('')
  const [editAdditionalContact, setEditAdditionalContact] = useState('')
  const [savingProfile, setSavingProfile] = useState(false)
  const [profileSaveMessage, setProfileSaveMessage] = useState('')
  const [driverDocuments, setDriverDocuments] = useState([])
  const driverVerificationStatus = getDriverVerificationStatus(
    driverProfile,
    driverDocuments
  )

  // Driver business directory and association state
  const [directoryBusinesses, setDirectoryBusinesses] = useState([])
  const [driverBusinessAssociations, setDriverBusinessAssociations] = useState([])
  const [businessSearch, setBusinessSearch] = useState('')
  const [businessesLoading, setBusinessesLoading] = useState(false)
  const [businessesError, setBusinessesError] = useState('')
  const [businessRequestingId, setBusinessRequestingId] = useState(null)
  const [businessSuccessMessage, setBusinessSuccessMessage] = useState('')


  const [profileLoading, setProfileLoading] = useState(false)
  const [profileError, setProfileError] = useState('')
  const [downloadingDocumentId, setDownloadingDocumentId] = useState(null)
  const [viewingDocumentId, setViewingDocumentId] = useState(null)
  const latestDriverDocuments = getLatestDriverDocuments(driverDocuments)
  const [monthlyReport, setMonthlyReport] = useState([])
  const [reportLoading] = useState(false)
  const [reportError, setReportError] = useState('')
  const [selectedReportMonth, setSelectedReportMonth] = useState('')

  const [selectedDocumentType, setSelectedDocumentType] =
    useState('DRIVING_LICENCE')

  const [selectedDocumentFile, setSelectedDocumentFile] =
    useState(null)

  const [uploadingDocument, setUploadingDocument] = useState(false)
  const [uploadMessage, setUploadMessage] = useState('')
  const [uploadError, setUploadError] = useState('')

  const [activeTab, setActiveTab] = useState('Overview')
  const [mobileMoreOpen, setMobileMoreOpen] = useState(false)
  const [recentTrips, setRecentTrips] = useState([])
  const [tripsLoading, setTripsLoading] = useState(false)
  const [tripsError, setTripsError] = useState('')
  const [theme, setTheme] = useState(() => {
    return localStorage.getItem('maniload-theme') || 'light'
  })

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme)
    localStorage.setItem('maniload-theme', theme)
  }, [theme])

  useEffect(() => {
    if (activeTab !== 'My Businesses' || !accessToken) {
      return
    }

    let isCurrent = true

    async function loadDriverBusinesses() {
      try {
        setBusinessesLoading(true)
        setBusinessesError('')
        setBusinessSuccessMessage('')

        const [directoryData, associationData] = await Promise.all([
          getBusinessDirectory(accessToken),
          getDriverBusinessAssociations(accessToken),
        ])

        if (!isCurrent) return

        setDirectoryBusinesses(
          getResponseList(directoryData, 'businesses')
        )

        setDriverBusinessAssociations(
          getResponseList(associationData, 'associations')
        )
      } catch (err) {
        if (isCurrent) {
          setBusinessesError(
            err.message || 'Unable to load businesses.'
          )
        }
      } finally {
        if (isCurrent) {
          setBusinessesLoading(false)
        }
      }
    }

    loadDriverBusinesses()

    return () => {
      isCurrent = false
    }
  }, [activeTab, accessToken])
  function toggleTheme() {
    setTheme((currentTheme) =>
      currentTheme === 'light' ? 'dark' : 'light'
    )
  }

  // Password requirements
  const passwordRules = [
    { label: 'At least 8 characters', valid: password.length >= 8 },
    { label: 'One uppercase letter (A–Z)', valid: /[A-Z]/.test(password) },
    { label: 'One lowercase letter (a–z)', valid: /[a-z]/.test(password) },
    { label: 'One number (0–9)', valid: /[0-9]/.test(password) },
    {
      label: 'One special character (!@#$...)',
      valid: /[^A-Za-z0-9]/.test(password),
    },
  ]

  const passwordIsValid = passwordRules.every((rule) => rule.valid)

  const passwordsMatch = confirmPassword.length > 0 && password === confirmPassword

  const selectedMonthlyData = monthlyReport.find(
    (report) =>
      `${report.year}-${String(report.month).padStart(2, '0')}` ===
      selectedReportMonth
  )

  const filteredBusinesses = directoryBusinesses.filter((business) => {
    const searchText = businessSearch.trim().toLowerCase()

    if (!searchText) return true

    return (
      business.business_name?.toLowerCase().includes(searchText) ||
      business.city?.toLowerCase().includes(searchText) ||
      business.state?.toLowerCase().includes(searchText)
    )
  })

  // Convert a valid Indian mobile number into +91 format.
  function normalizeIndianPhone(value) {
    const digits = value.replace(/\D/g, '')

    // 10-digit Indian mobile number
    if (/^[6-9]\d{9}$/.test(digits)) {
      return `+91${digits}`
    }

    // Number already entered with 91 country code
    if (/^91[6-9]\d{9}$/.test(digits)) {
      return `+${digits}`
    }

    // Number already entered with +91
    return null
  }

  // Registration
  async function handleRegister(event) {
    event.preventDefault()
    setError('')
    setRegistrationMessage('')

    // Validate phone/email
    if (!phoneNumber.trim() && !email.trim()) {
      setError('Please enter your mobile number or email address.')
      return
    }

    let normalizedPhone = ''

    if (phoneNumber.trim()) {
      normalizedPhone = normalizeIndianPhone(phoneNumber)

      if (!normalizedPhone) {
        setError('Please enter a valid 10-digit mobile number.')
        return
      }
    }

    // Validate password
    if (!passwordIsValid) {
      setError('Please meet all the password requirements.')
      return
    }

    if (password !== confirmPassword) {
      setError('Your passwords do not match. Please check again.')
      return
    }

    if (
      (accountType === 'BUSINESS_OWNER') &&
      (!businessName.trim() || !businessPhone.trim())
    ) {
      setError('Please enter your business name and business phone number.')
      return
    }

    try {
      setLoading(true)

      // Step 1: Register account
      await registerUser({
        phone_number: normalizedPhone,
        email: email.trim(),
        password,
        confirm_password: confirmPassword,
      })

      // Step 2: Login to obtain JWT access token
      const loginIdentifier = normalizedPhone || email.trim()
      const loginData = await loginUser(loginIdentifier, password)
      const token = loginData?.tokens?.access

      if (!token) {
        throw new Error(
          'Account created, but automatic login failed. Please log in manually.'
        )
      }

      // Step 3: Create driver profile when required
      if (
        accountType === 'DRIVER'
      ) {
        await createDriverProfile(token, {
          full_name: fullName.trim(),
        })
      }

      // Step 4: Create business profile when required
      if (
        accountType === 'BUSINESS_OWNER'
      ) {
        await createBusiness(token, {
          business_name: businessName.trim(),
          phone_number: businessPhone.trim(),
          city: businessCity.trim(),
        })
      }

      // Step 5: Registration completed
      setRegistrationMessage(
        'Your ManiLoad account and selected profile were created successfully. Please log in.'
      )

      setIdentifier(loginIdentifier)
      setPassword('')
      setConfirmPassword('')
      setScreen('login')
    } catch (err) {
      setError(
        err.message ||
        'Registration failed. Please check your details and try again.'
      )
    } finally {
      setLoading(false)
    }
  }


  async function handleLogin(event) {
    event.preventDefault()
    setError('')

    if (!identifier.trim() || !password) {
      setError('Please enter your phone number/email and password.')
      return
    }

    try {
      setLoading(true)
      setTripsLoading(true)
      setTripsError('')
      setProfileError('')

      // 1. Authenticate and obtain the access token.
      const loginData = await loginUser(identifier.trim(), password)
      const token = loginData.tokens.access

      // 2. Fetch user profile first. Staff accounts use the Admin workspace.
      const profileData = await getUserProfile(token)
      if (profileData.user?.is_staff) {
        setAccessToken(token)
        setUser(profileData.user)
        setIsAdmin(true)
        setActiveWorkspace('admin')
        setDetectedAccountType('ADMIN')
        setDisplayName('Main Admin')
        setPassword('')
        setShowSplash(true)
        setTimeout(() => setShowSplash(false), 1200)
        return
      }

      const [driverResult, businessResult] = await Promise.all([
        getDriverProfile(token).then(
          (data) => ({ status: 'fulfilled', value: data }),
          (error) => ({ status: 'rejected', reason: error })
        ),
        getBusinesses(token).then(
          (data) => ({ status: 'fulfilled', value: data }),
          (error) => ({ status: 'rejected', reason: error })
        ),
      ])

      const driverProfile =
        driverResult.status === 'fulfilled'
          ? driverResult.value
          : null

      const businesses =
        businessResult.status === 'fulfilled'
          ? businessResult.value?.businesses || []
          : []

      const hasDriverProfile = Boolean(driverProfile)
      const hasOwnedBusinesses = businesses.length > 0

      // 3. Determine account capabilities.
      let detectedAccountType

      if (hasDriverProfile && hasOwnedBusinesses) {
        detectedAccountType = 'OWNER_DRIVER'
      } else if (hasDriverProfile) {
        detectedAccountType = 'DRIVER'
      } else if (hasOwnedBusinesses) {
        detectedAccountType = 'BUSINESS_OWNER'
      } else {
        throw new Error(
          'No Driver Profile or Business Profile was found for this account.'
        )
      }

      // 4. Fetch the appropriate dashboard data.
      let driverDashboardData = null
      let ownerDashboardData = null
      let tripsData = { results: [] }
      let reportData = { results: [] }

      if (hasDriverProfile) {
        driverDashboardData = await getDriverDashboard(token)
      }

      if (hasOwnedBusinesses) {
        const [
          summary,
          recentTripsData,
          monthlyReportData,
        ] = await Promise.all([
          getDashboardSummary(token),
          getRecentTrips(token),
          getMonthlyReport(token),
        ])

        ownerDashboardData = summary
        tripsData = recentTripsData
        reportData = monthlyReportData
      }

      // 5. Fetch driver documents when a Driver Profile exists.
      let documents = []

      if (hasDriverProfile) {
        try {
          setProfileLoading(true)

          const documentsData = await getDriverDocuments(token)

          documents = Array.isArray(documentsData)
            ? documentsData
            : documentsData.results || documentsData.documents || []
        } catch (documentError) {
          setProfileError(
            documentError.message || 'Unable to load driver documents.'
          )
        } finally {
          setProfileLoading(false)
        }
      }

      // 6. Store account and dashboard information.
      setAccessToken(token)
      setUser(profileData.user)

      setDriverProfile(driverProfile)
      setDriverDocuments(documents)

      setDetectedAccountType(detectedAccountType)

      // Owner-Driver opens the Driver workspace first.
      setActiveWorkspace(
        hasDriverProfile ? 'driver' : 'business'
      )

      setDriverDashboard(driverDashboardData)
      setDashboard(ownerDashboardData)

      setRecentTrips((tripsData.results || []).filter((trip) => ['DRAFT', 'ASSIGNED', 'IN_PROGRESS', 'COMPLETED'].includes(trip.status)))
      setMonthlyReport(reportData.results || [])

      const latestReport = reportData.results?.at(-1)

      setSelectedReportMonth(
        latestReport
          ? `${latestReport.year}-${String(latestReport.month).padStart(2, '0')}`
          : ''
      )

      const driverName = driverProfile?.full_name || ''
      const businessName = businesses[0]?.business_name || ''

      setDisplayName(
        hasDriverProfile
          ? driverName || businessName || 'Driver'
          : businessName || 'ManiLoad'
      )

      setReportError('')
      setPassword('')
      setShowSplash(true)

      setTimeout(() => {
        setShowSplash(false)
      }, 5000)

    } catch (err) {
      setError(
        err.message || 'Login failed. Please try again.'
      )
    } finally {
      setLoading(false)
      setTripsLoading(false)
      setProfileLoading(false)
    }
  }

  async function handleBusinessJoinRequest(businessId) {
    setBusinessesError('')
    setBusinessSuccessMessage('')

    try {
      setBusinessRequestingId(businessId)

      await requestDriverBusinessAssociation(
        businessId,
        accessToken
      )

      // Refresh associations to get the latest backend status.
      const associationData =
        await getDriverBusinessAssociations(accessToken)

      setDriverBusinessAssociations(
        getResponseList(associationData, 'associations')
      )

      setBusinessSuccessMessage(
        'Your request has been submitted successfully.'
      )
    } catch (err) {
      setBusinessesError(
        err.message || 'Unable to submit your request.'
      )
    } finally {
      setBusinessRequestingId(null)
    }
  }
  async function handleDriverProfileUpdate(event) {
    event.preventDefault()

    setProfileError('')
    setProfileSaveMessage('')

    // 1. Validate full name
    if (!editFullName.trim()) {
      setProfileError('Please enter your full name.')
      return
    }

    // 2. Normalize the optional contact number
    const enteredContact = editAdditionalContact.trim()

    let normalizedContact = ''

    if (enteredContact) {
      normalizedContact = normalizeIndianPhone(enteredContact)

      if (!normalizedContact) {
        setProfileError(
          'Please enter a valid 10-digit Indian mobile number.'
        )
        return
      }
    }

    // 3. Send the updated profile to Django
    try {
      setSavingProfile(true)

      const updatedProfile = await updateDriverProfile(
        accessToken,
        {
          full_name: editFullName.trim(),
          additional_contact_number: normalizedContact,
        }
      )

      // 4. Update the frontend with the saved profile
      setDriverProfile(updatedProfile)
      setDisplayName(updatedProfile.full_name || 'Driver')
      setIsEditingProfile(false)

      setProfileSaveMessage(
        'Your profile was updated successfully.'
      )

    } catch (err) {
      setProfileError(
        err.message || 'Unable to update your profile.'
      )
    } finally {
      setSavingProfile(false)
    }
  }

  async function handleDriverDocumentUpload(event) {
    event.preventDefault()
    const formElement = event.currentTarget
    setUploadMessage('')
    setUploadError('')

    if (!selectedDocumentFile) {
      setUploadError('Please select a document file.')
      return
    }

    if (selectedDocumentFile.size > 5 * 1024 * 1024) {
      setUploadError('File size must not exceed 5 MB.')
      return
    }

    const allowedTypes = [
      'application/pdf',
      'image/jpeg',
      'image/png',
    ]

    if (!allowedTypes.includes(selectedDocumentFile.type)) {
      setUploadError('Only PDF, JPG, JPEG and PNG files are allowed.')
      return
    }

    try {
      setUploadingDocument(true)

      const formData = new FormData()

      formData.append('document_type', selectedDocumentType)
      formData.append('document_file', selectedDocumentFile)

      const uploadedDocument = await uploadDriverDocument(
        accessToken,
        formData
      )

      setDriverDocuments((previous) => [
        uploadedDocument,
        ...previous,
      ])
      setSelectedDocumentFile(null)
      formElement.reset()

      setUploadMessage('Document uploaded successfully. Verification is pending.')

      // Refresh the driver profile because readiness may have changed
      const updatedProfile = await getDriverProfile(accessToken)
      setDriverProfile(updatedProfile)

    } catch (err) {
      setUploadError(
        err.message || 'Document upload failed. Please try again.'
      )
    } finally {
      setUploadingDocument(false)
    }
  }

  async function handleDocumentDownload(uploadedDocument) {
    setProfileError('')

    try {
      setDownloadingDocumentId(uploadedDocument.id)

      const fileBlob = await downloadDriverDocument(
        accessToken,
        uploadedDocument.id
      )

      const objectUrl = window.URL.createObjectURL(fileBlob)
      const link = document.createElement('a')

      link.href = objectUrl
      link.download =
        uploadedDocument.document_file_name || 'driver-document'

      document.body.appendChild(link)
      link.click()
      link.remove()

      window.setTimeout(() => {
        window.URL.revokeObjectURL(objectUrl)
      }, 1000)

    } catch (error) {
      setProfileError(
        error.message || 'Unable to download this document.'
      )
    } finally {
      setDownloadingDocumentId(null)
    }
  }

  async function handleDocumentView(uploadedDocument) {
    setProfileError('')

    // Open a blank tab immediately to avoid browser popup blocking.
    const previewWindow = window.open('about:blank', '_blank')

    if (!previewWindow) {
      setProfileError('Please allow pop-ups to view your document.')
      return
    }

    previewWindow.opener = null

    try {
      setViewingDocumentId(uploadedDocument.id)

      const fileBlob = await downloadDriverDocument(
        accessToken,
        uploadedDocument.id
      )

      const objectUrl = window.URL.createObjectURL(fileBlob)

      previewWindow.location.href = objectUrl

      // Keep the URL alive while the browser loads the document.
      window.setTimeout(() => {
        window.URL.revokeObjectURL(objectUrl)
      }, 60000)

    } catch (error) {
      previewWindow.close()

      setProfileError(
        error.message || 'Unable to view this document.'
      )
    } finally {
      setViewingDocumentId(null)
    }
  }


  // Logout
  function handleLogout() {
    setAccessToken(null)
    setUser(null)
    setIsAdmin(false)
    setDashboard(null)
    setIdentifier('')
    setPassword('')
    setError('')
    setActiveTab('Overview')
    setRecentTrips([])
    setDriverDashboard(null)
    setDetectedAccountType(null)
    setActiveWorkspace('driver')
    setDriverProfile(null)
    setDriverDocuments([])
    setMonthlyReport([])
  }

  // Splash screen
  if (showSplash) {
    return (
      <div className="splash-screen">
        <div className="splash-content">
          <img
            src="/maniload-logo.png"
            alt="ManiLoad logo"
            className="splash-logo"
          />

          <h1>ManiLoad</h1>

          <p className="splash-tagline">
            Smart Tamil Transport Network
          </p>

          <p className="splash-slogan">
            Connecting Loads. Empowering Drivers.
          </p>

          <div className="loading-dots">
            <span></span>
            <span></span>
            <span></span>
          </div>

          <small>Loading ManiLoad...</small>
        </div>
      </div>
    )
  }

  // Main Admin workspace
  if (accessToken && user && isAdmin) {
    return (
      <div className="app-shell admin-workspace-shell">
        <aside className="desktop-sidebar">
          <div className="brand"><img src="/maniload-logo.png" alt="ManiLoad logo" className="brand-image" /><span>ManiLoad</span></div>
          <p className="sidebar-label">ADMIN MENU</p>
          <div className="sidebar-menu">
            <button className={`side-link ${adminSection === 'verification' ? 'active' : ''}`} onClick={() => setAdminSection('verification')}><span className="nav-icon"><FileCheck size={19} /></span><span>Verification Section</span></button>
            <button className={`side-link ${adminSection === 'trips' ? 'active' : ''}`} onClick={() => setAdminSection('trips')}><span className="nav-icon"><Truck size={19} /></span><span>Manage Trips</span></button>
          </div>
          <button className="side-link sidebar-logout" onClick={handleLogout}><span className="nav-icon"><LogOut size={19} /></span><span>Logout</span></button>
        </aside>
        <main className="main-content">
          <header className="welcome-header"><div className="welcome-text"><p className="welcome-small">Main Admin</p><h1>Admin Dashboard</h1><p className="welcome-subtitle">ManiLoad verification center</p></div><button className="notification-button" onClick={handleLogout}>Logout</button></header>
          <div className="dashboard-content">{adminSection === 'trips' ? <TripsWorkspace accessToken={accessToken} role="ADMIN" /> : <AdminDrivers accessToken={accessToken} />}</div>
        </main>
      </div>
    )
  }

  // Main application dashboard
  if (
    accessToken &&
    user &&
    (
      (activeWorkspace === 'driver' && driverDashboard) ||
      (activeWorkspace === 'business' && dashboard)
    )
  ) {
    return (
      <div className="app-shell">
        <aside className="desktop-sidebar">
          <div className="brand">
            <img
              src="/maniload-logo.png"
              alt="ManiLoad logo"
              className="brand-image"
            />
            <span>ManiLoad</span>
          </div>

          <p className="sidebar-label">MAIN MENU</p>

          <div className="sidebar-menu">
            {activeNavigationItems.map((item) => (
              <button
                key={item.label}
                className={`side-link ${activeTab === item.label ? 'active' : ''
                  }`}
                onClick={() => setActiveTab(item.label)}
              >
                <span className="nav-icon">
                  <item.icon size={19} strokeWidth={2} />
                </span>
                <span>{item.label}</span>
              </button>
            ))}
          </div>

          <button
            className="side-link sidebar-logout"
            onClick={handleLogout}
          >
            <span className="nav-icon">
              <LogOut size={19} strokeWidth={2} />
            </span>
            <span>Logout</span>
          </button>
        </aside>

        <main className="main-content">
          <header className="welcome-header">
            <div className="welcome-user">
              <div className="avatar">
                {displayName.charAt(0).toUpperCase()}
              </div>

              <div className="welcome-text">
                <p className="welcome-small">Welcome back!</p>

                <h1>Welcome, {displayName} 👋</h1>

                <p className="welcome-subtitle">
                  Smart Tamil Transport Network
                </p>

                {driverVerificationStatus && (
                  <div
                    className={`driver-verification-badge ${driverVerificationStatus.className}`}
                  >
                    <span className="verification-indicator"></span>
                    {driverVerificationStatus.label}
                  </div>
                )}
              </div>
            </div>

            <div className="header-actions">

              <button
                type="button"
                className="theme-toggle"
                onClick={toggleTheme}
                aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} mode`}
                title={`Switch to ${theme === 'light' ? 'dark' : 'light'} mode`}
              >
                {theme === 'light' ? <Moon size={19} /> : <Sun size={19} />}
              </button>

              <button
                className="notification-button"
                onClick={handleLogout}
              >
                Logout
              </button>
            </div>
          </header>

          <div className="dashboard-content">
            {(activeTab === 'Trips' || activeTab === 'Trip History') && detectedAccountType === 'BUSINESS_OWNER' ? (
              <TripsWorkspace accessToken={accessToken} role="BUSINESS_OWNER" historyOnly={activeTab === 'Trip History'} />
            ) : (activeTab === 'My Trips' || activeTab === 'Trip History') && detectedAccountType !== 'BUSINESS_OWNER' ? (
              <TripsWorkspace accessToken={accessToken} role="DRIVER" historyOnly={activeTab === 'Trip History'} />
            ) : activeTab === 'Business Vehicles' &&
              detectedAccountType === 'BUSINESS_OWNER' ? (
              <BusinessVehicles accessToken={accessToken} />
            )  : activeTab === 'Drivers' &&
            detectedAccountType === 'BUSINESS_OWNER' ? (
            <BusinessDrivers accessToken={accessToken} />
            ): activeTab === 'Business Profile' ? (
            <BusinessProfile accessToken={accessToken} />
            ) : activeTab === 'My Vehicles' ? (
            <DriverVehicles accessToken={accessToken} />
            ) : activeTab === 'Hiring Invitations' && detectedAccountType !== 'BUSINESS_OWNER' ? (
              <DriverHiringInvitations accessToken={accessToken} />
            ) : activeTab === 'My Businesses' ? (
            <section className="driver-businesses-section">



              <div className="section-heading">
                <div>
                  <h2>My Businesses</h2>
                  <p className="section-subtitle">
                    Discover transport businesses and manage your associations
                  </p>
                </div>
              </div>

              <article className="business-directory-card">

                <div className="business-directory-heading">
                  <div>
                    <h3>Business Directory</h3>
                    <p>Find a business by its name or city</p>
                  </div>

                  <span className="business-count">
                    {filteredBusinesses.length} Businesses
                  </span>
                </div>

                <div className="business-search-wrapper">
                  <input
                    type="search"
                    value={businessSearch}
                    onChange={(event) => setBusinessSearch(event.target.value)}
                    placeholder="Search business name or city..."
                    aria-label="Search businesses"
                  />
                </div>

                {businessesError && (
                  <p className="error-message">{businessesError}</p>
                )}

                {businessSuccessMessage && (
                  <p className="upload-success">{businessSuccessMessage}</p>
                )}

                {businessesLoading ? (
                  <p className="empty-trips">Loading businesses...</p>
                ) : directoryBusinesses.length === 0 ? (
                  <p className="empty-trips">
                    No active businesses are currently available.
                  </p>
                ) : filteredBusinesses.length === 0 ? (
                  <p className="empty-trips">
                    No businesses match your search.
                  </p>
                ) : (
                  <div className="business-directory-list">
                    {filteredBusinesses.map((business) => {
                      const association = driverBusinessAssociations.find(
                        (item) =>
                          String(item.business?.id || item.business) ===
                          String(business.id)
                      )

                      const status = association?.status?.toUpperCase()

                      const isActive = status === 'ACTIVE'
                      const isPending = status === 'PENDING'
                      const isInactive = status === 'INACTIVE'

                      return (
                        <article
                          className="business-directory-item"
                          key={business.id}
                        >
                          <div className="business-directory-info">
                            <div className="business-directory-icon">
                              <Building2 size={22} />
                            </div>

                            <div>
                              <h4>{business.business_name}</h4>

                              <p>
                                {business.city || 'City not provided'}
                                {business.state ? `, ${business.state}` : ''}
                              </p>

                              {status && (
                                <span
                                  className={`business-association-status ${status.toLowerCase()}`}
                                >
                                  {status === 'ACTIVE'
                                    ? 'Connected'
                                    : status === 'PENDING'
                                      ? 'Request pending'
                                      : 'Previously connected'}
                                </span>
                              )}
                            </div>
                          </div>

                          <div className="business-directory-action">
                            {isActive ? (
                              <button
                                type="button"
                                className="business-status-button"
                                disabled
                              >
                                Connected
                              </button>
                            ) : isPending ? (
                              <button
                                type="button"
                                className="business-status-button"
                                disabled
                              >
                                Request Pending
                              </button>
                            ) : (
                              <button
                                type="button"
                                className="login-button"
                                disabled={businessRequestingId === business.id}
                                onClick={() =>
                                  handleBusinessJoinRequest(business.id)
                                }
                              >
                                {businessRequestingId === business.id
                                  ? 'Sending...'
                                  : isInactive
                                    ? 'Request Again'
                                    : 'Request to Join'}
                              </button>
                            )}
                          </div>
                        </article>
                      )
                    })}
                  </div>
                )}

                {!driverProfile?.is_registration_ready && (
                  <p className="business-verification-note">
                    Complete your required document verification before a business
                    can approve your association request.
                  </p>
                )}

              </article>
            </section>
            ) : activeTab === 'My Profile' &&
            detectedAccountType === 'DRIVER' ? (
            <section className="driver-profile-section">

              <div className="section-heading">
                <div>
                  <h2>My Driver Profile</h2>
                  <p className="section-subtitle">
                    Your personal and verification details
                  </p>
                </div>
              </div>

              {profileLoading ? (
                <p>Loading driver profile...</p>
              ) : !driverProfile ? (
                <p className="error-message">
                  Driver profile is not available for this account.
                </p>
              ) : (
                <>
                  <article className="driver-profile-card">
                    <div className="driver-profile-heading">
                      <div className="driver-profile-avatar">
                        {driverProfile.full_name?.charAt(0)?.toUpperCase() || 'D'}
                      </div>

                      <div>
                        <h3>{driverProfile.full_name || 'Driver'}</h3>
                        <p>ManiLoad Driver</p>
                      </div>
                    </div>

                    {!isEditingProfile ? (
                      <>
                        <div className="driver-profile-details">
                          <div>
                            <span>Full name</span>
                            <strong>{driverProfile.full_name || 'Not provided'}</strong>
                          </div>

                          <div>
                            <span>Additional contact number</span>
                            <strong>
                              {driverProfile.additional_contact_number || 'Not provided'}
                            </strong>
                          </div>

                          <div>
                            <span>Account status</span>
                            <strong>
                              {driverProfile.is_active ? 'Active' : 'Inactive'}
                            </strong>
                          </div>

                          <div>
                            <span>Registration status</span>
                            <strong>
                              {driverProfile.is_registration_ready
                                ? 'Ready'
                                : 'Verification pending'}
                            </strong>
                          </div>
                        </div>

                        <button
                          type="button"
                          className="login-button"
                          onClick={() => {
                            setEditFullName(driverProfile.full_name || '')
                            setEditAdditionalContact(
                              driverProfile.additional_contact_number || ''
                            )
                            setProfileError('')
                            setProfileSaveMessage('')
                            setIsEditingProfile(true)
                          }}
                        >
                          Edit Profile
                        </button>
                      </>
                    ) : (
                      <form
                        className="driver-profile-edit-form"
                        onSubmit={handleDriverProfileUpdate}
                      >
                        <div className="profile-edit-grid">
                          <div className="profile-edit-field">
                            <label htmlFor="editDriverName">Full name</label>
                            <input
                              id="editDriverName"
                              type="text"
                              value={editFullName}
                              onChange={(event) => setEditFullName(event.target.value)}
                              required
                            />
                          </div>

                          <div className="profile-edit-field">
                            <label htmlFor="editDriverContact">
                              Additional contact number
                            </label>
                            <input
                              id="editDriverContact"
                              type="tel"
                              inputMode="numeric"
                              value={editAdditionalContact}
                              onChange={(event) =>
                                setEditAdditionalContact(event.target.value)
                              }
                              placeholder="Enter 10-digit mobile number"
                            />

                          </div>
                        </div>

                        <div className="profile-edit-actions">
                          <button
                            type="submit"
                            className="login-button"
                            disabled={savingProfile}
                          >
                            {savingProfile ? 'Saving...' : 'Save Changes'}
                          </button>

                          <button
                            type="button"
                            className="document-view-button"
                            disabled={savingProfile}
                            onClick={() => {
                              setIsEditingProfile(false)
                              setProfileError('')
                            }}
                          >
                            Cancel
                          </button>
                        </div>
                      </form>
                    )}
                  </article>
                  {profileError && (
                    <p className="error-message">{profileError}</p>
                  )}

                  {profileSaveMessage && (
                    <p className="upload-success">{profileSaveMessage}</p>
                  )}


                  <article className="driver-documents-card">
                    <div className="driver-documents-heading">
                      <h3>My Documents</h3>

                      <form
                        className="driver-upload-form"
                        onSubmit={handleDriverDocumentUpload}
                      >
                        <label htmlFor="documentType">Document type</label>

                        <select
                          id="documentType"
                          value={selectedDocumentType}
                          onChange={(event) =>
                            setSelectedDocumentType(event.target.value)
                          }
                        >
                          <option value="DRIVING_LICENCE">Driving Licence</option>
                          <option value="AADHAAR">Aadhaar</option>
                          <option value="PAN">PAN Card</option>
                        </select>

                        <label htmlFor="driverDocumentFile">Choose document</label>

                        <input
                          id="driverDocumentFile"
                          type="file"
                          accept=".pdf,.jpg,.jpeg,.png"
                          onChange={(event) =>
                            setSelectedDocumentFile(event.target.files?.[0] || null)
                          }
                        />

                        <p className="upload-help">
                          PDF, JPG or PNG · Maximum file size 5 MB
                        </p>

                        {uploadError && (
                          <p className="login-error">{uploadError}</p>
                        )}

                        {uploadMessage && (
                          <p className="upload-success">{uploadMessage}</p>
                        )}

                        <button
                          type="submit"
                          className="login-button"
                          disabled={uploadingDocument || !selectedDocumentFile}
                        >
                          {uploadingDocument ? 'Uploading...' : 'Upload Document'}
                        </button>
                      </form>

                      <p>Track your document verification status</p>
                    </div>

                    {profileError && (
                      <p className="error-message">{profileError}</p>
                    )}

                    {driverDocuments.length === 0 ? (
                      <p className="empty-trips">
                        No uploaded documents found.
                      </p>
                    ) : (
                      <div className="driver-documents-list">
                        {latestDriverDocuments.map((document) => {
                          const documentLabel = document.document_type.replaceAll('_', ' ')

                          return (
                            <article
                              className="driver-document-group"
                              key={document.document_type}
                            >
                              <div className="driver-document-row">
                                <div className="driver-document-info">
                                  <div className="document-version-heading">
                                    <strong>{documentLabel}</strong>
                                    <span className="document-current-label">
                                      Latest upload
                                    </span>
                                  </div>

                                  <small>
                                    {document.document_file_name || 'Uploaded document'}
                                  </small>

                                  <small
                                    className={`document-status ${document.verification_status?.toLowerCase()}`}
                                  >
                                    {document.verification_status || 'Status unavailable'}
                                  </small>

                                  <small>
                                    Uploaded:{' '}
                                    {document.uploaded_at
                                      ? new Date(document.uploaded_at).toLocaleDateString('en-IN')
                                      : 'Date unavailable'}
                                  </small>

                                  {document.rejection_reason && (
                                    <small className="document-rejection">
                                      Reason: {document.rejection_reason}
                                    </small>
                                  )}

                                  <div className="document-actions">
                                    <button
                                      type="button"
                                      className="document-view-button"
                                      onClick={() => handleDocumentView(document)}
                                      disabled={viewingDocumentId === document.id}
                                    >
                                      {viewingDocumentId === document.id
                                        ? 'Opening...'
                                        : 'View document'}
                                    </button>

                                    <button
                                      type="button"
                                      className="document-download-button"
                                      onClick={() => handleDocumentDownload(document)}
                                      disabled={downloadingDocumentId === document.id}
                                    >
                                      {downloadingDocumentId === document.id
                                        ? 'Downloading...'
                                        : 'Download'}
                                    </button>
                                  </div>
                                </div>
                              </div>
                            </article>
                          )
                        })}
                      </div>
                    )}
                  </article>

                </>
              )
              }

            </section>
            ) : activeTab === 'Overview' ? (
            activeWorkspace === 'driver' ? (
            <>
              {/* Driver Overview */}
              <section className="overview-section">
                <div className="section-heading">
                  <div>
                    <h2>Driver Dashboard</h2>
                    <p className="section-subtitle">
                      Your trips, payments and expenses at a glance
                    </p>
                  </div>
                </div>

                <div className="metrics-grid">
                  {[
                    {
                      key: 'assigned',
                      label: 'Assigned Trips',
                      icon: Truck,
                      color: 'purple',
                    },
                    {
                      key: 'in_progress',
                      label: 'In Progress',
                      icon: MapPinned,
                      color: 'blue',
                    },
                    {
                      key: 'completed',
                      label: 'Completed Trips',
                      icon: History,
                      color: 'green',
                    },
                  ].map((metric) => (
                    <article
                      className={`metric-card ${metric.color}`}
                      key={metric.key}
                    >
                      <p>
                        <span>
                          <metric.icon size={17} strokeWidth={2} />
                        </span>
                        {metric.label}
                      </p>
                      <h3>
                        {driverDashboard.trips?.[metric.key] ?? 0}
                      </h3>
                    </article>
                  ))}
                </div>
              </section>

              {/* Driver Expense Reimbursements */}
              <section className="overview-section">
                <div className="section-heading">
                  <div>
                    <h2>Expense Reimbursements</h2>
                    <p className="section-subtitle">
                      Owner-approved expenses, reimbursements received, and pending balance
                    </p>
                  </div>
                </div>

                <div className="metrics-grid">
                  {[
                    { key: 'approved', label: 'Approved Expenses', value: driverApprovedReimbursementTotal, color: 'purple' },
                    { key: 'received', label: 'Reimbursements Received', value: driverReimbursementReceivedTotal, color: 'green' },
                    { key: 'pending', label: 'Pending Reimbursement', value: driverReimbursementPendingTotal, color: 'orange' },
                  ].map((metric) => (
                    <article className={`metric-card ${metric.color}`} key={metric.key}>
                      <p>{metric.label}</p>
                      <h3>{formatValue(metric.value, true)}</h3>
                    </article>
                  ))}
                </div>
              </section>

              {/* Driver Expenses */}
              <section className="overview-section">
                <div className="section-heading">
                  <div>
                    <h2>Expense Summary</h2>
                    <p className="section-subtitle">
                      Track the status of your submitted expenses
                    </p>
                  </div>
                </div>

                <div className="metrics-grid">
                  {[
                    { key: 'pending', label: 'Pending', color: 'orange' },
                    { key: 'approved', label: 'Approved', color: 'green' },
                    { key: 'rejected', label: 'Rejected', color: 'purple' },
                  ].map((metric) => (
                    <article
                      className={`metric-card ${metric.color}`}
                      key={metric.key}
                    >
                      <p>{metric.label} Expenses</p>

                      <h3>
                        {formatValue(
                          driverDashboard.expenses?.[metric.key],
                          true
                        )}
                      </h3>

                      <small className="expense-count">
                        {driverDashboard.expenses?.[`${metric.key}_count`] ?? 0} submissions
                      </small>
                    </article>
                  ))}
                </div>
              </section>

              {/* Recent Driver Trips */}
              <section className="recent-trips-section">
                <div className="recent-trips-heading">
                  <div>
                    <h2>Recent Trips</h2>
                    <p>Your latest assigned transport activities</p>
                  </div>

                  <span>
                    {driverDashboard.recent_trips?.filter((trip) => ['DRAFT', 'ASSIGNED', 'IN_PROGRESS', 'COMPLETED'].includes(trip.status)).length || 0} Trips
                  </span>
                </div>

                {!driverDashboard.recent_trips?.some((trip) => ['DRAFT', 'ASSIGNED', 'IN_PROGRESS', 'COMPLETED'].includes(trip.status)) ? (
                  <p className="empty-trips">
                    No recent trips found.
                  </p>
                ) : (
                  <div className="recent-trips-list">
                    {driverDashboard.recent_trips.filter((trip) => ['DRAFT', 'ASSIGNED', 'IN_PROGRESS', 'COMPLETED'].includes(trip.status)).map((trip) => (
                      <article className="recent-trip-card" key={trip.id}>
                        <div className="trip-card-top">
                          <strong>{trip.customer_name}</strong>
                          <span className={`trip-status trip-status-${String(trip.status || "").toLowerCase()}`}>{({ DRAFT: "Draft", ASSIGNED: "Assigned", IN_PROGRESS: "In Progress", COMPLETED: "Completed" })[trip.status] || trip.status}</span>
                        </div>

                        <div className="trip-route">
                          <div className="route-point">
                            <span className="location-dot pickup-dot"></span>
                            <div>
                              <small>Pickup</small>
                              <strong>{trip.pickup_location}</strong>
                            </div>
                          </div>

                          <div className="route-connector">
                            <span className="route-truck">🚚</span>
                          </div>

                          <div className="route-point">
                            <span className="location-dot destination-dot"></span>
                            <div>
                              <small>Destination</small>
                              <strong>{trip.drop_location}</strong>
                            </div>
                          </div>
                        </div>

                        <div className="trip-card-bottom">
                          <span>Agreed Rent</span>
                          <strong>
                            {formatValue(trip.agreed_rent, true)}
                          </strong>
                        </div>
                      </article>
                    ))}
                  </div>
                )}
              </section>
            </>
            ) : (
            <>
              <section className="overview-section">
                <div className="section-heading">
                  <div>
                    <h2>Dashboard Overview</h2>
                    <p className="section-subtitle">
                      Your business summary at a glance
                    </p>
                  </div>

                  <span className="demo-label">
                    {dashboard.month}/{dashboard.year}
                  </span>
                </div>

                <div className="metrics-grid">
                  {metrics.map((metric) => (
                    <article
                      className={`metric-card ${metric.color}`}
                      key={metric.key}
                    >
                      <p>
                        <span>
                          <metric.icon size={17} strokeWidth={2} />
                        </span>
                        {metric.label}
                      </p>

                      <h3>
                        {formatValue(dashboard[metric.key], metric.money)}
                      </h3>
                    </article>
                  ))}
                </div>
              </section>

              <section className="recent-trips-section">
                <div className="recent-trips-heading">
                  <div>
                    <h2>Recent Trips</h2>
                    <p>Your latest transport activities</p>
                  </div>

                  <span>{recentTrips.length} Trips</span>
                </div>

                {tripsLoading ? (
                  <p>Loading recent trips...</p>
                ) : tripsError ? (
                  <p className="trips-error">{tripsError}</p>
                ) : recentTrips.length === 0 ? (
                  <p className="empty-trips">No recent trips found.</p>
                ) : (
                  <div className="recent-trips-list">
                    {recentTrips.map((trip) => (
                      <article
                        className="recent-trip-card"
                        key={trip.id}
                      >
                        <div className="trip-card-top">
                          <strong>{trip.customer_name}</strong>
                          <span className={`trip-status trip-status-${String(trip.status || "").toLowerCase()}`}>{({ DRAFT: "Draft", ASSIGNED: "Assigned", IN_PROGRESS: "In Progress", COMPLETED: "Completed" })[trip.status] || trip.status}</span>
                        </div>

                        <div className="trip-route">
                          <div className="route-point">
                            <span className="location-dot pickup-dot"></span>
                            <div>
                              <small>Pickup</small>
                              <strong>{trip.pickup_location}</strong>
                            </div>
                          </div>

                          <div className="route-connector">
                            <span className="route-truck">🚚</span>
                          </div>

                          <div className="route-point">
                            <span className="location-dot destination-dot"></span>
                            <div>
                              <small>Destination</small>
                              <strong>{trip.drop_location}</strong>
                            </div>
                          </div>
                        </div>

                        <div className="trip-card-bottom">
                          <span>Agreed Rent</span>
                          <strong>
                            {formatValue(trip.agreed_rent, true)}
                          </strong>
                        </div>
                      </article>
                    ))}
                  </div>
                )}
              </section>

              <section className="monthly-performance-section">
                <div className="monthly-performance-heading">
                  <div>
                    <h2>Monthly Performance</h2>
                    <p>View your monthly business performance</p>
                  </div>

                  <select
                    className="month-selector"
                    value={selectedReportMonth}
                    onChange={(event) =>
                      setSelectedReportMonth(event.target.value)
                    }
                  >
                    {monthlyReport.map((report) => {
                      const monthValue =
                        `${report.year}-${String(report.month).padStart(2, '0')}`

                      return (
                        <option key={monthValue} value={monthValue}>
                          {report.month_label}
                        </option>
                      )
                    })}
                  </select>
                </div>

                {reportLoading ? (
                  <p>Loading monthly report...</p>
                ) : reportError ? (
                  <p className="error-message">{reportError}</p>
                ) : selectedMonthlyData ? (
                  <div className="monthly-summary-grid">
                    <div className="monthly-summary-card">
                      <p>Revenue</p>
                      <h3>
                        {formatValue(selectedMonthlyData.revenue, true)}
                      </h3>
                    </div>

                    <div className="monthly-summary-card">
                      <p>Expenses</p>
                      <h3>
                        {formatValue(selectedMonthlyData.expenses, true)}
                      </h3>
                    </div>

                    <div className="monthly-summary-card">
                      <p>Profit</p>
                      <h3>
                        {formatValue(selectedMonthlyData.profit, true)}
                      </h3>
                    </div>
                  </div>
                ) : (
                  <p>No monthly report data available.</p>
                )}
              </section>
            </>
            )
            ) : activeTab === 'My Expenses' ? (
            <DriverExpenses accessToken={accessToken} />
            ) : activeTab === 'Expenses' && detectedAccountType === 'BUSINESS_OWNER' ? (
            <OwnerExpenses accessToken={accessToken} />
            ) : activeTab === 'Payments' && detectedAccountType === 'BUSINESS_OWNER' ? (
            <OwnerPayments accessToken={accessToken} />
            ) : activeTab === 'My Payments' && detectedAccountType !== 'BUSINESS_OWNER' ? (
            <DriverPayments accessToken={accessToken} />
            ) : (
            <section className="workspace-placeholder">
              <div className="workspace-placeholder-icon">
                <h2>
                  {activeNavigationItems.find(
                    (item) => item.label === activeTab
                  )?.label}
                </h2>
              </div>

              <p>
                This section is being prepared for the ManiLoad Driver
                Workspace.
              </p>
            </section>
            )}
          </div >
        </main >


        <nav className="mobile-navigation" aria-label="Main navigation">
          {(detectedAccountType === 'BUSINESS_OWNER'
            ? [
              { label: 'Overview', icon: Home },
              { label: 'Trips', icon: MapPinned },
              { label: 'Expenses', icon: Receipt },
              { label: 'Payments', icon: Wallet },
            ]
            : [
              { label: 'Overview', icon: Home },
              { label: 'My Trips', icon: MapPinned },
              { label: 'My Expenses', icon: Receipt },
              { label: 'My Payments', icon: Wallet },
            ]
          ).map((item) => (
            <button
              key={item.label}
              className={activeTab === item.label ? 'nav-item active' : 'nav-item'}
              onClick={() => {
                setActiveTab(item.label)
                setMobileMoreOpen(false)
              }}
            >
              <item.icon size={21} strokeWidth={2} />

              <small>
                {item.label === 'Overview'
                  ? 'Home'
                  : item.label.replace('My ', '')}
              </small>
            </button>
          ))}

          <button
            className={
              mobileMoreOpen ||
                !(
                  detectedAccountType === 'BUSINESS_OWNER'
                    ? ['Overview', 'Trips', 'Expenses', 'Payments']
                    : ['Overview', 'My Trips', 'My Expenses', 'My Payments']
                ).includes(activeTab)
                ? 'nav-item active'
                : 'nav-item'
            }
            onClick={() => setMobileMoreOpen((previous) => !previous)}
          >
            <Menu size={21} strokeWidth={2} />
            <small>More</small>
          </button>
        </nav>

        {mobileMoreOpen && (
          <div className="mobile-more-menu">
            {activeNavigationItems
              .filter((item) =>
                detectedAccountType === 'BUSINESS_OWNER'
                  ? !['Overview', 'Trips', 'Expenses', 'Payments'].includes(item.label)
                  : !['Overview', 'My Trips', 'My Expenses', 'My Payments'].includes(item.label)
              )
              .map((item) => (
                <button
                  key={item.label}
                  className={
                    activeTab === item.label
                      ? 'mobile-more-link active'
                      : 'mobile-more-link'
                  }
                  onClick={() => {
                    setActiveTab(item.label)
                    setMobileMoreOpen(false)
                  }}
                >
                  <item.icon size={19} />
                  <span>{item.label}</span>
                </button>
              ))}
          </div>
        )}
      </div>
    )
  }


  // Authentication screens
  return (
    <div className="login-page">
      <div className="login-card auth-card">
        <div className="auth-theme-control">
          <button
            type="button"
            className="theme-toggle"
            onClick={toggleTheme}
            aria-label="Toggle colour theme"
          >
            {theme === 'light' ? <Moon size={19} /> : <Sun size={19} />}
            <span>{theme === 'light' ? 'Dark mode' : 'Light mode'}</span>
          </button>
        </div>
        <img
          src="/maniload-logo.png"
          alt="ManiLoad logo"
          className="login-brand-image"
        />

        {screen === 'register' ? (
          <>
            <h1>Create your account</h1>
            <p className="login-subtitle">
              Join the ManiLoad transport network
            </p>

            <div
              className="account-type-grid"
              role="group"
              aria-label="Choose account type"
            >
              {[
                { value: 'DRIVER', title: 'Driver', icon: '🚚' },
                { value: 'BUSINESS_OWNER', title: 'Business Owner', icon: '🏢' },
              ].map((type) => (
                <button
                  type="button"
                  key={type.value}
                  className={`account-type-option ${accountType === type.value ? 'selected' : ''
                    }`}
                  onClick={() => {
                    setAccountType(type.value)
                    setError('')
                  }}
                >
                  <span>{type.icon}</span>
                  <strong>{type.title}</strong>
                </button>
              ))}
            </div>

            <form onSubmit={handleRegister}>
              {accountType === 'DRIVER' && (
                <>
                  <label htmlFor="fullName">Driver full name</label>
                  <input
                    id="fullName"
                    value={fullName}
                    onChange={(event) => setFullName(event.target.value)}
                    placeholder="Enter full name"
                    autoComplete="name"
                  />
                </>
              )}

              {accountType === 'BUSINESS_OWNER' && (
                <>
                  <label htmlFor="businessName">Business name</label>
                  <input
                    id="businessName"
                    value={businessName}
                    onChange={(event) => setBusinessName(event.target.value)}
                    placeholder="Enter business name"
                  />

                  <div className="form-group">
                    <label htmlFor="businessPhone">Business Phone Number</label>

                    <input
                      id="businessPhone"
                      type="tel"
                      inputMode="numeric"
                      value={businessPhone}
                      onChange={(event) => setBusinessPhone(event.target.value)}
                      placeholder="Enter your 10-digit valid mobile number."
                      className="form-control phone-input"
                    />
                  </div>

                  <label htmlFor="businessCity">City (optional)</label>
                  <input
                    id="businessCity"
                    value={businessCity}
                    onChange={(event) => setBusinessCity(event.target.value)}
                    placeholder="Enter city"
                  />
                </>
              )}

              <div className="form-group">
                <label htmlFor="registerPhone">Personal Phone Number</label>

                <input
                  id="registerPhone"
                  type="tel"
                  inputMode="numeric"
                  value={phoneNumber}
                  onChange={(event) => setPhoneNumber(event.target.value)}
                  placeholder="Enter your 10-digit valid mobile number."
                  className="form-control phone-input"
                />
              </div>

              <label htmlFor="registerEmail">
                Email address (optional)
              </label>
              <input
                id="registerEmail"
                type="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="Enter email address"
                autoComplete="email"
              />

              <label htmlFor="registerPassword">Password</label>
              <div className="password-wrapper">
                <input
                  id="registerPassword"
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  placeholder="Create a strong password"
                  autoComplete="new-password"
                />

                <button
                  type="button"
                  className="password-toggle"
                  onClick={() => setShowPassword(!showPassword)}
                >
                  {showPassword ? 'Hide' : 'Show'}
                </button>
              </div>
              {password.length > 0 && (
                <div className="password-validation">
                  <p
                    className={
                      passwordIsValid
                        ? 'password-status valid'
                        : 'password-status invalid'
                    }
                  >
                    {passwordIsValid ? '✓ Valid password' : '✕ Invalid password'}
                  </p>

                  <ul className="password-rules">
                    {passwordRules.map((rule) => (
                      <li
                        key={rule.label}
                        className={rule.valid ? 'rule-valid' : 'rule-invalid'}
                      >
                        {rule.label}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              <label htmlFor="confirmPassword">Confirm password</label>
              <div className="password-wrapper">
                <input
                  id="confirmPassword"
                  type={showConfirmPassword ? 'text' : 'password'}
                  value={confirmPassword}
                  onChange={(event) =>
                    setConfirmPassword(event.target.value)
                  }
                  placeholder="Re-enter password"
                  autoComplete="new-password"
                />

                <button
                  type="button"
                  className="password-toggle"
                  onClick={() =>
                    setShowConfirmPassword(!showConfirmPassword)
                  }
                >
                  {showConfirmPassword ? 'Hide' : 'Show'}
                </button>
              </div>

              {confirmPassword.length > 0 && (
                <p
                  className={`password-match ${passwordsMatch ? 'match-valid' : 'match-invalid'
                    }`}
                >
                  {passwordsMatch
                    ? '✓ Passwords match'
                    : '✕ Passwords do not match'}
                </p>
              )}

              {error && <p className="login-error">{error}</p>}

              <button
                type="submit"
                className="login-button"
                disabled={loading || !passwordIsValid || !passwordsMatch}
              >
                {loading ? 'Creating account...' : 'Create Account'}
              </button>
            </form>

            <p className="auth-switch">
              Already registered?{' '}
              <button
                type="button"
                onClick={() => {
                  setScreen('login')
                  setError('')
                }}
              >
                Login
              </button>
            </p>
          </>
        ) : (
          <>
            <h1>Welcome Back!</h1>
            <p className="login-subtitle">
              Login to your ManiLoad account
            </p>

            {registrationMessage && (
              <p className="success-message">{registrationMessage}</p>
            )}

            <form onSubmit={handleLogin}>
              <label htmlFor="identifier">Phone Number / Email</label>
              <input
                id="identifier"
                type="text"
                placeholder="Enter phone number or email"
                value={identifier}
                onChange={(event) => setIdentifier(event.target.value)}
                autoComplete="username"
              />

              <label htmlFor="password">Password</label>
              <div className="password-wrapper">
                <input
                  id="password"
                  type={showPassword ? 'text' : 'password'}
                  placeholder="Enter your password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  autoComplete="current-password"
                />

                <button
                  type="button"
                  className="password-toggle"
                  onClick={() => setShowPassword(!showPassword)}
                >
                  {showPassword ? 'Hide' : 'Show'}
                </button>
              </div>

              {error && <p className="login-error">{error}</p>}

              <button
                type="submit"
                className="login-button"
                disabled={loading}
              >
                {loading ? 'Loading your dashboard...' : 'Login'}
              </button>
            </form>

            <p className="auth-switch">
              New to ManiLoad?{' '}
              <button
                type="button"
                onClick={() => {
                  setScreen('register')
                  setError('')
                  setRegistrationMessage('')
                }}
              >
                Create an account
              </button>
            </p>
          </>
        )}

        <p className="login-footer">Smart Tamil Transport Network</p>
      </div>
    </div>
  )
}

export default App
