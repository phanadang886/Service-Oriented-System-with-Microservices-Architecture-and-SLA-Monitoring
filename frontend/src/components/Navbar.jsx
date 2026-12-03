import React from 'react';

const ROLE_LABEL = { PATIENT: 'Bệnh nhân', DOCTOR: 'Bác sĩ', ADMIN: 'Quản trị' };

export default function Navbar({ user, onOpenAuth, onLogout, activeTab, setActiveTab }) {
  return (
    <header className="masthead">
      <div className="shell masthead__inner">
        <button className="brand" onClick={() => setActiveTab('doctors')}>MedBooking</button>

        <nav className="tabs" aria-label="Khu vực chính">
          <button
            className="tab"
            aria-current={activeTab === 'doctors' ? 'page' : undefined}
            onClick={() => setActiveTab('doctors')}
          >
            Tìm bác sĩ
          </button>
          <button
            className="tab"
            aria-current={activeTab === 'my-appointments' ? 'page' : undefined}
            onClick={() => setActiveTab('my-appointments')}
          >
            Lịch của tôi
          </button>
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
