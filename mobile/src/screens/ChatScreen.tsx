import React, { useState, useEffect, useRef } from 'react';
import {
  View,
  Text,
  StyleSheet,
  TextInput,
  TouchableOpacity,
  FlatList,
  KeyboardAvoidingView,
  Platform,
  ActivityIndicator,
} from 'react-native';
import { Header } from '../components/Header';
import { MobileChatMessage } from '../types';
import { storage } from '../services/storage';
import { mobileApi } from '../services/api_client';
import { colors, radii, typography, spacing } from '../theme/tokens';

interface ChatScreenProps {
  onOpenPairing: () => void;
}

export const ChatScreen: React.FC<ChatScreenProps> = ({ onOpenPairing }) => {
  const [messages, setMessages] = useState<MobileChatMessage[]>([]);
  const [inputText, setInputText] = useState<string>('');
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [isOnline, setIsOnline] = useState<boolean>(true);
  const flatListRef = useRef<FlatList>(null);

  useEffect(() => {
    // Load cached messages
    const cached = storage.getCachedMessages();
    if (cached.length === 0) {
      const welcome: MobileChatMessage = {
        id: 'msg_welcome',
        role: 'assistant',
        content: 'Hello! I am HEVIKA, connected to HEVIKA Cloud AI (https://hevika-ai.onrender.com). How can I assist you today?',
        created_at: new Date().toISOString(),
      };
      setMessages([welcome]);
      storage.setCachedMessages([welcome]);
    } else {
      setMessages(cached);
    }

    mobileApi
      .checkConnection()
      .then(setIsOnline)
      .catch(() => setIsOnline(false));
  }, []);

  const handleSend = async () => {
    const trimmed = inputText.trim();
    if (!trimmed || isLoading) return;

    const userMsg: MobileChatMessage = {
      id: `msg_user_${Date.now()}`,
      role: 'user',
      content: trimmed,
      created_at: new Date().toISOString(),
    };

    const updated = [...messages, userMsg];
    setMessages(updated);
    storage.setCachedMessages(updated);
    setInputText('');
    setIsLoading(true);

    try {
      const assistantMsg = await mobileApi.sendChatMessage(trimmed);
      const withReply = [...updated, assistantMsg];
      setMessages(withReply);
      storage.setCachedMessages(withReply);
    } catch (err) {
      const errorMsg: MobileChatMessage = {
        id: `msg_err_${Date.now()}`,
        role: 'assistant',
        content: `Unable to reach HEVIKA Cloud (${mobileApi.sanitizeErrorMessage(String(err))}). Please verify you are signed in or paired in Settings and have internet access.`,
        created_at: new Date().toISOString(),
      };
      setMessages((prev) => [...prev, errorMsg]);
    } finally {
      setIsLoading(false);
      setTimeout(() => {
        flatListRef.current?.scrollToEnd({ animated: true });
      }, 100);
    }
  };

  const renderMessage = ({ item }: { item: MobileChatMessage }) => {
    const isUser = item.role === 'user';
    return (
      <View
        style={[
          styles.messageRow,
          isUser ? styles.messageRowUser : styles.messageRowAssistant,
        ]}
      >
        <View
          style={[
            styles.bubble,
            isUser ? styles.bubbleUser : styles.bubbleAssistant,
          ]}
        >
          <Text style={[styles.messageText, isUser ? styles.textUser : styles.textAssistant]}>
            {item.content}
          </Text>
          <Text style={styles.timestamp}>
            {new Date(item.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
          </Text>
        </View>
      </View>
    );
  };

  return (
    <KeyboardAvoidingView
      style={styles.container}
      behavior={Platform.OS === 'ios' ? 'padding' : undefined}
    >
      <Header title="AI Chat" isOnline={isOnline} onOpenPairing={onOpenPairing} />

      {!isOnline && (
        <View style={styles.offlineWarning}>
          <Text style={styles.offlineText}>
            Desktop unreachable. Responses require active connection to Windows Ollama.
          </Text>
        </View>
      )}

      <FlatList
        ref={flatListRef}
        data={messages}
        keyExtractor={(item) => item.id}
        renderItem={renderMessage}
        contentContainerStyle={styles.messageList}
        onContentSizeChange={() => flatListRef.current?.scrollToEnd({ animated: false })}
      />

      {isLoading && (
        <View style={styles.loadingRow}>
          <ActivityIndicator size="small" color={colors.cyan} />
          <Text style={styles.loadingText}>HEVIKA is thinking...</Text>
        </View>
      )}

      {/* Input bar */}
      <View style={styles.inputContainer}>
        <TextInput
          style={styles.input}
          placeholder="Type message to HEVIKA..."
          placeholderTextColor={colors.textMuted}
          value={inputText}
          onChangeText={setInputText}
          onSubmitEditing={handleSend}
          returnKeyType="send"
        />
        <TouchableOpacity
          style={[styles.sendButton, !inputText.trim() && styles.sendButtonDisabled]}
          onPress={handleSend}
          disabled={!inputText.trim() || isLoading}
        >
          <Text style={styles.sendButtonText}>Send</Text>
        </TouchableOpacity>
      </View>
    </KeyboardAvoidingView>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: colors.background,
  },
  offlineWarning: {
    backgroundColor: colors.amberMuted,
    paddingVertical: 6,
    paddingHorizontal: spacing.md,
    borderBottomWidth: 1,
    borderBottomColor: colors.amber,
  },
  offlineText: {
    ...typography.caption,
    color: colors.amber,
    textAlign: 'center',
    fontSize: 11,
  },
  messageList: {
    padding: spacing.md,
    gap: spacing.md,
  },
  messageRow: {
    flexDirection: 'row',
  },
  messageRowUser: {
    justifyContent: 'flex-end',
  },
  messageRowAssistant: {
    justifyContent: 'flex-start',
  },
  bubble: {
    maxWidth: '82%',
    paddingHorizontal: 14,
    paddingVertical: 10,
    borderRadius: radii.lg,
  },
  bubbleUser: {
    backgroundColor: colors.cyanMuted,
    borderWidth: 1,
    borderColor: colors.cyanBorder,
    borderBottomRightRadius: radii.xs,
  },
  bubbleAssistant: {
    backgroundColor: colors.backgroundCard,
    borderWidth: 1,
    borderColor: colors.borderSubtle,
    borderBottomLeftRadius: radii.xs,
  },
  messageText: {
    fontSize: 14,
    lineHeight: 20,
  },
  textUser: {
    color: colors.textPrimary,
  },
  textAssistant: {
    color: '#e2e8f0',
  },
  timestamp: {
    ...typography.caption,
    fontSize: 10,
    color: colors.textMuted,
    marginTop: 4,
    alignSelf: 'flex-end',
  },
  loadingRow: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: spacing.md,
    paddingBottom: spacing.sm,
    gap: 8,
  },
  loadingText: {
    ...typography.caption,
    color: colors.cyan,
  },
  inputContainer: {
    flexDirection: 'row',
    padding: spacing.md,
    backgroundColor: colors.backgroundElevated,
    borderTopWidth: 1,
    borderTopColor: colors.borderSubtle,
    gap: spacing.sm,
  },
  input: {
    flex: 1,
    height: 44,
    backgroundColor: colors.backgroundCard,
    borderRadius: radii.md,
    paddingHorizontal: spacing.md,
    color: colors.textPrimary,
    borderWidth: 1,
    borderColor: colors.borderSubtle,
    fontSize: 14,
  },
  sendButton: {
    height: 44,
    paddingHorizontal: 16,
    borderRadius: radii.md,
    backgroundColor: colors.cyan,
    alignItems: 'center',
    justifyContent: 'center',
  },
  sendButtonDisabled: {
    opacity: 0.4,
  },
  sendButtonText: {
    color: '#000000',
    fontWeight: '700',
    fontSize: 13,
  },
});
