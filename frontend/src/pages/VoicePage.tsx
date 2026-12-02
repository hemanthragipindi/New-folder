import React, { useState, useEffect } from 'react';
import {
  Mic,
  Radio,
  Volume2,
  Play,
  Square,
  CheckCircle,
  AlertTriangle,
  RefreshCw,
  UserCheck,
  Disc,
} from 'lucide-react';
import { SectionHeader } from '../components/SectionHeader';
import {
  VoiceSystemStatus,
  TTSVoice,
  STTTranscriptionResponse,
  SpeakerProfile,
} from '../types';
import { apiService } from '../services/api';
import { useVoiceRecorder } from '../hooks/useVoiceRecorder';
import { AudioWaveVisualizer } from '../components/AudioWaveVisualizer';

export const VoicePage: React.FC = () => {
  const [voiceStatus, setVoiceStatus] = useState<VoiceSystemStatus | null>(null);
  const [ttsVoices, setTtsVoices] = useState<TTSVoice[]>([]);
  const [selectedVoiceId, setSelectedVoiceId] = useState<string>('default');
  const [ttsText, setTtsText] = useState<string>(
    'Greetings! I am HEVIKA, your personal desktop AI assistant running locally on Windows.'
  );
  const [ttsRate, setTtsRate] = useState<number>(1.0);
  const [ttsVolume, setTtsVolume] = useState<number>(1.0);
  const [isSynthesizing, setIsSynthesizing] = useState<boolean>(false);

  // STT Testing State
  const [isTranscribing, setIsTranscribing] = useState<boolean>(false);
  const [transcriptionResult, setTranscriptionResult] = useState<STTTranscriptionResponse | null>(null);
  const [voiceError, setVoiceError] = useState<string | null>(null);

  // Wake Word State
  const [wakeWordActive, setWakeWordActive] = useState<boolean>(false);
  const [wakeThreshold, setWakeThreshold] = useState<number>(0.5);

  // Speaker Verification State
  const [speakerName, setSpeakerName] = useState<string>('');
  const [isEnrolling, setIsEnrolling] = useState<boolean>(false);
  const [enrolledProfiles, setEnrolledProfiles] = useState<SpeakerProfile[]>([]);
  const [verifyNotice, setVerifyNotice] = useState<string | null>(null);

  const voiceRecorder = useVoiceRecorder();
  const enrollRecorder = useVoiceRecorder();

  const fetchVoiceData = async () => {
    try {
      const [statusData, voicesData, speakerData] = await Promise.allSettled([
        apiService.getVoiceStatus(),
        apiService.getTTSVoices(),
        apiService.getSpeakerStatus(),
      ]);

      if (statusData.status === 'fulfilled') {
        setVoiceStatus(statusData.value);
        setWakeWordActive(statusData.value.wake_word_status.is_active);
        setWakeThreshold(statusData.value.wake_word_status.threshold);
      }
      if (voicesData.status === 'fulfilled') {
        setTtsVoices(voicesData.value.voices);
        if (voicesData.value.selected_voice_id) {
          setSelectedVoiceId(voicesData.value.selected_voice_id);
        }
      }
      if (speakerData.status === 'fulfilled') {
        setEnrolledProfiles(speakerData.value.profiles);
      }
    } catch {
      // Backend polling fallback
    }
  };

  useEffect(() => {
    fetchVoiceData();
  }, []);

  // Handle STT Recording test
  const handleToggleSTTRecord = async () => {
    setVoiceError(null);
    if (voiceRecorder.isRecording) {
      const blob = await voiceRecorder.stopRecording();
      if (!blob || blob.size <= 32) {
        setVoiceError('No audio captured from microphone. Hold or speak slightly longer and try again.');
        return;
      }
      setIsTranscribing(true);
      try {
        const res = await apiService.transcribeAudioBlob(blob);
        setTranscriptionResult(res);
      } catch (err: unknown) {
        const msg = err instanceof Error ? err.message : 'Transcription failed';
        setVoiceError(msg);
      } finally {
        setIsTranscribing(false);
      }
    } else {
      setTranscriptionResult(null);
      const started = await voiceRecorder.startRecording();
      if (!started) {
        setVoiceError(voiceRecorder.errorMessage || 'Microphone access denied or unavailable.');
      }
    }
  };

  // Handle TTS Synthesis test
  const handleSynthesize = async () => {
    if (!ttsText.trim() || isSynthesizing) return;
    setVoiceError(null);
    setIsSynthesizing(true);
    voiceRecorder.stopAudioPlayback();

    try {
      const res = await apiService.synthesizeSpeech(
        ttsText,
        selectedVoiceId,
        ttsRate,
        ttsVolume
      );
      if (res.audio_base64) {
        voiceRecorder.playAudioBase64(res.audio_base64, res.audio_format);
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Synthesis failed';
      setVoiceError(msg);
    } finally {
      setIsSynthesizing(false);
    }
  };

  // Handle Wake Word Control
  const handleToggleWakeWord = async () => {
    setVoiceError(null);
    const next = !wakeWordActive;
    try {
      const res = await apiService.controlWakeWord(next, 'Hey HEVIKA', wakeThreshold);
      setWakeWordActive(res.is_active);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Wake word control failed';
      setVoiceError(msg);
    }
  };

  // Handle Biometric Speaker Enrollment
  const handleEnrollSpeaker = async () => {
    setVoiceError(null);
    if (!speakerName.trim()) {
      setVoiceError('Please enter a speaker name before recording an enrollment sample.');
      return;
    }

    if (enrollRecorder.isRecording) {
      const blob = await enrollRecorder.stopRecording();
      if (!blob || blob.size <= 500) {
        setVoiceError('Voice enrollment sample was too short. Please speak for at least 2 seconds.');
        return;
      }
      setIsEnrolling(true);
      const reader = new FileReader();
      reader.onloadend = async () => {
        try {
          const b64 = String(reader.result || '');
          const profile = await apiService.enrollSpeaker(speakerName.trim(), b64);
          setEnrolledProfiles((prev) => [...prev, profile]);
          setSpeakerName('');
          setVerifyNotice(`Successfully enrolled voice fingerprint for '${profile.speaker_name}'`);
        } catch (err: unknown) {
          const msg = err instanceof Error ? err.message : 'Enrollment failed';
          setVoiceError(msg);
        } finally {
          setIsEnrolling(false);
        }
      };
      reader.readAsDataURL(blob);
    } else {
      if (voiceRecorder.isRecording) {
        voiceRecorder.cancelRecording();
      }
      setVerifyNotice('Recording voice sample (speak for 2-3 seconds, then click Finish)...');
      const started = await enrollRecorder.startRecording();
      if (!started) {
        setVerifyNotice(null);
        setVoiceError(enrollRecorder.errorMessage || 'Microphone access denied or unavailable.');
      }
    }
  };

  return (
    <div className="space-y-6 animate-fadeIn pb-12">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <SectionHeader
          icon={Mic}
          title="Voice Intelligence Studio"
          subtitle="Local Speech-to-Text (faster-whisper), Neural TTS, openWakeWord, and Biometric Verification"
        />
        <button
          onClick={fetchVoiceData}
          className="self-start sm:self-auto flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-900 border border-slate-800 text-slate-300 hover:text-white text-xs font-mono transition-colors"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          <span>Refresh Hardware Status</span>
        </button>
      </div>

      {voiceError && (
        <div className="p-3.5 rounded-xl bg-rose-950/50 border border-rose-700/60 text-xs text-rose-200 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0" />
            <span>{voiceError}</span>
          </div>
          <button
            onClick={() => setVoiceError(null)}
            className="text-xs font-mono text-rose-300 hover:text-white"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* TOP ROW: Subsystems Status Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {/* STT Status */}
        <div className="p-4 rounded-2xl bg-slate-900/60 border border-slate-800 space-y-2">
          <div className="flex items-center justify-between text-xs font-mono text-slate-400">
            <span className="flex items-center gap-1.5 text-cyan-400 font-semibold">
              <Mic className="w-3.5 h-3.5" />
              <span>STT Engine</span>
            </span>
            <span className="px-2 py-0.5 rounded bg-cyan-950 text-cyan-300 border border-cyan-800 text-[10px]">
              {voiceStatus?.stt_status.engine || 'faster-whisper'}
            </span>
          </div>
          <div className="text-xs space-y-1 font-mono text-slate-300">
            <p>Model: <span className="text-white font-semibold">{voiceStatus?.stt_status.model_size || 'base'}</span></p>
            <p>Device: <span className="text-slate-400">{voiceStatus?.stt_status.device || 'cpu'} ({voiceStatus?.stt_status.compute_type || 'int8'})</span></p>
            <p>Sample Rate: <span className="text-slate-400">{voiceStatus?.stt_status.sample_rate || 16000} Hz</span></p>
          </div>
        </div>

        {/* TTS Status */}
        <div className="p-4 rounded-2xl bg-slate-900/60 border border-slate-800 space-y-2">
          <div className="flex items-center justify-between text-xs font-mono text-slate-400">
            <span className="flex items-center gap-1.5 text-emerald-400 font-semibold">
              <Volume2 className="w-3.5 h-3.5" />
              <span>TTS Synthesizer</span>
            </span>
            <span className="px-2 py-0.5 rounded bg-emerald-950 text-emerald-300 border border-emerald-800 text-[10px]">
              {voiceStatus?.tts_status.active_engine || 'pyttsx3 (SAPI5)'}
            </span>
          </div>
          <div className="text-xs space-y-1 font-mono text-slate-300">
            <p>Voices: <span className="text-white font-semibold">{ttsVoices.length} Available</span></p>
            <p>Piper Compatible: <span className="text-slate-400">{voiceStatus?.tts_status.piper_available ? 'Ready' : 'Evaluated (Standby)'}</span></p>
            <p>Native SAPI5: <span className="text-emerald-400">Active</span></p>
          </div>
        </div>

        {/* Wake Word Status */}
        <div className="p-4 rounded-2xl bg-slate-900/60 border border-slate-800 space-y-2">
          <div className="flex items-center justify-between text-xs font-mono text-slate-400">
            <span className="flex items-center gap-1.5 text-indigo-400 font-semibold">
              <Radio className="w-3.5 h-3.5" />
              <span>Wake-Word</span>
            </span>
            <span
              className={`px-2 py-0.5 rounded text-[10px] border ${
                wakeWordActive
                  ? 'bg-cyan-950 text-cyan-300 border-cyan-800 animate-pulse'
                  : 'bg-slate-950 text-slate-500 border-slate-800'
              }`}
            >
              {wakeWordActive ? 'Active' : 'Disabled'}
            </span>
          </div>
          <div className="text-xs space-y-1 font-mono text-slate-300">
            <p>Phrase: <span className="text-white font-semibold">&quot;Hey HEVIKA&quot;</span></p>
            <p>Engine: <span className="text-slate-400">openWakeWord</span></p>
            <p>Threshold: <span className="text-slate-400">{(wakeThreshold * 100).toFixed(0)}%</span></p>
          </div>
        </div>

        {/* Speaker Verification */}
        <div className="p-4 rounded-2xl bg-slate-900/60 border border-slate-800 space-y-2">
          <div className="flex items-center justify-between text-xs font-mono text-slate-400">
            <span className="flex items-center gap-1.5 text-amber-400 font-semibold">
              <UserCheck className="w-3.5 h-3.5" />
              <span>Biometrics</span>
            </span>
            <span className="px-2 py-0.5 rounded bg-amber-950/80 text-amber-300 border border-amber-800 text-[10px]">
              Opt-In Only
            </span>
          </div>
          <div className="text-xs space-y-1 font-mono text-slate-300">
            <p>Enrolled: <span className="text-white font-semibold">{enrolledProfiles.length} Profiles</span></p>
            <p>Security: <span className="text-amber-400">Advisory</span></p>
            <p>Cloud Leakage: <span className="text-emerald-400">Zero (Local)</span></p>
          </div>
        </div>
      </div>

      {/* MAIN TWO-COLUMN LAB */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* COLUMN 1: Speech-to-Text Tester */}
        <div className="p-6 rounded-2xl bg-slate-950 border border-slate-800 space-y-5">
          <div className="flex items-center justify-between border-b border-slate-800/80 pb-3">
            <div className="flex items-center gap-2 text-white font-semibold text-sm">
              <Mic className="w-4 h-4 text-cyan-400" />
              <span>faster-whisper STT Interactive Tester</span>
            </div>
            <span className="text-[11px] font-mono text-slate-400">16kHz Mono Float32</span>
          </div>

          <div className="flex flex-col items-center justify-center p-6 rounded-xl bg-slate-900/50 border border-slate-800/80 space-y-4 text-center">
            {/* Live Visualizer */}
            <div className="w-full max-w-xs">
              <AudioWaveVisualizer
                state={voiceRecorder.isRecording ? 'listening' : 'idle'}
                barCount={20}
                liveBars={voiceRecorder.isRecording ? voiceRecorder.waveformBars : undefined}
              />
            </div>

            <button
              onClick={handleToggleSTTRecord}
              disabled={isTranscribing}
              className={`flex items-center gap-2 px-6 py-3 rounded-xl font-semibold text-xs transition-all shadow-glow-subtle ${
                voiceRecorder.isRecording
                  ? 'bg-rose-600 hover:bg-rose-500 text-white animate-pulse'
                  : 'bg-cyan-600 hover:bg-cyan-500 text-slate-950'
              } disabled:opacity-40`}
            >
              {voiceRecorder.isRecording ? (
                <>
                  <Square className="w-4 h-4 fill-current" />
                  <span>Stop & Transcribe ({voiceRecorder.recordingDuration}s)</span>
                </>
              ) : (
                <>
                  <Mic className="w-4 h-4" />
                  <span>Record Microphone Sample</span>
                </>
              )}
            </button>

            <p className="text-[11px] font-mono text-slate-500">
              {voiceRecorder.isRecording
                ? 'Listening to microphone... Click button above to transcribe with Whisper.'
                : 'Click button, speak an utterance, then stop to test local transcription.'}
            </p>
          </div>

          {/* Transcription Result Box */}
          {isTranscribing && (
            <div className="p-4 rounded-xl bg-cyan-950/40 border border-cyan-800/60 text-xs font-mono text-cyan-300 flex items-center gap-2 animate-fadeIn">
              <Disc className="w-4 h-4 animate-spin text-cyan-400" />
              <span>Transcribing with local faster-whisper model...</span>
            </div>
          )}

          {transcriptionResult && (
            <div className="p-4 rounded-xl bg-slate-900 border border-cyan-500/30 space-y-2 animate-fadeIn">
              <div className="flex items-center justify-between text-[11px] font-mono text-slate-400">
                <span className="text-cyan-400 font-semibold flex items-center gap-1">
                  <CheckCircle className="w-3.5 h-3.5 text-emerald-400" />
                  <span>Whisper Output</span>
                </span>
                <span>
                  Confidence: {(transcriptionResult.confidence * 100).toFixed(1)}% • Duration: {transcriptionResult.duration_seconds}s
                </span>
              </div>
              <p className="text-sm text-white font-sans font-medium leading-relaxed bg-slate-950/80 p-3 rounded-lg border border-slate-800">
                &quot;{transcriptionResult.text || '(Silence or noise detected)'}&quot;
              </p>
              <div className="text-[10px] font-mono text-slate-500">
                Processed in {transcriptionResult.processing_time_seconds}s on {voiceStatus?.stt_status.device || 'CPU'}
              </div>
            </div>
          )}
        </div>

        {/* COLUMN 2: Text-to-Speech Studio */}
        <div className="p-6 rounded-2xl bg-slate-950 border border-slate-800 space-y-5">
          <div className="flex items-center justify-between border-b border-slate-800/80 pb-3">
            <div className="flex items-center gap-2 text-white font-semibold text-sm">
              <Volume2 className="w-4 h-4 text-emerald-400" />
              <span>Text-to-Speech (TTS) Synthesizer Studio</span>
            </div>
            <span className="text-[11px] font-mono text-slate-400">Piper / Windows SAPI5</span>
          </div>

          <div className="space-y-4">
            {/* Voice Model Selection */}
            <div className="space-y-1.5 text-xs font-mono">
              <label className="text-slate-400">Voice Persona / Engine</label>
              <select
                value={selectedVoiceId}
                onChange={(e) => setSelectedVoiceId(e.target.value)}
                className="w-full bg-slate-900 border border-slate-800 rounded-xl px-3 py-2 text-slate-200 outline-none focus:border-cyan-500"
              >
                {ttsVoices.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.name} [{v.language}] - {v.engine}
                  </option>
                ))}
              </select>
            </div>

            {/* Input Speech Text */}
            <div className="space-y-1.5 text-xs font-mono">
              <label className="text-slate-400">Speech Utterance</label>
              <textarea
                rows={3}
                value={ttsText}
                onChange={(e) => setTtsText(e.target.value)}
                className="w-full bg-slate-900 border border-slate-800 rounded-xl p-3 text-slate-200 outline-none focus:border-cyan-500 font-sans text-xs resize-none"
              />
            </div>

            {/* Speed & Volume Sliders */}
            <div className="grid grid-cols-2 gap-4 text-xs font-mono">
              <div className="space-y-1">
                <div className="flex justify-between text-slate-400">
                  <span>Speech Rate</span>
                  <span>{ttsRate.toFixed(1)}x</span>
                </div>
                <input
                  type="range"
                  min="0.5"
                  max="2.0"
                  step="0.1"
                  value={ttsRate}
                  onChange={(e) => setTtsRate(parseFloat(e.target.value))}
                  className="w-full accent-cyan-400 cursor-pointer"
                />
              </div>

              <div className="space-y-1">
                <div className="flex justify-between text-slate-400">
                  <span>Volume</span>
                  <span>{(ttsVolume * 100).toFixed(0)}%</span>
                </div>
                <input
                  type="range"
                  min="0.1"
                  max="1.0"
                  step="0.05"
                  value={ttsVolume}
                  onChange={(e) => setTtsVolume(parseFloat(e.target.value))}
                  className="w-full accent-cyan-400 cursor-pointer"
                />
              </div>
            </div>

            {/* Action Buttons */}
            <div className="flex items-center gap-3 pt-2">
              <button
                onClick={handleSynthesize}
                disabled={isSynthesizing || !ttsText.trim()}
                className="flex-1 flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-slate-950 font-semibold text-xs transition-colors shadow-glow-subtle disabled:opacity-40"
              >
                {isSynthesizing ? (
                  <>
                    <Disc className="w-4 h-4 animate-spin" />
                    <span>Synthesizing...</span>
                  </>
                ) : (
                  <>
                    <Play className="w-4 h-4 fill-current" />
                    <span>Synthesize & Play</span>
                  </>
                )}
              </button>

              {voiceRecorder.isPlayingAudio && (
                <button
                  onClick={voiceRecorder.stopAudioPlayback}
                  className="flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-rose-600 hover:bg-rose-500 text-white font-semibold text-xs transition-colors"
                >
                  <Square className="w-3.5 h-3.5 fill-current" />
                  <span>Halt Audio</span>
                </button>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* BOTTOM ROW: Wake Word & Biometric Speaker Verification Console */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* openWakeWord Background Controller */}
        <div className="p-6 rounded-2xl bg-slate-950 border border-slate-800 space-y-4">
          <div className="flex items-center justify-between border-b border-slate-800/80 pb-3">
            <div className="flex items-center gap-2 text-white font-semibold text-sm">
              <Radio className="w-4 h-4 text-cyan-400" />
              <span>Wake-Word Engine (openWakeWord)</span>
            </div>
            <span className="text-[11px] font-mono text-slate-400">Zero Silent Activation</span>
          </div>

          <div className="space-y-3 text-xs font-mono">
            <div className="flex items-center justify-between p-4 rounded-xl bg-slate-900/60 border border-slate-800">
              <div>
                <p className="font-semibold text-white">
                  &quot;{voiceStatus?.wake_word_status.wake_phrase || 'Hey HEVIKA'}&quot; Wake Detection
                </p>
                <p className="text-[11px] text-slate-400 font-sans">
                  Detector model: <span className="font-mono text-cyan-300">{voiceStatus?.wake_word_status.active_model || 'hey_jarvis'}</span>
                  {voiceStatus?.wake_word_status.microphone_error ? ` — ${voiceStatus.wake_word_status.microphone_error}` : ''}
                </p>
              </div>
              <button
                onClick={handleToggleWakeWord}
                className={`px-4 py-2 rounded-xl text-xs font-semibold transition-colors ${
                  wakeWordActive
                    ? 'bg-rose-950/80 text-rose-300 border border-rose-800'
                    : 'bg-cyan-600 text-slate-950 hover:bg-cyan-500'
                }`}
              >
                {wakeWordActive ? 'Disable Listening' : 'Enable Listening'}
              </button>
            </div>

            <div className="space-y-1.5 p-3 rounded-xl bg-slate-900/40 border border-slate-800/60">
              <div className="flex justify-between text-slate-400">
                <span>Confidence Sensitivity Threshold</span>
                <span>{(wakeThreshold * 100).toFixed(0)}%</span>
              </div>
              <input
                type="range"
                min="0.2"
                max="0.9"
                step="0.05"
                value={wakeThreshold}
                onChange={(e) => setWakeThreshold(parseFloat(e.target.value))}
                className="w-full accent-cyan-400 cursor-pointer"
              />
              <p className="text-[10px] text-slate-500 font-sans">
                Debounce window: 3.0s (prevents repetitive activations on continuous background speech)
              </p>
            </div>
          </div>
        </div>

        {/* Biometric Speaker Verification Console */}
        <div className="p-6 rounded-2xl bg-slate-950 border border-slate-800 space-y-4">
          <div className="flex items-center justify-between border-b border-slate-800/80 pb-3">
            <div className="flex items-center gap-2 text-white font-semibold text-sm">
              <UserCheck className="w-4 h-4 text-amber-400" />
              <span>Biometric Speaker Verification</span>
            </div>
            <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-amber-950/60 text-amber-300 border border-amber-800">
              Security Advisory
            </span>
          </div>

          <div className="space-y-3 text-xs font-mono">
            {/* Security Notice */}
            <div className="p-3 rounded-xl bg-amber-950/20 border border-amber-800/40 text-[11px] text-amber-200/90 space-y-1 font-sans">
              <p className="font-semibold flex items-center gap-1.5 text-amber-300">
                <AlertTriangle className="w-3.5 h-3.5" />
                <span>Biometric Limitations & Policy</span>
              </p>
              <p className="leading-relaxed">
                Acoustic verification is susceptible to False Acceptance (FAR) and False Rejection (FRR).
                Enrollment is strictly opt-in. Under HEVIKA security guidelines, voice matching is convenience-only
                and is never used for administrative or destructive commands.
              </p>
            </div>

            {/* Opt-In Enrollment Form */}
            <div className="flex items-center gap-2">
              <input
                type="text"
                placeholder="Speaker Name (e.g. Primary User)"
                value={speakerName}
                onChange={(e) => setSpeakerName(e.target.value)}
                className="flex-1 bg-slate-900 border border-slate-800 rounded-xl px-3 py-2 text-slate-200 outline-none focus:border-amber-500 text-xs"
              />
              <button
                onClick={handleEnrollSpeaker}
                disabled={isEnrolling}
                className={`px-4 py-2 rounded-xl text-xs font-semibold transition-colors flex items-center gap-1.5 ${
                  enrollRecorder.isRecording
                    ? 'bg-rose-600 text-white animate-pulse'
                    : 'bg-amber-600 hover:bg-amber-500 text-slate-950'
                }`}
              >
                {enrollRecorder.isRecording ? (
                  <>
                    <Square className="w-3.5 h-3.5 fill-current" />
                    <span>Finish Sample</span>
                  </>
                ) : (
                  <>
                    <Mic className="w-3.5 h-3.5" />
                    <span>Opt-In Enroll</span>
                  </>
                )}
              </button>
            </div>

            {verifyNotice && (
              <p className="text-[11px] text-emerald-400 font-sans p-2 rounded bg-emerald-950/40 border border-emerald-900/60">
                {verifyNotice}
              </p>
            )}

            {/* Enrolled Profiles Listing */}
            <div className="pt-1 space-y-1.5">
              <span className="text-slate-400 text-[11px]">Enrolled Voice Profiles ({enrolledProfiles.length}):</span>
              {enrolledProfiles.length === 0 ? (
                <p className="text-slate-500 text-[11px] font-sans italic">
                  No voice profiles enrolled yet. Enrollment is 100% voluntary.
                </p>
              ) : (
                <div className="space-y-1">
                  {enrolledProfiles.map((p) => (
                    <div
                      key={p.profile_id}
                      className="flex items-center justify-between p-2 rounded-lg bg-slate-900/70 border border-slate-800 text-[11px]"
                    >
                      <span className="text-white font-medium">{p.speaker_name}</span>
                      <span className="text-slate-500">{p.profile_id}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
