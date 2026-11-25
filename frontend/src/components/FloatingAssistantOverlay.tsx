import React, { useState, useEffect } from 'react';
import {
  LayoutDashboard,
  Mic,
  Send,
  Sparkles,
  Command,
  ArrowRight,
  Shield,
  Radio,
} from 'lucide-react';
import { AssistantState, BackendStatusState } from '../types';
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
    'HEVIKA AI is on standby. Say "Hey HEVIKA" or click the orb to begin.'
  );
  const [inputText, setInputText] = useState<string>('');
  const [isPaused, setIsPaused] = useState<boolean>(false);
  const [isOrbMinimized, setIsOrbMinimized] = useState<boolean>(false);

  // Sync state changes with backend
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
      // Local state fallback if backend connection momentarily drops
    }
  };

  // Automated voice flow simulator
  const handleSimulateWakeWord = async (customPrompt?: string) => {
    if (isPaused) return;
    setIsOrbMinimized(false);

    // 1. Wake -> Listening
    const userQuery =
      customPrompt ||
      'Hey HEVIKA, give me a quick status briefing of my Windows workstation.';
    await updateAssistantState('listening', userQuery, '');

    // 2. Listening -> Thinking (after 1.8s)
    setTimeout(async () => {
      await updateAssistantState('thinking', userQuery, 'Analyzing system state...');

      // 3. Thinking -> Speaking (after 1.5s)
      setTimeout(async () => {
        const aiReply =
          'All Windows systems are normal. CPU is at 12%, memory is optimal, and all local security boundaries are strictly enforced. I am ready for your next command.';
        await updateAssistantState('speaking', userQuery, aiReply);

        // 4. Speaking -> Idle (after 4s)
        setTimeout(async () => {
          await updateAssistantState('idle', '', aiReply);
        }, 4000);
      }, 1500);
    }, 1800);
  };

  const handleOrbClick = () => {
    if (state === 'idle') {
      handleSimulateWakeWord();
    } else if (state === 'listening') {
      updateAssistantState('thinking', transcript || 'Processing voice...', 'Computing...');
      setTimeout(() => {
        updateAssistantState(
          'speaking',
          transcript,
          'Understood. HEVIKA voice synthesis is active and responding.'
        );
        setTimeout(() => updateAssistantState('idle'), 3500);
      }, 1200);
    } else {
      updateAssistantState('idle');
    }
  };

  const handleTextSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!inputText.trim()) return;
    handleSimulateWakeWord(inputText);
    setInputText('');
  };

  // Keyboard shortcut: Space or Alt+Space triggers assistant
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.altKey && e.code === 'Space') {
        e.preventDefault();
        handleSimulateWakeWord();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [state, isPaused]);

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
                Voice Assistant Mode
              </span>
            </div>
            <span className="text-[11px] text-slate-400 font-mono">
              Your Intelligence. Your Control.
            </span>
          </div>
        </div>

        {/* Center state pill */}
        <div className="hidden sm:flex items-center gap-2 px-3 py-1 rounded-full bg-slate-900/90 border border-slate-800 text-xs font-mono">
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

        {/* Right Action: Open Dashboard */}
        <div className="flex items-center gap-3">
          <div className="hidden md:flex items-center gap-1.5 px-3 py-1 rounded-lg bg-slate-900/60 border border-slate-800/80 text-[11px] font-mono text-slate-400">
            <Radio className="w-3 h-3 text-cyan-400" />
            <span>Wake Word: &quot;Hey HEVIKA&quot;</span>
          </div>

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

            {/* Interaction Dialogue Bubble */}
            <div className="w-full max-w-xl rounded-2xl bg-slate-900/80 border border-cyan-500/20 p-5 shadow-2xl backdrop-blur-xl text-left space-y-3 transition-all duration-300">
              {/* User transcript (if listening or spoke) */}
              {transcript && (
                <div className="flex items-start gap-3 p-3 rounded-xl bg-cyan-950/40 border border-cyan-800/40 text-xs">
                  <div className="p-1 rounded bg-cyan-900 text-cyan-300 font-mono text-[10px] uppercase">
                    You
                  </div>
                  <p className="text-cyan-100 flex-1 leading-relaxed font-sans">{transcript}</p>
                </div>
              )}

              {/* HEVIKA response */}
              <div className="flex items-start gap-3 p-3 rounded-xl bg-slate-950/70 border border-slate-800 text-xs">
                <div className="p-1 rounded bg-cyan-950 text-cyan-400 border border-cyan-800/50 font-mono text-[10px] uppercase flex-shrink-0">
                  HEVIKA
                </div>
                <div className="space-y-1 flex-1">
                  <p className="text-slate-200 leading-relaxed font-sans">
                    {response ||
                      (state === 'listening'
                        ? 'Listening for speech input...'
                        : state === 'thinking'
                        ? 'Reasoning with local AI intelligence...'
                        : 'Standby mode')}
                  </p>
                  <div className="flex items-center gap-2 pt-1 text-[10px] font-mono text-slate-500">
                    <Sparkles className="w-3 h-3 text-cyan-400" />
                    <span>Mode: Siri-First Experience • Phase 1 Foundation</span>
                  </div>
                </div>
              </div>
            </div>

            {/* Quick Voice Command Chips */}
            <div className="flex flex-wrap items-center justify-center gap-2 max-w-2xl text-xs font-mono">
              <span className="text-[11px] text-slate-500 mr-1">Quick Prompts:</span>
              {[
                'Check system performance',
                'Prepare morning briefing',
                'What is on my schedule?',
                'Open VS Code workspace',
              ].map((cmd, idx) => (
                <button
                  key={idx}
                  onClick={() => handleSimulateWakeWord(cmd)}
                  className="px-3 py-1.5 rounded-lg bg-slate-900/70 hover:bg-cyan-950/60 text-slate-300 hover:text-cyan-300 border border-slate-800 hover:border-cyan-700/50 transition-colors"
                >
                  &quot;{cmd}&quot;
                </button>
              ))}
            </div>

            {/* Fallback Text Input & Simulation Controls */}
            <div className="w-full max-w-xl space-y-3 pt-2">
              <form onSubmit={handleTextSubmit} className="flex items-center gap-2">
                <div className="flex-1 flex items-center gap-2 rounded-xl bg-slate-950/90 border border-slate-800 px-4 py-2.5 focus-within:border-cyan-500/50 transition-colors">
                  <Mic className="w-4 h-4 text-cyan-400 flex-shrink-0" />
                  <input
                    type="text"
                    value={inputText}
                    onChange={(e) => setInputText(e.target.value)}
                    placeholder="Type a voice command or click orb..."
                    className="bg-transparent flex-1 text-xs text-white placeholder-slate-500 outline-none"
                  />
                </div>
                <button
                  type="submit"
                  className="p-3 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-slate-950 font-semibold transition-all shadow-glow-subtle"
                  title="Send Command"
                >
                  <Send className="w-4 h-4" />
                </button>
              </form>

              {/* State Machine Manual Testing Controls */}
              <div className="flex flex-wrap items-center justify-center gap-2 p-2 rounded-xl bg-slate-950/60 border border-slate-800 text-[11px] font-mono text-slate-400">
                <span className="text-slate-500">Test Lifecycle States:</span>
                <button
                  onClick={() => handleSimulateWakeWord()}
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
            <span>Zero Cloud Telemetry</span>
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
          handleSimulateWakeWord();
        }}
        isPaused={isPaused}
        onTogglePause={() => setIsPaused(!isPaused)}
      />
    </div>
  );
};
