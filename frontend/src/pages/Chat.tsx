import { useCallback, useEffect, useRef, useState } from 'react'
import ReactMarkdown, { type Components } from 'react-markdown'
import remarkBreaks from 'remark-breaks'
import remarkGfm from 'remark-gfm'
import { useAuth } from '../context/AuthContext'
import { Link } from 'react-router-dom'
import {
  createConversation,
  deleteConversation,
  getCart,
  getApiErrorMessage,
  getConversation,
  getConversations,
  sendAgentMessage,
} from '../services/api'
import type { CartResponse, ConversationMessage, ConversationSummary } from '../services/api'

const SUGGESTIONS = [
  'Find vegetarian restaurants near me',
  'Help me choose a dinner under ₹500',
  'Show me something Jain-friendly and mild',
]

function conversationLabel(conversation: ConversationSummary): string {
  return conversation.message_count > 0
    ? `Conversation · ${new Date(conversation.updated_at).toLocaleDateString()}`
    : `New chat · ${new Date(conversation.created_at).toLocaleDateString()}`
}

function formatTime(value: string): string {
  return new Date(value).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })
}

const markdownComponents: Components = {
  a: ({ href, children }) => (
    <a href={href} target="_blank" rel="noopener noreferrer" className="text-[#B9E769] underline decoration-[#B9E769]/40 underline-offset-2 hover:decoration-[#B9E769]">
      {children}
    </a>
  ),
  blockquote: ({ children }) => (
    <blockquote className="my-4 border-l-2 border-[#B9E769]/50 pl-4 text-[#A6B0A5]">{children}</blockquote>
  ),
  code: ({ children, className }) => (
    <code className={`rounded bg-[#111713] px-1.5 py-0.5 font-mono text-[0.9em] text-[#D7E8B0] ${className ?? ''}`}>
      {children}
    </code>
  ),
  pre: ({ children }) => (
    <pre className="my-4 max-w-full overflow-x-auto rounded-xl border border-white/10 bg-[#111713] p-4 text-xs leading-6 text-[#D7E8B0]">
      {children}
    </pre>
  ),
  table: ({ children }) => (
    <div className="my-4 max-w-full overflow-x-auto rounded-xl border border-white/10">
      <table className="w-full min-w-max border-collapse text-left text-xs">{children}</table>
    </div>
  ),
  th: ({ children }) => <th className="border-b border-white/10 bg-[#111713]/70 px-3 py-2.5 font-bold text-[#B9E769]">{children}</th>,
  td: ({ children }) => <td className="border-b border-white/5 px-3 py-2.5 align-top text-[#F5F3E9] last:border-0">{children}</td>,
}

function safeMarkdownUrl(url: string): string {
  return /^(https?:|mailto:|\/|#)/i.test(url) ? url : ''
}

const TOOL_ACTIVITY: Record<string, { label: string; icon: string }> = {
  search_restaurants: { label: 'Searching restaurants', icon: '⌕' },
  get_menu: { label: 'Fetching restaurant menu', icon: '▤' },
  add_to_cart: { label: 'Adding item to cart', icon: '+' },
  update_cart_item: { label: 'Updating cart quantity', icon: '↻' },
  remove_from_cart: { label: 'Removing item from cart', icon: '−' },
  view_cart: { label: 'Viewing cart', icon: '▣' },
  preview_order: { label: 'Previewing order', icon: '◷' },
  place_order: { label: 'Placing order', icon: '✓' },
  track_order: { label: 'Tracking order', icon: '⌖' },
  cancel_order: { label: 'Cancelling order', icon: '×' },
}

function parseToolResult(content: string): unknown {
  try {
    return JSON.parse(content)
  } catch {
    return null
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function toolResultSummary(value: unknown): string {
  if (!isRecord(value)) return 'Activity details are available below.'
  if (value.success === false) {
    return typeof value.error === 'string' ? value.error : 'The tool reported that it could not complete this action.'
  }

  if (Array.isArray(value.restaurants)) {
    const restaurants = value.restaurants.filter(isRecord).map((item) => item.name).filter((name): name is string => typeof name === 'string')
    if (restaurants.length === 0) return 'No restaurants were returned.'
    const shown = restaurants.slice(0, 3).join(', ')
    return restaurants.length > 3 ? `${shown} and ${restaurants.length - 3} more` : shown
  }

  const restaurant = isRecord(value.restaurant) && typeof value.restaurant.name === 'string' ? value.restaurant.name : null
  if (Array.isArray(value.dishes)) {
    const dishes = value.dishes.filter(isRecord).map((item) => item.name).filter((name): name is string => typeof name === 'string')
    if (restaurant && dishes.length === 0) return `Menu for ${restaurant}; no dishes were returned.`
    if (dishes.length > 0) return `${restaurant ? `${restaurant}: ` : ''}${dishes.slice(0, 3).join(', ')}${dishes.length > 3 ? ` and ${dishes.length - 3} more` : ''}`
  }

  if (Array.isArray(value.items)) {
    const items = value.items.filter(isRecord).map((item) => {
      const name = typeof item.name === 'string' ? item.name : typeof item.dish_name === 'string' ? item.dish_name : null
      return name ? `${typeof item.quantity === 'number' ? `${item.quantity} × ` : ''}${name}` : null
    }).filter((item): item is string => item !== null)
    const total = typeof value.total === 'number' ? value.total : typeof value.total_amount === 'number' ? value.total_amount : null
    const preview = items.length ? items.slice(0, 3).join(', ') + (items.length > 3 ? ` and ${items.length - 3} more` : '') : null
    const amount = total !== null ? `Total ₹${total.toFixed(2)}` : null
    if (preview || amount) return [preview, amount].filter(Boolean).join(' · ')
  }

  if (typeof value.status === 'string') return `Order status: ${value.status}`
  if (typeof value.total === 'number') return `Total ₹${value.total.toFixed(2)}`
  return 'Activity details are available below.'
}

function ToolActivity({ message }: { message: ConversationMessage }) {
  const tool = message.tool_name ? TOOL_ACTIVITY[message.tool_name] : undefined
  const result = parseToolResult(message.content)
  const failed = message.tool_result_metadata?.is_error === true || (isRecord(result) && result.success === false)
  const label = tool?.label ?? 'Tool activity'
  const completed = message.tool_result_metadata?.is_error === false || (isRecord(result) && result.success === true)
  const status = failed ? 'Failed' : completed ? 'Completed' : 'Recorded'
  return (
    <details className="mx-auto max-w-2xl rounded-xl border border-white/10 bg-[#202A22]/70 px-3 py-2.5 text-xs">
      <summary className="flex cursor-pointer list-none items-center gap-2.5">
        <span aria-hidden="true" className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-[#B9E769]/10 text-sm font-bold text-[#B9E769]">{tool?.icon ?? '⋯'}</span>
        <span className="min-w-0 flex-1">
          <span className="block truncate font-semibold text-[#F5F3E9]">{label}</span>
          <span className="mt-0.5 block truncate text-[11px] text-[#89958A]">{toolResultSummary(result)}</span>
        </span>
        <span className={`shrink-0 text-[10px] font-semibold ${failed ? 'text-[#F2A65A]' : 'text-[#89958A]'}`}>{status}</span>
        <span aria-hidden="true" className="text-[#89958A]">⌄</span>
      </summary>
      <pre className="mt-2 max-h-56 overflow-auto whitespace-pre-wrap break-words rounded-lg border border-white/5 bg-[#111713] p-2.5 font-mono text-[10px] leading-4 text-[#A6B0A5]">{message.content || 'No tool result content was recorded.'}</pre>
    </details>
  )
}

export default function Chat() {
  const { token, user } = useAuth()
  const [conversations, setConversations] = useState<ConversationSummary[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [messages, setMessages] = useState<ConversationMessage[]>([])
  const [cart, setCart] = useState<CartResponse | null>(null)
  const [cartLoading, setCartLoading] = useState(true)
  const [cartError, setCartError] = useState('')
  const [draft, setDraft] = useState('')
  const [listLoading, setListLoading] = useState(true)
  const [conversationLoading, setConversationLoading] = useState(false)
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')
  const [listError, setListError] = useState('')
  const bottomRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)

  const refreshCart = useCallback(async () => {
    if (!token) {
      setCartError('Your session has expired. Please sign in again.')
      setCartLoading(false)
      return
    }
    setCartLoading(true)
    setCartError('')
    try {
      setCart(await getCart(token))
    } catch (loadError) {
      setCartError(getApiErrorMessage(loadError))
    } finally {
      setCartLoading(false)
    }
  }, [token])

  const loadConversations = useCallback(async () => {
    if (!token) return
    setListLoading(true)
    setListError('')
    try {
      const result = await getConversations(token)
      setConversations(result.items)
    } catch (loadError) {
      setListError(getApiErrorMessage(loadError))
    } finally {
      setListLoading(false)
    }
  }, [token])

  useEffect(() => { void loadConversations() }, [loadConversations])
  useEffect(() => { void refreshCart() }, [refreshCart])
  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }) }, [messages, sending])

  async function openConversation(id: string) {
    if (!token || sending) return
    setSelectedId(id)
    setConversationLoading(true)
    setError('')
    try {
      const conversation = await getConversation(token, id)
      setMessages(conversation.messages)
      setConversations((current) => current.map((item) => item.id === id ? conversation : item))
    } catch (loadError) {
      setError(getApiErrorMessage(loadError))
      setMessages([])
    } finally {
      setConversationLoading(false)
    }
  }

  function startNewChat() {
    if (sending) return
    setSelectedId(null)
    setMessages([])
    setError('')
    setDraft('')
    inputRef.current?.focus()
  }

  async function removeConversation(event: React.MouseEvent, conversation: ConversationSummary) {
    event.stopPropagation()
    if (!token || sending) return
    if (!window.confirm('Delete this conversation and its saved messages? This cannot be undone.')) return
    setError('')
    try {
      await deleteConversation(token, conversation.id)
      setConversations((current) => current.filter((item) => item.id !== conversation.id))
      if (selectedId === conversation.id) {
        setSelectedId(null)
        setMessages([])
      }
    } catch (deleteError) {
      setError(getApiErrorMessage(deleteError))
    }
  }

  async function handleSend(event?: React.FormEvent, suggestedText?: string) {
    event?.preventDefault()
    const message = (suggestedText ?? draft).trim()
    if (!token || !message || sending || message.length > 4000) return
    setSending(true)
    setError('')
    setDraft('')
    setMessages((current) => [...current, {
      id: `pending-${Date.now()}`, sequence: current.length + 1, role: 'user', content: message,
      created_at: new Date().toISOString(),
    }])
    try {
      let conversationId = selectedId
      if (!conversationId) {
        const created = await createConversation(token)
        conversationId = created.id
        setSelectedId(created.id)
        setConversations((current) => [created, ...current])
      }
      const result = await sendAgentMessage(token, { message, conversation_id: conversationId })
      await refreshCart()
      setMessages((current) => [...current, {
        id: `reply-${Date.now()}`, sequence: current.length + 1, role: 'assistant', content: result.reply,
        created_at: new Date().toISOString(),
      }])
      try {
        const loaded = await getConversation(token, conversationId)
        setMessages(loaded.messages)
        setConversations((current) => [loaded, ...current.filter((item) => item.id !== loaded.id)])
      } catch (refreshError) {
        setError(`Genie replied, but the saved conversation could not be refreshed: ${getApiErrorMessage(refreshError)}`)
      }
    } catch (sendError) {
      setError(getApiErrorMessage(sendError))
    } finally {
      setSending(false)
      void loadConversations()
    }
  }

  function handleKeyDown(event: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      void handleSend()
    }
  }

  const hasVisibleMessages = messages.some((message) => message.role === 'user' || message.role === 'assistant' || message.role === 'tool')

  return (
    <section className="mx-auto grid min-h-[calc(100dvh-130px)] max-w-7xl overflow-hidden rounded-3xl border border-white/10 bg-[#19221B] shadow-2xl xl:grid-cols-[220px_minmax(0,1fr)]">
      <aside className="border-b border-white/10 bg-[#151D17] p-4 sm:p-5 xl:border-b-0 xl:border-r">
        <div>
          <p className="text-[10px] font-bold tracking-[0.2em] text-[#89958A]">YOUR GENIE</p><h1 className="mt-1 font-heading text-xl font-extrabold">Conversations</h1>
          <button type="button" onClick={startNewChat} disabled={sending} className="mt-4 flex w-full items-center justify-center gap-2 rounded-xl bg-[#B9E769] px-4 py-3 text-sm font-bold text-[#111713] transition hover:bg-[#C9F486] disabled:opacity-50">＋ New chat</button>
        </div>
        <div className="mt-5 max-h-48 space-y-2 overflow-y-auto xl:max-h-[calc(100dvh-310px)]">
          {listLoading ? <p role="status" className="px-3 py-4 text-xs text-[#89958A]">Loading conversations…</p> : null}
          {!listLoading && conversations.length === 0 && !listError ? <p className="px-3 py-4 text-xs leading-5 text-[#89958A]">Your saved chats will appear here.</p> : null}
          {conversations.map((conversation) => (
            <div key={conversation.id} className={`group flex items-center gap-1 rounded-xl border ${selectedId === conversation.id ? 'border-[#B9E769]/20 bg-[#B9E769]/10' : 'border-transparent hover:bg-white/5'}`}>
              <button type="button" onClick={() => void openConversation(conversation.id)} disabled={sending} className={`min-w-0 flex-1 px-3 py-3.5 text-left text-xs font-semibold disabled:opacity-50 ${selectedId === conversation.id ? 'text-[#B9E769]' : 'text-[#A6B0A5]'}`}>
                <span className="block truncate">{conversationLabel(conversation)}</span>
                <span className="mt-1 block text-[10px] font-normal text-[#667267]">{conversation.message_count} messages</span>
              </button>
              <button type="button" aria-label={`Delete ${conversationLabel(conversation)}`} title="Delete conversation" disabled={sending} onClick={(event) => void removeConversation(event, conversation)} className="mr-1 rounded-lg px-2 py-2 text-sm text-[#89958A] opacity-70 transition hover:bg-[#F2A65A]/10 hover:text-[#F2A65A] disabled:opacity-30 sm:opacity-0 sm:group-hover:opacity-100">×</button>
            </div>
          ))}
        </div>
        {listError && <div role="alert" className="mt-3 rounded-xl border border-[#F2A65A]/20 bg-[#F2A65A]/5 p-3 text-xs leading-5 text-[#F2A65A]">Couldn’t load saved chats. {listError}<button type="button" onClick={() => void loadConversations()} className="ml-2 font-bold underline">Retry</button></div>}
        <div className="mt-4 hidden rounded-2xl border border-white/10 bg-[#111713]/60 p-3 xl:block"><p className="text-[10px] font-bold uppercase tracking-wider text-[#89958A]">Your preferences</p><p className="mt-2 text-xs text-[#A6B0A5]">{user?.city} · {user?.diet}</p><p className="mt-1 truncate text-[11px] text-[#667267]">{user?.allergens.length ? `Avoiding ${user.allergens.join(', ')}` : 'No allergens listed'}</p></div>
      </aside>

      <div className="grid min-w-0 bg-[#111713]/60 xl:grid-cols-[minmax(0,1fr)_250px]">
      <div className="flex min-h-[70dvh] min-w-0 flex-col xl:min-h-0">
        <header className="flex items-center justify-between gap-3 border-b border-white/10 px-4 py-4 sm:px-6">
          <div className="min-w-0"><p className="text-xs font-bold tracking-[0.16em] text-[#B9E769]">YOUR FOOD COMPANION</p><p className="mt-1 truncate font-heading text-lg font-bold">{selectedId ? conversations.find((item) => item.id === selectedId) ? conversationLabel(conversations.find((item) => item.id === selectedId)!) : 'Your conversation' : 'A little help choosing?'}</p></div>
          <span className="shrink-0 rounded-full border border-[#B9E769]/20 bg-[#B9E769]/5 px-3 py-1.5 text-[10px] font-semibold text-[#B9E769]">● Genie online</span>
        </header>

        <div className="min-h-0 flex-1 overflow-y-auto px-4 py-6 sm:px-6 sm:py-8">
          <details className="mb-4 rounded-2xl border border-white/10 bg-[#19221B] xl:hidden">
            <summary className="flex cursor-pointer list-none items-center justify-between gap-3 px-4 py-3 text-sm font-semibold">
              <span>Live cart <span className="ml-1 text-xs font-normal text-[#89958A]">{cart ? `· ${cart.items.length} items` : ''}</span></span>
              <span className="text-[#B9E769]">{cart ? `₹${cart.total.toFixed(2)}` : 'View'}</span>
            </summary>
            <div className="border-t border-white/10 p-3"><CartPanel cart={cart} loading={cartLoading} error={cartError} onRefresh={() => void refreshCart()} /></div>
          </details>
          {conversationLoading ? <div role="status" className="py-12 text-center text-sm text-[#89958A]">Opening your conversation…</div> : null}
          {!conversationLoading && !hasVisibleMessages ? (
            <div className="mx-auto flex min-h-[42vh] max-w-xl flex-col items-center justify-center text-center">
              <div aria-hidden="true" className="flex h-16 w-16 items-center justify-center rounded-3xl border border-[#B9E769]/20 bg-[#B9E769]/10 text-3xl text-[#B9E769]">✦</div>
              <p className="mt-5 text-xs font-bold tracking-[0.2em] text-[#B9E769]">HELLO{user?.name ? `, ${user.name.split(' ')[0].toUpperCase()}` : ''}</p>
              <h2 className="mt-2 font-heading text-2xl font-extrabold sm:text-3xl">What sounds good today?</h2>
              <p className="mt-3 max-w-md text-sm leading-6 text-[#89958A]">Tell me what you’re craving, and I’ll help you explore options that fit your preferences.</p>
              <div className="mt-6 grid w-full gap-2 sm:grid-cols-3">{SUGGESTIONS.map((suggestion) => <button key={suggestion} type="button" onClick={() => void handleSend(undefined, suggestion)} disabled={sending || conversationLoading} className="rounded-2xl border border-white/10 bg-[#202A22] px-4 py-3 text-left text-xs leading-5 text-[#A6B0A5] transition hover:border-[#B9E769]/30 hover:text-[#F5F3E9] disabled:opacity-50">{suggestion}<span className="ml-2 text-[#B9E769]">↗</span></button>)}</div>
            </div>
          ) : null}
          {!conversationLoading && hasVisibleMessages ? <div className="mx-auto max-w-3xl space-y-7">
            {messages.map((message) => {
              if (message.role === 'tool') return <ToolActivity key={message.id} message={message} />
              if (message.role !== 'user' && message.role !== 'assistant') return null
              const isUser = message.role === 'user'
              return <div key={message.id} className={`flex items-end gap-2.5 ${isUser ? 'justify-end' : 'justify-start'}`}>
                {!isUser && <span aria-hidden="true" className="mb-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-[#B9E769]/10 text-sm text-[#B9E769]">✦</span>}
                <article className={`max-w-[88%] rounded-2xl px-5 py-4 sm:max-w-[78%] ${isUser ? 'rounded-br-md bg-[#B9E769] text-[#111713]' : 'rounded-bl-md border border-white/10 bg-[#202A22] text-[#F5F3E9]'}`}>
                  <p className={`mb-1 text-[10px] font-bold uppercase tracking-wider ${isUser ? 'text-[#111713]/60' : 'text-[#B9E769]'}`}>{isUser ? 'You' : 'Genie'}</p>
                  {isUser ? (
                    <p className="whitespace-pre-wrap break-words text-sm leading-7">{message.content}</p>
                  ) : (
                    <div className="break-words text-sm leading-7 [&_h1]:mb-3 [&_h1]:mt-5 [&_h1]:font-heading [&_h1]:text-xl [&_h1]:font-bold [&_h2]:mb-2 [&_h2]:mt-5 [&_h2]:font-heading [&_h2]:text-lg [&_h2]:font-bold [&_h3]:mb-2 [&_h3]:mt-4 [&_h3]:font-heading [&_h3]:text-base [&_h3]:font-bold [&_li]:my-1 [&_ol]:my-3 [&_ol]:list-decimal [&_ol]:space-y-1 [&_ol]:pl-6 [&_p]:my-3 [&_p:first-child]:mt-0 [&_p:last-child]:mb-0 [&_strong]:font-bold [&_strong]:text-[#F5F3E9] [&_ul]:my-3 [&_ul]:list-disc [&_ul]:space-y-1 [&_ul]:pl-6">
                      <ReactMarkdown remarkPlugins={[remarkGfm, remarkBreaks]} components={markdownComponents} urlTransform={safeMarkdownUrl}>
                        {message.content}
                      </ReactMarkdown>
                    </div>
                  )}
                  <p className={`mt-2 text-right text-[10px] ${isUser ? 'text-[#111713]/50' : 'text-[#89958A]'}`}>{formatTime(message.created_at)}</p>
                </article>
              </div>
            })}
            {sending && <div role="status" className="flex items-center gap-3 text-xs text-[#89958A]"><span className="flex h-8 w-8 items-center justify-center rounded-xl bg-[#B9E769]/10 text-[#B9E769]">✦</span><span className="animate-pulse">Genie is thinking…</span></div>}
            <div ref={bottomRef} />
          </div> : null}
        </div>

        <div className="border-t border-white/10 bg-[#151D17]/80 px-3 py-4 sm:px-6 sm:py-5">
          {error && <div role="alert" className="mx-auto mb-3 flex max-w-3xl flex-wrap items-center justify-between gap-2 rounded-xl border border-[#F2A65A]/20 bg-[#F2A65A]/5 px-3 py-2.5 text-xs text-[#F2A65A]"><span>{error}</span><button type="button" onClick={() => setError('')} className="font-bold text-[#F5F3E9]">Dismiss</button></div>}
          <form onSubmit={(event) => void handleSend(event)} className="mx-auto max-w-3xl">
            <div className="flex items-end gap-2 rounded-2xl border border-white/10 bg-[#202A22] p-2 focus-within:border-[#B9E769]/40">
              <textarea ref={inputRef} value={draft} onChange={(event) => setDraft(event.target.value)} onKeyDown={handleKeyDown} disabled={sending || conversationLoading} maxLength={4000} rows={1} placeholder="Tell Genie what you’re in the mood for…" aria-label="Message Genie" className="max-h-36 min-h-11 flex-1 resize-y bg-transparent px-2 py-3 text-sm leading-5 text-[#F5F3E9] outline-none placeholder:text-[#667267] disabled:opacity-50" />
              <button type="submit" disabled={sending || conversationLoading || !draft.trim()} aria-label="Send message" className="flex h-11 shrink-0 items-center gap-2 rounded-xl bg-[#B9E769] px-4 text-sm font-bold text-[#111713] transition hover:bg-[#C9F486] disabled:cursor-not-allowed disabled:opacity-40"><span className="hidden sm:inline">Send</span><span aria-hidden="true">↑</span></button>
            </div>
            <p className="mt-2 px-1 text-center text-[10px] leading-4 text-[#667267]">Genie will show you the cart preview and wait for your confirmation before placing an order. Enter to send · Shift + Enter for a new line</p>
          </form>
        </div>
      </div>
      <aside className="hidden border-l border-white/10 bg-[#151D17] p-5 xl:block">
        <CartPanel cart={cart} loading={cartLoading} error={cartError} onRefresh={() => void refreshCart()} />
      </aside>
      </div>
    </section>
  )
}

function CartPanel({ cart, loading, error, onRefresh }: {
  cart: CartResponse | null
  loading: boolean
  error: string
  onRefresh: () => void
}) {
  return (
    <section aria-label="Live cart" className="rounded-2xl border border-white/10 bg-[#202A22] p-5">
      <div className="flex items-center justify-between gap-2">
        <div><p className="text-[10px] font-bold tracking-[0.18em] text-[#B9E769]">LIVE CART</p><h2 className="mt-1 font-heading text-base font-bold">Your picks</h2></div>
        <button type="button" onClick={onRefresh} disabled={loading} aria-label="Refresh cart" title="Refresh cart" className="rounded-lg border border-white/10 px-2.5 py-2 text-xs font-semibold text-[#B9E769] transition hover:bg-white/5 disabled:cursor-wait disabled:opacity-50">{loading ? '…' : '↻'}</button>
      </div>

      {loading && !cart ? <p role="status" className="py-7 text-center text-xs text-[#89958A]">Loading your cart…</p> : null}
      {error ? <div role="alert" className="mt-4 rounded-xl border border-[#F2A65A]/20 bg-[#F2A65A]/5 p-3 text-xs leading-5 text-[#F2A65A]"><p>Cart couldn’t be loaded. {error}</p><button type="button" onClick={onRefresh} disabled={loading} className="mt-2 font-bold underline disabled:opacity-50">Try again</button></div> : null}
      {!loading && !error && cart && cart.items.length === 0 ? <p className="py-7 text-center text-xs leading-5 text-[#89958A]">Your cart is empty. Ask Genie to help you find something.</p> : null}
      {cart && cart.items.length > 0 ? <>
        <ul className="mt-5 max-h-72 space-y-4 overflow-y-auto">
          {cart.items.map((item) => <li key={item.dish_id} className="border-b border-white/5 pb-4 last:border-0 last:pb-0">
            <div className="flex items-start justify-between gap-2"><p className="min-w-0 text-xs font-semibold leading-5 text-[#F5F3E9]">{item.name}</p><span className="shrink-0 text-xs font-semibold text-[#B9E769]">₹{item.subtotal.toFixed(2)}</span></div>
            <p className="mt-2 text-[11px] leading-5 text-[#89958A]">Qty {item.quantity} · ₹{item.unit_price.toFixed(2)} each</p>
          </li>)}
        </ul>
        {loading && <p role="status" className="mt-3 text-[10px] text-[#89958A]">Updating cart…</p>}
        <div className="mt-4 flex items-center justify-between border-t border-white/10 pt-3 font-heading text-sm font-bold"><span>Total</span><span className="text-[#B9E769]">₹{cart.total.toFixed(2)}</span></div>
      </> : null}
      <Link to="/cart" className="mt-4 flex w-full items-center justify-center rounded-xl border border-[#B9E769]/25 px-3 py-2.5 text-xs font-bold text-[#B9E769] transition hover:bg-[#B9E769]/10">Open full cart</Link>
      <p className="mt-2 text-center text-[10px] leading-4 text-[#667267]">Cart details are synced from your account.</p>
    </section>
  )
}
