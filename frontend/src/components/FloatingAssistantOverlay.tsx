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
  Volume2,
  VolumeX,
  Sliders,
  Radio,
  X,
  Disc,
} from 'lucide-react';
import {
  AssistantState,
  BackendStatusState,
  AIStatusResponse,
  TTSVoice,
  AudioDevice,
} from '../types';
import { VoiceOrb } from './VoiceOrb';
import { AudioWaveVisualizer } from './AudioWaveVisualizer';
import { HPLogo } from './HPLogo';
import { SystemTrayWidget } from './SystemTrayWidget';
import { apiService } from '../services/api';
import { useVoiceRecorder } from '../hooks/useVoiceRecorder';
import { UnifiedRuntimeStatus } from '../types';

interface FloatingAssistantOverlayProps {
  backendStatus: BackendStatusState;
  runtimeStatus?: UnifiedRuntimeStatus;
  onOpenDashboard: () => void;
  onOpenRuntimeModal?: () => void;
}

export const FloatingAssistantOverlay: React.FC<FloatingAssistantOverlayProps> = ({
  backendStatus,
  runtimeStatus,
  onOpenDashboard,
  onOpenRuntimeModal,
}) => {
  const [state, setState] = useState<AssistantState>('idle');
  const [transcript, setTranscript] = useState<string>('');
  const [response, setResponse] = useState<string>(
    'HEVIKA Voice Intelligence is active. Speak with your microphone, select a quick prompt, or type to interact.'
  );
  const [inputText, setInputText] = useState<string>('');
  const [isPaused, setIsPaused] = useState<boolean>(false);
  const [isOrbMinimized, setIsOrbMinimized] = useState<boolean>(false);
  const [activeConversationId, setActiveConversationId] = useState<string | undefined>(undefined);
  const [aiStatus, setAiStatus] = useState<AIStatusResponse | null>(null);
  const [isGenerating, setIsGenerating] = useState<boolean>(false);
  const [showTester, setShowTester] = useState<boolean>(false);
  const [showVoiceSettings, setShowVoiceSettings] = useState<boolean>(false);
  const [copiedCommand, setCopiedCommand] = useState<boolean>(false);

  // Voice Intelligence State
  const [isTranscribing, setIsTranscribing] = useState<boolean>(false);
  const [isSynthesizing, setIsSynthesizing] = useState<boolean>(false);
  const [autoSpeak, setAutoSpeak] = useState<boolean>(true);
  const [ttsVoices, setTtsVoices] = useState<TTSVoice[]>([]);
  const [selectedVoiceId, setSelectedVoiceId] = useState<string>('default');
  const [audioDevices, setAudioDevices] = useState<AudioDevice[]>([]);
  const [selectedDeviceId, setSelectedDeviceId] = useState<number | null>(null);
  const [wakeWordActive, setWakeWordActive] = useState<boolean>(false);
  const [sttNotice, setSttNotice] = useState<string | null>(null);

  const abortControllerRef = useRef<AbortController | null>(null);
  const voiceRecorder = useVoiceRecorder();

  // Load diagnostics, voices, and audio devices
  const loadDiagnostics = async () => {
    try {
      const [aiData, voicesData, devicesData, wwData] = await Promise.allSettled([
        apiService.getAIStatus(),
        apiService.getTTSVoices(),
        apiService.getAudioDevices(),
        apiService.getVoiceStatus(),
      ]);

      if (aiData.status === 'fulfilled') setAiStatus(aiData.value);
      if (voicesData.status === 'fulfilled') {
        setTtsVoices(voicesData.value.voices);
        setSelectedVoiceId(voicesData.value.selected_voice_id || 'default');
      }
      if (devicesData.status === 'fulfilled') {
        setAudioDevices(devicesData.value.devices);
        setSelectedDeviceId(devicesData.value.default_input_device_id ?? null);
      }
      if (wwData.status === 'fulfilled') {
        setWakeWordActive(wwData.value.wake_word_status.is_active);
      }
    } catch {
      // Backend polling fallback
    }
  };

  useEffect(() => {
    loadDiagnostics();
    const interval = setInterval(loadDiagnostics, 12000);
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

  // Sync state machine when voice recorder records
  useEffect(() => {
    if (voiceRecorder.isRecording) {
      setState('listening');
    } else if (voiceRecorder.isPlayingAudio) {
      setState('speaking');
    } else if (!isGenerating && !isTranscribing && !isSynthesizing && state !== 'idle') {
      const timer = setTimeout(() => setState('idle'), 2500);
      return () => clearTimeout(timer);
    }
  }, [voiceRecorder.isRecording, voiceRecorder.isPlayingAudio, isGenerating, isTranscribing, isSynthesizing]);

  // Real AI message submission using local Ollama streaming + optional TTS speech
  const handleSendMessage = async (userPrompt: string) => {
    if (!userPrompt.trim() || isGenerating) return;

    setTranscript(userPrompt);
    setIsGenerating(true);
    setSttNotice(null);
    voiceRecorder.stopAudioPlayback();
    await updateAssistantState('thinking', userPrompt, '');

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
        if (state !== 'speaking' && !voiceRecorder.isPlayingAudio) {
          setState('speaking');
        }
      },
      // onDone
      async (fullReply: string, convId: string) => {
        setIsGenerating(false);
        setActiveConversationId(convId);
        setResponse(fullReply);

        // Synthesize and play audio response if auto-speak is enabled
        if (autoSpeak && fullReply.trim()) {
          setIsSynthesizing(true);
          try {
            const ttsResp = await apiService.synthesizeSpeech(
              fullReply.slice(0, 800), // Synthesize top sentences for fluid vocal response
              selectedVoiceId,
              1.0,
              1.0
            );
            setIsSynthesizing(false);
            if (ttsResp.audio_base64) {
              setState('speaking');
              voiceRecorder.playAudioBase64(ttsResp.audio_base64, ttsResp.audio_format, () => {
                setState('idle');
              });
            } else {
              setTimeout(() => setState('idle'), 2000);
            }
          } catch {
            setIsSynthesizing(false);
            setTimeout(() => setState('idle'), 2000);
          }
        } else {
          setTimeout(() => setState('idle'), 2500);
        }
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

  // Microphone recording trigger
  const handleToggleRecord = async () => {
    if (voiceRecorder.isRecording) {
      // Finish recording and send to STT
      const audioBlob = await voiceRecorder.stopRecording();
      if (audioBlob && audioBlob.size > 200) {
        setIsTranscribing(true);
        setState('thinking');
        setSttNotice('Transcribing audio locally with faster-whisper...');
        try {
          const sttRes = await apiService.transcribeAudioBlob(audioBlob);
          setIsTranscribing(false);
          setSttNotice(null);
          if (sttRes.text.trim()) {
            handleSendMessage(sttRes.text.trim());
          } else {
            setState('idle');
            setResponse("I couldn't hear any speech in that recording. Please try speaking closer to your microphone.");
          }
        } catch (err: unknown) {
          setIsTranscribing(false);
          setState('idle');
          const msg = err instanceof Error ? err.message : 'Transcription failed';
          setSttNotice(`Speech recognition notice: ${msg}`);
        }
      }
    } else {
      // Start recording
      voiceRecorder.stopAudioPlayback();
      const started = await voiceRecorder.startRecording();
      if (started) {
        setState('listening');
      }
    }
  };

  const handleStopAll = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    if (voiceRecorder.isRecording) {
      voiceRecorder.cancelRecording();
    }
    voiceRecorder.stopAudioPlayback();
    setIsGenerating(false);
    setIsTranscribing(false);
    setIsSynthesizing(false);
    setState('idle');
  };

  const handleOrbClick = () => {
    if (state === 'idle') {
      handleToggleRecord();
    } else if (state === 'speaking' || state === 'thinking' || state === 'listening') {
      handleStopAll();
    }
  };

  const handleTextSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!inputText.trim()) return;
    handleSendMessage(inputText);
    setInputText('');
  };

  const toggleWakeWord = async () => {
    const nextState = !wakeWordActive;
    try {
      const res = await apiService.controlWakeWord(nextState);
      setWakeWordActive(res.is_active);
    } catch {
      setWakeWordActive(nextState);
    }
  };

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedCommand(true);
    setTimeout(() => setCopiedCommand(false), 2000);
  };

  // Keyboard shortcut: Alt+Space summons voice recording or assistant
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.altKey && e.code === 'Space') {
        e.preventDefault();
        handleToggleRecord();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [voiceRecorder.isRecording, isGenerating]);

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
              <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-cyan-950/80 text-cyan-400 border border-cyan-700/60 font-semibold flex items-center gap-1">
                <Disc className="w-2.5 h-2.5 animate-spin" />
                <span>Phase 3: Voice & AI</span>
              </span>
            </div>
            <span className="text-[11px] text-slate-400 font-mono">
              Your Intelligence. Your Control.
            </span>
          </div>
        </div>

        {/* Center: Live Privacy & State Badges */}
        <div className="hidden sm:flex items-center gap-2.5">
          {/* Strict Privacy Microphone Active Badge */}
          {voiceRecorder.isRecording ? (
            <div className="flex items-center gap-1.5 px-3 py-1 rounded-full bg-rose-950/80 border border-rose-500/80 text-rose-300 text-xs font-mono animate-pulse shadow-[0_0_15px_rgba(244,63,94,0.4)]">
              <span className="w-2 h-2 rounded-full bg-rose-500 animate-ping" />
              <span className="font-bold">MIC LIVE ({voiceRecorder.recordingDuration}s)</span>
            </div>
          ) : wakeWordActive ? (
            <div className="flex items-center gap-1.5 px-3 py-1 rounded-full bg-cyan-950/70 border border-cyan-600/60 text-cyan-300 text-xs font-mono">
              <Radio className="w-3 h-3 text-cyan-400 animate-pulse" />
              <span>Wake Word Active: &quot;Hey HEVIKA&quot;</span>
            </div>
          ) : null}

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
                <span className="text-slate-400">LLM:</span>
                <span className="text-slate-200 font-semibold truncate max-w-[120px]">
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

        {/* Right Controls: Voice Settings & Open Dashboard */}
        <div className="flex items-center gap-2.5">
          {/* Quick Auto-Speak Toggle */}
          <button
            onClick={() => setAutoSpeak(!autoSpeak)}
            className={`p-2 rounded-xl border text-xs transition-colors ${
              autoSpeak
                ? 'bg-cyan-950/70 border-cyan-700/60 text-cyan-300'
                : 'bg-slate-900 border-slate-800 text-slate-500'
            }`}
            title={autoSpeak ? 'Voice output enabled (click to mute)' : 'Voice output muted (click to enable)'}
          >
            {autoSpeak ? <Volume2 className="w-4 h-4" /> : <VolumeX className="w-4 h-4" />}
          </button>

          {/* Voice Settings Button */}
          <button
            onClick={() => setShowVoiceSettings(!showVoiceSettings)}
            className="p-2 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-800 hover:border-slate-700 text-slate-300 hover:text-white text-xs transition-colors"
            title="Configure Voice, STT, and TTS parameters"
          >
            <Sliders className="w-4 h-4" />
          </button>

          {/* Open Management Dashboard */}
          <button
            onClick={onOpenDashboard}
            className="flex items-center gap-2 px-3.5 py-2 rounded-xl bg-gradient-to-r from-cyan-950/90 to-slate-900 hover:from-cyan-900/80 hover:to-slate-800 text-cyan-300 border border-cyan-500/40 hover:border-cyan-400 text-xs font-semibold shadow-glow-subtle transition-all duration-300"
          >
            <LayoutDashboard className="w-4 h-4 text-cyan-400" />
            <span className="hidden sm:inline">Dashboard</span>
            <ArrowRight className="w-3.5 h-3.5 opacity-70" />
          </button>
        </div>
      </header>

      {/* Runtime Manager Alert Banner if not fully ready */}
      {runtimeStatus && !runtimeStatus.ai_ready && (
        <div className="mx-6 mt-3 px-4 py-2.5 rounded-2xl bg-amber-950/40 border border-amber-600/50 flex items-center justify-between gap-3 text-xs animate-fadeIn">
          <div className="flex items-center gap-2 text-amber-300 font-mono">
            <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" />
            <span className="truncate">{runtimeStatus.status_message}</span>
          </div>
          <button
            onClick={onOpenRuntimeModal}
            className="px-2.5 py-1 rounded-xl bg-amber-900/80 hover:bg-amber-800 text-white font-mono text-[11px] shrink-0 border border-amber-700 transition-colors shadow-sm"
          >
            Runtime Manager
          </button>
        </div>
      )}

      {/* VOICE SETTINGS MODAL / POPOVER */}
      {showVoiceSettings && (
        <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="w-full max-w-md rounded-2xl bg-slate-950 border border-slate-800 p-6 shadow-2xl space-y-4 animate-scaleUp">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <div className="flex items-center gap-2 text-white font-semibold text-sm">
                <Sliders className="w-4 h-4 text-cyan-400" />
                <span>Voice Intelligence Settings</span>
              </div>
              <button
                onClick={() => setShowVoiceSettings(false)}
                className="p-1 rounded-lg hover:bg-slate-800 text-slate-400 hover:text-white"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="space-y-4 text-xs font-mono">
              {/* TTS Voice Selector */}
              <div className="space-y-1.5">
                <label className="text-slate-400">Text-to-Speech Voice Model</label>
                <select
                  value={selectedVoiceId}
                  onChange={(e) => setSelectedVoiceId(e.target.value)}
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl px-3 py-2 text-slate-200 outline-none focus:border-cyan-500"
                >
                  {ttsVoices.length > 0 ? (
                    ttsVoices.map((v) => (
                      <option key={v.id} value={v.id}>
                        {v.name} ({v.engine})
                      </option>
                    ))
                  ) : (
                    <option value="default">Windows Default Voice (SAPI5)</option>
                  )}
                </select>
              </div>

              {/* Input Device Selector */}
              <div className="space-y-1.5">
                <label className="text-slate-400">Microphone Input Device</label>
                <select
                  value={selectedDeviceId ?? ''}
                  onChange={(e) => setSelectedDeviceId(e.target.value ? Number(e.target.value) : null)}
                  className="w-full bg-slate-900 border border-slate-800 rounded-xl px-3 py-2 text-slate-200 outline-none focus:border-cyan-500"
                >
                  {audioDevices.filter((d) => d.is_input).length > 0 ? (
                    audioDevices
                      .filter((d) => d.is_input)
                      .map((dev) => (
                        <option key={dev.id} value={dev.id}>
                          {dev.name} {dev.is_default ? '(Default)' : ''}
                        </option>
                      ))
                  ) : (
                    <option value="">Default System Microphone</option>
                  )}
                </select>
              </div>

              {/* Wake Word Opt-In Switch */}
              <div className="flex items-center justify-between p-3 rounded-xl bg-slate-900/60 border border-slate-800">
                <div>
                  <p className="font-semibold text-slate-200">&quot;Hey HEVIKA&quot; Wake-Word</p>
                  <p className="text-[11px] text-slate-500 font-sans">
                    Listen in background via openWakeWord
                  </p>
                </div>
                <button
                  type="button"
                  onClick={toggleWakeWord}
                  className={`w-11 h-6 flex items-center rounded-full p-1 transition-colors ${
                    wakeWordActive ? 'bg-cyan-600' : 'bg-slate-800'
                  }`}
                >
                  <div
                    className={`bg-white w-4 h-4 rounded-full shadow-md transform transition-transform ${
                      wakeWordActive ? 'translate-x-5' : 'translate-x-0'
                    }`}
                  />
                </button>
              </div>

              {/* Auto Speak Toggle */}
              <div className="flex items-center justify-between p-3 rounded-xl bg-slate-900/60 border border-slate-800">
                <div>
                  <p className="font-semibold text-slate-200">Auto-Synthesize Speech</p>
                  <p className="text-[11px] text-slate-500 font-sans">
                    Vocalize responses with neural TTS
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setAutoSpeak(!autoSpeak)}
                  className={`w-11 h-6 flex items-center rounded-full p-1 transition-colors ${
                    autoSpeak ? 'bg-cyan-600' : 'bg-slate-800'
                  }`}
                >
                  <div
                    className={`bg-white w-4 h-4 rounded-full shadow-md transform transition-transform ${
                      autoSpeak ? 'translate-x-5' : 'translate-x-0'
                    }`}
                  />
                </button>
              </div>
            </div>

            <div className="pt-2 flex justify-end">
              <button
                onClick={() => setShowVoiceSettings(false)}
                className="px-4 py-2 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-slate-950 font-semibold text-xs transition-colors"
              >
                Save & Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 2. CENTER STAGE: FLOATING VOICE ORB & INTERACTION HUD */}
      <main className="relative z-20 flex-1 flex flex-col items-center justify-center p-6 text-center max-w-4xl mx-auto w-full">
        {!isOrbMinimized ? (
          <div className="flex flex-col items-center w-full space-y-6 animate-fadeIn">
            {/* The Voice Orb with Click-to-Speak */}
            <VoiceOrb state={state} onClick={handleOrbClick} />

            {/* Audio Wave Visualizer with Real Microphone Energy */}
            <div className="w-full max-w-md">
              <AudioWaveVisualizer
                state={state}
                barCount={24}
                liveBars={voiceRecorder.isRecording ? voiceRecorder.waveformBars : undefined}
              />
            </div>

            {/* Live Status Toast / Notice */}
            {sttNotice && (
              <div className="px-4 py-1.5 rounded-full bg-cyan-950/80 border border-cyan-800/80 text-cyan-300 text-xs font-mono animate-fadeIn flex items-center gap-2">
                <Disc className="w-3.5 h-3.5 animate-spin text-cyan-400" />
                <span>{sttNotice}</span>
              </div>
            )}

            {/* Dialogue Bubble (Real AI Streaming & Speech Transcripts) */}
            <div className="w-full max-w-2xl rounded-2xl bg-slate-900/80 border border-cyan-500/20 p-5 shadow-2xl backdrop-blur-xl text-left space-y-3 transition-all duration-300">
              {/* User transcript */}
              {transcript && (
                <div className="flex items-start gap-3 p-3 rounded-xl bg-cyan-950/40 border border-cyan-800/40 text-xs">
                  <div className="p-1 rounded bg-cyan-900 text-cyan-300 font-mono text-[10px] uppercase flex items-center gap-1">
                    <Mic className="w-2.5 h-2.5" />
                    <span>You</span>
                  </div>
                  <p className="text-cyan-100 flex-1 leading-relaxed font-sans">{transcript}</p>
                </div>
              )}

              {/* HEVIKA response with real-time stream token display */}
              <div className="flex items-start gap-3 p-3.5 rounded-xl bg-slate-950/70 border border-slate-800 text-xs">
                <div className="p-1 rounded bg-cyan-950 text-cyan-400 border border-cyan-800/50 font-mono text-[10px] uppercase flex-shrink-0 flex items-center gap-1">
                  <Sparkles className="w-2.5 h-2.5" />
                  <span>HEVIKA</span>
                </div>
                <div className="space-y-2 flex-1">
                  <div className="text-slate-200 leading-relaxed font-sans whitespace-pre-wrap">
                    {response ||
                      (state === 'thinking'
                        ? 'Reasoning with local AI intelligence...'
                        : state === 'listening'
                        ? 'Listening to microphone...'
                        : 'Standby mode')}
                    {isGenerating && (
                      <span className="inline-block w-1.5 h-4 ml-1 bg-cyan-400 animate-pulse align-middle" />
                    )}
                  </div>

                  <div className="flex items-center justify-between pt-1 border-t border-slate-800/60 text-[10px] font-mono text-slate-500">
                    <div className="flex items-center gap-2">
                      <span className="text-slate-400 flex items-center gap-1">
                        <Shield className="w-3 h-3 text-emerald-400" />
                        <span>Local Whisper STT & Piper/SAPI5 TTS</span>
                      </span>
                      {voiceRecorder.isPlayingAudio && (
                        <span className="text-cyan-400 flex items-center gap-1">
                          <Volume2 className="w-3 h-3 animate-pulse" />
                          <span>Speaking...</span>
                        </span>
                      )}
                    </div>

                    {(isGenerating || voiceRecorder.isPlayingAudio || voiceRecorder.isRecording) && (
                      <button
                        onClick={handleStopAll}
                        className="flex items-center gap-1 text-rose-400 hover:text-rose-300 font-semibold"
                        title="Stop Generation or Audio Playback"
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
                    onClick={loadDiagnostics}
                    className="flex items-center gap-1 px-2.5 py-1 rounded bg-slate-900 border border-slate-700 text-slate-300 hover:text-white"
                  >
                    <RefreshCw className="w-3 h-3" />
                    <span>Check Again</span>
                  </button>
                </div>
              </div>
            )}

            {/* Primary Voice + Keyboard Interaction Bar */}
            <div className="w-full max-w-2xl space-y-3 pt-1">
              <form onSubmit={handleTextSubmit} className="flex items-center gap-2">
                {/* Dedicated Microphone Recording Button */}
                <button
                  type="button"
                  onClick={handleToggleRecord}
                  disabled={isGenerating || isTranscribing}
                  className={`p-3 rounded-xl border transition-all duration-300 flex items-center justify-center ${
                    voiceRecorder.isRecording
                      ? 'bg-rose-600 hover:bg-rose-500 border-rose-400 text-white shadow-[0_0_20px_rgba(244,63,94,0.6)] animate-pulse'
                      : 'bg-cyan-950/80 hover:bg-cyan-900 border-cyan-500/50 hover:border-cyan-400 text-cyan-300 shadow-glow-subtle'
                  } disabled:opacity-40 disabled:cursor-not-allowed`}
                  title={
                    voiceRecorder.isRecording
                      ? 'Recording audio... Click to finish and transcribe'
                      : 'Click to speak to HEVIKA via microphone'
                  }
                >
                  {voiceRecorder.isRecording ? (
                    <Square className="w-4 h-4 fill-current" />
                  ) : (
                    <Mic className="w-4 h-4" />
                  )}
                </button>

                {/* Text Input Box */}
                <div className="flex-1 flex items-center gap-2 rounded-xl bg-slate-950/90 border border-slate-800 px-4 py-2.5 focus-within:border-cyan-500/50 transition-colors">
                  <input
                    type="text"
                    value={inputText}
                    onChange={(e) => setInputText(e.target.value)}
                    disabled={isGenerating || voiceRecorder.isRecording}
                    placeholder={
                      voiceRecorder.isRecording
                        ? `Recording speech... (${voiceRecorder.recordingDuration}s) Click red button to finish`
                        : 'Speak with microphone or type prompt (Enter to send)...'
                    }
                    className="bg-transparent flex-1 text-xs text-white placeholder-slate-500 outline-none disabled:opacity-50"
                  />
                </div>

                {/* Send / Stop Button */}
                {isGenerating || voiceRecorder.isPlayingAudio ? (
                  <button
                    type="button"
                    onClick={handleStopAll}
                    className="p-3 rounded-xl bg-rose-600 hover:bg-rose-500 text-white font-semibold transition-all shadow-glow-subtle"
                    title="Stop Generation / Audio Playback"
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
                  {showTester ? '▼ Hide Voice & Orb Simulator' : '▶ Voice Pipeline Simulator'}
                </button>

                {showTester && (
                  <div className="flex flex-wrap items-center justify-center gap-2 p-2.5 mt-2 rounded-xl bg-slate-950/60 border border-slate-800 text-[11px] font-mono text-slate-400 animate-fadeIn">
                    <span className="text-slate-500">Pipeline Test:</span>
                    <button
                      onClick={() =>
                        handleSendMessage(
                          'Hello HEVIKA! Give me a quick status briefing of your voice and AI intelligence.'
                        )
                      }
                      className="px-2.5 py-1 rounded bg-cyan-950 text-cyan-300 border border-cyan-800 hover:bg-cyan-900 font-semibold"
                    >
                      ▶ Simulate Full Turn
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
                      onClick={() => updateAssistantState('listening', 'Microphone active...', '')}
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
                        updateAssistantState('thinking', 'Faster-Whisper STT processing...', 'Reasoning...')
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
                          'HEVIKA synthesizing speech with neural TTS...'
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
              Assistant Docked. Click to expand or click microphone.
            </p>
          </div>
        )}
      </main>

      {/* 3. FOOTER & TRAY WIDGET */}
      <footer className="relative z-20 px-6 py-3 flex items-center justify-between text-[11px] font-mono text-slate-500 border-t border-slate-800/40">
        <div className="flex items-center gap-4">
          <div className="flex items-center gap-1.5 text-slate-400">
            <Command className="w-3.5 h-3.5 text-cyan-400" />
            <span>Shortcut: Alt + Space to Record / Summon</span>
          </div>
          <span className="text-slate-800">|</span>
          <div className="hidden sm:flex items-center gap-1.5">
            <Shield className="w-3.5 h-3.5 text-emerald-400" />
            <span>100% On-Device Voice Processing • No Cloud Audio Transmission</span>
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
          handleSendMessage('Hey HEVIKA, voice status check.');
        }}
        isPaused={isPaused}
        onTogglePause={() => setIsPaused(!isPaused)}
      />
    </div>
  );
};
