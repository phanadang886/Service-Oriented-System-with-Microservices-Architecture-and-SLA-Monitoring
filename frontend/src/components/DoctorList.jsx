import React, { useEffect, useState } from 'react';
import { fetchDepartments, fetchDoctors } from '../api';
import { Notice, SkeletonRows, formatPrice } from './shared';

const PAGE_SIZE_DESKTOP = 5;
const PAGE_SIZE_MOBILE = 3;

function usePageSize() {
  const [size, setSize] = useState(() =>
    typeof window !== 'undefined' && window.matchMedia('(max-width: 900px)').matches
      ? PAGE_SIZE_MOBILE
      : PAGE_SIZE_DESKTOP
  );
  useEffect(() => {
    const query = window.matchMedia('(max-width: 900px)');
    const onChange = event => setSize(event.matches ? PAGE_SIZE_MOBILE : PAGE_SIZE_DESKTOP);
    query.addEventListener('change', onChange);
    return () => query.removeEventListener('change', onChange);
  }, []);
  return size;
}

export default function DoctorList({ onSelectDoctor, onViewDoctor, priceList = false }) {
  const limit = usePageSize();
  const [departments, setDepartments] = useState([]);
  const [departmentId, setDepartmentId] = useState('');
  const [searchInput, setSearchInput] = useState('');
  const [query, setQuery] = useState('');
  const [doctors, setDoctors] = useState([]);
  const [total, setTotal] = useState(null);
  const [catalogTotal, setCatalogTotal] = useState(null);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [departmentError, setDepartmentError] = useState(false);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    let current = true;
    setDepartmentError(false);
    fetchDepartments(1, 100)
      .then(data => { if (current) setDepartments(data.items || []); })
      .catch(() => { if (current) setDepartmentError(true); });
    return () => { current = false; };
  }, [retry]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError('');
    fetchDoctors({ department_id: departmentId || undefined, q: query || undefined, page, limit })
      .then(data => {
        if (cancelled) return;
        if (page > 1 && (page - 1) * limit >= data.total) {
          setPage(Math.max(1, Math.ceil(data.total / limit)));
          return;
        }
        setDoctors(data.items || []);
        setTotal(data.total || 0);
        if (!departmentId && !query) setCatalogTotal(data.total || 0);
      })
      .catch(err => {
        if (cancelled) return;
        setDoctors([]);
        setTotal(null);
        setError(err.detail || 'Không kết nối được máy chủ danh mục.');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [departmentId, query, page, limit, retry]);

  function submitSearch(event) {
    event.preventDefault();
    setPage(1);
    setQuery(searchInput.trim());
  }

  function resetFilters() {
    setSearchInput('');
    setQuery('');
    setDepartmentId('');
    setPage(1);
  }

  const totalPages = total ? Math.max(1, Math.ceil(total / limit)) : 1;
  const filterActive = Boolean(query || departmentId);

  return (
    <>
      <section className="intro">
        <div className="shell intro__inner">
          <div>
            <p className="eyebrow">Chăm sóc chủ động</p>
              <h1 className="intro__title">{priceList ? 'Bảng giá dịch vụ' : 'Tìm bác sĩ phù hợp với bạn'}</h1>
              <p className="intro__lede">
              {priceList ? 'Tra cứu phí khám theo bác sĩ và chuyên khoa. Giá minh họa bằng VND, chưa gồm xét nghiệm và thuốc.'
                : 'Chọn chuyên khoa, xem phí khám và đặt lịch theo thời gian của bạn.'}
            </p>
          </div>
          <dl className="stats">
            <div>
              <dt className="stat__label">Chuyên khoa</dt>
              <dd className="stat__value">{departments.length || '—'}</dd>
            </div>
            <div>
              <dt className="stat__label">Bác sĩ</dt>
              <dd className="stat__value">{catalogTotal ?? '—'}</dd>
            </div>
            <div>
              <dt className="stat__label">Mỗi lượt khám</dt>
              <dd className="stat__value">30 phút</dd>
            </div>
          </dl>
        </div>
      </section>

      <div className="shell">
        <form className="filters" onSubmit={submitSearch} role="search">
          <div className="field filters__department">
            <label className="field__label" htmlFor="filter-department">Chuyên khoa</label>
            <select
              id="filter-department"
              className="select"
              value={departmentId}
              onChange={event => {
                setDepartmentId(event.target.value);
                setPage(1);
              }}
            >
              <option value="">Tất cả chuyên khoa</option>
              {departments.map(dept => (
                <option key={dept.id} value={dept.id}>{dept.name}</option>
              ))}
            </select>
          </div>

          <div className="search-row">
            <div className="field">
              <label className="field__label" htmlFor="filter-search">Tìm bác sĩ</label>
              <input
                id="filter-search"
                className="input"
                type="search"
                value={searchInput}
                onChange={event => setSearchInput(event.target.value)}
                placeholder="Nhập tên bác sĩ"
              />
            </div>
            <button className="btn btn--primary" type="submit">Tìm</button>
            {(filterActive || searchInput) && (
              <button className="btn btn--quiet" type="button" onClick={resetFilters}>
                Xoá bộ lọc
              </button>
            )}
          </div>
        </form>

        <section aria-labelledby="roster-title">
          <div className="section-head">
            <h2 id="roster-title">{priceList ? 'Phí khám theo bác sĩ' : 'Danh sách bác sĩ'}</h2>
            {!loading && total > 0 && <p role="status">Hiển thị {(page - 1) * limit + 1}–{(page - 1) * limit + doctors.length} trong {total} bác sĩ</p>}
          </div>
          {departmentError && !error && (
            <Notice tone="error" title="Không tải được chuyên khoa">
              Bạn vẫn có thể tìm theo tên. <button className="btn btn--secondary btn--sm" onClick={() => setRetry(count => count + 1)}>Thử lại</button>
            </Notice>
          )}
          {error && (
            <Notice tone="error" title="Lỗi kết nối">
              {error} Bộ lọc của bạn vẫn được giữ nguyên. <button className="btn btn--secondary btn--sm" onClick={() => setRetry(count => count + 1)}>Thử lại</button>
            </Notice>
          )}

          {loading ? (
            <SkeletonRows rows={limit} label="Đang tải danh sách bác sĩ" />
          ) : error ? null : doctors.length === 0 ? (
            <div className="empty">
              <h3>{filterActive ? 'Không có bác sĩ phù hợp' : 'Chưa có bác sĩ'}</h3>
              <p>
                {filterActive ? 'Thử đổi tên bác sĩ hoặc bỏ bộ lọc để xem toàn bộ danh mục.' : 'Danh mục hiện chưa có dữ liệu.'}
              </p>
              {filterActive && (
                <button className="btn btn--secondary" onClick={resetFilters}>Xoá bộ lọc</button>
              )}
            </div>
          ) : (
            <>
              <table className="roster">
                <caption className="sr-only">Danh sách bác sĩ</caption>
                <thead>
                  <tr>
                    <th scope="col">Bác sĩ</th>
                    <th scope="col">Chuyên khoa</th>
                    <th scope="col">Phí khám</th>
                    <th scope="col" className="col-action">Chọn lịch</th>
                  </tr>
                </thead>
                <tbody>
                  {doctors.map(doctor => (
                    <tr key={doctor.id}>
                      <td>
                        <p className="doctor__title">{doctor.title}</p>
                        <button className="doctor-link doctor__name" type="button" onClick={() => onViewDoctor(doctor.id)}
                          aria-label={`Hồ sơ bác sĩ ${doctor.full_name}`}>{doctor.full_name}</button>
                      </td>
                      <td className="doctor__dept">{doctor.department?.name || 'Đa khoa'}</td>
                      <td className="doctor__price">
                        {formatPrice(doctor.price)}
                        <small>mỗi lượt khám</small>
                      </td>
                      <td className="col-action">
                        <button
                          className="btn btn--primary btn--sm"
                          onClick={() => onSelectDoctor(doctor)}
                          aria-label={`Chọn khung giờ khám với ${doctor.full_name}`}
                        >
                          Chọn lịch
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>

              <nav className="pager" aria-label="Phân trang bác sĩ">
                <p className="pager__meta">
                  Trang {page} trong {totalPages}
                </p>
                <div className="pager__controls">
                  <button
                    className="btn btn--secondary btn--sm"
                    disabled={page <= 1}
                    onClick={() => setPage(p => Math.max(1, p - 1))}
                  >
                    Trang trước
                  </button>
                  <button
                    className="btn btn--secondary btn--sm"
                    disabled={page >= totalPages}
                    onClick={() => setPage(p => Math.min(totalPages, p + 1))}
                  >
                    Trang sau
                  </button>
                </div>
              </nav>
            </>
          )}
        </section>
      </div>
    </>
  );
}
