import React, { useState } from 'react';
import { getCurrentUser, updateProfile } from '../api';
import { useResource } from './useResource';
import { clinicDateKey, Notice, SkeletonRows } from './shared';

const ROLES = { PATIENT: 'Bệnh nhân', DOCTOR: 'Bác sĩ', ADMIN: 'Quản trị' };

function PersonalForm({ profile, onUpdated, onOpenAuth }) {
  const [name, setName] = useState(profile.full_name);
  const [savedName, setSavedName] = useState(profile.full_name);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [saved, setSaved] = useState(false);

  async function save(event) {
    event.preventDefault();
    if (busy || name.trim().length < 2 || name.trim() === savedName) return;
    setBusy(true);
    setError('');
    setSaved(false);
    try {
      const updated = await updateProfile(name.trim());
      setName(updated.full_name);
      setSavedName(updated.full_name);
      onUpdated(updated);
      setSaved(true);
    } catch (err) {
      setError(err.status === 401 ? 'Phiên đăng nhập đã hết hạn.' : 'Không lưu được họ và tên. Vui lòng thử lại.');
      if (err.status === 401) onOpenAuth();
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="feature-panel feature-form" onSubmit={save} aria-labelledby="profile-info">
      <h2 id="profile-info">Thông tin tài khoản</h2>
      <dl className="feature-details">
        <div><dt>Email</dt><dd>{profile.email}</dd></div>
        <div><dt>Vai trò</dt><dd>{ROLES[profile.role] || profile.role}</dd></div>
        {profile.created_at && <div><dt>Ngày tạo</dt><dd>{clinicDateKey(profile.created_at)}</dd></div>}
      </dl>
      <div className="field">
        <label className="field__label" htmlFor="profile-name">Họ và tên</label>
        <input id="profile-name" className="input" autoComplete="name" required minLength={2} maxLength={255}
          disabled={busy} value={name} onChange={event => { setName(event.target.value); setSaved(false); }} />
      </div>
      {error && <Notice tone="error">{error}</Notice>}
      {saved && <Notice tone="ok">Đã lưu thông tin cá nhân.</Notice>}
      <div className="feature-actions"><button className="btn btn--primary" type="submit"
        disabled={busy || name.trim().length < 2 || name.trim() === savedName}>{busy ? 'Đang lưu…' : 'Lưu thay đổi'}</button></div>
    </form>
  );
}

export default function PersonalProfile({ user, onUpdated, onOpenAuth }) {
  const state = useResource(getCurrentUser, Boolean(user));
  return (
    <div className="shell page-block">
      <header className="page-head"><div><p className="eyebrow">Tài khoản MedBooking</p>
        <h1>Thông tin cá nhân</h1><p className="page-head__sub">Xem thông tin đăng nhập và cập nhật tên hiển thị.</p></div></header>
      {!user && <div className="empty"><p>Đăng nhập để xem thông tin tài khoản của bạn.</p>
        <button className="btn btn--primary" onClick={onOpenAuth}>Đăng nhập</button></div>}
      {state.loading && <SkeletonRows rows={2} label="Đang tải thông tin cá nhân" />}
      {state.error && <Notice tone="error" title="Không tải được thông tin cá nhân">
        <button className="btn btn--secondary btn--sm" onClick={state.error.status === 401 ? onOpenAuth : state.reload}>
          {state.error.status === 401 ? 'Đăng nhập lại' : 'Thử lại'}
        </button>
      </Notice>}
      {state.data && <PersonalForm profile={state.data} onUpdated={onUpdated} onOpenAuth={onOpenAuth} />}
    </div>
  );
}
