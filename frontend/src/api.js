export function resolveApiBaseUrl(configuredUrl, mode) {
  const url = (configuredUrl || "").trim();
  if (url) return url.replace(/\/+$/, "");
  if (mode !== "production") return "http://127.0.0.1:8000";
  throw new Error(
    "VITE_API_BASE_URL is required in production. Set it to the deployed backend URL.",
  );
}

export const API_BASE_URL = resolveApiBaseUrl(import.meta.env.VITE_API_BASE_URL, import.meta.env.MODE);

function apiUrl(path) {
  const suffix = path.startsWith("/") ? path : `/${path}`;
  return `${API_BASE_URL}${suffix}`;
}

export function getToken() {
  return localStorage.getItem("twiggy_token");
}

export function setToken(token) {
  localStorage.setItem("twiggy_token", token);
}

export function clearToken() {
  localStorage.removeItem("twiggy_token");
  localStorage.removeItem("twiggy_auth_session");
}

export function setAuthenticatedSession(token) {
  setToken(token);
  localStorage.setItem("twiggy_auth_session", "authenticated");
}

export function isAuthenticatedSession() {
  return Boolean(getToken()) && localStorage.getItem("twiggy_auth_session") === "authenticated";
}

async function request(path, options = {}) {
  const token = getToken();
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(apiUrl(path), { ...options, headers });
  if (response.status === 401 && getToken()) {
    clearToken();
  }
  const text = await response.text();
  let data = {};
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = { detail: text };
  }
  if (!response.ok) throw new Error(data.detail || `Request failed (${response.status})`);
  return data;
}

export const api = {
  evalToken: (payload) => request("/api/eval/token", { method: "POST", body: JSON.stringify(payload) }),
  signup: (payload) => request("/api/auth/signup", { method: "POST", body: JSON.stringify(payload) }),
  login: (payload) => request("/api/auth/login", { method: "POST", body: JSON.stringify(payload) }),
  profile: () => request("/api/profile"),
  updateProfile: (payload) => request("/api/profile", { method: "PUT", body: JSON.stringify(payload) }),
  restaurants: (params = {}) => request(`/api/restaurants${params.city ? `?${new URLSearchParams(params)}` : ""}`),
  menu: (id, params = {}) => request(`/api/restaurants/${id}/menu${Object.keys(params).length ? `?${new URLSearchParams(params)}` : ""}`),
  dish: (id) => request(`/api/dishes/${id}`),
  cart: () => request("/api/cart"),
  addCart: (dish_id, quantity = 1) => request("/api/cart/items", { method: "POST", body: JSON.stringify({ dish_id, quantity }) }),
  updateCart: (item_id, quantity) => request(`/api/cart/items/${item_id}`, { method: "PUT", body: JSON.stringify({ quantity }) }),
  deleteCart: (item_id) => request(`/api/cart/items/${item_id}`, { method: "DELETE" }),
  preview: () => request("/api/orders/preview", { method: "POST" }),
  place: (confirmation_id, high_value_confirmed = false) => request("/api/orders/place", { method: "POST", body: JSON.stringify({ confirmation_id, high_value_confirmed }) }),
  orders: () => request("/api/orders"),
  order: (id) => request(`/api/orders/${id}`),
  cancel: (id) => request(`/api/orders/${id}/cancel`, { method: "POST" }),
  agentChat: (message, conversation_id) => request("/api/agent/chat", {
    method: "POST",
    body: JSON.stringify({ message, conversation_id: conversation_id || undefined }),
  }),
};
