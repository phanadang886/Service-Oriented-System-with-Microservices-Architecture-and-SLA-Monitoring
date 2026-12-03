import React, { useState } from 'react';
import { loginUser, registerUser } from '../api';
import Dialog from './Dialog';
import { Notice } from './shared';

export default function LoginModal({ isOpen, onClose, onLoginSuccess }) {
  const [mode, setMode] = useState('login');
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [role, setRole] = useState('PATIENT');
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);

  async function submit(event) {
    event.preventDefault();
    if (loading) return;
    setError(null);
    setLoading(true);
    try {
      if (mode === 'register') {
        await registerUser(email.trim(), password, fullName.trim(), role);
      }
      await loginUser(email.trim(), password);
      onLoginSuccess();
      onClose();
      setPassword('');
    } catch (err) {
      const map = {
        INVALID_CREDENTIALS: { title: 'Sai thông tin đăng nhập', message: 'Email hoặc mật khẩu không đúng.' },
        EMAIL_EXISTS: { title: 'Email đã được dùng', message: 'Chuyển sang Đăng nhập nếu bạn đã có tài khoản.' },
        VALIDATION_ERROR: { title: 'Dữ liệu chưa hợp lệ', message: err.detail },
      };
      setError(map[err.code] || { title: 'Không đăng nhập được', message: err.detail || 'Kiểm tra kết nối và thử lại.' });
    } finally {
      setLoading(false);
    }
  }

  function switchMode(next) {
    setMode(next);
    setError(null);
  }

  return (
    <Dialog
      open={isOpen}
      variant="auth"
      title="Tài khoản"
      subtitle="Đăng nhập hoặc tạo tài khoản để quản lý lịch khám."
      onClose={onClose}
      busy={loading}
    >
      <div className="dialog__body">
        <div className="tabs-inline" role="group" aria-label="Chọn chế độ">
          <button
            type="button"
            disabled={loading}
            aria-pressed={mode === 'login'}
            onClick={() => switchMode('login')}
          >
            Đăng nhập
          </button>
          <button
            type="button"
            disabled={loading}
            aria-pressed={mode === 'register'}
            onClick={() => switchMode('register')}
          >
            Đăng ký
          </button>
        </div>

        {error && <Notice tone="error" title={error.title}>{error.message}</Notice>}

        <h3 className="auth-heading">{mode === 'login' ? 'Đăng nhập' : 'Đăng ký tài khoản'}</h3>
        <form className="auth-form" onSubmit={submit}>
          {mode === 'register' && (
            <div className="field">
              <label className="field__label" htmlFor="auth-name">Họ và tên <span className="req">*</span></label>
              <input
                id="auth-name"
                className="input"
                autoComplete="name"
                required
                minLength={2}
                value={fullName}
                onChange={event => setFullName(event.target.value)}
                placeholder="Nguyễn Văn An"
              />
            </div>
          )}

          <div className="field">
            <label className="field__label" htmlFor="auth-email">Email <span className="req">*</span></label>
            <input
              id="auth-email"
              className="input"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={event => setEmail(event.target.value)}
              placeholder="ten@example.com"
            />
          </div>

          <div className="field">
            <label className="field__label" htmlFor="auth-password">Mật khẩu <span className="req">*</span></label>
            <input
              id="auth-password"
              className="input"
              type="password"
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
              required
              minLength={6}
              value={password}
              onChange={event => setPassword(event.target.value)}
            />
            {mode === 'register' && <p className="field__hint">Tối thiểu 6 ký tự.</p>}
          </div>

          {mode === 'register' && (
            <div className="field">
              <label className="field__label" htmlFor="auth-role">Vai trò <span className="req">*</span></label>
              <select
                id="auth-role"
                className="select"
                value={role}
                onChange={event => setRole(event.target.value)}
              >
                <option value="PATIENT">Bệnh nhân</option>
                <option value="DOCTOR">Bác sĩ</option>
              </select>
            </div>
          )}

          <button className="btn btn--primary btn--block" type="submit" disabled={loading}>
            {loading && <span className="spinner" aria-hidden="true" />}
            {loading ? 'Đang xử lý…' : mode === 'login' ? 'Đăng nhập' : 'Tạo tài khoản'}
          </button>
        </form>
      </div>
    </Dialog>
  );
}
