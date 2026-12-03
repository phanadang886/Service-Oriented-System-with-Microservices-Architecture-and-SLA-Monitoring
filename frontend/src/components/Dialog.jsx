import React, { useLayoutEffect, useRef } from 'react';

export default function Dialog({ open, variant, title, subtitle, onClose, busy = false, children }) {
  const dialogRef = useRef(null);

  useLayoutEffect(() => {
    if (!open) return;
    const dialog = dialogRef.current;
    dialog.showModal();
    return () => dialog.close();
  }, [open]);

  if (!open) return null;

  return (
    <dialog
      className={`dialog__panel dialog__panel--${variant}`}
      ref={dialogRef}
      aria-labelledby={`${variant}-title`}
      onCancel={event => {
        event.preventDefault();
        if (!busy) onClose();
      }}
      onClick={event => {
        if (!busy && event.target === event.currentTarget) {
          const bounds = event.currentTarget.getBoundingClientRect();
          if (event.clientX < bounds.left || event.clientX > bounds.right ||
              event.clientY < bounds.top || event.clientY > bounds.bottom) onClose();
        }
      }}
    >
      <header className="dialog__head">
        <div>
          <h2 className="dialog__title" id={`${variant}-title`}>{title}</h2>
          <p className="dialog__sub">{subtitle}</p>
        </div>
        <button className="btn btn--quiet" type="button" onClick={onClose} disabled={busy}>
          Đóng
        </button>
      </header>
      {children}
    </dialog>
  );
}
