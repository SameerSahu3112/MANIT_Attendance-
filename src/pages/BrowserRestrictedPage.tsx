import React from 'react';
import { Link, useLocation } from 'react-router-dom';
import { Title, Eyebrow } from '@/components/ui/Typography';
import { Button } from '@/components/ui/Button';
import { Icon } from '@/components/ui/Icon';

export function BrowserRestrictedPage() {
  const location = useLocation();
  const message = (location.state as { message?: string } | null)?.message;

  return (
    <main className="mx-auto grid min-h-content max-w-layout place-items-center px-5 py-12 lg:px-8">
      <section className="w-full max-w-auth rounded-3xl border border-line bg-surface p-8 text-center shadow-preview sm:p-10">
        <div className="mx-auto grid size-14 place-items-center rounded-2xl bg-danger-soft text-danger">
          <Icon name="lock" className="size-7" />
        </div>
        <div className="mt-6">
          <Eyebrow>Account access</Eyebrow>
          <Title size="page">Browser already in use</Title>
        </div>
        <p className="mt-4 text-sm leading-6 text-muted">
          {message || 'This account is already signed in from another browser.'} Sign out of that browser first, then return here and try again. If you can no longer access it, the lock clears after about two minutes of inactivity.
        </p>
        <Link to="/" className="mt-7 block">
          <Button variant="secondary" className="w-full">Return to sign in</Button>
        </Link>
      </section>
    </main>
  );
}

export default BrowserRestrictedPage;
