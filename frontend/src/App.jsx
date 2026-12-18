import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import Navbar from './components/Navbar';
import DoctorList from './components/DoctorList';
import BookingModal from './components/BookingModal';
import LoginModal from './components/LoginModal';
import MyAppointments from './components/MyAppointments';
import DoctorProfile from './components/DoctorProfile';
import DoctorQuestions from './components/DoctorQuestions';
import PersonalProfile, { needsPersonalProfile } from './components/PersonalProfile';
import ReviewPage from './components/ReviewPage';
import Reception from './components/Reception';
import AdminDashboard from './components/AdminDashboard';
import StaffOverview from './components/StaffOverview';
import CatalogManagement from './components/CatalogManagement';
import PatientProfilePage, { createPrimaryProfile } from './components/PatientProfilePage';
import NotificationsPage from './components/NotificationsPage';
import { bookPeriodicAppointment, createPatientRequest, fetchBranches, fetchDepartments, fetchDoctorProfile, fetchDoctors, fetchMyAppointments, fetchMyPatientRequests, fetchPeriodicSlots, getCurrentUser, getSessionVersion, getStoredUser, handleSessionStorage, logoutUser, setStoredUser } from './api';
import { Notice, appointmentCode, clinicDateKey } from './components/shared';
import './styles.css';

const quickActions = [
  ['calendar', 'Đặt lịch khám', 'Chọn bác sĩ và khung giờ phù hợp'],
  ['chat', 'Hỏi tư vấn', 'Gửi câu hỏi và nhận tư vấn'],
  ['doctor', 'Bác sĩ', 'Tìm bác sĩ theo chuyên khoa'],
  ['notification', 'Thông báo', 'Nhận cập nhật từ bệnh viện'],
  ['rating', 'Đánh giá', 'Chia sẻ trải nghiệm khám bệnh'],
  ['price', 'Bảng giá dịch vụ', 'Tham khảo chi phí khám'],
  ['process', 'Quy trình KCB', 'Hướng dẫn trước khi đến viện'],
  ['profile', 'Cá nhân', 'Quản lý hồ sơ và lịch hẹn'],
];

function QuickActionIcon({ icon }) {
  const common = { className: 'quick-card__svg', viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: '1.8', strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': true, focusable: 'false' };
  if (icon === 'calendar') return <svg {...common}><rect x="3" y="4.5" width="18" height="16" rx="3" /><path d="M7.5 2.5v4M16.5 2.5v4M3 9.5h18M8 14h3M8 17h3" /></svg>;
  if (icon === 'chat') return <svg {...common}><path d="M19.5 11.2a7.5 7.5 0 0 1-8 7.3 8.2 8.2 0 0 1-3.4-.7L4 19l1.2-3.4A7 7 0 0 1 4 11.2a7.7 7.7 0 0 1 15.5 0Z" /><path d="M8 11.5h.01M12 11.5h.01M16 11.5h.01" strokeWidth="2.4" /></svg>;
  if (icon === 'doctor') return <svg {...common}><circle cx="12" cy="7" r="3" /><path d="M5.5 20c.5-4.2 2.6-6.2 6.5-6.2s6 2 6.5 6.2M8.5 16.2h7M15.5 16.2v2.2" /><path d="M16.8 18.4h2.1a1.6 1.6 0 0 0 1.6-1.6v-1.2" /></svg>;
  if (icon === 'notification') return <svg {...common}><path d="M18.5 10.3a6.5 6.5 0 0 0-13 0c0 5-2 5.8-2 5.8h17s-2-.8-2-5.8Z" /><path d="M10 19.2a2.3 2.3 0 0 0 4 0M12 2.2v1.1" /></svg>;
  if (icon === 'rating') return <svg {...common}><path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2-5.6-2.9-5.6 2.9 1.1-6.2L3 9.6l6.2-.9L12 3Z" /></svg>;
  if (icon === 'price') return <svg {...common}><path d="M7 3.5h8.5L19 7v13.5H7a2 2 0 0 1-2-2v-13a2 2 0 0 1 2-2Z" /><path d="M15 3.5V7h4M9 11h6M9 14h6M9 17h3" /></svg>;
  if (icon === 'process') return <svg {...common}><rect x="5" y="3.5" width="14" height="18" rx="2" /><path d="M9 3.5V2h6v1.5M8.5 9.5l1.5 1.5 3-3M8.5 15l1.5 1.5 3-3M15.5 10h1M15.5 15.5h1" /></svg>;
  return <svg {...common}><circle cx="12" cy="8" r="3.2" /><path d="M5 20c.7-3.7 3-5.8 7-5.8s6.3 2.1 7 5.8" /><circle cx="12" cy="12" r="9" strokeOpacity=".45" /></svg>;
}

function profileStorageKey(user) {
  return `medbooking_patient_profiles_${user?.id || user?.email || 'guest'}`;
}

function loadPatientProfiles(user) {
  if (!user) return [];
  try {
    const stored = localStorage.getItem(profileStorageKey(user));
    const parsed = stored ? JSON.parse(stored) : [];
    return Array.isArray(parsed) && parsed.length ? parsed : [createPrimaryProfile(user)];
  } catch {
    return [createPrimaryProfile(user)];
  }
}

const contentPages = {
  ask: { kicker: 'TƯ VẤN SỨC KHỎE', title: 'Hỏi tư vấn', intro: 'Gửi câu hỏi để được định hướng chăm sóc sức khỏe trước khi đến khám.', cards: [['Tư vấn chuyên khoa', 'Chọn chuyên khoa phù hợp với vấn đề bạn đang quan tâm.', 'Đặt câu hỏi'], ['Câu hỏi thường gặp', 'Tìm câu trả lời nhanh về lịch khám, chuẩn bị hồ sơ và chi phí.', 'Xem câu hỏi']] },
  reviews: { kicker: 'TRẢI NGHIỆM NGƯỜI BỆNH', title: 'Đánh giá', intro: 'Chia sẻ trải nghiệm của bạn để dịch vụ khám ngày càng tốt hơn.', cards: [['Đánh giá lịch hẹn', 'Bạn chỉ có thể đánh giá những lịch đã hoàn tất.', 'Xem lịch đã khám'], ['Tiêu chí đánh giá', 'Thái độ phục vụ, thời gian chờ và chất lượng tư vấn.', 'Xem chi tiết']] },
  prices: { kicker: 'CHI PHÍ THAM KHẢO', title: 'Bảng giá dịch vụ', intro: 'Tham khảo phí khám theo bác sĩ và chuyên khoa trước khi đặt lịch.', cards: [['Khám chuyên khoa', 'Mức phí hiển thị trên hồ sơ bác sĩ và được chốt tại thời điểm đặt.', 'Xem bác sĩ'], ['Dịch vụ cận lâm sàng', 'Phí xét nghiệm và chẩn đoán hình ảnh được bệnh viện công bố riêng.', 'Xem hướng dẫn']] },
  process: { kicker: 'HƯỚNG DẪN ĐI KHÁM', title: 'Quy trình khám chữa bệnh', intro: 'Các bước cần thực hiện khi đến khám trực tiếp tại bệnh viện.', cards: [
    ['Đến quầy tiếp đón', 'Lấy số thứ tự khám, điền thông tin và nhận phiếu khám.', 'Bước 01'],
    ['Nộp phí khám bệnh', 'Đến quầy thu ngân để nộp phí khám theo hướng dẫn.', 'Bước 02'],
    ['Đến phòng khám', 'Nhân viên hướng dẫn bạn đến đúng phòng khám và khu vực chờ.', 'Bước 03'],
    ['Chờ đến lượt khám', 'Khi được gọi tên và số thứ tự, nộp phiếu khám cho nhân viên rồi vào khám.', 'Bước 04'],
    ['Thực hiện chỉ định', 'Hoàn thành các chỉ định cận lâm sàng theo hướng dẫn của nhân viên y tế.', 'Bước 05'],
    ['Nhận kết quả', 'Quay lại phòng khám ban đầu để bác sĩ đọc kết quả, kê đơn hoặc chỉ định nhập viện.', 'Bước 06'],
    ['Hoàn tất thủ tục', 'Nếu nhập viện, nhân viên y tế hướng dẫn thủ tục. Nếu không, đến quầy thuốc nhận thuốc.', 'Bước 07'],
  ] },
};

function ContentPage({ type, onNavigate }) {
  const page = contentPages[type];
  return <div className="content-page shell">
    <button className="back-link" onClick={() => onNavigate('home')}>← Về trang chủ</button>
    <p className="home-kicker">{page.kicker}</p><h1 className="content-page__title">{page.title}</h1><p className="content-page__intro">{page.intro}</p>
    <div className={`content-grid ${type === 'process' ? 'content-grid--process' : ''}`}>{page.cards.map(([title, desc, action], index) => <article className="content-card" key={title}><div className="content-card__badge">{type === 'process' ? String(index + 1).padStart(2, '0') : '✓'}</div><h2>{title}</h2><p>{desc}</p>{type !== 'process' && <button className="home-link" onClick={() => onNavigate(type === 'prices' && title === 'Khám chuyên khoa' ? 'doctors' : 'home')}>{action} →</button>}</article>)}</div>
  </div>;
}

const heroSlides = [
  { src: '/img/umc-hospital-banner.png', alt: 'Đội ngũ y tế chăm sóc người bệnh tại bệnh viện', caption: 'Chăm sóc tận tâm mỗi ngày' },
  { src: '/img/detail-a.jpg', alt: 'Bác sĩ thăm khám cho người bệnh', caption: 'Đồng hành cùng sức khỏe của bạn' },
  { src: '/img/detail-b.jpg', alt: 'Bác sĩ trao đổi kết quả chẩn đoán', caption: 'Tư vấn rõ ràng, chủ động điều trị' },
  { src: '/img/hero-a.jpg', alt: 'Bác sĩ sẵn sàng tư vấn', caption: 'Đặt lịch với bác sĩ phù hợp' },
];

function HeroCarousel() {
  const [activeIndex, setActiveIndex] = useState(0);
  const [paused, setPaused] = useState(false);
  const total = heroSlides.length;
  function move(direction) {
    setActiveIndex(current => (current + direction + total) % total);
  }
  useEffect(() => {
    if (paused) return undefined;
    const timer = window.setInterval(() => move(1), 5200);
    return () => window.clearInterval(timer);
  }, [paused]);
  return (
    <div
      className="home-hero__visual home-hero__carousel"
      role="region"
      aria-roledescription="carousel"
      aria-label="Hình ảnh chăm sóc sức khỏe"
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget)) setPaused(false); }}
    >
      <div className="home-hero__track" style={{ transform: `translateX(-${activeIndex * 100}%)` }}>
        {heroSlides.map((slide, index) => (
          <figure className="home-hero__slide" key={slide.src} aria-hidden={index !== activeIndex}>
            <img src={slide.src} alt={slide.alt} loading={index === 0 ? 'eager' : 'lazy'} />
            <figcaption>{slide.caption}</figcaption>
          </figure>
        ))}
      </div>
      <button className="home-hero__arrow home-hero__arrow--prev" type="button" onClick={() => move(-1)} aria-label="Ảnh trước">‹</button>
      <button className="home-hero__arrow home-hero__arrow--next" type="button" onClick={() => move(1)} aria-label="Ảnh tiếp theo">›</button>
      <div className="home-hero__dots" role="tablist" aria-label="Chọn ảnh">
        {heroSlides.map((slide, index) => <button key={slide.src} type="button" role="tab" aria-selected={index === activeIndex} aria-label={`Xem ảnh ${index + 1}`} className={index === activeIndex ? 'home-hero__dot home-hero__dot--active' : 'home-hero__dot'} onClick={() => setActiveIndex(index)} />)}
      </div>
    </div>
  );
}

function ServicePricesPage({ onNavigate }) {
  const [items, setItems] = useState([]);
  const [query, setQuery] = useState('');
  useEffect(() => { fetch('/data/service_prices.json').then(response => response.json()).then(data => setItems(data.items || [])).catch(() => {}); }, []);
  const filtered = items.filter(item => String(item.title || '').toLowerCase().includes(query.trim().toLowerCase())).slice(0, 80);
  const money = value => value ? `${Number(value).toLocaleString('vi-VN')} đ` : 'Liên hệ';
  return <div className="content-page shell"><button className="back-link" onClick={() => onNavigate('home')}>← Về trang chủ</button><p className="home-kicker">CHI PHÍ THAM KHẢO</p><h1 className="content-page__title">Bảng giá dịch vụ</h1><p className="content-page__intro">Snapshot bảng giá kỹ thuật công khai từ Bệnh viện Đại học Y Dược TP.HCM. Vui lòng xác nhận lại mức thu khi đăng ký.</p><div className="price-toolbar"><input className="input" type="search" placeholder="Tìm tên dịch vụ" value={query} onChange={event => setQuery(event.target.value)} /><span>{items.length ? `${items.length} dịch vụ` : 'Đang tải dữ liệu…'}</span></div><div className="price-table-wrap"><table className="price-table"><thead><tr><th>Tên dịch vụ kỹ thuật</th><th>Mức thu</th><th>Mức BHYT</th></tr></thead><tbody>{filtered.map(item => <tr key={item.id}><td>{item.title}</td><td>{money(item.price)}</td><td>{money(item.insurancePrice)}</td></tr>)}</tbody></table>{items.length > 80 && <p className="price-note">Đang hiển thị 80 kết quả đầu tiên. Hãy nhập tên dịch vụ để tìm chính xác hơn.</p>}</div></div>;
}

function GroupedPricesPage({ onNavigate }) {
  const [items, setItems] = useState([]);
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('Tất cả');
  const [page, setPage] = useState(1);
  const pageSize = 20;
  useEffect(() => { fetch('/data/service_prices.json').then(response => response.json()).then(data => setItems(data.items || [])).catch(() => {}); }, []);
  const categories = ['Tất cả', ...Array.from(new Set(items.map(item => item.category || 'Dịch vụ khác'))).sort()];
  const counts = items.reduce((result, item) => { const key = item.category || 'Dịch vụ khác'; result[key] = (result[key] || 0) + 1; return result; }, {});
  const filtered = items.filter(item => (category === 'Tất cả' || (item.category || 'Dịch vụ khác') === category) && String(item.title || '').toLowerCase().includes(query.trim().toLowerCase()));
  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const visible = filtered.slice((page - 1) * pageSize, page * pageSize);
  const money = value => value ? `${Number(value).toLocaleString('vi-VN')} đ` : 'Liên hệ';
  function changeCategory(value) { setCategory(value); setPage(1); }
  function search(value) { setQuery(value); setPage(1); }
  return <div className="content-page shell"><button className="back-link" onClick={() => onNavigate('home')}>← Về trang chủ</button><p className="home-kicker">CHI PHÍ THAM KHẢO</p><h1 className="content-page__title">Bảng giá dịch vụ</h1><p className="content-page__intro">Danh sách được gom nhóm theo loại dịch vụ để tra cứu nhanh hơn.</p><div className="price-toolbar"><input className="input" type="search" placeholder="Tìm tên dịch vụ" value={query} onChange={event => search(event.target.value)} /><span>{filtered.length} dịch vụ</span></div><div className="price-categories">{categories.map(item => <button key={item} className={category === item ? 'price-category price-category--active' : 'price-category'} onClick={() => changeCategory(item)}>{item}<span>{item === 'Tất cả' ? items.length : counts[item] || 0}</span></button>)}</div><div className="price-table-wrap"><table className="price-table"><thead><tr><th>Tên dịch vụ kỹ thuật</th><th>Mức thu</th><th>Mức BHYT</th></tr></thead><tbody>{visible.map(item => <tr key={item.id}><td><small className="price-category-label">{item.category || 'Dịch vụ khác'}</small>{item.title}</td><td>{money(item.price)}</td><td>{money(item.insurancePrice)}</td></tr>)}</tbody></table></div><div className="price-pagination"><button className="btn btn--secondary btn--sm" disabled={page <= 1} onClick={() => setPage(value => Math.max(1, value - 1))}>Trang trước</button><span>Trang {page} / {totalPages}</span><button className="btn btn--secondary btn--sm" disabled={page >= totalPages} onClick={() => setPage(value => Math.min(totalPages, value + 1))}>Trang sau</button></div></div>;
}

function AppointmentFlow({ user, profiles, initialDoctor, onBack, onComplete, onManageProfiles }) {
  const [step, setStep] = useState(1);
  const [patientProfileId, setPatientProfileId] = useState(profiles[0]?.id || 'self');
  const [symptoms, setSymptoms] = useState('');
  const [mode, setMode] = useState(initialDoctor ? 'requested' : '');
  const [departmentId, setDepartmentId] = useState(initialDoctor?.department?.id || '');
  const [doctorId, setDoctorId] = useState(initialDoctor?.id || '');
  const [doctorQuery, setDoctorQuery] = useState('');
  const [doctorOpen, setDoctorOpen] = useState(false);
  const [appointmentDate, setAppointmentDate] = useState('');
  const [appointmentDateInput, setAppointmentDateInput] = useState('');
  const datePickerRef = useRef(null);
  const [departments, setDepartments] = useState([]);
  const [doctors, setDoctors] = useState(initialDoctor ? [initialDoctor] : []);
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [branches, setBranches] = useState([]);
  const [periodicBranch, setPeriodicBranch] = useState('');
  const [periodicSlots, setPeriodicSlots] = useState([]);
  const [periodicStart, setPeriodicStart] = useState('');
  const [periodicLoading, setPeriodicLoading] = useState(false);

  useEffect(() => { fetchDepartments(1, 100).then(data => setDepartments(data.items || [])).catch(() => {}); }, []);
  useEffect(() => { fetchBranches(1).then(data => setBranches(data.items || [])).catch(() => {}); }, []);
  useEffect(() => {
    if (mode !== 'normal' || !appointmentDate || !departmentId) { setPeriodicSlots([]); setPeriodicStart(''); return undefined; }
    const controller = new AbortController();
    setPeriodicLoading(true);
    setPeriodicStart('');
    fetchPeriodicSlots(appointmentDate, periodicBranch, controller.signal, departmentId)
      .then(data => { if (!controller.signal.aborted) setPeriodicSlots(data.items || []); })
      .catch(() => { if (!controller.signal.aborted) { setPeriodicSlots([]); setError('Không tải được khung giờ khám định kỳ.'); } })
      .finally(() => { if (!controller.signal.aborted) setPeriodicLoading(false); });
    return () => controller.abort();
  }, [mode, appointmentDate, periodicBranch, departmentId]);
  useEffect(() => {
    if (!departmentId) { setDoctors(initialDoctor ? [initialDoctor] : []); setDoctorId(initialDoctor?.id || ''); return; }
    fetchDoctors({ department_id: departmentId, page: 1, limit: 100 }).then(data => {
      const items = data.items || [];
      setDoctors(initialDoctor && !items.some(doctor => doctor.id === initialDoctor.id) ? [initialDoctor, ...items] : items);
    }).catch(() => setDoctors(initialDoctor ? [initialDoctor] : []));
  }, [departmentId, initialDoctor]);
  const selectedDoctor = doctors.find(doctor => doctor.id === doctorId) || (initialDoctor?.id === doctorId ? initialDoctor : null);
  const selectedPatientProfile = profiles.find(profile => profile.id === patientProfileId) || profiles[0];
  const visibleDoctors = doctors.filter(doctor => `${doctor.title} ${doctor.full_name}`.toLowerCase().includes(doctorQuery.trim().toLowerCase()));
  function openDoctorPicker() {
    setDoctorOpen(open => !open);
    // The doctor picker must be able to switch specialty. Load the complete
    // snapshot here instead of keeping the previous department filter.
    fetchDoctors({ page: 1, limit: 100 }).then(data => setDoctors(data.items || [])).catch(() => setDoctors([]));
  }
  const canContinue = step === 1 ? true : Boolean(mode && appointmentDate && departmentId && (mode === 'normal' ? periodicStart : true));
  const clockText = value => new Date(value).toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Ho_Chi_Minh' });
  async function next() {
    if (submitting) return;
    if (!canContinue) { setError(mode === 'requested' ? 'Vui lòng chọn ngày và chuyên khoa.' : 'Vui lòng chọn chuyên khoa, ngày và khung giờ khám định kỳ.'); return; }
    setError('');
    if (step === 1) {
      setStep(2);
      return;
    }
    setSubmitting(true);
    try {
      await onComplete({
        symptoms,
        mode,
        departmentId,
        appointmentDate,
        doctor: selectedDoctor,
        periodicStart,
        branchId: periodicBranch,
        patientProfileId,
        patientName: selectedPatientProfile?.administrative?.fullName || user?.full_name || 'Người bệnh',
      });
    } catch (err) {
      setError(err.detail || 'Không gửi được yêu cầu khám. Vui lòng thử lại.');
    } finally {
      setSubmitting(false);
    }
  }
  function handleDateInput(value) {
    setAppointmentDateInput(value);
    const match = value.match(/^(\d{2})\/(\d{2})\/(\d{4})$/);
    if (!match) { setAppointmentDate(''); return; }
    const [, day, month, year] = match;
    const parsed = new Date(`${year}-${month}-${day}T00:00:00`);
    if (parsed.getFullYear() !== Number(year) || parsed.getMonth() + 1 !== Number(month) || parsed.getDate() !== Number(day)) { setAppointmentDate(''); return; }
    setAppointmentDate(`${year}-${month}-${day}`);
  }
  function openDatePicker() {
    const picker = datePickerRef.current;
    if (!picker) return;
    try {
      if (typeof picker.showPicker === 'function') picker.showPicker();
      else { picker.focus(); picker.click(); }
    } catch {
      picker.focus();
    }
  }
  return <div className="booking-flow">
    <div className="booking-flow__top shell"><button className="back-link" onClick={onBack}>← Quay lại</button><span className="booking-flow__brand">MedBooking</span><span className="booking-flow__close" onClick={onBack}>×</span></div>
    <div className="booking-flow__body shell">
      <div className="booking-flow__heading"><div><p className="home-kicker">ĐẶT LỊCH KHÁM</p><h1>{step === 1 ? 'Hồ sơ & Triệu chứng' : 'Thông tin đăng ký'}</h1></div><span className="booking-step">Bước {step}/2</span></div>
      <div className="booking-progress"><span style={{ width: `${step * 50}%` }} /></div>
      {step === 1 ? <>
        <section className="booking-card"><div className="booking-card__heading"><h2>Chọn người đi khám</h2><button type="button" className="home-link" onClick={onManageProfiles}>＋ Quản lý hồ sơ</button></div><div className="booking-profile-options">{profiles.map(profile => <button type="button" className={`patient-chip ${patientProfileId === profile.id ? 'patient-chip--active' : ''}`} key={profile.id} onClick={() => setPatientProfileId(profile.id)}><span className="patient-chip__avatar">{(profile.administrative?.fullName || '?').slice(0, 1).toUpperCase()}</span><span><strong>{profile.administrative?.fullName || 'Chưa đặt tên'}</strong><small>{profile.relation || 'Người thân'}</small></span><span className="patient-chip__check">{patientProfileId === profile.id ? '✓' : ''}</span></button>)}</div>{selectedPatientProfile && <p className="booking-profile-note">Bạn đang đặt lịch cho <strong>{selectedPatientProfile.administrative?.fullName}</strong>.</p>}</section>
        <section className="booking-card"><h2>Mô tả & Triệu chứng</h2><textarea className="textarea booking-symptoms" value={symptoms} onChange={event => setSymptoms(event.target.value)} placeholder="Mô tả rõ triệu chứng bệnh của bạn (ví dụ: Ho sốt 2 ngày nay, đau bụng vùng thượng vị...)" /><label className="upload-box"><span>＋</span><strong>Đính kèm ảnh</strong><small>Tối đa 3 ảnh</small><input type="file" accept="image/*" multiple /></label><p className="booking-hint">ⓘ Cung cấp chi tiết triệu chứng giúp bệnh viện phân loại chuyên khoa phù hợp hơn.</p></section>
      </> : <>
        <section className="booking-card booking-fields booking-fields--stack">
          <label className="field">
            <span className="field__label">Loại hình khám</span>
            <select className="select" value={mode} onChange={event => {
              const next = event.target.value;
              setMode(next);
              if (next === 'normal') { setDoctorId(''); setDepartmentId(''); setDoctorOpen(false); }
            }}>
              <option value="">Chọn loại hình khám</option>
              <option value="normal">Khám tổng quát / định kỳ</option>
              <option value="requested">Khám theo yêu cầu</option>
            </select>
          </label>
          <label className="field">
            <span className="field__label">Ngày khám</span>
            <span className="date-input-wrap"><input className="input" type="text" inputMode="numeric" maxLength="10" placeholder="dd/mm/yyyy" value={appointmentDateInput} onChange={event => handleDateInput(event.target.value)} /><button type="button" className="date-picker-button" aria-label="Mở lịch chọn ngày" onClick={openDatePicker}>▦</button><input ref={datePickerRef} className="date-picker-native" type="date" value={appointmentDate} min={clinicDateKey()} max={clinicDateKey(Date.now() + 14 * 86400000)} aria-label="Mở lịch chọn ngày" onChange={event => { setAppointmentDate(event.target.value); setAppointmentDateInput(event.target.value ? event.target.value.split('-').reverse().join('/') : ''); }} /></span>
          </label>
          {mode === 'requested' && <>
            <div className="field doctor-picker-field"><span className="field__label">Bác sĩ <small>(Tùy chọn)</small></span><button type="button" className="select doctor-picker-trigger" aria-expanded={doctorOpen} onClick={openDoctorPicker}>{selectedDoctor ? `${selectedDoctor.title} ${selectedDoctor.full_name}` : 'Chọn bác sĩ (nếu có)'}<span>⌄</span></button>{doctorOpen && <div className="doctor-picker-menu"><input className="input" autoFocus placeholder="Nhập tên bác sĩ để tìm" value={doctorQuery} onChange={event => setDoctorQuery(event.target.value)} /> <div className="doctor-picker-results">{visibleDoctors.length ? visibleDoctors.map(doctor => <button type="button" key={doctor.id} onClick={() => { setDoctorId(doctor.id); setDepartmentId(doctor.department?.id || ''); setMode('requested'); setDoctorOpen(false); setDoctorQuery(''); }}><strong>{doctor.title} {doctor.full_name}</strong><small>{doctor.department?.name || 'Đa khoa'}</small></button>) : <p>Không tìm thấy bác sĩ phù hợp.</p>}</div></div>}</div>
            <label className="field"><span className="field__label">Chuyên khoa {doctorId && <small>(Tự động theo bác sĩ)</small>}</span><select className="select" disabled={Boolean(doctorId)} value={departmentId} onChange={event => setDepartmentId(event.target.value)}><option value="">Chọn chuyên khoa</option>{departments.map(department => <option key={department.id} value={department.id}>{department.name}</option>)}</select></label>
          </>}
          {mode === 'normal' && <>
            <label className="field"><span className="field__label">Chuyên khoa</span>
              <select className="select" value={departmentId} onChange={event => { setDepartmentId(event.target.value); setPeriodicStart(''); }}>
                <option value="">Chọn chuyên khoa</option>
                {departments.map(department => <option key={department.id} value={department.id}>{department.name}</option>)}
              </select>
            </label>
            <label className="field"><span className="field__label">Chi nhánh</span>
              <select className="select" value={periodicBranch} onChange={event => setPeriodicBranch(event.target.value)}>
                <option value="">Tất cả chi nhánh</option>
                {branches.map(branch => <option key={branch.id} value={branch.id}>{branch.name}</option>)}
              </select>
            </label>
            <label className="field"><span className="field__label">Khung giờ <span className="req">*</span></span>
              <select className="select" value={periodicStart} disabled={periodicLoading || !periodicSlots.length} onChange={event => setPeriodicStart(event.target.value)}>
                <option value="">{periodicLoading ? 'Đang tải khung giờ…' : periodicSlots.length ? 'Chọn khung giờ' : 'Chưa có khung giờ'}</option>
                {periodicSlots.map(item => <option key={item.start_time} value={item.start_time}>{clockText(item.start_time)} · còn {item.available} bác sĩ</option>)}
              </select>
            </label>
            <p className="field__hint">{departmentId ? 'Hệ thống tự xếp bác sĩ thuộc chuyên khoa đã chọn, ưu tiên người ít lịch nhất trong 2 tuần tới.' : 'Hệ thống tự xếp bác sĩ đa khoa ít lịch nhất trong 2 tuần tới.'} Bạn chỉ cần chọn khung giờ.</p>
          </>}
          <div className="booking-summary"><span>Triệu chứng: {symptoms ? `${symptoms.slice(0, 90)}${symptoms.length > 90 ? '…' : ''}` : 'Chưa cung cấp'}</span></div>
        </section>
      </>}
      {error && <p className="booking-error" role="alert">{error}</p>}<button className="booking-next" disabled={submitting} onClick={next}>{submitting ? 'Đang gửi yêu cầu…' : step === 1 ? 'Tiếp tục' : 'Xác nhận thông tin'} <span>→</span></button>
    </div>
  </div>;
}

function requestDateLabel(value) {
  if (!value) return 'Ngày hẹn đang cập nhật';
  return new Date(`${value}T00:00:00+07:00`).toLocaleDateString('vi-VN', { weekday: 'long', day: '2-digit', month: '2-digit', year: 'numeric' });
}

function UpcomingCard({ item, onOpen }) {
  if (item.kind === 'PATIENT_REQUEST') {
    return (
      <div className="upcoming-card upcoming-card--request">
        <span className="upcoming-card__date">{requestDateLabel(item.preferred_date)}</span>
        <strong>{item.status === 'ASSIGNED' ? 'Yêu cầu đã phân công' : 'Đang chờ phân công'}</strong>
        <span className="upcoming-card__doctor">Bác sĩ: {item.doctor_name || ''}</span>
        {item.department_name && <span className="upcoming-card__department">Chuyên khoa: {item.department_name}</span>}
        <span>Mã yêu cầu: {String(item.id).slice(0, 8).toUpperCase()}</span>
      </div>
    );
  }
  return (
    <button className="upcoming-card" key={item.id} onClick={onOpen}>
      <span className="upcoming-card__date">{new Date(item.slot.start_time).toLocaleString('vi-VN', { weekday: 'long', day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' })}</span>
      <strong>Lịch khám đã xác nhận</strong>
      <span className="upcoming-card__doctor">Bác sĩ: {item.doctor_name || 'Đang cập nhật'}</span>
      {item.department_name && <span className="upcoming-card__department">Chuyên khoa: {item.department_name}</span>}
      <span>Mã lịch: {String(item.id).slice(0, 8).toUpperCase()}</span>
    </button>
  );
}

function HomeDashboard({ user, onBook, onBrowseDoctors, onAppointments, onProfile, onOpenAuth, bookingSuccess }) {
  const [appointments, setAppointments] = useState([]);
  const [appointmentsLoading, setAppointmentsLoading] = useState(false);

  useEffect(() => {
    if (!user) { setAppointments([]); return undefined; }
    let cancelled = false;
    const load = async (silent = false) => {
      if (!silent) setAppointmentsLoading(true);
      try {
        const [appointmentData, requestData] = await Promise.all([
          fetchMyAppointments({ page: 1, limit: 20 }),
          fetchMyPatientRequests({ page: 1, limit: 20 }),
        ]);
        const now = Date.now();
        const confirmed = (appointmentData.items || []).filter(item => item.status === 'CONFIRMED' && item.slot?.start_time && new Date(item.slot.start_time).getTime() > now);
        const confirmedCards = await Promise.all(confirmed.map(async item => {
          if (item.doctor_name || !item.doctor_id) return { ...item, kind: 'APPOINTMENT' };
          try {
            const doctor = await fetchDoctorProfile(item.doctor_id);
            return { ...item, kind: 'APPOINTMENT', doctor_name: doctor.full_name, department_name: doctor.department?.name };
          } catch {
            return { ...item, kind: 'APPOINTMENT' };
          }
        }));
        const requestCards = (requestData.items || [])
          .filter(item => !item.preferred_date || new Date(`${item.preferred_date}T23:59:59+07:00`).getTime() >= now)
          .map(item => ({ ...item, kind: 'PATIENT_REQUEST' }));
        const cards = [...confirmedCards, ...requestCards]
          .sort((a, b) => {
            const aDate = a.kind === 'PATIENT_REQUEST' ? a.preferred_date ? new Date(`${a.preferred_date}T23:59:59+07:00`).getTime() : Number.MAX_SAFE_INTEGER : new Date(a.slot.start_time).getTime();
            const bDate = b.kind === 'PATIENT_REQUEST' ? b.preferred_date ? new Date(`${b.preferred_date}T23:59:59+07:00`).getTime() : Number.MAX_SAFE_INTEGER : new Date(b.slot.start_time).getTime();
            return aDate - bDate;
          })
          .slice(0, 3);
        if (!cancelled) setAppointments(cards);
      } catch {
        if (!cancelled) setAppointments([]);
      } finally {
        if (!cancelled) setAppointmentsLoading(false);
      }
    };
    load();
    const timer = window.setInterval(() => load(true), 10000);
    const refreshWhenVisible = () => {
      if (document.visibilityState === 'visible') load(true);
    };
    document.addEventListener('visibilitychange', refreshWhenVisible);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', refreshWhenVisible);
    };
  }, [user, bookingSuccess?.id]);
  return (
    <div className="home-dashboard">
      {bookingSuccess && <div className="shell"><Notice tone="ok" title="Đã gửi yêu cầu khám">Mã yêu cầu {appointmentCode(bookingSuccess.id)}. Bệnh viện đã tiếp nhận và sẽ phân công bác sĩ cho bạn.</Notice></div>}
      <section className="home-hero shell">
        <div className="home-hero__copy">
          <p className="home-kicker">MEDBOOKING CARE</p>
          <h1>Chăm sóc sức khỏe<br /><span>bắt đầu từ hôm nay</span></h1>
          <p className="home-hero__lede">Đặt lịch khám nhanh chóng với đội ngũ bác sĩ uy tín tại bệnh viện của bạn.</p>
          <button className="home-hero__cta" onClick={onBook}>Đặt lịch khám <span>→</span></button>
        </div>
        <HeroCarousel />
      </section>

      <section className="home-section shell">
        <div className="home-section__head"><div><p className="home-kicker">DỊCH VỤ CỦA BẠN</p><h2>Xin chào{user?.full_name ? `, ${user.full_name}` : ''} 👋</h2></div><button className="home-link" onClick={onBrowseDoctors}>Xem bác sĩ →</button></div>
        <div className="quick-grid">
          {quickActions.map(([icon, title, desc], i) => <button key={title} className="quick-card" onClick={() => i === 0 ? onBook() : i === 2 ? onBrowseDoctors({ type: 'doctors' }) : i === 7 ? onProfile() : onBrowseDoctors({ type: ['','questions','','notifications','reviews','prices','process'][i] })}>
            <span className={`quick-card__icon quick-card__icon--${icon}`}><QuickActionIcon icon={icon} /></span>
            <span className="quick-card__title">{title}</span><span className="quick-card__desc">{desc}</span>
          </button>)}
        </div>
      </section>

      <section className="home-section shell home-appointments">
        <div className="home-section__head"><div><p className="home-kicker">THEO DÕI LỊCH KHÁM</p><h2>Lịch hẹn sắp tới</h2></div><button className="home-link" onClick={onAppointments}>Xem tất cả →</button></div>
        {!user ? <button className="appointment-empty" onClick={onOpenAuth}><span className="appointment-empty__icon">◉</span><strong>Đăng nhập để xem lịch hẹn</strong><span>Lịch khám của bạn sẽ được hiển thị tại đây</span></button> : appointmentsLoading ? <div className="appointment-empty"><span className="appointment-empty__icon">…</span><strong>Đang tải lịch hẹn</strong></div> : appointments.length === 0 ? <button className="appointment-empty" onClick={onBook}><span className="appointment-empty__icon">▣</span><strong>Chưa có lịch hẹn sắp tới</strong><span>Đặt lịch ngay để được chăm sóc tốt nhất</span></button> : <div className="upcoming-list">{appointments.map(item => <UpcomingCard key={item.id} item={item} onOpen={onAppointments} />)}</div>}
      </section>
    </div>
  );
}

export default function App() {
  const [user, setUser] = useState(() => getStoredUser());
  const [patientProfiles, setPatientProfiles] = useState(() => loadPatientProfiles(getStoredUser()));
  const [session, setSession] = useState(getSessionVersion);
  const [activeTab, setActiveTab] = useState(() => {
    const role = getStoredUser()?.role;
    return role === 'RECEPTIONIST' || role === 'ADMIN' ? 'overview' : 'home';
  });
  const [adminTab, setAdminTab] = useState('overview');
  const [isAuthOpen, setIsAuthOpen] = useState(false);
  const [selectedDoctor, setSelectedDoctor] = useState(null);
  const [bookingFlow, setBookingFlow] = useState(false);
  const [bookingDoctor, setBookingDoctor] = useState(null);
  const [bookingInitialDate, setBookingInitialDate] = useState('');
  const [pendingDoctor, setPendingDoctor] = useState(null);
  const [bookingSuccess, setBookingSuccess] = useState(null);
  const [doctorId, setDoctorId] = useState(null);
  const [questionDoctor, setQuestionDoctor] = useState(null);
  const dialogTrigger = useRef(null);
  const profileRequired = needsPersonalProfile(user) || needsPersonalProfile(getStoredUser());
  const visibleTab = profileRequired ? 'account' : activeTab;

  useEffect(() => {
    setPatientProfiles(loadPatientProfiles(user));
  }, [user?.id, user?.email]);

  useLayoutEffect(() => {
    if (!isAuthOpen && !selectedDoctor && dialogTrigger.current) {
      (dialogTrigger.current.isConnected ? dialogTrigger.current : document.getElementById('main-content'))?.focus();
      dialogTrigger.current = null;
    }
  }, [isAuthOpen, selectedDoctor]);

  function navigate(tab) {
    if (tab === 'ask') tab = 'questions';
    setActiveTab(profileRequired ? 'account' : tab);
    setDoctorId(null);
    if (tab !== 'questions') setQuestionDoctor(null);
    document.getElementById('main-content')?.focus();
  }

  useEffect(() => {
    window.addEventListener('storage', handleSessionStorage);
    return () => window.removeEventListener('storage', handleSessionStorage);
  }, []);

  useEffect(() => {
    if (!getStoredUser()) return undefined;
    const controller = new AbortController();
    getCurrentUser(controller.signal)
      .then(currentUser => { if (!controller.signal.aborted) setUser(currentUser); })
      .catch(error => {
        if (!controller.signal.aborted && error.status === 401 && error.code !== 'SESSION_CHANGED') handleLogout();
      });
    return () => controller.abort();
  }, [session]);

  function handleLogout() {
    try { logoutUser(); } catch { window.location.reload(); return; }
    setUser(null);
    setSession(getSessionVersion());
    setActiveTab('home');
    setAdminTab('overview');
    setDoctorId(null);
    setQuestionDoctor(null);
    setSelectedDoctor(null);
    setBookingDoctor(null);
    setBookingInitialDate('');
    setPendingDoctor(null);
    setBookingFlow(false);
    setBookingSuccess(null);
  }

  function handleLoginSuccess() {
    const signedInUser = getStoredUser();
    setUser(signedInUser);
    if (needsPersonalProfile(signedInUser)) {
      setSelectedDoctor(null);
      setQuestionDoctor(null);
      setDoctorId(null);
      setActiveTab('account');
    } else if (signedInUser?.role === 'RECEPTIONIST') {
      setSelectedDoctor(null);
      setAdminTab('overview');
      setActiveTab('overview');
    } else if (signedInUser?.role === 'ADMIN') {
      setSelectedDoctor(null);
      setQuestionDoctor(null);
      setDoctorId(null);
      setAdminTab('overview');
      setActiveTab('overview');
    } else if (activeTab === 'reception') {
      setActiveTab('home');
    }
    if (signedInUser?.role === 'PATIENT' && !needsPersonalProfile(signedInUser) && pendingDoctor) {
      setBookingDoctor(pendingDoctor);
      setBookingInitialDate('');
      setBookingFlow(true);
      setPendingDoctor(null);
    }
    if (user) setSelectedDoctor(null);
    setSession(getSessionVersion());
  }

  function handleProfilesChange(nextProfiles) {
    setPatientProfiles(nextProfiles);
    if (user) localStorage.setItem(profileStorageKey(user), JSON.stringify(nextProfiles));
  }

  function openAuth() {
    if (!selectedDoctor) dialogTrigger.current = document.activeElement;
    setIsAuthOpen(true);
  }

  function openBooking(doctor) {
    dialogTrigger.current = document.activeElement;
    setSelectedDoctor(doctor);
  }

  function startBooking() {
    if (!user) { openAuth(); return; }
    if (profileRequired) { setActiveTab('account'); return; }
    setPendingDoctor(null);
    setBookingDoctor(null);
    setBookingInitialDate('');
    setBookingFlow(true);
  }

  function startBookingWithDoctor(doctor) {
    if (!user) { setPendingDoctor(doctor); openAuth(); return; }
    if (profileRequired) { setActiveTab('account'); return; }
    setBookingDoctor(doctor);
    setBookingInitialDate('');
    setBookingFlow(true);
  }

  function openPatientProfiles() {
    if (!user) { openAuth(); return; }
    setActiveTab(profileRequired ? 'account' : 'profile');
    setDoctorId(null);
    setSelectedDoctor(null);
  }

  function openDoctorProfile(id) {
    setDoctorId(id);
    document.getElementById('main-content')?.focus();
  }

  async function completeBookingFlow(data) {
    if (data.mode === 'normal') {
      await bookPeriodicAppointment(data.periodicStart, data.branchId, data.departmentId);
      setBookingFlow(false);
      setBookingSuccess(null);
      navigate('my-appointments');
      return;
    }
    setBookingFlow(false);
    if (data.doctor) {
      setBookingDoctor(null);
      setBookingInitialDate(data.appointmentDate || '');
      setSelectedDoctor(data.doctor);
    } else {
      setBookingDoctor(null);
      setBookingInitialDate('');
      navigate('doctors');
    }
  }

  return (
    <div className="app">
      <Navbar
        user={user}
        activeTab={user?.role === 'ADMIN' || user?.role === 'RECEPTIONIST' ? (['overview', 'pending', 'resolved', 'patients', 'manage', 'catalog', 'reception', 'prices'].includes(visibleTab) ? visibleTab : adminTab) : visibleTab}
        profileRequired={profileRequired}
        setActiveTab={navigate}
        onAdminTab={next => { setAdminTab(next); setActiveTab(next); }}
        onOpenAuth={openAuth}
        onProfile={openPatientProfiles}
        onLogout={handleLogout}
      />

      <main className="app__main" id="main-content" tabIndex={-1}>
        {visibleTab === 'home' && <HomeDashboard user={user} onBook={startBooking} onBrowseDoctors={({ type } = {}) => navigate(type || 'doctors')} onAppointments={() => navigate('my-appointments')} onProfile={openPatientProfiles} onOpenAuth={openAuth} bookingSuccess={bookingSuccess} />}
        {visibleTab === 'overview' && (user?.role === 'RECEPTIONIST' || user?.role === 'ADMIN') && <StaffOverview user={user} onNavigate={navigate} />}
        {visibleTab === 'reception' && (user?.role === 'RECEPTIONIST' || user?.role === 'ADMIN') && <Reception key={session} branchId={user?.branch_id} onOpenAuth={openAuth} />}
        {visibleTab === 'catalog' && user?.role === 'ADMIN' && <CatalogManagement />}
        {['pending', 'resolved', 'patients', 'manage'].includes(visibleTab) && (user?.role === 'RECEPTIONIST' || user?.role === 'ADMIN') && <AdminDashboard user={user} tab={visibleTab} />}
        {visibleTab === 'doctors' && <div hidden={Boolean(doctorId)}><DoctorList key={activeTab} onSelectDoctor={startBookingWithDoctor} onViewDoctor={openDoctorProfile} /></div>}
        {visibleTab === 'prices' && <GroupedPricesPage onNavigate={navigate} />}
        {!profileRequired && visibleTab === 'doctors' && doctorId && <DoctorProfile doctorId={doctorId} onBack={() => { setDoctorId(null); document.getElementById('main-content')?.focus(); }} onBook={startBookingWithDoctor} onAsk={doctor => { navigate('questions'); setQuestionDoctor(doctor); }} />}
        {visibleTab === 'questions' && <DoctorQuestions key={session} user={user} selected={questionDoctor} onSelect={setQuestionDoctor} onOpenAuth={openAuth} />}
        {visibleTab === 'notifications' && <NotificationsPage user={user} onOpenAuth={openAuth} onNavigate={navigate} />}
        {visibleTab === 'account' && <PersonalProfile key={user?.id ?? 'guest'} user={user} required={profileRequired} onOpenAuth={openAuth} onUpdated={updated => { if (getStoredUser()?.id !== updated.id) return; setStoredUser(updated); setUser(updated); setSession(getSessionVersion()); }} />}
        {visibleTab === 'profile' && <PatientProfilePage user={user} profiles={patientProfiles} onProfilesChange={handleProfilesChange} onNavigate={navigate} onLogout={handleLogout} />}
        {['ask', 'process'].includes(visibleTab) && <ContentPage type={visibleTab} onNavigate={navigate} />}
        {visibleTab === 'reviews' && <ReviewPage user={user} onNavigate={navigate} onOpenAuth={openAuth} />}
        {visibleTab === 'my-appointments' && (
          <MyAppointments
            key={session}
            user={user}
            onOpenAuth={openAuth}
            onBrowse={() => navigate('doctors')}
            onRate={() => navigate('reviews')}
          />
        )}
      </main>

      {bookingFlow && <AppointmentFlow user={user} profiles={patientProfiles} initialDoctor={bookingDoctor} onBack={() => { setBookingDoctor(null); setBookingFlow(false); }} onManageProfiles={() => { setBookingFlow(false); navigate('profile'); }} onComplete={completeBookingFlow} />}

      <footer className="colophon">
        <div className="shell colophon__inner">
          <strong>MedBooking / Đặt lịch an tâm, chủ động chăm sóc</strong>
          <span>Dữ liệu minh họa. Phí khám chưa bao gồm xét nghiệm và thuốc.</span>
        </div>
      </footer>

      {!profileRequired && selectedDoctor && <BookingModal
        key={selectedDoctor.id}
        doctor={selectedDoctor}
        initialDate={bookingInitialDate}
        isOpen={!isAuthOpen}
        onClose={() => setSelectedDoctor(null)}
        user={user}
        onOpenAuth={openAuth}
        onViewAppointments={() => {
          setSelectedDoctor(null);
          navigate('my-appointments');
        }}
      />}

      {isAuthOpen && <LoginModal
        isOpen={isAuthOpen}
        onClose={() => setIsAuthOpen(false)}
        onLoginSuccess={handleLoginSuccess}
      />}
    </div>
  );
}
