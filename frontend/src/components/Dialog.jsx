import React, { useLayoutEffect, useRef } from 'react';

function isOutside(element, clientX, clientY) {
  const bounds = element.getBoundingClientRect();
  return clientX < bounds.left || clientX > bounds.right ||
    clientY < bounds.top || clientY > bounds.bottom;
}

export default function Dialog({ open, variant, title, subtitle, onClose, busy = false, children }) {
  const dialogRef = useRef(null);
  const pressedOutside = useRef(false);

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
      onPointerDown={event => {
        pressedOutside.current = event.target === event.currentTarget &&
          isOutside(event.currentTarget, event.clientX, event.clientY);
      }}
      onPointerCancel={() => { pressedOutside.current = false; }}
      onClick={event => {
        const outside = event.target === event.currentTarget &&
          isOutside(event.currentTarget, event.clientX, event.clientY);
        if (!busy && pressedOutside.current && outside) onClose();
        pressedOutside.current = false;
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
