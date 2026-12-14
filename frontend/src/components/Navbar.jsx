import React from 'react';

export default function Navbar({ user, onOpenAuth, onProfile, activeTab, setActiveTab }) {
  return (
    <header className="masthead">
      <div className="shell masthead__inner">
        <button className="brand" onClick={() => setActiveTab('home')}><span className="brand__mark">+</span><span>Med<span>Booking</span></span></button>

        <nav className="tabs" aria-label="Khu vực chính">
          <button
            className="tab"
            aria-current={activeTab === 'home' ? 'page' : undefined}
            onClick={() => setActiveTab('home')}
          >Trang chủ</button>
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
            <button type="button" className="account__avatar" onClick={onProfile} aria-label="Mở hồ sơ bệnh nhân">
              {(user.full_name || user.email || 'U').slice(0, 1).toUpperCase()}
            </button>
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
