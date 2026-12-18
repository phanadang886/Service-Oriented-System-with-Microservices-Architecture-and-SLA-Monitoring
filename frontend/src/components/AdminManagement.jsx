import React, { useCallback, useEffect, useState } from 'react';
import {
  createAdminPatient,
  createDoctor,
  createReceptionist,
  deactivateAdminPatient,
  deactivateDoctor,
  fetchAdminPatients,
  fetchAuditLogs,
  fetchBranches,
  fetchDepartments,
  fetchDoctors,
} from '../api';
import { Notice, SkeletonRows, timeLabel } from './shared';

const EMPTY_PATIENT = { full_name: '', email: '', password: '' };
const EMPTY_DOCTOR = { full_name: '', title: 'Bác sĩ Chuyên khoa', price: 250000, department_id: '' };
const EMPTY_RECEPTIONIST = { full_name: '', email: '', password: '', branch_id: '' };

function ManagementForm({ title, children, onSubmit, busy, action = 'Tạo mới' }) {
  return (
    <form className="feature-form admin-management__form" onSubmit={onSubmit}>
      <h3>{title}</h3>
      {children}
      <button className="btn btn--primary" type="submit" disabled={busy}>{busy ? 'Đang lưu…' : action}</button>
    </form>
  );
}

export default function AdminManagement() {
  const [patients, setPatients] = useState([]);
  const [doctors, setDoctors] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [branches, setBranches] = useState([]);
  const [audit, setAudit] = useState([]);
  const [patient, setPatient] = useState(EMPTY_PATIENT);
  const [doctor, setDoctor] = useState(EMPTY_DOCTOR);
  const [receptionist, setReceptionist] = useState(EMPTY_RECEPTIONIST);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [flash, setFlash] = useState('');

  const load = useCallback(async () => {
    setError('');
    try {
      const [patientData, doctorData, departmentData, branchData, auditData] = await Promise.all([
        fetchAdminPatients(''), fetchDoctors({ page: 1, limit: 100 }),
        fetchDepartments(1, 100), fetchBranches(1), fetchAuditLogs(),
      ]);
      setPatients(patientData.items || []);
      setDoctors(doctorData.items || []);
      setDepartments(departmentData.items || []);
      setBranches(branchData.items || []);
      setAudit(auditData.items || []);
      setDoctor(current => ({ ...current, department_id: current.department_id || departmentData.items?.[0]?.id || '' }));
      setReceptionist(current => ({ ...current, branch_id: current.branch_id || branchData.items?.[0]?.id || '' }));
    } catch (err) {
      setError(err.detail || 'Không tải được dữ liệu quản trị.');
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  async function submit(kind, action, payload, reset) {
    setBusy(kind); setError(''); setFlash('');
    try {
      await action(payload);
      reset();
      setFlash('Đã lưu thay đổi.');
      await load();
    } catch (err) {
      setError(err.detail || 'Không thực hiện được thao tác.');
    } finally { setBusy(''); }
  }

  async function deactivate(kind, action, id) {
    if (!window.confirm('Tài khoản/hồ sơ sẽ được ẩn khỏi danh sách công khai. Tiếp tục?')) return;
    await submit(kind, action, id, () => {});
  }

  return (
    <div className="shell page-block admin-management">
      <header className="page-head">
        <div><p className="eyebrow">Quản trị hệ thống</p><h1>Quản lý nhân sự và dữ liệu</h1>
          <p className="page-head__sub">Tài khoản ADMIN có toàn quyền của lễ tân, đồng thời quản lý bệnh nhân, bác sĩ, tài khoản lễ tân và lịch sử thao tác.</p></div>
        <button className="btn btn--secondary" type="button" onClick={load}>Làm mới</button>
      </header>
      {error && <Notice tone="error" title="Chưa thực hiện được">{error}</Notice>}
      {flash && <Notice tone="ok">{flash}</Notice>}

      <div className="admin-management__grid">
        <ManagementForm title="Thêm bệnh nhân" busy={busy === 'patient'} onSubmit={event => { event.preventDefault(); submit('patient', createAdminPatient, patient, () => setPatient(EMPTY_PATIENT)); }}>
          <label className="field"><span className="field__label">Họ và tên</span><input className="input" required value={patient.full_name} onChange={e => setPatient({ ...patient, full_name: e.target.value })} /></label>
          <label className="field"><span className="field__label">Email đăng nhập</span><input className="input" type="email" required value={patient.email} onChange={e => setPatient({ ...patient, email: e.target.value })} /></label>
          <label className="field"><span className="field__label">Mật khẩu tạm thời</span><input className="input" type="password" minLength={6} required value={patient.password} onChange={e => setPatient({ ...patient, password: e.target.value })} /></label>
        </ManagementForm>

        <ManagementForm title="Thêm bác sĩ" busy={busy === 'doctor'} onSubmit={event => { event.preventDefault(); submit('doctor', createDoctor, { ...doctor, price: Number(doctor.price) }, () => setDoctor(EMPTY_DOCTOR)); }}>
          <label className="field"><span className="field__label">Họ và tên</span><input className="input" required value={doctor.full_name} onChange={e => setDoctor({ ...doctor, full_name: e.target.value })} /></label>
          <label className="field"><span className="field__label">Chức danh</span><input className="input" value={doctor.title} onChange={e => setDoctor({ ...doctor, title: e.target.value })} /></label>
          <label className="field"><span className="field__label">Chuyên khoa</span><select className="select" required value={doctor.department_id} onChange={e => setDoctor({ ...doctor, department_id: e.target.value })}><option value="">Chọn chuyên khoa</option>{departments.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
          <label className="field"><span className="field__label">Phí khám (VND)</span><input className="input" type="number" min="0" step="1000" required value={doctor.price} onChange={e => setDoctor({ ...doctor, price: e.target.value })} /></label>
        </ManagementForm>

        <ManagementForm title="Tạo tài khoản lễ tân" busy={busy === 'receptionist'} onSubmit={event => { event.preventDefault(); submit('receptionist', createReceptionist, receptionist, () => setReceptionist({ ...EMPTY_RECEPTIONIST, branch_id: branches[0]?.id || '' })); }}>
          <label className="field"><span className="field__label">Họ và tên</span><input className="input" required value={receptionist.full_name} onChange={e => setReceptionist({ ...receptionist, full_name: e.target.value })} /></label>
          <label className="field"><span className="field__label">Email đăng nhập</span><input className="input" type="email" required value={receptionist.email} onChange={e => setReceptionist({ ...receptionist, email: e.target.value })} /></label>
          <label className="field"><span className="field__label">Mật khẩu</span><input className="input" type="password" minLength={8} required value={receptionist.password} onChange={e => setReceptionist({ ...receptionist, password: e.target.value })} /></label>
          <label className="field"><span className="field__label">Chi nhánh</span><select className="select" required value={receptionist.branch_id} onChange={e => setReceptionist({ ...receptionist, branch_id: e.target.value })}><option value="">Chọn chi nhánh</option>{branches.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
        </ManagementForm>
      </div>

      <section className="admin-management__section"><div className="admin-detail__head"><h2>Bệnh nhân đang hoạt động ({patients.length})</h2></div>
        {!patients.length ? <p className="empty">Chưa có bệnh nhân phù hợp.</p> : <div className="admin-request-list">{patients.map(item => <article className="admin-request" key={item.id}><div><strong>{item.full_name}</strong><p className="field__hint">{item.email}</p></div><button className="btn btn--quiet btn--sm" type="button" disabled={Boolean(busy)} onClick={() => deactivate('patient-delete', deactivateAdminPatient, item.id)}>Xóa</button></article>)}</div>}
      </section>
      <section className="admin-management__section"><div className="admin-detail__head"><h2>Bác sĩ đang hoạt động ({doctors.length})</h2></div>
        {!doctors.length ? <p className="empty">Chưa có bác sĩ.</p> : <div className="admin-request-list">{doctors.map(item => <article className="admin-request" key={item.id}><div><strong>{item.title} {item.full_name}</strong><p className="field__hint">{item.department?.name} · {Number(item.price || 0).toLocaleString('vi-VN')} đ</p></div><button className="btn btn--quiet btn--sm" type="button" disabled={Boolean(busy)} onClick={() => deactivate('doctor-delete', deactivateDoctor, item.id)}>Xóa</button></article>)}</div>}
      </section>
      <section className="admin-management__section"><div className="admin-detail__head"><h2>Lịch sử hoạt động</h2></div>
        {!audit.length ? <p className="empty">Chưa có thao tác quản trị được ghi nhận.</p> : <div className="admin-request-list">{audit.map(item => <article className="admin-request" key={item.id}><div><strong>{item.action}</strong><p className="field__hint">{item.actor_role} · {item.actor_id} · {item.target_type}{item.target_id ? ` · ${item.target_id}` : ''} · {timeLabel(item.created_at)}</p></div><code>{JSON.stringify(item.details || {})}</code></article>)}</div>}
      </section>
    </div>
  );
}
