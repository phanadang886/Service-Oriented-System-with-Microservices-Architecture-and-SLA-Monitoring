const API_BASE = '/api';
const SESSION_KEY = 'medbooking_session';
const legacySession = () => {
  const token = localStorage.getItem('access_token');
  const user = localStorage.getItem('current_user');
  return token && user ? JSON.stringify({ token, user: JSON.parse(user) }) : null;
};

function readSession() {
  try {
    return localStorage.getItem(SESSION_KEY) ?? legacySession();
  } catch {
    return null;
  }
}

let activeSession = readSession();
let sessionVersion = 0;

export function getSessionVersion() {
  return sessionVersion;
}

function assertSession(version = sessionVersion) {
  if (activeSession !== readSession() || sessionVersion !== version) {
    throw Object.assign(new Error('Phiên đăng nhập đã thay đổi.'), { status: 401, code: 'SESSION_CHANGED' });
  }
}

export function getStoredUser() {
  try { return JSON.parse(activeSession)?.user ?? null; } catch { return null; }
}

export function setStoredUser(user) {
  assertSession();
  const session = JSON.parse(activeSession);
  if (!session || session.user.id !== user.id) return;
  saveSession({ ...session, user });
}

function saveSession(session) {
  localStorage.removeItem('access_token');
  localStorage.removeItem('current_user');
  activeSession = JSON.stringify(session);
  localStorage.setItem(SESSION_KEY, activeSession);
}

export function handleSessionStorage(event) {
  if (event.key !== null && event.key !== SESSION_KEY && !['access_token', 'current_user'].includes(event.key)) return;
  if (readSession() === activeSession) return;
  // Reload before using credentials from the other tab; old forms must not adopt its identity.
  window.location.reload();
}

export async function apiRequest(endpoint, options = {}) {
  assertSession();
  const version = sessionVersion;
  const token = JSON.parse(activeSession)?.token;
  const headers = {
    'Content-Type': 'application/json',
    ...(options.headers || {})
  };

  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const response = await fetch(`${API_BASE}${endpoint}`, {
    ...options,
    headers
  });

  const data = await response.json().catch(() => null);
  assertSession(version);

  if (!response.ok) {
    const error = new Error(data?.detail || 'Đã có lỗi xảy ra');
    error.status = response.status;
    error.code = data?.code || 'UNKNOWN_ERROR';
    error.detail = data?.detail || 'Lỗi hệ thống';
    throw error;
  }

  return data;
}

// ---------------------------------------------
// Auth API
// ---------------------------------------------
export async function loginUser(email, password) {
  const data = await apiRequest('/auth/login', {
    method: 'POST',
    body: JSON.stringify({ email, password })
  });
  sessionVersion += 1;
  saveSession({ token: data.access_token, user: data.user });
  return data;
}

export async function registerUser(email, password, full_name, role = 'PATIENT') {
  return await apiRequest('/auth/register', {
    method: 'POST',
    body: JSON.stringify({ email, password, full_name, role })
  });
}

export async function getCurrentUser(signal) {
  return await apiRequest('/auth/me', { signal });
}

export function getPersonalProfile(signal) {
  return apiRequest('/auth/me/profile', { signal, cache: 'no-store' });
}

export async function savePersonalProfile(profile) {
  const result = await apiRequest('/auth/me/profile', { method: 'PUT', body: JSON.stringify(profile), cache: 'no-store' });
  const previous = getStoredUser();
  if (result.session.user.id !== previous?.id) throw new Error('Phiên đăng nhập không khớp.');
  sessionVersion += 1;
  saveSession({ token: result.session.access_token, user: result.session.user });
  return result;
}

export async function updateProfile(full_name) {
  return apiRequest('/auth/me', { method: 'PATCH', body: JSON.stringify({ full_name }) });
}

export function logoutUser() {
  assertSession();
  sessionVersion += 1;
  saveSession(null);
}

// ---------------------------------------------
// Catalog API
// ---------------------------------------------
export async function fetchDepartments(page = 1, limit = 50) {
  return await apiRequest(`/catalog/departments?page=${page}&limit=${limit}`);
}

export function createDepartment(payload) {
  return apiRequest('/catalog/departments', { method: 'POST', body: JSON.stringify(payload) });
}

export async function fetchDoctors({ department_id, q, page = 1, limit = 20, acceptsQuestions, signal } = {}) {
  const params = new URLSearchParams({ page, limit });
  if (department_id) params.append('department_id', department_id);
  if (q) params.append('q', q);
  if (acceptsQuestions) params.set('accepts_questions', 'true');
  return await apiRequest(`/catalog/doctors?${params.toString()}`, { signal });
}

export function fetchDoctorProfile(id, signal) {
  return apiRequest(`/catalog/doctors/${encodeURIComponent(id)}`, { signal });
}

export function fetchDoctorRatings(id, signal) {
  return apiRequest(`/booking/doctors/${encodeURIComponent(id)}/ratings`, { signal });
}

export function fetchRating(id, signal) {
  return apiRequest(`/booking/appointments/${encodeURIComponent(id)}/rating`, { signal });
}

export function submitRating(id, score) {
  return apiRequest(`/booking/appointments/${encodeURIComponent(id)}/rating`, {
    method: 'PUT', body: JSON.stringify({ score }),
  });
}

export function submitReview(review) {
  return apiRequest('/booking/reviews', {
    method: 'POST', body: JSON.stringify(review),
  });
}

export function fetchQuestions(page, signal, limit = 10) {
  return apiRequest(`/catalog/questions?page=${page}&limit=${limit}`, { signal });
}

export function createPatientRequest(request) {
  return apiRequest('/catalog/patient-requests', {
    method: 'POST',
    body: JSON.stringify(request),
  });
}

export function fetchMyPatientRequests({ page = 1, limit = 20, signal } = {}) {
  return apiRequest(`/catalog/patient-requests?page=${page}&limit=${limit}`, { signal });
}

export function fetchNotificationLogs({ page = 1, limit = 20, eventType, signal } = {}) {
  const params = new URLSearchParams({ page, limit });
  if (eventType) params.set('event_type', eventType);
  return apiRequest(`/notification/logs?${params.toString()}`, { signal, cache: 'no-store' });
}

export function fetchAdminPatientRequests({ page = 1, limit = 50, status, q, date_from, date_to, resolved, signal } = {}) {
  const params = new URLSearchParams({ page, limit });
  if (status) params.set('status', status);
  if (q) params.set('q', q);
  if (date_from) params.set('date_from', date_from);
  if (date_to) params.set('date_to', date_to);
  if (resolved !== undefined) params.set('resolved', String(resolved));
  return apiRequest(`/catalog/admin/requests?${params}`, { signal });
}

export function assignPatientRequest(requestId, doctorId) {
  return apiRequest(`/catalog/admin/requests/${encodeURIComponent(requestId)}/assign`, {
    method: 'PUT',
    body: JSON.stringify({ doctor_id: doctorId }),
  });
}

export function sendQuestion(id, doctor_id, question) {
  return apiRequest('/catalog/questions', { method: 'POST', body: JSON.stringify({ id, doctor_id: doctor_id || null, question }) });
}

export function sendAnswer(id, answer) {
  return apiRequest(`/catalog/questions/${encodeURIComponent(id)}/answer`, {
    method: 'PUT', body: JSON.stringify({ answer }),
  });
}

export function sendReply(id, body) {
  return apiRequest(`/catalog/questions/${encodeURIComponent(id)}/replies`, {
    method: 'POST', body: JSON.stringify({ body }),
  });
}

export async function fetchDoctorSlots(doctor_id, date = '', { upcoming = false, branchId, signal } = {}) {
  const params = new URLSearchParams({ page: 1, limit: upcoming ? 1 : 100 });
  if (date) params.append('date', date);
  if (upcoming) params.append('upcoming', 'true');
  if (branchId) params.set('branch_id', branchId);
  return await apiRequest(`/catalog/doctors/${doctor_id}/slots?${params.toString()}`, { signal });
}

export function fetchSlotCapacities(slotIds, signal) {
  const params = new URLSearchParams();
  slotIds.forEach(slotId => params.append('slot_id', slotId));
  return apiRequest(`/booking/slots/capacity?${params.toString()}`, { signal, cache: 'no-store' });
}

export function fetchBranches(page = 1, signal) {
  return apiRequest(`/catalog/branches?page=${page}&limit=100`, { signal });
}

export function createBranch(payload) {
  return apiRequest('/catalog/branches', { method: 'POST', body: JSON.stringify(payload) });
}

export function fetchReceptionAppointments(page, status, signal) {
  const params = new URLSearchParams({ page, limit: 20 });
  if (status) params.set('status', status);
  return apiRequest(`/booking/reception/appointments?${params}`, { signal });
}

export function checkInAppointment(id) {
  return apiRequest(`/booking/reception/appointments/${encodeURIComponent(id)}/check-in`, { method: 'PUT' });
}

// ---------------------------------------------
// Booking API (Nối khi Panh hoàn thành hoặc gọi qua gateway)
// ---------------------------------------------
export async function bookAppointment(doctor_id, slot_id, note = '') {
  return await apiRequest('/booking/appointments', {
    method: 'POST',
    body: JSON.stringify({ doctor_id, slot_id, note })
  });
}

export async function fetchMyAppointments({ page = 1, limit = 100, signal } = {}) {
  const params = new URLSearchParams({ page, limit });
  return await apiRequest(`/booking/appointments/my?${params}`, { signal });
}

export async function cancelAppointment(appointment_id) {
  return await apiRequest(`/booking/appointments/${appointment_id}/cancel`, {
    method: 'PATCH',
    body: JSON.stringify({ reason: 'Bệnh nhân yêu cầu hủy' })
  });
}

export function rescheduleAppointment(appointment_id, doctor_id, slot_id) {
  return apiRequest(`/booking/appointments/${encodeURIComponent(appointment_id)}/reschedule`, {
    method: 'PATCH',
    body: JSON.stringify({ doctor_id, slot_id }),
  });
}

// ---------------------------------------------
// Admin: đặt và hủy lịch hộ bệnh nhân
// ---------------------------------------------
export function fetchAdminPatients(q = '', signal) {
  const params = new URLSearchParams({ page: 1, limit: 100 });
  if (q.trim()) params.set('q', q.trim());
  return apiRequest(`/auth/admin/patients?${params}`, { signal });
}

export function fetchAdminAppointments({ patient_id, status, page = 1, limit = 20, signal } = {}) {
  const params = new URLSearchParams({ page, limit });
  if (patient_id) params.set('patient_id', patient_id);
  if (status) params.set('status', status);
  return apiRequest(`/booking/admin/appointments?${params}`, { signal });
}

export function adminBookAppointment(patient_id, doctor_id, slot_id, note = '') {
  return apiRequest('/booking/appointments', {
    method: 'POST',
    body: JSON.stringify({ patient_id, doctor_id, slot_id, note }),
  });
}

export function adminCancelAppointment(appointment_id, reason = 'Quản trị viên hủy hộ') {
  return apiRequest(`/booking/admin/appointments/${encodeURIComponent(appointment_id)}/cancel`, {
    method: 'PATCH', body: JSON.stringify({ reason }),
  });
}

export function fetchAdminQuestions({ q, date_from, date_to, resolved, page = 1, limit = 100, signal } = {}) {
  const params = new URLSearchParams({ page, limit });
  if (q) params.set('q', q);
  if (date_from) params.set('date_from', date_from);
  if (date_to) params.set('date_to', date_to);
  if (resolved !== undefined) params.set('resolved', String(resolved));
  return apiRequest(`/catalog/admin/questions?${params}`, { signal });
}

export function resolveAdminQuestion(question_id, resolved = true) {
  return apiRequest(`/catalog/admin/questions/${encodeURIComponent(question_id)}/resolve`, {
    method: 'PUT', body: JSON.stringify({ resolved }),
  });
}

export function resolveAdminRequest(request_id, resolved = true) {
  return apiRequest(`/catalog/admin/requests/${encodeURIComponent(request_id)}/resolve`, {
    method: 'PUT', body: JSON.stringify({ resolved }),
  });
}

export function fetchAdminPatient(patient_id, signal) {
  return apiRequest(`/auth/admin/patients/${encodeURIComponent(patient_id)}`, { signal });
}

export function createAdminPatient(payload) {
  return apiRequest('/auth/admin/patients', { method: 'POST', body: JSON.stringify(payload) });
}

export function deactivateAdminPatient(patient_id) {
  return apiRequest(`/auth/admin/patients/${encodeURIComponent(patient_id)}`, { method: 'DELETE' });
}

export function createReceptionist(payload) {
  return apiRequest('/auth/receptionists', { method: 'POST', body: JSON.stringify(payload) });
}

export function createDoctor(payload) {
  return apiRequest('/catalog/doctors', { method: 'POST', body: JSON.stringify(payload) });
}

export function deactivateDoctor(doctor_id) {
  return apiRequest(`/catalog/admin/doctors/${encodeURIComponent(doctor_id)}`, { method: 'DELETE' });
}

export function fetchAuditLogs({ page = 1, limit = 50, signal } = {}) {
  return apiRequest(`/auth/admin/audit-logs?page=${page}&limit=${limit}`, { signal, cache: 'no-store' });
}

export function adminRescheduleAppointment(appointment_id, doctor_id, slot_id) {
  return apiRequest(`/booking/admin/appointments/${encodeURIComponent(appointment_id)}/reschedule`, {
    method: 'PATCH', body: JSON.stringify({ doctor_id, slot_id }),
  });
}
export function fetchPeriodicSlots(day, branchId, signal, departmentId) {
  const params = new URLSearchParams({ date: day });
  if (branchId) params.set('branch_id', branchId);
  if (departmentId) params.set('department_id', departmentId);
  return apiRequest(`/booking/periodic/slots?${params}`, { signal, cache: 'no-store' });
}

export function bookPeriodicAppointment(start_time, branch_id, department_id) {
  return apiRequest('/booking/periodic/appointments', {
    method: 'POST',
    body: JSON.stringify({
      start_time,
      branch_id: branch_id || null,
      department_id: department_id || null,
    }),
  });
}

export function adminBookPeriodicAppointment(patient_id, start_time, branch_id, department_id) {
  return apiRequest('/booking/periodic/appointments', {
    method: 'POST',
    body: JSON.stringify({ patient_id, start_time, branch_id: branch_id || null, department_id: department_id || null }),
  });
}
