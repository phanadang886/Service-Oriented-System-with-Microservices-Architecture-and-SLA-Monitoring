import React, { useState } from 'react';
import { getPersonalProfile, savePersonalProfile, updateProfile } from '../api';
import { useResource } from './useResource';
import { clinicDateKey, maskDateText, Notice, SkeletonRows } from './shared';

const ROLES = { PATIENT: 'Bệnh nhân', DOCTOR: 'Bác sĩ', ADMIN: 'Quản trị', RECEPTIONIST: 'Lễ tân' };
const GENDERS = [['MALE', 'Nam'], ['FEMALE', 'Nữ'], ['OTHER', 'Khác'], ['PREFER_NOT_TO_SAY', 'Không muốn cung cấp']];
const FIELDS = [
  ['full_name', 'Họ và tên', { autoComplete: 'name', minLength: 2, maxLength: 255 }],
  ['date_of_birth', 'Ngày sinh', { type: 'text', inputMode: 'numeric', autoComplete: 'bday', placeholder: 'dd/mm/yyyy', maxLength: 10 }],
  ['phone', 'Số điện thoại', { type: 'tel', autoComplete: 'tel', maxLength: 24, placeholder: '0901234567' }],
  ['email', 'Email đăng nhập', { type: 'email', readOnly: true }],
  ['gender', 'Giới tính'],
  ['province', 'Tỉnh/Thành phố', { autoComplete: 'address-level1', minLength: 2, maxLength: 100 }],
  ['ward', 'Phường/Xã', { minLength: 2, maxLength: 100 }],
  ['address', 'Địa chỉ', { autoComplete: 'street-address', minLength: 3, maxLength: 255 }],
];

function dateForPicker(value) {
  const raw = String(value || '').trim();
  if (/^\d{4}-\d{2}-\d{2}$/.test(raw)) return raw;
  const match = raw.match(/^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})$/);
  if (!match) return '';
  return `${match[3]}-${match[2].padStart(2, '0')}-${match[1].padStart(2, '0')}`;
}

function displayDate(value) {
  const raw = String(value || '');
  const match = raw.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  return match ? `${match[3]}/${match[2]}/${match[1]}` : raw;
}

function normalizeDate(value) {
  const raw = String(value || '').trim();
  if (!raw) return '';
  const iso = dateForPicker(raw);
  if (!iso || iso < '1900-01-01' || iso > clinicDateKey()) return null;
  const parsed = new Date(`${iso}T00:00:00Z`);
  if (Number.isNaN(parsed.getTime()) || parsed.toISOString().slice(0, 10) !== iso) return null;
  return iso;
}

export function needsPersonalProfile(user) {
  return ['PATIENT', 'DOCTOR'].includes(user?.role) && user.profile_complete !== true;
}

function PersonalForm({ profile, required, onUpdated, onOpenAuth }) {
  const extended = ['PATIENT', 'DOCTOR'].includes(profile.role);
  const fields = extended ? FIELDS : FIELDS.filter(([name]) => ['full_name', 'email'].includes(name));
  const valuesFrom = data => Object.fromEntries(fields.map(([name]) => [name, data[name] ?? '']));
  const [values, setValues] = useState(() => valuesFrom(profile));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState(false);

  async function save(event) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError('');
    setSaved(false);
    try {
      const body = Object.fromEntries(fields.filter(([name]) => name !== 'email').map(([name]) => {
        const value = values[name].trim();
        return [name, name === 'date_of_birth' ? normalizeDate(value) : value];
      }));
      if (extended && !body.date_of_birth) {
        setError('Ngày sinh không hợp lệ. Vui lòng nhập theo dạng dd/mm/yyyy.');
        return;
      }
      let updated;
      if (extended) {
        const response = await savePersonalProfile(body);
        updated = response.profile;
        onUpdated(response.session.user);
      } else {
        updated = await updateProfile(body.full_name);
        onUpdated(updated);
      }
      setValues(valuesFrom(updated));
      setSaved(true);
    } catch (err) {
      setError(err.detail || 'Không lưu được thông tin cá nhân. Vui lòng thử lại.');
      if (err.status === 401) onOpenAuth();
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="feature-panel feature-form" onSubmit={save} aria-labelledby="profile-info">
      <h2 id="profile-info">Thông tin tài khoản</h2>
      <p className="field__hint">Vai trò: {ROLES[profile.role] || profile.role}. Email đăng nhập được điền sẵn.</p>
      <div className="profile-fields">
        {fields.map(([name, label, attributes]) => (
          <div className={`field${name === 'address' ? ' profile-field--wide' : ''}`} key={name}>
            <label className="field__label" htmlFor={`profile-${name}`}>
              {label} {!attributes?.readOnly && <span className="req" aria-hidden="true">*</span>}
            </label>
            {name === 'gender' ? (
              <select id={`profile-${name}`} className="select" required disabled={busy} value={values[name]}
                onChange={event => { setValues({ ...values, [name]: event.target.value }); setSaved(false); }}>
                <option value="">Chọn giới tính</option>
                {GENDERS.map(([key, text]) => <option key={key} value={key}>{text}</option>)}
              </select>
            ) : name === 'date_of_birth' ? (
              <div className="date-input-wrap profile-date-input">
                <input {...attributes} id={`profile-${name}`} className="input" required value={displayDate(values[name])}
                  disabled={busy} onChange={event => { setValues({ ...values, [name]: maskDateText(event.target.value) }); setSaved(false); }} />
                <span className="date-picker-icon" aria-hidden="true">▣</span>
                <input type="date" className="date-picker-native" aria-label="Chọn ngày sinh" min="1900-01-01" max={clinicDateKey()}
                  value={dateForPicker(values[name])} disabled={busy}
                  onChange={event => { setValues({ ...values, [name]: event.target.value }); setSaved(false); }} />
              </div>
            ) : (
              <input {...attributes} id={`profile-${name}`} className="input" required={!attributes?.readOnly}
                max={name === 'date_of_birth' ? clinicDateKey() : undefined} disabled={busy} value={values[name]}
                onChange={event => { setValues({ ...values, [name]: event.target.value }); setSaved(false); }} />
            )}
          </div>
        ))}
      </div>
      {error && <Notice tone="error">{error}</Notice>}
      {saved && <Notice tone="ok">Đã lưu thông tin cá nhân.</Notice>}
      <div className="feature-actions"><button className="btn btn--primary" type="submit" disabled={busy}>
        {busy ? 'Đang lưu…' : required ? 'Lưu hồ sơ và tiếp tục' : 'Lưu thay đổi'}
      </button></div>
    </form>
  );
}

export default function PersonalProfile({ user, required = false, onUpdated, onOpenAuth }) {
  const state = useResource(getPersonalProfile, Boolean(user));
  return (
    <div className="shell page-block">
      <header className="page-head"><div><p className="eyebrow">Tài khoản MedBooking</p>
        <h1>Thông tin cá nhân</h1><p className="page-head__sub">
          {required ? 'Điền đủ thông tin để mở khóa đặt lịch và các chức năng tài khoản.' : 'Xem và cập nhật thông tin cá nhân.'}
        </p></div></header>
      {required && <Notice title="Cần hoàn tất hồ sơ">Dùng dữ liệu hư cấu nếu bạn đang thử bản demo.</Notice>}
      {!user && <div className="empty"><p>Đăng nhập để xem thông tin tài khoản của bạn.</p>
        <button className="btn btn--primary" onClick={onOpenAuth}>Đăng nhập</button></div>}
      {state.loading && <SkeletonRows rows={2} label="Đang tải thông tin cá nhân" />}
      {state.error && <Notice tone="error" title="Không tải được thông tin cá nhân">
        <button className="btn btn--secondary btn--sm" onClick={state.error.status === 401 ? onOpenAuth : state.reload}>
          {state.error.status === 401 ? 'Đăng nhập lại' : 'Thử lại'}
        </button>
      </Notice>}
      {state.data && <PersonalForm profile={state.data} required={required} onUpdated={onUpdated} onOpenAuth={onOpenAuth} />}
    </div>
  );
}
