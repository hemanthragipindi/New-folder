import React, { useState, useEffect } from 'react';
import {
  Workflow,
  LayoutDashboard,
  Play,
  Pause,
  XCircle,
  Clock,
  ShieldAlert,
  History,
  FileCode2,
  CalendarClock,
  Sparkles,
  Plus,
  RefreshCw,
  CheckCircle2,
  AlertTriangle,
  ArrowRight,
  Check,
  X,
  Trash2,
  Activity,
  Layers,
} from 'lucide-react';
import { apiService } from '../services/api';
import {
  WorkflowModel,
  WorkflowStepModel,
  WorkflowApprovalItem,
  WorkflowScheduleItem,
  WorkflowTemplateItem,
  ToolDefinitionModel,
  WorkflowOverviewSummary,
} from '../types';

type TabType = 'overview' | 'active' | 'planner' | 'approvals' | 'history' | 'templates' | 'schedules';

export const WorkflowsPage: React.FC = () => {
  const [activeTab, setActiveTab] = useState<TabType>('overview');
  const [loading, setLoading] = useState<boolean>(true);
  const [actionLoading, setActionLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Data states
  const [overview, setOverview] = useState<WorkflowOverviewSummary | null>(null);
  const [workflows, setWorkflows] = useState<WorkflowModel[]>([]);
  const [approvals, setApprovals] = useState<WorkflowApprovalItem[]>([]);
  const [templates, setTemplates] = useState<WorkflowTemplateItem[]>([]);
  const [schedules, setSchedules] = useState<WorkflowScheduleItem[]>([]);
  const [tools, setTools] = useState<ToolDefinitionModel[]>([]);
  const [selectedWorkflow, setSelectedWorkflow] = useState<WorkflowModel | null>(null);

  // Planner state
  const [goalInput, setGoalInput] = useState<string>('');
  const [titleInput, setTitleInput] = useState<string>('');
  const [autoStartPlan, setAutoStartPlan] = useState<boolean>(true);

  // Schedule modal state
  const [showScheduleModal, setShowScheduleModal] = useState<boolean>(false);
  const [scheduleTitle, setScheduleTitle] = useState<string>('');
  const [scheduleGoal, setScheduleGoal] = useState<string>('');
  const [scheduleType, setScheduleType] = useState<'once' | 'daily' | 'weekly'>('daily');

  useEffect(() => {
    loadAllData();
  }, [activeTab]);

  const loadAllData = async () => {
    setLoading(true);
    setError(null);
    try {
      const [ovData, wfList, appList, tmplList, schList, toolList] = await Promise.all([
        apiService.getWorkflowsOverview().catch(() => null),
        apiService.listWorkflows().catch(() => []),
        apiService.listPendingApprovals().catch(() => []),
        apiService.listWorkflowTemplates().catch(() => []),
        apiService.listWorkflowSchedules().catch(() => []),
        apiService.listTools().catch(() => []),
      ]);

      if (ovData) setOverview(ovData);
      setWorkflows(wfList);
      setApprovals(appList);
      setTemplates(tmplList);
      setSchedules(schList);
      setTools(toolList);
    } catch (err: any) {
      setError(err?.message || 'Failed to load autonomous workflow systems.');
    } finally {
      setLoading(false);
    }
  };

  const handleCreateWorkflow = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!goalInput.trim()) return;

    setActionLoading(true);
    setError(null);
    try {
      const created = await apiService.createWorkflow({
        goal: goalInput.trim(),
        title: titleInput.trim() || undefined,
        auto_start: autoStartPlan,
      });
      setGoalInput('');
      setTitleInput('');
      setSuccessMsg(`Workflow "${created.title}" successfully planned.`);
      await loadAllData();
      setActiveTab('active');
    } catch (err: any) {
      setError(err?.message || 'Failed to formulate workflow plan.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleRunWorkflow = async (id: string) => {
    setActionLoading(true);
    try {
      const res = await apiService.runWorkflow(id);
      setSelectedWorkflow(res);
      setSuccessMsg(`Workflow "${res.title}" resumed/executed.`);
      await loadAllData();
    } catch (err: any) {
      setError(err?.message || 'Failed to run workflow.');
    } finally {
      setActionLoading(false);
    }
  };

  const handlePauseWorkflow = async (id: string) => {
    setActionLoading(true);
    try {
      const res = await apiService.pauseWorkflow(id);
      setSelectedWorkflow(res);
      setSuccessMsg(`Workflow "${res.title}" paused.`);
      await loadAllData();
    } catch (err: any) {
      setError(err?.message || 'Failed to pause workflow.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleCancelWorkflow = async (id: string) => {
    setActionLoading(true);
    try {
      const res = await apiService.cancelWorkflow(id);
      setSelectedWorkflow(res);
      setSuccessMsg(`Workflow cancelled.`);
      await loadAllData();
    } catch (err: any) {
      setError(err?.message || 'Failed to cancel workflow.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleDecideApproval = async (token: string, decision: 'approve' | 'reject' | 'cancel') => {
    setActionLoading(true);
    try {
      await apiService.decideApproval({ confirmation_token: token, decision });
      setSuccessMsg(`Action ${decision}d successfully.`);
      await loadAllData();
    } catch (err: any) {
      setError(err?.message || `Failed to submit ${decision} decision.`);
    } finally {
      setActionLoading(false);
    }
  };

  const handleInstantiateTemplate = async (tmpl: WorkflowTemplateItem) => {
    setActionLoading(true);
    try {
      const created = await apiService.createWorkflow({
        goal: tmpl.goal_template,
        title: tmpl.title,
        template_id: tmpl.id,
        auto_start: true,
      });
      setSelectedWorkflow(created);
      setSuccessMsg(`Instantiated template: ${tmpl.title}`);
      await loadAllData();
      setActiveTab('active');
    } catch (err: any) {
      setError(err?.message || 'Failed to instantiate template.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleCreateSchedule = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!scheduleTitle.trim() || !scheduleGoal.trim()) return;

    setActionLoading(true);
    try {
      await apiService.createWorkflowSchedule({
        title: scheduleTitle.trim(),
        goal: scheduleGoal.trim(),
        schedule_type: scheduleType,
      });
      setShowScheduleModal(false);
      setScheduleTitle('');
      setScheduleGoal('');
      setSuccessMsg('Workflow schedule established successfully.');
      await loadAllData();
    } catch (err: any) {
      setError(err?.message || 'Failed to create schedule.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleToggleSchedule = async (id: string, active: boolean) => {
    try {
      await apiService.toggleWorkflowSchedule(id, !active);
      await loadAllData();
    } catch (err: any) {
      setError(err?.message || 'Failed to update schedule.');
    }
  };

  const handleDeleteSchedule = async (id: string) => {
    try {
      await apiService.deleteWorkflowSchedule(id);
      await loadAllData();
    } catch (err: any) {
      setError(err?.message || 'Failed to remove schedule.');
    }
  };

  const handleDispatchDueSchedules = async () => {
    setActionLoading(true);
    try {
      const dispatched = await apiService.dispatchDueWorkflowSchedules();
      setSuccessMsg(`Evaluated scheduler: ${dispatched.length} due workflows dispatched.`);
      await loadAllData();
    } catch (err: any) {
      setError(err?.message || 'Failed to evaluate due schedules.');
    } finally {
      setActionLoading(false);
    }
  };

  const activeWorkflowsList = workflows.filter(
    (w) => w.status === 'Running' || w.status === 'Ready' || w.status === 'Awaiting Approval' || w.status === 'Planning'
  );
  const historyWorkflowsList = workflows.filter(
    (w) => w.status === 'Completed' || w.status === 'Failed' || w.status === 'Cancelled' || w.status === 'Paused'
  );

  return (
    <div className="flex-1 overflow-y-auto bg-slate-950 text-slate-100 p-6 space-y-6">
      {/* Page Header */}
      <div className="flex items-center justify-between border-b border-slate-800 pb-5">
        <div className="flex items-center space-x-3">
          <div className="p-3 bg-cyan-950/60 border border-cyan-800/50 rounded-xl text-cyan-400">
            <Workflow className="w-6 h-6" />
          </div>
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-white flex items-center space-x-2">
              <span>Autonomous Workflows</span>
              <span className="text-xs px-2.5 py-0.5 rounded-full bg-cyan-500/10 text-cyan-400 border border-cyan-500/20 font-medium">
                Phase 7
              </span>
            </h1>
            <p className="text-sm text-slate-400">
              Goal-driven autonomous execution, verified tool actions, and human-in-the-loop safety controls.
            </p>
          </div>
        </div>

        <div className="flex items-center space-x-3">
          <button
            onClick={() => setActiveTab('planner')}
            className="flex items-center space-x-2 px-3.5 py-2 bg-cyan-600 hover:bg-cyan-500 text-white rounded-lg text-sm font-medium transition shadow-sm"
          >
            <Plus className="w-4 h-4" />
            <span>New Workflow</span>
          </button>
          <button
            onClick={loadAllData}
            disabled={loading || actionLoading}
            className="p-2 text-slate-400 hover:text-white bg-slate-900 border border-slate-800 hover:border-slate-700 rounded-lg transition"
            title="Refresh System State"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin text-cyan-400' : ''}`} />
          </button>
        </div>
      </div>

      {/* Notifications / Alerts */}
      {error && (
        <div className="p-4 bg-red-950/40 border border-red-800/60 rounded-xl text-red-300 text-sm flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <AlertTriangle className="w-4 h-4 text-red-400 shrink-0" />
            <span>{error}</span>
          </div>
          <button onClick={() => setError(null)} className="text-red-400 hover:text-white">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {successMsg && (
        <div className="p-4 bg-emerald-950/40 border border-emerald-800/60 rounded-xl text-emerald-300 text-sm flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <Check className="w-4 h-4 text-emerald-400 shrink-0" />
            <span>{successMsg}</span>
          </div>
          <button onClick={() => setSuccessMsg(null)} className="text-emerald-400 hover:text-white">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* 7-Tab Navigation Bar */}
      <div className="flex border-b border-slate-800 space-x-1 overflow-x-auto pb-px">
        {[
          { id: 'overview', label: 'Overview', icon: LayoutDashboard },
          { id: 'active', label: `Active (${activeWorkflowsList.length})`, icon: Play },
          { id: 'planner', label: 'Workflow Planner', icon: Sparkles },
          { id: 'approvals', label: `Approval Queue (${approvals.length})`, icon: ShieldAlert, badge: approvals.length },
          { id: 'history', label: 'Execution History', icon: History },
          { id: 'templates', label: 'Templates', icon: FileCode2 },
          { id: 'schedules', label: 'Automation Settings', icon: CalendarClock },
        ].map((tab) => {
          const Icon = tab.icon;
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id as TabType)}
              className={`flex items-center space-x-2 px-4 py-2.5 text-sm font-medium border-b-2 whitespace-nowrap transition ${
                isActive
                  ? 'border-cyan-500 text-cyan-400 bg-cyan-950/20'
                  : 'border-transparent text-slate-400 hover:text-slate-200 hover:border-slate-700'
              }`}
            >
              <Icon className="w-4 h-4" />
              <span>{tab.label}</span>
              {tab.badge && tab.badge > 0 ? (
                <span className="ml-1.5 px-2 py-0.5 text-xs bg-amber-500/20 text-amber-300 rounded-full border border-amber-500/30">
                  {tab.badge}
                </span>
              ) : null}
            </button>
          );
        })}
      </div>

      {/* TAB 1: OVERVIEW */}
      {activeTab === 'overview' && (
        <div className="space-y-6">
          {/* Metrics Cards */}
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
            <div className="p-4 bg-slate-900/60 border border-slate-800 rounded-xl">
              <div className="flex items-center justify-between text-slate-400 text-xs">
                <span>Active Workflows</span>
                <Activity className="w-4 h-4 text-cyan-400" />
              </div>
              <div className="mt-2 text-2xl font-bold text-white">{overview?.active_workflows_count ?? activeWorkflowsList.length}</div>
              <p className="text-xs text-slate-500 mt-1">Currently running or ready</p>
            </div>

            <div className="p-4 bg-slate-900/60 border border-slate-800 rounded-xl">
              <div className="flex items-center justify-between text-slate-400 text-xs">
                <span>Pending Approvals</span>
                <ShieldAlert className="w-4 h-4 text-amber-400" />
              </div>
              <div className="mt-2 text-2xl font-bold text-amber-300">{overview?.pending_approvals_count ?? approvals.length}</div>
              <p className="text-xs text-slate-500 mt-1">Requires human confirmation</p>
            </div>

            <div className="p-4 bg-slate-900/60 border border-slate-800 rounded-xl">
              <div className="flex items-center justify-between text-slate-400 text-xs">
                <span>Completed Today</span>
                <CheckCircle2 className="w-4 h-4 text-emerald-400" />
              </div>
              <div className="mt-2 text-2xl font-bold text-emerald-300">{overview?.completed_today_count ?? 0}</div>
              <p className="text-xs text-slate-500 mt-1">Verified execution runs</p>
            </div>

            <div className="p-4 bg-slate-900/60 border border-slate-800 rounded-xl">
              <div className="flex items-center justify-between text-slate-400 text-xs">
                <span>Available Tools</span>
                <Layers className="w-4 h-4 text-indigo-400" />
              </div>
              <div className="mt-2 text-2xl font-bold text-indigo-300">{overview?.available_tools_count ?? tools.length}</div>
              <p className="text-xs text-slate-500 mt-1">Allowlisted capabilities</p>
            </div>
          </div>

          {/* Quick Start / Goal Prompt */}
          <div className="p-5 bg-gradient-to-r from-slate-900 via-slate-900/80 to-cyan-950/30 border border-slate-800 rounded-xl">
            <h3 className="text-sm font-semibold text-white flex items-center space-x-2">
              <Sparkles className="w-4 h-4 text-cyan-400" />
              <span>Prompt the Autonomous Assistant</span>
            </h3>
            <p className="text-xs text-slate-400 mt-1">
              Provide a high-level goal. HEVIKA will break it down into executable steps and request confirmation for sensitive operations.
            </p>
            <form onSubmit={handleCreateWorkflow} className="mt-4 flex gap-3">
              <input
                type="text"
                placeholder='e.g., "Prepare my workspace by launching Notepad and checking RAM"'
                value={goalInput}
                onChange={(e) => setGoalInput(e.target.value)}
                className="flex-1 bg-slate-950 border border-slate-700/60 rounded-lg px-4 py-2.5 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-cyan-500"
              />
              <button
                type="submit"
                disabled={actionLoading || !goalInput.trim()}
                className="px-5 py-2.5 bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 text-white rounded-lg text-sm font-medium transition flex items-center space-x-2 shadow-sm"
              >
                <span>Plan & Run</span>
                <ArrowRight className="w-4 h-4" />
              </button>
            </form>
          </div>

          {/* Recent Workflows */}
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-white">Recent Workflows</h3>
              <button
                onClick={() => setActiveTab('history')}
                className="text-xs text-cyan-400 hover:underline flex items-center space-x-1"
              >
                <span>View all</span>
                <ArrowRight className="w-3 h-3" />
              </button>
            </div>

            {workflows.length === 0 ? (
              <div className="p-8 text-center bg-slate-900/30 border border-slate-800/80 rounded-xl text-slate-500 text-sm">
                No workflows created yet. Prompt HEVIKA above to plan your first autonomous workflow.
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {workflows.slice(0, 4).map((wf) => (
                  <div
                    key={wf.id}
                    onClick={() => {
                      setSelectedWorkflow(wf);
                    }}
                    className="p-4 bg-slate-900/60 hover:bg-slate-900 border border-slate-800/80 hover:border-slate-700 rounded-xl cursor-pointer transition space-y-3"
                  >
                    <div className="flex items-start justify-between">
                      <div>
                        <h4 className="text-sm font-semibold text-white line-clamp-1">{wf.title}</h4>
                        <p className="text-xs text-slate-400 line-clamp-1 mt-0.5">{wf.goal}</p>
                      </div>
                      <span
                        className={`text-xs px-2.5 py-0.5 rounded-full font-medium border ${
                          wf.status === 'Completed'
                            ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                            : wf.status === 'Running'
                            ? 'bg-cyan-500/10 text-cyan-400 border-cyan-500/20'
                            : wf.status === 'Awaiting Approval'
                            ? 'bg-amber-500/10 text-amber-400 border-amber-500/20'
                            : 'bg-slate-800 text-slate-300 border-slate-700'
                        }`}
                      >
                        {wf.status}
                      </span>
                    </div>

                    <div className="w-full bg-slate-950 rounded-full h-1.5 overflow-hidden">
                      <div
                        className="bg-cyan-500 h-1.5 transition-all duration-300"
                        style={{
                          width: `${wf.total_steps > 0 ? (wf.completed_steps / wf.total_steps) * 100 : 0}%`,
                        }}
                      />
                    </div>

                    <div className="flex items-center justify-between text-xs text-slate-500">
                      <span>
                        Steps: {wf.completed_steps} / {wf.total_steps}
                      </span>
                      <span>{new Date(wf.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 2: ACTIVE WORKFLOWS */}
      {activeTab === 'active' && (
        <div className="space-y-6">
          {activeWorkflowsList.length === 0 ? (
            <div className="p-12 text-center bg-slate-900/30 border border-slate-800 rounded-xl text-slate-400 space-y-3">
              <CheckCircle2 className="w-10 h-10 text-emerald-400 mx-auto" />
              <p className="text-base font-medium text-white">No Active Workflows Running</p>
              <p className="text-sm text-slate-500">All planned workflows have finished or been resolved.</p>
              <button
                onClick={() => setActiveTab('planner')}
                className="mt-2 inline-flex items-center space-x-2 px-4 py-2 bg-cyan-600 hover:bg-cyan-500 text-white rounded-lg text-sm font-medium transition"
              >
                <Plus className="w-4 h-4" />
                <span>Launch New Workflow</span>
              </button>
            </div>
          ) : (
            <div className="space-y-4">
              {activeWorkflowsList.map((wf) => (
                <div key={wf.id} className="p-5 bg-slate-900/70 border border-slate-800 rounded-xl space-y-4">
                  <div className="flex items-start justify-between">
                    <div>
                      <div className="flex items-center space-x-2">
                        <h3 className="text-base font-semibold text-white">{wf.title}</h3>
                        <span
                          className={`text-xs px-2.5 py-0.5 rounded-full font-medium border ${
                            wf.status === 'Running'
                              ? 'bg-cyan-500/10 text-cyan-400 border-cyan-500/20 animate-pulse'
                              : wf.status === 'Awaiting Approval'
                              ? 'bg-amber-500/10 text-amber-400 border-amber-500/20'
                              : 'bg-slate-800 text-slate-300 border-slate-700'
                          }`}
                        >
                          {wf.status}
                        </span>
                      </div>
                      <p className="text-xs text-slate-400 mt-1">{wf.goal}</p>
                    </div>

                    <div className="flex items-center space-x-2">
                      {wf.status === 'Running' ? (
                        <button
                          onClick={() => handlePauseWorkflow(wf.id)}
                          disabled={actionLoading}
                          className="px-3 py-1.5 bg-slate-800 hover:bg-slate-700 text-white text-xs rounded-lg font-medium transition flex items-center space-x-1.5"
                        >
                          <Pause className="w-3.5 h-3.5 text-amber-400" />
                          <span>Pause</span>
                        </button>
                      ) : (
                        <button
                          onClick={() => handleRunWorkflow(wf.id)}
                          disabled={actionLoading}
                          className="px-3 py-1.5 bg-cyan-600 hover:bg-cyan-500 text-white text-xs rounded-lg font-medium transition flex items-center space-x-1.5"
                        >
                          <Play className="w-3.5 h-3.5" />
                          <span>Run / Resume</span>
                        </button>
                      )}

                      <button
                        onClick={() => handleCancelWorkflow(wf.id)}
                        disabled={actionLoading}
                        className="px-3 py-1.5 bg-slate-800 hover:bg-red-950 text-slate-400 hover:text-red-300 text-xs rounded-lg font-medium transition flex items-center space-x-1.5"
                      >
                        <XCircle className="w-3.5 h-3.5" />
                        <span>Cancel</span>
                      </button>
                    </div>
                  </div>

                  {/* Progress bar */}
                  <div className="space-y-1.5">
                    <div className="flex items-center justify-between text-xs text-slate-400">
                      <span>Execution Progress</span>
                      <span>
                        {wf.completed_steps} of {wf.total_steps} steps
                      </span>
                    </div>
                    <div className="w-full bg-slate-950 rounded-full h-2 overflow-hidden border border-slate-800">
                      <div
                        className="bg-cyan-500 h-2 transition-all duration-300"
                        style={{
                          width: `${wf.total_steps > 0 ? (wf.completed_steps / wf.total_steps) * 100 : 0}%`,
                        }}
                      />
                    </div>
                  </div>

                  {/* Step Breakdown */}
                  {wf.plan && wf.plan.length > 0 && (
                    <div className="space-y-2 pt-2 border-t border-slate-800/80">
                      <h4 className="text-xs font-semibold text-slate-300 uppercase tracking-wider">Workflow Steps</h4>
                      <div className="space-y-2">
                        {wf.plan.map((step) => (
                          <div
                            key={step.id}
                            className={`p-3 rounded-lg border text-xs flex items-center justify-between ${
                              step.status === 'completed'
                                ? 'bg-emerald-950/20 border-emerald-800/40 text-emerald-300'
                                : step.status === 'running'
                                ? 'bg-cyan-950/20 border-cyan-800/40 text-cyan-300'
                                : step.status === 'awaiting_approval'
                                ? 'bg-amber-950/30 border-amber-800/50 text-amber-300'
                                : 'bg-slate-950/50 border-slate-800 text-slate-400'
                            }`}
                          >
                            <div className="flex items-center space-x-3">
                              <span className="font-mono px-1.5 py-0.5 rounded bg-slate-900 border border-slate-800 text-slate-300">
                                #{step.step_number}
                              </span>
                              <div>
                                <div className="font-medium text-white flex items-center space-x-1.5">
                                  <span>{step.title}</span>
                                  {step.is_sensitive && (
                                    <span className="text-[10px] px-1.5 py-0.5 bg-amber-500/20 text-amber-300 border border-amber-500/30 rounded font-normal">
                                      Sensitive
                                    </span>
                                  )}
                                </div>
                                <div className="text-[11px] text-slate-400 mt-0.5">
                                  Tool: <code className="text-cyan-400">{step.tool_name}</code>
                                  {step.verification_details && <span> — {step.verification_details}</span>}
                                </div>
                              </div>
                            </div>

                            <span
                              className={`px-2 py-0.5 rounded text-[11px] uppercase font-semibold ${
                                step.status === 'completed'
                                  ? 'text-emerald-400'
                                  : step.status === 'awaiting_approval'
                                  ? 'text-amber-400 animate-pulse'
                                  : 'text-slate-400'
                              }`}
                            >
                              {step.status}
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* TAB 3: WORKFLOW PLANNER */}
      {activeTab === 'planner' && (
        <div className="max-w-2xl mx-auto space-y-6">
          <div className="p-6 bg-slate-900/70 border border-slate-800 rounded-xl space-y-5">
            <div>
              <h3 className="text-base font-semibold text-white flex items-center space-x-2">
                <Sparkles className="w-5 h-5 text-cyan-400" />
                <span>Intelligent Workflow Planner</span>
              </h3>
              <p className="text-xs text-slate-400 mt-1">
                Describe your goal in plain English. HEVIKA analyzes available tools, checks permissions, resolves dependencies, and formulates an atomic multi-step plan.
              </p>
            </div>

            <form onSubmit={handleCreateWorkflow} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1.5">Title (Optional)</label>
                <input
                  type="text"
                  placeholder="e.g., Workspace Morning Prep"
                  value={titleInput}
                  onChange={(e) => setTitleInput(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3.5 py-2 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-cyan-500"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1.5">User Goal / Instruction *</label>
                <textarea
                  rows={4}
                  placeholder="e.g., Check my system, find large files in Downloads, and compile an organized summary."
                  value={goalInput}
                  onChange={(e) => setGoalInput(e.target.value)}
                  className="w-full bg-slate-950 border border-slate-700 rounded-lg p-3.5 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-cyan-500 resize-none"
                  required
                />
              </div>

              <div className="flex items-center space-x-2">
                <input
                  type="checkbox"
                  id="autoStart"
                  checked={autoStartPlan}
                  onChange={(e) => setAutoStartPlan(e.target.checked)}
                  className="rounded bg-slate-950 border-slate-700 text-cyan-600 focus:ring-0 w-4 h-4"
                />
                <label htmlFor="autoStart" className="text-xs text-slate-300 cursor-pointer">
                  Auto-start workflow immediately after plan formulation
                </label>
              </div>

              <button
                type="submit"
                disabled={actionLoading || !goalInput.trim()}
                className="w-full py-2.5 bg-cyan-600 hover:bg-cyan-500 disabled:opacity-50 text-white rounded-lg text-sm font-medium transition flex items-center justify-center space-x-2 shadow-sm"
              >
                {actionLoading ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
                <span>Formulate & Execute Plan</span>
              </button>
            </form>
          </div>
        </div>
      )}

      {/* TAB 4: APPROVAL QUEUE */}
      {activeTab === 'approvals' && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-base font-semibold text-white flex items-center space-x-2">
                <ShieldAlert className="w-5 h-5 text-amber-400" />
                <span>Human-in-the-Loop Approval Queue</span>
              </h3>
              <p className="text-xs text-slate-400 mt-0.5">
                Explicit confirmation is mandatory for destructive or sensitive operations before tools can execute.
              </p>
            </div>
            <span className="text-xs text-slate-500">Tokens valid for 60 seconds</span>
          </div>

          {approvals.length === 0 ? (
            <div className="p-12 text-center bg-slate-900/30 border border-slate-800 rounded-xl text-slate-400 space-y-2">
              <Check className="w-8 h-8 text-emerald-400 mx-auto" />
              <p className="text-sm font-medium text-white">No Pending Approvals</p>
              <p className="text-xs text-slate-500">All workflow actions are verified or awaiting scheduling.</p>
            </div>
          ) : (
            <div className="space-y-3">
              {approvals.map((appr) => (
                <div
                  key={appr.id}
                  className="p-5 bg-slate-900/80 border border-amber-800/40 rounded-xl space-y-3 shadow-lg"
                >
                  <div className="flex items-start justify-between">
                    <div>
                      <div className="flex items-center space-x-2">
                        <span className="text-xs px-2 py-0.5 rounded font-semibold uppercase bg-amber-500/20 text-amber-300 border border-amber-500/30">
                          {appr.risk_level} Risk
                        </span>
                        <h4 className="text-sm font-semibold text-white">{appr.action_summary}</h4>
                      </div>
                      <p className="text-xs text-slate-400 mt-1">
                        Workflow: <code className="text-cyan-400">{appr.workflow_id}</code> | Tool:{' '}
                        <code className="text-slate-300">{appr.action_type}</code>
                      </p>
                    </div>

                    <div className="flex items-center space-x-2">
                      <button
                        onClick={() => handleDecideApproval(appr.confirmation_token, 'approve')}
                        disabled={actionLoading}
                        className="px-3.5 py-1.5 bg-emerald-600 hover:bg-emerald-500 text-white text-xs rounded-lg font-medium transition flex items-center space-x-1 shadow-sm"
                      >
                        <Check className="w-3.5 h-3.5" />
                        <span>Approve Action</span>
                      </button>
                      <button
                        onClick={() => handleDecideApproval(appr.confirmation_token, 'reject')}
                        disabled={actionLoading}
                        className="px-3.5 py-1.5 bg-slate-800 hover:bg-red-950 text-slate-300 hover:text-red-300 text-xs rounded-lg font-medium transition flex items-center space-x-1"
                      >
                        <X className="w-3.5 h-3.5" />
                        <span>Reject</span>
                      </button>
                    </div>
                  </div>

                  <div className="p-3 bg-slate-950 border border-slate-800 rounded-lg text-xs font-mono text-slate-300">
                    <span className="text-slate-500 select-none">Parameters: </span>
                    {JSON.stringify(appr.parameters, null, 2)}
                  </div>

                  <div className="flex items-center justify-between text-[11px] text-slate-500">
                    <span>Token: {appr.confirmation_token.substring(0, 16)}...</span>
                    <span>Expires: {new Date(appr.expires_at).toLocaleTimeString()}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* TAB 5: EXECUTION HISTORY */}
      {activeTab === 'history' && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-base font-semibold text-white">Workflow Execution History</h3>
            <span className="text-xs text-slate-500">Showing {historyWorkflowsList.length} past runs</span>
          </div>

          {historyWorkflowsList.length === 0 ? (
            <div className="p-8 text-center bg-slate-900/30 border border-slate-800 rounded-xl text-slate-500 text-sm">
              No historical workflow runs found.
            </div>
          ) : (
            <div className="space-y-3">
              {historyWorkflowsList.map((wf) => (
                <div key={wf.id} className="p-4 bg-slate-900/60 border border-slate-800 rounded-xl space-y-3">
                  <div className="flex items-start justify-between">
                    <div>
                      <div className="flex items-center space-x-2">
                        <h4 className="text-sm font-semibold text-white">{wf.title}</h4>
                        <span
                          className={`text-xs px-2 py-0.5 rounded font-medium border ${
                            wf.status === 'Completed'
                              ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                              : wf.status === 'Failed'
                              ? 'bg-red-500/10 text-red-400 border-red-500/20'
                              : 'bg-slate-800 text-slate-400 border-slate-700'
                          }`}
                        >
                          {wf.status}
                        </span>
                      </div>
                      <p className="text-xs text-slate-400 mt-0.5">{wf.goal}</p>
                    </div>

                    <div className="text-xs text-slate-500 text-right">
                      <div>Steps: {wf.completed_steps}/{wf.total_steps}</div>
                      <div>{new Date(wf.created_at).toLocaleDateString()} {new Date(wf.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</div>
                    </div>
                  </div>

                  {wf.final_report && (
                    <div className="p-3 bg-slate-950/70 border border-slate-800/80 rounded-lg text-xs text-slate-300 font-mono whitespace-pre-wrap">
                      {wf.final_report}
                    </div>
                  )}

                  {wf.error_message && (
                    <div className="p-3 bg-red-950/30 border border-red-800/40 rounded-lg text-xs text-red-300">
                      Error: {wf.error_message}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* TAB 6: WORKFLOW TEMPLATES */}
      {activeTab === 'templates' && (
        <div className="space-y-4">
          <div>
            <h3 className="text-base font-semibold text-white">Built-in Autonomous Templates</h3>
            <p className="text-xs text-slate-400 mt-0.5">
              Pre-configured multi-step workflows designed for common personal and development tasks.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {templates.map((tmpl) => (
              <div
                key={tmpl.id}
                className="p-5 bg-slate-900/60 border border-slate-800 hover:border-slate-700 rounded-xl space-y-3 transition flex flex-col justify-between"
              >
                <div>
                  <div className="flex items-center justify-between">
                    <span className="text-xs px-2 py-0.5 rounded font-medium bg-slate-800 text-cyan-400 border border-slate-700 capitalize">
                      {tmpl.category}
                    </span>
                    <span className="text-[11px] text-slate-500">Built-in</span>
                  </div>
                  <h4 className="text-sm font-semibold text-white mt-2">{tmpl.title}</h4>
                  <p className="text-xs text-slate-400 mt-1">{tmpl.description}</p>
                </div>

                <div className="pt-2 border-t border-slate-800/80 flex items-center justify-between">
                  <span className="text-[11px] text-slate-500 font-mono">{tmpl.id}</span>
                  <button
                    onClick={() => handleInstantiateTemplate(tmpl)}
                    disabled={actionLoading}
                    className="px-3.5 py-1.5 bg-cyan-600 hover:bg-cyan-500 text-white rounded-lg text-xs font-medium transition flex items-center space-x-1.5 shadow-sm"
                  >
                    <Play className="w-3.5 h-3.5" />
                    <span>Run Template</span>
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 7: AUTOMATION SETTINGS & SCHEDULES */}
      {activeTab === 'schedules' && (
        <div className="space-y-5">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-base font-semibold text-white flex items-center space-x-2">
                <CalendarClock className="w-5 h-5 text-cyan-400" />
                <span>Scheduled & Recurring Workflows</span>
              </h3>
              <p className="text-xs text-slate-400 mt-0.5">
                Automated periodic executions that re-validate permissions prior to every run.
              </p>
            </div>

            <div className="flex items-center space-x-2">
              <button
                onClick={handleDispatchDueSchedules}
                disabled={actionLoading}
                className="px-3 py-1.5 bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs rounded-lg font-medium transition flex items-center space-x-1.5"
              >
                <Clock className="w-3.5 h-3.5" />
                <span>Check Due Now</span>
              </button>
              <button
                onClick={() => setShowScheduleModal(true)}
                className="px-3.5 py-1.5 bg-cyan-600 hover:bg-cyan-500 text-white text-xs rounded-lg font-medium transition flex items-center space-x-1.5 shadow-sm"
              >
                <Plus className="w-3.5 h-3.5" />
                <span>New Schedule</span>
              </button>
            </div>
          </div>

          {schedules.length === 0 ? (
            <div className="p-10 text-center bg-slate-900/30 border border-slate-800 rounded-xl text-slate-400 space-y-2">
              <CalendarClock className="w-8 h-8 text-cyan-400 mx-auto" />
              <p className="text-sm font-medium text-white">No Active Automation Schedules</p>
              <p className="text-xs text-slate-500">Configure recurring workflow schedules to run unattended daily or weekly.</p>
            </div>
          ) : (
            <div className="space-y-3">
              {schedules.map((sch) => (
                <div
                  key={sch.id}
                  className="p-4 bg-slate-900/60 border border-slate-800 rounded-xl flex items-center justify-between"
                >
                  <div>
                    <div className="flex items-center space-x-2">
                      <h4 className="text-sm font-semibold text-white">{sch.title}</h4>
                      <span className="text-xs px-2 py-0.5 rounded font-medium bg-slate-800 text-slate-300 border border-slate-700 capitalize">
                        {sch.schedule_type}
                      </span>
                    </div>
                    <p className="text-xs text-slate-400 mt-1">{sch.goal}</p>
                    <p className="text-[11px] text-slate-500 mt-1">
                      Next execution: {new Date(sch.next_run_at).toLocaleString()}
                    </p>
                  </div>

                  <div className="flex items-center space-x-3">
                    <button
                      onClick={() => handleToggleSchedule(sch.id, sch.is_active)}
                      className={`text-xs px-3 py-1 rounded-full font-medium transition ${
                        sch.is_active
                          ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30'
                          : 'bg-slate-800 text-slate-400 border border-slate-700'
                      }`}
                    >
                      {sch.is_active ? 'Active' : 'Disabled'}
                    </button>
                    <button
                      onClick={() => handleDeleteSchedule(sch.id)}
                      className="p-1.5 text-slate-400 hover:text-red-400 transition"
                      title="Delete Schedule"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* Schedule Creation Modal */}
          {showScheduleModal && (
            <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4 z-50">
              <div className="bg-slate-900 border border-slate-800 rounded-xl max-w-md w-full p-6 space-y-4 shadow-xl">
                <div className="flex items-center justify-between border-b border-slate-800 pb-3">
                  <h3 className="text-sm font-semibold text-white">Create Automation Schedule</h3>
                  <button onClick={() => setShowScheduleModal(false)} className="text-slate-400 hover:text-white">
                    <X className="w-4 h-4" />
                  </button>
                </div>

                <form onSubmit={handleCreateSchedule} className="space-y-4">
                  <div>
                    <label className="block text-xs font-medium text-slate-300 mb-1">Title</label>
                    <input
                      type="text"
                      placeholder="e.g., Daily System Audit"
                      value={scheduleTitle}
                      onChange={(e) => setScheduleTitle(e.target.value)}
                      className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-cyan-500"
                      required
                    />
                  </div>

                  <div>
                    <label className="block text-xs font-medium text-slate-300 mb-1">Goal / Instruction</label>
                    <textarea
                      rows={3}
                      placeholder="e.g., Audit system resource health and deliver an alert summary."
                      value={scheduleGoal}
                      onChange={(e) => setScheduleGoal(e.target.value)}
                      className="w-full bg-slate-950 border border-slate-700 rounded-lg p-3 text-sm text-white focus:outline-none focus:border-cyan-500 resize-none"
                      required
                    />
                  </div>

                  <div>
                    <label className="block text-xs font-medium text-slate-300 mb-1">Schedule Frequency</label>
                    <select
                      value={scheduleType}
                      onChange={(e: any) => setScheduleType(e.target.value)}
                      className="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-cyan-500"
                    >
                      <option value="once">Once (One-time)</option>
                      <option value="daily">Daily (Every 24 Hours)</option>
                      <option value="weekly">Weekly (Every 7 Days)</option>
                    </select>
                  </div>

                  <div className="flex justify-end space-x-2 pt-2">
                    <button
                      type="button"
                      onClick={() => setShowScheduleModal(false)}
                      className="px-4 py-2 bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs rounded-lg font-medium transition"
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      disabled={actionLoading}
                      className="px-4 py-2 bg-cyan-600 hover:bg-cyan-500 text-white text-xs rounded-lg font-medium transition"
                    >
                      Create Schedule
                    </button>
                  </div>
                </form>
              </div>
            </div>
          )}

          {/* Workflow Inspection Detail Modal */}
          {selectedWorkflow && (
            <div className="fixed inset-0 bg-black/60 backdrop-blur-sm z-50 flex items-center justify-center p-4">
              <div className="bg-slate-900 border border-slate-800 rounded-xl max-w-2xl w-full p-6 space-y-4 shadow-xl max-h-[85vh] overflow-y-auto">
                <div className="flex items-start justify-between">
                  <div>
                    <div className="flex items-center space-x-2">
                      <h3 className="text-lg font-semibold text-white">{selectedWorkflow.title}</h3>
                      <span className="text-xs px-2.5 py-0.5 rounded-full font-medium bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
                        {selectedWorkflow.status}
                      </span>
                    </div>
                    <p className="text-xs text-slate-400 mt-1">{selectedWorkflow.goal}</p>
                  </div>
                  <button
                    onClick={() => setSelectedWorkflow(null)}
                    className="text-slate-400 hover:text-white p-1"
                  >
                    <X className="w-5 h-5" />
                  </button>
                </div>

                <div className="grid grid-cols-3 gap-3 p-3 bg-slate-950/60 rounded-lg border border-slate-800/80 text-xs">
                  <div>
                    <span className="text-slate-500 block">Total Steps</span>
                    <span className="text-white font-medium">{selectedWorkflow.total_steps}</span>
                  </div>
                  <div>
                    <span className="text-slate-500 block">Completed</span>
                    <span className="text-emerald-400 font-medium">{selectedWorkflow.completed_steps}</span>
                  </div>
                  <div>
                    <span className="text-slate-500 block">Created</span>
                    <span className="text-slate-300 font-medium">
                      {new Date(selectedWorkflow.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                    </span>
                  </div>
                </div>

                {selectedWorkflow.plan && selectedWorkflow.plan.length > 0 && (
                  <div className="space-y-2">
                    <h4 className="text-xs font-semibold text-slate-300 uppercase tracking-wider">Workflow Steps</h4>
                    <div className="space-y-2">
                      {selectedWorkflow.plan.map((st: WorkflowStepModel) => (
                        <div key={st.id} className="p-3 bg-slate-950/80 border border-slate-800 rounded-lg space-y-1">
                          <div className="flex items-center justify-between text-xs">
                            <span className="font-medium text-white">
                              {st.step_number}. {st.title}
                            </span>
                            <span className="text-[11px] text-cyan-400 font-mono">{st.status}</span>
                          </div>
                          <p className="text-[11px] text-slate-400">{st.description}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <div className="flex justify-end pt-2">
                  <button
                    onClick={() => setSelectedWorkflow(null)}
                    className="px-4 py-2 bg-slate-800 hover:bg-slate-700 text-white text-xs rounded-lg font-medium transition"
                  >
                    Close Inspector
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
