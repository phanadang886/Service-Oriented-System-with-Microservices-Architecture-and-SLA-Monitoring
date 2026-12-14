import React from 'react';

const ROLE_LABEL = { PATIENT: 'Bệnh nhân', DOCTOR: 'Bác sĩ', ADMIN: 'Quản trị', RECEPTIONIST: 'Lễ tân' };
const PAGES = [['doctors', 'Tìm bác sĩ'], ['prices', 'Bảng giá'], ['questions', 'Hỏi bác sĩ'],
  ['my-appointments', 'Lịch của tôi'], ['account', 'Cá nhân']];

export default function Navbar({ user, onOpenAuth, onLogout, activeTab, setActiveTab, profileRequired }) {
  const pages = profileRequired ? [['account', 'Cá nhân']]
    : user?.role === 'RECEPTIONIST' ? [['reception', 'Tiếp đón'], ['account', 'Cá nhân']] : PAGES;
  return (
    <header className="masthead">
      <div className="shell masthead__inner">
        <button className="brand" onClick={() => setActiveTab(user?.role === 'RECEPTIONIST' ? 'reception' : 'doctors')}>MedBooking</button>

        <nav className="tabs" aria-label="Khu vực chính">
          {pages.map(([id, label]) => (
            <button key={id} className="tab" aria-current={activeTab === id ? 'page' : undefined}
              onClick={() => setActiveTab(id)}>{label}</button>
          ))}
        </nav>

        <div className="account">
          {user ? (
            <>
              <div className="account__who">
                <span className="account__name">{user.full_name || user.email}</span>
                <span className="account__role">{ROLE_LABEL[user.role] || user.role}</span>
              </div>
              <button className="btn btn--secondary" onClick={onLogout}>
                Đăng xuất
              </button>
            </>
          ) : (
            <button className="btn btn--primary" onClick={onOpenAuth}>
              Đăng nhập
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
