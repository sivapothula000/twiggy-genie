import { useEffect, useMemo, useState } from "react";
import {
  ArrowRight, Bot, ChevronRight, Leaf, MapPin, Menu, Minus, Plus, Search,
  ShoppingBag, SlidersHorizontal, Sparkles, Star, X, Eye, EyeOff,
  UserRound, CheckCircle2, Clock3, UtensilsCrossed, Trash2
} from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import rehypeSanitize from "rehype-sanitize";
import { api, clearToken, getToken, isAuthenticatedSession, setAuthenticatedSession, setToken } from "./api";

const heroImage = "https://images.unsplash.com/photo-1547592180-85f173990554?auto=format&fit=crop&w=1400&q=85";
const images = [
  "https://images.unsplash.com/photo-1565958011703-44f9829ba187?auto=format&fit=crop&w=900&q=80",
  "https://images.unsplash.com/photo-1565299624946-b28f40a0ae38?auto=format&fit=crop&w=900&q=80",
  "https://images.unsplash.com/photo-1547592180-85f173990554?auto=format&fit=crop&w=900&q=80",
];

function flattenToolValue(value) {
  if (typeof value === "string") {
    try {
      return flattenToolValue(JSON.parse(value));
    } catch {
      return value;
    }
  }
  if (Array.isArray(value)) return value.flatMap((item) => {
    const flattened = flattenToolValue(item);
    return Array.isArray(flattened) ? flattened : [flattened];
  });
  return value;
}

function toolObjects(trace, toolName) {
  const entry = [...trace].reverse().find((item) => item.tool === toolName && !item.error);
  if (!entry) return [];
  const flattened = flattenToolValue(entry.result);
  const values = Array.isArray(flattened) ? flattened : [flattened];
  return values.filter((item) => item && typeof item === "object" && !Array.isArray(item));
}

function MarkdownMessage({ children }) {
  return (
    <ReactMarkdown remarkPlugins={[remarkGfm]} rehypePlugins={[rehypeSanitize]}>
      {children}
    </ReactMarkdown>
  );
}

function RestaurantResultCards({ trace }) {
  const restaurants = toolObjects(trace, "search_restaurants");
  if (!restaurants.length) return null;
  return (
    <section className="structured-results">
      <h3>Restaurants found</h3>
      <div className="structured-grid">
        {restaurants.map((restaurant, index) => (
          <article className="structured-card" key={restaurant.id || index}>
            <div className="structured-card-title">
              <strong>{restaurant.name || "Restaurant"}</strong>
              {restaurant.id && <span>{restaurant.id}</span>}
            </div>
            {restaurant.cuisine && <p>{restaurant.cuisine}</p>}
            <div className="verified-meta">
              {restaurant.rating != null && <span>★ {restaurant.rating}</span>}
              {restaurant.price_band != null && <span>Price band {restaurant.price_band}</span>}
              {(restaurant.delivery_eta_minutes != null || restaurant.representative_eta_minutes != null) &&
                <span>ETA {restaurant.delivery_eta_minutes ?? restaurant.representative_eta_minutes} min</span>}
              {restaurant.is_open != null && <span>{restaurant.is_open ? "Open" : "Closed"}</span>}
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}

function MenuResultCards({ trace }) {
  const dishes = toolObjects(trace, "get_menu");
  if (!dishes.length) return null;
  return (
    <section className="structured-results">
      <h3>Menu</h3>
      <div className="menu-result-grid">
        {dishes.map((dish, index) => (
          <article className="menu-result-card" key={dish.id || index}>
            <div><strong>{dish.name || "Dish"}</strong>{dish.id && <span>{dish.id}</span>}</div>
            {dish.description && <p>{dish.description}</p>}
            <p className="menu-result-meta">
              {[dish.veg_type, dish.jain_friendly ? "Jain-friendly" : null].filter(Boolean).join(" · ") || "Dietary data unavailable"}
              {dish.allergens?.length ? ` · Allergens: ${dish.allergens.join(", ")}` : ""}
            </p>
            {dish.price != null && <strong className="menu-price">₹{dish.price}</strong>}
          </article>
        ))}
      </div>
    </section>
  );
}

function CartResult({ trace }) {
  const carts = toolObjects(trace, "view_cart");
  if (!carts.length) return null;
  const cart = carts.find((item) => item.items) || carts[0];
  if (!cart?.items) return null;
  return (
    <section className="structured-results">
      <h3>Cart</h3>
      {cart.items.map((item, index) => (
        <div className="structured-cart-row" key={item.dish_id || index}>
          <div><strong>{item.dish_name || item.dish_id}</strong><span>Qty {item.quantity}</span></div>
          {item.unit_price != null && <strong>₹{item.unit_price}</strong>}
        </div>
      ))}
      <div className="structured-cart-total"><span>Subtotal</span><strong>₹{cart.subtotal ?? cart.total ?? 0}</strong></div>
      <div className="structured-cart-total"><span>Total</span><strong>₹{cart.total ?? cart.subtotal ?? 0}</strong></div>
    </section>
  );
}

function Logo({ compact = false }) {
  return (
    <div className="brand">
      <div className="brand-mark"><Sparkles size={17} /></div>
      {!compact && <div><strong>Twiggy</strong><span>GENIE</span></div>}
    </div>
  );
}

function Modal({ children, onClose, wide = false }) {
  return (
    <div className="modal-backdrop" onMouseDown={onClose}>
      <div className={`modal ${wide ? "modal-wide" : ""}`} onMouseDown={(e) => e.stopPropagation()}>
        <button className="icon-button modal-close" onClick={onClose} aria-label="Close"><X size={20} /></button>
        {children}
      </div>
    </div>
  );
}

export default function App() {
  const [tokenReady, setTokenReady] = useState(Boolean(getToken()));
  const [profile, setProfile] = useState(null);
  const [restaurants, setRestaurants] = useState([]);
  const [dishes, setDishes] = useState([]);
  const [selectedRestaurant, setSelectedRestaurant] = useState(null);
  const [cart, setCart] = useState(null);
  const [screen, setScreen] = useState("home");
  const [cartOpen, setCartOpen] = useState(false);
  const [authOpen, setAuthOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function ensureSession() {
    try {
      if (getToken()) {
        await api.profile();
        setTokenReady(true);
        return;
      }
    } catch {
      clearToken();
    }
    const result = await api.evalToken({ diet: "veg", allergens: [], city: "Bengaluru", budget: 500 });
    setToken(result.token);
    setTokenReady(true);
  }

  async function refreshProfile() {
    try { setProfile(await api.profile()); } catch {}
  }

  async function refreshCart() {
    try { setCart(await api.cart()); } catch (e) { setError(e.message); }
  }

  async function refreshRestaurants(params = {}) {
    setLoading(true);
    try {
      setRestaurants(await api.restaurants({ city: "Bengaluru", open_only: true, ...params }));
    } catch (e) { setError(e.message); }
    finally { setLoading(false); }
  }

  useEffect(() => {
    ensureSession().then(() => {
      refreshProfile();
      refreshRestaurants();
      refreshCart();
    });
  }, []);

  async function openRestaurant(restaurant) {
    setSelectedRestaurant(restaurant);
    setLoading(true);
    try { setDishes(await api.menu(restaurant.id)); }
    catch (e) { setError(e.message); }
    finally { setLoading(false); }
  }

  async function addDish(dish) {
    setError("");
    try {
      await api.addCart(dish.id, 1);
      await refreshCart();
      setCartOpen(true);
    } catch (e) { setError(e.message); }
  }

  const nav = (
    <nav className="topbar">
      <Logo />
      <div className="nav-links">
        <button className={screen === "home" ? "active" : ""} onClick={() => setScreen("home")}>Discover</button>
        <button className={screen === "chat" ? "active" : ""} onClick={() => setScreen("chat")}>Ask Genie</button>
        <button className={screen === "orders" ? "active" : ""} onClick={() => setScreen("orders")}>Orders</button>
      </div>
      <div className="top-actions">
        <button className="icon-button" onClick={() => setCartOpen(true)} aria-label="Cart"><ShoppingBag size={19} /><span className="cart-count">{cart?.items?.length || 0}</span></button>
        <button
          className="profile-button"
          onClick={() => isAuthenticatedSession() ? setProfileOpen(true) : setAuthOpen(true)}
        >
          <span>{profile?.name?.[0] || "G"}</span>
          {isAuthenticatedSession() ? (profile?.name || "Account") : "Log in"}
        </button>
      </div>
    </nav>
  );

  return (
    <div className="app-shell">
      {nav}
      {error && <div className="toast" onClick={() => setError("")}>{error}<X size={16} /></div>}
      {screen === "home" && (
        <Home
          profile={profile} restaurants={restaurants} dishes={dishes} selectedRestaurant={selectedRestaurant}
          loading={loading} onSearch={refreshRestaurants} onRestaurant={openRestaurant}
          onAdd={addDish} onChat={() => setScreen("chat")}
        />
      )}
      {screen === "chat" && (
        <ChatWorkspace profile={profile} cart={cart} refreshCart={refreshCart}
          onAdd={addDish} onRestaurant={openRestaurant} restaurants={restaurants}
          onOpenCart={() => setCartOpen(true)} onError={setError}
          onRequireAuth={() => setAuthOpen(true)} />
      )}
      {screen === "orders" && <OrdersWorkspace />}
      {cartOpen && <CartPanel cart={cart} refreshCart={refreshCart} onClose={() => setCartOpen(false)} onError={setError} />}
      {profileOpen && <ProfileModal
        profile={profile}
        onClose={() => setProfileOpen(false)}
        onAuth={() => { setProfileOpen(false); setAuthOpen(true); }}
        onSaved={(p) => { setProfile(p); setProfileOpen(false); }}
      />}
      {authOpen && <AuthModal onClose={() => setAuthOpen(false)} onAuthed={async () => { setAuthOpen(false); await refreshProfile(); }} />}
    </div>
  );
}

function Home({ profile, restaurants, dishes, selectedRestaurant, loading, onSearch, onRestaurant, onAdd, onChat }) {
  const [query, setQuery] = useState("");
  const cuisines = ["South Indian", "North Indian", "Chinese", "Desserts", "Street Food"];
  return (
    <main className="home">
      <section className="hero">
        <div className="hero-copy">
          <div className="eyebrow"><Sparkles size={14} /> AI-POWERED FOOD DISCOVERY</div>
          <h1>What are you<br /><em>craving today?</em></h1>
          <p>Your cravings, preferences and budget — Genie brings the right table closer.</p>
          <div className="hero-search">
            <Search size={20} />
            <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Ask for anything..." />
            <button onClick={onChat}><ArrowRight size={19} /></button>
          </div>
          <div className="quick-prompts">
            {["Spicy food under ₹300", "Vegetarian restaurants", "Jain-friendly dinner"].map((q) => (
              <button key={q} onClick={onChat}>{q}</button>
            ))}
          </div>
        </div>
        <div className="hero-photo">
          <img src={heroImage} alt="Colorful restaurant dishes" />
          <div className="floating-rating"><Star size={16} fill="currentColor" /> Live restaurant results</div>
        </div>
      </section>

      <section className="content-section">
        <div className="section-heading"><div><span>EXPLORE</span><h2>Cravings by cuisine</h2></div></div>
        <div className="cuisine-row">
          {cuisines.map((c, i) => (
            <button key={c} onClick={() => onSearch({ cuisine: c })}>
              <img src={images[i % images.length]} alt="" />
              <span>{c}</span>
            </button>
          ))}
        </div>
      </section>

      <section className="content-section">
        <div className="section-heading"><div><span>NEAR YOU</span><h2>Featured restaurants</h2></div><button onClick={() => onSearch({})}>View all <ChevronRight size={16} /></button></div>
        {loading ? <div className="loading">Finding real restaurants…</div> :
          <div className="restaurant-grid">
            {restaurants.slice(0, 6).map((r, i) => (
              <button className="restaurant-card" key={r.id} onClick={() => onRestaurant(r)}>
                <div className="card-image"><img src={images[i % images.length]} alt="" /><span>{r.is_open ? "Open" : "Closed"}</span></div>
                <div className="card-body">
                  <h3>{r.name}</h3><p>{r.cuisine || "Cuisine unavailable"}</p>
                  <div><span><Star size={14} fill="currentColor" /> {r.rating ?? "—"}</span><span>{r.representative_eta_minutes ?? r.delivery_eta_minutes ?? "—"} min ETA</span></div>
                </div>
              </button>
            ))}
          </div>}
      </section>

      {selectedRestaurant && (
        <section className="content-section menu-section">
          <div className="section-heading"><div><span>{selectedRestaurant.id}</span><h2>{selectedRestaurant.name} menu</h2></div></div>
          <div className="dish-grid">
            {dishes.slice(0, 8).map((dish, i) => (
              <article className="dish-card" key={dish.id}>
                <img src={images[i % images.length]} alt={dish.name} />
                <div>
                  <div className="dish-title"><h3>{dish.name}</h3>{dish.veg_type === "veg" && <Leaf size={17} />}</div>
                  <p>{dish.veg_type || "Classification unavailable"} · {dish.prep_minutes ?? "—"} min prep</p>
                  <div className="dish-footer"><strong>₹{dish.price}</strong><button onClick={() => onAdd(dish)}><Plus size={17} /> Add</button></div>
                </div>
              </article>
            ))}
          </div>
        </section>
      )}
    </main>
  );
}

function ChatWorkspace({ profile, cart, refreshCart, onAdd, onRestaurant, restaurants, onOpenCart, onError, onRequireAuth }) {
  const [messages, setMessages] = useState([{ role: "genie", text: "Hi! Tell me what you're craving and I’ll check real restaurants and menus for you." }]);
  const [input, setInput] = useState("");
  const [activity, setActivity] = useState([]);
  const [busy, setBusy] = useState(false);
  const [conversationId, setConversationId] = useState(null);

  async function send(text) {
    const prompt = text || input;
    if (!prompt.trim()) return;
    if (!isAuthenticatedSession()) {
      onRequireAuth();
      onError("Please log in or create an account before using the Genie agent.");
      return;
    }
    setMessages((m) => [...m, { role: "user", text: prompt }]);
    setInput("");
    setBusy(true);
    setActivity([]);
    try {
      const response = await api.agentChat(prompt, conversationId);
      setConversationId(response.conversation_id);
      setActivity(response.tool_trace || []);
      setMessages((m) => [...m, { role: "genie", text: response.message || "No response was returned." }]);
      await refreshCart();
    } catch (e) {
      onError(e.message);
      setMessages((m) => [...m, { role: "genie", text: `The agent request failed: ${e.message}` }]);
    } finally { setBusy(false); }
  }

  return (
    <main className="chat-layout">
      <aside className="chat-sidebar">
        <Logo />
        <button className="new-chat" onClick={() => setMessages([])}><Plus size={17} /> New chat</button>
        <div className="history-label">TODAY</div>
        <button className="history-item"><Sparkles size={16} /> Dinner ideas</button>
      </aside>
      <section className="conversation">
        <div className="conversation-head"><div><Bot size={20} /><strong>Genie</strong><span>Backend-connected</span></div></div>
        <div className="messages">
          {messages.map((m, i) => (
            <div className={`message-row ${m.role}`} key={i}>
              {m.role === "genie" && <div className="ai-avatar"><Sparkles size={16} /></div>}
              <div>
                <div className={`bubble ${m.role === "genie" ? "markdown-bubble" : ""}`}>
                  {m.role === "genie" ? <MarkdownMessage>{m.text}</MarkdownMessage> : m.text}
                </div>
                {m.results && <div className="chat-results">{m.results.map((r) => (
                  <button key={r.id} onClick={() => onRestaurant(r)}><strong>{r.name}</strong><span>{r.cuisine} · {r.rating ?? "—"} ★</span></button>
                ))}</div>}
              </div>
            </div>
          ))}
          <RestaurantResultCards trace={activity} />
          <MenuResultCards trace={activity} />
          <CartResult trace={activity} />
          {activity.length > 0 && <div className="activity-card"><strong><Sparkles size={15} /> MCP activity</strong>{activity.map((a, i) => (
            <details key={`${a.tool}-${i}`}><summary>{a.error ? "Failed" : "Completed"}: {a.tool}</summary>
              <code>{JSON.stringify(a.arguments || {}, null, 2)}</code>
              {a.error ? <p>{a.error}</p> : <code>{JSON.stringify(a.result || {}, null, 2)}</code>}
            </details>
          ))}</div>}
          {busy && <div className="typing"><i /><i /><i /></div>}
        </div>
        <div className="chat-composer">
          <div className="suggestions">
            {["Find vegetarian restaurants", "Jain-friendly dinner", "Something without peanuts"].map((q) => (
              <button key={q} onClick={() => send(q)}>{q}</button>
            ))}
          </div>
          <div className="composer-box"><input value={input} onChange={(e) => setInput(e.target.value)} onKeyDown={(e) => e.key === "Enter" && send()} placeholder="Ask Genie about food..." /><button onClick={() => send()}><ArrowRight size={19} /></button></div>
        </div>
      </section>
      <aside className="chat-cart-peek"><div><span>YOUR CART</span><button onClick={onOpenCart}>Open cart <ChevronRight size={16} /></button></div><p>{cart?.items?.length || 0} items · ₹{cart?.total ?? 0}</p></aside>
    </main>
  );
}

function CartPanel({ cart, refreshCart, onClose, onError }) {
  const [preview, setPreview] = useState(null);
  const [placing, setPlacing] = useState(false);
  const [success, setSuccess] = useState(null);
  const [dishNames, setDishNames] = useState({});
  useEffect(() => {
    let active = true;
    Promise.all((cart?.items || []).map(async (item) => {
      try {
        const dish = await api.dish(item.dish_id);
        return [item.dish_id, dish.name];
      } catch {
        return [item.dish_id, item.dish_id];
      }
    })).then((entries) => {
      if (active) setDishNames(Object.fromEntries(entries));
    });
    return () => { active = false; };
  }, [cart?.items]);
  async function quantity(item, delta) {
    try { await api.updateCart(item.item_id, item.quantity + delta); await refreshCart(); }
    catch (e) { onError(e.message); }
  }
  async function remove(item) {
    try { await api.deleteCart(item.item_id); await refreshCart(); }
    catch (e) { onError(e.message); }
  }
  async function createPreview() {
    try { setPreview(await api.preview()); } catch (e) { onError(e.message); }
  }
  async function place() {
    setPlacing(true);
    try {
      const result = await api.place(preview.confirmation_id, preview.high_value_confirmation_required);
      setSuccess(result);
      await refreshCart();
    } catch (e) { onError(e.message); }
    finally { setPlacing(false); }
  }
  return (
    <div className="drawer-backdrop" onMouseDown={onClose}>
      <aside className="cart-drawer" onMouseDown={(e) => e.stopPropagation()}>
        <div className="drawer-head"><div><span>LIVE CART</span><h2>{success ? "Order placed" : "Your order"}</h2></div><button className="icon-button" onClick={onClose}><X /></button></div>
        {success ? (
          <div className="success-state"><CheckCircle2 size={48} /><h3>Order #{success.order_id}</h3><p>Real status: {success.status}</p><strong>₹{success.total}</strong></div>
        ) : preview ? (
          <div className="preview">
            <h3>Review & approve</h3><p>{preview.restaurant.name}</p>
            {preview.items.map((i) => <div className="preview-line" key={i.dish_id}><span>{i.dish_id} × {i.quantity}</span></div>)}
            <div className="totals"><span>Total</span><strong>₹{preview.total}</strong></div>
            {preview.high_value_confirmation_required && <p className="warning">This order is above ₹2000 and requires explicit confirmation.</p>}
            <p>Delivery ETA: {preview.delivery_eta_minutes ?? "Unavailable"} min</p>
            <button className="primary" onClick={place} disabled={placing}>{placing ? "Placing…" : "Approve & place order"}</button>
          </div>
        ) : cart?.items?.length ? (
          <>
            <div className="cart-items">
              {cart.items.map((item) => (
                <div className="cart-item" key={item.item_id}>
                  <img src={images[0]} alt="" />
                  <div><h4>{dishNames[item.dish_id] || item.dish_id}</h4><p>₹{item.unit_price}</p><div className="quantity"><button onClick={() => item.quantity > 1 ? quantity(item, -1) : remove(item)}><Minus size={14} /></button><span>{item.quantity}</span><button onClick={() => quantity(item, 1)}><Plus size={14} /></button></div></div>
                  <button className="remove" onClick={() => remove(item)}><Trash2 size={16} /></button>
                </div>
              ))}
            </div>
            <div className="cart-totals"><div><span>Subtotal</span><strong>₹{cart.subtotal}</strong></div><div><span>Total</span><strong>₹{cart.total}</strong></div></div>
            <button className="primary" onClick={createPreview}>Review order</button>
          </>
        ) : (
          <div className="empty-cart"><ShoppingBag size={48} /><h3>Your cart is hungry</h3><p>Add a dish from an actual restaurant menu.</p></div>
        )}
      </aside>
    </div>
  );
}

function ProfileModal({ profile, onClose, onSaved, onAuth }) {
  const [form, setForm] = useState(profile || {});
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  async function save(e) {
    e.preventDefault(); setSaving(true);
    try {
      const result = await api.updateProfile({ ...form, allergens: form.allergens || [] });
      onSaved(result);
    } catch (e) { setError(e.message); }
    finally { setSaving(false); }
  }
  return (
    <Modal onClose={onClose} wide>
      <form className="profile-form" onSubmit={save}>
        <span className="eyebrow">PREFERENCES</span><h2>Make Genie yours</h2>
        {error && <p className="form-error">{error}</p>}
        <label>Name<input value={form.name || ""} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
        <label>City<input value={form.city || ""} onChange={(e) => setForm({ ...form, city: e.target.value })} /></label>
        <label>Delivery address<input value={form.delivery_address || ""} onChange={(e) => setForm({ ...form, delivery_address: e.target.value })} /></label>
        <label>Diet<select value={form.diet || ""} onChange={(e) => setForm({ ...form, diet: e.target.value })}><option value="">Select</option><option>veg</option><option>nonveg</option><option>jain</option><option>eggetarian</option></select></label>
        <label>Allergens<input value={(form.allergens || []).join(", ")} onChange={(e) => setForm({ ...form, allergens: e.target.value.split(",").map((v) => v.trim()).filter(Boolean) })} /></label>
        <button className="primary" disabled={saving}>{saving ? "Saving…" : "Save preferences"}</button>
        <button type="button" className="secondary" onClick={onAuth}>Switch login / create account</button>
      </form>
    </Modal>
  );
}

function AuthModal({ onClose, onAuthed }) {
  const [mode, setMode] = useState("login");
  const [show, setShow] = useState(false);
  const [form, setForm] = useState({ name: "", email: "", password: "" });
  const [error, setError] = useState("");
  async function submit(e) {
    e.preventDefault();
    try {
      const result = mode === "login" ? await api.login({ email: form.email, password: form.password }) : await api.signup(form);
      setAuthenticatedSession(result.token);
      await onAuthed();
    } catch (e) { setError(e.message); }
  }
  return (
    <Modal onClose={onClose} wide>
      <div className="auth-layout">
        <div className="auth-photo"><img src={heroImage} alt="Restaurant dishes" /></div>
        <form onSubmit={submit} className="auth-form">
          <Logo /><h2>{mode === "login" ? "Welcome back" : "Join the table"}</h2>
          {error && <p className="form-error">{error}</p>}
          {mode === "signup" && <label>Name<input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>}
          <label>Email<input required type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></label>
          <label>Password<div className="password"><input required type={show ? "text" : "password"} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /><button type="button" onClick={() => setShow(!show)}>{show ? <EyeOff /> : <Eye />}</button></div></label>
          <button className="primary">{mode === "login" ? "Log in" : "Create account"}</button>
          <p>{mode === "login" ? "New here?" : "Already have an account?"} <button type="button" onClick={() => setMode(mode === "login" ? "signup" : "login")}>{mode === "login" ? "Sign up" : "Log in"}</button></p>
        </form>
      </div>
    </Modal>
  );
}

function OrdersWorkspace() {
  const [orders, setOrders] = useState([]);
  const [error, setError] = useState("");
  useEffect(() => { api.orders().then(setOrders).catch((e) => setError(e.message)); }, []);
  const stages = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];
  return (
    <main className="orders-page">
      <h1>Your orders</h1>{error && <p className="form-error">{error}</p>}
      {orders.map((o) => <article className="order-card" key={o.order_id}><div><span>Order #{o.order_id}</span><strong>₹{o.total}</strong></div><div className="timeline">{stages.map((s) => <div className={stages.indexOf(s) <= stages.indexOf(o.status) ? "done" : ""} key={s}><i /><span>{s.replaceAll("_", " ")}</span></div>)}</div></article>)}
      {!orders.length && <div className="empty-orders"><UtensilsCrossed /><h2>No orders yet</h2><p>Your real placed orders will appear here.</p></div>}
    </main>
  );
}
