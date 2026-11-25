import React from 'react';
import { MessageSquare, Send, Bot, User } from 'lucide-react';
import { SectionHeader } from '../components/SectionHeader';
import { PlaceholderCard } from '../components/PlaceholderCard';

export const ChatPage: React.FC = () => {
  return (
    <div className="space-y-6 animate-fadeIn">
      <SectionHeader
        icon={MessageSquare}
        title="AI Chat"
        subtitle="Local intelligence powered by private on-device LLMs"
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Mock Chat Workspace */}
        <div className="lg:col-span-2 hevika-glass rounded-2xl flex flex-col h-[600px] border-slate-800/80">
          {/* Chat Header */}
          <div className="p-4 border-b border-slate-800/80 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="w-2.5 h-2.5 rounded-full bg-cyan-400 animate-pulse" />
              <span className="text-xs font-mono font-medium text-slate-300">
                Model: Ollama Local (Phase 2 Target)
              </span>
            </div>
            <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-slate-800 text-slate-400">
              Offline Mode
            </span>
          </div>

          {/* Messages Mock */}
          <div className="flex-1 overflow-y-auto p-4 space-y-4 text-sm">
            <div className="flex items-start gap-3">
              <div className="p-2 rounded-xl bg-cyan-950/80 border border-cyan-800/60 text-cyan-400">
                <Bot className="w-4 h-4" />
              </div>
              <div className="p-3.5 rounded-2xl bg-slate-900/80 border border-slate-800 text-slate-200 max-w-xl">
                <p className="font-semibold text-xs text-cyan-400 mb-1 font-mono">HEVIKA AI</p>
                <p className="text-xs leading-relaxed">
                  Greetings. I am HEVIKA Desktop. Currently running in Phase 1 Foundation mode.
                  My local language model pipeline through Ollama will be activated in Phase 2.
                  How can I assist your setup today?
                </p>
              </div>
            </div>

            <div className="flex items-start gap-3 justify-end">
              <div className="p-3.5 rounded-2xl bg-cyan-950/50 border border-cyan-700/50 text-cyan-100 max-w-xl">
                <p className="font-semibold text-xs text-cyan-300 mb-1 font-mono text-right">User</p>
                <p className="text-xs leading-relaxed">
                  What is the status of Phase 1 project foundation?
                </p>
              </div>
              <div className="p-2 rounded-xl bg-slate-800 text-slate-300">
                <User className="w-4 h-4" />
              </div>
            </div>
          </div>

          {/* Input Bar Mock */}
          <div className="p-4 border-t border-slate-800/80">
            <div className="flex items-center gap-2 rounded-xl bg-slate-900/90 border border-slate-800 px-4 py-2.5">
              <input
                type="text"
                disabled
                placeholder="Chat input will be enabled in Phase 2 with Ollama integration..."
                className="bg-transparent flex-1 text-xs text-slate-400 outline-none cursor-not-allowed"
              />
              <button
                disabled
                className="p-2 rounded-lg bg-slate-800 text-slate-500 cursor-not-allowed"
              >
                <Send className="w-4 h-4" />
              </button>
            </div>
          </div>
        </div>

        {/* Sidebar Roadmap Info */}
        <div className="space-y-6">
          <PlaceholderCard
            moduleName="Natural Language Chat"
            plannedPhase="Phase 2"
            description="The chat interface will bridge directly with a locally running Ollama instance, supporting Llama 3, Mistral, and custom fine-tunes without data leaving your PC."
            capabilities={[
              'Zero cloud dependencies for private inference',
              'Context streaming with low token latency',
              'Tool calling for desktop automation commands',
              'Persistent chat history in local SQLite',
            ]}
          />
        </div>
      </div>
    </div>
  );
};
