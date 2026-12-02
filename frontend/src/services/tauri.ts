/**
 * Tauri 2 Native Desktop Interop Service.
 * Provides window management, system tray, autostart, and global shortcuts with graceful web fallback.
 */

export interface WindowInfo {
  label: string;
  isTauri: boolean;
}

class TauriService {
  private _isTauri: boolean | null = null;

  public isTauri(): boolean {
    if (this._isTauri !== null) return this._isTauri;
    // Tauri 2 injects __TAURI_INTERNALS__ on window
    this._isTauri = typeof window !== 'undefined' && ('__TAURI_INTERNALS__' in window || '__TAURI__' in window);
    return this._isTauri;
  }

  public getInitialWindowMode(): 'portal' | 'assistant' | 'dashboard' | 'admin' {
    if (typeof window === 'undefined') return 'portal';
    const params = new URLSearchParams(window.location.search);
    const windowParam = params.get('window');
    const path = window.location.pathname.toLowerCase();
    const hash = window.location.hash.toLowerCase();
    if (!this.isTauri() && (path === '/admin' || path.startsWith('/admin/') || hash === '#/admin' || hash.startsWith('#/admin/'))) {
      return 'admin';
    }
    if (
      windowParam === 'dashboard' ||
      hash.startsWith('#/dashboard') ||
      hash.startsWith('#/')
    ) {
      return 'dashboard';
    }
    if (windowParam === 'assistant' || this.isTauri()) {
      return 'assistant';
    }
    return 'portal';
  }

  public async openDashboard(): Promise<void> {
    if (this.isTauri()) {
      try {
        const { invoke } = await import('@tauri-apps/api/core');
        await invoke('open_dashboard_window');
        return;
      } catch (err) {
        console.warn('Tauri open_dashboard_window invoke failed, trying webviewWindow:', err);
        try {
          const { WebviewWindow } = await import('@tauri-apps/api/webviewWindow');
          const dashboard = await WebviewWindow.getByLabel('dashboard');
          if (dashboard) {
            await dashboard.show();
            await dashboard.unminimize();
            await dashboard.setFocus();
            return;
          }
        } catch (e2) {
          console.warn('WebviewWindow fallback failed:', e2);
        }
      }
    }
    // Web fallback handled by React state in caller
  }

  public async toggleAssistant(): Promise<void> {
    if (this.isTauri()) {
      try {
        const { invoke } = await import('@tauri-apps/api/core');
        await invoke('toggle_assistant_window');
        return;
      } catch (err) {
        console.warn('Tauri toggle_assistant_window invoke failed:', err);
      }
    }
  }

  public async showAssistantOrb(): Promise<void> {
    if (this.isTauri()) {
      try {
        const { invoke } = await import('@tauri-apps/api/core');
        await invoke('show_assistant_orb');
      } catch (err) {
        console.warn('Tauri show_assistant_orb invoke failed:', err);
      }
    }
  }

  public async hideAssistantOrb(): Promise<void> {
    if (this.isTauri()) {
      try {
        const { invoke } = await import('@tauri-apps/api/core');
        await invoke('hide_assistant_orb');
      } catch (err) {
        console.warn('Tauri hide_assistant_orb invoke failed:', err);
      }
    }
  }

  public async listenToWakeTriggered(callback: (eventId: number) => void): Promise<() => void> {
    if (this.isTauri()) {
      try {
        const { listen } = await import('@tauri-apps/api/event');
        return await listen<number>('assistant://wake-triggered', (event) =>
          callback(event.payload)
        );
      } catch (err) {
        console.warn('Failed to listen to wake-triggered event:', err);
      }
    }
    return () => {};
  }

  public async minimizeCurrent(): Promise<void> {
    if (this.isTauri()) {
      try {
        const { getCurrentWebviewWindow } = await import('@tauri-apps/api/webviewWindow');
        const win = getCurrentWebviewWindow();
        await win.minimize();
      } catch (err) {
        console.warn('Failed to minimize window:', err);
      }
    }
  }

  public async toggleMaximizeCurrent(): Promise<void> {
    if (this.isTauri()) {
      try {
        const { getCurrentWebviewWindow } = await import('@tauri-apps/api/webviewWindow');
        const win = getCurrentWebviewWindow();
        const isMax = await win.isMaximized();
        if (isMax) {
          await win.unmaximize();
        } else {
          await win.maximize();
        }
      } catch (err) {
        console.warn('Failed to toggle maximize window:', err);
      }
    }
  }

  public async hideCurrent(): Promise<void> {
    if (this.isTauri()) {
      try {
        const { getCurrentWebviewWindow } = await import('@tauri-apps/api/webviewWindow');
        const win = getCurrentWebviewWindow();
        await win.hide();
      } catch (err) {
        console.warn('Failed to hide window:', err);
      }
    }
  }

  public async closeCurrent(): Promise<void> {
    if (this.isTauri()) {
      try {
        const { getCurrentWebviewWindow } = await import('@tauri-apps/api/webviewWindow');
        const win = getCurrentWebviewWindow();
        // If dashboard, hide instead of close to keep HEVIKA assistant running
        if (win.label === 'dashboard') {
          await win.hide();
        } else {
          await win.close();
        }
      } catch (err) {
        console.warn('Failed to close/hide window:', err);
      }
    }
  }

  public async setAlwaysOnTop(alwaysOnTop: boolean): Promise<void> {
    if (this.isTauri()) {
      try {
        const { getCurrentWebviewWindow } = await import('@tauri-apps/api/webviewWindow');
        const win = getCurrentWebviewWindow();
        await win.setAlwaysOnTop(alwaysOnTop);
      } catch (err) {
        console.warn('Failed to set always-on-top:', err);
      }
    }
  }

  public async isAutostartEnabled(): Promise<boolean> {
    if (this.isTauri()) {
      try {
        const { isEnabled } = await import('@tauri-apps/plugin-autostart');
        return await isEnabled();
      } catch (err) {
        console.warn('Autostart check failed:', err);
      }
    }
    return false;
  }

  public async toggleAutostart(enable: boolean): Promise<boolean> {
    if (this.isTauri()) {
      try {
        const { enable: enableAuto, disable: disableAuto } = await import('@tauri-apps/plugin-autostart');
        if (enable) {
          await enableAuto();
        } else {
          await disableAuto();
        }
        return enable;
      } catch (err) {
        console.warn('Autostart toggle failed:', err);
      }
    }
    return false;
  }

  public async getRuntimeStatus(): Promise<import('../types').UnifiedRuntimeStatus | null> {
    if (this.isTauri()) {
      try {
        const { invoke } = await import('@tauri-apps/api/core');
        return await invoke<import('../types').UnifiedRuntimeStatus>('get_runtime_status');
      } catch (err) {
        console.warn('Failed to get runtime status from Tauri:', err);
      }
    }
    return null;
  }

  public async retryRuntimeStartup(): Promise<void> {
    if (this.isTauri()) {
      try {
        const { invoke } = await import('@tauri-apps/api/core');
        await invoke('retry_runtime_startup');
      } catch (err) {
        console.warn('Failed to retry runtime startup:', err);
      }
    }
  }

  public async getRuntimeDiagnostics(): Promise<string> {
    if (this.isTauri()) {
      try {
        const { invoke } = await import('@tauri-apps/api/core');
        return await invoke<string>('get_runtime_diagnostics');
      } catch (err) {
        console.warn('Failed to get runtime diagnostics:', err);
        return `Diagnostic retrieval failed: ${String(err)}`;
      }
    }
    return 'Diagnostics not available in web preview mode.';
  }

  public async setStopOllamaOnExit(stop: boolean): Promise<void> {
    if (this.isTauri()) {
      try {
        const { invoke } = await import('@tauri-apps/api/core');
        await invoke('set_stop_ollama_on_exit', { stop });
      } catch (err) {
        console.warn('Failed to set stop_ollama_on_exit:', err);
      }
    }
  }

  public async listenToRuntimeStatus(
    callback: (status: import('../types').UnifiedRuntimeStatus) => void
  ): Promise<() => void> {
    if (this.isTauri()) {
      try {
        const { listen } = await import('@tauri-apps/api/event');
        const unlisten = await listen<import('../types').UnifiedRuntimeStatus>(
          'runtime://status-updated',
          (event) => callback(event.payload)
        );
        return unlisten;
      } catch (err) {
        console.warn('Failed to listen to runtime status event:', err);
      }
    }
    return () => {};
  }

  public async getAppVersion(): Promise<string> {
    if (this.isTauri()) {
      try {
        const { invoke } = await import('@tauri-apps/api/core');
        return await invoke<string>('get_app_version');
      } catch (err) {
        console.warn('Failed to get app version:', err);
      }
    }
    return '0.4.0';
  }

  public async setMandatoryUpdateLock(locked: boolean): Promise<void> {
    if (this.isTauri()) {
      try {
        const { invoke } = await import('@tauri-apps/api/core');
        await invoke('set_mandatory_update_lock', { locked });
      } catch (err) {
        console.warn('Failed to update mandatory lock:', err);
      }
    }
  }

  public async downloadAndVerifyUpdate(params: {
    downloadUrl: string;
    expectedSha256: string;
    targetVersion: string;
    expectedThumbprint?: string | null;
    requireSignature: boolean;
  }): Promise<{
    installer_path: string;
    sha256: string;
    sha256_verified: boolean;
    signature_status: string;
    signature_verified: boolean;
    signer_thumbprint?: string | null;
  }> {
    if (!this.isTauri()) {
      throw new Error('In-app native installer download is only supported on HEVIKA Desktop.');
    }
    const { invoke } = await import('@tauri-apps/api/core');
    return await invoke('download_and_verify_update', {
      downloadUrl: params.downloadUrl,
      expectedSha256: params.expectedSha256,
      targetVersion: params.targetVersion,
      expectedThumbprint: params.expectedThumbprint ?? null,
      requireSignature: params.requireSignature,
    });
  }

  public async installVerifiedUpdate(
    installerPath: string,
    expectedSha256: string,
    requireSignature: boolean
  ): Promise<void> {
    if (!this.isTauri()) {
      throw new Error('Native installation requires HEVIKA Desktop.');
    }
    const { invoke } = await import('@tauri-apps/api/core');
    await invoke('install_verified_update', {
      installerPath,
      expectedSha256,
      requireSignature,
    });
  }

  public async listenToUpdateProgress(
    callback: (ev: {
      stage: string;
      downloaded_bytes: number;
      total_bytes?: number | null;
      percent: number;
      message: string;
    }) => void
  ): Promise<() => void> {
    if (this.isTauri()) {
      try {
        const { listen } = await import('@tauri-apps/api/event');
        return await listen('update://progress', (event) => callback(event.payload as any));
      } catch (err) {
        console.warn('Failed to listen to update progress:', err);
      }
    }
    return () => {};
  }

  public async quitApplication(): Promise<void> {
    if (this.isTauri()) {
      try {
        const { invoke } = await import('@tauri-apps/api/core');
        await invoke('quit_application');
      } catch (err) {
        console.warn('Failed to quit app:', err);
      }
    }
  }
}

export const tauriService = new TauriService();
