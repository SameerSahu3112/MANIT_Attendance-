import React from 'react';
import { Icon, IconName } from './Icon';

interface MetricCardProps {
  label: string;
  value: string | number;
  detail: string;
  icon: IconName;
  tone?: 'brand' | 'success' | 'gold' | 'danger';
}

export function MetricCard({ label, value, detail, icon, tone = 'brand' }: MetricCardProps) {
  const tones = {
    brand: 'bg-brand-pale text-brand',
    success: 'bg-success-soft text-success',
    gold: 'bg-gold-soft text-gold-strong',
    danger: 'bg-danger-soft text-danger',
  };
  return (
    <div className="rounded-2xl border border-line bg-surface p-5 shadow-card">
      <div className="flex items-start justify-between">
        <div>
          <div className="text-sm font-medium text-muted">{label}</div>
          <div className="mt-2 text-3xl font-bold tracking-tight text-ink">{value}</div>
          <div className="mt-1 text-xs text-muted">{detail}</div>
        </div>
        <div className={`grid size-10 place-items-center rounded-xl ${tones[tone]}`}>
          <Icon name={icon} className="size-5" />
        </div>
      </div>
    </div>
  );
}
export default MetricCard;
