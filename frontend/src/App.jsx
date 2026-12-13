import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import Navbar from './components/Navbar';
import DoctorList from './components/DoctorList';
import BookingModal from './components/BookingModal';
import LoginModal from './components/LoginModal';
import MyAppointments from './components/MyAppointments';
import DoctorProfile from './components/DoctorProfile';
import DoctorQuestions from './components/DoctorQuestions';
import PersonalProfile from './components/PersonalProfile';
import RatingDialog from './components/RatingDialog';
import { getCurrentUser, getSessionVersion, getStoredUser, handleSessionStorage, logoutUser, setStoredUser } from './api';
import './styles.css';

export default function App() {
  const [user, setUser] = useState(() => getStoredUser());
  const [session, setSession] = useState(getSessionVersion);
  const [activeTab, setActiveTab] = useState('doctors');
  const [isAuthOpen, setIsAuthOpen] = useState(false);
  const [selectedDoctor, setSelectedDoctor] = useState(null);
  const [doctorId, setDoctorId] = useState(null);
  const [questionDoctor, setQuestionDoctor] = useState(null);
  const [ratingAppointment, setRatingAppointment] = useState(null);
  const dialogTrigger = useRef(null);

  useLayoutEffect(() => {
    if (!isAuthOpen && !selectedDoctor && !ratingAppointment && dialogTrigger.current) {
      (dialogTrigger.current.isConnected ? dialogTrigger.current : document.getElementById('main-content'))?.focus();
      dialogTrigger.current = null;
    }
  }, [isAuthOpen, selectedDoctor, ratingAppointment]);

  function navigate(tab) {
    setActiveTab(tab);
    setDoctorId(null);
    if (tab !== 'questions') setQuestionDoctor(null);
    document.getElementById('main-content')?.focus();
  }

  useEffect(() => {
    window.addEventListener('storage', handleSessionStorage);
    return () => window.removeEventListener('storage', handleSessionStorage);
  }, []);

  useEffect(() => {
    if (!getStoredUser()) return;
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
    setRatingAppointment(null);
    navigate('doctors');
  }

  function handleLoginSuccess() {
    setUser(getStoredUser());
    if (user) setSelectedDoctor(null);
    setRatingAppointment(null);
    setSession(getSessionVersion());
  }

  function openAuth() {
    if (!selectedDoctor) dialogTrigger.current = document.activeElement;
    setIsAuthOpen(true);
  }

  function openBooking(doctor) {
    dialogTrigger.current = document.activeElement;
    setSelectedDoctor(doctor);
  }

  function openProfile(id) {
    setDoctorId(id);
    document.getElementById('main-content')?.focus();
  }

  return (
    <div className="app">
      <Navbar
        user={user}
        activeTab={activeTab}
        setActiveTab={navigate}
        onOpenAuth={openAuth}
        onLogout={handleLogout}
      />

      <main className="app__main" id="main-content" tabIndex={-1}>
        {['doctors', 'prices'].includes(activeTab) && (
          <div hidden={Boolean(doctorId)}>
            <DoctorList key={activeTab} priceList={activeTab === 'prices'}
              onSelectDoctor={openBooking} onViewDoctor={openProfile} />
          </div>
        )}
        {doctorId && <DoctorProfile doctorId={doctorId} onBack={() => {
          setDoctorId(null);
          document.getElementById('main-content')?.focus();
        }} onBook={openBooking} onAsk={doctor => {
          navigate('questions');
          setQuestionDoctor(doctor);
        }} />}
        {activeTab === 'questions' && <DoctorQuestions key={session} user={user} selected={questionDoctor}
          onSelect={setQuestionDoctor} onOpenAuth={openAuth} />}
        {activeTab === 'account' && <PersonalProfile key={session} user={user} onOpenAuth={openAuth}
          onUpdated={updated => {
            if (getStoredUser()?.id !== updated.id) return;
            setStoredUser(updated);
            setUser(updated);
          }} />}
        {activeTab === 'my-appointments' && (
          <MyAppointments
            key={session}
            user={user}
            onOpenAuth={openAuth}
            onBrowse={() => navigate('doctors')}
            onRate={appointment => {
              dialogTrigger.current = document.activeElement;
              setRatingAppointment(appointment);
            }}
          />
        )}
      </main>

      <footer className="colophon">
        <div className="shell colophon__inner">
          <strong>MedBooking / Đặt lịch an tâm, chủ động chăm sóc</strong>
          <span>Dữ liệu minh họa. Phí khám chưa bao gồm xét nghiệm và thuốc.</span>
        </div>
      </footer>

      {selectedDoctor && <BookingModal
        key={selectedDoctor.id}
        doctor={selectedDoctor}
        isOpen={!isAuthOpen}
        onClose={() => setSelectedDoctor(null)}
        user={user}
        onOpenAuth={openAuth}
        onViewAppointments={() => {
          setSelectedDoctor(null);
          navigate('my-appointments');
        }}
      />}

      {ratingAppointment && <RatingDialog appointment={ratingAppointment} onClose={() => setRatingAppointment(null)}
        onOpenAuth={openAuth} />}

      {isAuthOpen && <LoginModal
        isOpen={isAuthOpen}
        onClose={() => setIsAuthOpen(false)}
        onLoginSuccess={handleLoginSuccess}
      />}
    </div>
  );
}
