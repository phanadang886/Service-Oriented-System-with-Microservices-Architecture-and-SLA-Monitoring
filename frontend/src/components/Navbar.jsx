import React from 'react';

const PATIENT_PAGES = [['home', 'Trang chủ'], ['doctors', 'Tìm bác sĩ'], ['prices', 'Bảng giá'], ['questions', 'Hỏi tư vấn'], ['my-appointments', 'Lịch của tôi']];

export default function Navbar({ user, onOpenAuth, onProfile, onLogout, activeTab, setActiveTab, profileRequired, onAdminTab }) {
  const isAdmin = user?.role === 'ADMIN';
  const isStaff = isAdmin || user?.role === 'RECEPTIONIST';
  const pages = profileRequired ? [] : !isStaff ? PATIENT_PAGES : (isAdmin
    ? [['overview', 'Tổng quan'], ['manage', 'Quản lý tài khoản'], ['doctors', 'Quản lý bác sĩ'], ['catalog', 'Khoa và chi nhánh'], ['pending', 'Phân công lịch khám'], ['questions-staff', 'Hỏi đáp – Tư vấn'], ['prices', 'Bảng giá'], ['reception', 'Tiếp nhận']]
    : [['overview', 'Tổng quan'], ['appointments', 'Quản lý lịch hẹn'], ['patients', 'Tra cứu bệnh nhân'], ['register', 'Đăng ký khám'], ['checkin', 'Tiếp nhận bệnh nhân'], ['queue', 'Quản lý hàng đợi']]);

  function staffNavigate(id) {
    onAdminTab(id === 'register' ? 'patients' : ['appointments', 'checkin', 'queue'].includes(id) ? 'reception' : id === 'doctors' ? 'manage' : id === 'questions-staff' ? 'pending' : id);
  }

  return (
    <header className="masthead">
      <div className="shell masthead__inner">
        <button className="brand" onClick={() => isStaff ? onAdminTab('overview') : setActiveTab('home')}><span className="brand__mark">+</span><span>Med<span>Booking</span></span></button>
        <nav className="tabs" aria-label="Khu vực chính">
          {pages.map(([id, label]) => <button key={id} className="tab" aria-current={(activeTab === id || (['appointments', 'checkin', 'queue'].includes(id) && activeTab === 'reception') || (id === 'doctors' && activeTab === 'manage') || (id === 'questions-staff' && activeTab === 'pending')) ? 'page' : undefined} onClick={() => isStaff ? staffNavigate(id) : setActiveTab(id)}>{label}</button>)}
        </nav>
        <div className="account">
          {user ? <>
            <button type="button" className="account__avatar" onClick={isStaff ? () => onAdminTab('overview') : onProfile} aria-label={isStaff ? 'Mở khu vực nhân viên' : 'Mở hồ sơ bệnh nhân'}>{(user.full_name || user.email || 'U').slice(0, 1).toUpperCase()}</button>
            {isStaff && <button type="button" className="btn btn--secondary account__logout" onClick={onLogout}>Đăng xuất</button>}
          </> : <button className="btn btn--primary" onClick={onOpenAuth}>Đăng nhập</button>}
        </div>
      </div>
    </header>
  );
}
