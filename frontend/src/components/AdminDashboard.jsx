import React, { useCallback, useEffect, useState } from 'react';
import {
  assignPatientRequest,
  fetchAdminPatientRequests,
  fetchDoctors,
  fetchQuestions,
  sendAnswer,
} from '../api';
import { Notice, SkeletonRows, clinicDateKey, timeLabel } from './shared';

function formatDate(value) {
  if (!value) return 'Chưa chọn ngày';
  return new Date(`${value}T00:00:00+07:00`).toLocaleDateString('vi-VN');
}

export default function AdminDashboard({ user, onLogout }) {
  const [requests, setRequests] = useState([]);
  const [requestTotal, setRequestTotal] = useState(0);
  const [doctors, setDoctors] = useState([]);
  const [questions, setQuestions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [assignment, setAssignment] = useState({});
  const [reply, setReply] = useState({});
  const [busy, setBusy] = useState('');
  const [flash, setFlash] = useState('');
  const [lastUpdated, setLastUpdated] = useState(null);

  const load = useCallback(async ({ silent = false } = {}) => {
    if (!silent) setLoading(true);
    setError('');
    try {
      const [requestData, doctorData, questionData] = await Promise.all([
        fetchAdminPatientRequests({ page: 1, limit: 100 }),
        fetchDoctors({ page: 1, limit: 100 }),
        fetchQuestions(1, undefined, 100),
      ]);
      setRequests(requestData.items || []);
      setRequestTotal(requestData.total || 0);
      setDoctors(doctorData.items || []);
      setQuestions(questionData.items || []);
      setAssignment(current => Object.fromEntries((requestData.items || []).map(item => [item.id, current[item.id] || item.doctor_id || ''])));
      setLastUpdated(new Date());
    } catch (err) {
      setError(err.detail || 'Không tải được dữ liệu quản trị.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
    const timer = window.setInterval(() => load({ silent: true }), 10000);
    const refreshWhenVisible = () => {
      if (document.visibilityState === 'visible') load({ silent: true });
    };
    document.addEventListener('visibilitychange', refreshWhenVisible);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', refreshWhenVisible);
    };
  }, [load]);

  async function assign(item) {
    const doctorId = assignment[item.id];
    if (!doctorId || busy) return;
    setBusy(`request:${item.id}`);
    setError('');
    setFlash('');
    try {
      const updated = await assignPatientRequest(item.id, doctorId);
      setRequests(current => current.map(entry => entry.id === updated.id ? updated : entry));
      setFlash(`Đã phân công ${updated.doctor_name || 'bác sĩ'} cho ${updated.patient_name}.`);
    } catch (err) {
      setError(err.detail || 'Không phân công được bác sĩ.');
    } finally {
      setBusy('');
    }
  }

  async function answer(question) {
    const text = String(reply[question.id] || '').trim();
    if (text.length < 2 || busy) return;
    setBusy(`question:${question.id}`);
    setError('');
    setFlash('');
    try {
      const updated = await sendAnswer(question.id, text);
      setQuestions(current => current.map(entry => entry.id === updated.id ? updated : entry));
      setReply(current => ({ ...current, [question.id]: '' }));
      setFlash('Đã gửi phản hồi cho người bệnh.');
    } catch (err) {
      setError(err.detail || 'Không gửi được phản hồi.');
    } finally {
      setBusy('');
    }
  }

  return (
    <div className="shell page-block admin-page">
      <header className="page-head admin-page__head">
        <div>
          <p className="eyebrow">Khu vực quản trị</p>
          <h1>Quản lý yêu cầu người bệnh</h1>
          <p className="page-head__sub">Xin chào {user?.full_name || 'quản trị viên'}. Phân loại yêu cầu khám và hỗ trợ tin nhắn trong một nơi.</p>
        </div>
        <button className="btn btn--secondary" onClick={onLogout}>Đăng xuất</button>
      </header>

      {error && <Notice tone="error" title="Không tải được dữ liệu"><button className="btn btn--secondary btn--sm" onClick={load}>Thử lại</button></Notice>}
      {flash && <Notice tone="ok">{flash}</Notice>}

      <div className="admin-stats">
        <div className="admin-stat"><strong>{requestTotal}</strong><span>Yêu cầu khám thông thường</span></div>
        <div className="admin-stat"><strong>{requests.filter(item => item.status === 'PENDING').length}</strong><span>Đang chờ phân công</span></div>
        <div className="admin-stat"><strong>{questions.filter(item => item.status !== 'ANSWERED' && !item.answer).length}</strong><span>Câu hỏi chờ phản hồi</span></div>
      </div>

      {loading ? <SkeletonRows rows={4} label="Đang tải khu vực quản trị" /> : (
        <div className="admin-grid">
          <section className="feature-panel admin-panel" aria-labelledby="admin-requests-title">
            <div className="section-head"><div><p className="home-kicker">KHÁM THÔNG THƯỜNG</p><h2 id="admin-requests-title">Yêu cầu người bệnh</h2><p className="field__hint">Tự động cập nhật mỗi 10 giây{lastUpdated ? ` · lần cuối ${lastUpdated.toLocaleTimeString('vi-VN')}` : ''}</p></div><button className="btn btn--secondary btn--sm" onClick={load}>Làm mới</button></div>
            {!requests.length && <div className="empty"><p>Chưa có yêu cầu đang chờ xử lý.</p></div>}
            <div className="admin-request-list">
              {requests.map(item => (
                <article className="admin-request" key={item.id}>
                  <div className="admin-request__head"><div><h3>{item.patient_name}</h3><p className="field__hint">Gửi lúc {clinicDateKey(item.created_at)} · {timeLabel(item.created_at)}</p></div><span className={`badge badge--${item.status === 'ASSIGNED' ? 'confirmed' : 'pending'}`}>{item.status === 'ASSIGNED' ? 'Đã phân công' : 'Chờ phân công'}</span></div>
                  <p className="admin-request__symptoms">{item.symptoms}</p>
                  <p className="admin-request__meta">Ngày mong muốn: {formatDate(item.preferred_date)} · Chuyên khoa: {item.department_name || 'Chưa chọn'}</p>
                  <div className="admin-request__assign">
                    <select className="select" value={assignment[item.id] || ''} onChange={event => setAssignment(current => ({ ...current, [item.id]: event.target.value }))}>
                      <option value="">Chọn bác sĩ phân công</option>
                      {doctors.map(doctor => <option key={doctor.id} value={doctor.id}>{doctor.title} {doctor.full_name} · {doctor.department?.name || 'Chưa cập nhật chuyên khoa'}</option>)}
                    </select>
                    <button className="btn btn--primary" disabled={!assignment[item.id] || busy === `request:${item.id}`} onClick={() => assign(item)}>{busy === `request:${item.id}` ? 'Đang lưu…' : 'Phân công'}</button>
                  </div>
                  {item.doctor_name && <p className="field__hint">Bác sĩ hiện tại: <strong>{item.doctor_name}</strong></p>}
                </article>
              ))}
            </div>
          </section>

          <section className="feature-panel admin-panel" aria-labelledby="admin-messages-title">
            <div className="section-head"><div><p className="home-kicker">HỎI ĐÁP BẤT ĐỒNG BỘ</p><h2 id="admin-messages-title">Câu hỏi người bệnh</h2><p className="field__hint">Tự động cập nhật mỗi 10 giây; bệnh viện có thể phản hồi sau.</p></div></div>
            {!questions.length && <div className="empty"><p>Chưa có tin nhắn nào.</p></div>}
            <div className="admin-question-list">
              {questions.map(question => (
                <article className="admin-question" key={question.id}>
                  <div className="admin-question__head"><strong>{question.doctor_name}</strong><span className={`badge ${question.status === 'ANSWERED' || question.answer ? 'badge--confirmed' : 'badge--pending'}`}>{question.status === 'ANSWERED' || question.answer ? 'Đã trả lời' : 'Chờ bệnh viện phản hồi'}</span></div>
                  <p className="field__hint">{clinicDateKey(question.created_at)} · {timeLabel(question.created_at)}</p>
                  <p>{question.question}</p>
                  {question.answer ? <div className="question-reply"><strong>Phản hồi</strong><p>{question.answer}</p></div> : <div className="admin-question__reply"><textarea className="textarea" rows={3} placeholder="Nhập phản hồi cho người bệnh" value={reply[question.id] || ''} onChange={event => setReply(current => ({ ...current, [question.id]: event.target.value }))} /><button className="btn btn--primary btn--sm" disabled={String(reply[question.id] || '').trim().length < 2 || busy === `question:${question.id}`} onClick={() => answer(question)}>{busy === `question:${question.id}` ? 'Đang gửi…' : 'Trả lời'}</button></div>}
                </article>
              ))}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
