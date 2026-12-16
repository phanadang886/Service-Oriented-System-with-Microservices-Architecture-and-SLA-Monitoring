import React from 'react';

const PAGES = [['home', 'Trang chủ'], ['doctors', 'Tìm bác sĩ'], ['prices', 'Bảng giá'], ['questions', 'Hỏi tư vấn'], ['my-appointments', 'Lịch của tôi']];

export default function Navbar({ user, onOpenAuth, onProfile, onLogout, activeTab, setActiveTab, profileRequired, onAdminTab }) {
  const isAdmin = user?.role === 'ADMIN';
  const pages = profileRequired ? [] : isAdmin
    ? [['pending', 'Chưa xử lý'], ['resolved', 'Đã xử lý'], ['patients', 'Tra cứu bệnh nhân']]
    : user?.role === 'RECEPTIONIST' ? [['reception', 'Tiếp đón'], ['home', 'Trang chủ']] : PAGES;
  return (
    <header className="masthead">
      <div className="shell masthead__inner">
        <button className="brand" onClick={() => isAdmin ? onAdminTab('pending') : setActiveTab(user?.role === 'RECEPTIONIST' ? 'reception' : 'home')}><span className="brand__mark">+</span><span>Med<span>Booking</span></span></button>

        <nav className="tabs" aria-label="Khu vực chính">
          {pages.map(([id, label]) => <button key={id} className="tab" aria-current={activeTab === id ? 'page' : undefined} onClick={() => isAdmin ? onAdminTab(id) : setActiveTab(id)}>{label}</button>)}
        </nav>

        <div className="account">
          {user ? (
            <>
              <button type="button" className="account__avatar" onClick={isAdmin ? () => onAdminTab('pending') : onProfile} aria-label={isAdmin ? 'Mở khu vực quản trị' : 'Mở hồ sơ bệnh nhân'}>
                {(user.full_name || user.email || 'U').slice(0, 1).toUpperCase()}
              </button>
              {isAdmin && <button type="button" className="btn btn--secondary account__logout" onClick={onLogout}>Đăng xuất</button>}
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
