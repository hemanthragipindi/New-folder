import React, { useState, useEffect } from 'react';
import {
  Brain,
  LayoutDashboard,
  Bookmark,
  User,
  CheckSquare,
  Calendar as CalendarIcon,
  Link2,
  Shield,
  Plus,
  Search,
  Trash2,
  Archive,
  RotateCcw,
  Check,
  X,
  AlertTriangle,
  Clock,
  Sparkles,
  RefreshCw,
  Download,
  CalendarCheck,
  MapPin,
  Sliders,
} from 'lucide-react';
import { SectionHeader } from '../components/SectionHeader';
import { apiService } from '../services/api';
import {
  PersonalOverviewSummary,
  MemoryItem,
  MemoryCategory,
  PersonalProfileData,
  TaskItem,
  TaskPriority,
  CalendarEventItem,
  ConnectedServiceItem,
} from '../types';

type PersonalTab = 'overview' | 'memories' | 'profile' | 'tasks' | 'calendar' | 'integrations' | 'privacy';

export const MemoryPage: React.FC = () => {
  const [activeTab, setActiveTab] = useState<PersonalTab>('overview');
  const [loading, setLoading] = useState(true);
  const [actionMessage, setActionMessage] = useState<{ text: string; type: 'success' | 'error' } | null>(null);

  // Data states
  const [overview, setOverview] = useState<PersonalOverviewSummary | null>(null);
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [memorySearch, setMemorySearch] = useState('');
  const [memoryCategory, setMemoryCategory] = useState<string>('all');
  const [memoryStatus, setMemoryStatus] = useState<string>('active');
  const [newMemoryContent, setNewMemoryContent] = useState('');
  const [newMemoryCategory, setNewMemoryCategory] = useState<MemoryCategory>('personal_facts');

  const [profile, setProfile] = useState<PersonalProfileData | null>(null);
  const [profileForm, setProfileForm] = useState<Partial<PersonalProfileData>>({});

  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [newTaskTitle, setNewTaskTitle] = useState('');
  const [newTaskPriority, setNewTaskPriority] = useState<TaskPriority>('medium');
  const [newTaskDue, setNewTaskDue] = useState('');
  const [taskFilter, setTaskFilter] = useState<'all' | 'todo' | 'completed'>('all');

  const [events, setEvents] = useState<CalendarEventItem[]>([]);
  const [newEventTitle, setNewEventTitle] = useState('');
  const [newEventStart, setNewEventStart] = useState('');
  const [newEventEnd, setNewEventEnd] = useState('');
  const [newEventLocation, setNewEventLocation] = useState('');

  const [services, setServices] = useState<ConnectedServiceItem[]>([]);
  const [connectingService, setConnectingService] = useState<ConnectedServiceItem | null>(null);
  const [connectEmail, setConnectEmail] = useState('');

  const showNotification = (text: string, type: 'success' | 'error' = 'success') => {
    setActionMessage({ text, type });
    setTimeout(() => setActionMessage(null), 4000);
  };

  const loadAllData = async () => {
    try {
      setLoading(true);
      const [ovData, memData, profData, taskData, servData, agData] = await Promise.all([
        apiService.getPersonalOverview().catch(() => null),
        apiService.getMemories().catch(() => []),
        apiService.getProfile().catch(() => null),
        apiService.getTasks().catch(() => []),
        apiService.getConnectedServices().catch(() => []),
        apiService.getUpcomingEvents(7).catch(() => []),
      ]);

      if (ovData) setOverview(ovData);
      setMemories(memData);
      if (profData) {
        setProfile(profData);
        setProfileForm(profData);
      }
      setTasks(taskData);
      setServices(servData);
      setEvents(agData);
    } catch (err) {
      console.error('Error loading personal data:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAllData();
  }, []);

  // ----------------------------------------------------
  // Handlers: Memories
  // ----------------------------------------------------
  const handleCreateMemory = async () => {
    if (!newMemoryContent.trim()) return;
    try {
      await apiService.createMemory({
        category: newMemoryCategory,
        content: newMemoryContent.trim(),
      });
      setNewMemoryContent('');
      showNotification('Memory stored successfully.');
      loadAllData();
    } catch (err: any) {
      showNotification(err.message || 'Failed to save memory', 'error');
    }
  };

  const handleApproveMemory = async (id: string) => {
    try {
      await apiService.approveMemory(id);
      showNotification('Memory approved.');
      loadAllData();
    } catch (err: any) {
      showNotification(err.message, 'error');
    }
  };

  const handleRejectMemory = async (id: string) => {
    try {
      await apiService.rejectMemory(id);
      showNotification('Memory rejected and archived.');
      loadAllData();
    } catch (err: any) {
      showNotification(err.message, 'error');
    }
  };

  const handleDeleteMemory = async (id: string) => {
    try {
      await apiService.deleteMemory(id);
      showNotification('Memory deleted.');
      loadAllData();
    } catch (err: any) {
      showNotification(err.message, 'error');
    }
  };

  const handleArchiveMemory = async (id: string) => {
    try {
      await apiService.archiveMemory(id);
      showNotification('Memory archived.');
      loadAllData();
    } catch (err: any) {
      showNotification(err.message, 'error');
    }
  };

  const handleRestoreMemory = async (id: string) => {
    try {
      await apiService.restoreMemory(id);
      showNotification('Memory restored.');
      loadAllData();
    } catch (err: any) {
      showNotification(err.message, 'error');
    }
  };

  // ----------------------------------------------------
  // Handlers: Profile
  // ----------------------------------------------------
  const handleSaveProfile = async () => {
    try {
      const updated = await apiService.updateProfile(profileForm);
      setProfile(updated);
      showNotification('Profile and preferences updated.');
    } catch (err: any) {
      showNotification(err.message || 'Failed to update profile', 'error');
    }
  };

  const handleResetProfile = async () => {
    try {
      const reset = await apiService.resetProfile();
      setProfile(reset);
      setProfileForm(reset);
      showNotification('Profile reset to factory defaults.');
    } catch (err: any) {
      showNotification(err.message, 'error');
    }
  };

  const handleExportData = async () => {
    try {
      const data = await apiService.exportPersonalData();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `hevika_personal_data_${new Date().toISOString().slice(0, 10)}.json`;
      a.click();
      URL.revokeObjectURL(url);
      showNotification('Personal data exported successfully.');
    } catch (err: any) {
      showNotification(err.message, 'error');
    }
  };

  const handleWipeMemories = async () => {
    if (!window.confirm('Are you sure you want to permanently erase ALL stored memories? This cannot be undone.')) {
      return;
    }
    try {
      const count = await apiService.wipeMemories();
      showNotification(`Wiped ${count} memories.`);
      loadAllData();
    } catch (err: any) {
      showNotification(err.message, 'error');
    }
  };

  // ----------------------------------------------------
  // Handlers: Tasks
  // ----------------------------------------------------
  const handleCreateTask = async () => {
    if (!newTaskTitle.trim()) return;
    try {
      await apiService.createTask({
        title: newTaskTitle.trim(),
        priority: newTaskPriority,
        due_date: newTaskDue || undefined,
        reminder_date: newTaskDue || undefined,
      });
      setNewTaskTitle('');
      setNewTaskDue('');
      showNotification('Task created successfully.');
      loadAllData();
    } catch (err: any) {
      showNotification(err.message || 'Failed to create task', 'error');
    }
  };

  const handleToggleTask = async (task: TaskItem) => {
    try {
      if (task.status === 'completed') {
        await apiService.reopenTask(task.id);
        showNotification('Task reopened.');
      } else {
        await apiService.completeTask(task.id);
        showNotification('Task marked completed.');
      }
      loadAllData();
    } catch (err: any) {
      showNotification(err.message, 'error');
    }
  };

  const handleDeleteTask = async (id: string) => {
    try {
      await apiService.deleteTask(id);
      showNotification('Task removed.');
      loadAllData();
    } catch (err: any) {
      showNotification(err.message, 'error');
    }
  };

  // ----------------------------------------------------
  // Handlers: Calendar
  // ----------------------------------------------------
  const handleCreateEvent = async () => {
    if (!newEventTitle.trim() || !newEventStart || !newEventEnd) {
      showNotification('Please provide event title, start time, and end time.', 'error');
      return;
    }
    try {
      await apiService.createCalendarEvent({
        title: newEventTitle.trim(),
        start_time: newEventStart,
        end_time: newEventEnd,
        location: newEventLocation || undefined,
        reminder_minutes_before: 15,
      });
      setNewEventTitle('');
      setNewEventStart('');
      setNewEventEnd('');
      setNewEventLocation('');
      showNotification('Calendar event scheduled.');
      loadAllData();
    } catch (err: any) {
      showNotification(err.message || 'Failed to create event', 'error');
    }
  };

  const handleDeleteEvent = async (id: string) => {
    try {
      await apiService.deleteCalendarEvent(id);
      showNotification('Event removed from calendar.');
      loadAllData();
    } catch (err: any) {
      showNotification(err.message, 'error');
    }
  };

  // ----------------------------------------------------
  // Handlers: Connected Services
  // ----------------------------------------------------
  const handleConnectService = async () => {
    if (!connectingService || !connectEmail.trim()) return;
    try {
      await apiService.connectService(connectingService.id, connectEmail.trim());
      showNotification(`Connected ${connectingService.display_name}.`);
      setConnectingService(null);
      setConnectEmail('');
      loadAllData();
    } catch (err: any) {
      showNotification(err.message || 'Connection failed', 'error');
    }
  };

  const handleDisconnectService = async (serviceId: string) => {
    try {
      await apiService.disconnectService(serviceId);
      showNotification('Service disconnected and vault purged.');
      loadAllData();
    } catch (err: any) {
      showNotification(err.message, 'error');
    }
  };

  const handleSyncService = async (serviceId: string) => {
    try {
      await apiService.syncService(serviceId);
      showNotification('Service synchronized.');
      loadAllData();
    } catch (err: any) {
      showNotification(err.message, 'error');
    }
  };

  // Filter memories
  const filteredMemories = memories.filter((m) => {
    if (memoryStatus === 'active' && m.status !== 'active') return false;
    if (memoryStatus === 'archived' && m.status !== 'archived') return false;
    if (memoryCategory !== 'all' && m.category !== memoryCategory) return false;
    if (memorySearch.trim()) {
      const q = memorySearch.toLowerCase();
      return m.content.toLowerCase().includes(q) || m.tags.some((t) => t.toLowerCase().includes(q));
    }
    return true;
  });

  // Filter tasks
  const filteredTasks = tasks.filter((t) => {
    if (taskFilter === 'todo' && t.status === 'completed') return false;
    if (taskFilter === 'completed' && t.status !== 'completed') return false;
    return true;
  });

  return (
    <div className="space-y-6 animate-fadeIn pb-12">
      <SectionHeader
        icon={Brain}
        title="Personal Intelligence"
        subtitle="Local-first cognitive engine: memory recall, structured profile, tasks, calendar, and productivity integrations"
      />

      {/* Action Notification Toast */}
      {actionMessage && (
        <div
          className={`p-3 rounded-xl border text-xs flex items-center justify-between font-mono animate-fadeIn ${
            actionMessage.type === 'success'
              ? 'bg-cyan-950/80 border-cyan-700/80 text-cyan-200'
              : 'bg-rose-950/80 border-rose-700/80 text-rose-200'
          }`}
        >
          <span>{actionMessage.text}</span>
          <button onClick={() => setActionMessage(null)} className="text-slate-400 hover:text-white">
            <X size={14} />
          </button>
        </div>
      )}

      {/* Navigation Tabs */}
      <div className="flex items-center gap-1.5 p-1 bg-slate-900/60 border border-slate-800 rounded-xl overflow-x-auto text-xs font-medium">
        {[
          { id: 'overview', label: 'Overview', icon: LayoutDashboard },
          { id: 'memories', label: 'Memory Manager', icon: Bookmark, badge: memories.filter((m) => m.approval_status === 'pending_approval').length },
          { id: 'profile', label: 'Profile', icon: User },
          { id: 'tasks', label: 'Tasks', icon: CheckSquare, badge: tasks.filter((t) => t.status !== 'completed').length },
          { id: 'calendar', label: 'Calendar', icon: CalendarIcon },
          { id: 'integrations', label: 'Integrations', icon: Link2 },
          { id: 'privacy', label: 'Privacy & Control', icon: Shield },
        ].map((tab) => {
          const Icon = tab.icon;
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id as PersonalTab)}
              className={`flex items-center gap-2 px-3.5 py-2 rounded-lg transition-all whitespace-nowrap ${
                isActive
                  ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40 shadow-sm'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/40 border border-transparent'
              }`}
            >
              <Icon size={14} />
              <span>{tab.label}</span>
              {!!tab.badge && tab.badge > 0 && (
                <span className="px-1.5 py-0.2 rounded-full text-[10px] bg-cyan-500 text-slate-950 font-bold">
                  {tab.badge}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {loading ? (
        <div className="p-12 text-center text-slate-500 font-mono text-xs flex items-center justify-center gap-2">
          <RefreshCw size={14} className="animate-spin text-cyan-400" />
          Synchronizing personal intelligence services...
        </div>
      ) : (
        <>
          {/* ==================================================== */}
          {/* TAB 1: OVERVIEW */}
          {/* ==================================================== */}
          {activeTab === 'overview' && overview && (
            <div className="space-y-6">
              {/* Greeting Card */}
              <div className="hevika-glass rounded-2xl p-6 border-slate-800/80 bg-gradient-to-r from-cyan-950/30 via-slate-900/40 to-violet-950/20">
                <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
                  <div>
                    <h2 className="text-xl font-bold text-white tracking-tight">{overview.greeting}</h2>
                    <p className="text-xs text-slate-400 mt-1 flex items-center gap-2">
                      <Clock size={12} className="text-cyan-400" />
                      {overview.current_time}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-[11px] px-2.5 py-1 rounded-full bg-cyan-900/40 text-cyan-300 border border-cyan-700/60 font-mono">
                      Cognition Engine: Active
                    </span>
                  </div>
                </div>
              </div>

              {/* Overdue Tasks Alert */}
              {overview.overdue_tasks.length > 0 && (
                <div className="p-4 rounded-xl bg-rose-950/40 border border-rose-800/60 text-xs text-rose-200 flex items-start gap-3">
                  <AlertTriangle size={16} className="text-rose-400 shrink-0 mt-0.5" />
                  <div className="flex-1">
                    <span className="font-semibold">You have {overview.overdue_tasks.length} overdue task(s):</span>
                    <ul className="mt-1 list-disc list-inside space-y-0.5 text-rose-300">
                      {overview.overdue_tasks.slice(0, 3).map((t) => (
                        <li key={t.id}>
                          <strong>{t.title}</strong> (Due: {t.due_date?.slice(0, 10)})
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              )}

              {/* Grid: Agenda & Pending Tasks */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                {/* Today's Agenda */}
                <div className="hevika-glass rounded-2xl p-5 border-slate-800">
                  <div className="flex items-center justify-between mb-4">
                    <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                      <CalendarCheck size={16} className="text-cyan-400" />
                      Today's Agenda
                    </h3>
                    <button
                      onClick={() => setActiveTab('calendar')}
                      className="text-xs text-cyan-400 hover:text-cyan-300"
                    >
                      Open Calendar
                    </button>
                  </div>
                  {overview.today_agenda.length === 0 ? (
                    <div className="p-6 text-center text-slate-500 text-xs font-mono rounded-xl bg-slate-900/40 border border-slate-800/40">
                      No events scheduled for today. Your calendar is clear.
                    </div>
                  ) : (
                    <div className="space-y-2.5">
                      {overview.today_agenda.map((ev) => (
                        <div
                          key={ev.id}
                          className="p-3 rounded-xl bg-slate-900/60 border border-slate-800 flex items-center justify-between text-xs"
                        >
                          <div>
                            <p className="font-semibold text-white">{ev.title}</p>
                            <p className="text-[11px] text-slate-400 mt-0.5">
                              {ev.start_time.slice(11, 16)} - {ev.end_time.slice(11, 16)}
                              {ev.location && ` • ${ev.location}`}
                            </p>
                          </div>
                          <span className="px-2 py-0.5 rounded text-[10px] bg-slate-800 text-cyan-300 font-mono">
                            {ev.category}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Pending Tasks */}
                <div className="hevika-glass rounded-2xl p-5 border-slate-800">
                  <div className="flex items-center justify-between mb-4">
                    <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                      <CheckSquare size={16} className="text-cyan-400" />
                      Pending Tasks ({overview.pending_tasks.length})
                    </h3>
                    <button onClick={() => setActiveTab('tasks')} className="text-xs text-cyan-400 hover:text-cyan-300">
                      View All
                    </button>
                  </div>
                  {overview.pending_tasks.length === 0 ? (
                    <div className="p-6 text-center text-slate-500 text-xs font-mono rounded-xl bg-slate-900/40 border border-slate-800/40">
                      All tasks completed! You are fully caught up.
                    </div>
                  ) : (
                    <div className="space-y-2.5">
                      {overview.pending_tasks.slice(0, 4).map((t) => (
                        <div
                          key={t.id}
                          className="p-3 rounded-xl bg-slate-900/60 border border-slate-800 flex items-center justify-between text-xs"
                        >
                          <div className="flex items-center gap-3">
                            <input
                              type="checkbox"
                              checked={false}
                              onChange={() => handleToggleTask(t)}
                              className="rounded border-slate-700 bg-slate-800 text-cyan-500 focus:ring-0 cursor-pointer"
                            />
                            <div>
                              <p className="font-semibold text-white">{t.title}</p>
                              {t.due_date && (
                                <p className="text-[10px] text-slate-400">Due: {t.due_date.slice(0, 10)}</p>
                              )}
                            </div>
                          </div>
                          <span
                            className={`px-2 py-0.5 rounded text-[10px] font-mono uppercase ${
                              t.priority === 'urgent'
                                ? 'bg-rose-950 text-rose-300 border border-rose-800'
                                : t.priority === 'high'
                                ? 'bg-amber-950 text-amber-300 border border-amber-800'
                                : 'bg-slate-800 text-slate-300'
                            }`}
                          >
                            {t.priority}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>

              {/* Memory Queue and Stats */}
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                <div className="lg:col-span-2 hevika-glass rounded-2xl p-5 border-slate-800">
                  <h3 className="text-sm font-semibold text-white mb-3 flex items-center gap-2">
                    <Sparkles size={16} className="text-violet-400" />
                    Memory Approvals Queue
                  </h3>
                  {overview.pending_memory_approvals.length === 0 ? (
                    <p className="text-xs text-slate-500 font-mono py-4">No AI memory suggestions pending review.</p>
                  ) : (
                    <div className="space-y-2">
                      {overview.pending_memory_approvals.map((m) => (
                        <div
                          key={m.id}
                          className="p-3 rounded-xl bg-slate-900/80 border border-slate-800 flex items-center justify-between text-xs"
                        >
                          <div>
                            <span className="text-[10px] uppercase font-mono text-cyan-400">[{m.category}]</span>
                            <p className="text-white mt-0.5">{m.content}</p>
                          </div>
                          <div className="flex items-center gap-2 ml-4 shrink-0">
                            <button
                              onClick={() => handleApproveMemory(m.id)}
                              className="px-2.5 py-1 rounded bg-cyan-600 hover:bg-cyan-500 text-white font-medium text-[11px]"
                            >
                              Approve
                            </button>
                            <button
                              onClick={() => handleRejectMemory(m.id)}
                              className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-400 text-[11px]"
                            >
                              Reject
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="hevika-glass rounded-2xl p-5 border-slate-800">
                  <h3 className="text-sm font-semibold text-white mb-3">Memory Categories</h3>
                  <div className="space-y-2 text-xs font-mono">
                    {Object.entries(overview.memory_count_by_category).map(([cat, count]) => (
                      <div key={cat} className="flex justify-between items-center py-1 border-b border-slate-800/60">
                        <span className="text-slate-400 capitalize">{cat.replace('_', ' ')}</span>
                        <span className="text-cyan-400 font-bold">{count}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* ==================================================== */}
          {/* TAB 2: MEMORIES */}
          {/* ==================================================== */}
          {activeTab === 'memories' && (
            <div className="space-y-6">
              {/* Creator Box */}
              <div className="hevika-glass rounded-2xl p-5 border-slate-800">
                <h3 className="text-sm font-semibold text-white mb-3 flex items-center gap-2">
                  <Plus size={16} className="text-cyan-400" />
                  Store Explicit Memory
                </h3>
                <div className="flex flex-col sm:flex-row gap-3">
                  <select
                    value={newMemoryCategory}
                    onChange={(e) => setNewMemoryCategory(e.target.value as MemoryCategory)}
                    className="bg-slate-900 border border-slate-800 rounded-xl px-3 py-2 text-xs text-slate-200 font-mono"
                  >
                    <option value="personal_facts">Personal Facts</option>
                    <option value="preferences">Preferences</option>
                    <option value="education">Education & Learning</option>
                    <option value="interests">Interests</option>
                    <option value="projects">Projects & Goals</option>
                    <option value="context">Important Context</option>
                    <option value="custom">Custom</option>
                  </select>
                  <input
                    type="text"
                    placeholder="Enter fact or preference to remember (e.g. 'I prefer concise answers with code samples')..."
                    value={newMemoryContent}
                    onChange={(e) => setNewMemoryContent(e.target.value)}
                    onKeyDown={(e) => e.key === 'Enter' && handleCreateMemory()}
                    className="flex-1 bg-slate-900/90 border border-slate-800 rounded-xl px-4 py-2 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-cyan-500"
                  />
                  <button
                    onClick={handleCreateMemory}
                    className="px-4 py-2 bg-gradient-to-r from-cyan-600 to-cyan-500 hover:from-cyan-500 hover:to-cyan-400 text-slate-950 font-bold rounded-xl text-xs transition-all shadow-md shrink-0"
                  >
                    Remember
                  </button>
                </div>
              </div>

              {/* Filters */}
              <div className="flex flex-col sm:flex-row items-center justify-between gap-3">
                <div className="relative w-full sm:w-72">
                  <Search size={14} className="absolute left-3 top-3 text-slate-500" />
                  <input
                    type="text"
                    placeholder="Search memories..."
                    value={memorySearch}
                    onChange={(e) => setMemorySearch(e.target.value)}
                    className="w-full bg-slate-900/70 border border-slate-800 rounded-xl pl-9 pr-3 py-2 text-xs text-white placeholder-slate-500"
                  />
                </div>
                <div className="flex items-center gap-2 w-full sm:w-auto">
                  <select
                    value={memoryCategory}
                    onChange={(e) => setMemoryCategory(e.target.value)}
                    className="bg-slate-900 border border-slate-800 rounded-xl px-3 py-1.5 text-xs text-slate-300"
                  >
                    <option value="all">All Categories</option>
                    <option value="personal_facts">Personal Facts</option>
                    <option value="preferences">Preferences</option>
                    <option value="education">Education</option>
                    <option value="interests">Interests</option>
                    <option value="projects">Projects</option>
                    <option value="context">Context</option>
                  </select>
                  <select
                    value={memoryStatus}
                    onChange={(e) => setMemoryStatus(e.target.value)}
                    className="bg-slate-900 border border-slate-800 rounded-xl px-3 py-1.5 text-xs text-slate-300"
                  >
                    <option value="active">Active</option>
                    <option value="archived">Archived</option>
                  </select>
                </div>
              </div>

              {/* Memory List */}
              <div className="space-y-3">
                {filteredMemories.length === 0 ? (
                  <div className="p-12 text-center text-slate-500 text-xs font-mono bg-slate-900/30 rounded-2xl border border-slate-800/40">
                    No memories found matching current filter.
                  </div>
                ) : (
                  filteredMemories.map((m) => (
                    <div
                      key={m.id}
                      className="p-4 rounded-xl bg-slate-900/60 border border-slate-800 hover:border-slate-700 transition-all flex items-start justify-between gap-4"
                    >
                      <div className="space-y-1">
                        <div className="flex items-center gap-2">
                          <span className="px-2 py-0.5 rounded text-[10px] font-mono uppercase bg-cyan-950 text-cyan-300 border border-cyan-800/60">
                            {m.category.replace('_', ' ')}
                          </span>
                          <span className="text-[10px] text-slate-500 font-mono">{m.source}</span>
                          {m.approval_status === 'pending_approval' && (
                            <span className="px-1.5 py-0.2 rounded text-[10px] bg-amber-950 text-amber-300 border border-amber-800 font-mono">
                              Pending Approval
                            </span>
                          )}
                        </div>
                        <p className="text-xs text-slate-100 font-normal leading-relaxed">{m.content}</p>
                        <p className="text-[10px] text-slate-500 font-mono">Saved: {m.created_at.slice(0, 10)}</p>
                      </div>

                      <div className="flex items-center gap-1.5 shrink-0">
                        {m.approval_status === 'pending_approval' && (
                          <button
                            onClick={() => handleApproveMemory(m.id)}
                            title="Approve Memory"
                            className="p-1.5 rounded-lg bg-cyan-900/60 hover:bg-cyan-700 text-cyan-200"
                          >
                            <Check size={14} />
                          </button>
                        )}
                        {m.status === 'active' ? (
                          <button
                            onClick={() => handleArchiveMemory(m.id)}
                            title="Archive Memory"
                            className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-400"
                          >
                            <Archive size={14} />
                          </button>
                        ) : (
                          <button
                            onClick={() => handleRestoreMemory(m.id)}
                            title="Restore Memory"
                            className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-cyan-400"
                          >
                            <RotateCcw size={14} />
                          </button>
                        )}
                        <button
                          onClick={() => handleDeleteMemory(m.id)}
                          title="Delete Memory"
                          className="p-1.5 rounded-lg bg-slate-800 hover:bg-rose-950 text-slate-400 hover:text-rose-400"
                        >
                          <Trash2 size={14} />
                        </button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}

          {/* ==================================================== */}
          {/* TAB 3: PROFILE */}
          {/* ==================================================== */}
          {activeTab === 'profile' && profile && (
            <div className="space-y-6 max-w-4xl">
              <div className="hevika-glass rounded-2xl p-6 border-slate-800 space-y-5">
                <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                  <User size={16} className="text-cyan-400" />
                  Personal Profile & Preferences
                </h3>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
                  <div>
                    <label className="text-slate-400 block mb-1">Preferred Display Name</label>
                    <input
                      type="text"
                      value={profileForm.preferred_name || ''}
                      onChange={(e) => setProfileForm({ ...profileForm, preferred_name: e.target.value })}
                      className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-white focus:border-cyan-500"
                    />
                  </div>

                  <div>
                    <label className="text-slate-400 block mb-1">Response Style</label>
                    <select
                      value={profileForm.response_style || 'concise'}
                      onChange={(e) => setProfileForm({ ...profileForm, response_style: e.target.value })}
                      className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-white"
                    >
                      <option value="concise">Concise (Direct & succinct)</option>
                      <option value="detailed">Detailed (Thorough & comprehensive)</option>
                      <option value="technical">Technical (In-depth engineering)</option>
                      <option value="conversational">Conversational (Warm & natural)</option>
                    </select>
                  </div>

                  <div>
                    <label className="text-slate-400 block mb-1">Communication Format</label>
                    <select
                      value={profileForm.communication_format || 'bullet_points'}
                      onChange={(e) => setProfileForm({ ...profileForm, communication_format: e.target.value })}
                      className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-white"
                    >
                      <option value="bullet_points">Bullet Points</option>
                      <option value="paragraphs">Paragraphs</option>
                      <option value="code_first">Code First</option>
                      <option value="balanced">Balanced</option>
                    </select>
                  </div>

                  <div>
                    <label className="text-slate-400 block mb-1">Language</label>
                    <input
                      type="text"
                      value={profileForm.language || 'en'}
                      onChange={(e) => setProfileForm({ ...profileForm, language: e.target.value })}
                      className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-white"
                    />
                  </div>

                  <div className="sm:col-span-2">
                    <label className="text-slate-400 block mb-1">Learning & Study Preferences</label>
                    <input
                      type="text"
                      value={profileForm.learning_preferences || ''}
                      onChange={(e) => setProfileForm({ ...profileForm, learning_preferences: e.target.value })}
                      className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-white"
                      placeholder="e.g. hands-on examples, step-by-step guidance..."
                    />
                  </div>

                  <div className="sm:col-span-2">
                    <label className="text-slate-400 block mb-1">Project & Work Context</label>
                    <textarea
                      rows={3}
                      value={profileForm.project_context || ''}
                      onChange={(e) => setProfileForm({ ...profileForm, project_context: e.target.value })}
                      className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2.5 text-white text-xs"
                      placeholder="Describe what you are currently working on..."
                    />
                  </div>
                </div>

                <div className="flex items-center gap-3 pt-3 border-t border-slate-800">
                  <button
                    onClick={handleSaveProfile}
                    className="px-5 py-2 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-slate-950 font-bold text-xs"
                  >
                    Save Preferences
                  </button>
                  <button
                    onClick={handleResetProfile}
                    className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-400 text-xs"
                  >
                    Reset Defaults
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* ==================================================== */}
          {/* TAB 4: TASKS */}
          {/* ==================================================== */}
          {activeTab === 'tasks' && (
            <div className="space-y-6">
              {/* Creator Box */}
              <div className="hevika-glass rounded-2xl p-5 border-slate-800">
                <h3 className="text-sm font-semibold text-white mb-3 flex items-center gap-2">
                  <Plus size={16} className="text-cyan-400" />
                  Add Task
                </h3>
                <div className="flex flex-col sm:flex-row gap-3">
                  <input
                    type="text"
                    placeholder="Task title (e.g. 'Review client proposal')..."
                    value={newTaskTitle}
                    onChange={(e) => setNewTaskTitle(e.target.value)}
                    onKeyDown={(e) => e.key === 'Enter' && handleCreateTask()}
                    className="flex-1 bg-slate-900 border border-slate-800 rounded-xl px-4 py-2 text-xs text-white placeholder-slate-500"
                  />
                  <select
                    value={newTaskPriority}
                    onChange={(e) => setNewTaskPriority(e.target.value as TaskPriority)}
                    className="bg-slate-900 border border-slate-800 rounded-xl px-3 py-2 text-xs text-slate-200 font-mono"
                  >
                    <option value="low">Low Priority</option>
                    <option value="medium">Medium</option>
                    <option value="high">High</option>
                    <option value="urgent">Urgent</option>
                  </select>
                  <input
                    type="date"
                    value={newTaskDue}
                    onChange={(e) => setNewTaskDue(e.target.value)}
                    className="bg-slate-900 border border-slate-800 rounded-xl px-3 py-2 text-xs text-slate-200 font-mono"
                  />
                  <button
                    onClick={handleCreateTask}
                    className="px-5 py-2 bg-cyan-600 hover:bg-cyan-500 text-slate-950 font-bold rounded-xl text-xs shrink-0"
                  >
                    Create
                  </button>
                </div>
              </div>

              {/* Filter */}
              <div className="flex items-center gap-2">
                {(['all', 'todo', 'completed'] as const).map((mode) => (
                  <button
                    key={mode}
                    onClick={() => setTaskFilter(mode)}
                    className={`px-3 py-1.5 rounded-lg text-xs capitalize ${
                      taskFilter === mode ? 'bg-cyan-900/60 text-cyan-300 border border-cyan-700' : 'text-slate-400 bg-slate-900/60'
                    }`}
                  >
                    {mode} ({mode === 'all' ? tasks.length : tasks.filter((t) => (mode === 'todo' ? t.status !== 'completed' : t.status === 'completed')).length})
                  </button>
                ))}
              </div>

              {/* Task Cards */}
              <div className="space-y-2.5">
                {filteredTasks.length === 0 ? (
                  <div className="p-12 text-center text-slate-500 text-xs font-mono bg-slate-900/30 rounded-2xl border border-slate-800/40">
                    No tasks found in this view.
                  </div>
                ) : (
                  filteredTasks.map((t) => (
                    <div
                      key={t.id}
                      className={`p-4 rounded-xl border flex items-center justify-between gap-4 transition-all ${
                        t.status === 'completed'
                          ? 'bg-slate-950/40 border-slate-900 opacity-60'
                          : 'bg-slate-900/60 border-slate-800 hover:border-slate-700'
                      }`}
                    >
                      <div className="flex items-center gap-3">
                        <input
                          type="checkbox"
                          checked={t.status === 'completed'}
                          onChange={() => handleToggleTask(t)}
                          className="rounded border-slate-700 bg-slate-800 text-cyan-500 cursor-pointer h-4 w-4"
                        />
                        <div>
                          <p className={`text-xs font-semibold ${t.status === 'completed' ? 'line-through text-slate-500' : 'text-white'}`}>
                            {t.title}
                          </p>
                          {t.due_date && (
                            <p className="text-[10px] text-slate-400 font-mono mt-0.5">Due: {t.due_date.slice(0, 10)}</p>
                          )}
                        </div>
                      </div>

                      <div className="flex items-center gap-3">
                        <span
                          className={`px-2 py-0.5 rounded text-[10px] font-mono uppercase ${
                            t.priority === 'urgent'
                              ? 'bg-rose-950 text-rose-300 border border-rose-800'
                              : t.priority === 'high'
                              ? 'bg-amber-950 text-amber-300 border border-amber-800'
                              : 'bg-slate-800 text-slate-400'
                          }`}
                        >
                          {t.priority}
                        </span>
                        <button
                          onClick={() => handleDeleteTask(t.id)}
                          className="p-1.5 rounded-lg text-slate-500 hover:text-rose-400 hover:bg-slate-800"
                        >
                          <Trash2 size={14} />
                        </button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}

          {/* ==================================================== */}
          {/* TAB 5: CALENDAR */}
          {/* ==================================================== */}
          {activeTab === 'calendar' && (
            <div className="space-y-6">
              {/* Event Creator */}
              <div className="hevika-glass rounded-2xl p-5 border-slate-800">
                <h3 className="text-sm font-semibold text-white mb-3 flex items-center gap-2">
                  <CalendarIcon size={16} className="text-cyan-400" />
                  Schedule Calendar Event
                </h3>
                <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs">
                  <div className="sm:col-span-2">
                    <input
                      type="text"
                      placeholder="Event Title..."
                      value={newEventTitle}
                      onChange={(e) => setNewEventTitle(e.target.value)}
                      className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2 text-white"
                    />
                  </div>
                  <div>
                    <input
                      type="datetime-local"
                      value={newEventStart}
                      onChange={(e) => setNewEventStart(e.target.value)}
                      className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2 text-white font-mono text-[11px]"
                    />
                  </div>
                  <div>
                    <input
                      type="datetime-local"
                      value={newEventEnd}
                      onChange={(e) => setNewEventEnd(e.target.value)}
                      className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2 text-white font-mono text-[11px]"
                    />
                  </div>
                  <div className="sm:col-span-3">
                    <input
                      type="text"
                      placeholder="Location or Meeting Link (Optional)..."
                      value={newEventLocation}
                      onChange={(e) => setNewEventLocation(e.target.value)}
                      className="w-full bg-slate-900 border border-slate-800 rounded-xl p-2 text-white"
                    />
                  </div>
                  <div>
                    <button
                      onClick={handleCreateEvent}
                      className="w-full py-2 bg-cyan-600 hover:bg-cyan-500 text-slate-950 font-bold rounded-xl text-xs"
                    >
                      Add Event
                    </button>
                  </div>
                </div>
              </div>

              {/* Event Schedule List */}
              <div className="space-y-3">
                <h4 className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Scheduled Events (Next 7 Days)</h4>
                {events.length === 0 ? (
                  <div className="p-12 text-center text-slate-500 text-xs font-mono bg-slate-900/30 rounded-2xl border border-slate-800/40">
                    No scheduled events in calendar.
                  </div>
                ) : (
                  events.map((ev) => (
                    <div
                      key={ev.id}
                      className="p-4 rounded-xl bg-slate-900/60 border border-slate-800 flex items-center justify-between text-xs"
                    >
                      <div className="space-y-1">
                        <p className="font-bold text-white text-sm">{ev.title}</p>
                        <p className="text-slate-400 text-[11px] flex items-center gap-2">
                          <Clock size={12} className="text-cyan-400" />
                          {ev.start_time.replace('T', ' ').slice(0, 16)} → {ev.end_time.replace('T', ' ').slice(0, 16)}
                        </p>
                        {ev.location && (
                          <p className="text-slate-400 text-[11px] flex items-center gap-1.5">
                            <MapPin size={12} className="text-violet-400" />
                            {ev.location}
                          </p>
                        )}
                      </div>
                      <div className="flex items-center gap-3">
                        <span className="px-2.5 py-1 rounded bg-slate-800 text-cyan-300 font-mono text-[10px] uppercase">
                          {ev.category}
                        </span>
                        <button
                          onClick={() => handleDeleteEvent(ev.id)}
                          className="p-1.5 text-slate-500 hover:text-rose-400 hover:bg-slate-800 rounded-lg"
                        >
                          <Trash2 size={14} />
                        </button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}

          {/* ==================================================== */}
          {/* TAB 6: CONNECTED SERVICES */}
          {/* ==================================================== */}
          {activeTab === 'integrations' && (
            <div className="space-y-6">
              <div className="p-4 rounded-xl bg-cyan-950/20 border border-cyan-800/40 text-xs text-slate-300 space-y-1">
                <span className="font-bold text-cyan-400">Enterprise DPAPI Security:</span>
                <p>
                  Credentials and OAuth tokens are never stored in plain-text SQLite. They are encrypted at rest using
                  Windows Data Protection API (DPAPI). HEVIKA supports read & summarize access only; it will never send or delete emails automatically.
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {services.map((svc) => (
                  <div
                    key={svc.id}
                    className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800 flex flex-col justify-between space-y-4"
                  >
                    <div>
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-mono uppercase text-slate-500">{svc.provider}</span>
                        <span
                          className={`px-2 py-0.5 rounded text-[10px] font-mono uppercase ${
                            svc.connection_status === 'connected'
                              ? 'bg-emerald-950 text-emerald-300 border border-emerald-800'
                              : 'bg-slate-800 text-slate-400'
                          }`}
                        >
                          {svc.connection_status}
                        </span>
                      </div>
                      <h4 className="text-sm font-bold text-white mt-1">{svc.display_name}</h4>
                      {svc.account_email && (
                        <p className="text-xs text-cyan-400 font-mono mt-1">{svc.account_email}</p>
                      )}
                      <p className="text-[11px] text-slate-400 mt-2">
                        Scopes: {svc.scopes.join(', ')}
                      </p>
                    </div>

                    <div className="pt-3 border-t border-slate-800/80 flex items-center gap-2">
                      {svc.connection_status === 'connected' ? (
                        <>
                          <button
                            onClick={() => handleSyncService(svc.id)}
                            className="flex-1 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 font-medium"
                          >
                            Sync Now
                          </button>
                          <button
                            onClick={() => handleDisconnectService(svc.id)}
                            className="px-3 py-1.5 rounded-lg bg-rose-950/60 hover:bg-rose-900 text-rose-300 text-xs font-medium"
                          >
                            Disconnect
                          </button>
                        </>
                      ) : (
                        <button
                          onClick={() => setConnectingService(svc)}
                          className="flex-1 py-2 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-slate-950 font-bold text-xs"
                        >
                          Connect Account
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>

              {/* Connect Modal */}
              {connectingService && (
                <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4">
                  <div className="bg-slate-900 border border-slate-700 rounded-2xl max-w-md w-full p-6 space-y-4 shadow-2xl">
                    <h3 className="text-sm font-bold text-white">Connect {connectingService.display_name}</h3>
                    <p className="text-xs text-slate-400">
                      Provide your account email to link this connector. Tokens will be sealed inside your Windows local vault.
                    </p>
                    <input
                      type="email"
                      placeholder="user@example.com"
                      value={connectEmail}
                      onChange={(e) => setConnectEmail(e.target.value)}
                      className="w-full bg-slate-950 border border-slate-800 rounded-xl p-2.5 text-xs text-white"
                    />
                    <div className="flex items-center justify-end gap-2 pt-2">
                      <button
                        onClick={() => setConnectingService(null)}
                        className="px-4 py-2 rounded-xl bg-slate-800 text-slate-300 text-xs"
                      >
                        Cancel
                      </button>
                      <button
                        onClick={handleConnectService}
                        className="px-4 py-2 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-slate-950 font-bold text-xs"
                      >
                        Confirm Connection
                      </button>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* ==================================================== */}
          {/* TAB 7: PRIVACY & PERSONALIZATION */}
          {/* ==================================================== */}
          {activeTab === 'privacy' && profile && (
            <div className="space-y-6 max-w-4xl">
              <div className="hevika-glass rounded-2xl p-6 border-slate-800 space-y-5">
                <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                  <Sliders size={16} className="text-cyan-400" />
                  Cognition & Privacy Switches
                </h3>

                <div className="space-y-4 text-xs">
                  <div className="flex items-center justify-between p-3 rounded-xl bg-slate-900/60 border border-slate-800">
                    <div>
                      <p className="font-semibold text-white">Enable AI Personalization</p>
                      <p className="text-slate-400 text-[11px]">Allows HEVIKA to adapt responses to your preferred style and name.</p>
                    </div>
                    <input
                      type="checkbox"
                      checked={profile.personalization_enabled}
                      onChange={async (e) => {
                        const updated = await apiService.updateProfile({ personalization_enabled: e.target.checked });
                        setProfile(updated);
                        showNotification('Personalization toggle saved.');
                      }}
                      className="h-5 w-5 rounded text-cyan-500 cursor-pointer"
                    />
                  </div>

                  <div className="flex items-center justify-between p-3 rounded-xl bg-slate-900/60 border border-slate-800">
                    <div>
                      <p className="font-semibold text-white">Enable Memory Retrieval in Conversations</p>
                      <p className="text-slate-400 text-[11px]">Allows bounded retrieval of top relevant memories into chat prompts.</p>
                    </div>
                    <input
                      type="checkbox"
                      checked={profile.memory_retrieval_enabled}
                      onChange={async (e) => {
                        const updated = await apiService.updateProfile({ memory_retrieval_enabled: e.target.checked });
                        setProfile(updated);
                        showNotification('Memory retrieval toggle saved.');
                      }}
                      className="h-5 w-5 rounded text-cyan-500 cursor-pointer"
                    />
                  </div>
                </div>
              </div>

              {/* Data Export & Wipe */}
              <div className="hevika-glass rounded-2xl p-6 border-slate-800 space-y-4">
                <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                  <Shield size={16} className="text-cyan-400" />
                  Data Ownership & Erasure
                </h3>
                <p className="text-xs text-slate-400 leading-relaxed">
                  HEVIKA AI is local-first. You retain complete sovereignty over your data. You can export everything
                  to an open JSON document at any time, or permanently wipe your memory records.
                </p>

                <div className="flex flex-wrap items-center gap-3 pt-2">
                  <button
                    onClick={handleExportData}
                    className="flex items-center gap-2 px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-cyan-300 text-xs font-semibold"
                  >
                    <Download size={14} />
                    Export Personal Data (JSON)
                  </button>
                  <button
                    onClick={handleWipeMemories}
                    className="flex items-center gap-2 px-4 py-2 rounded-xl bg-rose-950/60 hover:bg-rose-900 border border-rose-800 text-rose-300 text-xs font-semibold"
                  >
                    <Trash2 size={14} />
                    Wipe All Memories
                  </button>
                </div>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
};

export default MemoryPage;
