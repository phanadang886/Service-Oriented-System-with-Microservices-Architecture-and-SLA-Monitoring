import React, { useEffect, useState } from 'react';
import { fetchDepartments, fetchDoctors, submitReview } from '../api';
import { Notice } from './shared';

export default function ReviewPage({ user, onNavigate, onOpenAuth }) {
  const [departments, setDepartments] = useState([]);
  const [doctors, setDoctors] = useState([]);
  const [departmentId, setDepartmentId] = useState('');
  const [doctorId, setDoctorId] = useState('');
  const [score, setScore] = useState(0);
  const [review, setReview] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let cancelled = false;
    fetchDepartments(1, 100)
      .then(data => { if (!cancelled) setDepartments(data.items || []); })
      .catch(() => { if (!cancelled) setError('Không tải được danh sách chuyên khoa.'); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    setDoctorId('');
    if (!departmentId) { setDoctors([]); return undefined; }
    let cancelled = false;
    fetchDoctors({ department_id: departmentId, page: 1, limit: 100 })
      .then(data => { if (!cancelled) setDoctors(data.items || []); })
      .catch(() => { if (!cancelled) setDoctors([]); });
    return () => { cancelled = true; };
  }, [departmentId]);

  async function save(event) {
    event.preventDefault();
    if (!departmentId || !score || busy) return;
    setBusy(true);
    setError('');
    setSaved(false);
    try {
      await submitReview({
        department_id: departmentId,
        doctor_id: doctorId || null,
        score,
        review: review.trim(),
      });
      setSaved(true);
      setScore(0);
      setReview('');
    } catch (err) {
      setError(err.detail || 'Không gửi được đánh giá. Vui lòng thử lại.');
    } finally {
      setBusy(false);
    }
  }

  if (!user) {
    return (
      <div className="shell page-block">
        <button className="back-link" onClick={() => onNavigate('home')}>← Về trang chủ</button>
        <div className="empty">
          <h1>Đánh giá trải nghiệm</h1>
          <p>Đăng nhập để gửi đánh giá cho bệnh viện.</p>
          <button className="btn btn--primary" onClick={onOpenAuth}>Đăng nhập</button>
        </div>
      </div>
    );
  }

  return (
    <div className="content-page shell review-page">
      <button className="back-link" onClick={() => onNavigate('home')}>← Về trang chủ</button>
      <p className="home-kicker">TRẢI NGHIỆM NGƯỜI BỆNH</p>
      <h1 className="content-page__title">Đánh giá</h1>
      <p className="content-page__intro">Chia sẻ trải nghiệm để bệnh viện cải thiện chất lượng phục vụ.</p>
      {saved && <Notice tone="ok" title="Đã gửi đánh giá">Cảm ơn bạn đã chia sẻ trải nghiệm.</Notice>}
      {error && <Notice tone="error">{error}</Notice>}
      <form className="feature-panel review-form" onSubmit={save}>
        <label className="field">
          <span className="field__label">Chọn khoa</span>
          <select className="select" value={departmentId} onChange={event => setDepartmentId(event.target.value)} disabled={loading || busy} required>
            <option value="">Chọn chuyên khoa</option>
            {departments.map(department => <option key={department.id} value={department.id}>{department.name}</option>)}
          </select>
        </label>
        <label className="field">
          <span className="field__label">Chọn bác sĩ <small>(Tùy chọn)</small></span>
          <select className="select" value={doctorId} onChange={event => setDoctorId(event.target.value)} disabled={!departmentId || busy}>
            <option value="">Không chọn bác sĩ</option>
            {doctors.map(doctor => <option key={doctor.id} value={doctor.id}>{doctor.title} {doctor.full_name}</option>)}
          </select>
        </label>
        <fieldset className="rating-input review-score">
          <legend>Số sao</legend>
          <div className="review-stars" role="radiogroup" aria-label="Chọn số sao">
            {[1, 2, 3, 4, 5].map(value => <button key={value} type="button" className={value <= score ? 'review-star review-star--active' : 'review-star'} aria-label={`${value} sao`} aria-pressed={value <= score} onClick={() => setScore(value)} disabled={busy}>{value <= score ? '★' : '☆'}</button>)}
          </div>
        </fieldset>
        <label className="field">
          <span className="field__label">Đánh giá</span>
          <textarea className="textarea" rows={5} maxLength={2000} value={review} onChange={event => setReview(event.target.value)} placeholder="Chia sẻ trải nghiệm của bạn về cơ sở vật chất, quy trình hoặc buổi khám..." disabled={busy} />
        </label>
        <button className="btn btn--primary" type="submit" disabled={!departmentId || !score || busy}>{busy ? 'Đang gửi…' : 'Gửi đánh giá'}</button>
      </form>
    </div>
  );
}
