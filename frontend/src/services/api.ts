import axios from 'axios'

export type Diet = 'veg' | 'jain' | 'eggetarian' | 'nonveg'

export interface RegistrationData {
  name: string
  email: string
  password: string
  city: string
  address: string
  diet: Diet
  allergens: string[]
  budget: number | null
}

export interface LoginData {
  email: string
  password: string
}

export interface UserProfile {
  id: string
  name: string | null
  email: string | null
  city: string
  address: string | null
  diet: Diet
  allergens: string[]
  budget: number | null
}

export type ProfileUpdateData = Pick<UserProfile, 'name' | 'city' | 'address' | 'diet' | 'allergens' | 'budget'>

export interface RestaurantSummary {
  id: string
  name: string
  city: string
  cuisine: string
  description: string
  latitude: number
  longitude: number
  rating: number
  open_hours: string
  is_open: boolean
  price_band: number
}

export interface DishDetails {
  id: string
  restaurant_id: string
  name: string
  veg_type: 'veg' | 'egg' | 'nonveg' | string
  jain_friendly: boolean
  spice_level: number
  allergens: string[]
  price: number
  prep_minutes: number
  rating: number
}

export interface RestaurantMenu {
  restaurant: RestaurantSummary
  dishes: DishDetails[]
}

export interface CartItemRequest {
  dish_id: string
  quantity: number
}

export interface CartResponse {
  cart_id: string | null
  status: string | null
  items: Array<{
    dish_id: string
    name: string
    quantity: number
    unit_price: number
    subtotal: number
    veg_type: string
    jain_friendly: boolean
    allergens: string[]
    spice_level: number
    rating: number
  }>
  subtotal: number
  total: number
}

export interface OrderPreviewItem {
  dish_id: string
  dish_name: string
  quantity: number
  unit_price: number
  subtotal: number
}

export interface OrderPreviewResponse {
  confirmation_id: string
  expires_at: string
  cart_id: string
  delivery_address: string
  items: OrderPreviewItem[]
  subtotal: number
  total: number
  eta_minutes: number | null
  eta_available: boolean
}

export interface OrderResponse {
  id: string
  order_number: string
  status: string
  delivery_address: string
  total_amount: number
  eta_minutes: number | null
  eta_available: boolean
  items: OrderPreviewItem[]
}


export interface OrderTrackingResponse {
  id: string
  status: string
  eta_minutes: number | null
  eta_available: boolean
}

export interface RestaurantSearchParams {
  name?: string
  city?: string
  cuisine?: string
  is_open?: boolean
  min_rating?: number
  limit?: number
  offset?: number
}

export interface AuthResponse {
  access_token: string
  token_type: string
  user: UserProfile
}

export interface AgentChatRequest {
  message: string
  conversation_id?: string | null
}

export interface AgentChatResponse {
  reply: string
}

export interface ConversationSummary {
  id: string
  created_at: string
  updated_at: string
  message_count: number
}

export interface ConversationMessage {
  id: string
  sequence: number
  role: string
  content: string
  created_at: string
  // Present in the persisted model, though the current conversation response
  // schema does not expose these optional activity fields.
  tool_name?: string | null
  tool_call_id?: string | null
  tool_calls?: Array<{ id?: string; type?: string; function?: { name?: string; arguments?: string } }> | null
  tool_result_metadata?: { is_error?: boolean } | null
}

export interface ConversationResponse extends ConversationSummary {
  messages: ConversationMessage[]
}

export interface ConversationListResponse {
  items: ConversationSummary[]
  limit: number
  offset: number
}

interface FastApiValidationError {
  loc?: Array<string | number>
  msg?: string
}

interface ApiErrorBody {
  detail?: string | FastApiValidationError[]
}

const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000',
  headers: { 'Content-Type': 'application/json' },
})

export function getApiErrorMessage(error: unknown): string {
  if (axios.isAxiosError<ApiErrorBody>(error)) {
    const detail = error.response?.data?.detail

    if (typeof detail === 'string') return detail
    if (Array.isArray(detail)) {
      return detail
        .map((item) => {
          const location = item.loc?.slice(1).join('.')
          return location ? `${location}: ${item.msg ?? 'Invalid value'}` : item.msg
        })
        .filter((message): message is string => Boolean(message))
        .join('; ') || 'The submitted data is invalid.'
    }

    return error.message || 'Unable to reach the server.'
  }

  return error instanceof Error ? error.message : 'An unexpected error occurred.'
}

async function request<T>(operation: () => Promise<{ data: T }>): Promise<T> {
  try {
    const response = await operation()
    return response.data
  } catch (error) {
    throw new Error(getApiErrorMessage(error), { cause: error })
  }
}

export function registerUser(data: RegistrationData): Promise<AuthResponse> {
  return request(() => apiClient.post<AuthResponse>('/api/auth/register', data))
}

export function loginUser(data: LoginData): Promise<AuthResponse> {
  return request(() => apiClient.post<AuthResponse>('/api/auth/login', data))
}

export function getCurrentUser(token: string): Promise<UserProfile> {
  return request(() =>
    apiClient.get<UserProfile>('/api/auth/me', {
      headers: { Authorization: `Bearer ${token}` },
    }),
  )
}

export function updateCurrentUser(token: string, data: ProfileUpdateData): Promise<UserProfile> {
  return request(() => apiClient.patch<UserProfile>('/api/auth/me', data, {
    headers: { Authorization: `Bearer ${token}` },
  }))
}

export function getRestaurants(params: RestaurantSearchParams = {}): Promise<RestaurantSummary[]> {
  return request(() => apiClient.get<RestaurantSummary[]>('/api/restaurants', { params }))
}

export function getRestaurantMenu(restaurantId: string): Promise<RestaurantMenu> {
  return request(() => apiClient.get<RestaurantMenu>(`/api/restaurants/${restaurantId}/menu`))
}

export function addCartItem(token: string, data: CartItemRequest): Promise<CartResponse> {
  return request(() => apiClient.post<CartResponse>('/api/cart/items', data, {
    headers: { Authorization: `Bearer ${token}` },
  }))
}

export function getCart(token: string): Promise<CartResponse> {
  return request(() => apiClient.get<CartResponse>('/api/cart', {
    headers: { Authorization: `Bearer ${token}` },
  }))
}

export function updateCartItem(token: string, dishId: string, quantity: number): Promise<CartResponse> {
  return request(() => apiClient.patch<CartResponse>(`/api/cart/items/${dishId}`, { quantity }, {
    headers: { Authorization: `Bearer ${token}` },
  }))
}

export function removeCartItem(token: string, dishId: string): Promise<CartResponse> {
  return request(() => apiClient.delete<CartResponse>(`/api/cart/items/${dishId}`, {
    headers: { Authorization: `Bearer ${token}` },
  }))
}

export function previewOrder(token: string): Promise<OrderPreviewResponse> {
  return request(() => apiClient.post<OrderPreviewResponse>('/api/orders/preview', undefined, {
    headers: { Authorization: `Bearer ${token}` },
  }))
}

export function confirmHighValueOrder(token: string, confirmationId: string): Promise<void> {
  return request(() => apiClient.post<void>(`/api/orders/${confirmationId}/confirm-high-value`, undefined, {
    headers: { Authorization: `Bearer ${token}` },
  }))
}

export function approveWebsiteOrder(token: string, confirmationId: string): Promise<void> {
  return request(() => apiClient.post<void>(`/api/orders/${confirmationId}/approve`, undefined, {
    headers: { Authorization: `Bearer ${token}` },
  }))
}

export function placeOrder(token: string, confirmationId: string): Promise<OrderResponse> {
  return request(() => apiClient.post<OrderResponse>('/api/orders', { confirmation_id: confirmationId }, {
    headers: { Authorization: `Bearer ${token}` },
  }))
}

export function getOrders(token: string): Promise<OrderResponse[]> {
  return request(() => apiClient.get<OrderResponse[]>('/api/orders', {
    headers: { Authorization: `Bearer ${token}` },
  }))
}

export function getOrder(token: string, orderId: string): Promise<OrderResponse> {
  return request(() => apiClient.get<OrderResponse>(`/api/orders/${orderId}`, {
    headers: { Authorization: `Bearer ${token}` },
  }))
}

export function trackOrder(
  token: string,
  orderId: string,
): Promise<OrderTrackingResponse> {
  return request(() => apiClient.get<OrderTrackingResponse>(
    `/api/orders/${orderId}/track`,
    { headers: { Authorization: `Bearer ${token}` } },
  ))
}

export function cancelOrder(
  token: string,
  orderId: string,
): Promise<OrderTrackingResponse> {
  return request(() => apiClient.post<OrderTrackingResponse>(
    `/api/orders/${orderId}/cancel`,
    undefined,
    { headers: { Authorization: `Bearer ${token}` } },
  ))
}

export function sendAgentMessage(token: string, data: AgentChatRequest): Promise<AgentChatResponse> {
  return request(() => apiClient.post<AgentChatResponse>('/api/agent/chat', data, {
    headers: { Authorization: `Bearer ${token}` },
  }))
}

export function createConversation(token: string): Promise<ConversationSummary> {
  return request(() => apiClient.post<ConversationSummary>('/api/agent/conversations', undefined, {
    headers: { Authorization: `Bearer ${token}` },
  }))
}

export function getConversations(token: string, limit = 50, offset = 0): Promise<ConversationListResponse> {
  return request(() => apiClient.get<ConversationListResponse>('/api/agent/conversations', {
    params: { limit, offset },
    headers: { Authorization: `Bearer ${token}` },
  }))
}

export function getConversation(token: string, conversationId: string): Promise<ConversationResponse> {
  return request(() => apiClient.get<ConversationResponse>(`/api/agent/conversations/${conversationId}`, {
    headers: { Authorization: `Bearer ${token}` },
  }))
}

export function deleteConversation(token: string, conversationId: string): Promise<void> {
  return request(() => apiClient.delete<void>(`/api/agent/conversations/${conversationId}`, {
    headers: { Authorization: `Bearer ${token}` },
  }))
}


export function getApiErrorStatus(error: unknown): number | null {
  const cause = error instanceof Error ? error.cause : error
  return axios.isAxiosError(cause) ? cause.response?.status ?? null : null
}

export { apiClient }
