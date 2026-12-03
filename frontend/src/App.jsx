import React, { useEffect, useLayoutEffect, useRef, useState } from 'react';
import Navbar from './components/Navbar';
import DoctorList from './components/DoctorList';
import BookingModal from './components/BookingModal';
import LoginModal from './components/LoginModal';
import MyAppointments from './components/MyAppointments';
import { getCurrentUser, getStoredUser, logoutUser } from './api';
import './styles.css';

export default function App() {
  const [user, setUser] = useState(() => getStoredUser());
  const [activeTab, setActiveTab] = useState('doctors');
  const [isAuthOpen, setIsAuthOpen] = useState(false);
  const [selectedDoctor, setSelectedDoctor] = useState(null);
  const dialogTrigger = useRef(null);

  useLayoutEffect(() => {
    if (!isAuthOpen && !selectedDoctor && dialogTrigger.current) {
      (dialogTrigger.current.isConnected ? dialogTrigger.current : document.getElementById('main-content'))?.focus();
      dialogTrigger.current = null;
    }
  }, [isAuthOpen, selectedDoctor]);

  useEffect(() => {
    if (!getStoredUser()) return;
    getCurrentUser()
      .then(setUser)
      .catch(() => {
        logoutUser();
        setUser(null);
      });
  }, []);

  function handleLogout() {
    logoutUser();
    setUser(null);
    setActiveTab('doctors');
  }

  function handleLoginSuccess() {
    setUser(getStoredUser());
    getCurrentUser()
      .then(currentUser => { if (getStoredUser()) setUser(currentUser); })
      .catch(() => {});
  }

  function openAuth() {
    if (!selectedDoctor) dialogTrigger.current = document.activeElement;
    setIsAuthOpen(true);
  }

  function openBooking(doctor) {
    dialogTrigger.current = document.activeElement;
    setSelectedDoctor(doctor);
  }

  return (
    <div className="app">
      <Navbar
        user={user}
        activeTab={activeTab}
        setActiveTab={setActiveTab}
        onOpenAuth={openAuth}
        onLogout={handleLogout}
      />

      <main className="app__main" id="main-content" tabIndex={-1}>
        {activeTab === 'doctors' && <DoctorList onSelectDoctor={openBooking} />}
        {activeTab === 'my-appointments' && (
          <MyAppointments
            key={user?.id ?? 'guest'}
            user={user}
            onOpenAuth={openAuth}
            onBrowse={() => setActiveTab('doctors')}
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
          setActiveTab('my-appointments');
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
