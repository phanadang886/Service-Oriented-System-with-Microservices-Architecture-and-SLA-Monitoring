import React, { useCallback, useEffect, useState } from 'react';
import {
  fetchAdminAppointments,
  fetchAdminPatientRequests,
  fetchAdminPatients,
  fetchAdminQuestions,
  fetchDoctors,
  fetchReceptionAppointments,
} from '../api';
import { Notice, SkeletonRows } from './shared';

const EMPTY = { requests: 0, questions: 0, patients: 0, doctors: 0, appointments: 0, waiting: 0, checkedIn: 0 };

export default function StaffOverview({ user, onNavigate }) {
  const [stats, setStats] = useState(EMPTY);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    const results = await Promise.allSettled([
      fetchAdminPatientRequests({ page: 1, limit: 100, resolved: false }),
      fetchAdminQuestions({ page: 1, limit: 100, resolved: false }),
      fetchAdminPatients(''),
      fetchDoctors({ page: 1, limit: 100 }),
      fetchAdminAppointments({ status: 'CONFIRMED', page: 1, limit: 100 }),
      fetchReceptionAppointments(1, 'EXPECTED'),
      fetchReceptionAppointments(1, 'CHECKED_IN'),
    ]);
    const value = index => results[index].status === 'fulfilled' ? results[index].value : null;
    setStats({
      requests: value(0)?.total || 0,
      questions: value(1)?.total || 0,
      patients: value(2)?.total || 0,
      doctors: value(3)?.total || 0,
      appointments: value(4)?.total || 0,
      waiting: value(5)?.total || 0,
      checkedIn: value(6)?.total || 0,
    });
    if (results.every(result => result.status === 'rejected')) setError('Không tải được dữ liệu tổng quan.');
    setLoading(false);
  }, []);

  useEffect(() => { load(); }, [load]);

  const isAdmin = user?.role === 'ADMIN';
  const cards = isAdmin ? [
    ['Yêu cầu chưa xử lý', stats.requests, 'pending'],
    ['Câu hỏi chưa trả lời', stats.questions, 'pending'],
    ['Bệnh nhân', stats.patients, 'patients'],
    ['Bác sĩ đang hoạt động', stats.doctors, 'manage'],
    ['Lịch hẹn đã xác nhận', stats.appointments, 'reception'],
    ['Khung giờ đang chờ tiếp đón', stats.waiting, 'reception'],
  ] : [
    ['Yêu cầu cần xử lý', stats.requests, 'pending'],
    ['Câu hỏi cần trả lời', stats.questions, 'pending'],
    ['Lịch hẹn trong ngày', stats.waiting + stats.checkedIn, 'reception'],
    ['Đang chờ tiếp đón', stats.waiting, 'reception'],
    ['Đã tiếp đón', stats.checkedIn, 'reception'],
    ['Bệnh nhân tra cứu', stats.patients, 'patients'],
  ];

  return (
    <div className="shell page-block staff-overview">
      <header className="page-head">
        <div><p className="eyebrow">Khu vực nội bộ</p><h1>Tổng quan</h1>
          <p className="page-head__sub">Theo dõi nhanh công việc hôm nay của {isAdmin ? 'quản trị hệ thống' : 'quầy lễ tân'}.</p></div>
        <button className="btn btn--secondary" type="button" onClick={load} disabled={loading}>Làm mới</button>
      </header>
      {error && <Notice tone="error" title="Không tải được tổng quan">{error}</Notice>}
      {loading ? <SkeletonRows rows={3} label="Đang tải số liệu" /> : <div className="staff-overview__grid">
        {cards.map(([label, count, target]) => <button className="staff-stat" type="button" key={label} onClick={() => onNavigate(target)}>
          <span className="staff-stat__label">{label}</span><strong>{count}</strong><span className="staff-stat__link">Mở khu vực →</span>
        </button>)}
      </div>}
      <div className="staff-overview__links">
        <button className="btn btn--primary" type="button" onClick={() => onNavigate(isAdmin ? 'manage' : 'patients')}>{isAdmin ? 'Quản lý tài khoản' : 'Đăng ký khám'}</button>
        <button className="btn btn--secondary" type="button" onClick={() => onNavigate('reception')}>Tiếp nhận và hàng đợi</button>
      </div>
    </div>
  );
}
