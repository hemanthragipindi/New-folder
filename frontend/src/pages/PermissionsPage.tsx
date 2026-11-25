import React from 'react';
import { ShieldCheck } from 'lucide-react';
import { SectionHeader } from '../components/SectionHeader';
import { PlaceholderCard } from '../components/PlaceholderCard';

export const PermissionsPage: React.FC = () => {
  const permissionsList = [
    {
      name: 'Administrator Elevation (UAC)',
      desc: 'Executing commands with Windows administrative privileges',
      status: 'NEVER REQUESTED',
      badge: 'STRICT ZERO ADMIN',
      allowed: false,
    },
    {
      name: 'Microphone & Audio Capture',
      desc: 'Capturing ambient microphone audio stream',
      status: 'DISABLED (Phase 1)',
      badge: 'SAFE',
      allowed: false,
    },
    {
      name: 'Camera & Video Capture',
      desc: 'Accessing webcam or camera devices',
      status: 'DISABLED (Phase 1)',
      badge: 'SAFE',
      allowed: false,
    },
    {
      name: 'Arbitrary Shell Execution',
      desc: 'Executing unvalidated bash/powershell strings',
      status: 'PROHIBITED',
      badge: 'STRICT POLICY',
      allowed: false,
    },
    {
      name: 'Network Inbound Access',
      desc: 'Listening on public network interfaces (0.0.0.0)',
      status: 'RESTRICTED TO LOCALHOST (127.0.0.1)',
      badge: 'LOCAL ONLY',
      allowed: true,
    },
  ];

  return (
    <div className="space-y-6 animate-fadeIn">
      <SectionHeader
        icon={ShieldCheck}
        title="Permissions & Security"
        subtitle="Granular security controls, privilege isolation, and privacy governance"
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          <div className="hevika-glass rounded-2xl p-6 border-slate-800/80">
            <h4 className="text-sm font-semibold text-white mb-4">Security Policy Compliance Matrix</h4>
            <div className="space-y-3">
              {permissionsList.map((perm, idx) => (
                <div
                  key={idx}
                  className="p-4 rounded-xl bg-slate-900/60 border border-slate-800 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs"
                >
                  <div className="space-y-0.5">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-slate-200">{perm.name}</span>
                      <span className="px-2 py-0.2 rounded font-mono text-[10px] bg-cyan-950/80 text-cyan-400 border border-cyan-800/40">
                        {perm.badge}
                      </span>
                    </div>
                    <p className="text-slate-400 text-[11px]">{perm.desc}</p>
                  </div>
                  <span className="font-mono text-[11px] font-semibold text-slate-300">
                    {perm.status}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>

        <div>
          <PlaceholderCard
            moduleName="User-Controlled Security Boundaries"
            plannedPhase="Phase 1 Foundation & Beyond"
            description="HEVIKA AI is engineered from the ground up with the principle of least privilege. Every future capability requires explicit granular user authorization."
            capabilities={[
              'No root / administrator privileges ever needed',
              'Localhost-only binding for all dev and production services',
              'CORS locked exclusively to local frontend origins',
              'Per-command confirmation prompts for automated actions',
            ]}
          />
        </div>
      </div>
    </div>
  );
};
