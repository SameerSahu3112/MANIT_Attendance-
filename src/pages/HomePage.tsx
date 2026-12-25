import React from 'react';
import { Link } from 'react-router-dom';
import { Title, Eyebrow } from '@/components/ui/Typography';
import { Button } from '@/components/ui/Button';
import { Icon, IconName } from '@/components/ui/Icon';

function FeatureCard({
  icon,
  title,
  children,
  accent,
}: {
  icon: IconName;
  title: string;
  children: React.ReactNode;
  accent: string;
}) {
  return (
    <div className="group rounded-2xl border border-line bg-surface p-6 shadow-card transition hover:-translate-y-1 hover:shadow-card-hover">
      <div className={`mb-5 grid size-11 place-items-center rounded-xl ${accent}`}>
        <Icon name={icon} />
      </div>
      <Title size="card">{title}</Title>
      <div className="mt-2 text-sm leading-6 text-muted">{children}</div>
    </div>
  );
}

export function HomePage() {
  return (
    <main>
      <section className="relative overflow-hidden border-b border-line bg-surface">
        <div className="hero-grid absolute inset-0 opacity-50" />
        <div className="relative mx-auto grid max-w-layout gap-12 px-5 py-16 lg:grid-cols-hero lg:items-center lg:px-8 lg:py-24">
          <div>
            <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-brand-soft bg-brand-pale px-3 py-1.5 text-xs font-bold text-brand">
              <span className="size-2 rounded-full bg-success ring-4 ring-success-soft" />
              Academic year 2026 · MANIT Bhopal
            </div>
            <Title size="hero">Attendance that keeps every class in sync.</Title>
            <div className="mt-6 max-w-2xl text-base leading-7 text-muted md:text-lg">
              A secure, real-time presence verification platform for MANIT Bhopal. Generate dynamic QR codes,
              prevent proxy check-ins using campus Wi-Fi verification, and track student connected duration.
            </div>
            <div className="mt-8 flex flex-col gap-3 sm:flex-row">
              <Link to="/student/login">
                <Button className="w-full px-6 py-3 sm:w-auto">
                  Student Portal <Icon name="arrow" className="size-4" />
                </Button>
              </Link>
              <Link to="/professor/login">
                <Button variant="outline" className="w-full px-6 py-3 sm:w-auto">
                  Professor Access
                </Button>
              </Link>
            </div>
            <div className="mt-8 flex flex-wrap gap-x-6 gap-y-3 text-sm text-muted">
              {['60-second secure codes', 'Live class roster', 'Verified campus Wi-Fi'].map((item) => (
                <div key={item} className="flex items-center gap-2">
                  <span className="grid size-5 place-items-center rounded-full bg-success-soft text-success">
                    <Icon name="check" className="size-3" />
                  </span>
                  {item}
                </div>
              ))}
            </div>
          </div>

          <div className="relative mx-auto w-full max-w-preview">
            <div className="absolute -left-8 -top-8 size-28 rounded-full bg-gold-soft blur-3xl" />
            <div className="relative rounded-3xl border border-line bg-surface p-4 shadow-preview">
              <div className="rounded-2xl bg-brand-deep p-6 text-white">
                <div className="flex items-start justify-between">
                  <div>
                    <div className="text-xs font-semibold text-white-dim">LIVE LECTURE</div>
                    <div className="mt-1 text-lg font-bold">Data Structures & Algorithms</div>
                    <div className="mt-1 text-sm text-white-muted">CSE 204 · Room NTB-201</div>
                  </div>
                  <div className="rounded-full bg-success px-3 py-1 text-xs font-bold text-white">Active</div>
                </div>
                <div className="mt-7 grid gap-5 sm:grid-cols-preview">
                  <div className="grid aspect-square place-items-center rounded-2xl bg-white p-4 text-brand-deep">
                    <div className="qr-pattern size-full rounded-lg" aria-label="Sample QR code" />
                  </div>
                  <div className="flex flex-col justify-between">
                    <div>
                      <div className="text-xs text-white-muted">Session code</div>
                      <div className="mt-1 font-mono text-xl font-bold tracking-wider">DSA-4K92</div>
                    </div>
                    <div>
                      <div className="mb-2 flex items-center justify-between text-xs">
                        <span className="text-white-muted">Code expires in</span>
                        <span className="font-bold text-gold">00:42</span>
                      </div>
                      <div className="h-1.5 overflow-hidden rounded-full bg-white-faint">
                        <div className="h-full w-3/4 rounded-full bg-gold" />
                      </div>
                    </div>
                  </div>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3 p-3 pb-1">
                <div className="rounded-xl bg-success-soft p-4">
                  <div className="text-xs font-semibold text-success">Present</div>
                  <div className="mt-1 text-2xl font-bold text-ink">47</div>
                </div>
                <div className="rounded-xl bg-danger-soft p-4">
                  <div className="text-xs font-semibold text-danger">Yet to join</div>
                  <div className="mt-1 text-2xl font-bold text-ink">13</div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="mx-auto max-w-layout px-5 py-16 lg:px-8 lg:py-20">
        <div className="mb-10 max-w-2xl">
          <Eyebrow>Designed for MANIT Classrooms</Eyebrow>
          <Title size="page">Reliable records, without the paperwork.</Title>
          <div className="mt-4 leading-7 text-muted">
            Everything faculty and students need to manage attendance with zero friction, anti-proxy verification, and automated connected-time tracking.
          </div>
          <Link to="/login" className="mt-6 inline-block">
            <Button className="px-6 py-3">
              Get started <Icon name="arrow" className="size-4" />
            </Button>
          </Link>
        </div>
        <div className="grid gap-5 md:grid-cols-3">
          <FeatureCard icon="qr" title="Dynamic QR sessions" accent="bg-brand-pale text-brand">
            Every lecture receives a unique encrypted code with a strict 1-minute expiration to prevent late or proxy scans.
          </FeatureCard>
          <FeatureCard icon="users" title="Live attendance feed" accent="bg-success-soft text-success">
            Watch the class roster update instantly with audio feedback as students check in, displaying Green (Present) and Red (Absent) states.
          </FeatureCard>
          <FeatureCard icon="file" title="Reports that are ready" accent="bg-gold-soft text-gold-strong">
            Review subject-level trends and export official attendance CSV sheets anytime with student roll numbers, scholar numbers, and scan times.
          </FeatureCard>
        </div>
      </section>

      <section className="border-y border-line bg-soft">
        <div className="mx-auto grid max-w-layout gap-8 px-5 py-14 md:grid-cols-wifi md:items-center lg:px-8">
          <div>
            <Eyebrow>Campus Network Protection</Eyebrow>
            <Title size="page">Secure check-ins, right inside the lecture hall.</Title>
            <div className="mt-4 max-w-xl leading-7 text-muted">
              Attendance can be restricted to the classroom Wi-Fi network and IP range, guaranteeing only students physically present in the room can mark attendance.
            </div>
          </div>
          <div className="rounded-2xl border border-brand-soft bg-surface p-6 shadow-card">
            <div className="flex flex-wrap items-center gap-3 sm:gap-4">
              <div className="grid size-12 shrink-0 place-items-center rounded-xl bg-brand-pale text-brand">
                <Icon name="wifi" />
              </div>
              <div className="min-w-0">
                <div className="text-xs font-bold uppercase tracking-wider text-muted">Classroom Wi-Fi</div>
                <div className="mt-1 break-words font-semibold text-ink">MANIT Campus Wi-Fi</div>
              </div>
              <span className="rounded-full bg-success-soft px-3 py-1 text-xs font-bold text-success sm:ml-auto">
                Protected
              </span>
            </div>
            <div className="my-5 h-px bg-line" />
            <div className="flex items-center justify-between text-sm">
              <span className="text-muted">Network check</span>
              <span className="font-semibold text-ink">Subnet / LAN Gating</span>
            </div>
            <Link to="/wifi-blocked">
              <Button variant="ghost" className="mt-4 w-full border-t border-line pt-4 text-brand">
                Preview restriction screen <Icon name="arrow" className="size-4" />
              </Button>
            </Link>
          </div>
        </div>
      </section>
    </main>
  );
}
export default HomePage;
