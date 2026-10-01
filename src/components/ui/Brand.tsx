import React from 'react';

export function Brand() {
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
export default Brand;
