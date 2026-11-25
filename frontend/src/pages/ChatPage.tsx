import React, { useState, useEffect, useRef } from 'react';
import {
  MessageSquare,
  Send,
  Plus,
  Trash2,
  Cpu,
  Bot,
  User,
  Square,
  AlertTriangle,
  RefreshCw,
  Copy,
  Check,
  Sparkles,
} from 'lucide-react';
import { SectionHeader } from '../components/SectionHeader';
import { HPLogo } from '../components/HPLogo';
import {
  AIStatusResponse,
  ChatMessage,
  Conversation,
  ModelInfo,
} from '../types';
import { apiService } from '../services/api';

export const ChatPage: React.FC = () => {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [inputText, setInputText] = useState<string>('');
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [selectedModel, setSelectedModel] = useState<string>('llama3.2:latest');
  const [aiStatus, setAiStatus] = useState<AIStatusResponse | null>(null);
  const [isStreaming, setIsStreaming] = useState<boolean>(false);
  const [streamBuffer, setStreamBuffer] = useState<string>('');
  const [copiedCmd, setCopiedCmd] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);

  // Auto-scroll to bottom of conversation
  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, streamBuffer]);

  // Load diagnostics and models on mount
  const refreshAIInfo = async () => {
    try {
      const [statusData, modelsData] = await Promise.all([
        apiService.getAIStatus(selectedModel),
        apiService.getAIModels(),
      ]);
      setAiStatus(statusData);
      setModels(modelsData.models);
      if (modelsData.models.length > 0 && !selectedModel) {
        setSelectedModel(modelsData.models[0].name);
      }
    } catch (err) {
      console.error('Failed to fetch AI diagnostics:', err);
    }
  };

  // Load conversation list
  const loadConversations = async () => {
    try {
      const list = await apiService.listConversations();
      setConversations(list);
      if (list.length > 0 && !activeConvId) {
        setActiveConvId(list[0].id);
      }
    } catch (err) {
      console.error('Failed to load conversations:', err);
    }
  };

  useEffect(() => {
    refreshAIInfo();
    loadConversations();
  }, []);

  // Load active conversation messages
  useEffect(() => {
    if (!activeConvId) {
      setMessages([]);
      return;
    }

    const fetchConv = async () => {
      setErrorMsg(null);
      try {
        const detail = await apiService.getConversation(activeConvId);
        setMessages(detail.messages);
      } catch (err: unknown) {
        setErrorMsg(err instanceof Error ? err.message : 'Failed to load conversation messages.');
      }
    };

    fetchConv();
  }, [activeConvId]);

  // Create a new conversation
  const handleNewConversation = async () => {
    try {
      const newConv = await apiService.createConversation('New Chat', selectedModel);
      setConversations([newConv, ...conversations]);
      setActiveConvId(newConv.id);
      setMessages([]);
      setErrorMsg(null);
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : 'Could not create new conversation.');
    }
  };

  // Delete conversation
  const handleDeleteConversation = async (e: React.MouseEvent, id: string) => {
    e.stopPropagation();
    try {
      await apiService.deleteConversation(id);
      const remaining = conversations.filter((c) => c.id !== id);
      setConversations(remaining);
      if (activeConvId === id) {
        setActiveConvId(remaining.length > 0 ? remaining[0].id : null);
        setMessages([]);
      }
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : 'Could not delete conversation.');
    }
  };

  // Send message and stream response
  const handleSendMessage = async (promptToSend?: string) => {
    const text = promptToSend || inputText;
    if (!text.trim() || isStreaming) return;

    setErrorMsg(null);
    setInputText('');

    // Ensure we have an active conversation
    let targetConvId = activeConvId;
    if (!targetConvId) {
      try {
        const freshConv = await apiService.createConversation(
          text.slice(0, 30),
          selectedModel
        );
        targetConvId = freshConv.id;
        setActiveConvId(freshConv.id);
        setConversations([freshConv, ...conversations]);
      } catch {
        setErrorMsg('Failed to initialize conversation thread.');
        return;
      }
    }

    // Optimistically append user message to UI
    const tempUserMsg: ChatMessage = {
      id: `temp_user_${Date.now()}`,
      conversation_id: targetConvId,
      role: 'user',
      content: text,
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, tempUserMsg]);

    setIsStreaming(true);
    setStreamBuffer('');

    // Prepare abort controller
    if (abortControllerRef.current) abortControllerRef.current.abort();
    const abortCtrl = new AbortController();
    abortControllerRef.current = abortCtrl;

    let accumulatedTokens = '';

    await apiService.streamChatMessage(
      text,
      targetConvId,
      selectedModel,
      // onChunk
      (token: string) => {
        accumulatedTokens += token;
        setStreamBuffer(accumulatedTokens);
      },
      // onDone
      (fullResponse: string, finalConvId: string) => {
        setIsStreaming(false);
        setStreamBuffer('');

        const finalAssistantMsg: ChatMessage = {
          id: `msg_asst_${Date.now()}`,
          conversation_id: finalConvId,
          role: 'assistant',
          content: fullResponse,
          created_at: new Date().toISOString(),
        };
        setMessages((prev) => [...prev, finalAssistantMsg]);

        // Refresh conversation list to get updated title & message count
        loadConversations();
      },
      // onError
      (errText: string) => {
        setIsStreaming(false);
        setStreamBuffer('');
        setErrorMsg(errText);
      },
      abortCtrl.signal
    );
  };

  const handleStopStream = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    setIsStreaming(false);
    if (streamBuffer) {
      const partialMsg: ChatMessage = {
        id: `msg_partial_${Date.now()}`,
        conversation_id: activeConvId || '',
        role: 'assistant',
        content: `${streamBuffer} [Generation stopped]`,
        created_at: new Date().toISOString(),
      };
      setMessages((prev) => [...prev, partialMsg]);
      setStreamBuffer('');
    }
  };

  const copyToClipboard = (cmd: string) => {
    navigator.clipboard.writeText(cmd);
    setCopiedCmd(true);
    setTimeout(() => setCopiedCmd(false), 2000);
  };

  return (
    <div className="space-y-6 animate-fadeIn">
      <SectionHeader
        icon={MessageSquare}
        title="AI Chat & Memory"
        subtitle="Private on-device LLM conversations powered by local Ollama and persistent SQLite context"
        badge="Phase 2 Engine Live"
      />

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6 h-[720px]">
        {/* LEFT COLUMN: Conversation Threads List */}
        <div className="hevika-glass rounded-2xl flex flex-col border-slate-800/80 overflow-hidden">
          <div className="p-3.5 border-b border-slate-800 flex items-center justify-between bg-slate-950/40">
            <span className="text-xs font-mono font-semibold text-slate-300 uppercase tracking-wider">
              Conversations
            </span>
            <button
              onClick={handleNewConversation}
              className="flex items-center gap-1.5 px-3 py-1 rounded-lg bg-cyan-950/80 hover:bg-cyan-900 border border-cyan-700/60 text-cyan-300 text-xs font-medium transition-colors"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>New Chat</span>
            </button>
          </div>

          <div className="flex-1 overflow-y-auto p-2 space-y-1">
            {conversations.length === 0 ? (
              <div className="p-6 text-center text-xs text-slate-500 font-mono">
                No saved conversations yet. Click &quot;New Chat&quot; to begin.
              </div>
            ) : (
              conversations.map((conv) => (
                <div
                  key={conv.id}
                  onClick={() => setActiveConvId(conv.id)}
                  className={`group flex items-center justify-between p-2.5 rounded-xl text-xs cursor-pointer transition-all border ${
                    activeConvId === conv.id
                      ? 'bg-cyan-950/60 text-cyan-200 border-cyan-500/40 shadow-glow-subtle'
                      : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900/60 border-transparent'
                  }`}
                >
                  <div className="flex items-center gap-2 truncate pr-2">
                    <MessageSquare className="w-3.5 h-3.5 flex-shrink-0 text-cyan-400" />
                    <span className="truncate font-medium">{conv.title}</span>
                  </div>
                  <button
                    onClick={(e) => handleDeleteConversation(e, conv.id)}
                    className="opacity-0 group-hover:opacity-100 p-1 text-slate-500 hover:text-rose-400 rounded transition-opacity"
                    title="Delete Conversation"
                  >
                    <Trash2 className="w-3 h-3" />
                  </button>
                </div>
              ))
            )}
          </div>

          {/* SQLite persistence note */}
          <div className="p-3 border-t border-slate-800/80 bg-slate-950/60 text-[10px] font-mono text-slate-500 flex items-center gap-1.5">
            <Sparkles className="w-3 h-3 text-cyan-400 flex-shrink-0" />
            <span className="truncate">Storage: data/hevika.db</span>
          </div>
        </div>

        {/* RIGHT COLUMN: Active Chat Thread View */}
        <div className="lg:col-span-3 hevika-glass rounded-2xl flex flex-col border-slate-800/80 overflow-hidden">
          {/* Thread Header Controls */}
          <div className="p-3.5 border-b border-slate-800/80 flex flex-wrap items-center justify-between gap-3 bg-slate-950/50">
            {/* Model Selector Dropdown */}
            <div className="flex items-center gap-2 text-xs">
              <Cpu className="w-4 h-4 text-cyan-400" />
              <span className="text-slate-400 font-mono text-[11px]">Model:</span>
              <select
                value={selectedModel}
                onChange={(e) => setSelectedModel(e.target.value)}
                className="px-2.5 py-1 rounded-lg bg-slate-900 border border-slate-700 text-xs font-mono text-cyan-300 outline-none focus:border-cyan-500"
              >
                {models.length > 0 ? (
                  models.map((m) => (
                    <option key={m.name} value={m.name}>
                      {m.name} ({m.parameter_size || 'local'})
                    </option>
                  ))
                ) : (
                  <option value="llama3.2:latest">llama3.2:latest (Default)</option>
                )}
              </select>
            </div>

            {/* Ollama Status Badge */}
            <div className="flex items-center gap-2">
              {aiStatus?.is_connected ? (
                <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-950/50 border border-emerald-700/50 text-[11px] font-mono text-emerald-300">
                  <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                  <span>Ollama Online</span>
                  <span className="text-slate-500">v{aiStatus.ollama_version || '0.5'}</span>
                </div>
              ) : (
                <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-amber-950/40 border border-amber-700/50 text-[11px] font-mono text-amber-300">
                  <AlertTriangle className="w-3 h-3 text-amber-400" />
                  <span>Ollama Standby</span>
                </div>
              )}

              <button
                onClick={refreshAIInfo}
                className="p-1.5 rounded-lg text-slate-400 hover:text-cyan-400 hover:bg-slate-900 transition-colors"
                title="Refresh Model & Engine Status"
              >
                <RefreshCw className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>

          {/* Diagnostic Banner if Ollama is not running */}
          {aiStatus && !aiStatus.is_connected && (
            <div className="px-4 py-2.5 bg-amber-950/30 border-b border-amber-800/40 flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="flex items-center gap-2 text-amber-300">
                <AlertTriangle className="w-4 h-4 flex-shrink-0" />
                <span className="text-[11px]">
                  Local AI daemon is not running on <code>http://127.0.0.1:11434</code>.
                </span>
              </div>
              <div className="flex items-center gap-2 font-mono text-[10px]">
                <button
                  onClick={() => copyToClipboard('ollama run llama3.2')}
                  className="flex items-center gap-1 px-2 py-0.5 rounded bg-slate-900 border border-slate-700 text-cyan-300 hover:border-cyan-500"
                >
                  <span>ollama run llama3.2</span>
                  {copiedCmd ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
                </button>
              </div>
            </div>
          )}

          {/* Error Message Alert */}
          {errorMsg && (
            <div className="px-4 py-2 bg-rose-950/40 border-b border-rose-800/50 text-xs text-rose-300 flex items-center justify-between">
              <span>{errorMsg}</span>
              <button
                onClick={() => setErrorMsg(null)}
                className="text-xs font-mono hover:text-white"
              >
                Dismiss
              </button>
            </div>
          )}

          {/* Main Messages Thread */}
          <div className="flex-1 overflow-y-auto p-4 md:p-6 space-y-4">
            {messages.length === 0 && !streamBuffer && (
              <div className="h-full flex flex-col items-center justify-center text-center max-w-md mx-auto space-y-4">
                <HPLogo size="lg" />
                <div>
                  <h3 className="text-base font-semibold text-white">HEVIKA AI Conversation</h3>
                  <p className="text-xs text-slate-400 mt-1">
                    Powered by local on-device Ollama. All messages and context are saved locally in SQLite with zero cloud data transmission.
                  </p>
                </div>

                <div className="space-y-1.5 w-full text-xs font-mono pt-2">
                  <span className="text-[11px] text-slate-500">Sample Prompts:</span>
                  {[
                    'Explain the difference between local and cloud AI',
                    'How does our conversation context stay isolated?',
                    'Give me three Windows productivity tips',
                  ].map((chip, idx) => (
                    <button
                      key={idx}
                      onClick={() => handleSendMessage(chip)}
                      className="w-full p-2 rounded-xl bg-slate-900/60 hover:bg-cyan-950/40 border border-slate-800 hover:border-cyan-700/50 text-slate-300 hover:text-cyan-300 text-left transition-colors"
                    >
                      &quot;{chip}&quot;
                    </button>
                  ))}
                </div>
              </div>
            )}

            {/* Rendered History Messages */}
            {messages.map((msg) => {
              const isUser = msg.role === 'user';
              return (
                <div
                  key={msg.id}
                  className={`flex items-start gap-3 ${isUser ? 'justify-end' : 'justify-start'}`}
                >
                  {!isUser && (
                    <div className="p-2 rounded-xl bg-cyan-950/90 border border-cyan-800/60 text-cyan-400 flex-shrink-0">
                      <Bot className="w-4 h-4" />
                    </div>
                  )}

                  <div
                    className={`p-4 rounded-2xl text-xs leading-relaxed max-w-2xl whitespace-pre-wrap ${
                      isUser
                        ? 'bg-cyan-950/60 border border-cyan-700/60 text-cyan-100'
                        : 'bg-slate-900/90 border border-slate-800 text-slate-200'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-4 mb-1 text-[10px] font-mono">
                      <span className={isUser ? 'text-cyan-300 font-semibold' : 'text-cyan-400 font-semibold'}>
                        {isUser ? 'You' : 'HEVIKA AI'}
                      </span>
                      <span className="text-slate-500">
                        {new Date(msg.created_at).toLocaleTimeString([], {
                          hour: '2-digit',
                          minute: '2-digit',
                        })}
                      </span>
                    </div>
                    {msg.content}
                  </div>

                  {isUser && (
                    <div className="p-2 rounded-xl bg-slate-800 text-slate-300 flex-shrink-0">
                      <User className="w-4 h-4" />
                    </div>
                  )}
                </div>
              );
            })}

            {/* Streaming Message Buffer */}
            {isStreaming && (
              <div className="flex items-start gap-3 justify-start animate-fadeIn">
                <div className="p-2 rounded-xl bg-cyan-950/90 border border-cyan-800/60 text-cyan-400 flex-shrink-0">
                  <Bot className="w-4 h-4" />
                </div>
                <div className="p-4 rounded-2xl bg-slate-900/90 border border-cyan-500/30 text-slate-200 text-xs leading-relaxed max-w-2xl whitespace-pre-wrap shadow-glow-subtle">
                  <div className="flex items-center gap-2 mb-1 text-[10px] font-mono text-cyan-400 font-semibold">
                    <span>HEVIKA AI</span>
                    <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 animate-ping" />
                  </div>
                  {streamBuffer || (
                    <span className="text-slate-500 font-mono">Thinking...</span>
                  )}
                  <span className="inline-block w-1.5 h-3.5 ml-1 bg-cyan-400 animate-pulse align-middle" />
                </div>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          {/* Prompt Input Bar */}
          <div className="p-4 border-t border-slate-800/80 bg-slate-950/40">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleSendMessage();
              }}
              className="flex items-center gap-2"
            >
              <div className="flex-1 flex items-center gap-2 rounded-xl bg-slate-900/90 border border-slate-800 px-4 py-2.5 focus-within:border-cyan-500/50 transition-colors">
                <input
                  type="text"
                  value={inputText}
                  onChange={(e) => setInputText(e.target.value)}
                  disabled={isStreaming}
                  placeholder={
                    isStreaming
                      ? 'HEVIKA is responding...'
                      : 'Ask HEVIKA anything (local Ollama inference)...'
                  }
                  className="bg-transparent flex-1 text-xs text-white placeholder-slate-500 outline-none disabled:opacity-50"
                />
              </div>

              {isStreaming ? (
                <button
                  type="button"
                  onClick={handleStopStream}
                  className="p-3 rounded-xl bg-rose-600 hover:bg-rose-500 text-white font-semibold transition-all shadow-glow-subtle"
                  title="Stop Generating"
                >
                  <Square className="w-4 h-4 fill-current" />
                </button>
              ) : (
                <button
                  type="submit"
                  disabled={!inputText.trim()}
                  className="p-3 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-slate-950 font-semibold transition-all shadow-glow-subtle disabled:opacity-40 disabled:cursor-not-allowed"
                  title="Send Message"
                >
                  <Send className="w-4 h-4" />
                </button>
              )}
            </form>
          </div>
        </div>
      </div>
    </div>
  );
};
