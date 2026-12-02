import React from 'react';
import { AppRegistry, LogBox } from 'react-native';
import { registerRootComponent } from 'expo';
import App from './App';
import { StartupErrorBoundary } from './src/components/StartupErrorBoundary';

// Keep non-fatal network warnings from triggering intrusive overlays in release/dev
if (typeof LogBox?.ignoreLogs === 'function') {
  LogBox.ignoreLogs(['Setting a timer']);
}

// Install global JS crash & unhandled promise rejection safety net before rendering
const g = globalThis as any;
if (!g.__hevikaErrorHandlersInstalled) {
  g.__hevikaErrorHandlersInstalled = true;

  const errorUtils = g.ErrorUtils;
  if (errorUtils && typeof errorUtils.getGlobalHandler === 'function' && typeof errorUtils.setGlobalHandler === 'function') {
    const previousHandler = errorUtils.getGlobalHandler();
    errorUtils.setGlobalHandler((error: unknown, isFatal?: boolean) => {
      try {
        console.warn('[HEVIKA GlobalErrorHandler]', isFatal ? 'FATAL' : 'NON_FATAL', 'Unhandled runtime exception captured safely.');
      } catch {
        // Ignore logging failure
      }
      if (typeof previousHandler === 'function' && isFatal) {
        previousHandler(error, isFatal);
      }
    });
  }

  if (typeof g.addEventListener === 'function') {
    g.addEventListener('unhandledrejection', (event: any) => {
      try {
        console.warn('[HEVIKA UnhandledRejection]', 'Unhandled async rejection suppressed safely.');
        if (typeof event?.preventDefault === 'function') {
          event.preventDefault();
        }
      } catch {
        // Ignore handler error
      }
    });
  }
}

function RootApplication() {
  return React.createElement(StartupErrorBoundary, null, React.createElement(App));
}

// Explicitly register 'main' so MainActivity.getMainComponentName() ("main") always resolves cleanly
registerRootComponent(RootApplication);
if (typeof AppRegistry?.registerComponent === 'function') {
  try {
    const keys = typeof AppRegistry.getAppKeys === 'function' ? AppRegistry.getAppKeys() : [];
    if (!keys.includes('main')) {
      AppRegistry.registerComponent('main', () => RootApplication);
    }
  } catch {
    // registerRootComponent already handled registration
  }
}
