import React, { FormEvent, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Title, Eyebrow } from '@/components/ui/Typography';
import { Button } from '@/components/ui/Button';
import { Field } from '@/components/ui/Fields';
import { Icon } from '@/components/ui/Icon';
import { api } from '@/api/client';

export function PasswordPage() {
  const navigate = useNavigate();
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [saved, setSaved] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);

    if (newPassword.length < 6) {
      setError('Password must have at least 8 characters.');
      return;
    }
    if (newPassword !== confirmPassword) {
      setError('New passwords do not match.');
      return;
    }

    setLoading(true);
    try {
      const res = await api.post('/api/auth/change-password', {
        current_password: currentPassword,
        new_password: newPassword,
        confirm_password: confirmPassword,
      });

      if (res.success) {
        setSaved(true);
      } else {
        setError(res.message || 'Failed to update password.');
      }
    } catch (err: any) {
      setError(err.message || 'Error communicating with server.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="mx-auto flex min-h-content max-w-layout items-center justify-center px-5 py-12 lg:px-8">
      <div className="grid w-full max-w-password overflow-hidden rounded-3xl border border-line bg-surface shadow-preview md:grid-cols-password">
        <div className="bg-brand-deep p-8 text-white md:p-10">
          <div className="grid size-12 place-items-center rounded-xl bg-white-faint text-gold">
            <Icon name="lock" />
          </div>
          <div className="mt-7 font-display text-2xl font-bold">Keep your account secure</div>
          <div className="mt-3 text-sm leading-6 text-white-muted">
            Update your initial password with a private, secure password you will remember.
          </div>
          <div className="mt-8 space-y-4">
            {['At least 6 characters', 'Mix of letters and numbers', 'Keep your credentials confidential'].map((item) => (
              <div key={item} className="flex items-center gap-3 text-sm text-white-muted">
                <span className="grid size-5 place-items-center rounded-full bg-white-faint text-gold">
                  <Icon name="check" className="size-3" />
                </span>
                {item}
              </div>
            ))}
          </div>
        </div>

        <div className="p-7 md:p-10">
          <Eyebrow>Security Settings</Eyebrow>
          <Title size="page">Change password</Title>

          {error && (
            <div className="mt-5 rounded-xl border border-danger bg-danger-soft p-4 text-sm font-medium text-danger">
              {error}
            </div>
          )}

          {saved ? (
            <div className="mt-8 rounded-2xl border border-success bg-success-soft p-6 text-center">
              <div className="mx-auto grid size-11 place-items-center rounded-full bg-success text-white">
                <Icon name="check" />
              </div>
              <div className="mt-4 font-semibold text-ink">Password updated</div>
              <div className="mt-1 text-sm text-muted">Your new password is saved and active.</div>
              <Button className="mt-5" onClick={() => navigate(-1)}>
                Return back
              </Button>
            </div>
          ) : (
            <form className="mt-7 space-y-5" onSubmit={handleSubmit}>
              <Field
                label="Current password"
                placeholder="Enter current password"
                type="password"
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                required
              />
              <Field
                label="New password"
                placeholder="Create a strong password"
                type="password"
                helper="Use 6 or more characters."
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                required
              />
              <Field
                label="Confirm new password"
                placeholder="Enter the new password again"
                type="password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                required
              />
              <div className="flex flex-col-reverse gap-3 pt-2 sm:flex-row sm:justify-end">
                <Button variant="secondary" onClick={() => navigate(-1)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={loading}>
                  {loading ? 'Saving...' : 'Save new password'}
                </Button>
              </div>
            </form>
          )}
        </div>
      </div>
    </main>
  );
}
export default PasswordPage;
