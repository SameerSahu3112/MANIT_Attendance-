import React, { useState } from 'react';
import { Icon } from './Icon';

interface FieldProps {
  label: string;
  placeholder?: string;
  type?: string;
  helper?: string;
  value?: string;
  onChange?: (e: React.ChangeEvent<HTMLInputElement>) => void;
  required?: boolean;
  name?: string;
  disabled?: boolean;
}

export function Field({
  label,
  placeholder,
  type = 'text',
  helper,
  value,
  onChange,
  required = false,
  name,
  disabled = false,
}: FieldProps) {
  const [visible, setVisible] = useState(false);
  const password = type === 'password';

  return (
    <label className="block">
      <span className="mb-2 block text-sm font-semibold text-ink">{label}</span>
      <span className="relative block">
        <input
          name={name}
          type={password && visible ? 'text' : type}
          placeholder={placeholder}
          value={value}
          onChange={onChange}
          required={required}
          disabled={disabled}
          className="w-full rounded-xl border border-line bg-surface px-4 py-3 text-sm text-ink outline-none transition placeholder:text-faint focus:border-brand-soft focus:ring-4 focus:ring-brand-pale disabled:opacity-50"
        />
        {password && (
          <button
            type="button"
            onClick={() => setVisible(!visible)}
            className="absolute right-3 top-1/2 -translate-y-1/2 rounded-lg p-1.5 text-muted hover:bg-soft hover:text-ink"
          >
            <Icon name={visible ? 'eyeOff' : 'eye'} className="size-4" />
            <span className="sr-only">{visible ? 'Hide password' : 'Show password'}</span>
          </button>
        )}
      </span>
      {helper && <span className="mt-2 block text-xs text-muted">{helper}</span>}
    </label>
  );
}

interface SelectFieldProps {
  label: string;
  options: { label: string; value: string | number }[] | string[];
  value?: string | number;
  onChange?: (e: React.ChangeEvent<HTMLSelectElement>) => void;
  name?: string;
  required?: boolean;
}

export function SelectField({ label, options, value, onChange, name, required }: SelectFieldProps) {
  return (
    <label className="block">
      <span className="mb-2 block text-sm font-semibold text-ink">{label}</span>
      <select
        name={name}
        value={value}
        onChange={onChange}
        required={required}
        className="w-full rounded-xl border border-line bg-surface px-4 py-3 text-sm text-ink outline-none transition focus:border-brand-soft focus:ring-4 focus:ring-brand-pale"
      >
        {options.map((opt) => {
          const val = typeof opt === 'string' ? opt : opt.value;
          const lab = typeof opt === 'string' ? opt : opt.label;
          return (
            <option key={val} value={val}>
              {lab}
            </option>
          );
        })}
      </select>
    </label>
  );
}
