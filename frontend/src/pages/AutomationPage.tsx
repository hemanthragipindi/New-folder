import React, { useState } from 'react';
import {
  Workflow,
  Play,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  Pause,
  RefreshCw,
  Terminal,
  Shield,
  Layers,
} from 'lucide-react';
import { SectionHeader } from '../components/SectionHeader';
import { apiService } from '../services/api';
import {
  ActionExecutionResult,
  WorkflowExecutionResult,
  WorkflowStepRequest,
} from '../types';

interface PresetWorkflow {
  id: string;
  name: string;
  description: string;
  category: string;
  steps: WorkflowStepRequest[];
}

const PRESET_WORKFLOWS: PresetWorkflow[] = [
  {
    id: 'wf_diagnostic',
    name: 'Diagnostic Health & Memory Audit',
    description: 'Sequentially samples live CPU/RAM metrics, queries storage partitions, and posts a Windows toast alert.',
    category: 'System Diagnostics',
    steps: [
      {
        step_id: 's1',
        name: 'Query System Telemetry',
        action_type: 'get_telemetry',
        parameters: { refresh: true },
      },
      {
        step_id: 's2',
        name: 'Inspect Hardware Specs & Storage',
        action_type: 'get_hardware_info',
        parameters: {},
      },
      {
        step_id: 's3',
        name: 'Send Desktop Audit Toast',
        action_type: 'send_notification',
        parameters: {
          title: 'Health Audit Complete',
          message: 'System hardware and memory diagnostics completed successfully.',
          type: 'success',
        },
      },
    ],
  },
  {
    id: 'wf_calc_ram',
    name: 'App Launch & Performance Check',
    description: 'Safely launches Windows Calculator and simultaneously reads live system RAM utilization.',
    category: 'Application Automation',
    steps: [
      {
        step_id: 's1',
        name: 'Launch Calculator',
        action_type: 'open_app',
        parameters: { app_name: 'Calculator' },
      },
      {
        step_id: 's2',
        name: 'Verify Memory Footprint',
        action_type: 'get_telemetry',
        parameters: {},
      },
    ],
  },
  {
    id: 'wf_find_docs',
    name: 'Multi-Directory Document Discovery',
    description: 'Scans for PDF documents in Downloads and Documents approved user boundaries.',
    category: 'File Intelligence',
    steps: [
      {
        step_id: 's1',
        name: 'Search PDFs in Downloads',
        action_type: 'search_files',
        parameters: { extension: '.pdf', directory_id: 'downloads', max_results: 10 },
      },
      {
        step_id: 's2',
        name: 'Search Documents in Workspace',
        action_type: 'search_files',
        parameters: { extension: '.md', directory_id: 'workspace_project', max_results: 10 },
      },
    ],
  },
  {
    id: 'wf_folder_create',
    name: 'Safe Project Workspace Provisioning',
    description: 'Creates a dedicated folder in Documents and confirms its location in the directory tree.',
    category: 'Workspace Organization',
    steps: [
      {
        step_id: 's1',
        name: 'Create Project Folder',
        action_type: 'create_folder',
        parameters: { folder_name: 'HEVIKA Project Archive', parent_directory_id: 'documents' },
      },
      {
        step_id: 's2',
        name: 'Confirm Created Folder',
        action_type: 'search_files',
        parameters: { query: 'Project Archive', directory_id: 'documents' },
      },
    ],
  },
];

export const AutomationPage: React.FC = () => {
  const [selectedWorkflow, setSelectedWorkflow] = useState<PresetWorkflow>(PRESET_WORKFLOWS[0]);
  const [workflowResult, setWorkflowResult] = useState<WorkflowExecutionResult | null>(null);
  const [isRunningWorkflow, setIsRunningWorkflow] = useState<boolean>(false);

  // Single Action Direct Console
  const [directActionType, setDirectActionType] = useState<string>('get_telemetry');
  const [directActionParams, setDirectActionParams] = useState<string>('{}');
  const [directActionResult, setDirectActionResult] = useState<ActionExecutionResult | null>(null);
  const [isRunningDirect, setIsRunningDirect] = useState<boolean>(false);
  const [directError, setDirectError] = useState<string | null>(null);

  const handleRunWorkflow = async () => {
    setIsRunningWorkflow(true);
    setWorkflowResult(null);
    try {
      const res = await apiService.executeWorkflow(
        selectedWorkflow.name,
        selectedWorkflow.steps
      );
      setWorkflowResult(res);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setWorkflowResult({
        workflow_name: selectedWorkflow.name,
        status: 'FAILED',
        success: false,
        total_steps: selectedWorkflow.steps.length,
        completed_steps: 0,
        failed_step_index: 0,
        step_results: [],
        summary: `Execution error: ${msg}`,
      });
    } finally {
      setIsRunningWorkflow(false);
    }
  };

  const handleRunDirectAction = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsRunningDirect(true);
    setDirectActionResult(null);
    setDirectError(null);
    try {
      let parsed = {};
      try {
        parsed = JSON.parse(directActionParams);
      } catch (e) {
        throw new Error('Parameters must be valid JSON');
      }

      const res = await apiService.executeAction(directActionType, parsed);
      setDirectActionResult(res);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setDirectError(msg);
    } finally {
      setIsRunningDirect(false);
    }
  };

  const getStepStatusIcon = (status: string) => {
    switch (status) {
      case 'EXECUTED':
        return <CheckCircle2 className="w-4 h-4 text-emerald-400" />;
      case 'FAILED':
        return <XCircle className="w-4 h-4 text-rose-400" />;
      case 'REJECTED':
        return <AlertTriangle className="w-4 h-4 text-amber-400" />;
      case 'PENDING_CONFIRMATION':
        return <Pause className="w-4 h-4 text-cyan-400 animate-pulse" />;
      default:
        return <RefreshCw className="w-4 h-4 text-slate-500" />;
    }
  };

  return (
    <div className="space-y-6 animate-fadeIn">
      <SectionHeader
        icon={Workflow}
        title="Controlled Desktop Automation"
        subtitle="Multi-step declarative workflows, allowlisted desktop actions, and fail-fast execution engine"
      />

      {/* Fail-Fast Architecture Guarantee Banner */}
      <div className="p-4 rounded-2xl bg-cyan-950/30 border border-cyan-800/60 flex items-start gap-3.5 text-xs font-mono">
        <Shield className="w-5 h-5 text-cyan-400 shrink-0 mt-0.5" />
        <div className="space-y-1 text-slate-300">
          <span className="font-bold text-white uppercase tracking-wider block">
            HEVIKA Controlled Automation Protocol
          </span>
          <p className="leading-relaxed text-slate-400">
            Every step is independently validated before execution against an explicit allowlist.
            If any step fails or is denied, the entire sequence stops immediately.
            Sensitive operations trigger confirmation tokens before execution.
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Preset Workflows Selector & Executor */}
        <div className="lg:col-span-2 space-y-6">
          <div className="hevika-glass rounded-2xl p-6 border-slate-800/80 space-y-5">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <h4 className="text-sm font-semibold text-white flex items-center gap-2">
                <Layers className="w-4 h-4 text-cyan-400" /> Multi-Step Workflow Pipelines
              </h4>
              <span className="text-xs font-mono text-slate-500">
                {PRESET_WORKFLOWS.length} Built-in Presets
              </span>
            </div>

            {/* Workflow Card Selector */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {PRESET_WORKFLOWS.map((wf) => (
                <button
                  key={wf.id}
                  onClick={() => {
                    setSelectedWorkflow(wf);
                    setWorkflowResult(null);
                  }}
                  className={`p-4 rounded-xl text-left transition-all border ${
                    selectedWorkflow.id === wf.id
                      ? 'bg-cyan-950/40 border-cyan-500/60 shadow-lg shadow-cyan-950/50'
                      : 'bg-slate-900/60 border-slate-800 hover:bg-slate-800/60'
                  }`}
                >
                  <span className="text-[10px] font-mono uppercase font-bold text-cyan-400 block mb-1">
                    {wf.category}
                  </span>
                  <h5 className="font-semibold text-sm text-white mb-1">{wf.name}</h5>
                  <p className="text-xs text-slate-400 line-clamp-2 leading-relaxed">{wf.description}</p>
                  <span className="text-[11px] font-mono text-slate-500 mt-2 block">
                    {wf.steps.length} sequential steps
                  </span>
                </button>
              ))}
            </div>

            {/* Selected Workflow Plan & Run Bar */}
            <div className="p-5 rounded-xl bg-slate-900/80 border border-slate-800 space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div>
                  <h5 className="font-semibold text-sm text-white">{selectedWorkflow.name}</h5>
                  <p className="text-xs text-slate-400 font-mono mt-0.5">{selectedWorkflow.description}</p>
                </div>
                <button
                  onClick={handleRunWorkflow}
                  disabled={isRunningWorkflow}
                  className="px-5 py-2.5 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-mono font-semibold flex items-center justify-center gap-2 transition-colors disabled:opacity-50 shrink-0"
                >
                  {isRunningWorkflow ? (
                    <>
                      <RefreshCw className="w-4 h-4 animate-spin" />
                      <span>Executing Steps...</span>
                    </>
                  ) : (
                    <>
                      <Play className="w-4 h-4" />
                      <span>Execute Workflow</span>
                    </>
                  )}
                </button>
              </div>

              {/* Step Sequence Timeline */}
              <div className="space-y-2 pt-2 border-t border-slate-800">
                <span className="text-xs font-mono text-slate-400 block mb-2">Sequential Execution Plan:</span>
                <div className="space-y-2">
                  {selectedWorkflow.steps.map((st, idx) => {
                    const stepRes = workflowResult?.step_results[idx];
                    return (
                      <div
                        key={st.step_id}
                        className={`p-3 rounded-lg border text-xs font-mono flex items-center justify-between transition-colors ${
                          stepRes
                            ? stepRes.success
                              ? 'bg-emerald-950/30 border-emerald-800/80 text-emerald-200'
                              : 'bg-rose-950/30 border-rose-800/80 text-rose-200'
                            : 'bg-slate-950 border-slate-800 text-slate-300'
                        }`}
                      >
                        <div className="flex items-center gap-2.5">
                          <span className="w-5 h-5 rounded-full bg-slate-800 text-slate-300 flex items-center justify-center text-[10px] font-bold">
                            {idx + 1}
                          </span>
                          <div>
                            <span className="font-bold text-white">{st.name}</span>
                            <span className="text-[10px] text-cyan-400 ml-2">[{st.action_type}]</span>
                          </div>
                        </div>

                        <div className="flex items-center gap-2">
                          {stepRes ? (
                            <>
                              {getStepStatusIcon(stepRes.status)}
                              <span className="text-[11px] font-semibold">{stepRes.status}</span>
                            </>
                          ) : (
                            <span className="text-[11px] text-slate-500">Pending</span>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Execution Result Summary */}
              {workflowResult && (
                <div
                  className={`p-4 rounded-xl border space-y-2 text-xs font-mono ${
                    workflowResult.success
                      ? 'bg-emerald-950/40 border-emerald-800 text-emerald-200'
                      : 'bg-rose-950/40 border-rose-800 text-rose-200'
                  }`}
                >
                  <div className="flex items-center gap-2 font-bold text-sm">
                    {workflowResult.success ? (
                      <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                    ) : (
                      <XCircle className="w-4 h-4 text-rose-400" />
                    )}
                    <span>
                      Workflow {workflowResult.status} ({workflowResult.completed_steps}/{workflowResult.total_steps} steps)
                    </span>
                  </div>
                  <p className="text-slate-300">{workflowResult.summary}</p>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Direct Action Test Console */}
        <div className="space-y-6">
          <div className="hevika-glass rounded-2xl p-6 border-slate-800 space-y-4">
            <h4 className="text-sm font-semibold text-white flex items-center gap-2 pb-3 border-b border-slate-800">
              <Terminal className="w-4 h-4 text-cyan-400" /> Allowlisted Action Console
            </h4>

            <form onSubmit={handleRunDirectAction} className="space-y-3 font-mono text-xs">
              <div>
                <label className="block text-slate-400 mb-1">Target Action Type</label>
                <select
                  value={directActionType}
                  onChange={(e) => {
                    const val = e.target.value;
                    setDirectActionType(val);
                    if (val === 'open_app') setDirectActionParams('{\n  "app_name": "Notepad"\n}');
                    else if (val === 'search_files') setDirectActionParams('{\n  "query": "report",\n  "extension": ".pdf"\n}');
                    else if (val === 'create_folder') setDirectActionParams('{\n  "folder_name": "My Workspace Folder"\n}');
                    else if (val === 'send_notification') setDirectActionParams('{\n  "title": "HEVIKA Alert",\n  "message": "Direct action executed."\n}');
                    else setDirectActionParams('{}');
                  }}
                  className="w-full py-2 px-3 bg-slate-900 border border-slate-800 rounded-xl text-slate-200 text-xs focus:outline-none focus:border-cyan-500/50"
                >
                  <option value="get_telemetry">get_telemetry</option>
                  <option value="get_hardware_info">get_hardware_info</option>
                  <option value="open_app">open_app</option>
                  <option value="search_files">search_files</option>
                  <option value="create_folder">create_folder</option>
                  <option value="send_notification">send_notification</option>
                </select>
              </div>

              <div>
                <label className="block text-slate-400 mb-1">Parameters (JSON)</label>
                <textarea
                  value={directActionParams}
                  onChange={(e) => setDirectActionParams(e.target.value)}
                  rows={4}
                  className="w-full p-2.5 bg-slate-950 border border-slate-800 rounded-xl text-slate-200 text-xs font-mono focus:outline-none focus:border-cyan-500/50"
                />
              </div>

              <button
                type="submit"
                disabled={isRunningDirect}
                className="w-full py-2.5 rounded-xl bg-cyan-600/30 hover:bg-cyan-600/40 border border-cyan-500/50 text-cyan-300 font-semibold flex items-center justify-center gap-1.5 transition-colors disabled:opacity-50"
              >
                {isRunningDirect ? (
                  <>
                    <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                    <span>Executing...</span>
                  </>
                ) : (
                  <>
                    <Play className="w-3.5 h-3.5" />
                    <span>Execute Action</span>
                  </>
                )}
              </button>
            </form>

            {directError && (
              <div className="p-3 rounded-xl bg-rose-950/40 border border-rose-800 text-rose-300 text-xs font-mono">
                {directError}
              </div>
            )}

            {directActionResult && (
              <div className="p-3.5 rounded-xl bg-slate-950 border border-slate-800 space-y-2 font-mono text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-white uppercase">{directActionResult.action_type}</span>
                  <span
                    className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                      directActionResult.success ? 'bg-emerald-950 text-emerald-300' : 'bg-rose-950 text-rose-300'
                    }`}
                  >
                    {directActionResult.status}
                  </span>
                </div>
                <p className="text-slate-300 text-[11px]">{directActionResult.summary}</p>
                {directActionResult.data && (
                  <pre className="p-2 rounded bg-slate-900 border border-slate-800 text-[10px] text-slate-300 overflow-x-auto max-h-40">
                    {JSON.stringify(directActionResult.data, null, 2)}
                  </pre>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
