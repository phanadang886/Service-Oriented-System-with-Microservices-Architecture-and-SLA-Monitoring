import React, { useCallback } from 'react';
import { fetchDoctorProfile, fetchDoctorRatings, fetchDoctorSlots } from '../api';
import { useResource } from './useResource';
import { Notice, SkeletonRows, clinicDateKey, formatPrice, timeLabel } from './shared';

function DoctorOverview({ doctor, onBook, onAsk }) {
  const getRating = useCallback(signal => fetchDoctorRatings(doctor.id, signal), [doctor.id]);
  const getSlot = useCallback(signal => fetchDoctorSlots(doctor.id, '', { upcoming: true, signal }), [doctor.id]);
  const rating = useResource(getRating);
  const slots = useResource(getSlot);
  const nextSlot = slots.data?.items[0];

  return (
    <>
      <header className="page-head">
        <div>
          <p className="eyebrow">Hồ sơ bác sĩ · {doctor.department.name}</p>
          <h1>{doctor.full_name}</h1>
          <p className="page-head__sub">{doctor.title}</p>
        </div>
        <div className="feature-actions">
          <button className="btn btn--primary" onClick={() => onBook(doctor)}>Đặt lịch khám</button>
          {doctor.accepts_questions && <button className="btn btn--secondary" onClick={() => onAsk(doctor)}>Hỏi tư vấn</button>}
        </div>
      </header>
      <div className="feature-grid">
        <section className="feature-panel" aria-labelledby="doctor-details">
          <h2 id="doctor-details">Thông tin khám</h2>
          <dl className="feature-details">
            <div><dt>Chuyên khoa</dt><dd>{doctor.department.name}</dd></div>
            <div><dt>Phí mỗi lượt khám</dt><dd>{formatPrice(doctor.price)}</dd></div>
            <div><dt>Khung giờ công bố gần nhất</dt><dd>
              {slots.loading ? 'Đang tải khung giờ…' : slots.error ? (
                <button className="btn btn--quiet btn--sm" onClick={slots.reload}>Tải lại khung giờ</button>
              ) : nextSlot ? `${timeLabel(nextSlot.start_time)} · ${clinicDateKey(nextSlot.start_time)}` : 'Chưa có khung giờ sắp tới'}
            </dd></div>
          </dl>
          {doctor.department_description && <p>{doctor.department_description}</p>}
          <p className="field__hint">Phí và lịch khám là dữ liệu minh họa. Khung giờ chỉ được giữ khi đặt thành công.</p>
        </section>
        <section className="feature-panel" aria-labelledby="doctor-rating">
          <h2 id="doctor-rating">Đánh giá</h2>
          {rating.loading ? <SkeletonRows rows={1} label="Đang tải đánh giá" /> : rating.error ? (
            <Notice tone="error" title="Không tải được đánh giá">
              <button className="btn btn--secondary btn--sm" onClick={rating.reload}>Thử lại</button>
            </Notice>
          ) : rating.data?.count ? (
            <p><strong className="feature-score">{rating.data.average.toLocaleString('vi-VN')} / 5</strong> · {rating.data.count} lượt đánh giá</p>
          ) : <p>Chưa có đánh giá.</p>}
          <p className="field__hint">Bệnh nhân gửi điểm ẩn danh cho lịch đủ điều kiện trong mục “Lịch của tôi”.</p>
        </section>
      </div>
      {!doctor.accepts_questions && <p className="feature-footnote">Bác sĩ này chưa mở hộp thư hỏi đáp trên MedBooking.</p>}
    </>
  );
}

export default function DoctorProfile({ doctorId, onBack, onBook, onAsk }) {
  const load = useCallback(signal => fetchDoctorProfile(doctorId, signal), [doctorId]);
  const { data, loading, error, reload } = useResource(load);
  return (
    <div className="shell page-block">
      <button className="btn btn--quiet feature-back" onClick={onBack}>Quay lại danh sách</button>
      {loading && <SkeletonRows rows={2} label="Đang tải hồ sơ bác sĩ" />}
      {error && <Notice tone="error" title={error.status === 404 ? 'Không tìm thấy bác sĩ' : 'Không tải được hồ sơ'}>
        {error.status !== 404 && <button className="btn btn--secondary btn--sm" onClick={reload}>Thử lại</button>}
      </Notice>}
      {data && <DoctorOverview doctor={data} onBook={onBook} onAsk={onAsk} />}
    </div>
  );
}
