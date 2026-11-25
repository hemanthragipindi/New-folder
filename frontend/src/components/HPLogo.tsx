import React from 'react';

interface HPLogoProps {
  className?: string;
  size?: 'sm' | 'md' | 'lg';
}

export const HPLogo: React.FC<HPLogoProps> = ({ className = '', size = 'md' }) => {
  const dimensionClass = {
    sm: 'w-7 h-7 text-xs',
    md: 'w-9 h-9 text-sm',
    lg: 'w-12 h-12 text-base',
  }[size];

  return (
    <div
      className={`relative inline-flex items-center justify-center rounded-xl bg-gradient-to-br from-slate-900 via-slate-950 to-cyan-950 border border-cyan-500/30 shadow-[0_0_15px_rgba(0,240,255,0.15)] select-none group-hover:border-cyan-400/60 transition-colors ${dimensionClass} ${className}`}
      title="HEVIKA Monogram"
    >
      {/* Precision grid overlay */}
      <div className="absolute inset-0 rounded-xl bg-[radial-gradient(#00f0ff_1px,transparent_1px)] [background-size:6px_6px] opacity-20 pointer-events-none" />

      {/* Modern typographic monogram */}
      <span className="font-mono font-bold tracking-tighter text-transparent bg-clip-text bg-gradient-to-r from-cyan-400 via-sky-200 to-blue-400">
        HP
      </span>

      {/* Corner precision accents */}
      <span className="absolute top-1 left-1 w-1 h-1 bg-cyan-400/60 rounded-full" />
      <span className="absolute bottom-1 right-1 w-1 h-1 bg-blue-500/60 rounded-full" />
    </div>
  );
};
