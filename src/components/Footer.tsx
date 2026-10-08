import React from 'react';
import { Link } from 'react-router-dom';

export function Footer() {
  return (
    <footer className="border-t border-line bg-surface">
      <div className="mx-auto flex max-w-layout flex-col gap-3 px-5 py-6 text-xs text-muted sm:flex-row sm:items-center sm:justify-between lg:px-8">
        <div>© 2026 Maulana Azad National Institute of Technology (MANIT) Bhopal</div>
        <div className="flex flex-wrap gap-5">
          <Link to="/terms" className="hover:text-brand">Terms &amp; Conditions</Link>
          <span>Smart Wi-Fi Presence Verification</span>
          <span>Dean Academic Affairs</span>
        </div>
      </div>
    </footer>
  );
}
export default Footer;
