import React from 'react';
import { Link } from 'react-router-dom';
import { Title, Eyebrow } from '@/components/ui/Typography';

const sections = [
  {
    title: 'Using the service',
    body: 'Use the attendance system for legitimate MANIT classroom attendance and related academic administration. Do not try to submit attendance for another person, interfere with a class session, or bypass the access checks.',
  },
  {
    title: 'Accounts and credentials',
    body: 'Keep your sign-in details private and provide accurate account information. You are responsible for activity carried out through your signed-in account. Sign out when finished, especially on a shared device.',
  },
  {
    title: 'Attendance sessions',
    body: 'A professor creates attendance sessions for a class. QR codes and session codes are time-limited and are intended for students physically attending that class. A successful scan or code submission is recorded by the system; it does not replace any academic attendance policy set by the institute or course instructor.',
  },
  {
    title: 'Network and browser checks',
    body: 'The service may require access from the configured classroom network. An account may also be limited to one active browser profile at a time. If another browser is already signed in, sign out there or wait for its inactive lock to expire before trying again.',
  },
  {
    title: 'Records and availability',
    body: 'The system stores account and attendance information needed to provide dashboards, class rosters, and history reports. Records may be corrected or updated by authorized staff. The service may be unavailable during maintenance or because of network, device, or server problems.',
  },
  {
    title: 'Responsible use and updates',
    body: 'Do not misuse, disrupt, or attempt unauthorized access to the service or its records. These terms may be updated as the system changes. Continued use after an update means you agree to follow the revised terms.',
  },
];

export function TermsPage() {
  return (
    <main className="mx-auto min-h-content max-w-layout px-5 py-10 lg:px-8 lg:py-14">
      <div className="mx-auto max-w-3xl">
        <Eyebrow>MANIT Smart Attendance</Eyebrow>
        <Title size="page">Terms &amp; Conditions</Title>
        <p className="mt-3 text-sm text-muted">Effective date: October 8, 2026</p>
        <p className="mt-5 text-base leading-7 text-muted">
          These terms explain the basic rules for using the MANIT Smart Attendance system. By using the service, you agree to follow them and any applicable institute and course attendance requirements.
        </p>

        <div className="mt-8 space-y-4">
          {sections.map((section, index) => (
            <section key={section.title} className="rounded-2xl border border-line bg-surface p-5 shadow-card sm:p-6">
              <h2 className="font-display text-lg font-bold text-ink">{index + 1}. {section.title}</h2>
              <p className="mt-2 text-sm leading-6 text-muted">{section.body}</p>
            </section>
          ))}
        </div>

        <p className="mt-7 text-sm leading-6 text-muted">
          Questions about these terms or an attendance record? Contact your course instructor or the institute administrator.
        </p>
        <Link to="/" className="mt-4 inline-block text-sm font-semibold text-brand hover:underline">Return to home</Link>
      </div>
    </main>
  );
}

export default TermsPage;
