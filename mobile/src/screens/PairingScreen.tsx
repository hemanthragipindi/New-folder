import React from 'react';
import { LinkDesktopScreen } from './LinkDesktopScreen';

interface PairingScreenProps {
  onClose: () => void;
  initialDeepLink?: string | null;
}

/**
 * Modal wrapper for linking or switching the HEVIKA Desktop companion link.
 */
export const PairingScreen: React.FC<PairingScreenProps> = ({ onClose, initialDeepLink }) => {
  return (
    <LinkDesktopScreen
      isModal={true}
      initialDeepLink={initialDeepLink}
      onLinkedSuccess={onClose}
      onCancelModal={onClose}
    />
  );
};
