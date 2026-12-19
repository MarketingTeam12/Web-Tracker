import { useEffect, useState } from 'react';
import { ArrowLeft, MessageSquare, Send, X } from 'lucide-react';
import { apiClient } from '../api/client';
import { buildWsUrl } from '../api/wsUrl';
import { useRealtime } from '../context/RealtimeContext';

interface ConversationSummary {
  conversation_id: string;
  website_name: string;
  domain: string;
  visitor_name: string;
  status: 'New' | 'Open' | 'Closed';
  last_message: string;
  updated_at: string;
}

interface ChatMsg {
  id: number;
  sender_type: 'visitor' | 'agent';
  sender_name: string;
  message: string;
  created_at: string;
}

export function LiveChatWidget() {
  const { notifications } = useRealtime();
  const [open, setOpen] = useState(false);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeId, setActiveId] = useState<string>('');
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [replyText, setReplyText] = useState('');

  const loadConversations = async () => {
    try {
      const res = await apiClient.get<ConversationSummary[]>('/chat/conversations/');
      if (Array.isArray(res.data)) {
        setConversations(res.data);
        if (!activeId && res.data.length > 0) {
          setActiveId(res.data[0].conversation_id);
        }
      }
    } catch {
      // ignore if backend offline
    }
  };

  useEffect(() => {
    loadConversations();
  }, [open, notifications.length]);

  useEffect(() => {
    if (!open || !activeId) return;
    let ws: WebSocket | null = null;

    apiClient
      .get(`/chat/conversations/${activeId}/`)
      .then((res) => {
        setMessages(res.data.messages || []);
        if (res.data.status === 'New') {
          apiClient.patch(`/chat/conversations/${activeId}/`, { status: 'Open' }).then(() => {
            setConversations((prev) =>
              prev.map((c) => (c.conversation_id === activeId ? { ...c, status: 'Open' } : c))
            );
          }).catch(() => {});
        }
      })
      .catch(() => {});

    ws = new WebSocket(buildWsUrl(`/ws/website-traker/chat/${activeId}/`));
    ws.onmessage = (ev) => {
      try {
        const d = JSON.parse(ev.data);
        if (d.type === 'chat.message') {
          setMessages((prev) =>
            prev.some((m) => m.id === d.id)
              ? prev
              : [
                  ...prev,
                  {
                    id: d.id,
                    sender_type: d.sender_type,
                    sender_name: d.sender_name || d.sender_type,
                    message: d.message,
                    created_at: d.created_at,
                  },
                ]
          );
        }
      } catch {
        // ignore
      }
    };

    return () => {
      if (ws) ws.close();
    };
  }, [open, activeId]);

  const activeConv = conversations.find((c) => c.conversation_id === activeId);
  const openCount = conversations.filter((c) => c.status === 'New').length;

  const sendReply = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeId || !replyText.trim()) return;
    const text = replyText.trim();
    setReplyText('');
    try {
      const res = await apiClient.post<ChatMsg>(`/chat/conversations/${activeId}/reply/`, {
        message: text,
      });
      setMessages((prev) => (prev.some((m) => m.id === res.data.id) ? prev : [...prev, res.data]));
      loadConversations();
    } catch {
      // ignore
    }
  };

  return (
    <div className="fixed bottom-5 right-5 z-50">
      {open && (
        <div className="mb-3 flex h-[460px] w-[350px] max-w-[calc(100vw-2rem)] flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
          {/* Header */}
          <div
            className="flex items-center justify-between px-4 py-3 text-white"
            style={{ background: 'linear-gradient(135deg, #2563eb 0%, #0a1630 100%)' }}
          >
            <div className="flex items-center gap-2">
              {activeId && (
                <button
                  type="button"
                  onClick={() => setActiveId('')}
                  className="rounded-lg p-1 hover:bg-white/15"
                  aria-label="Back to conversations"
                >
                  <ArrowLeft className="h-4 w-4" />
                </button>
              )}
              <div>
                <div className="text-sm font-bold">
                  {activeConv ? `${activeConv.visitor_name} (${activeConv.domain})` : 'Website Tracker Chat'}
                </div>
                <div className="text-[11px] text-white/80">
                  {activeConv ? `Status: ${activeConv.status}` : 'Live customer conversations'}
                </div>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="rounded-lg p-1 hover:bg-white/15"
              aria-label="Close chat"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          {/* Body */}
          {!activeId && conversations.length > 0 ? (
            <div className="flex-1 overflow-y-auto divide-y divide-slate-100">
              {conversations.map((c) => (
                <button
                  key={c.conversation_id}
                  type="button"
                  onClick={() => setActiveId(c.conversation_id)}
                  className="w-full p-3.5 text-left transition hover:bg-blue-50/50"
                >
                  <div className="flex items-center justify-between text-xs font-semibold text-[#212121]">
                    <span>{c.visitor_name} • {c.domain}</span>
                    <span className="rounded-full bg-blue-50 px-2 py-0.5 text-[10px] text-[#2563eb]">
                      {c.status}
                    </span>
                  </div>
                  <p className="mt-1 truncate text-xs text-slate-500">
                    {c.last_message || 'New conversation'}
                  </p>
                </button>
              ))}
            </div>
          ) : (
            <>
              <div className="flex-1 space-y-2.5 overflow-y-auto bg-slate-50 p-3">
                {messages.length === 0 && (
                  <div className="flex h-full flex-col items-center justify-center p-4 text-center text-xs text-slate-400">
                    <MessageSquare className="mb-2 h-7 w-7 text-[#60a5fa]" />
                    <p className="font-medium text-slate-600">
                      {activeConv ? 'No messages in this chat yet' : 'Waiting for visitor chat'}
                    </p>
                    <p className="mt-1">
                      Send a message from the visitor widget on{' '}
                      <code>http://127.0.0.1:8000/test-visitor/</code> to start chatting live.
                    </p>
                  </div>
                )}
                {messages.map((m) => (
                  <div
                    key={m.id}
                    className={`flex flex-col ${m.sender_type === 'agent' ? 'items-end' : 'items-start'}`}
                  >
                    <div
                      className={`max-w-[82%] rounded-2xl px-3 py-2 text-xs ${
                        m.sender_type === 'agent'
                          ? 'bg-[#2563eb] text-white'
                          : 'border border-slate-200 bg-white text-[#212121]'
                      }`}
                    >
                      {m.message}
                    </div>
                    <span className="mt-0.5 text-[10px] text-slate-400">
                      {m.sender_name} • {new Date(m.created_at).toLocaleTimeString()}
                    </span>
                  </div>
                ))}
              </div>
              <form onSubmit={sendReply} className="flex gap-2 border-t border-slate-200 bg-white p-2.5">
                <input
                  disabled={!activeId}
                  value={replyText}
                  onChange={(e) => setReplyText(e.target.value)}
                  placeholder={activeId ? 'Type reply...' : 'Waiting for visitor message...'}
                  className="flex-1 rounded-xl border border-slate-200 px-3 py-1.5 text-xs focus:border-[#2563eb] focus:outline-none disabled:bg-slate-50"
                />
                <button
                  type="submit"
                  disabled={!activeId}
                  className="wt-gradient-btn inline-flex items-center justify-center rounded-xl px-3 py-1.5 text-white disabled:opacity-40"
                  aria-label="Send message"
                >
                  <Send className="h-3.5 w-3.5" />
                </button>
              </form>
            </>
          )}
        </div>
      )}

      {/* Floating Chat Button (hidden when chat is open) */}
      {!open && (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="wt-gradient-btn relative flex h-14 w-14 items-center justify-center rounded-full text-white shadow-xl transition hover:scale-105"
          aria-label="Open Live Chat"
        >
          <MessageSquare className="h-6 w-6" />
          {openCount > 0 && (
            <span className="absolute -right-1 -top-1 flex h-5 min-w-5 items-center justify-center rounded-full bg-red-500 px-1 text-[10px] font-bold text-white">
              {openCount}
            </span>
          )}
        </button>
      )}
    </div>
  );
}
