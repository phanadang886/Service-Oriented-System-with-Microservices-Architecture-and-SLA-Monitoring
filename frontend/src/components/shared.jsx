import React from 'react';

const MONTHS = ['Th1', 'Th2', 'Th3', 'Th4', 'Th5', 'Th6', 'Th7', 'Th8', 'Th9', 'Th10', 'Th11', 'Th12'];
const CLINIC_TIME_ZONE = 'Asia/Ho_Chi_Minh';
const clinicDate = new Intl.DateTimeFormat('sv-SE', { timeZone: CLINIC_TIME_ZONE });

export function appointmentCode(id) {
  return String(id).slice(0, 8).toUpperCase();
}

export function formatPrice(value) {
  if (typeof value !== 'number') return '—';
  return value.toLocaleString('vi-VN') + ' ₫';
}

export function splitDate(iso) {
  if (!iso) return { day: '—', month: '', time: '', weekday: '' };
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return { day: '—', month: '', time: '', weekday: '' };
  const [, month, day] = clinicDate.format(date).split('-');
  return {
    day,
    month: MONTHS[Number(month) - 1],
    time: timeLabel(iso),
    weekday: date.toLocaleDateString('vi-VN', { weekday: 'short', timeZone: CLINIC_TIME_ZONE }),
  };
}

export function timeLabel(iso) {
  if (!iso) return '';
  return new Date(iso).toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit', timeZone: CLINIC_TIME_ZONE });
}

export function maskDateText(value) {
  const raw = String(value || '').trim();
  const iso = raw.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  // Dán ngày ISO (từ ô chọn ngày) thì đổi sang thứ tự ngày/tháng/năm.
  const source = iso ? `${iso[3]}${iso[2]}${iso[1]}` : raw;
  const digits = source.replace(/\D/g, '').slice(0, 8);
  if (digits.length <= 2) return digits;
  if (digits.length <= 4) return `${digits.slice(0, 2)}/${digits.slice(2)}`;
  return `${digits.slice(0, 2)}/${digits.slice(2, 4)}/${digits.slice(4)}`;
}

export function clinicDateKey(timestamp = Date.now()) {
  return clinicDate.format(new Date(timestamp));
}

export function catalogDatesFor(clinicDay) {
  // Midnight in Vietnam is 17:00 UTC on the previous calendar day.
  const start = new Date(`${clinicDay}T00:00:00+07:00`);
  return [start.toISOString().slice(0, 10), clinicDay];
}

export function Notice({ tone = 'info', title, children, role }) {
  const cls = tone === 'error' ? 'notice notice--error' : tone === 'ok' ? 'notice notice--ok' : 'notice notice--info';
  return (
    <div className={cls} role={role || (tone === 'error' ? 'alert' : 'status')}>
      {title && <strong>{title}</strong>}
      <span>{children}</span>
    </div>
  );
}

export function SkeletonRows({ rows = 5, label = 'Đang tải dữ liệu' }) {
  return (
    <div role="status" aria-label={label}>
      {Array.from({ length: rows }).map((_, i) => (
        <div className="skeleton-row" key={i} />
      ))}
      <span className="sr-only">{label}</span>
    </div>
  );
}
