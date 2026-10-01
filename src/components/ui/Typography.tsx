import React, { ReactNode } from 'react';

export function Eyebrow({ children }: { children: ReactNode }) {
  return <div className="mb-3 text-xs font-bold uppercase tracking-widest text-brand">{children}</div>;
}

export function Title({
  children,
  size = 'page',
}: {
  children: ReactNode;
  size?: 'hero' | 'page' | 'card';
}) {
  const sizes = {
    hero: 'text-4xl leading-tight md:text-5xl lg:text-6xl',
    page: 'text-3xl leading-tight md:text-4xl',
    card: 'text-lg leading-snug',
  };
  return <div className={`font-display font-bold tracking-tight text-ink ${sizes[size]}`}>{children}</div>;
}
