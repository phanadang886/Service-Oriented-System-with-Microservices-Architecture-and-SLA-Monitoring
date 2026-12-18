import React, { useCallback, useEffect, useState } from 'react';
import { createBranch, createDepartment, fetchBranches, fetchDepartments } from '../api';
import { Notice, SkeletonRows } from './shared';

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

  return <div className="shell page-block admin-management">
    <header className="page-head"><div><p className="eyebrow">Quản trị hệ thống</p><h1>Khoa và chi nhánh</h1><p className="page-head__sub">Quản lý các danh mục được dùng khi tìm bác sĩ, mở lịch và tiếp nhận.</p></div><button className="btn btn--secondary" type="button" onClick={load}>Làm mới</button></header>
    {error && <Notice tone="error" title="Chưa thực hiện được">{error}</Notice>}
    {flash && <Notice tone="ok">{flash}</Notice>}
    <div className="admin-management__grid">
      <form className="feature-form admin-management__form" onSubmit={event => { event.preventDefault(); submit('department', createDepartment, department, () => setDepartment({ name: '', description: '' })); }}>
        <h3>Thêm khoa</h3><label className="field"><span className="field__label">Tên khoa</span><input className="input" required value={department.name} onChange={event => setDepartment({ ...department, name: event.target.value })} /></label><label className="field"><span className="field__label">Mô tả</span><textarea className="textarea" rows="3" value={department.description} onChange={event => setDepartment({ ...department, description: event.target.value })} /></label><button className="btn btn--primary" type="submit" disabled={busy === 'department'}>{busy === 'department' ? 'Đang lưu…' : 'Thêm khoa'}</button>
      </form>
      <form className="feature-form admin-management__form" onSubmit={event => { event.preventDefault(); submit('branch', createBranch, branch, () => setBranch({ name: '', address: '' })); }}>
        <h3>Thêm chi nhánh</h3><label className="field"><span className="field__label">Tên chi nhánh</span><input className="input" required value={branch.name} onChange={event => setBranch({ ...branch, name: event.target.value })} /></label><label className="field"><span className="field__label">Địa chỉ</span><input className="input" value={branch.address} onChange={event => setBranch({ ...branch, address: event.target.value })} /></label><button className="btn btn--primary" type="submit" disabled={busy === 'branch'}>{busy === 'branch' ? 'Đang lưu…' : 'Thêm chi nhánh'}</button>
      </form>
    </div>
    {loading ? <SkeletonRows rows={2} label="Đang tải danh mục" /> : <div className="admin-management__grid">
      <section className="admin-management__section"><div className="admin-detail__head"><h2>Khoa ({departments.length})</h2></div>{departments.map(item => <article className="admin-request" key={item.id}><div><strong>{item.name}</strong><p className="field__hint">{item.description || 'Chưa có mô tả'}</p></div></article>)}</section>
      <section className="admin-management__section"><div className="admin-detail__head"><h2>Chi nhánh ({branches.length})</h2></div>{branches.map(item => <article className="admin-request" key={item.id}><div><strong>{item.name}</strong><p className="field__hint">{item.address || 'Chưa có địa chỉ'}</p></div></article>)}</section>
    </div>}
  </div>;
}
