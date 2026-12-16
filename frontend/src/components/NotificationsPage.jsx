import React, { useCallback, useEffect, useState } from 'react';
import { fetchNotificationLogs } from '../api';
import { Notice, SkeletonRows, timeLabel } from './shared';
import { useResource } from './useResource';

const PAGE_SIZE = 20;

const notificationCopy = {
  'appointment.created': {
    icon: '✓',
    title: 'Đặt lịch khám thành công',
    body: 'Bệnh viện đã ghi nhận lịch khám của bạn. Vui lòng kiểm tra lại lịch hẹn trước ngày khám.',
  },
  'appointment.cancelled': {
    icon: '×',
    title: 'Lịch khám đã được hủy',
    body: 'Lịch khám của bạn đã được hủy. Bạn có thể đặt một lịch mới bất cứ lúc nào.',
  },
  'appointment.rescheduled': {
    icon: '↻',
    title: 'Lịch khám đã được thay đổi',
    body: 'Bệnh viện đã cập nhật lịch khám của bạn. Vui lòng xem lại lịch hẹn để biết thời gian mới.',
  },
};

function copyFor(eventType) {
  return notificationCopy[eventType] || {
    icon: '•',
    title: 'Thông báo từ bệnh viện',
    body: 'Bạn có một cập nhật mới từ MedBooking.',
  };
}

function notificationDate(value) {
  if (!value) return 'Thời gian đang cập nhật';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'Thời gian đang cập nhật';
  return `${date.toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit', year: 'numeric', timeZone: 'Asia/Ho_Chi_Minh' })} · ${timeLabel(value)}`;
}

function NotificationCard({ item }) {
  const copy = copyFor(item.event_type);
  return (
    <article className="notification-card">
      <span className="notification-card__icon" aria-hidden="true">{copy.icon}</span>
      <div className="notification-card__body">
        <div className="notification-card__head">
          <h2>{copy.title}</h2>
          <span className={`badge ${item.status === 'SENT' ? 'badge--confirmed' : 'badge--cancelled'}`}>
            {item.status === 'SENT' ? 'Đã gửi' : 'Chưa gửi được'}
          </span>
        </div>
        <p>{copy.body}</p>
        <div className="notification-card__meta">
          <span>{notificationDate(item.created_at)}</span>
          <span>Thông báo tự động</span>
        </div>
      </div>
    </article>
  );
}

export default function NotificationsPage({ user, onOpenAuth, onNavigate }) {
  const [page, setPage] = useState(1);
  const load = useCallback(signal => fetchNotificationLogs({ page, limit: PAGE_SIZE, signal }), [page]);
  const inbox = useResource(load, Boolean(user));
  const totalPages = Math.max(1, Math.ceil((inbox.data?.total || 0) / PAGE_SIZE));

  useEffect(() => {
    if (!user) return undefined;
    const refresh = () => {
      if (document.visibilityState === 'visible') inbox.reload();
    };
    const timer = window.setInterval(refresh, 15000);
    document.addEventListener('visibilitychange', refresh);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', refresh);
    };
  }, [user, inbox.reload]);

  if (!user) {
    return <div className="shell page-block"><div className="empty"><h1>Thông báo</h1><p>Đăng nhập để nhận cập nhật về lịch khám và các phản hồi từ bệnh viện.</p><button className="btn btn--primary" onClick={onOpenAuth}>Đăng nhập</button></div></div>;
  }

  return (
    <div className="shell page-block notification-page">
      <header className="page-head">
        <div>
          <p className="eyebrow">HỘP THƯ NGƯỜI BỆNH</p>
          <h1>Thông báo</h1>
          <p className="page-head__sub">Nhận cập nhật về lịch khám và các xử lý mới nhất từ bệnh viện.</p>
        </div>
        <button className="btn btn--secondary btn--sm" onClick={inbox.reload}>Tải lại</button>
      </header>

      {inbox.loading && <SkeletonRows rows={3} label="Đang tải thông báo" />}
      {inbox.error && <Notice tone="error" title="Không tải được thông báo">
        <button className="btn btn--secondary btn--sm" onClick={inbox.error.status === 401 ? onOpenAuth : inbox.reload}>
          {inbox.error.status === 401 ? 'Đăng nhập lại' : 'Thử lại'}
        </button>
      </Notice>}
      {inbox.data && inbox.data.items.length === 0 && <div className="empty"><h2>Chưa có thông báo</h2><p>Các cập nhật về lịch khám sẽ được hiển thị tại đây.</p>{onNavigate && <button className="btn btn--primary" onClick={() => onNavigate('doctors')}>Tìm bác sĩ</button>}</div>}
      {inbox.data && inbox.data.items.length > 0 && <>
        <div className="notification-list" aria-live="polite">
          {inbox.data.items.map(item => <NotificationCard key={`${item.event_id}-${item.recipient_id}`} item={item} />)}
        </div>
        {totalPages > 1 && <nav className="pager" aria-label="Trang thông báo">
          <p className="pager__meta">Trang {page} trong {totalPages}</p>
          <div className="pager__controls">
            <button className="btn btn--secondary btn--sm" disabled={page <= 1} onClick={() => setPage(value => Math.max(1, value - 1))}>Trang trước</button>
            <button className="btn btn--secondary btn--sm" disabled={page >= totalPages} onClick={() => setPage(value => Math.min(totalPages, value + 1))}>Trang sau</button>
          </div>
        </nav>}
      </>}
    </div>
  );
}
