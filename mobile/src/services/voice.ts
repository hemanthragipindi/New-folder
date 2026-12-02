/**
 * Mobile Voice Assistant Controller.
 * Provides voice interaction lifecycle management and speech state dispatch.
 */

import type { AIOrbState } from '../types/index.ts';

type StateListener = (state: AIOrbState) => void;

class VoiceService {
  private currentState: AIOrbState = 'idle';
  private listeners: StateListener[] = [];
  private speakTimer: ReturnType<typeof setTimeout> | null = null;

  subscribe(listener: StateListener): () => void {
    this.listeners.push(listener);
    listener(this.currentState);
    return () => {
      this.listeners = this.listeners.filter((l) => l !== listener);
    };
  }

  private setState(state: AIOrbState) {
    this.currentState = state;
    for (const listener of this.listeners) {
      listener(state);
    }
  }

  getState(): AIOrbState {
    return this.currentState;
  }

  /**
   * Start listening for mobile voice prompt.
   */
  startListening(): void {
    this.setState('listening');
  }

  /**
   * Stop listening and transition to thinking.
   */
  processPrompt(): void {
    this.setState('thinking');
  }

  /**
   * Play assistant response audio.
   */
  speakResponse(): void {
    if (this.speakTimer) {
      clearTimeout(this.speakTimer);
      this.speakTimer = null;
    }
    this.setState('speaking');
    this.speakTimer = setTimeout(() => {
      this.speakTimer = null;
      this.setState('idle');
    }, 3000);
  }

  /**
   * Cancel or interrupt voice playback.
   */
  cancel(): void {
    if (this.speakTimer) {
      clearTimeout(this.speakTimer);
      this.speakTimer = null;
    }
    this.setState('idle');
  }
}

export const voiceService = new VoiceService();
