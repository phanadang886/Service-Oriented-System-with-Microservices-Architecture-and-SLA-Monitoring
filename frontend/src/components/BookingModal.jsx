import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { bookAppointment, fetchBranches, fetchDoctorSlots, fetchSlotCapacities, rescheduleAppointment } from '../api';
import Dialog from './Dialog';
import { Notice, appointmentCode, catalogDatesFor, clinicDateKey, formatPrice, timeLabel } from './shared';

const SLOT_ERRORS = {
  SLOT_TAKEN: { title: 'Khung giờ vừa có người đặt', message: 'Lịch chưa được tạo. Chọn một khung giờ khác.' },
  SLOT_FULL: { title: 'Khung giờ đã đủ chỗ', message: 'Khung giờ này đã đủ 3 bệnh nhân khám theo yêu cầu. Chọn một khung giờ khác.' },
  SLOT_EXPIRED: { title: 'Khung giờ đã qua', message: 'Chọn khung giờ còn lại hoặc chọn ngày khác.' },
  SLOT_UNAVAILABLE: { title: 'Khung giờ không khả dụng', message: 'Bác sĩ không nhận khung giờ này. Chọn một khung giờ khác.' },
  SLOT_NOT_FOUND: { title: 'Khung giờ không còn trong lịch', message: 'Chọn khung giờ khác sau khi danh sách cập nhật.' },
};

export default function BookingModal({ doctor, initialDate = '', isOpen, onClose, user, onOpenAuth, onViewAppointments, rescheduleId = null }) {
  const today = clinicDateKey();
  const [date, setDate] = useState(initialDate || null);
  const [branchId, setBranchId] = useState('');
  const [branches, setBranches] = useState([]);
  const [branchError, setBranchError] = useState(false);
  const [slots, setSlots] = useState([]);
  const [slotCapacities, setSlotCapacities] = useState({});
  const [selected, setSelected] = useState(null);
  const [lockedSlots, setLockedSlots] = useState({});
  const [note, setNote] = useState('');
  const [loading, setLoading] = useState(true);
  const [retry, setRetry] = useState(0);
  const [saving, setSaving] = useState(false);
  const [loadError, setLoadError] = useState('');
  const [error, setError] = useState(null);
  const [success, setSuccess] = useState(null);
  const handoff = useRef(false);
  const action = useRef(null);

  useLayoutEffect(() => {
    if (isOpen && handoff.current) {
      handoff.current = false;
      action.current?.focus();
    }
  }, [isOpen]);

  useEffect(() => {
    const controller = new AbortController();
    async function loadBranches() {
      const items = [];
      for (let page = 1; ; page += 1) {
        const result = await fetchBranches(page, controller.signal);
        items.push(...result.items);
        if (items.length >= result.total || result.items.length === 0) break;
      }
      if (!controller.signal.aborted) {
        setBranches(items);
        setBranchError(false);
      }
    }
    loadBranches().catch(() => { if (!controller.signal.aborted) setBranchError(true); });
    return () => controller.abort();
  }, [retry]);

  useEffect(() => {
    if (date === '') return;
    const controller = new AbortController();
    const { signal } = controller;
    async function loadSlots() {
      try {
        if (date === null) {
          const upcoming = await fetchDoctorSlots(doctor.id, '', { upcoming: true, branchId, signal });
          if (signal.aborted) return;
          if (upcoming.items.length) {
            setDate(clinicDateKey(upcoming.items[0].start_time));
          } else {
            setLoading(false);
          }
          return;
        }
        const results = await Promise.all(
          catalogDatesFor(date).map(utcDate => fetchDoctorSlots(doctor.id, utcDate, { branchId, signal })),
        );
        if (signal.aborted) return;
        const nextSlots = results.flatMap(data => data.items || []).filter(slot => clinicDateKey(slot.start_time) === date);
        const capacityRows = nextSlots.length
          ? await fetchSlotCapacities(nextSlots.map(slot => slot.id), signal)
          : [];
        if (signal.aborted) return;
        setSlots(nextSlots);
        setSlotCapacities(Object.fromEntries(capacityRows.map(item => [item.slot_id, item])));
        setLoading(false);
      } catch {
        if (signal.aborted) return;
        setLoadError('Không tải được khung giờ. Vui lòng thử lại.');
        setLoading(false);
      }
    }
    loadSlots();
    return () => controller.abort();
  }, [doctor.id, date, branchId, retry]);

  function reloadSlots() {
    setLoading(true);
    setLoadError('');
    setSlotCapacities({});
    setRetry(count => count + 1);
  }

  function changeDate(value) {
    setDate(value);
    setSlots([]);
    setSlotCapacities({});
    setSelected(null);
    setError(null);
    setLoadError('');
    setLoading(Boolean(value));
  }

  function findNextDate() {
    changeDate(null);
    reloadSlots();
  }

  function lockSlot(id, reason) {
    setLockedSlots(current => ({ ...current, [id]: reason }));
    setSelected(null);
  }

  function openAuth() {
    handoff.current = true;
    onOpenAuth();
  }

  async function submit(event) {
    event.preventDefault();
    if (!selected || saving || loading || loadError || date < today) return;
    if (new Date(selected.start_time).getTime() <= Date.now()) {
      setError(SLOT_ERRORS.SLOT_EXPIRED);
      lockSlot(selected.id, 'Đã qua');
      return;
    }
    if (!user) {
      openAuth();
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const created = rescheduleId
        ? await rescheduleAppointment(rescheduleId, doctor.id, selected.id)
        : await bookAppointment(doctor.id, selected.id, note.trim());
      lockSlot(selected.id, 'Đã đặt');
      setSuccess({ id: created.id, date: clinicDateKey(created.slot?.start_time || selected.start_time),
        time: slotLabel(selected), branch: created.branch?.name || selected.branch?.name });
    } catch (err) {
      if (Object.hasOwn(SLOT_ERRORS, err.code)) {
        setError(SLOT_ERRORS[err.code]);
        const reason = { SLOT_EXPIRED: 'Đã qua', SLOT_TAKEN: 'Đã kín', SLOT_FULL: 'Đã đủ 3 chỗ' }[err.code] || 'Không khả dụng';
        lockSlot(selected.id, reason);
        reloadSlots();
      } else if (err.status === 401) {
        setError({ title: 'Phiên đăng nhập đã hết hạn', message: 'Đăng nhập lại để tiếp tục đặt lịch.' });
        openAuth();
      } else if (err.code === 'ALREADY_CHECKED_IN') {
        setError({ title: 'Lịch đã được tiếp đón', message: 'Lịch này không còn đủ điều kiện để đổi. Hãy tải lại danh sách lịch hẹn.' });
      } else if (err.code === 'ALREADY_CANCELLED') {
        setError({ title: 'Lịch đã bị hủy', message: 'Lịch này không còn đủ điều kiện để đổi.' });
      } else {
        setError({ title: 'Chưa đặt được lịch', message: 'Kiểm tra kết nối rồi thử lại.' });
      }
    } finally {
      setSaving(false);
    }
  }

  const price = formatPrice(doctor.price);
  const summary = selected ? `${displayDate(date)} · ${slotLabel(selected)}` : 'Chưa chọn khung giờ';
  const doctorName = [doctor.title, doctor.full_name].filter(Boolean).join(' ');

  return (
    <Dialog open={isOpen} variant="booking" title={rescheduleId ? 'Đổi lịch khám' : 'Đặt lịch khám'} onClose={onClose} busy={saving}
      subtitle={success ? 'Lịch hẹn đã được xác nhận.' : 'Chọn ngày và khung giờ thuận tiện.'}>
      <div className="booking-doctor">
        <div>
          <strong>{doctorName}</strong>
          <p>{doctor.department?.name || 'Đa khoa'} · 30 phút / lượt khám</p>
        </div>
        <strong>{price}</strong>
      </div>
      {success ? (
        <div className="dialog__body">
          <Notice tone="ok" title={`${rescheduleId ? 'Đổi lịch thành công' : 'Đặt lịch thành công'} · Mã ${appointmentCode(success.id)}`}>
            {displayDate(success.date)} · {success.time}{success.branch && ` · ${success.branch}`}. Xem lại thông tin trong mục “Lịch của tôi”.
          </Notice>
          <div className="dialog__actions">
            <button className="btn btn--primary" type="button" onClick={onViewAppointments}>Xem lịch của tôi</button>
          </div>
        </div>
      ) : (
        <form onSubmit={submit}>
          <div className="dialog__body booking-form">
            {error && <Notice tone="error" title={error.title}>{error.message}</Notice>}
            <div className="field">
              <label className="field__label" htmlFor="booking-branch">Chi nhánh</label>
              <select id="booking-branch" className="select" disabled={saving || !branches.length} value={branchId}
                onChange={event => { setBranchId(event.target.value); findNextDate(); }}>
                <option value="">Tất cả chi nhánh</option>
                {branches.map(branch => <option key={branch.id} value={branch.id}>{branch.name}</option>)}
              </select>
              {branchError && <p className="field__hint">Không tải được bộ lọc chi nhánh. Bạn vẫn có thể chọn khung giờ.</p>}
            </div>
            <div className="field">
              <label className="field__label" htmlFor="booking-date">Ngày khám <span className="req">*</span></label>
              <input id="booking-date" className="input" type="date" value={date ?? ''} min={today} max={clinicDateKey(Date.now() + 14 * 86400000)} required
                disabled={saving} onChange={event => changeDate(event.target.value)} />
              <p className="field__hint">Giờ Việt Nam (UTC+7)</p>
            </div>
            <div className="field">
              <p className="field__label" id="slot-label">Khung giờ <span className="req">*</span></p>
              {loadError ? (
                <Notice tone="error" title="Không tải được lịch khám">
                  {loadError} <button className="btn btn--secondary btn--sm" type="button" onClick={reloadSlots}>Thử lại</button>
                </Notice>
              ) : loading ? (
                <div className="slots" role="status" aria-label="Đang tải khung giờ">
                  {Array.from({ length: 8 }, (_, i) => <div key={i} className="slot slot--skeleton" />)}
                </div>
              ) : !date || !slots.length ? (
                <div>
                  <p className="field__hint">{date === null ? 'Bác sĩ chưa có khung giờ sắp tới.'
                    : date ? 'Bác sĩ chưa mở khung giờ cho ngày này.' : 'Chọn ngày khám để xem khung giờ.'}</p>
                  {date !== null && <button type="button" className="btn btn--secondary btn--sm" onClick={findNextDate}>
                    Tìm ngày có lịch gần nhất
                  </button>}
                </div>
              ) : (
                <div className="slots" role="group" aria-labelledby="slot-label">
                  {slots.map(slot => {
                    const capacity = slotCapacities[slot.id];
                    const locked = new Date(slot.start_time).getTime() <= Date.now() ? 'Đã qua'
                      : lockedSlots[slot.id] || (slot.is_available === false ? 'Đã kín' : '')
                        || (capacity?.is_full ? 'Đã đủ 3 chỗ' : '');
                    const active = selected?.id === slot.id;
                    return (
                      <button type="button" key={slot.id} className="slot" disabled={Boolean(locked) || saving}
                        aria-pressed={active} onClick={() => { setSelected(slot); setError(null); }}>
                        <span className="slot__time">{slotLabel(slot)}</span>
                        {!branchId && slot.branch && <span className="slot__state">{slot.branch.name}</span>}
                        <span className="slot__state">{locked ? `${locked} · Khoá` : active ? 'Đang chọn' : capacity ? `Còn ${capacity.remaining}/3 chỗ` : 'Còn trống'}</span>
                      </button>
                    );
                  })}
                </div>
              )}
              {!loadError && !loading && slots.some(slot =>
                ['Đã kín', 'Đã đủ 3 chỗ'].includes(lockedSlots[slot.id]) || slotCapacities[slot.id]?.is_full
              ) && (
                <button className="btn btn--secondary btn--sm slot-recheck" type="button" disabled={saving} onClick={() => {
                  setLockedSlots(current => Object.fromEntries(Object.entries(current).filter(([, reason]) => !['Đã kín', 'Đã đủ 3 chỗ'].includes(reason))));
                  setSelected(null);
                  setError(null);
                  reloadSlots();
                }}>Kiểm tra lại khung giờ</button>
              )}
            </div>
            <div className="field">
              <label className="field__label" htmlFor="booking-note">Ghi chú cho bác sĩ (không bắt buộc)</label>
              <textarea id="booking-note" className="textarea" rows="3" maxLength={1000} value={note}
                disabled={saving} onChange={event => setNote(event.target.value)} placeholder="Ví dụ: hay hồi hộp khi vận động." />
              <p className="field__hint">Mô tả ngắn lý do khám. Không nhập thông tin thanh toán.</p>
            </div>
          </div>
          <div className="dialog__actions booking-footer">
            <div><strong>{summary}</strong>{selected?.branch && <p>{selected.branch.name}</p>}<p>Phí khám: {price}</p></div>
            {user ? (
              <button ref={action} className="btn btn--primary" type="submit" disabled={saving || loading || !selected || Boolean(loadError)}>
                {saving ? 'Đang giữ chỗ…' : (rescheduleId ? 'Xác nhận đổi lịch' : 'Xác nhận đặt lịch')}
              </button>
            ) : (
              <button ref={action} className="btn btn--primary" type="button" onClick={openAuth}>Đăng nhập để đặt</button>
            )}
          </div>
        </form>
      )}
    </Dialog>
  );
}

function displayDate(date) {
  return date.split('-').reverse().join('/');
}

function slotLabel(slot) {
  return `${timeLabel(slot.start_time)}–${timeLabel(slot.end_time)}`;
}
