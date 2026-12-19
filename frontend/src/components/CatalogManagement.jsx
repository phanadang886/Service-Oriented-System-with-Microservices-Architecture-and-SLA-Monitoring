import React, { useCallback, useEffect, useState } from 'react';
import { createBranch, createDepartment, fetchBranches, fetchDepartments } from '../api';
import { Notice, SkeletonRows } from './shared';

function DepartmentIcon() {
  return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M4 21V8.5a1.5 1.5 0 0 1 .8-1.34l7-3.5a1.5 1.5 0 0 1 1.4 0l7 3.5A1.5 1.5 0 0 1 21 8.5V21" /><path d="M2.5 21h19M9.5 12h5M12 9.5v5" /></svg>;
}

function BranchIcon() {
  return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 21s7-5.2 7-11a7 7 0 1 0-14 0c0 5.8 7 11 7 11Z" /><circle cx="12" cy="10" r="2.5" /></svg>;
}

function RefreshIcon() {
  return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M20 11a8 8 0 1 0-2.3 6.1M20 4v7h-7" /></svg>;
}

function PlusIcon() {
  return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>;
}

export default function CatalogManagement() {
  const [departments, setDepartments] = useState([]);
  const [branches, setBranches] = useState([]);
  const [department, setDepartment] = useState({ name: '', description: '' });
  const [branch, setBranch] = useState({ name: '', address: '' });
  const [busy, setBusy] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [flash, setFlash] = useState('');

  const load = useCallback(async () => {
    setLoading(true); setError('');
    try {
      const [departmentData, branchData] = await Promise.all([fetchDepartments(1, 100), fetchBranches(1)]);
      setDepartments(departmentData.items || []); setBranches(branchData.items || []);
    } catch (err) { setError(err.detail || 'Không tải được danh mục khoa và chi nhánh.'); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { load(); }, [load]);

  async function submit(kind, action, payload, reset) {
    setBusy(kind); setError(''); setFlash('');
    try { await action(payload); reset(); setFlash('Đã lưu danh mục.'); await load(); }
    catch (err) { setError(err.detail || 'Không lưu được danh mục.'); }
    finally { setBusy(''); }
  }

  return <div className="shell page-block catalog-page">
    <header className="page-head catalog-page__head">
      <div>
        <p className="eyebrow">Quản trị hệ thống</p>
        <h1>Khoa và chi nhánh</h1>
        <p className="page-head__sub">Quản lý các danh mục được dùng khi tìm bác sĩ, mở lịch và tiếp nhận.</p>
      </div>
      <button className="btn btn--secondary" type="button" onClick={load} disabled={loading} aria-busy={loading}>
        <RefreshIcon />{loading ? 'Đang tải…' : 'Làm mới'}
      </button>
    </header>
    {error && <Notice tone="error" title="Chưa thực hiện được">{error}</Notice>}
    {flash && <Notice tone="ok">{flash}</Notice>}
    <div className="catalog-columns">
      <form className="catalog-card catalog-form" onSubmit={event => { event.preventDefault(); submit('department', createDepartment, department, () => setDepartment({ name: '', description: '' })); }}>
        <div className="catalog-card__head">
          <span className="catalog-card__icon" aria-hidden="true"><DepartmentIcon /></span>
          <div><h2>Thêm khoa</h2><p className="catalog-card__sub">Tạo chuyên khoa mới để bác sĩ và lịch khám có thể chọn.</p></div>
        </div>
        <div className="catalog-form__fields">
          <label className="field"><span className="field__label">Tên khoa <span className="req" aria-hidden="true">*</span></span><input className="input" required placeholder="Ví dụ: Khoa Nội tổng quát" value={department.name} onChange={event => setDepartment({ ...department, name: event.target.value })} /></label>
          <label className="field"><span className="field__label">Mô tả</span><textarea className="textarea" rows="3" placeholder="Mô tả ngắn về phạm vi khám và điều trị của khoa" value={department.description} onChange={event => setDepartment({ ...department, description: event.target.value })} /></label>
        </div>
        <button className="btn btn--primary catalog-form__submit" type="submit" disabled={busy === 'department'}><PlusIcon />{busy === 'department' ? 'Đang lưu…' : 'Thêm khoa'}</button>
      </form>
      <form className="catalog-card catalog-form" onSubmit={event => { event.preventDefault(); submit('branch', createBranch, branch, () => setBranch({ name: '', address: '' })); }}>
        <div className="catalog-card__head">
          <span className="catalog-card__icon catalog-card__icon--branch" aria-hidden="true"><BranchIcon /></span>
          <div><h2>Thêm chi nhánh</h2><p className="catalog-card__sub">Khai báo cơ sở tiếp nhận bệnh nhân và sắp xếp lịch khám.</p></div>
        </div>
        <div className="catalog-form__fields">
          <label className="field"><span className="field__label">Tên chi nhánh <span className="req" aria-hidden="true">*</span></span><input className="input" required placeholder="Ví dụ: Chi nhánh Quận 5" value={branch.name} onChange={event => setBranch({ ...branch, name: event.target.value })} /></label>
          <label className="field"><span className="field__label">Địa chỉ</span><input className="input" placeholder="Số nhà, đường, phường/xã, quận/huyện" value={branch.address} onChange={event => setBranch({ ...branch, address: event.target.value })} /></label>
        </div>
        <button className="btn btn--primary catalog-form__submit" type="submit" disabled={busy === 'branch'}><PlusIcon />{busy === 'branch' ? 'Đang lưu…' : 'Thêm chi nhánh'}</button>
      </form>
    </div>
    <div className="catalog-columns catalog-columns--lists">
      <section className="catalog-card catalog-list" aria-labelledby="catalog-departments-title">
        <div className="catalog-list__head">
          <div className="catalog-list__title">
            <span className="catalog-card__icon" aria-hidden="true"><DepartmentIcon /></span>
            <div><h2 id="catalog-departments-title">Khoa</h2><p className="catalog-list__sub">Danh sách chuyên khoa hiện có</p></div>
          </div>
          <span className="catalog-count" aria-label={`${departments.length} khoa`}>{departments.length}</span>
        </div>
        {loading ? <SkeletonRows rows={3} label="Đang tải danh sách khoa" /> : departments.length ? <ul className="catalog-items">
          {departments.map((item, index) => <li className="catalog-item" key={item.id}>
            <span className="catalog-item__mark" aria-hidden="true">{String(index + 1).padStart(2, '0')}</span>
            <div className="catalog-item__body"><strong>{item.name}</strong><p className={item.description ? undefined : 'catalog-item__placeholder'}>{item.description || 'Chưa có mô tả'}</p></div>
          </li>)}
        </ul> : <div className="catalog-empty" role="status"><strong>Chưa có khoa nào</strong><span>Thêm khoa đầu tiên bằng biểu mẫu phía trên.</span></div>}
      </section>
      <section className="catalog-card catalog-list" aria-labelledby="catalog-branches-title">
        <div className="catalog-list__head">
          <div className="catalog-list__title">
            <span className="catalog-card__icon catalog-card__icon--branch" aria-hidden="true"><BranchIcon /></span>
            <div><h2 id="catalog-branches-title">Chi nhánh</h2><p className="catalog-list__sub">Danh sách cơ sở hiện có</p></div>
          </div>
          <span className="catalog-count" aria-label={`${branches.length} chi nhánh`}>{branches.length}</span>
        </div>
        {loading ? <SkeletonRows rows={2} label="Đang tải danh sách chi nhánh" /> : branches.length ? <ul className="catalog-items">
          {branches.map((item, index) => <li className="catalog-item" key={item.id}>
            <span className="catalog-item__mark catalog-item__mark--branch" aria-hidden="true">{String(index + 1).padStart(2, '0')}</span>
            <div className="catalog-item__body"><strong>{item.name}</strong><p className={item.address ? undefined : 'catalog-item__placeholder'}>{item.address || 'Chưa có địa chỉ'}</p></div>
          </li>)}
        </ul> : <div className="catalog-empty" role="status"><strong>Chưa có chi nhánh nào</strong><span>Thêm chi nhánh đầu tiên bằng biểu mẫu phía trên.</span></div>}
      </section>
    </div>
  </div>;
}
