import { useState, useRef, useEffect, useCallback } from 'react';

export type MicPermissionStatus = 'prompt' | 'granted' | 'denied' | 'unsupported';

export interface UseVoiceRecorderReturn {
  isRecording: boolean;
  isPlayingAudio: boolean;
  permissionStatus: MicPermissionStatus;
  recordingDuration: number;
  audioLevel: number;
  waveformBars: number[];
  errorMessage: string | null;
  startRecording: () => Promise<boolean>;
  stopRecording: () => Promise<Blob | null>;
  cancelRecording: () => void;
  playAudioBase64: (base64Audio: string, format?: string, onEnded?: () => void) => void;
  stopAudioPlayback: () => void;
}

export const useVoiceRecorder = (): UseVoiceRecorderReturn => {
  const [isRecording, setIsRecording] = useState<boolean>(false);
  const [isPlayingAudio, setIsPlayingAudio] = useState<boolean>(false);
  const [permissionStatus, setPermissionStatus] = useState<MicPermissionStatus>('prompt');
  const [recordingDuration, setRecordingDuration] = useState<number>(0);
  const [audioLevel, setAudioLevel] = useState<number>(0);
  const [waveformBars, setWaveformBars] = useState<number[]>(Array(24).fill(10));
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const selectedMimeRef = useRef<string>('audio/webm');
  const isRecordingRef = useRef<boolean>(false);
  const audioChunksRef = useRef<Blob[]>([]);
  const audioContextRef = useRef<AudioContext | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const animFrameRef = useRef<number | null>(null);
  const timerRef = useRef<number | null>(null);
  const activeAudioElementRef = useRef<HTMLAudioElement | null>(null);

  // Check microphone permissions on mount
  useEffect(() => {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setPermissionStatus('unsupported');
      return;
    }

    if (navigator.permissions && navigator.permissions.query) {
      navigator.permissions
        .query({ name: 'microphone' as PermissionName })
        .then((result) => {
          setPermissionStatus(result.state as MicPermissionStatus);
          result.onchange = () => {
            setPermissionStatus(result.state as MicPermissionStatus);
          };
        })
        .catch(() => {
          // Fallback
          setPermissionStatus('prompt');
        });
    }
  }, []);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop());
      }
      if (animFrameRef.current) {
        cancelAnimationFrame(animFrameRef.current);
      }
      if (timerRef.current) {
        clearInterval(timerRef.current);
      }
      if (activeAudioElementRef.current) {
        activeAudioElementRef.current.pause();
      }
    };
  }, []);

  const updateAudioLevels = useCallback(() => {
    if (!analyserRef.current || !isRecordingRef.current) return;

    const dataArray = new Uint8Array(analyserRef.current.frequencyBinCount);
    analyserRef.current.getByteFrequencyData(dataArray);

    // Compute average volume level
    let sum = 0;
    for (let i = 0; i < dataArray.length; i++) {
      sum += dataArray[i];
    }
    const avg = sum / dataArray.length;
    setAudioLevel(avg / 255.0);

    // Sample 24 visualizer bars
    const step = Math.floor(dataArray.length / 24);
    const bars: number[] = [];
    for (let i = 0; i < 24; i++) {
      const val = dataArray[i * step] || 0;
      bars.push(Math.max(10, Math.min(100, Math.round((val / 255.0) * 100))));
    }
    setWaveformBars(bars);

    animFrameRef.current = requestAnimationFrame(updateAudioLevels);
  }, []);

  const startRecording = async (): Promise<boolean> => {
    setErrorMessage(null);
    audioChunksRef.current = [];

    // Stop existing audio playback if speaking
    stopAudioPlayback();

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });

      streamRef.current = stream;
      setPermissionStatus('granted');

      // Audio analysis for real-time waveform visualization
      const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      const audioCtx = new AudioCtx();
      audioContextRef.current = audioCtx;

      const source = audioCtx.createMediaStreamSource(stream);
      const analyser = audioCtx.createAnalyser();
      analyser.fftSize = 64;
      source.connect(analyser);
      analyserRef.current = analyser;

      // Select supported audio mime type preserving explicit container format
      const mimeTypes = [
        'audio/webm;codecs=opus',
        'audio/webm',
        'audio/ogg;codecs=opus',
        'audio/mp4',
        'audio/wav',
      ];
      let selectedMime = '';
      for (const m of mimeTypes) {
        if (typeof MediaRecorder !== 'undefined' && MediaRecorder.isTypeSupported(m)) {
          selectedMime = m;
          break;
        }
      }

      const recorder = new MediaRecorder(stream, selectedMime ? { mimeType: selectedMime } : undefined);
      selectedMimeRef.current = recorder.mimeType || selectedMime || 'audio/webm';
      mediaRecorderRef.current = recorder;

      recorder.ondataavailable = (e) => {
        if (e.data && e.data.size > 0) {
          audioChunksRef.current.push(e.data);
        }
      };

      recorder.start(100);
      isRecordingRef.current = true;
      setIsRecording(true);
      setRecordingDuration(0);

      // Duration ticker
      timerRef.current = window.setInterval(() => {
        setRecordingDuration((prev) => prev + 1);
      }, 1000);

      // Start animation loop
      animFrameRef.current = requestAnimationFrame(updateAudioLevels);

      return true;
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Microphone access denied or unavailable.';
      setErrorMessage(msg);
      setPermissionStatus('denied');
      setIsRecording(false);
      return false;
    }
  };

  const stopRecording = (): Promise<Blob | null> => {
    return new Promise((resolve) => {
      if (!mediaRecorderRef.current || mediaRecorderRef.current.state === 'inactive') {
        setIsRecording(false);
        resolve(null);
        return;
      }

      const recorder = mediaRecorderRef.current;

      recorder.onstop = () => {
        const mime = recorder.mimeType || selectedMimeRef.current || 'audio/webm';
        const blob = new Blob(audioChunksRef.current, { type: mime });
        audioChunksRef.current = [];
        isRecordingRef.current = false;

        // Cleanup stream & timers
        if (streamRef.current) {
          streamRef.current.getTracks().forEach((track) => track.stop());
          streamRef.current = null;
        }
        if (audioContextRef.current) {
          audioContextRef.current.close().catch(() => {});
          audioContextRef.current = null;
        }
        if (animFrameRef.current) {
          cancelAnimationFrame(animFrameRef.current);
          animFrameRef.current = null;
        }
        if (timerRef.current !== null) {
          window.clearInterval(timerRef.current);
          timerRef.current = null;
        }

        setIsRecording(false);
        setWaveformBars(Array(24).fill(10));
        setAudioLevel(0);
        resolve(blob);
      };

      try {
        if (typeof recorder.requestData === 'function' && recorder.state === 'recording') {
          try {
            recorder.requestData();
          } catch {
            // Some browsers ignore requestData immediately prior to stop
          }
        }
        recorder.stop();
      } catch {
        isRecordingRef.current = false;
        resolve(null);
      }
    });
  };

  const cancelRecording = () => {
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      try {
        mediaRecorderRef.current.stop();
      } catch {}
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    if (audioContextRef.current) {
      audioContextRef.current.close().catch(() => {});
      audioContextRef.current = null;
    }
    if (animFrameRef.current) {
      cancelAnimationFrame(animFrameRef.current);
      animFrameRef.current = null;
    }
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
    audioChunksRef.current = [];
    isRecordingRef.current = false;
    setIsRecording(false);
    setWaveformBars(Array(24).fill(10));
    setAudioLevel(0);
  };

  useEffect(() => {
    return () => {
      cancelRecording();
      stopAudioPlayback();
    };
  }, []);

  const playAudioBase64 = (base64Audio: string, format: string = 'audio/wav', onEnded?: () => void) => {
    stopAudioPlayback();

    try {
      const audio = new Audio(`data:${format};base64,${base64Audio}`);
      activeAudioElementRef.current = audio;
      setIsPlayingAudio(true);

      audio.onended = () => {
        setIsPlayingAudio(false);
        activeAudioElementRef.current = null;
        if (onEnded) onEnded();
      };

      audio.onerror = () => {
        setIsPlayingAudio(false);
        activeAudioElementRef.current = null;
      };

      audio.play().catch(() => {
        setIsPlayingAudio(false);
      });
    } catch {
      setIsPlayingAudio(false);
    }
  };

  const stopAudioPlayback = () => {
    if (activeAudioElementRef.current) {
      activeAudioElementRef.current.pause();
      activeAudioElementRef.current = null;
    }
    setIsPlayingAudio(false);
  };

  return {
    isRecording,
    isPlayingAudio,
    permissionStatus,
    recordingDuration,
    audioLevel,
    waveformBars,
    errorMessage,
    startRecording,
    stopRecording,
    cancelRecording,
    playAudioBase64,
    stopAudioPlayback,
  };
};
