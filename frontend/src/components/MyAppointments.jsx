import React, { useCallback, useEffect, useRef, useState } from 'react';
import { cancelAppointment, fetchMyAppointments } from '../api';
import BookingModal from './BookingModal';
import { Notice, SkeletonRows, appointmentCode, clinicDateKey, splitDate } from './shared';

const STATUS_LABEL = {
  CONFIRMED: 'Đã xác nhận',
  CANCELLED: 'Đã huỷ',
  PENDING: 'Chờ xác nhận',
};

const FILTERS = [
  { key: '', label: 'Tất cả' },
  { key: 'CONFIRMED', label: 'Sắp tới' },
  { key: 'CANCELLED', label: 'Đã huỷ' },
];

function isUpcoming(item) {
  return item.status === 'CONFIRMED' && Date.parse(item.slot?.start_time) > Date.now();
}

function hasStarted(item) {
  return Date.parse(item.slot?.start_time) <= Date.now();
}

export default function MyAppointments({ user, onOpenAuth, onBrowse, onRate }) {
  const [appointments, setAppointments] = useState([]);
  const [filter, setFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busyId, setBusyId] = useState(null);
  const [confirmId, setConfirmId] = useState(null);
  const [flash, setFlash] = useState('');
  const [needsAuth, setNeedsAuth] = useState(false);
  const [rescheduleItem, setRescheduleItem] = useState(null);
  const activeRequest = useRef(null);

  const load = useCallback(async () => {
    if (!user) return;
    activeRequest.current?.abort();
    const request = new AbortController();
    activeRequest.current = request;
    setLoading(true);
    setError('');
    setNeedsAuth(false);
    try {
      const limit = 100;
      const items = [];
      for (let page = 1; ; page++) {
        const data = await fetchMyAppointments({ page, limit, signal: request.signal });
        if (request.signal.aborted) return;
        items.push(...data.items);
        if (page * limit >= data.total || !data.items.length) break;
      }
      setAppointments([...new Map(items.map(item => [item.id, item])).values()]);
    } catch (err) {
      if (request.signal.aborted) return;
      setAppointments([]);
      setNeedsAuth(err.status === 401);
      setError(err.status === 401 ? 'Phiên đăng nhập đã hết hạn.' : 'Không tải được danh sách. Lịch đã đặt vẫn được giữ nguyên.');
    } finally {
      if (!request.signal.aborted) setLoading(false);
    }
  }, [user]);

  useEffect(() => {
    load();
    return () => activeRequest.current?.abort();
  }, [load]);

  async function cancel(item) {
    if (busyId !== null) return;
    if (hasStarted(item)) {
      setConfirmId(null);
      setError('Lịch này đã đến giờ khám.');
      return;
    }
    setBusyId(item.id);
    setError('');
    setFlash('');
    try {
      await cancelAppointment(item.id);
      setFlash('Đã huỷ lịch. Khung giờ được mở lại cho người khác.');
      await load();
    } catch (err) {
      if (err.code === 'ALREADY_CANCELLED') {
        setFlash('Lịch này đã huỷ trước đó.');
        await load();
      } else if (err.code === 'ALREADY_CHECKED_IN') {
        setFlash('Lịch đã được tiếp đón và không thể hủy.');
        await load();
      } else if (err.status === 401) {
        setNeedsAuth(true);
        setError('Phiên đăng nhập đã hết hạn.');
        onOpenAuth();
      } else {
        setError(err.detail || 'Không huỷ được lịch này.');
      }
    } finally {
      setBusyId(null);
      setConfirmId(null);
    }
  }

  if (!user) {
    return (
      <div className="shell">
        <div className="empty page-block">
          <h1>Cần đăng nhập</h1>
          <p>Lịch hẹn gắn với tài khoản của bạn. Đăng nhập để xem và huỷ lịch.</p>
          <button className="btn btn--primary" onClick={onOpenAuth}>Đăng nhập</button>
        </div>
      </div>
    );
  }

  const upcoming = appointments.filter(isUpcoming);
  const visible = filter === 'CONFIRMED' ? upcoming : filter ? appointments.filter(item => item.status === filter) : appointments;

  return (
    <div className="shell page-block">
      <header className="page-head">
        <div>
          <p className="eyebrow">Hồ sơ đặt lịch</p>
          <h1>Lịch của tôi</h1>
          <p className="page-head__sub">
            Theo dõi lịch khám và chủ động thay đổi kế hoạch của bạn.
          </p>
        </div>
        <div className="segmented" role="group" aria-label="Lọc theo trạng thái">
          {FILTERS.map(option => (
            <button
              key={option.key}
              type="button"
              aria-pressed={filter === option.key}
              onClick={() => { setFilter(option.key); setConfirmId(null); }}
            >
              {option.label}
            </button>
          ))}
        </div>
      </header>

      {error && (
        <Notice tone="error" title="Không thể hoàn tất thao tác">
          {error}{' '}
          <button className="btn btn--secondary btn--sm" onClick={needsAuth ? onOpenAuth : load}>
            {needsAuth ? 'Đăng nhập' : 'Tải lại lịch hẹn'}
          </button>
        </Notice>
      )}
      {flash && <Notice tone="ok">{flash}</Notice>}

      {loading ? (
        <SkeletonRows rows={3} label="Đang tải lịch hẹn" />
      ) : error && !appointments.length ? null : visible.length === 0 ? (
        <div className="empty">
          <h2>{filter ? 'Không có lịch ở trạng thái này' : 'Lịch khám đầu tiên bắt đầu từ đây'}</h2>
          <p>
            {filter
              ? 'Chọn “Tất cả” để xem toàn bộ lịch hẹn.'
              : 'Chọn một bác sĩ và giữ một khung giờ để bắt đầu.'}
          </p>
          {!filter && onBrowse && (
            <button className="btn btn--primary" onClick={onBrowse}>Tìm bác sĩ</button>
          )}
        </div>
      ) : (
        <>
          <p className="results-meta" role="status">{visible.length} lịch hẹn · {upcoming.length} sắp tới</p>
          <ul className="appointment-list">
            {visible.map(item => {
              const when = splitDate(item.slot?.start_time);
              const cancelled = item.status === 'CANCELLED';
              const started = hasStarted(item);
              const confirming = confirmId === item.id;
              return (
                <li className={`appt${confirming ? ' appt--confirm' : ''}`} key={item.id}>
                  <div>
                    <p className="appt__day">{when.day}</p>
                    <p className="appt__month">{when.month} {when.weekday}</p>
                    <p className="appt__time">{when.time || '—'}</p>
                  </div>
                  <div>
                    <p className="appt__code">Mã {appointmentCode(item.id)}</p>
                    {item.branch && <p className="appt__note">{item.branch.name}</p>}
                    {item.appointment_type === 'PERIODIC' && <p className="appt__note">Khám sức khỏe định kỳ</p>}
                    <p className="appt__badge">
                      <span className={`badge badge--${item.status.toLowerCase()}`}>
                        {item.checked_in_at ? 'Đã tiếp đón' : (STATUS_LABEL[item.status] || item.status)}
                      </span>
                    </p>
                    {item.note && <p className="appt__note">Ghi chú: {item.note}</p>}
                    {cancelled && item.cancel_reason && (
                      <p className="appt__note">Lý do huỷ: {item.cancel_reason}</p>
                    )}
                  </div>
                  <div className="appt__actions">
                    {user.role === 'PATIENT' && item.status === 'CONFIRMED' &&
                      Date.parse(item.slot?.end_time || item.slot?.start_time) <= Date.now() && (
                      <button className="btn btn--secondary btn--sm" onClick={() => onRate(item)}>Đánh giá</button>
                    )}
                    {user.role === 'PATIENT' && item.status === 'CONFIRMED' && !started && !item.checked_in_at && !confirming && (
                      <button className="btn btn--secondary btn--sm" disabled={busyId !== null}
                        onClick={() => setRescheduleItem(item)}>Đổi lịch</button>
                    )}
                    {cancelled || started || item.checked_in_at ? (
                      <span className="appt__inactive">
                        {cancelled ? 'Đã huỷ · không thể thao tác' : item.checked_in_at ? 'Đã tiếp đón · không thể huỷ' : 'Đã đến giờ khám'}
                      </span>
                    ) : confirming ? (
                      <div className="appt__confirm">
                        <span className="appt__confirm-text">Huỷ lịch này?</span>
                        <button className="btn btn--danger btn--sm" disabled={busyId === item.id} onClick={() => cancel(item)}>
                          {busyId === item.id ? 'Đang huỷ…' : 'Xác nhận huỷ'}
                        </button>
                        <button className="btn btn--quiet btn--sm" disabled={busyId === item.id} onClick={() => setConfirmId(null)}>
                          Giữ lịch
                        </button>
                      </div>
                    ) : (
                      <button className="btn btn--danger btn--sm" disabled={busyId !== null} onClick={() => setConfirmId(item.id)}>
                        Huỷ lịch
                      </button>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        </>
      )}
      {rescheduleItem && (
        <BookingModal
          key={`reschedule-${rescheduleItem.id}`}
          doctor={{
            id: rescheduleItem.doctor_id,
            title: '',
            full_name: rescheduleItem.doctor_name || 'Bác sĩ',
            department: { name: rescheduleItem.department_name || 'Đa khoa' },
            price: rescheduleItem.price || 0,
          }}
          initialDate={clinicDateKey(rescheduleItem.slot?.start_time)}
          isOpen
          onClose={() => setRescheduleItem(null)}
          user={user}
          onOpenAuth={onOpenAuth}
          onViewAppointments={async () => { setRescheduleItem(null); await load(); }}
          rescheduleId={rescheduleItem.id}
        />
      )}
    </div>
  );
}
