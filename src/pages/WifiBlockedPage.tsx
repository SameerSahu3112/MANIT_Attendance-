import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { Title, Eyebrow } from '@/components/ui/Typography';
import { Button } from '@/components/ui/Button';
import { Icon } from '@/components/ui/Icon';
import { api } from '@/api/client';

export function WifiBlockedPage() {
  const [retried, setRetried] = useState(false);
  const [checking, setChecking] = useState(false);
  const [networkInfo, setNetworkInfo] = useState<{
    detected_ip?: string;
    forwarded_for?: string;
    allowed?: boolean;
    reason?: string;
    wifi_ssid?: string;
    configured_network?: string;
  }>({
    detected_ip: 'Detecting...',
    wifi_ssid: 'MANIT Campus Wi-Fi',
    configured_network: '202.89.79.0-202.89.79.254',
    allowed: false,
  });

  const checkConnection = async () => {
    setChecking(true);
    try {
      const data = await api.get('/debug-wifi');
      setNetworkInfo({
        detected_ip: data.detected_ip,
        forwarded_for: data.forwarded_for,
        allowed: data.allowed,
        reason: data.reason,
        wifi_ssid: data.config?.wifi_ssid || 'MANIT Campus Wi-Fi',
        configured_network:
          data.config?.allowed_ip_or_subnet ||
          data.effective_network ||
          '202.89.79.0-202.89.79.254',
      });
      setRetried(true);
    } catch {
      setRetried(true);
    } finally {
      setChecking(false);
    }
  };

  useEffect(() => {
    checkConnection();
  }, []);

  return (
    <main className="relative grid min-h-dvh place-items-center overflow-hidden bg-brand-deep px-5 py-12">
      <div className="auth-grid absolute inset-0 opacity-40" />
      <div className="relative w-full max-w-blocked rounded-3xl border border-white-faint bg-surface p-7 shadow-preview sm:p-10">
        <div className="mx-auto grid size-16 place-items-center rounded-2xl bg-gold-soft text-gold-strong">
          <Icon name="wifi" className="size-8" />
        </div>

        <div className="mt-6 text-center">
          <Eyebrow>Classroom Access Restriction</Eyebrow>
          <Title size="page">Classroom Wi-Fi Required</Title>
          <div className="mx-auto mt-3 max-w-md text-sm leading-6 text-muted">
            Attendance marking is strictly restricted to the college Wi-Fi network and classroom subnet to guarantee physical presence and eliminate remote proxies.
          </div>
        </div>

        <div className="mt-7 rounded-2xl border border-line bg-soft p-5">
          <div className="text-xs font-bold uppercase tracking-wider text-muted">Required Connection</div>
          <div className="mt-4 space-y-3 text-sm">
            <div className="flex flex-wrap justify-between gap-2">
              <span className="text-muted">Wi-Fi Network (SSID)</span>
              <strong className="text-right text-ink">{networkInfo.wifi_ssid}</strong>
            </div>
            <div className="flex flex-wrap justify-between gap-2">
              <span className="text-muted">Allowed Subnet Range</span>
              <strong className="font-mono text-right text-ink">{networkInfo.configured_network}</strong>
            </div>
            <div className="h-px bg-line" />
            <div className="flex flex-wrap justify-between gap-2">
              <span className="text-muted">Detected Client IP</span>
              <strong
                className={`font-mono text-right ${
                  networkInfo.allowed ? 'text-success' : 'text-danger'
                }`}
              >
                {networkInfo.detected_ip} {networkInfo.allowed ? '(Authorized)' : '(Outside Approved Range)'}
              </strong>
            </div>
            {networkInfo.forwarded_for && (
              <div className="flex flex-wrap justify-between gap-2">
                <span className="text-muted">Proxy IP chain</span>
                <strong className="max-w-full break-all text-right font-mono text-xs text-ink">
                  {networkInfo.forwarded_for}
                </strong>
              </div>
            )}
          </div>
        </div>

        {retried && !networkInfo.allowed && (
          <div className="mt-4 rounded-xl bg-danger-soft px-4 py-3 text-center text-sm font-medium text-danger">
            Still outside the authorized classroom Wi-Fi. Please connect to {networkInfo.wifi_ssid} and click retry.
          </div>
        )}

        {networkInfo.allowed && (
          <div className="mt-4 rounded-xl bg-success-soft px-4 py-3 text-center text-sm font-medium text-success">
            Access Granted! You are connected to the authorized classroom network.
          </div>
        )}

        <Button
          className="mt-6 w-full py-3"
          disabled={checking}
          onClick={checkConnection}
        >
          <Icon name="wifi" className="size-4" /> {checking ? 'Verifying Network...' : 'Retry Connection Check'}
        </Button>

        <Link to="/">
          <Button variant="ghost" className="mt-2 w-full">
            Return to Home
          </Button>
        </Link>
      </div>
    </main>
  );
}
export default WifiBlockedPage;
