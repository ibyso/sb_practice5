// 입력란 + 입력란 아래 오류 표시
import { useId, type InputHTMLAttributes } from 'react';

interface FieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
  error?: string;
  hint?: string;
}

export function Field({ label, error, hint, id, ...rest }: FieldProps) {
  const autoId = useId();
  const inputId = id ?? autoId;
  const descId = `${inputId}-desc`;
  return (
    <div className="field">
      <label htmlFor={inputId}>
        {label}
        {rest.required && <span className="req" aria-hidden="true"> *</span>}
      </label>
      <input
        id={inputId}
        aria-invalid={error ? true : undefined}
        aria-describedby={error || hint ? descId : undefined}
        {...rest}
      />
      {error ? (
        <p id={descId} className="field-error" role="alert">
          {error}
        </p>
      ) : hint ? (
        <p id={descId} className="field-hint">
          {hint}
        </p>
      ) : null}
    </div>
  );
}

export function ReadOnlyRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="ro-row">
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}
