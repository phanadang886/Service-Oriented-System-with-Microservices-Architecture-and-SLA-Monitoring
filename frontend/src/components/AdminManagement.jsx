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

const EMPTY_DOCTOR = { full_name: '', title: 'Bác sĩ Chuyên khoa', price: 250000, department_id: '' };
const PASSWORD_CHARS = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789';

function generatePassword(length = 12) {
  const bytes = new Uint8Array(length);
  if (window.crypto?.getRandomValues) {
    window.crypto.getRandomValues(bytes);
  } else {
    for (let i = 0; i < length; i += 1) bytes[i] = Math.floor(Math.random() * 256);
  }
  return Array.from(bytes, byte => PASSWORD_CHARS[byte % PASSWORD_CHARS.length]).join('');
}

function emptyPatient() {
  return { full_name: '', email: '', password: generatePassword(12) };
}

function emptyReceptionist(branchId = '') {
  return { full_name: '', email: '', password: generatePassword(12), branch_id: branchId };
}

function PasswordInput({ id, label, value, minLength, onChange, onRegenerate }) {
  const [visible, setVisible] = useState(true);
  const [copied, setCopied] = useState(false);

  async function copyPassword() {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="field">
      <label className="field__label" htmlFor={id}>{label}</label>
      <div className="admin-password-row">
        <input
          id={id}
          name={id}
          className="input"
          type={visible ? 'text' : 'password'}
          autoComplete="new-password"
          spellCheck="false"
          minLength={minLength}
          maxLength={72}
          required
          value={value}
          onChange={event => onChange(event.target.value)}
        />
      </div>
      <div className="admin-password-actions">
        <button className="btn btn--secondary btn--sm" type="button" onClick={onRegenerate}>Tạo lại</button>
        <button className="btn btn--quiet btn--sm" type="button" onClick={() => setVisible(current => !current)}>{visible ? 'Ẩn' : 'Hiện'}</button>
        <button className="btn btn--quiet btn--sm" type="button" onClick={copyPassword}>{copied ? 'Đã chép' : 'Chép'}</button>
      </div>
    </div>
  );
}

function ManagementForm({ title, children, onSubmit, busy, action = 'Tạo mới' }) {
  return (
    <form className="feature-form admin-management__form" autoComplete="off" onSubmit={onSubmit}>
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
  const [patient, setPatient] = useState(emptyPatient);
  const [doctor, setDoctor] = useState(EMPTY_DOCTOR);
  const [receptionist, setReceptionist] = useState(() => emptyReceptionist(''));
  const [directoryTab, setDirectoryTab] = useState('patients');
  const [directoryQuery, setDirectoryQuery] = useState('');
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

  async function submit(kind, action, payload, reset, message = 'Đã lưu thay đổi.') {
    setBusy(kind); setError(''); setFlash('');
    try {
      await action(payload);
      reset();
      setFlash(message);
      await load();
    } catch (err) {
      setError(err.detail || 'Không thực hiện được thao tác.');
    } finally { setBusy(''); }
  }

  async function deactivate(kind, action, id) {
    if (!window.confirm('Tài khoản/hồ sơ sẽ được ẩn khỏi danh sách công khai. Tiếp tục?')) return;
    await submit(kind, action, id, () => {});
  }

  function switchDirectoryTab(nextTab) {
    if (nextTab === directoryTab) return;
    setDirectoryTab(nextTab);
    setDirectoryQuery('');
  }

  const normalizedQuery = directoryQuery.trim().toLowerCase();
  const visiblePatients = normalizedQuery
    ? patients.filter(item => `${item.full_name || ''} ${item.email || ''}`.toLowerCase().includes(normalizedQuery))
    : patients;
  const visibleDoctors = normalizedQuery
    ? doctors.filter(item => `${item.title || ''} ${item.full_name || ''} ${item.department?.name || ''}`.toLowerCase().includes(normalizedQuery))
    : doctors;
  const visibleAudit = normalizedQuery
    ? audit.filter(item => `${item.action || ''} ${item.actor_role || ''} ${item.actor_id || ''} ${item.target_type || ''} ${item.target_id || ''} ${JSON.stringify(item.details || {})}`.toLowerCase().includes(normalizedQuery))
    : audit;

  const searchPlaceholder = directoryTab === 'patients'
    ? 'Tìm theo tên hoặc email bệnh nhân…'
    : directoryTab === 'doctors'
      ? 'Tìm theo tên bác sĩ hoặc chuyên khoa…'
      : 'Tìm theo hành động, vai trò, mã…';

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
        <ManagementForm
          title="Thêm bệnh nhân"
          busy={busy === 'patient'}
          onSubmit={event => {
            event.preventDefault();
            const createdEmail = patient.email.trim();
            const createdPassword = patient.password;
            submit(
              'patient',
              createAdminPatient,
              { ...patient, email: createdEmail },
              () => { setPatient(emptyPatient()); setDirectoryTab('patients'); },
              `Đã tạo tài khoản bệnh nhân ${createdEmail} · mật khẩu tạm thời: ${createdPassword}`,
            );
          }}
        >
          <label className="field"><span className="field__label">Họ và tên</span><input className="input" name="new-patient-name" autoComplete="off" required value={patient.full_name} onChange={e => setPatient({ ...patient, full_name: e.target.value })} /></label>
          <label className="field"><span className="field__label">Email đăng nhập</span><input className="input" name="new-patient-email" type="email" autoComplete="off" spellCheck="false" placeholder="nhap-email@example.com" required value={patient.email} onChange={e => setPatient({ ...patient, email: e.target.value })} /></label>
          <PasswordInput
            id="new-patient-password"
            label="Mật khẩu tạm thời"
            minLength={6}
            value={patient.password}
            onChange={value => setPatient({ ...patient, password: value })}
            onRegenerate={() => setPatient(current => ({ ...current, password: generatePassword(12) }))}
          />
        </ManagementForm>

        <ManagementForm
          title="Thêm bác sĩ"
          busy={busy === 'doctor'}
          onSubmit={event => {
            event.preventDefault();
            submit(
              'doctor',
              createDoctor,
              { ...doctor, price: Number(doctor.price) },
              () => { setDoctor({ ...EMPTY_DOCTOR, department_id: departments[0]?.id || '' }); setDirectoryTab('doctors'); },
              `Đã thêm bác sĩ ${doctor.full_name}.`,
            );
          }}
        >
          <label className="field"><span className="field__label">Họ và tên</span><input className="input" name="new-doctor-name" autoComplete="off" required value={doctor.full_name} onChange={e => setDoctor({ ...doctor, full_name: e.target.value })} /></label>
          <label className="field"><span className="field__label">Chức danh</span><input className="input" name="new-doctor-title" autoComplete="off" value={doctor.title} onChange={e => setDoctor({ ...doctor, title: e.target.value })} /></label>
          <label className="field"><span className="field__label">Chuyên khoa</span><select className="select" required value={doctor.department_id} onChange={e => setDoctor({ ...doctor, department_id: e.target.value })}><option value="">Chọn chuyên khoa</option>{departments.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
          <label className="field"><span className="field__label">Phí khám (VND)</span><input className="input" type="number" min="0" step="1000" required value={doctor.price} onChange={e => setDoctor({ ...doctor, price: e.target.value })} /></label>
        </ManagementForm>

        <ManagementForm
          title="Tạo tài khoản lễ tân"
          busy={busy === 'receptionist'}
          onSubmit={event => {
            event.preventDefault();
            const createdEmail = receptionist.email.trim();
            const createdPassword = receptionist.password;
            submit(
              'receptionist',
              createReceptionist,
              { ...receptionist, email: createdEmail },
              () => setReceptionist(emptyReceptionist(branches[0]?.id || '')),
              `Đã tạo tài khoản lễ tân ${createdEmail} · mật khẩu tạm thời: ${createdPassword}`,
            );
          }}
        >
          <label className="field"><span className="field__label">Họ và tên</span><input className="input" name="new-receptionist-name" autoComplete="off" required value={receptionist.full_name} onChange={e => setReceptionist({ ...receptionist, full_name: e.target.value })} /></label>
          <label className="field"><span className="field__label">Email đăng nhập</span><input className="input" name="new-receptionist-email" type="email" autoComplete="off" spellCheck="false" placeholder="letan@example.com" required value={receptionist.email} onChange={e => setReceptionist({ ...receptionist, email: e.target.value })} /></label>
          <PasswordInput
            id="new-receptionist-password"
            label="Mật khẩu"
            minLength={8}
            value={receptionist.password}
            onChange={value => setReceptionist({ ...receptionist, password: value })}
            onRegenerate={() => setReceptionist(current => ({ ...current, password: generatePassword(12) }))}
          />
          <label className="field"><span className="field__label">Chi nhánh</span><select className="select" required value={receptionist.branch_id} onChange={e => setReceptionist({ ...receptionist, branch_id: e.target.value })}><option value="">Chọn chi nhánh</option>{branches.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
        </ManagementForm>
      </div>

      <section className="admin-management__section admin-directory">
        <div className="admin-directory__head">
          <div className="segmented admin-directory__tabs" role="tablist" aria-label="Danh sách quản trị">
            <button type="button" role="tab" aria-selected={directoryTab === 'patients'} onClick={() => switchDirectoryTab('patients')}>
              Bệnh nhân ({patients.length})
            </button>
            <button type="button" role="tab" aria-selected={directoryTab === 'doctors'} onClick={() => switchDirectoryTab('doctors')}>
              Bác sĩ ({doctors.length})
            </button>
            <button type="button" role="tab" aria-selected={directoryTab === 'audit'} onClick={() => switchDirectoryTab('audit')}>
              Lịch sử ({audit.length})
            </button>
          </div>
          <input
            className="input admin-directory__search"
            type="search"
            value={directoryQuery}
            placeholder={searchPlaceholder}
            onChange={event => setDirectoryQuery(event.target.value)}
          />
        </div>

        {directoryTab === 'patients' && (
          !visiblePatients.length ? <p className="empty">Chưa có bệnh nhân phù hợp.</p> : (
            <div className="admin-directory__grid">
              {visiblePatients.map(item => (
                <article className="admin-request admin-directory__card" key={item.id}>
                  <div><strong>{item.full_name}</strong><p className="field__hint">{item.email}</p></div>
                  <button className="btn btn--quiet btn--sm" type="button" disabled={Boolean(busy)} onClick={() => deactivate('patient-delete', deactivateAdminPatient, item.id)}>Xóa</button>
                </article>
              ))}
            </div>
          )
        )}

        {directoryTab === 'doctors' && (
          !visibleDoctors.length ? <p className="empty">Chưa có bác sĩ phù hợp.</p> : (
            <div className="admin-directory__grid">
              {visibleDoctors.map(item => (
                <article className="admin-request admin-directory__card" key={item.id}>
                  <div><strong>{item.title} {item.full_name}</strong><p className="field__hint">{item.department?.name} · {Number(item.price || 0).toLocaleString('vi-VN')} đ</p></div>
                  <button className="btn btn--quiet btn--sm" type="button" disabled={Boolean(busy)} onClick={() => deactivate('doctor-delete', deactivateDoctor, item.id)}>Xóa</button>
                </article>
              ))}
            </div>
          )
        )}

        {directoryTab === 'audit' && (
          !visibleAudit.length ? <p className="empty">Chưa có thao tác quản trị phù hợp.</p> : (
            <div className="admin-request-list admin-directory__scroll">
              {visibleAudit.map(item => (
                <article className="admin-request" key={item.id}>
                  <div><strong>{item.action}</strong><p className="field__hint">{item.actor_role} · {item.actor_id} · {item.target_type}{item.target_id ? ` · ${item.target_id}` : ''} · {timeLabel(item.created_at)}</p></div>
                  <code>{JSON.stringify(item.details || {})}</code>
                </article>
              ))}
            </div>
          )
        )}
      </section>
    </div>
  );
}
