import React, { ReactNode } from 'react';

interface ButtonProps {
  children: ReactNode;
  variant?: 'primary' | 'secondary' | 'ghost' | 'icon' | 'danger' | 'outline';
  className?: string;
  type?: 'button' | 'submit' | 'reset';
  onClick?: (e?: any) => void;
  disabled?: boolean;
  title?: string;
}

export function Button({
  children,
  variant = 'primary',
  className = '',
  type = 'button',
  onClick,
  disabled = false,
  title,
}: ButtonProps) {
  const variants = {
    primary: 'bg-brand text-white shadow-button hover:bg-brand-strong disabled:opacity-50 disabled:cursor-not-allowed',
    secondary: 'border border-line bg-surface text-ink hover:border-brand-soft hover:bg-brand-pale disabled:opacity-50 disabled:cursor-not-allowed',
    ghost: 'text-muted hover:bg-soft hover:text-ink disabled:opacity-50 disabled:cursor-not-allowed',
    icon: 'text-muted hover:bg-soft hover:text-ink disabled:opacity-50 disabled:cursor-not-allowed',
    danger: 'bg-danger text-white hover:bg-red-700 disabled:opacity-50 disabled:cursor-not-allowed',
    outline: 'border-[1.5px] border-brand bg-surface text-brand hover:bg-brand-pale disabled:opacity-50 disabled:cursor-not-allowed',
  };

  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled}
      title={title}
      className={`inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-soft ${variants[variant]} ${className}`}
    >
      {children}
    </button>
  );
}
export default Button;
