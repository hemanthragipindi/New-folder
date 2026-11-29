import React from 'react';
import {
  Home,
  MessageSquare,
  Mic,
  Cpu,
  Workflow,
  Zap,
  Gauge,
  AppWindow,
  FolderTree,
  Mail,
  Globe,
  Brain,
  ShieldCheck,
  History,
  Settings,
  ChevronRight,
  Smartphone,
} from 'lucide-react';
import { NavSectionId } from '../types';
import { HPLogo } from './HPLogo';

interface SidebarProps {
  currentSection: NavSectionId;
  onSelectSection: (section: NavSectionId) => void;
  isCollapsed: boolean;
  onToggleCollapse: () => void;
}

interface NavItem {
  id: NavSectionId;
  label: string;
  icon: React.ElementType;
  badge?: string;
}

interface NavGroup {
  groupName: string;
  items: NavItem[];
}

export const Sidebar: React.FC<SidebarProps> = ({
  currentSection,
  onSelectSection,
  isCollapsed,
}) => {
  const navGroups: NavGroup[] = [
    {
      groupName: 'CORE',
      items: [
        { id: 'home', label: 'Home', icon: Home },
        { id: 'chat', label: 'AI Chat', icon: MessageSquare },
        { id: 'voice', label: 'Voice', icon: Mic },
        { id: 'devices', label: 'Devices & Mobile', icon: Smartphone },
      ],
    },
    {
      groupName: 'DESKTOP & AUTOMATION',
      items: [
        { id: 'system', label: 'System', icon: Cpu },
        { id: 'performance', label: 'Performance', icon: Gauge },
        { id: 'workflows', label: 'Workflows', icon: Workflow },
        { id: 'automation', label: 'Quick Actions', icon: Zap },
        { id: 'applications', label: 'Applications', icon: AppWindow },
        { id: 'files', label: 'Files', icon: FolderTree },
        { id: 'email', label: 'Email', icon: Mail },
        { id: 'browser', label: 'Browser', icon: Globe },
      ],
    },
    {
      groupName: 'GOVERNANCE & COGNITION',
      items: [
        { id: 'memory', label: 'Personal Intelligence', icon: Brain },
        { id: 'permissions', label: 'Permissions', icon: ShieldCheck },
        { id: 'activity', label: 'Activity', icon: History },
        { id: 'settings', label: 'Settings', icon: Settings },
      ],
    },
  ];

  return (
    <aside
      className={`relative flex flex-col bg-[#07090e]/95 border-r border-slate-800/80 backdrop-blur-2xl transition-all duration-300 z-30 select-none ${
        isCollapsed ? 'w-20' : 'w-64'
      }`}
    >
      {/* Brand Header */}
      <div className="h-16 flex items-center px-4 border-b border-slate-800/80 gap-3">
        <HPLogo size="md" />
        {!isCollapsed && (
          <div className="flex flex-col min-w-0">
            <div className="flex items-center gap-1.5">
              <span className="font-bold tracking-tight text-white text-base">HEVIKA</span>
              <span className="text-[10px] font-mono px-1.5 py-0.2 bg-cyan-950/80 text-cyan-400 border border-cyan-800/60 rounded">
                AI
              </span>
            </div>
            <span className="text-[11px] text-slate-400 truncate">Desktop Assistant</span>
          </div>
        )}
      </div>

      {/* Navigation Links */}
      <div className="flex-1 overflow-y-auto px-3 py-4 space-y-6">
        {navGroups.map((group) => (
          <div key={group.groupName}>
            {!isCollapsed && (
              <h3 className="px-3 text-[10px] font-mono tracking-wider font-semibold text-slate-500 mb-2">
                {group.groupName}
              </h3>
            )}
            <div className="space-y-1">
              {group.items.map((item) => {
                const Icon = item.icon;
                const isActive = currentSection === item.id;
                return (
                  <button
                    key={item.id}
                    onClick={() => onSelectSection(item.id)}
                    title={isCollapsed ? item.label : undefined}
                    className={`w-full flex items-center gap-3 px-3 py-2 rounded-xl text-sm font-medium transition-all group relative ${
                      isActive
                        ? 'bg-gradient-to-r from-cyan-950/60 to-slate-900 text-cyan-300 border border-cyan-500/30 shadow-glow-subtle'
                        : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900/60 hover:border-slate-800/60 border border-transparent'
                    }`}
                  >
                    {isActive && (
                      <span className="absolute left-0 top-1.5 bottom-1.5 w-1 bg-cyan-400 rounded-r-full shadow-[0_0_8px_#00f0ff]" />
                    )}
                    <Icon
                      className={`w-4 h-4 flex-shrink-0 transition-colors ${
                        isActive ? 'text-cyan-400' : 'text-slate-400 group-hover:text-slate-200'
                      }`}
                    />
                    {!isCollapsed && (
                      <span className="truncate flex-1 text-left">{item.label}</span>
                    )}
                    {!isCollapsed && isActive && (
                      <ChevronRight className="w-3.5 h-3.5 text-cyan-400/80" />
                    )}
                  </button>
                );
              })}
            </div>
          </div>
        ))}
      </div>

      {/* Footer Branding */}
      {!isCollapsed && (
        <div className="p-3 border-t border-slate-800/80 bg-slate-950/40">
          <div className="text-[11px] font-mono text-slate-500 text-center">
            Your Intelligence. Your Control.
          </div>
        </div>
      )}
    </aside>
  );
};
