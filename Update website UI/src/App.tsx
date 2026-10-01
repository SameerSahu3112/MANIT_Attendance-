import { FormEvent, ReactNode, useState } from "react";

export type Page = "home" | "history" | "student-auth" | "professor-auth" | "register" | "professor-register" | "password" | "faculty" | "student" | "wifi";
type IconName =
  | "arrow"
  | "book"
  | "calendar"
  | "check"
  | "clock"
  | "download"
  | "eye"
  | "eyeOff"
  | "file"
  | "history"
  | "home"
  | "lock"
  | "menu"
  | "moon"
  | "qr"
  | "shield"
  | "sun"
  | "user"
  | "users"
  | "wifi"
  | "search"
  | "settings"
  | "trend"
  | "camera"
  | "x";

const paths: Record<IconName, ReactNode> = {
  arrow: <path d="m9 18 6-6-6-6M15 12H3" />,
  book: <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2Z" />,
  calendar: <path d="M8 2v4m8-4v4M3 10h18M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Z" />,
  check: <path d="m5 12 4 4L19 6" />,
  clock: <path d="M12 8v4l3 2m6-2a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z" />,
  download: <path d="M12 3v12m0 0 4-4m-4 4-4-4M5 21h14" />,
  eye: <><path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6S2 12 2 12Z" /><circle cx="12" cy="12" r="2.5" /></>,
  eyeOff: <><path d="m3 3 18 18M10.6 10.7a2 2 0 0 0 2.7 2.7M9.9 5.2A10.8 10.8 0 0 1 12 5c6.5 0 10 7 10 7a18 18 0 0 1-2.1 3M6.6 6.6C3.6 8.4 2 12 2 12s3.5 7 10 7a10 10 0 0 0 3.4-.6" /></>,
  file: <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Zm0 0v6h6M8 13h8m-8 4h6" />,
  history: <path d="M3 12a9 9 0 1 0 3-6.7L3 8m0-5v5h5m4-1v5l3 2" />,
  home: <path d="m3 11 9-8 9 8v9a2 2 0 0 1-2 2h-4v-7H9v7H5a2 2 0 0 1-2-2Z" />,
  lock: <><rect x="4" y="10" width="16" height="11" rx="2" /><path d="M8 10V7a4 4 0 0 1 8 0v3" /></>,
  menu: <path d="M4 7h16M4 12h16M4 17h16" />,
  moon: <path d="M21 12.8A9 9 0 1 1 11.2 3 7 7 0 0 0 21 12.8Z" />,
  qr: <path d="M3 3h7v7H3Zm11 0h7v7h-7ZM3 14h7v7H3Zm13 0h2m3 0v3m-7 0h3v4m4 0h-1m-6 0h2" />,
  shield: <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Zm-3-10 2 2 4-4" />,
  sun: <><circle cx="12" cy="12" r="4" /><path d="M12 2v2m0 16v2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M2 12h2m16 0h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></>,
  user: <><circle cx="12" cy="8" r="4" /><path d="M4 22a8 8 0 0 1 16 0" /></>,
  users: <><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" /><circle cx="9" cy="7" r="4" /><path d="M22 21v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8" /></>,
  wifi: <path d="M5 12.6a11 11 0 0 1 14 0M8.5 16a6 6 0 0 1 7 0M12 20h.01M2 9a16 16 0 0 1 20 0" />,
  search: <><circle cx="11" cy="11" r="7" /><path d="m20 20-4-4" /></>,
  settings: <><circle cx="12" cy="12" r="3" /><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-2.8 2.8-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.6v.2h-4V21a1.7 1.7 0 0 0-1-1.6 1.7 1.7 0 0 0-1.9.3l-.1.1L4.2 17l.1-.1a1.7 1.7 0 0 0 .3-1.9A1.7 1.7 0 0 0 3 14H2.8v-4H3a1.7 1.7 0 0 0 1.6-1 1.7 1.7 0 0 0-.3-1.9L4.2 7 7 4.2l.1.1a1.7 1.7 0 0 0 1.9.3A1.7 1.7 0 0 0 10 3V2.8h4V3a1.7 1.7 0 0 0 1 1.6 1.7 1.7 0 0 0 1.9-.3l.1-.1L19.8 7l-.1.1a1.7 1.7 0 0 0-.3 1.9 1.7 1.7 0 0 0 1.6 1h.2v4H21a1.7 1.7 0 0 0-1.6 1Z" /></>,
  trend: <path d="m3 17 6-6 4 4 8-8m-5 0h5v5" />,
  camera: <><path d="M14.5 4 16 6h3a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h3l1.5-2Z" /><circle cx="12" cy="13" r="3" /></>,
  x: <path d="m6 6 12 12M18 6 6 18" />,
};

function Icon({ name, className = "size-5" }: { name: IconName; className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {paths[name]}
    </svg>
  );
}

function Button({
  children,
  variant = "primary",
  className = "",
  type = "button",
  onClick,
}: {
  children: ReactNode;
  variant?: "primary" | "secondary" | "ghost" | "icon";
  className?: string;
  type?: "button" | "submit";
  onClick?: () => void;
}) {
  const variants = {
    primary: "bg-brand text-white shadow-button hover:bg-brand-strong",
    secondary: "border border-line bg-surface text-ink hover:border-brand-soft hover:bg-brand-pale",
    ghost: "text-muted hover:bg-soft hover:text-ink",
    icon: "text-muted hover:bg-soft hover:text-ink",
  };
  return (
    <button
      type={type}
      onClick={onClick}
      className={`inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-soft ${variants[variant]} ${className}`}
    >
      {children}
    </button>
  );
}

function Brand() {
  return (
    <div className="flex items-center gap-3">
      <div className="grid size-11 shrink-0 place-items-center rounded-xl bg-gold text-brand-deep shadow-crest">
        <div className="text-center text-xs font-black leading-none tracking-tight">MA</div>
      </div>
      <div className="min-w-0">
        <div className="text-sm font-bold leading-tight text-white sm:text-base">MANIT Smart Attendance</div>
        <div className="mt-0.5 hidden text-xs text-white-dim sm:block">Academic attendance portal</div>
      </div>
    </div>
  );
}

function Header({
  page,
  setPage,
  dark,
  setDark,
}: {
  page: Page;
  setPage: (page: Page) => void;
  dark: boolean;
  setDark: (value: boolean) => void;
}) {
  const [open, setOpen] = useState(false);
  const links: { label: string; page: Page; icon: IconName }[] = [
    { label: "Home", page: "home", icon: "home" },
    { label: "Professor", page: "faculty", icon: "book" },
    { label: "Student", page: "student", icon: "user" },
    { label: "History & reports", page: "history", icon: "history" },
  ];

  const navigate = (next: Page) => {
    setPage(next);
    setOpen(false);
  };

  return (
    <header className="sticky top-0 z-50 border-b border-white-faint bg-brand-deep text-white shadow-nav">
      <div className="mx-auto flex max-w-layout items-center justify-between gap-3 px-5 py-3 lg:px-8">
        <Button variant="ghost" className="min-w-0 justify-start p-0 text-left hover:bg-transparent" onClick={() => navigate("home")}>
          <Brand />
        </Button>
        <nav className="hidden items-center gap-1 lg:flex">
          {links.map((link) => (
            <Button
              key={link.page}
              variant="ghost"
              className={page === link.page ? "bg-white-faint text-white" : "text-white-muted hover:bg-white-faint hover:text-white"}
              onClick={() => navigate(link.page)}
            >
              {link.label}
            </Button>
          ))}
        </nav>
        <div className="hidden items-center gap-2 lg:flex">
          <Button variant="icon" className="size-10 p-0 text-white-muted hover:bg-white-faint hover:text-white" onClick={() => setDark(!dark)}>
            <Icon name={dark ? "sun" : "moon"} />
            <span className="sr-only">Toggle color theme</span>
          </Button>
          <Button variant="secondary" className="border-white-faint bg-white-faint text-white hover:bg-white-soft" onClick={() => navigate("student-auth")}>
            <Icon name="user" className="size-4" /> Sign in
          </Button>
        </div>
        <Button variant="icon" className="size-11 shrink-0 p-0 text-white lg:hidden" onClick={() => setOpen(!open)}>
          <Icon name={open ? "x" : "menu"} />
          <span className="sr-only">{open ? "Close menu" : "Open menu"}</span>
        </Button>
      </div>
      {open && (
        <div className="border-t border-white-faint px-5 py-4 lg:hidden">
          <div className="flex flex-col gap-2">
            {links.map((link) => (
              <Button key={link.page} variant="ghost" className="justify-start text-white" onClick={() => navigate(link.page)}>
                <Icon name={link.icon} /> {link.label}
              </Button>
            ))}
            <Button variant="ghost" className="justify-start text-white" onClick={() => setDark(!dark)}>
              <Icon name={dark ? "sun" : "moon"} /> {dark ? "Light mode" : "Dark mode"}
            </Button>
            <Button className="mt-2" onClick={() => navigate("student-auth")}><Icon name="user" /> Sign in</Button>
          </div>
        </div>
      )}
    </header>
  );
}

function Eyebrow({ children }: { children: ReactNode }) {
  return <div className="mb-3 text-xs font-bold uppercase tracking-widest text-brand">{children}</div>;
}

function Title({ children, size = "page" }: { children: ReactNode; size?: "hero" | "page" | "card" }) {
  const sizes = {
    hero: "text-4xl leading-tight md:text-5xl lg:text-6xl",
    page: "text-3xl leading-tight md:text-4xl",
    card: "text-lg leading-snug",
  };
  return <div className={`font-display font-bold tracking-tight text-ink ${sizes[size]}`}>{children}</div>;
}

function FeatureCard({ icon, title, children, accent }: { icon: IconName; title: string; children: ReactNode; accent: string }) {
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

function HomePage({ setPage }: { setPage: (page: Page) => void }) {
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
              A secure, real-time attendance platform for MANIT Bhopal. Generate dynamic QR codes, prevent proxy check-ins, and turn classroom records into clear, reliable insights.
            </div>
            <div className="mt-8 flex flex-col gap-3 sm:flex-row">
              <Button className="px-6 py-3" onClick={() => setPage("student-auth")}>
                Open student portal <Icon name="arrow" className="size-4" />
              </Button>
              <Button variant="secondary" className="px-6 py-3" onClick={() => setPage("professor-auth")}>
                Professor access
              </Button>
            </div>
            <div className="mt-8 flex flex-wrap gap-x-6 gap-y-3 text-sm text-muted">
              {["60-second secure codes", "Live class roster", "Verified campus access"].map((item) => (
                <div key={item} className="flex items-center gap-2">
                  <span className="grid size-5 place-items-center rounded-full bg-success-soft text-success"><Icon name="check" className="size-3" /></span>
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
                      <div className="mb-2 flex items-center justify-between text-xs"><span className="text-white-muted">Code expires in</span><span className="font-bold text-gold">00:42</span></div>
                      <div className="h-1.5 overflow-hidden rounded-full bg-white-faint"><div className="h-full w-3/4 rounded-full bg-gold" /></div>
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
          <Eyebrow>Designed for the classroom</Eyebrow>
          <Title size="page">Reliable records, without the paperwork.</Title>
          <div className="mt-4 leading-7 text-muted">Everything faculty and students need to manage attendance with less friction and greater confidence.</div>
        </div>
        <div className="grid gap-5 md:grid-cols-3">
          <FeatureCard icon="qr" title="Dynamic QR sessions" accent="bg-brand-pale text-brand">Every lecture receives a unique encrypted code that expires after 60 seconds to prevent late or proxy scans.</FeatureCard>
          <FeatureCard icon="users" title="Live attendance feed" accent="bg-success-soft text-success">Watch the class roster update instantly as students check in, with clear present and absent states.</FeatureCard>
          <FeatureCard icon="file" title="Reports that are ready" accent="bg-gold-soft text-gold-strong">Review subject-level trends and export clean CSV records for academic reporting whenever needed.</FeatureCard>
        </div>
      </section>

      <section className="border-y border-line bg-soft">
        <div className="mx-auto grid max-w-layout gap-8 px-5 py-14 md:grid-cols-wifi md:items-center lg:px-8">
          <div>
            <Eyebrow>Campus network</Eyebrow>
            <Title size="page">Secure check-ins, right where learning happens.</Title>
            <div className="mt-4 max-w-xl leading-7 text-muted">Attendance can be restricted to the classroom network, giving faculty another layer of confidence in every check-in.</div>
          </div>
          <div className="rounded-2xl border border-brand-soft bg-surface p-6 shadow-card">
            <div className="flex flex-wrap items-center gap-3 sm:gap-4">
              <div className="grid size-12 shrink-0 place-items-center rounded-xl bg-brand-pale text-brand"><Icon name="wifi" /></div>
              <div className="min-w-0">
                <div className="text-xs font-bold uppercase tracking-wider text-muted">Classroom Wi-Fi</div>
                <div className="mt-1 break-words font-semibold text-ink">MANIT-CSE-SECURE</div>
              </div>
              <span className="rounded-full bg-success-soft px-3 py-1 text-xs font-bold text-success sm:ml-auto">Connected</span>
            </div>
            <div className="my-5 h-px bg-line" />
            <div className="flex items-center justify-between text-sm"><span className="text-muted">Network access</span><span className="font-semibold text-ink">Campus subnet only</span></div>
            <Button variant="ghost" className="mt-4 w-full border-t border-line pt-4 text-brand" onClick={() => setPage("wifi")}>Preview blocked access <Icon name="arrow" className="size-4" /></Button>
          </div>
        </div>
      </section>
    </main>
  );
}

const sessions = [
  { code: "CSE-8F21", subject: "CS-301", name: "Operating Systems", faculty: "Dr. Ananya Mehta", date: "18 Feb 2026", time: "10:00 AM", students: 58, rate: 92 },
  { code: "CSE-4K92", subject: "CS-204", name: "Data Structures", faculty: "Prof. Rajesh Kumar", date: "17 Feb 2026", time: "02:00 PM", students: 47, rate: 78 },
  { code: "CSE-7M14", subject: "CS-305", name: "Database Systems", faculty: "Dr. Nikhil Singh", date: "16 Feb 2026", time: "11:00 AM", students: 54, rate: 86 },
  { code: "CSE-2P67", subject: "CS-401", name: "Machine Learning", faculty: "Dr. Priya Sharma", date: "14 Feb 2026", time: "09:00 AM", students: 42, rate: 84 },
];

function HistoryPage({ setPage }: { setPage: (page: Page) => void }) {
  return (
    <main className="mx-auto min-h-content max-w-layout px-5 py-10 lg:px-8 lg:py-14">
      <div className="flex flex-col gap-6 md:flex-row md:items-end md:justify-between">
        <div>
          <Eyebrow>Faculty workspace</Eyebrow>
          <Title size="page">Attendance history</Title>
          <div className="mt-3 max-w-2xl text-muted">Review lecture records, monitor attendance trends, and download official session reports.</div>
        </div>
        <Button onClick={() => setPage("home")}><Icon name="qr" className="size-4" /> Create new session</Button>
      </div>

      <div className="mt-9 grid gap-4 sm:grid-cols-3">
        {[
          { label: "Recorded sessions", value: "124", detail: "+12 this month", icon: "calendar" as IconName },
          { label: "Average attendance", value: "85%", detail: "+3.2% from last month", icon: "users" as IconName },
          { label: "Reports exported", value: "38", detail: "Last export 2 days ago", icon: "download" as IconName },
        ].map((stat) => (
          <div key={stat.label} className="rounded-2xl border border-line bg-surface p-5 shadow-card">
            <div className="flex items-start justify-between">
              <div>
                <div className="text-sm font-medium text-muted">{stat.label}</div>
                <div className="mt-2 text-3xl font-bold tracking-tight text-ink">{stat.value}</div>
                <div className="mt-1 text-xs text-muted">{stat.detail}</div>
              </div>
              <div className="grid size-10 place-items-center rounded-xl bg-brand-pale text-brand"><Icon name={stat.icon} className="size-5" /></div>
            </div>
          </div>
        ))}
      </div>

      <div className="mt-6 overflow-hidden rounded-2xl border border-line bg-surface shadow-card">
        <div className="flex flex-col gap-3 border-b border-line p-5 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <Title size="card">Session logs</Title>
            <div className="mt-1 text-sm text-muted">Most recent lecture sessions across your department</div>
          </div>
          <div className="flex flex-wrap rounded-xl bg-soft p-1 text-xs font-semibold">
            <span className="rounded-lg bg-surface px-3 py-2 text-ink shadow-sm">All sessions</span>
            <span className="px-3 py-2 text-muted">This month</span>
          </div>
        </div>
        <div className="px-5 pt-3 text-xs text-muted sm:hidden">Swipe sideways to see the full report</div>
        <div className="overflow-x-auto" role="region" aria-label="Session logs, scroll horizontally to view all columns" tabIndex={0}>
          <table className="w-full min-w-table text-left">
            <thead className="bg-soft text-xs font-bold uppercase tracking-wider text-muted">
              <tr>
                <th className="px-5 py-3.5">Session</th>
                <th className="px-5 py-3.5">Subject</th>
                <th className="px-5 py-3.5">Faculty</th>
                <th className="px-5 py-3.5">Date & time</th>
                <th className="px-5 py-3.5">Attendance</th>
                <th className="px-5 py-3.5 text-right">Report</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {sessions.map((session) => (
                <tr key={session.code} className="text-sm transition hover:bg-soft">
                  <td className="px-5 py-4"><span className="rounded-lg bg-brand-pale px-2.5 py-1.5 font-mono text-xs font-bold text-brand">{session.code}</span></td>
                  <td className="px-5 py-4"><div className="font-semibold text-ink">{session.subject}</div><div className="mt-0.5 text-xs text-muted">{session.name}</div></td>
                  <td className="px-5 py-4 text-muted">{session.faculty}</td>
                  <td className="px-5 py-4"><div className="text-ink">{session.date}</div><div className="mt-0.5 text-xs text-muted">{session.time}</div></td>
                  <td className="px-5 py-4">
                    <div className="flex items-center gap-2"><span className="font-semibold text-ink">{session.students}</span><span className="text-xs text-muted">students</span></div>
                    <div className="mt-2 h-1.5 w-24 overflow-hidden rounded-full bg-soft"><div className="h-full rounded-full bg-success" style={{ width: `${session.rate}%` }} /></div>
                  </td>
                  <td className="px-5 py-4 text-right"><Button variant="secondary" className="px-3 py-2"><Icon name="download" className="size-4" /> CSV</Button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </main>
  );
}

function Field({
  label,
  placeholder,
  type = "text",
  helper,
}: {
  label: string;
  placeholder: string;
  type?: string;
  helper?: string;
}) {
  const [visible, setVisible] = useState(false);
  const password = type === "password";
  return (
    <label className="block">
      <span className="mb-2 block text-sm font-semibold text-ink">{label}</span>
      <span className="relative block">
        <input
          type={password && visible ? "text" : type}
          placeholder={placeholder}
          className="w-full rounded-xl border border-line bg-surface px-4 py-3 text-sm text-ink outline-none transition placeholder:text-faint focus:border-brand-soft focus:ring-4 focus:ring-brand-pale"
        />
        {password && (
          <button type="button" onClick={() => setVisible(!visible)} className="absolute right-3 top-1/2 -translate-y-1/2 rounded-lg p-1.5 text-muted hover:bg-soft hover:text-ink">
            <Icon name={visible ? "eyeOff" : "eye"} className="size-4" />
            <span className="sr-only">{visible ? "Hide password" : "Show password"}</span>
          </button>
        )}
      </span>
      {helper && <span className="mt-2 block text-xs text-muted">{helper}</span>}
    </label>
  );
}

function SelectField({ label, options }: { label: string; options: string[] }) {
  return (
    <label className="block">
      <span className="mb-2 block text-sm font-semibold text-ink">{label}</span>
      <select className="w-full rounded-xl border border-line bg-surface px-4 py-3 text-sm text-ink outline-none transition focus:border-brand-soft focus:ring-4 focus:ring-brand-pale">
        {options.map((option) => <option key={option}>{option}</option>)}
      </select>
    </label>
  );
}

function AuthPage({ page, setPage }: { page: "student-auth" | "professor-auth" | "register" | "professor-register"; setPage: (page: Page) => void }) {
  const [role, setRole] = useState<"student" | "faculty">(page === "professor-auth" || page === "professor-register" ? "faculty" : "student");
  const mode = page === "register" || page === "professor-register" ? "register" : "login";
  const [submitted, setSubmitted] = useState(false);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    setSubmitted(true);
  };
  return (
    <main className="grid min-h-auth lg:grid-cols-auth">
      <section className="relative hidden overflow-hidden bg-brand-deep p-12 text-white lg:flex lg:flex-col lg:justify-between">
        <div className="auth-grid absolute inset-0 opacity-30" />
        <div className="relative"><Brand /></div>
        <div className="relative max-w-lg">
          <div className="mb-6 grid size-14 place-items-center rounded-2xl bg-white-faint text-gold"><Icon name="shield" className="size-7" /></div>
          <div className="font-display text-4xl font-bold leading-tight">A simpler way to stay present.</div>
          <div className="mt-5 text-base leading-7 text-white-muted">Secure classroom attendance, transparent records, and meaningful insights—all in one place.</div>
          <div className="mt-10 flex items-center gap-4 border-t border-white-faint pt-6">
            <div className="flex -space-x-2">
              {["AM", "RK", "PS"].map((initials) => <span key={initials} className="grid size-9 place-items-center rounded-full border-2 border-brand-deep bg-gold-soft text-xs font-bold text-brand-deep">{initials}</span>)}
            </div>
            <div className="text-sm text-white-muted"><strong className="text-white">2,400+</strong> students already connected</div>
          </div>
        </div>
        <div className="relative text-xs text-white-dim">Maulana Azad National Institute of Technology, Bhopal</div>
      </section>
      <section className="flex items-center justify-center bg-canvas px-5 py-12">
        <div className="w-full max-w-auth">
          <Eyebrow>{mode === "login" ? "Welcome back" : "Join the portal"}</Eyebrow>
          <Title size="page">{mode === "login" ? `Sign in as ${role === "faculty" ? "professor" : "student"}` : `Create your ${role === "faculty" ? "professor" : "student"} account`}</Title>
          <div className="mt-3 text-sm leading-6 text-muted">
            {mode === "login" ? "Use your institutional credentials to continue." : "Register with your official MANIT information."}
          </div>

          <div className="mt-8 grid grid-cols-2 rounded-xl bg-soft p-1">
            {(["student", "faculty"] as const).map((item) => (
              <Button key={item} variant="ghost" className={role === item ? "bg-surface text-ink shadow-sm" : ""} onClick={() => { if (mode === "register") { setRole(item); setSubmitted(false); } else { setPage(item === "student" ? "student-auth" : "professor-auth"); } }}>
                <Icon name={item === "student" ? "user" : "book"} className="size-4" /> {item === "student" ? "Student" : "Professor"}
              </Button>
            ))}
          </div>

          {submitted ? (
            <div className="mt-7 rounded-2xl border border-success bg-success-soft p-6">
              <div className="flex gap-4">
                <div className="grid size-10 shrink-0 place-items-center rounded-full bg-success text-white"><Icon name="check" className="size-5" /></div>
                <div><Title size="card">{mode === "login" ? "Welcome to the portal" : "Registration preview complete"}</Title><div className="mt-1 text-sm leading-6 text-muted">This is a UI preview. Account verification and sign-in require a connected authentication service.</div></div>
              </div>
              <Button className="mt-5 w-full" onClick={() => setPage(role === "student" ? "student" : "faculty")}>Continue to dashboard <Icon name="arrow" className="size-4" /></Button>
            </div>
          ) : (
            <form className="mt-7 space-y-5" onSubmit={submit}>
              {mode === "register" && <Field label={role === "student" ? "Full name" : "Full name with title"} placeholder={role === "student" ? "Your full name" : "e.g. Dr. Ananya Mehta"} />}
              {mode === "register" && role === "student" && <Field label="MANIT scholar number" placeholder="e.g. 2611C011045" helper="Format: 2611X011YYY, where X is your branch code." />}
              <Field label={role === "student" ? (mode === "login" ? "Scholar number or email" : "Student email") : "Faculty email"} placeholder={role === "student" ? (mode === "login" ? "e.g. 2611C011045" : "name@student.manit.ac.in") : "name@manit.ac.in"} type={role === "faculty" || mode === "register" ? "email" : "text"} />
              {mode === "register" && <SelectField label="Department" options={["Computer Science & Engineering", "Information Technology", "Electronics & Communication", "Electrical Engineering", "Mechanical Engineering", "Civil Engineering"]} />}
              <Field label={mode === "login" ? "Password" : "Choose password"} placeholder={mode === "login" ? "Enter your password" : "Create a secure password"} type="password" helper={mode === "register" && role === "student" ? "You can also use your scholar number as your initial password." : undefined} />
              {mode === "register" && <Field label="Confirm password" placeholder="Enter your password again" type="password" />}
              {mode === "login" && (
                <div className="flex items-center justify-between text-sm">
                  <label className="flex items-center gap-2 text-muted"><input type="checkbox" className="size-4 rounded border-line accent-brand" /> Remember me</label>
                  <Button variant="ghost" className="p-0 text-brand hover:text-brand-strong" onClick={() => setPage("password")}>Forgot password?</Button>
                </div>
              )}
              <Button type="submit" className="w-full py-3">{mode === "login" ? "Sign in" : `Register as ${role === "faculty" ? "professor" : "student"}`} <Icon name="arrow" className="size-4" /></Button>
            </form>
          )}
          <div className="mt-7 border-t border-line pt-6 text-center text-sm text-muted">
            {mode === "login" ? "New to the portal? " : "Already registered? "}
            <Button variant="ghost" className="p-0 text-brand hover:text-brand-strong" onClick={() => setPage(mode === "login" ? role === "student" ? "register" : "professor-register" : role === "student" ? "student-auth" : "professor-auth")}>
              {mode === "login" ? "Create an account" : "Sign in instead"}
            </Button>
          </div>
        </div>
      </section>
    </main>
  );
}

function PasswordPage({ setPage }: { setPage: (page: Page) => void }) {
  const [saved, setSaved] = useState(false);
  return (
    <main className="mx-auto flex min-h-content max-w-layout items-center justify-center px-5 py-12 lg:px-8">
      <div className="grid w-full max-w-password overflow-hidden rounded-3xl border border-line bg-surface shadow-preview md:grid-cols-password">
        <div className="bg-brand-deep p-8 text-white md:p-10">
          <div className="grid size-12 place-items-center rounded-xl bg-white-faint text-gold"><Icon name="lock" /></div>
          <div className="mt-7 font-display text-2xl font-bold">Keep your account secure</div>
          <div className="mt-3 text-sm leading-6 text-white-muted">Replace your initial scholar-number password with a private password you’ll remember.</div>
          <div className="mt-8 space-y-4">
            {["At least 8 characters", "One number or symbol", "Different from scholar number"].map((item) => (
              <div key={item} className="flex items-center gap-3 text-sm text-white-muted"><span className="grid size-5 place-items-center rounded-full bg-white-faint text-gold"><Icon name="check" className="size-3" /></span>{item}</div>
            ))}
          </div>
        </div>
        <div className="p-7 md:p-10">
          <Eyebrow>Student profile</Eyebrow>
          <Title size="page">Change password</Title>
          {saved ? (
            <div className="mt-8 rounded-2xl border border-success bg-success-soft p-6 text-center">
              <div className="mx-auto grid size-11 place-items-center rounded-full bg-success text-white"><Icon name="check" /></div>
              <div className="mt-4 font-semibold text-ink">Password updated</div>
              <div className="mt-1 text-sm text-muted">Your new password is ready to use.</div>
              <Button className="mt-5" onClick={() => setPage("student-auth")}>Return to sign in</Button>
            </div>
          ) : (
            <form className="mt-7 space-y-5" onSubmit={(event) => { event.preventDefault(); setSaved(true); }}>
              <Field label="Current password" placeholder="Enter current password" type="password" />
              <Field label="New password" placeholder="Create a strong password" type="password" helper="Use 8 or more characters with a mix of letters and numbers." />
              <Field label="Confirm new password" placeholder="Enter the new password again" type="password" />
              <div className="flex flex-col-reverse gap-3 pt-2 sm:flex-row sm:justify-end">
                <Button variant="secondary" onClick={() => setPage("student-auth")}>Cancel</Button>
                <Button type="submit">Save new password</Button>
              </div>
            </form>
          )}
        </div>
      </div>
    </main>
  );
}

function MetricCard({ label, value, detail, icon, tone = "brand" }: { label: string; value: string; detail: string; icon: IconName; tone?: "brand" | "success" | "gold" | "danger" }) {
  const tones = {
    brand: "bg-brand-pale text-brand",
    success: "bg-success-soft text-success",
    gold: "bg-gold-soft text-gold-strong",
    danger: "bg-danger-soft text-danger",
  };
  return (
    <div className="rounded-2xl border border-line bg-surface p-5 shadow-card">
      <div className="flex items-start justify-between">
        <div><div className="text-sm font-medium text-muted">{label}</div><div className="mt-2 text-3xl font-bold tracking-tight text-ink">{value}</div><div className="mt-1 text-xs text-muted">{detail}</div></div>
        <div className={`grid size-10 place-items-center rounded-xl ${tones[tone]}`}><Icon name={icon} className="size-5" /></div>
      </div>
    </div>
  );
}

const roster = [
  { roll: "045", scholar: "2611C011045", name: "Aarav Malhotra", status: "Present", time: "10:02 AM" },
  { roll: "034", scholar: "2611C011034", name: "Meera Nair", status: "Present", time: "10:03 AM" },
  { roll: "028", scholar: "2611C011028", name: "Rohan Verma", status: "Absent", time: "—" },
  { roll: "019", scholar: "2611C011019", name: "Kavya Iyer", status: "Present", time: "10:04 AM" },
];

function FacultyPage({ setPage }: { setPage: (page: Page) => void }) {
  const [active, setActive] = useState(false);
  const [wifiOpen, setWifiOpen] = useState(false);
  return (
    <main className="min-h-content bg-canvas">
      <section className="border-b border-line bg-surface">
        <div className="mx-auto flex max-w-layout flex-col gap-6 px-5 py-9 md:flex-row md:items-end md:justify-between lg:px-8">
          <div><Eyebrow>Professor workspace</Eyebrow><Title size="page">Good morning, Dr. Mehta</Title><div className="mt-2 text-sm text-muted">MANIT Bhopal · Academic year 2026</div></div>
          <div className="flex flex-wrap gap-3">
            <Button variant="secondary" onClick={() => setWifiOpen(true)}><Icon name="wifi" className="size-4" /> Wi-Fi settings</Button>
            <Button variant="secondary" onClick={() => setPage("history")}><Icon name="history" className="size-4" /> Past sessions</Button>
          </div>
        </div>
      </section>

      <div className="mx-auto max-w-layout px-5 py-8 lg:px-8">
        <div className="grid gap-5 lg:grid-cols-faculty">
          <div className="rounded-2xl border border-line bg-surface p-6 shadow-card">
            <div className="flex items-center gap-3"><div className="grid size-10 place-items-center rounded-xl bg-brand-pale text-brand"><Icon name="settings" className="size-5" /></div><div><Title size="card">Class session setup</Title><div className="text-xs text-muted">Configure and launch a new attendance window</div></div></div>
            <div className="mt-6 grid gap-4 sm:grid-cols-2">
              <SelectField label="Subject / course" options={["CS-301 · Operating Systems", "CS-204 · Data Structures", "CS-305 · Database Systems"]} />
              <SelectField label="Lecture room" options={["NTB-201", "NTB-305", "CSE Lab 2"]} />
            </div>
            <div className="mt-5 flex items-center gap-3 rounded-xl bg-soft p-4 text-sm text-muted"><Icon name="clock" className="size-5 text-brand" /><span>The QR code remains active for <strong className="text-ink">60 seconds</strong> after generation.</span></div>
            <Button className="mt-5 w-full py-3" onClick={() => setActive(true)}><Icon name="qr" className="size-4" /> {active ? "Generate a new code" : "Generate dynamic QR code"}</Button>
          </div>

          <div className={`rounded-2xl border p-6 shadow-card ${active ? "border-brand-soft bg-brand-deep text-white" : "border-line bg-surface"}`}>
            <div className="flex items-start justify-between">
              <div><div className={`text-xs font-bold uppercase tracking-wider ${active ? "text-white-dim" : "text-muted"}`}>Projected QR code</div><div className={`mt-1 font-semibold ${active ? "text-white" : "text-ink"}`}>{active ? "CS-301 · Operating Systems" : "No active session"}</div></div>
              <span className={`rounded-full px-3 py-1 text-xs font-bold ${active ? "bg-success text-white" : "bg-soft text-muted"}`}>{active ? "Active" : "Waiting"}</span>
            </div>
            {active ? (
              <div className="mt-5 grid items-center gap-5 sm:grid-cols-preview">
                <div className="grid aspect-square place-items-center rounded-2xl bg-white p-4 text-brand-deep"><div className="qr-pattern size-full rounded-lg" /></div>
                <div>
                  <div className="text-xs text-white-muted">Session code</div><div className="mt-1 font-mono text-xl font-bold tracking-wider">OS-8F21</div>
                  <div className="mt-6 text-xs text-white-muted">Expires in</div><div className="mt-1 font-display text-3xl font-bold text-gold">00:48</div>
                  <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-white-faint"><div className="h-full w-4/5 rounded-full bg-gold" /></div>
                </div>
              </div>
            ) : (
              <div className="mt-7 flex flex-col items-center rounded-2xl border border-dashed border-line bg-soft px-6 py-9 text-center">
                <div className="grid size-12 place-items-center rounded-xl bg-surface text-muted"><Icon name="qr" /></div>
                <div className="mt-4 text-sm font-semibold text-ink">Ready for your next lecture</div><div className="mt-1 max-w-xs text-xs leading-5 text-muted">Choose a course and generate a secure, one-minute attendance code.</div>
              </div>
            )}
          </div>
        </div>

        <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <MetricCard label="Enrolled" value="60" detail="Current course roster" icon="users" />
          <MetricCard label="Present" value={active ? "47" : "0"} detail={active ? "Updated moments ago" : "Session not started"} icon="check" tone="success" />
          <MetricCard label="Absent" value={active ? "13" : "0"} detail={active ? "Awaiting check-in" : "Session not started"} icon="clock" tone="danger" />
          <MetricCard label="Turnout" value={active ? "78%" : "—"} detail="Target attendance 75%" icon="trend" tone="gold" />
        </div>

        <div className="mt-6 overflow-hidden rounded-2xl border border-line bg-surface shadow-card">
          <div className="flex flex-col gap-4 border-b border-line p-5 sm:flex-row sm:items-center sm:justify-between">
            <div><Title size="card">Real-time attendance roster</Title><div className="mt-1 text-xs text-muted">Updates automatically as students check in</div></div>
            <div className="flex flex-wrap gap-2"><Button variant="secondary" className="px-3 py-2"><Icon name="download" className="size-4" /> Export CSV</Button><Button variant="secondary" className="px-3 py-2"><Icon name="search" className="size-4" /> Search</Button></div>
          </div>
          <div className="px-5 pt-3 text-xs text-muted sm:hidden">Swipe sideways to see the full roster</div>
          <div className="overflow-x-auto" role="region" aria-label="Attendance roster, scroll horizontally to view all columns" tabIndex={0}>
            <table className="w-full min-w-table text-left text-sm">
              <thead className="bg-soft text-xs font-bold uppercase tracking-wider text-muted"><tr><th className="px-5 py-3.5">Roll no.</th><th className="px-5 py-3.5">Scholar number</th><th className="px-5 py-3.5">Student</th><th className="px-5 py-3.5">Live status</th><th className="px-5 py-3.5">Scan time</th></tr></thead>
              <tbody className="divide-y divide-line">
                {roster.map((student) => <tr key={student.scholar} className="hover:bg-soft"><td className="px-5 py-4 font-semibold text-ink">{student.roll}</td><td className="px-5 py-4 font-mono text-xs text-muted">{student.scholar}</td><td className="px-5 py-4 font-medium text-ink">{student.name}</td><td className="px-5 py-4"><span className={`rounded-full px-2.5 py-1 text-xs font-bold ${active && student.status === "Present" ? "bg-success-soft text-success" : "bg-danger-soft text-danger"}`}>{active ? student.status : "Absent"}</span></td><td className="px-5 py-4 text-muted">{active ? student.time : "—"}</td></tr>)}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {wifiOpen && (
        <div className="fixed inset-0 z-50 grid place-items-center overflow-y-auto bg-overlay p-4 sm:p-5">
          <div className="my-auto w-full max-w-modal rounded-3xl border border-line bg-surface p-5 shadow-preview sm:p-7">
            <div className="flex items-start justify-between"><div><Eyebrow>Network security</Eyebrow><Title size="page">Classroom Wi-Fi</Title></div><Button variant="icon" className="size-10 p-0" onClick={() => setWifiOpen(false)}><Icon name="x" /></Button></div>
            <div className="mt-3 text-sm leading-6 text-muted">Only devices connected to this network and allowed IP range can access attendance.</div>
            <div className="mt-6 space-y-5"><Field label="Wi-Fi network name (SSID)" placeholder="MANIT-CSE-SECURE" /><Field label="Wi-Fi password" placeholder="Enter network password" type="password" /><Field label="Allowed subnet (CIDR)" placeholder="192.168.1.0/24" helper="Leave blank to automatically use the active LAN subnet." /></div>
            <div className="mt-6 break-all rounded-xl bg-brand-pale p-4 text-sm text-brand"><strong>Student access URL:</strong> http://192.168.1.12:5001</div>
            <div className="mt-6 flex flex-col-reverse gap-3 sm:flex-row sm:justify-between"><Button variant="ghost" onClick={() => { setWifiOpen(false); setPage("wifi"); }}>Preview blocked state</Button><div className="flex flex-wrap justify-end gap-3"><Button variant="secondary" onClick={() => setWifiOpen(false)}>Cancel</Button><Button onClick={() => setWifiOpen(false)}>Save settings</Button></div></div>
          </div>
        </div>
      )}
    </main>
  );
}

const subjects = [
  { code: "CS-301", name: "Operating Systems", percent: 88, attended: 22, total: 25, tone: "bg-success" },
  { code: "CS-204", name: "Data Structures", percent: 78, attended: 18, total: 23, tone: "bg-brand" },
  { code: "CS-305", name: "Database Systems", percent: 72, attended: 18, total: 25, tone: "bg-danger" },
];

function StudentPage({ setPage }: { setPage: (page: Page) => void }) {
  const [checkedIn, setCheckedIn] = useState(false);
  return (
    <main className="min-h-content">
      <section className="border-b border-line bg-surface">
        <div className="mx-auto flex max-w-layout flex-col gap-5 px-5 py-9 sm:flex-row sm:items-center sm:justify-between lg:px-8">
          <div className="flex items-center gap-4"><div className="grid size-14 place-items-center rounded-2xl bg-brand-pale text-lg font-bold text-brand">AM</div><div><div className="mb-1 inline-flex items-center gap-1.5 text-xs font-bold text-success"><Icon name="check" className="size-3" /> Verified student</div><Title size="page">Aarav Malhotra</Title><div className="mt-1 text-sm text-muted">2611C011045 · CSE · Roll no. 045</div></div></div>
          <Button variant="secondary" onClick={() => setPage("password")}><Icon name="lock" className="size-4" /> Change password</Button>
        </div>
      </section>

      <div className="mx-auto max-w-layout px-5 py-8 lg:px-8">
        <div className="grid gap-6 lg:grid-cols-student">
          <div className="min-w-0 rounded-2xl border border-line bg-surface p-5 shadow-card sm:p-6">
            <div className="flex flex-wrap items-start justify-between gap-3"><div><Eyebrow>Overall attendance</Eyebrow><Title size="card">Semester overview</Title></div><span className="rounded-full bg-success-soft px-3 py-1 text-xs font-bold text-success">Exam eligible</span></div>
            <div className="mt-7 flex flex-col items-center gap-8 sm:flex-row">
              <div className="attendance-ring grid size-40 shrink-0 place-items-center rounded-full"><div className="grid size-28 place-items-center rounded-full bg-surface text-center"><div><div className="text-3xl font-bold text-ink">82%</div><div className="text-xs text-muted">attendance</div></div></div></div>
              <div className="grid flex-1 grid-cols-2 gap-3">
                <div className="rounded-xl bg-soft p-4"><div className="text-xs text-muted">Classes held</div><div className="mt-1 text-xl font-bold text-ink">73</div></div>
                <div className="rounded-xl bg-success-soft p-4"><div className="text-xs text-success">Attended</div><div className="mt-1 text-xl font-bold text-ink">60</div></div>
                <div className="rounded-xl bg-danger-soft p-4"><div className="text-xs text-danger">Missed</div><div className="mt-1 text-xl font-bold text-ink">13</div></div>
                <div className="rounded-xl bg-gold-soft p-4"><div className="text-xs text-gold-strong">Minimum</div><div className="mt-1 text-xl font-bold text-ink">75%</div></div>
              </div>
            </div>
          </div>

          <div className="min-w-0 rounded-2xl border border-line bg-brand-deep p-5 text-white shadow-card sm:p-6">
            <div className="flex items-start justify-between gap-3"><div className="min-w-0"><div className="text-xs font-bold uppercase tracking-wider text-white-dim">Quick check-in</div><div className="mt-1 text-lg font-bold">Scan attendance code</div></div><div className="grid size-10 shrink-0 place-items-center rounded-xl bg-white-faint text-gold"><Icon name="camera" /></div></div>
            {checkedIn ? (
              <div className="mt-7 rounded-2xl bg-white-faint p-6 text-center"><div className="mx-auto grid size-11 place-items-center rounded-full bg-success text-white"><Icon name="check" /></div><div className="mt-3 font-bold">Attendance marked</div><div className="mt-1 text-xs text-white-muted">CS-301 · Checked in at 10:02 AM</div></div>
            ) : (
              <>
                <div className="mt-6 rounded-2xl border border-dashed border-white-soft p-6 text-center"><Icon name="qr" className="mx-auto size-8 text-gold" /><div className="mt-3 text-sm font-semibold">Camera scanner ready</div><div className="mt-1 text-xs text-white-muted">1-minute active window</div></div>
                <div className="my-5 flex items-center gap-3 text-xs text-white-dim"><span className="h-px flex-1 bg-white-faint" />OR ENTER CODE<span className="h-px flex-1 bg-white-faint" /></div>
                <div className="flex gap-2"><input className="min-w-0 flex-1 rounded-xl border border-white-faint bg-white-faint px-4 py-3 font-mono text-sm font-bold uppercase tracking-widest text-white outline-none placeholder:text-white-dim focus:border-gold" placeholder="BR2601" maxLength={6} /><Button className="bg-gold text-brand-deep hover:bg-gold-soft" onClick={() => setCheckedIn(true)}>Mark</Button></div>
              </>
            )}
          </div>
        </div>

        <div className="mt-6">
          <div className="mb-4 flex items-end justify-between"><div><Title size="card">Your enrolled subjects</Title><div className="mt-1 text-sm text-muted">Subject-level attendance and exam eligibility</div></div><span className="text-xs font-semibold text-muted">3 subjects</span></div>
          <div className="grid gap-4 md:grid-cols-3">
            {subjects.map((subject) => (
              <div key={subject.code} className="rounded-2xl border border-line bg-surface p-5 shadow-card">
                <div className="flex items-start justify-between"><span className="rounded-lg bg-brand-pale px-2.5 py-1 font-mono text-xs font-bold text-brand">{subject.code}</span><span className={`rounded-full px-2.5 py-1 text-xs font-bold ${subject.percent >= 75 ? "bg-success-soft text-success" : "bg-danger-soft text-danger"}`}>{subject.percent >= 75 ? "Eligible" : "Shortage"}</span></div>
                <div className="mt-4 font-semibold text-ink">{subject.name}</div><div className="mt-4 flex items-end justify-between"><div className="text-3xl font-bold text-ink">{subject.percent}%</div><div className="text-xs text-muted">{subject.attended} / {subject.total} attended</div></div>
                <div className="mt-3 h-2 overflow-hidden rounded-full bg-soft"><div className={`h-full rounded-full ${subject.tone}`} style={{ width: `${subject.percent}%` }} /></div>
              </div>
            ))}
          </div>
        </div>

        <div className="mt-6 overflow-hidden rounded-2xl border border-line bg-surface shadow-card">
          <div className="border-b border-line p-5"><Title size="card">Recent check-ins</Title><div className="mt-1 text-xs text-muted">Your latest verified attendance records</div></div>
          <div className="divide-y divide-line">
            {[["18 Feb 2026 · 10:02 AM", "CS-301 · Operating Systems", "OS-8F21"], ["17 Feb 2026 · 02:03 PM", "CS-204 · Data Structures", "DS-4K92"], ["16 Feb 2026 · 11:01 AM", "CS-305 · Database Systems", "DB-7M14"]].map((log) => (
              <div key={log[2]} className="grid gap-2 px-5 py-4 text-sm sm:grid-cols-log sm:items-center"><div className="text-muted">{log[0]}</div><div className="font-medium text-ink">{log[1]}</div><div className="font-mono text-xs text-muted">{log[2]}</div><span className="w-fit rounded-full bg-success-soft px-2.5 py-1 text-xs font-bold text-success">Present</span></div>
            ))}
          </div>
        </div>
      </div>
    </main>
  );
}

function WifiBlockedPage({ setPage }: { setPage: (page: Page) => void }) {
  const [retried, setRetried] = useState(false);
  return (
    <main className="relative grid min-h-dvh place-items-center overflow-hidden bg-brand-deep px-5 py-12">
      <div className="auth-grid absolute inset-0 opacity-40" />
      <div className="relative w-full max-w-blocked rounded-3xl border border-white-faint bg-surface p-7 shadow-preview sm:p-10">
        <div className="mx-auto grid size-16 place-items-center rounded-2xl bg-gold-soft text-gold-strong"><Icon name="wifi" className="size-8" /></div>
        <div className="mt-6 text-center"><Eyebrow>Security restriction</Eyebrow><Title size="page">Classroom Wi-Fi required</Title><div className="mx-auto mt-3 max-w-md text-sm leading-6 text-muted">This attendance portal is locked to the classroom network to prevent remote proxy attendance.</div></div>
        <div className="mt-7 rounded-2xl border border-line bg-soft p-5">
          <div className="text-xs font-bold uppercase tracking-wider text-muted">Required connection</div>
          <div className="mt-4 space-y-3 text-sm">
            <div className="flex flex-wrap justify-between gap-2"><span className="text-muted">Wi-Fi name</span><strong className="text-right text-ink">MANIT-CSE-SECURE</strong></div>
            <div className="flex flex-wrap justify-between gap-2"><span className="text-muted">Allowed range</span><strong className="font-mono text-right text-ink">192.168.1.0/24</strong></div>
            <div className="h-px bg-line" />
            <div className="flex flex-wrap justify-between gap-2"><span className="text-muted">Detected IP</span><strong className="font-mono text-right text-danger">10.0.0.24 · Unauthorized</strong></div>
          </div>
        </div>
        {retried && <div className="mt-4 rounded-xl bg-danger-soft px-4 py-3 text-center text-sm font-medium text-danger">Still outside the approved network. Connect to classroom Wi-Fi and try again.</div>}
        <Button className="mt-6 w-full py-3" onClick={() => setRetried(true)}><Icon name="wifi" className="size-4" /> Retry connection</Button>
        <Button variant="ghost" className="mt-2 w-full" onClick={() => setPage("home")}>Return to home</Button>
      </div>
    </main>
  );
}

function Footer() {
  return (
    <footer className="border-t border-line bg-surface">
      <div className="mx-auto flex max-w-layout flex-col gap-3 px-5 py-6 text-xs text-muted sm:flex-row sm:items-center sm:justify-between lg:px-8">
        <div>© 2026 MANIT Bhopal</div>
        <div className="flex flex-wrap gap-5"><span>Privacy</span><span>Support</span><span>Accessibility</span></div>
      </div>
    </footer>
  );
}

export default function App({ initialPage = "home" }: { initialPage?: Page }) {
  const [page, setPage] = useState<Page>(initialPage);
  const [dark, setDark] = useState(false);
  const navigate = (next: Page) => {
    setPage(next);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };
  return (
    <div className={dark ? "dark" : ""}>
      <div className="min-h-screen bg-canvas text-ink">
        {page !== "wifi" && <Header page={page} setPage={navigate} dark={dark} setDark={setDark} />}
        {page === "home" && <HomePage setPage={navigate} />}
        {page === "history" && <HistoryPage setPage={navigate} />}
        {(page === "student-auth" || page === "professor-auth" || page === "register" || page === "professor-register") && <AuthPage key={page} page={page} setPage={navigate} />}
        {page === "password" && <PasswordPage setPage={navigate} />}
        {page === "faculty" && <FacultyPage setPage={navigate} />}
        {page === "student" && <StudentPage setPage={navigate} />}
        {page === "wifi" && <WifiBlockedPage setPage={navigate} />}
        {page !== "student-auth" && page !== "professor-auth" && page !== "register" && page !== "professor-register" && page !== "wifi" && <Footer />}
      </div>
    </div>
  );
}
