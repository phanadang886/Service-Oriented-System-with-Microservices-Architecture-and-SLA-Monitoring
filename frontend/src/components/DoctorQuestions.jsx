import React, { useCallback, useEffect, useRef, useState } from 'react';
import { fetchDoctors, fetchQuestions, sendQuestion, sendReply as sendReplyApi } from '../api';
import { clinicDateKey, Notice, SkeletonRows, timeLabel } from './shared';
import { useResource } from './useResource';

function FollowUpForm({ busy, error, value, setValue, onSubmit, label, minLength, fieldId, button }) {
  return (
    <form className="feature-form" onSubmit={onSubmit}>
      <div className="field">
        <label htmlFor={fieldId} className="field__label">{label}</label>
        <textarea id={fieldId} className="textarea" rows={3} minLength={minLength} maxLength={1000} required
          disabled={busy} value={value} onChange={event => setValue(event.target.value)} />
      </div>
      {error && <Notice tone="error">{error}</Notice>}
      <div className="feature-actions">
        <button className="btn btn--primary" type="submit" disabled={busy || value.trim().length < minLength}>
          {busy ? 'Đang gửi…' : button}
        </button>
      </div>
    </form>
  );
}

function PageButtons({ page, total, size, setPage, label }) {
  const pages = Math.max(1, Math.ceil(total / size));
  if (page === 1 && pages === 1) return null;
  return (
    <nav className="pager" aria-label={label}>
      <p className="pager__meta">Trang {page} trong {pages}</p>
      <div className="pager__controls">
        <button className="btn btn--secondary btn--sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>Trang trước</button>
        <button className="btn btn--secondary btn--sm" disabled={page >= pages} onClick={() => setPage(page + 1)}>Trang sau</button>
      </div>
    </nav>
  );
}

function QuestionComposer({ selected, onSelect, onSent, onOpenAuth }) {
  const [page, setPage] = useState(1);
  const [question, setQuestion] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const intent = useRef(null);
  const load = useCallback(signal => fetchDoctors({ acceptsQuestions: true, limit: 10, page, signal }), [page]);
  const choices = useResource(load, !selected);

  async function submit(event) {
    event.preventDefault();
    const text = question.trim();
    const selectedDoctorId = selected?.id || null;
    if (busy || text.length < 5) return;
    if (intent.current?.doctor !== selectedDoctorId || intent.current?.text !== text) {
      // Keep the same identifier if the response is lost and the patient retries.
      const bytes = crypto.getRandomValues(new Uint8Array(16));
      bytes[6] = (bytes[6] & 15) | 64;
      bytes[8] = (bytes[8] & 63) | 128;
      const hex = Array.from(bytes, b => b.toString(16).padStart(2, '0')).join('');
      intent.current = { doctor: selectedDoctorId, text, id: hex.replace(/^(........)(....)(....)(....)/, '$1-$2-$3-$4-') };
    }
    setBusy(true);
    setError('');
    try {
      await sendQuestion(intent.current.id, selectedDoctorId, text);
      intent.current = null;
      setQuestion('');
      onSent();
    } catch (err) {
      setError(err.detail || 'Không gửi được câu hỏi. Vui lòng thử lại.');
      if (err.status === 401) onOpenAuth();
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="feature-panel feature-form" aria-labelledby="ask-title">
      <h2 id="ask-title">Gửi câu hỏi đến bệnh viện</h2>
      <p className="field__hint">Bệnh viện sẽ tiếp nhận và phản hồi sau. Đây không phải kênh trò chuyện trực tiếp.</p>
      {selected ? (
        <div className="feature-actions"><strong>{selected.full_name}</strong>
          <button className="btn btn--secondary btn--sm" disabled={busy} onClick={() => { onSelect(null); setError(''); }}>Đổi bác sĩ</button>
        </div>
      ) : (
        <>
          {choices.loading && <SkeletonRows rows={2} label="Đang tải bác sĩ" />}
          {choices.error && <Notice tone="error" title="Không tải được bác sĩ">
            <button className="btn btn--secondary btn--sm" onClick={choices.reload}>Thử lại</button></Notice>}
          {choices.data?.total === 0 && <p>Bạn có thể gửi câu hỏi trực tiếp đến bệnh viện.</p>}
          {choices.data?.total > 0 && <>
            <div className="field">
              <label className="field__label" htmlFor="question-doctor">Chọn bác sĩ nhận câu hỏi</label>
              <select id="question-doctor" className="select" value="" onChange={event =>
                onSelect(choices.data.items.find(doctor => doctor.id === event.target.value))}>
                <option value="">Bệnh viện tiếp nhận (không chọn bác sĩ)</option>
                {choices.data.items.map(doctor => <option key={doctor.id} value={doctor.id}>{doctor.full_name}</option>)}
              </select>
            </div>
            <PageButtons page={page} size={10} total={choices.data.total} setPage={setPage} label="Trang bác sĩ nhận câu hỏi" />
          </>}
        </>
      )}
      <FollowUpForm busy={busy} error={error} value={question} setValue={setQuestion} onSubmit={submit}
        label="Câu hỏi của bạn" minLength={5} fieldId="question-text" button="Gửi câu hỏi" />
    </section>
  );
}

function QuestionThread({ entry, canAnswer, onSent, onOpenAuth }) {
  const [answer, setAnswer] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function reply(event) {
    event.preventDefault();
    if (busy || answer.trim().length < 2) return;
    setBusy(true);
    setError('');
    try {
      await sendReplyApi(entry.id, answer.trim());
      onSent();
    } catch (err) {
      setError(err.detail || 'Không gửi được câu trả lời. Vui lòng thử lại.');
      if (err.status === 401) onOpenAuth();
    } finally {
      setBusy(false);
    }
  }
  return (
    <li className="feature-panel question-thread">
      <div className="feature-actions">
        <h3>{entry.doctor_name}</h3>
        <span className={`badge ${entry.status === 'ANSWERED' || entry.answer ? 'badge--confirmed' : 'badge--pending'}`}>
          {entry.status === 'ANSWERED' || entry.answer ? 'Đã trả lời' : 'Đang chờ bệnh viện phản hồi'}
        </span>
      </div>
      <p className="field__hint">{clinicDateKey(entry.created_at)} · {timeLabel(entry.created_at)}</p>
      <p className="question-text">{entry.question}</p>
      {(entry.replies || []).map(item => (
        <div className="question-reply" key={item.id}>
          <strong>{item.author_role === 'ADMIN' ? 'Bệnh viện' : 'Bác sĩ'} · {timeLabel(item.created_at)}</strong>
          <p className="question-text">{item.body}</p>
        </div>
      ))}
      {!(entry.replies || []).length && entry.answer && <div className="question-reply"><strong>Phản hồi từ bệnh viện</strong><p className="question-text">{entry.answer}</p></div>}
      {canAnswer && <FollowUpForm busy={busy} error={error} value={answer} setValue={setAnswer} onSubmit={reply}
        label="Câu trả lời" minLength={2} fieldId={`reply-${entry.id}`} button="Gửi phản hồi" />}
    </li>
  );
}

export default function DoctorQuestions({ user, selected, onSelect, onOpenAuth }) {
  const [page, setPage] = useState(1);
  const [flash, setFlash] = useState('');
  const load = useCallback(signal => fetchQuestions(page, signal), [page]);
  const isPatient = user?.role === 'PATIENT';
  const isDoctor = user?.role === 'DOCTOR';
  const inbox = useResource(load, isPatient || isDoctor);
  useEffect(() => {
    if (!isPatient && !isDoctor) return undefined;
    const refresh = () => {
      if (document.visibilityState === 'visible') inbox.reload();
    };
    const timer = window.setInterval(refresh, 10000);
    document.addEventListener('visibilitychange', refresh);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', refresh);
    };
  }, [isPatient, isDoctor, inbox.reload]);
  return (
    <div className="shell page-block">
      <header className="page-head"><div><p className="eyebrow">Hộp thư riêng</p>
        <h1>Hỏi tư vấn</h1><p className="page-head__sub">Gửi câu hỏi về lịch khám, chi phí và chuẩn bị trước buổi khám. Bộ phận tư vấn hoặc bác sĩ sẽ phản hồi sau tại hộp thư này.</p></div></header>
      {!user && <div className="empty"><p>Đăng nhập để sử dụng hộp thư hỏi đáp.</p>
        <button className="btn btn--primary" onClick={onOpenAuth}>Đăng nhập</button></div>}
      {user && !isPatient && !isDoctor && <p>Hộp thư dành cho tài khoản bệnh nhân và bác sĩ.</p>}
      <div className="feature-stack">
        {isPatient && <QuestionComposer selected={selected} onSelect={onSelect} onOpenAuth={onOpenAuth}
          onSent={() => { setPage(1); inbox.reload(); setFlash('Bệnh viện đã tiếp nhận câu hỏi. Bạn sẽ nhận phản hồi sau tại hộp thư này.'); }} />}
        {(isPatient || isDoctor) && <section aria-labelledby="inbox-title">
          <div className="section-head"><h2 id="inbox-title">{isPatient ? 'Câu hỏi của tôi' : 'Câu hỏi được gửi đến'}</h2>
            <button className="btn btn--secondary btn--sm" onClick={inbox.reload}>Tải lại</button></div>
          {flash && <Notice tone="ok">{flash}</Notice>}
          {inbox.loading && <SkeletonRows rows={2} label="Đang tải hộp thư" />}
          {inbox.error && <Notice tone="error" title="Không tải được hộp thư">
            <button className="btn btn--secondary btn--sm" onClick={inbox.error.status === 401 ? onOpenAuth : inbox.reload}>
              {inbox.error.status === 401 ? 'Đăng nhập lại' : 'Thử lại'}</button></Notice>}
          {inbox.data?.items.length === 0 && <div className="empty"><p>Chưa có câu hỏi trên trang này.</p></div>}
          {inbox.data && <>
            <ul className="feature-stack question-list">{inbox.data.items.map(entry => <QuestionThread key={entry.id}
              entry={entry} canAnswer={isDoctor} onOpenAuth={onOpenAuth}
              onSent={() => { inbox.reload(); setFlash('Đã gửi phản hồi.'); }} />)}</ul>
            <PageButtons page={page} size={10} total={inbox.data.total} setPage={setPage} label="Trang câu hỏi" />
          </>}
        </section>}
      </div>
    </div>
  );
}
