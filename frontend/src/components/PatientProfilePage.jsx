import React, { useEffect, useMemo, useState } from 'react';

const PROFILE_SECTIONS = [
  {
    key: 'administrative',
    title: '1. Thông tin hành chính',
    fields: [
      ['fullName', 'Họ và tên'],
      ['dateOfBirth', 'Ngày sinh'],
      ['gender', 'Giới tính'],
      ['citizenId', 'CCCD / hộ chiếu'],
    ],
  },
  {
    key: 'contact',
    title: '2. Thông tin liên hệ',
    fields: [
      ['phone', 'Số điện thoại'],
      ['email', 'Email'],
      ['address', 'Địa chỉ'],
    ],
  },
  {
    key: 'insurance',
    title: '3. Thông tin bảo hiểm y tế',
    fields: [
      ['number', 'Mã thẻ BHYT'],
      ['provider', 'Nơi đăng ký BHYT'],
      ['expiry', 'Ngày hết hạn'],
      ['facility', 'Cơ sở khám chữa bệnh ban đầu'],
    ],
  },
  {
    key: 'medical',
    title: '4. Thông tin y tế cơ bản',
    fields: [
      ['bloodType', 'Nhóm máu'],
      ['allergies', 'Dị ứng'],
      ['conditions', 'Bệnh nền'],
      ['emergencyContact', 'Liên hệ khẩn cấp'],
    ],
  },
];

export const emptyProfile = {
  relation: '',
  administrative: { fullName: '', dateOfBirth: '', gender: '', citizenId: '' },
  contact: { phone: '', email: '', address: '' },
  insurance: { number: '', provider: '', expiry: '', facility: '' },
  medical: { bloodType: '', allergies: '', conditions: '', emergencyContact: '' },
};

export function createPrimaryProfile(user) {
  return {
    id: 'self',
    relation: 'Bản thân',
    administrative: { ...emptyProfile.administrative, fullName: user?.full_name || '' },
    contact: { ...emptyProfile.contact, email: user?.email || '' },
    insurance: { ...emptyProfile.insurance },
    medical: { ...emptyProfile.medical },
  };
}

function valueFor(profile, section, field) {
  return profile?.[section]?.[field] || '';
}

function ProfileEditor({ value, onChange }) {
  function update(section, field, nextValue) {
    onChange({ ...value, [section]: { ...value[section], [field]: nextValue } });
  }

  return (
    <div className="profile-editor">
      <label className="profile-editor__relation">
        <span>Quan hệ với tài khoản</span>
        <select className="select" value={value.relation || ''} onChange={event => onChange({ ...value, relation: event.target.value })}>
          <option value="">Chọn quan hệ</option>
          <option value="Bản thân">Bản thân</option>
          <option value="Bố">Bố</option>
          <option value="Mẹ">Mẹ</option>
          <option value="Con">Con</option>
          <option value="Vợ / chồng">Vợ / chồng</option>
          <option value="Người thân khác">Người thân khác</option>
        </select>
      </label>
      {PROFILE_SECTIONS.map(section => (
        <fieldset className="profile-editor__section" key={section.key}>
          <legend>{section.title}</legend>
          <div className="profile-editor__grid">
            {section.fields.map(([field, label]) => (
              <label className="profile-editor__field" key={field}>
                <span>{label}</span>
                <input className="input" value={valueFor(value, section.key, field)} placeholder="Chưa cập nhật" onChange={event => update(section.key, field, event.target.value)} />
              </label>
            ))}
          </div>
        </fieldset>
      ))}
    </div>
  );
}

export default function PatientProfilePage({ user, profiles, onProfilesChange, onNavigate, onLogout }) {
  const firstProfile = profiles[0];
  const [selectedId, setSelectedId] = useState(firstProfile?.id || '');
  const [editing, setEditing] = useState(false);
  const [adding, setAdding] = useState(false);
  const selectedProfile = useMemo(() => profiles.find(profile => profile.id === selectedId) || firstProfile, [profiles, selectedId, firstProfile]);
  const [draft, setDraft] = useState(selectedProfile || emptyProfile);

  useEffect(() => {
    if (!profiles.some(profile => profile.id === selectedId)) setSelectedId(profiles[0]?.id || '');
  }, [profiles, selectedId]);

  useEffect(() => {
    setDraft(selectedProfile || emptyProfile);
    setEditing(false);
    setAdding(false);
  }, [selectedProfile]);

  function startAdding() {
    setAdding(true);
    setEditing(false);
    setDraft({ ...emptyProfile, contact: { ...emptyProfile.contact, email: '' } });
  }

  function saveNew(event) {
    event.preventDefault();
    const fullName = draft.administrative.fullName.trim();
    if (!fullName) return;
    const next = { ...draft, id: `profile-${Date.now()}`, relation: draft.relation || 'Người thân' };
    onProfilesChange([...profiles, next]);
    setSelectedId(next.id);
    setAdding(false);
  }

  function saveEdit(event) {
    event.preventDefault();
    onProfilesChange(profiles.map(profile => profile.id === selectedProfile.id ? { ...draft, id: profile.id } : profile));
    setEditing(false);
  }

  function removeProfile() {
    if (!selectedProfile || selectedProfile.relation === 'Bản thân') return;
    const next = profiles.filter(profile => profile.id !== selectedProfile.id);
    onProfilesChange(next);
    setSelectedId(next[0]?.id || '');
  }

  return (
    <div className="content-page shell profile-page">
      <button className="back-link" onClick={() => onNavigate('home')}>← Về trang chủ</button>
      <p className="home-kicker">USER ACCOUNT</p>
      <h1 className="content-page__title">Hồ sơ bệnh nhân</h1>
      <p className="content-page__intro">Một tài khoản có thể quản lý nhiều hồ sơ để đặt lịch khám cho bản thân, bố mẹ hoặc con.</p>

      <section className="user-account-card">
        <div className="profile-avatar">{(user?.full_name || 'U').slice(0, 1).toUpperCase()}</div>
        <div>
          <span className="user-account-card__label">User account</span>
          <h2>{user?.full_name || 'Khách truy cập'}</h2>
          <p>{user?.email || 'Đăng nhập để đồng bộ hồ sơ trên các thiết bị'}</p>
        </div>
        <div className="user-account-card__actions"><button className="btn btn--secondary" onClick={() => onNavigate('my-appointments')}>Lịch hẹn</button></div>
      </section>

      <div className="profile-layout">
        <aside className="profile-roster">
          <div className="profile-roster__head"><h2>Hồ sơ của tôi</h2><span>{profiles.length}</span></div>
          <p className="profile-roster__hint">Chọn người đi khám</p>
          <div className="profile-roster__list">
            {profiles.map(profile => (
              <button type="button" className={`profile-roster__item ${selectedProfile?.id === profile.id ? 'profile-roster__item--active' : ''}`} key={profile.id} onClick={() => setSelectedId(profile.id)}>
                <span className="profile-roster__avatar">{(profile.administrative?.fullName || '?').slice(0, 1).toUpperCase()}</span>
                <span><strong>{profile.administrative?.fullName || 'Chưa đặt tên'}</strong><small>{profile.relation || 'Người thân'}</small></span>
              </button>
            ))}
          </div>
          <button type="button" className="profile-add" onClick={startAdding}>＋ Thêm hồ sơ bệnh nhân</button>
        </aside>

        <section className="patient-profile-card">
          {adding ? (
            <form onSubmit={saveNew}>
              <div className="patient-profile-card__head"><div><p className="home-kicker">HỒ SƠ MỚI</p><h2>Thêm hồ sơ bệnh nhân</h2></div><button type="button" className="btn btn--quiet" onClick={() => setAdding(false)}>Hủy</button></div>
              <p className="profile-form-note">Thông tin có thể bổ sung hoặc cập nhật sau khi tạo hồ sơ.</p>
              <ProfileEditor value={draft} onChange={setDraft} />
              <div className="profile-actions"><button type="submit" className="btn btn--primary">Lưu hồ sơ</button></div>
            </form>
          ) : selectedProfile ? (
            <>
              <div className="patient-profile-card__head"><div><p className="home-kicker">HỒ SƠ ĐANG CHỌN</p><h2>{selectedProfile.administrative?.fullName || 'Chưa đặt tên'}</h2><span className="profile-relation">{selectedProfile.relation || 'Người thân'}</span></div><div className="profile-actions"><button className="btn btn--secondary" onClick={() => setEditing(true)}>Chỉnh sửa</button>{selectedProfile.relation !== 'Bản thân' && <button className="btn btn--quiet profile-remove" onClick={removeProfile}>Xóa hồ sơ</button>}</div></div>
              {editing ? <form onSubmit={saveEdit}><ProfileEditor value={draft} onChange={setDraft} /><div className="profile-actions"><button type="submit" className="btn btn--primary">Lưu thay đổi</button><button type="button" className="btn btn--quiet" onClick={() => { setDraft(selectedProfile); setEditing(false); }}>Hủy</button></div></form> : <div className="profile-sections">{PROFILE_SECTIONS.map(section => <section className="profile-info-section" key={section.key}><h3>{section.title}</h3><dl>{section.fields.map(([field, label]) => <div key={field}><dt>{label}</dt><dd>{valueFor(selectedProfile, section.key, field) || 'Chưa cập nhật'}</dd></div>)}</dl></section>)}</div>}
            </>
          ) : <div className="empty"><h2>Chưa có hồ sơ</h2><p>Thêm hồ sơ để bắt đầu đặt lịch cho người thân.</p><button className="btn btn--primary" onClick={startAdding}>Thêm hồ sơ</button></div>}
        </section>
      </div>
      <button type="button" className="profile-logout" onClick={onLogout}>Đăng xuất</button>
    </div>
  );
}
