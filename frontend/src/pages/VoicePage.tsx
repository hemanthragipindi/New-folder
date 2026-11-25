import React from 'react';
import { Mic, Sliders } from 'lucide-react';
import { SectionHeader } from '../components/SectionHeader';
import { PlaceholderCard } from '../components/PlaceholderCard';

export const VoicePage: React.FC = () => {
  return (
    <div className="space-y-6 animate-fadeIn">
      <SectionHeader
        icon={Mic}
        title="Voice Interface"
        subtitle="Siri-style floating voice assistant with biometric speaker verification"
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          {/* Voice Interface Simulator */}
          <div className="hevika-glass rounded-2xl p-8 border-slate-800/80 flex flex-col items-center justify-center text-center">
            <div className="relative mb-6">
              {/* Outer Glow Ring */}
              <div className="w-32 h-32 rounded-full border border-cyan-500/20 flex items-center justify-center animate-pulse">
                <div className="w-24 h-24 rounded-full border border-cyan-500/40 flex items-center justify-center">
                  <div className="w-16 h-16 rounded-full bg-cyan-950/80 border border-cyan-400 flex items-center justify-center text-cyan-400 shadow-[0_0_25px_rgba(0,240,255,0.3)]">
                    <Mic className="w-7 h-7" />
                  </div>
                </div>
              </div>
            </div>

            <h3 className="text-lg font-semibold text-white mb-1">Voice Orb Standby</h3>
            <p className="text-xs text-slate-400 max-w-md font-mono mb-6">
              Wake word: &quot;Hey HEVIKA&quot; (Phase 3 Engine)
            </p>

            <div className="flex items-center gap-3">
              <span className="px-3 py-1 text-xs font-mono rounded-full bg-slate-900 border border-slate-800 text-slate-400">
                Microphone Inactive
              </span>
              <span className="px-3 py-1 text-xs font-mono rounded-full bg-slate-900 border border-slate-800 text-slate-400">
                Speaker Verification Ready
              </span>
            </div>
          </div>

          {/* Voice Configuration Controls Mock */}
          <div className="hevika-glass rounded-2xl p-6 border-slate-800/80 space-y-4">
            <h4 className="text-sm font-semibold text-white flex items-center gap-2">
              <Sliders className="w-4 h-4 text-cyan-400" />
              <span>Voice Parameters (Planned Phase 3)</span>
            </h4>

            <div className="space-y-3 text-xs">
              <div className="flex items-center justify-between p-3 rounded-xl bg-slate-900/60 border border-slate-800">
                <div>
                  <p className="font-medium text-slate-200">Always-Listening Wake Word</p>
                  <p className="text-slate-400 text-[11px]">Activate floating orb on &quot;Hey HEVIKA&quot;</p>
                </div>
                <div className="w-10 h-5 bg-slate-800 rounded-full flex items-center p-0.5 cursor-not-allowed">
                  <div className="w-4 h-4 bg-slate-600 rounded-full" />
                </div>
              </div>

              <div className="flex items-center justify-between p-3 rounded-xl bg-slate-900/60 border border-slate-800">
                <div>
                  <p className="font-medium text-slate-200">Speaker Verification Threshold</p>
                  <p className="text-slate-400 text-[11px]">Reject commands from unrecognized voices</p>
                </div>
                <span className="font-mono text-cyan-400">92% Match</span>
              </div>
            </div>
          </div>
        </div>

        <div>
          <PlaceholderCard
            moduleName="Siri-Style Voice Interface"
            plannedPhase="Phase 3"
            description="A floating, draggable translucent voice orb with real-time waveform visualization, edge-computed speech-to-text (Whisper), and neural text-to-speech."
            capabilities={[
              'Offline Whisper STT without cloud leakage',
              'OpenVoice / Piper low-latency TTS synthesizer',
              'Speaker acoustic fingerprint verification',
              'Non-intrusive floating overlay mode',
            ]}
          />
        </div>
      </div>
    </div>
  );
};
