import React, { useCallback, useState } from 'react';
import { apiRequest, checkInAppointment, fetchReceptionAppointments } from '../api';
import { appointmentCode, clinicDateKey, Notice, SkeletonRows, timeLabel } from './shared';
import { useResource } from './useResource';

const FILTERS = [['', 'Tất cả'], ['EXPECTED', 'Chờ tiếp đón'], ['CHECKED_IN', 'Đã tiếp đón']];

export default function Reception({ branchId, onOpenAuth }) {
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState('');
  const [busy, setBusy] = useState(null);
  const [result, setResult] = useState(null);
  const load = useCallback(signal => fetchReceptionAppointments(page, status, signal), [page, status]);
  const loadBranch = useCallback(signal => apiRequest(`/catalog/branches/${encodeURIComponent(branchId)}`, { signal }), [branchId]);
  const branch = useResource(loadBranch, Boolean(branchId));
  const list = useResource(load);
  const totalPages = Math.max(1, Math.ceil((list.data?.total ?? 0) / 20));

  async function receive(id) {
    if (busy) return;
    setBusy(id);
    setResult(null);
    try {
      const row = await checkInAppointment(id);
      setResult({ tone: 'ok', message: `Đã tiếp đón lịch ${appointmentCode(id)} lúc ${timeLabel(row.checked_in_at)}.` });
      if (status === 'EXPECTED' && page > 1 && list.data?.items.length === 1) setPage(page - 1);
      list.reload();
    } catch (err) {
      if (err.status === 401) onOpenAuth();
      setResult({ tone: 'error', message: err.detail || 'Không tiếp đón được lịch này. Vui lòng thử lại.' });
      if (err.status === 409 || err.status === 404) list.reload();
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="shell page-block">
      <header className="page-head">
        <div><p className="eyebrow">Quầy lễ tân</p><h1>Tiếp đón</h1>
          <p className="page-head__sub">{branch.data?.name || 'Chi nhánh được phân công'} · {clinicDateKey()} (giờ Việt Nam)</p>
        </div>
        <div className="segmented" role="group" aria-label="Lọc lịch tiếp đón">
          {FILTERS.map(([value, label]) => <button key={value} type="button" aria-pressed={status === value}
            disabled={Boolean(busy)} onClick={() => { setPage(1); setStatus(value); }}>{label}</button>)}
          <button type="button" disabled={Boolean(busy)} onClick={list.reload}>Tải lại</button>
        </div>
      </header>
      {result && <Notice tone={result.tone}>{result.message}</Notice>}
      {list.loading && <SkeletonRows rows={2} label="Đang tải lịch tiếp đón" />}
      {list.error && <Notice tone="error" title={list.error.detail || 'Không tải được lịch tiếp đón'}>
        <button className="btn btn--secondary btn--sm" onClick={list.error.status === 401 ? onOpenAuth : list.reload}>
          {list.error.status === 401 ? 'Đăng nhập lại' : 'Thử lại'}
        </button>
      </Notice>}
      {!list.loading && !list.error && list.data?.items.length === 0 && <p className="empty">Không có lịch phù hợp trong ngày.</p>}
      {!list.error && list.data && <>
        <ul className="appointment-list">
          {list.data.items.map(row => <li className="appt" key={row.id}>
            <div><p className="appt__time">{timeLabel(row.scheduled_at)}</p><p className="appt__code">Mã {appointmentCode(row.id)}</p></div>
            <div><strong>{row.patient_name || 'Bệnh nhân'}</strong><p className="appt__note">{row.doctor_name || 'Bác sĩ đã chọn'}</p></div>
            <div className="appt__actions">{row.checked_in_at ? <span className="badge badge--confirmed">Đã tiếp đón lúc {timeLabel(row.checked_in_at)}</span> :
              <button type="button" className="btn btn--primary btn--sm" disabled={Boolean(busy) || list.loading}
                aria-label={`Tiếp đón lịch ${appointmentCode(row.id)}`} onClick={() => receive(row.id)}>
                {busy === row.id ? 'Đang tiếp đón…' : 'Xác nhận tiếp đón'}
              </button>}
            </div>
          </li>)}
        </ul>
        {(totalPages > 1 || page > 1) && <nav className="pager" aria-label="Trang lịch tiếp đón">
          <p>Trang {page} / {totalPages}</p>
          <div className="pager__controls">
            <button className="btn btn--secondary btn--sm" disabled={page <= 1 || Boolean(busy)} onClick={() => setPage(page - 1)}>Trang trước</button>
            <button className="btn btn--secondary btn--sm" disabled={page >= totalPages || Boolean(busy)} onClick={() => setPage(page + 1)}>Trang sau</button>
          </div>
        </nav>}
      </>}
    </div>
  );
}
