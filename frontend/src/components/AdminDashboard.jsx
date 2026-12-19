import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  adminBookAppointment,
  adminBookPeriodicAppointment,
  adminCancelAppointment,
  adminRescheduleAppointment,
  assignPatientRequest,
  fetchAdminAppointments,
  fetchAdminPatient,
  fetchAdminPatientRequests,
  fetchAdminPatients,
  fetchAdminQuestions,
  fetchDoctorSlots,
  fetchPeriodicSlots,
  fetchDepartments,
  fetchBranches,
  fetchDoctors,
  resolveAdminQuestion,
  resolveAdminRequest,
  sendReply as sendReplyApi,
} from '../api';
import { Notice, SkeletonRows, clinicDateKey, timeLabel } from './shared';
import AdminManagement from './AdminManagement';

function displayDate(value) {
  if (!value) return 'Chưa cập nhật';
  return new Date(`${value}T00:00:00+07:00`).toLocaleDateString('vi-VN');
}

function when(value) {
  if (!value) return '';
  return `${timeLabel(value)} · ${clinicDateKey(value)}`;
}

function appointmentWhen(item) {
  return item.slot?.start_time ? when(item.slot.start_time) : 'Chưa có giờ';
}

function statusLabel(item) {
  if (item.checked_in_at) return 'Đã tiếp đón';
  if (item.status === 'CONFIRMED') return 'Đã xác nhận';
  if (item.status === 'CANCELLED') return 'Đã hủy';
  return item.status;
}

function PatientFacts({ patient }) {
  if (!patient) return null;
  const rows = [
    ['Họ tên', patient.full_name], ['Email', patient.email],
    ['Điện thoại', patient.phone], ['Ngày sinh', patient.date_of_birth ? displayDate(patient.date_of_birth) : null],
    ['Giới tính', patient.gender], ['Tỉnh/thành', patient.province],
    ['Phường/xã', patient.ward], ['Địa chỉ', patient.address],
  ].filter(([, value]) => value);
  return (
    <dl className="admin-facts">
      {rows.map(([label, value]) => <React.Fragment key={label}><dt>{label}</dt><dd>{value}</dd></React.Fragment>)}
    </dl>
  );
}

export default function AdminDashboard({ user, tab }) {
  if (tab === 'manage') {
    return user?.role === 'ADMIN' ? <AdminManagement /> : null;
  }
  return <AdminInbox user={user} tab={tab} />;
}

function AdminInbox({ user, tab }) {
  const [filters, setFilters] = useState({ q: '', from: '', to: '' });
  const [applied, setApplied] = useState({ q: '', from: '', to: '' });
  const [tickets, setTickets] = useState([]);
  const [patients, setPatients] = useState([]);
  const [patientQuery, setPatientQuery] = useState('');
  const [patientsSearched, setPatientsSearched] = useState(false);
  const [doctors, setDoctors] = useState([]);
  const [selected, setSelected] = useState(null);
  const [detail, setDetail] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [flash, setFlash] = useState('');
  const [answer, setAnswer] = useState('');
  const [assignment, setAssignment] = useState('');
  const [departments, setDepartments] = useState([]);
  const [branches, setBranches] = useState([]);
  const [book, setBook] = useState({ mode: 'normal', doctor: '', department: '', branch: '', date: '', slot: '', suggestions: [] });
  const [bookSlots, setBookSlots] = useState([]);
  const [reschedule, setReschedule] = useState(null);
  const detailRef = useRef(null);

  useEffect(() => {
    fetchDoctors({ page: 1, limit: 100 }).then(data => setDoctors(data.items || [])).catch(() => {});
    fetchDepartments(1, 100).then(data => setDepartments(data.items || [])).catch(() => {});
    fetchBranches(1).then(data => setBranches(data.items || [])).catch(() => {});
  }, []);

  const loadTickets = useCallback(async () => {
    if (tab === 'patients') return;
    setLoading(true);
    setError('');
    try {
      const resolved = tab === 'resolved';
      const params = { page: 1, limit: 100, resolved, q: applied.q, date_from: applied.from, date_to: applied.to };
      const [requests, questions] = await Promise.all([
        fetchAdminPatientRequests(params), fetchAdminQuestions(params),
      ]);
      const merged = [
        ...(requests.items || []).map(item => ({
          kind: 'request', id: item.id, patient_id: item.patient_id, patient_name: item.patient_name,
          body: item.symptoms, created_at: item.created_at, resolved_at: item.resolved_at, raw: item,
        })),
        ...(questions.items || []).map(item => ({
          kind: 'question', id: item.id, patient_id: item.patient_id,
          patient_name: item.patient_name || 'Bệnh nhân', body: item.question,
          created_at: item.created_at, resolved_at: item.resolved_at, raw: item,
        })),
      ].sort((a, b) => new Date(b.created_at) - new Date(a.created_at));
      setTickets(merged);
    } catch (err) {
      setError(err.detail || 'Không tải được danh sách yêu cầu.');
    } finally {
      setLoading(false);
    }
  }, [tab, applied]);

  useEffect(() => { loadTickets(); }, [loadTickets]);

  const selectedKey = selected
    ? `${selected.patientId}:${selected.ticket?.kind || ''}:${selected.ticket?.id || ''}`
    : '';

  // Cuộn nhẹ để chi tiết ngay dưới task vừa chọn nằm gọn trong màn hình mà không nhảy khỏi task.
  useEffect(() => {
    if (!selectedKey) return;
    detailRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }, [selectedKey]);

  useEffect(() => {
    setSelected(null);
    setDetail(null);
    setError('');
    setFlash('');
    if (tab === 'patients') searchPatients();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab]);

  function applyFilters(event) {
    event.preventDefault();
    setApplied({ ...filters });
  }

  async function searchPatients(event) {
    event?.preventDefault();
    setBusy('patients');
    setError('');
    try {
      const data = await fetchAdminPatients(patientQuery);
      setPatients(data.items || []);
      setPatientsSearched(true);
    } catch (err) {
      setError(err.detail || 'Không tìm được bệnh nhân.');
    } finally {
      setBusy('');
    }
  }

  function toggleCustomer(target) {
    const sameTicket = selected?.ticket?.id === target.ticket?.id && selected?.ticket?.kind === target.ticket?.kind;
    if (selected?.patientId === target.patientId && sameTicket) {
      setSelected(null);
      setDetail(null);
      return;
    }
    openCustomer(target);
  }

  async function openCustomer({ patientId, ticket = null }) {
    setSelected({ patientId, ticket });
    setDetail(null);
    setAnswer('');
    setAssignment(ticket?.kind === 'request' ? (ticket.raw.doctor_id || '') : '');
    setBook({ mode: 'normal', doctor: '', department: '', branch: '', date: '', slot: '', suggestions: [] });
    setBookSlots([]);
    setReschedule(null);
    setDetailLoading(true);
    setError('');
    try {
      const [patient, appointments] = await Promise.all([
        fetchAdminPatient(patientId).catch(() => null),
        fetchAdminAppointments({ patient_id: patientId, limit: 100 }),
      ]);
      setDetail({ patient, appointments: appointments.items || [] });
    } catch (err) {
      setError(err.detail || 'Không tải được hồ sơ bệnh nhân.');
    } finally {
      setDetailLoading(false);
    }
  }

  async function reloadAppointments() {
    if (!selected) return;
    const data = await fetchAdminAppointments({ patient_id: selected.patientId, limit: 100 });
    setDetail(current => current ? { ...current, appointments: data.items || [] } : current);
  }

  async function sendReply() {
    if (!selected?.ticket || selected.ticket.kind !== 'question') return;
    const text = answer.trim();
    if (text.length < 2 || busy) return;
    setBusy('reply');
    setError('');
    try {
      const updated = await sendReplyApi(selected.ticket.id, text);
      setSelected(current => current ? { ...current, ticket: { ...current.ticket, raw: updated } } : current);
      setAnswer('');
      setFlash('Đã gửi phản hồi cho bệnh nhân.');
      await loadTickets();
    } catch (err) {
      setError(err.detail || 'Không gửi được phản hồi.');
    } finally {
      setBusy('');
    }
  }

  async function processResolved() {
    if (!selected?.ticket || busy) return;
    setBusy('process');
    setError('');
    try {
      if (selected.ticket.kind === 'question' && answer.trim().length >= 2) {
        await sendReplyApi(selected.ticket.id, answer.trim());
        setAnswer('');
      }
      if (book.slot && (book.mode === 'normal' || (book.doctor && book.date))) {
        if (book.mode === 'normal') await adminBookPeriodicAppointment(selected.patientId, book.slot, book.branch, book.department);
        else await adminBookAppointment(selected.patientId, book.doctor, book.slot, 'Nhân viên đặt lịch hộ');
        setBook({ mode: 'normal', doctor: '', department: '', branch: '', date: '', slot: '', suggestions: [] });
        setBookSlots([]);
      }
      if (selected.ticket.kind === 'question') await resolveAdminQuestion(selected.ticket.id, true);
      else await resolveAdminRequest(selected.ticket.id, true);
      setFlash('Đã xử lý yêu cầu.');
      setSelected(null);
      setDetail(null);
      await loadTickets();
    } catch (err) {
      setError(err.detail || 'Chưa xử lý được yêu cầu.');
    } finally {
      setBusy('');
    }
  }

  async function assignDoctor() {
    if (!selected?.ticket || !assignment || busy) return;
    setBusy('assign');
    setError('');
    try {
      await assignPatientRequest(selected.ticket.id, assignment);
      setFlash('Đã phân công bác sĩ cho yêu cầu.');
      await openCustomer({ patientId: selected.patientId, ticket: selected.ticket });
      await loadTickets();
    } catch (err) {
      setError(err.detail || 'Không phân công được bác sĩ.');
    } finally {
      setBusy('');
    }
  }

  async function setResolved(resolved) {
    if (!selected?.ticket || busy) return;
    setBusy('resolve');
    setError('');
    try {
      if (selected.ticket.kind === 'question') await resolveAdminQuestion(selected.ticket.id, resolved);
      else await resolveAdminRequest(selected.ticket.id, resolved);
      setFlash(resolved ? 'Đã chuyển yêu cầu sang mục Đã xử lý.' : 'Đã mở lại yêu cầu.');
      setSelected(null);
      setDetail(null);
      await loadTickets();
    } catch (err) {
      setError(err.detail || 'Không cập nhật được trạng thái yêu cầu.');
    } finally {
      setBusy('');
    }
  }

  async function loadSlots(doctor, date, target) {
    if (!doctor || !date) {
      if (target === 'book') setBookSlots([]);
      if (target === 'reschedule') setReschedule(current => current ? { ...current, slots: [] } : current);
      return;
    }
    try {
      const data = await fetchDoctorSlots(doctor, date);
      const items = (data.items || []).filter(slot => slot.is_available);
      if (target === 'book') setBookSlots(items);
      else setReschedule(current => current ? { ...current, slots: items } : current);
    } catch (err) {
      setError(err.detail || 'Không tải được khung giờ.');
    }
  }

  async function loadPeriodicSuggestions(date, branch, department) {
    if (!date) { setBook(current => ({ ...current, suggestions: [], slot: '' })); setBookSlots([]); return; }
    try {
      const data = await fetchPeriodicSlots(date, branch, undefined, department);
      const suggestions = data.items || [];
      setBook(current => ({ ...current, suggestions, slot: '' }));
      setBookSlots(suggestions.map(item => ({ id: item.start_time, start_time: item.start_time, branch: { name: `${item.suggested_doctor_name || 'Hệ thống tự phân công'} · còn ${item.available}` } })));
    } catch (err) {
      setBook(current => ({ ...current, suggestions: [], slot: '' }));
      setBookSlots([]);
      setError(err.detail || 'Không tải được khung giờ gợi ý.');
    }
  }

  async function bookForPatient(event) {
    event.preventDefault();
    if (!selected || !book.slot || busy || (book.mode === 'requested' && !book.doctor)) return;
    setBusy('book');
    setError('');
    try {
      const created = book.mode === 'normal'
        ? await adminBookPeriodicAppointment(selected.patientId, book.slot, book.branch, book.department)
        : await adminBookAppointment(selected.patientId, book.doctor, book.slot, 'Nhân viên đặt lịch hộ');
      setFlash(book.mode === 'normal'
        ? `Đã xác nhận lịch khám thông thường. Hệ thống phân bác sĩ ${created.doctor_name || 'phù hợp'} còn công suất.`
        : 'Đã đặt lịch theo yêu cầu cho bệnh nhân.');
      setBook({ mode: 'normal', doctor: '', department: '', branch: '', date: '', slot: '', suggestions: [] });
      setBookSlots([]);
      await reloadAppointments();
    } catch (err) {
      setError(err.detail || 'Không đặt được lịch hộ.');
    } finally {
      setBusy('');
    }
  }

  async function cancelAppointment(item) {
    if (busy) return;
    setBusy(`cancel:${item.id}`);
    setError('');
    try {
      await adminCancelAppointment(item.id);
      setFlash('Đã hủy lịch hộ bệnh nhân.');
      await reloadAppointments();
    } catch (err) {
      setError(err.detail || 'Không hủy được lịch.');
    } finally {
      setBusy('');
    }
  }

  async function submitReschedule(event) {
    event.preventDefault();
    if (!reschedule?.slot || !reschedule.doctor || busy) return;
    setBusy('reschedule');
    setError('');
    try {
      await adminRescheduleAppointment(reschedule.appointmentId, reschedule.doctor, reschedule.slot);
      setFlash('Đã đổi lịch hộ bệnh nhân.');
      setReschedule(null);
      await reloadAppointments();
    } catch (err) {
      setError(err.detail || 'Không đổi được lịch.');
    } finally {
      setBusy('');
    }
  }

  const ticket = selected?.ticket ?? null;
  const patient = detail?.patient;
  const appointments = detail?.appointments || [];

  const detailPanel = selected ? (
    <section className="admin-detail" aria-live="polite" ref={detailRef}>
      <div className="admin-detail__head">
        <h2>{selected.ticket ? (selected.ticket.kind === 'question' ? 'Tin nhắn hỏi tư vấn' : 'Yêu cầu khám') : 'Hồ sơ bệnh nhân'}</h2>
        <button className="btn btn--quiet btn--sm" type="button" onClick={() => { setSelected(null); setDetail(null); }}>Đóng</button>
      </div>
      {detailLoading ? <SkeletonRows rows={3} label="Đang tải hồ sơ" /> : (
        <>
          <PatientFacts patient={patient} />
          {ticket && (
            <div className="admin-detail__message">
              <p className="field__hint">{when(ticket.created_at)}</p>
              <p>{ticket.body}</p>
              {ticket.kind === 'question' && (
                <>
                  {(ticket.raw.replies || []).map(reply => (
                    <div className="question-reply" key={reply.id}>
                      <strong>{reply.author_role === 'ADMIN' ? 'Bệnh viện' : 'Bác sĩ'} · {when(reply.created_at)}</strong>
                      <p>{reply.body}</p>
                    </div>
                  ))}
                  {!(ticket.raw.replies || []).length && ticket.raw.answer && (
                    <div className="question-reply"><strong>Phản hồi</strong><p>{ticket.raw.answer}</p></div>
                  )}
                  <div className="admin-question__reply">
                    <textarea className="textarea" rows={3} placeholder="Nhập phản hồi cho người bệnh"
                      value={answer} onChange={event => setAnswer(event.target.value)} />
                    <button className="btn btn--primary btn--sm" type="button" disabled={answer.trim().length < 2 || busy === 'reply'} onClick={sendReply}>
                      {busy === 'reply' ? 'Đang gửi…' : 'Gửi phản hồi'}
                    </button>
                  </div>
                </>
              )}
              {ticket.kind === 'request' && (
                <div className="admin-request__assign">
                  <select className="select" value={assignment} onChange={event => setAssignment(event.target.value)}>
                    <option value="">Chọn bác sĩ phân công</option>
                    {doctors.map(doctor => <option key={doctor.id} value={doctor.id}>{doctor.title} {doctor.full_name} · {doctor.department?.name || 'Chưa cập nhật khoa'}</option>)}
                  </select>
                  <button className="btn btn--primary" type="button" disabled={!assignment || busy === 'assign'} onClick={assignDoctor}>
                    {busy === 'assign' ? 'Đang lưu…' : 'Phân công'}
                  </button>
                </div>
              )}

            </div>
          )}

          <h3>Lịch hẹn</h3>
          <div className="admin-request-list">
            {!appointments.length && <div className="empty"><p>Bệnh nhân chưa có lịch hẹn.</p></div>}
            {appointments.map(item => (
              <article className="admin-request" key={item.id}>
                <div className="admin-request__head">
                  <div><h4>{appointmentWhen(item)}</h4><p className="field__hint">{item.doctor_name || 'Bác sĩ'} · {item.branch?.name || 'Chưa gắn chi nhánh'}</p></div>
                  <span className={`badge badge--${item.status === 'CONFIRMED' ? 'confirmed' : 'pending'}`}>{statusLabel(item)}</span>
                </div>
                {item.status === 'CONFIRMED' && !item.checked_in_at && (
                  <div className="feature-actions">
                    <button className="btn btn--secondary btn--sm" type="button" onClick={() => {
                      setReschedule({ appointmentId: item.id, doctor: item.doctor_id || '', date: '', slot: '', slots: [] });
                    }}>Đổi lịch</button>
                    <button className="btn btn--secondary btn--sm" type="button" disabled={busy === `cancel:${item.id}`} onClick={() => cancelAppointment(item)}>
                      {busy === `cancel:${item.id}` ? 'Đang hủy…' : 'Hủy lịch'}
                    </button>
                  </div>
                )}
                {reschedule?.appointmentId === item.id && (
                  <form className="feature-form" onSubmit={submitReschedule}>
                    <label className="field"><span className="field__label">Bác sĩ</span>
                      <select className="select" required value={reschedule.doctor} onChange={event => {
                        const next = { ...reschedule, doctor: event.target.value, slot: '', slots: [] };
                        setReschedule(next); loadSlots(next.doctor, next.date, 'reschedule');
                      }}>
                        <option value="">Chọn bác sĩ</option>
                        {doctors.map(doctor => <option key={doctor.id} value={doctor.id}>{doctor.title} {doctor.full_name}</option>)}
                      </select>
                    </label>
                    <label className="field"><span className="field__label">Ngày khám</span>
                      <input className="input" type="date" required min={clinicDateKey()} max={clinicDateKey(Date.now() + 14 * 86400000)} value={reschedule.date} onChange={event => {
                        const next = { ...reschedule, date: event.target.value, slot: '', slots: [] };
                        setReschedule(next); loadSlots(next.doctor, next.date, 'reschedule');
                      }} />
                    </label>
                    <label className="field"><span className="field__label">Khung giờ</span>
                      <select className="select" required value={reschedule.slot} onChange={event => setReschedule({ ...reschedule, slot: event.target.value })} disabled={!reschedule.slots.length}>
                        <option value="">{reschedule.slots.length ? 'Chọn khung giờ' : 'Chưa có khung giờ'}</option>
                        {reschedule.slots.map(slot => <option key={slot.id} value={slot.id}>{timeLabel(slot.start_time)} · {slot.branch?.name || 'Chi nhánh chính'}</option>)}
                      </select>
                    </label>
                    <div className="feature-actions">
                      <button className="btn btn--primary btn--sm" type="submit" disabled={!reschedule.slot || busy === 'reschedule'}>{busy === 'reschedule' ? 'Đang lưu…' : 'Lưu lịch mới'}</button>
                      <button className="btn btn--secondary btn--sm" type="button" onClick={() => setReschedule(null)}>Hủy</button>
                    </div>
                  </form>
                )}
              </article>
            ))}
          </div>

          <h3>Đặt lịch mới</h3>
          <form className="feature-form" onSubmit={bookForPatient}>
            <label className="field"><span className="field__label">Hình thức khám</span>
              <select className="select" value={book.mode} onChange={event => {
                const mode = event.target.value;
                setBook({ ...book, mode, doctor: '', department: '', branch: '', date: '', slot: '', suggestions: [] });
                setBookSlots([]);
              }}>
                <option value="normal">Khám thông thường · hệ thống gợi ý</option>
                <option value="requested">Khám theo yêu cầu · chọn bác sĩ</option>
              </select>
            </label>
            {book.mode === 'normal' && <>
              <label className="field"><span className="field__label">Chuyên khoa (tùy chọn)</span>
                <select className="select" value={book.department} onChange={event => { const department = event.target.value; setBook({ ...book, department, slot: '', suggestions: [] }); loadPeriodicSuggestions(book.date, book.branch, department); }}>
                  <option value="">Tất cả chuyên khoa</option>
                  {departments.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
                </select>
              </label>
              <label className="field"><span className="field__label">Chi nhánh</span>
                <select className="select" value={book.branch} onChange={event => { const branch = event.target.value; setBook({ ...book, branch, slot: '', suggestions: [] }); loadPeriodicSuggestions(book.date, branch, book.department); }}>
                  <option value="">Tất cả chi nhánh</option>
                  {branches.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
                </select>
              </label>
            </>}
            {book.mode === 'requested' && <label className="field"><span className="field__label">Bác sĩ</span>
              <select className="select" required={book.mode === 'requested'} value={book.doctor} onChange={event => {
                const next = { ...book, doctor: event.target.value, slot: '' };
                setBook(next); if (next.mode === 'normal' && !next.doctor) loadPeriodicSuggestions(next.date, next.branch, next.department); else loadSlots(next.doctor, next.date, 'book');
              }}>
                <option value="">Chọn bác sĩ</option>
                {doctors.map(doctor => <option key={doctor.id} value={doctor.id}>{doctor.title} {doctor.full_name} · {doctor.department?.name || 'Chưa cập nhật khoa'}</option>)}
              </select>
            </label>}
            <label className="field"><span className="field__label">Ngày khám</span>
              <input className="input" type="date" required min={clinicDateKey()} max={clinicDateKey(Date.now() + 14 * 86400000)} value={book.date} onChange={event => {
                const next = { ...book, date: event.target.value, slot: '' };
                setBook(next); if (next.mode === 'normal') loadPeriodicSuggestions(next.date, next.branch, next.department); else loadSlots(next.doctor, next.date, 'book');
              }} />
            </label>
            <label className="field"><span className="field__label">Khung giờ</span>
              <select className="select" required value={book.slot} onChange={event => setBook({ ...book, slot: event.target.value })} disabled={book.mode === 'normal' ? !book.suggestions.length : !bookSlots.length}>
                <option value="">{bookSlots.length ? 'Chọn khung giờ' : 'Chưa có khung giờ'}</option>
                {bookSlots.map(slot => <option key={slot.id} value={slot.id}>{timeLabel(slot.start_time)}{book.mode === 'normal' ? '' : ` · ${slot.branch?.name || 'Chi nhánh chính'}`}</option>)}
              </select>
            </label>
            <button className="btn btn--primary" type="submit" disabled={!book.slot || busy === 'book'}>{busy === 'book' ? 'Đang đặt…' : 'Đặt lịch hộ'}</button>
          </form>
          {ticket && (
            <div className="admin-detail__actions">
              {ticket.resolved_at
                ? <button className="btn btn--secondary" type="button" disabled={busy === 'resolve'} onClick={() => setResolved(false)}>Mở lại yêu cầu</button>
                : <button className="btn btn--primary" type="button" disabled={busy === 'process'} onClick={processResolved}>{busy === 'process' ? 'Đang xử lý…' : 'Đã xử lý yêu cầu'}</button>}
            </div>
          )}
        </>
      )}
    </section>
  ) : null;

  return (
    <div className="shell page-block admin-page">
      <header className="page-head admin-page__head">
        <div>
          <p className="eyebrow">Khu vực quản trị</p>
          <h1>Quản lý yêu cầu</h1>
          <p className="page-head__sub">Theo dõi tin nhắn, yêu cầu khám và lịch hẹn của bệnh nhân.</p>
        </div>
      </header>

      {error && <Notice tone="error" title="Chưa thực hiện được">{error}</Notice>}
      {flash && <Notice tone="ok">{flash}</Notice>}

      {tab !== 'patients' && (
        <form className="admin-filters" onSubmit={applyFilters}>
          <input className="input" type="search" placeholder="Tên bệnh nhân" value={filters.q}
            onChange={event => setFilters({ ...filters, q: event.target.value })} />
          <label className="admin-filter-date">Từ ngày<input className="input" type="date" value={filters.from}
            onChange={event => setFilters({ ...filters, from: event.target.value })} /></label>
          <label className="admin-filter-date">Đến ngày<input className="input" type="date" value={filters.to}
            onChange={event => setFilters({ ...filters, to: event.target.value })} /></label>
          <button className="btn btn--secondary" type="submit">Lọc</button>
          <button className="btn btn--primary" type="button" onClick={loadTickets}>Làm mới</button>
        </form>
      )}

      {tab === 'patients' && (
        <form className="admin-filters" onSubmit={searchPatients}>
          <input className="input" type="search" value={patientQuery}
            placeholder="Tên, email, điện thoại, ngày sinh, địa chỉ…"
            onChange={event => setPatientQuery(event.target.value)} />
          <button className="btn btn--secondary" type="submit">{busy === 'patients' ? 'Đang tìm…' : 'Tìm bệnh nhân'}</button>
        </form>
      )}

      {tab !== 'patients' && (loading ? <SkeletonRows rows={4} label="Đang tải yêu cầu" /> : (
        <div className="admin-inbox">
          {!tickets.length && <div className="empty"><p>{tab === 'pending' ? 'Chưa có yêu cầu đang chờ xử lý.' : 'Chưa có yêu cầu đã xử lý.'}</p></div>}
          {tickets.map(item => {
            const isSelected = selected?.ticket?.kind === item.kind && selected?.ticket?.id === item.id;
            return (
              <div className={isSelected ? 'admin-ticket-item admin-ticket-item--open' : 'admin-ticket-item'} key={`${item.kind}-${item.id}`}>
                <button type="button"
                  aria-expanded={isSelected}
                  className={isSelected ? 'admin-ticket admin-ticket--selected' : 'admin-ticket'}
                  onClick={() => toggleCustomer({ patientId: item.patient_id, ticket: item })}>
                  <span className="admin-ticket__avatar" aria-hidden="true">{(item.patient_name || 'B').slice(0, 1).toUpperCase()}</span>
                  <span className="admin-ticket__body">
                    <strong>{item.patient_name || 'Bệnh nhân'}</strong>
                    <span className="admin-ticket__meta">{item.kind === 'question' ? 'Hỏi tư vấn' : 'Yêu cầu khám'} · {when(item.created_at)}</span>
                    <span className="admin-ticket__preview">{item.body}</span>
                  </span>
                  <span className={`badge ${item.kind === 'question' ? (item.raw.answer ? 'badge--confirmed' : 'badge--pending') : (item.raw.status === 'ASSIGNED' ? 'badge--confirmed' : 'badge--pending')}`}>
                    {item.kind === 'question'
                      ? (item.raw.answer ? 'Đã trả lời' : 'Chưa trả lời')
                      : (item.raw.status === 'ASSIGNED' ? 'Đã phân công' : 'Chờ phân công')}
                  </span>
                </button>
                {isSelected && detailPanel}
              </div>
            );
          })}
        </div>
      ))}

      {tab === 'patients' && (
        <div className="admin-inbox">
          {patientsSearched && !patients.length && <div className="empty"><p>Không tìm thấy bệnh nhân phù hợp.</p></div>}
          {patients.map(item => {
            const isSelected = !selected?.ticket && selected?.patientId === item.id;
            return (
              <div className={isSelected ? 'admin-ticket-item admin-ticket-item--open' : 'admin-ticket-item'} key={item.id}>
                <button type="button"
                  aria-expanded={isSelected}
                  className={isSelected ? 'admin-ticket admin-ticket--selected' : 'admin-ticket'}
                  onClick={() => toggleCustomer({ patientId: item.id })}>
                  <span className="admin-ticket__avatar" aria-hidden="true">{(item.full_name || 'B').slice(0, 1).toUpperCase()}</span>
                  <span className="admin-ticket__body"><strong>{item.full_name}</strong><span className="admin-ticket__meta">{item.email}</span></span>
                </button>
                {isSelected && detailPanel}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
