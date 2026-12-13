import React, { useCallback, useState } from 'react';
import { fetchRating, submitRating } from '../api';
import Dialog from './Dialog';
import { useResource } from './useResource';
import { appointmentCode, Notice, SkeletonRows } from './shared';

export default function RatingDialog({ appointment, onClose, onOpenAuth }) {
  const load = useCallback(signal => fetchRating(appointment.id, signal), [appointment.id]);
  const rating = useResource(load);
  const [score, setScore] = useState(0);
  const [saved, setSaved] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const current = saved ?? rating.data?.score;

  async function save(event) {
    event.preventDefault();
    if (!score || busy) return;
    setBusy(true);
    setError(null);
    try {
      const result = await submitRating(appointment.id, score);
      setSaved(result.score);
    } catch (err) {
      if (err.code === 'RATING_ALREADY_SUBMITTED') rating.reload();
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  function signIn() {
    onClose();
    onOpenAuth();
  }

  return (
    <Dialog open variant="rating" title="Đánh giá buổi khám" subtitle={`Mã lịch ${appointmentCode(appointment.id)}`} onClose={onClose} busy={busy}>
      <div className="dialog__body">
        {rating.loading && <SkeletonRows rows={1} label="Đang tải đánh giá" />}
        {rating.error && <Notice tone="error" title="Không tải được đánh giá">
          <button className="btn btn--secondary btn--sm" onClick={rating.error.status === 401 ? signIn : rating.reload}>
            {rating.error.status === 401 ? 'Đăng nhập lại' : 'Thử lại'}
          </button>
        </Notice>}
        {current != null && <Notice tone="ok" title={`Đã lưu đánh giá: ${current}/5`}>Tên và thông tin lịch hẹn không hiển thị công khai.</Notice>}
        {rating.data && current == null && <form className="feature-form" onSubmit={save}>
          <p>Mỗi lịch đủ điều kiện được gửi một điểm. Hồ sơ bác sĩ chỉ hiển thị điểm trung bình và số lượt.</p>
          <fieldset className="rating-input"><legend>Chọn mức đánh giá từ 1 đến 5</legend>
            <div className="feature-actions">{[1, 2, 3, 4, 5].map(value => <label key={value}>
              <input type="radio" name="score" value={value} checked={score === value} required disabled={busy}
                onChange={() => setScore(value)} /> {value}
            </label>)}</div>
          </fieldset>
          {error && <Notice tone="error">{error.detail || 'Không lưu được đánh giá.'}{error.status === 401 &&
            <button className="btn btn--secondary btn--sm" type="button" onClick={signIn}>Đăng nhập lại</button>}</Notice>}
          <div className="feature-actions"><button className="btn btn--primary" type="submit" disabled={!score || busy}>
            {busy ? 'Đang gửi…' : 'Gửi đánh giá'}</button></div>
        </form>}
      </div>
    </Dialog>
  );
}
