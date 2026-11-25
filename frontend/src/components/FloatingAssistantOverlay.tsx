import React, { useState, useEffect, useRef } from 'react';
import {
  LayoutDashboard,
  Mic,
  Send,
  Sparkles,
  Command,
  ArrowRight,
  Shield,
  Square,
  AlertTriangle,
  Copy,
  Check,
  RefreshCw,
  Cpu,
} from 'lucide-react';
import { AssistantState, BackendStatusState, AIStatusResponse } from '../types';
import { VoiceOrb } from './VoiceOrb';
import { AudioWaveVisualizer } from './AudioWaveVisualizer';
import { HPLogo } from './HPLogo';
import { SystemTrayWidget } from './SystemTrayWidget';
import { apiService } from '../services/api';

interface FloatingAssistantOverlayProps {
  backendStatus: BackendStatusState;
  onOpenDashboard: () => void;
}

export const FloatingAssistantOverlay: React.FC<FloatingAssistantOverlayProps> = ({
  backendStatus,
  onOpenDashboard,
}) => {
  const [state, setState] = useState<AssistantState>('idle');
  const [transcript, setTranscript] = useState<string>('');
  const [response, setResponse] = useState<string>(
    'HEVIKA AI is active and powered by local on-device intelligence. Say "Hey HEVIKA", select a quick prompt, or type a message to begin.'
  );
  const [inputText, setInputText] = useState<string>('');
  const [isPaused, setIsPaused] = useState<boolean>(false);
  const [isOrbMinimized, setIsOrbMinimized] = useState<boolean>(false);
  const [activeConversationId, setActiveConversationId] = useState<string | undefined>(undefined);
  const [aiStatus, setAiStatus] = useState<AIStatusResponse | null>(null);
  const [isGenerating, setIsGenerating] = useState<boolean>(false);
  const [showTester, setShowTester] = useState<boolean>(false);
  const [copiedCommand, setCopiedCommand] = useState<boolean>(false);

  const abortControllerRef = useRef<AbortController | null>(null);

  // Fetch local Ollama diagnostics
  const fetchAIStatus = async () => {
    try {
      const statusData = await apiService.getAIStatus();
      setAiStatus(statusData);
    } catch {
      // Backend not yet reachable
    }
  };

  useEffect(() => {
    fetchAIStatus();
    const interval = setInterval(fetchAIStatus, 10000);
    return () => clearInterval(interval);
  }, []);

  // Update assistant state with backend synchronization
  const updateAssistantState = async (
    newState: AssistantState,
    newTranscript?: string,
    newResponse?: string
  ) => {
    setState(newState);
    if (newTranscript !== undefined) setTranscript(newTranscript);
    if (newResponse !== undefined) setResponse(newResponse);

    try {
      await apiService.updateAssistantState({
        state: newState,
        current_transcript: newTranscript,
        last_response: newResponse,
      });
    } catch {
      // Local fallback
    }
  };

  // Real AI message submission using local Ollama streaming
  const handleSendMessage = async (userPrompt: string) => {
    if (!userPrompt.trim() || isGenerating) return;

    setTranscript(userPrompt);
    setIsGenerating(true);
    await updateAssistantState('thinking', userPrompt, '');

    // Abort previous stream if active
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
    const abortController = new AbortController();
    abortControllerRef.current = abortController;

    let accumulatedResponse = '';

    await apiService.streamChatMessage(
      userPrompt,
      activeConversationId,
      aiStatus?.selected_model,
      // onChunk
      (token: string) => {
        accumulatedResponse += token;
        setResponse(accumulatedResponse);
        if (state !== 'speaking') {
          setState('speaking');
        }
      },
      // onDone
      (fullReply: string, convId: string) => {
        setIsGenerating(false);
        setActiveConversationId(convId);
        setResponse(fullReply);
        setTimeout(() => {
          setState('idle');
        }, 3000);
      },
      // onError
      (errorMsg: string) => {
        setIsGenerating(false);
        setState('idle');
        setResponse(
          errorMsg ||
            'Ollama service is currently unavailable. Please verify that Ollama is running locally on http://127.0.0.1:11434.'
        );
      },
      abortController.signal
    );
  };

  const handleStopGeneration = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    setIsGenerating(false);
    setState('idle');
  };

  const handleOrbClick = () => {
    if (state === 'idle') {
      handleSendMessage('Hello HEVIKA! Give me a quick status briefing of your local AI intelligence.');
    } else if (state === 'speaking' || state === 'thinking') {
      handleStopGeneration();
    }
  };

  const handleTextSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!inputText.trim()) return;
    handleSendMessage(inputText);
    setInputText('');
  };

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedCommand(true);
    setTimeout(() => setCopiedCommand(false), 2000);
  };

  // Keyboard shortcut: Alt+Space summons or triggers assistant
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.altKey && e.code === 'Space') {
        e.preventDefault();
        handleSendMessage('Hello HEVIKA! What can you help me with today?');
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [state, isGenerating]);

  return (
    <div className="relative min-h-screen w-screen overflow-hidden bg-[#07090e] text-slate-100 flex flex-col justify-between select-none">
      {/* Background Precision Cybernetic Radial Lights */}
      <div className="absolute inset-0 bg-[radial-gradient(at_50%_40%,rgba(14,165,233,0.12)_0px,transparent_60%)] pointer-events-none" />
      <div className="absolute top-0 right-0 w-[500px] h-[500px] bg-cyan-500/5 rounded-full blur-3xl pointer-events-none" />
      <div className="absolute bottom-0 left-0 w-[450px] h-[450px] bg-blue-600/5 rounded-full blur-3xl pointer-events-none" />

      {/* 1. TOP HUD HEADER */}
      <header className="relative z-30 px-6 py-4 flex items-center justify-between border-b border-slate-800/60 backdrop-blur-md bg-slate-950/40">
        <div className="flex items-center gap-3">
          <HPLogo size="md" />
          <div className="flex flex-col">
            <div className="flex items-center gap-2">
              <span className="font-extrabold tracking-tight text-white text-base">HEVIKA AI</span>
              <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-cyan-950/80 text-cyan-400 border border-cyan-700/60 font-semibold">
                Phase 2: Local AI
              </span>
            </div>
            <span className="text-[11px] text-slate-400 font-mono">
              Your Intelligence. Your Control.
            </span>
          </div>
        </div>

        {/* Center: Ollama Model & Assistant State Pill */}
        <div className="hidden sm:flex items-center gap-2.5">
          {/* Assistant State Pill */}
          <div className="flex items-center gap-2 px-3 py-1 rounded-full bg-slate-900/90 border border-slate-800 text-xs font-mono">
            <span
              className={`w-2 h-2 rounded-full ${
                state === 'listening'
                  ? 'bg-cyan-400 animate-ping'
                  : state === 'thinking'
                  ? 'bg-indigo-400 animate-pulse'
                  : state === 'speaking'
                  ? 'bg-emerald-400 animate-bounce'
                  : 'bg-slate-500'
              }`}
            />
            <span className="text-slate-400 uppercase tracking-wider">STATE:</span>
            <span
              className={`font-semibold uppercase tracking-wider ${
                state === 'listening'
                  ? 'text-cyan-300'
                  : state === 'thinking'
                  ? 'text-indigo-300'
                  : state === 'speaking'
                  ? 'text-emerald-300'
                  : 'text-slate-400'
              }`}
            >
              {state}
            </span>
          </div>

          {/* Local Ollama Status Pill */}
          <div className="flex items-center gap-1.5 px-3 py-1 rounded-full bg-slate-900/70 border border-slate-800 text-xs font-mono">
            <Cpu className="w-3.5 h-3.5 text-cyan-400" />
            {aiStatus?.is_connected ? (
              <span className="text-emerald-400 flex items-center gap-1">
                <span>Ollama:</span>
                <span className="text-slate-200 font-semibold truncate max-w-[140px]">
                  {aiStatus.selected_model}
                </span>
              </span>
            ) : (
              <span className="text-amber-400 flex items-center gap-1">
                <AlertTriangle className="w-3 h-3" />
                <span>Ollama Standby</span>
              </span>
            )}
          </div>
        </div>

        {/* Right Action: Open Dashboard */}
        <div className="flex items-center gap-3">
          <button
            onClick={onOpenDashboard}
            className="flex items-center gap-2 px-4 py-2 rounded-xl bg-gradient-to-r from-cyan-950/90 to-slate-900 hover:from-cyan-900/80 hover:to-slate-800 text-cyan-300 border border-cyan-500/40 hover:border-cyan-400 text-xs font-semibold shadow-glow-subtle transition-all duration-300"
          >
            <LayoutDashboard className="w-4 h-4 text-cyan-400" />
            <span>Open Dashboard</span>
            <ArrowRight className="w-3.5 h-3.5 opacity-70" />
          </button>
        </div>
      </header>

      {/* 2. CENTER STAGE: FLOATING VOICE ORB & INTERACTION HUD */}
      <main className="relative z-20 flex-1 flex flex-col items-center justify-center p-6 text-center max-w-4xl mx-auto w-full">
        {!isOrbMinimized ? (
          <div className="flex flex-col items-center w-full space-y-6 animate-fadeIn">
            {/* The Voice Orb */}
            <VoiceOrb state={state} onClick={handleOrbClick} />

            {/* Audio Wave Visualizer */}
            <div className="w-full max-w-md">
              <AudioWaveVisualizer state={state} barCount={24} />
            </div>

            {/* Interaction Dialogue Bubble (Real AI Streaming) */}
            <div className="w-full max-w-2xl rounded-2xl bg-slate-900/80 border border-cyan-500/20 p-5 shadow-2xl backdrop-blur-xl text-left space-y-3 transition-all duration-300">
              {/* User transcript */}
              {transcript && (
                <div className="flex items-start gap-3 p-3 rounded-xl bg-cyan-950/40 border border-cyan-800/40 text-xs">
                  <div className="p-1 rounded bg-cyan-900 text-cyan-300 font-mono text-[10px] uppercase">
                    You
                  </div>
                  <p className="text-cyan-100 flex-1 leading-relaxed font-sans">{transcript}</p>
                </div>
              )}

              {/* HEVIKA response with real-time stream token display */}
              <div className="flex items-start gap-3 p-3.5 rounded-xl bg-slate-950/70 border border-slate-800 text-xs">
                <div className="p-1 rounded bg-cyan-950 text-cyan-400 border border-cyan-800/50 font-mono text-[10px] uppercase flex-shrink-0">
                  HEVIKA
                </div>
                <div className="space-y-2 flex-1">
                  <div className="text-slate-200 leading-relaxed font-sans whitespace-pre-wrap">
                    {response ||
                      (state === 'thinking'
                        ? 'Reasoning with local AI intelligence...'
                        : 'Standby mode')}
                    {isGenerating && (
                      <span className="inline-block w-1.5 h-4 ml-1 bg-cyan-400 animate-pulse align-middle" />
                    )}
                  </div>

                  <div className="flex items-center justify-between pt-1 border-t border-slate-800/60 text-[10px] font-mono text-slate-500">
                    <div className="flex items-center gap-1.5">
                      <Sparkles className="w-3 h-3 text-cyan-400" />
                      <span>Local Inference • SQLite Context Preserved</span>
                    </div>

                    {isGenerating && (
                      <button
                        onClick={handleStopGeneration}
                        className="flex items-center gap-1 text-rose-400 hover:text-rose-300 font-semibold"
                      >
                        <Square className="w-2.5 h-2.5 fill-current" />
                        <span>Stop</span>
                      </button>
                    )}
                  </div>
                </div>
              </div>
            </div>

            {/* Offline Ollama Guidance Banner (if offline) */}
            {aiStatus && !aiStatus.is_connected && (
              <div className="w-full max-w-2xl p-4 rounded-xl bg-amber-950/30 border border-amber-800/50 text-left text-xs space-y-2 animate-fadeIn">
                <div className="flex items-center gap-2 text-amber-300 font-semibold font-mono">
                  <AlertTriangle className="w-4 h-4 text-amber-400" />
                  <span>Local AI Daemon Not Detected</span>
                </div>
                <p className="text-slate-300 text-[11px] leading-relaxed">
                  {aiStatus.guidance ||
                    'Ollama is not running on http://127.0.0.1:11434. Install Ollama to activate private on-device LLM reasoning without cloud APIs.'}
                </p>
                <div className="flex flex-wrap items-center gap-2 pt-1 font-mono text-[10px]">
                  <span className="text-slate-400">Quick Start:</span>
                  <button
                    onClick={() => copyToClipboard('ollama run llama3.2')}
                    className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-slate-900 border border-slate-700 text-cyan-300 hover:border-cyan-500 transition-colors"
                  >
                    <span>ollama run llama3.2</span>
                    {copiedCommand ? (
                      <Check className="w-3 h-3 text-emerald-400" />
                    ) : (
                      <Copy className="w-3 h-3 text-slate-400" />
                    )}
                  </button>
                  <button
                    onClick={fetchAIStatus}
                    className="flex items-center gap-1 px-2.5 py-1 rounded bg-slate-900 border border-slate-700 text-slate-300 hover:text-white"
                  >
                    <RefreshCw className="w-3 h-3" />
                    <span>Check Again</span>
                  </button>
                </div>
              </div>
            )}

            {/* Quick Voice Command Chips */}
            <div className="flex flex-wrap items-center justify-center gap-2 max-w-2xl text-xs font-mono">
              <span className="text-[11px] text-slate-500 mr-1">Quick Prompts:</span>
              {[
                'Tell me what HEVIKA AI can do',
                'What is the difference between local AI and cloud AI?',
                'Give me a concise Windows optimization tip',
                'Explain how our local conversation memory works',
              ].map((cmd, idx) => (
                <button
                  key={idx}
                  onClick={() => handleSendMessage(cmd)}
                  disabled={isGenerating}
                  className="px-3 py-1.5 rounded-lg bg-slate-900/70 hover:bg-cyan-950/60 text-slate-300 hover:text-cyan-300 border border-slate-800 hover:border-cyan-700/50 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  &quot;{cmd}&quot;
                </button>
              ))}
            </div>

            {/* Fallback Text Input & Simulation Controls */}
            <div className="w-full max-w-2xl space-y-3 pt-1">
              <form onSubmit={handleTextSubmit} className="flex items-center gap-2">
                <div className="flex-1 flex items-center gap-2 rounded-xl bg-slate-950/90 border border-slate-800 px-4 py-2.5 focus-within:border-cyan-500/50 transition-colors">
                  <Mic className="w-4 h-4 text-cyan-400 flex-shrink-0" />
                  <input
                    type="text"
                    value={inputText}
                    onChange={(e) => setInputText(e.target.value)}
                    disabled={isGenerating}
                    placeholder="Speak to HEVIKA or type prompt (Enter to send)..."
                    className="bg-transparent flex-1 text-xs text-white placeholder-slate-500 outline-none disabled:opacity-50"
                  />
                </div>
                {isGenerating ? (
                  <button
                    type="button"
                    onClick={handleStopGeneration}
                    className="p-3 rounded-xl bg-rose-600 hover:bg-rose-500 text-white font-semibold transition-all shadow-glow-subtle"
                    title="Stop Generation"
                  >
                    <Square className="w-4 h-4 fill-current" />
                  </button>
                ) : (
                  <button
                    type="submit"
                    disabled={!inputText.trim()}
                    className="p-3 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-slate-950 font-semibold transition-all shadow-glow-subtle disabled:opacity-40 disabled:cursor-not-allowed"
                    title="Send Command"
                  >
                    <Send className="w-4 h-4" />
                  </button>
                )}
              </form>

              {/* State Machine Manual Testing Controls (Collapsible) */}
              <div className="pt-1">
                <button
                  type="button"
                  onClick={() => setShowTester(!showTester)}
                  className="text-[10px] font-mono text-slate-500 hover:text-slate-300 transition-colors"
                >
                  {showTester ? '▼ Hide Orb State Tester' : '▶ Orb State Machine Simulator'}
                </button>

                {showTester && (
                  <div className="flex flex-wrap items-center justify-center gap-2 p-2.5 mt-2 rounded-xl bg-slate-950/60 border border-slate-800 text-[11px] font-mono text-slate-400 animate-fadeIn">
                    <span className="text-slate-500">Lifecycle Override:</span>
                    <button
                      onClick={() =>
                        handleSendMessage(
                          'Hey HEVIKA, give me a quick status briefing of my Windows workstation.'
                        )
                      }
                      className="px-2.5 py-1 rounded bg-cyan-950 text-cyan-300 border border-cyan-800 hover:bg-cyan-900 font-semibold"
                    >
                      ▶ Simulate &quot;Hey HEVIKA&quot;
                    </button>
                    <button
                      onClick={() => updateAssistantState('idle')}
                      className={`px-2 py-1 rounded border ${
                        state === 'idle'
                          ? 'bg-slate-800 text-white border-slate-600'
                          : 'border-slate-800 hover:bg-slate-900'
                      }`}
                    >
                      Idle
                    </button>
                    <button
                      onClick={() => updateAssistantState('listening', 'User is speaking...', '')}
                      className={`px-2 py-1 rounded border ${
                        state === 'listening'
                          ? 'bg-cyan-950 text-cyan-300 border-cyan-700'
                          : 'border-slate-800 hover:bg-slate-900'
                      }`}
                    >
                      Listening
                    </button>
                    <button
                      onClick={() =>
                        updateAssistantState('thinking', 'Processing query...', 'Reasoning...')
                      }
                      className={`px-2 py-1 rounded border ${
                        state === 'thinking'
                          ? 'bg-indigo-950 text-indigo-300 border-indigo-700'
                          : 'border-slate-800 hover:bg-slate-900'
                      }`}
                    >
                      Thinking
                    </button>
                    <button
                      onClick={() =>
                        updateAssistantState(
                          'speaking',
                          'Query',
                          'HEVIKA synthesizing voice response...'
                        )
                      }
                      className={`px-2 py-1 rounded border ${
                        state === 'speaking'
                          ? 'bg-emerald-950 text-emerald-300 border-emerald-700'
                          : 'border-slate-800 hover:bg-slate-900'
                      }`}
                    >
                      Speaking
                    </button>
                  </div>
                )}
              </div>
            </div>
          </div>
        ) : (
          /* Minimized Docked Orb View */
          <div className="flex flex-col items-center justify-center p-8 space-y-4 animate-fadeIn">
            <div
              onClick={() => setIsOrbMinimized(false)}
              className="p-6 rounded-full bg-slate-950/90 border border-cyan-500/40 shadow-glow-cyan cursor-pointer hover:scale-110 transition-transform"
              title="Click to expand HEVIKA Floating Orb"
            >
              <VoiceOrb state={state} className="!w-24 !h-24" />
            </div>
            <p className="text-xs font-mono text-slate-400">
              Assistant Docked. Click to expand or say &quot;Hey HEVIKA&quot;.
            </p>
          </div>
        )}
      </main>

      {/* 3. FOOTER & TRAY WIDGET */}
      <footer className="relative z-20 px-6 py-3 flex items-center justify-between text-[11px] font-mono text-slate-500 border-t border-slate-800/40">
        <div className="flex items-center gap-4">
          <div className="flex items-center gap-1.5 text-slate-400">
            <Command className="w-3.5 h-3.5 text-cyan-400" />
            <span>Shortcut: Alt + Space to Summon</span>
          </div>
          <span className="text-slate-800">|</span>
          <div className="hidden sm:flex items-center gap-1.5">
            <Shield className="w-3.5 h-3.5 text-emerald-400" />
            <span>Local SQLite Memory • Zero Cloud Storage</span>
          </div>
        </div>

        <div className="pr-24">
          <span className="text-slate-400">
            Windows 10/11 Desktop Assistant • {backendStatus.isConnected ? 'Backend Online' : 'Connecting'}
          </span>
        </div>
      </footer>

      {/* Simulated Windows System Tray Icon & Context Menu */}
      <SystemTrayWidget
        onOpenDashboard={onOpenDashboard}
        onSummonOrb={() => {
          setIsOrbMinimized(false);
          handleSendMessage('Hey HEVIKA, status update.');
        }}
        isPaused={isPaused}
        onTogglePause={() => setIsPaused(!isPaused)}
      />
    </div>
  );
};
