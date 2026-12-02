import React, { useState, useEffect, useRef, useCallback } from 'react';
import {
  LayoutDashboard,
  Mic,
  Send,
  Square,
  Volume2,
  VolumeX,
  X,
  Move,
  Keyboard,
  AlertTriangle,
} from 'lucide-react';
import { AssistantState, BackendStatusState, UnifiedRuntimeStatus } from '../types';
import { VoiceOrb } from './VoiceOrb';
import { AudioWaveVisualizer } from './AudioWaveVisualizer';
import { apiService } from '../services/api';
import { tauriService } from '../services/tauri';
import { useVoiceRecorder } from '../hooks/useVoiceRecorder';

interface FloatingAssistantOverlayProps {
  backendStatus: BackendStatusState;
  runtimeStatus?: UnifiedRuntimeStatus;
  onOpenDashboard: () => void;
  onOpenRuntimeModal?: () => void;
}

type PipelineStage =
  | 'STANDBY'
  | 'WAKE_DETECTED'
  | 'LISTENING'
  | 'TRANSCRIBING'
  | 'PROCESSING'
  | 'SPEAKING'
  | 'FOLLOW_UP';

const DEFAULT_CAPTURE_MS = 6000;
const DEFAULT_FOLLOWUP_MS = 5000;

export const FloatingAssistantOverlay: React.FC<FloatingAssistantOverlayProps> = ({
  runtimeStatus,
  onOpenDashboard,
}) => {
  const [orbState, setOrbState] = useState<AssistantState>('idle');
  const [pipelineStage, setPipelineStage] = useState<PipelineStage>('STANDBY');
  const [transcript, setTranscript] = useState<string>('');
  const [response, setResponse] = useState<string>('');
  const [inputText, setInputText] = useState<string>('');
  const [showTextInput, setShowTextInput] = useState<boolean>(false);
  const [activeConversationId, setActiveConversationId] = useState<string | undefined>(undefined);
  const [autoSpeak, setAutoSpeak] = useState<boolean>(true);
  const [errorNotice, setErrorNotice] = useState<string | null>(null);
  const [wakePhraseLabel, setWakePhraseLabel] = useState<string>('Hey HEVIKA');

  const abortControllerRef = useRef<AbortController | null>(null);
  const captureTimerRef = useRef<number | null>(null);
  const followUpTimerRef = useRef<number | null>(null);
  const isProcessingRef = useRef<boolean>(false);
  const voiceRecorder = useVoiceRecorder();

  const getFollowUpMs = () => {
    try {
      const saved = localStorage.getItem('hevika_followup_timeout_sec');
      const sec = saved ? parseInt(saved, 10) : 5;
      return isNaN(sec) || sec < 0 ? DEFAULT_FOLLOWUP_MS : sec * 1000;
    } catch {
      return DEFAULT_FOLLOWUP_MS;
    }
  };

  const clearTimers = () => {
    if (captureTimerRef.current) {
      clearTimeout(captureTimerRef.current);
      captureTimerRef.current = null;
    }
    if (followUpTimerRef.current) {
      clearTimeout(followUpTimerRef.current);
      followUpTimerRef.current = null;
    }
  };

  useEffect(() => {
    apiService
      .getWakeWordStatus()
      .then((ww) => {
        if (ww?.wake_phrase) setWakePhraseLabel(ww.wake_phrase);
      })
      .catch(() => {});

    const onAuthChanged = () => {
      if (!apiService.getStoredToken()) {
        setActiveConversationId(undefined);
        setTranscript('');
        setResponse('');
      }
    };
    window.addEventListener('hevika-auth-changed', onAuthChanged);
    window.addEventListener('storage', onAuthChanged);

    return () => {
      clearTimers();
      window.removeEventListener('hevika-auth-changed', onAuthChanged);
      window.removeEventListener('storage', onAuthChanged);
    };
  }, []);

  const syncBackendState = async (newState: AssistantState, newTranscript?: string, newResponse?: string) => {
    setOrbState(newState);
    try {
      await apiService.updateAssistantState({
        state: newState,
        current_transcript: newTranscript,
        last_response: newResponse,
      });
    } catch {
      // local fallback
    }
  };

  const returnToStandbyAndHide = useCallback(async () => {
    clearTimers();
    setPipelineStage('STANDBY');
    await syncBackendState('idle');
    try {
      await apiService.dismissAssistant();
    } catch {
      // ignore
    }
    if (tauriService.isTauri()) {
      await tauriService.hideAssistantOrb();
    }
  }, []);

  const handleStopAll = useCallback(() => {
    clearTimers();
    isProcessingRef.current = false;
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    if (voiceRecorder.isRecording) {
      voiceRecorder.cancelRecording();
    }
    voiceRecorder.stopAudioPlayback();
    setPipelineStage('STANDBY');
    syncBackendState('idle');
  }, [voiceRecorder]);

  // Core Voice + Cloud Groq + Local TTS Turn
  const handleSendMessage = useCallback(
    async (userPrompt: string) => {
      if (!userPrompt.trim() || isProcessingRef.current) return;
      isProcessingRef.current = true;
      clearTimers();
      setErrorNotice(null);
      setTranscript(userPrompt);
      setResponse('');
      setPipelineStage('PROCESSING');
      voiceRecorder.stopAudioPlayback();
      await syncBackendState('thinking', userPrompt, '');

      if (abortControllerRef.current) {
        abortControllerRef.current.abort();
      }
      const abortController = new AbortController();
      abortControllerRef.current = abortController;

      let accumulated = '';
      let firstTokenSynced = false;

      try {
        await apiService.streamChatMessage(
          userPrompt,
          activeConversationId,
          undefined,
          (token: string) => {
            accumulated += token;
            setResponse(accumulated);
            setPipelineStage('SPEAKING');
            setOrbState('speaking');
            if (!firstTokenSynced) {
              firstTokenSynced = true;
              syncBackendState('speaking', userPrompt, '');
            }
          },
          async (fullReply: string, convId: string) => {
            isProcessingRef.current = false;
            setActiveConversationId(convId);
            setResponse(fullReply);

            const enterFollowUpWindow = () => {
              const followUpMs = getFollowUpMs();
              if (followUpMs > 0) {
                setPipelineStage('FOLLOW_UP');
                syncBackendState('idle', userPrompt, fullReply);
                followUpTimerRef.current = window.setTimeout(() => {
                  returnToStandbyAndHide();
                }, followUpMs);
              } else {
                returnToStandbyAndHide();
              }
            };

            if (autoSpeak && fullReply.trim()) {
              try {
                const ttsResp = await apiService.synthesizeSpeech(fullReply.slice(0, 700), undefined, 1.0, 1.0);
                if (ttsResp.audio_base64) {
                  setPipelineStage('SPEAKING');
                  await syncBackendState('speaking', userPrompt, fullReply);
                  voiceRecorder.playAudioBase64(ttsResp.audio_base64, ttsResp.audio_format, () => {
                    enterFollowUpWindow();
                  });
                  return;
                }
              } catch {
                // Graceful TTS failure handling: display text & continue lifecycle
              }
            }
            enterFollowUpWindow();
          },
          (errMsg: string) => {
            isProcessingRef.current = false;
            setErrorNotice(errMsg || 'HEVIKA Cloud is currently unavailable.');
            setPipelineStage('FOLLOW_UP');
            syncBackendState('idle');
            followUpTimerRef.current = window.setTimeout(() => {
              returnToStandbyAndHide();
            }, 5000);
          },
          abortController.signal
        );
      } finally {
        isProcessingRef.current = false;
      }
    },
    [activeConversationId, autoSpeak, returnToStandbyAndHide, voiceRecorder]
  );

  // Finish mic capture & run local faster-whisper STT -> HEVIKA Cloud
  const finishCaptureAndProcess = useCallback(async () => {
    clearTimers();
    const audioBlob = await voiceRecorder.stopRecording();
    if (!audioBlob || audioBlob.size <= 32) {
      setErrorNotice('No speech audio captured. Please speak clearly and tap again.');
      setPipelineStage('STANDBY');
      setOrbState('idle');
      return;
    }

    setPipelineStage('TRANSCRIBING');
    setOrbState('thinking');
    setErrorNotice(null);

    try {
      const sttRes = await apiService.transcribeAudioBlob(audioBlob);
      const spoken = sttRes.text.trim();
      if (spoken) {
        await handleSendMessage(spoken);
      } else {
        setResponse("Didn't catch any speech. Tap the orb to speak again.");
        setPipelineStage('FOLLOW_UP');
        setOrbState('idle');
        followUpTimerRef.current = window.setTimeout(() => returnToStandbyAndHide(), 3500);
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Microphone transcription unavailable.';
      setErrorNotice(msg);
      setPipelineStage('STANDBY');
      setOrbState('idle');
    }
  }, [handleSendMessage, returnToStandbyAndHide, voiceRecorder]);

  // Start capturing voice command (optionally with timed auto-stop after wake word)
  const startVoiceCapture = useCallback(
    async (autoStopAfterWake: boolean = false) => {
      clearTimers();
      setErrorNotice(null);
      voiceRecorder.stopAudioPlayback();

      const started = await voiceRecorder.startRecording();
      if (!started) {
        setErrorNotice(voiceRecorder.errorMessage || 'Microphone access unavailable.');
        setPipelineStage('STANDBY');
        setOrbState('idle');
        return;
      }

      setPipelineStage('LISTENING');
      await syncBackendState('listening');

      if (autoStopAfterWake) {
        captureTimerRef.current = window.setTimeout(() => {
          finishCaptureAndProcess();
        }, DEFAULT_CAPTURE_MS);
      }
    },
    [finishCaptureAndProcess, voiceRecorder]
  );

  // Listen for native Rust wake-word activation event
  useEffect(() => {
    let unlisten: (() => void) | null = null;
    tauriService
      .listenToWakeTriggered(() => {
        setPipelineStage('WAKE_DETECTED');
        setTranscript('');
        setResponse('');
        startVoiceCapture(true);
      })
      .then((fn) => {
        unlisten = fn;
      });

    return () => {
      if (unlisten) unlisten();
    };
  }, [startVoiceCapture]);

  // Keyboard handling inside overlay (Alt+Space handled globally by Tauri outside web browser mode)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!tauriService.isTauri() && e.altKey && e.code === 'Space') {
        e.preventDefault();
        if (voiceRecorder.isRecording) {
          finishCaptureAndProcess();
        } else {
          startVoiceCapture(false);
        }
      } else if (e.key === 'Escape') {
        handleStopAll();
        returnToStandbyAndHide();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [finishCaptureAndProcess, handleStopAll, returnToStandbyAndHide, startVoiceCapture, voiceRecorder.isRecording]);

  const handleOrbClick = () => {
    if (voiceRecorder.isRecording) {
      finishCaptureAndProcess();
    } else if (pipelineStage === 'SPEAKING' || pipelineStage === 'PROCESSING') {
      // Allow voice interruption!
      handleStopAll();
      startVoiceCapture(false);
    } else {
      startVoiceCapture(false);
    }
  };

  const handleTextSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!inputText.trim()) return;
    const msg = inputText.trim();
    setInputText('');
    handleSendMessage(msg);
  };

  const hasContentBubble = Boolean(
    transcript || response || errorNotice || showTextInput || pipelineStage !== 'STANDBY'
  );

  return (
    <div className="h-screen w-screen bg-transparent flex flex-col justify-end items-center p-3 pb-4 select-none overflow-hidden">
      {/* Compact Floating Glass Response & Input Card (Transparent background outside) */}
      <div className="w-full max-w-[400px] flex flex-col items-center gap-3 animate-orb-rise">
        {hasContentBubble && (
          <div className="w-full rounded-2xl bg-[#060b1c]/90 border border-cyan-500/35 backdrop-blur-xl p-3.5 shadow-[0_10px_40px_rgba(2,6,23,0.85)] space-y-2.5 text-xs">
            {/* Compact Status Bar inside bubble */}
            <div className="flex items-center justify-between text-[10px] font-mono text-slate-400">
              <div className="flex items-center gap-1.5">
                <span
                  className={`w-1.5 h-1.5 rounded-full ${
                    pipelineStage === 'LISTENING'
                      ? 'bg-cyan-400 animate-ping'
                      : pipelineStage === 'PROCESSING' || pipelineStage === 'TRANSCRIBING'
                      ? 'bg-violet-400 animate-pulse'
                      : pipelineStage === 'SPEAKING'
                      ? 'bg-blue-400 animate-pulse'
                      : 'bg-emerald-400'
                  }`}
                />
                <span className="uppercase tracking-wider text-cyan-300 font-semibold">
                  {pipelineStage.replace('_', ' ')}
                </span>
                {runtimeStatus && !runtimeStatus.cloud_connected ? (
                  <span className="text-amber-400 ml-1">(Cloud Offline)</span>
                ) : runtimeStatus && (!runtimeStatus.groq_ready || !runtimeStatus.model_available) ? (
                  <span className="text-rose-400 ml-1">(AI Unavailable)</span>
                ) : runtimeStatus?.auth_status === 'invalid' ? (
                  <span className="text-amber-400 ml-1">(Session Expired)</span>
                ) : null}
              </div>

              <div className="flex items-center gap-1">
                <button
                  onClick={() => setAutoSpeak(!autoSpeak)}
                  className="p-1 rounded-lg hover:bg-slate-800/80 text-slate-400 hover:text-cyan-300 transition-colors"
                  title={autoSpeak ? 'Mute TTS Voice' : 'Unmute TTS Voice'}
                >
                  {autoSpeak ? <Volume2 className="w-3.5 h-3.5" /> : <VolumeX className="w-3.5 h-3.5" />}
                </button>
                <button
                  onClick={onOpenDashboard}
                  className="p-1 rounded-lg hover:bg-slate-800/80 text-slate-400 hover:text-cyan-300 transition-colors"
                  title="Open Management Dashboard"
                >
                  <LayoutDashboard className="w-3.5 h-3.5" />
                </button>
                <button
                  onClick={() => {
                    handleStopAll();
                    returnToStandbyAndHide();
                  }}
                  className="p-1 rounded-lg hover:bg-rose-950/70 text-slate-400 hover:text-rose-300 transition-colors"
                  title="Hide Orb to Tray"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>

            {/* Waveform while listening */}
            {voiceRecorder.isRecording && (
              <AudioWaveVisualizer
                state="listening"
                barCount={20}
                liveBars={voiceRecorder.waveformBars}
              />
            )}

            {/* User Transcript */}
            {transcript && (
              <p className="text-[11px] text-cyan-200/90 bg-cyan-950/40 border border-cyan-800/40 rounded-xl px-2.5 py-1.5 leading-snug">
                &ldquo;{transcript}&rdquo;
              </p>
            )}

            {/* AI Response */}
            {response && (
              <div className="text-slate-100 text-xs leading-relaxed max-h-36 overflow-y-auto pr-1 whitespace-pre-wrap">
                {response}
              </div>
            )}

            {/* Recoverable Error */}
            {errorNotice && (
              <div className="flex items-center gap-2 text-[11px] text-amber-300 bg-amber-950/40 border border-amber-700/50 rounded-xl px-2.5 py-1.5">
                <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                <span>{errorNotice}</span>
              </div>
            )}

            {/* Prompt Sign In gently inside active bubble if unauthenticated */}
            {!apiService.getStoredToken() && (
              <button
                type="button"
                onClick={onOpenDashboard}
                className="w-full flex items-center justify-between text-[11px] text-cyan-300 bg-cyan-950/35 hover:bg-cyan-950/55 border border-cyan-500/25 rounded-xl px-2.5 py-1.5 transition-colors"
              >
                <span>Sign in to sync HEVIKA Cloud conversations</span>
                <span className="font-mono text-[10px] underline">Open Account</span>
              </button>
            )}

            {/* Optional Text Prompt */}
            {showTextInput && (
              <form onSubmit={handleTextSubmit} className="flex items-center gap-1.5 pt-0.5">
                <input
                  type="text"
                  value={inputText}
                  onChange={(e) => setInputText(e.target.value)}
                  placeholder="Ask HEVIKA..."
                  autoFocus
                  className="flex-1 bg-slate-950/90 border border-cyan-500/30 focus:border-cyan-400 rounded-xl px-3 py-1.5 text-xs text-white placeholder-slate-500 outline-none"
                />
                <button
                  type="submit"
                  disabled={!inputText.trim()}
                  className="p-1.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 text-slate-950 disabled:opacity-40"
                >
                  <Send className="w-3.5 h-3.5" />
                </button>
              </form>
            )}
          </div>
        )}

        {/* Siri-Style Floating Circular Orb + Compact Hover Dock */}
        <div className="relative flex items-center justify-center group">
          {/* Left Floating Mini Control Pill (Drag + Keyboard) */}
          <div className="flex items-center gap-1 mr-2 opacity-75 group-hover:opacity-100 transition-opacity bg-[#060b1c]/85 border border-cyan-500/25 backdrop-blur-md rounded-full px-2 py-1">
            <span
              data-tauri-drag-region
              className="p-1 text-slate-400 hover:text-cyan-300 cursor-move"
              title="Drag Floating Orb"
            >
              <Move className="w-3.5 h-3.5 pointer-events-none" />
            </span>
            <button
              onClick={() => setShowTextInput((prev) => !prev)}
              className="p-1 text-slate-400 hover:text-cyan-300 transition-colors"
              title="Type a Question"
            >
              <Keyboard className="w-3.5 h-3.5" />
            </button>
          </div>

          {/* Center Circular Voice Orb */}
          <VoiceOrb
            compact={true}
            state={orbState}
            onClick={handleOrbClick}
            labelOverride={
              pipelineStage === 'FOLLOW_UP'
                ? 'Follow-up'
                : pipelineStage === 'TRANSCRIBING'
                ? 'Transcribing'
                : undefined
            }
          />

          {/* Right Floating Mini Control Pill (Mic/Stop + Dashboard + Hide) */}
          <div className="flex items-center gap-1 ml-2 opacity-75 group-hover:opacity-100 transition-opacity bg-[#060b1c]/85 border border-violet-500/25 backdrop-blur-md rounded-full px-2 py-1">
            {pipelineStage === 'SPEAKING' || pipelineStage === 'PROCESSING' || voiceRecorder.isRecording ? (
              <button
                onClick={voiceRecorder.isRecording ? finishCaptureAndProcess : handleStopAll}
                className="p-1 text-rose-400 hover:text-rose-300 transition-colors"
                title={voiceRecorder.isRecording ? 'Finish Speaking' : 'Stop / Interrupt'}
              >
                <Square className="w-3.5 h-3.5 fill-current" />
              </button>
            ) : (
              <button
                onClick={() => startVoiceCapture(false)}
                className="p-1 text-cyan-400 hover:text-cyan-300 transition-colors"
                title={`Speak Command (${wakePhraseLabel})`}
              >
                <Mic className="w-3.5 h-3.5" />
              </button>
            )}

            <button
              onClick={onOpenDashboard}
              className="p-1 text-slate-400 hover:text-cyan-300 transition-colors"
              title="Open Control Dashboard"
            >
              <LayoutDashboard className="w-3.5 h-3.5" />
            </button>
            {tauriService.isTauri() && (
              <button
                onClick={() => returnToStandbyAndHide()}
                className="p-1 text-slate-400 hover:text-rose-300 transition-colors"
                title="Hide Orb to Tray"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
