"use client";

import {
  ArrowDown, ArrowRight, ArrowUpRight, Check, Clock3, Flame, Heart, Leaf,
  LoaderCircle, MessageCircle, Minus, Plus, Search, Send, ShoppingBag, Sparkles,
  Star, X,
} from "lucide-react";
import { FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import FoodPhoto from "./components/FoodPhoto";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
type MenuItem = {
  id: string; restaurant_id: string; restaurant_name: string; city: string; cuisine: string;
  restaurant_rating: number; name: string; description: string; category: string; price: number;
  image_url: string; dietary_tags: string[]; allergens: string[]; veg_type: string;
  jain_friendly: boolean; spice_level: number; prep_minutes: number; rating: number; available: boolean;
};
type Restaurant = { id: string; name: string; city: string; cuisine: string; rating: number; is_open: boolean };
type CartLine = { menu_item_id: string; restaurant_id: string; restaurant_name: string; name: string; price: number; quantity: number; line_total: number; image_url: string };
type User = { id: number; name: string; email: string };
type Message = { role: "assistant" | "user"; text: string; suggestions?: MenuItem[] };

function baseDishName(name: string) {
  return name
    .trim()
    .replace(/\s*\((Combo|Large|Regular|Special)\)\s*$/i, "")
    .trim()
    .toLocaleLowerCase();
}

function diversifyMenu(items: MenuItem[], categoryNames: string[]) {
  const groups = categoryNames.map((category) => items.filter((item) => item.category === category));
  const cursors = groups.map(() => 0);
  const firstPage: MenuItem[] = [];
  const selected = new Set<string>();
  const seenNames = new Set<string>();
  let progressed = true;

  while (firstPage.length < 32 && progressed) {
    progressed = false;
    groups.forEach((group, index) => {
      while (cursors[index] < group.length) {
        const item = group[cursors[index]++];
        const name = baseDishName(item.name);
        if (seenNames.has(name)) continue;
        seenNames.add(name);
        selected.add(item.id);
        firstPage.push(item);
        progressed = true;
        break;
      }
    });
  }

  const remaining = groups.map((group) => group.filter((item) => {
    if (selected.has(item.id)) return false;
    return firstPage.length >= 32 || !seenNames.has(baseDishName(item.name));
  }));
  const result = [...firstPage];
  for (let index = 0; remaining.some((group) => index < group.length); index += 1) {
    remaining.forEach((group) => {
      if (group[index]) result.push(group[index]);
    });
  }
  return result;
}

async function request<T>(path: string, token?: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...init?.headers,
    },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || "Something went wrong. Please try again.");
  }
  return response.json();
}

export default function Home() {
  const router = useRouter();
  const [menu, setMenu] = useState<MenuItem[]>([]);
  const menuPool = useRef<MenuItem[]>([]);
  const menuCategories = useRef<string[]>([]);
  const menuOffsets = useRef<Record<string, number>>({});
  const exhaustedCategories = useRef<Set<string>>(new Set());
  const [categories, setCategories] = useState<string[]>([]);
  const [cities, setCities] = useState<string[]>([]);
  const [restaurants, setRestaurants] = useState<Restaurant[]>([]);
  const [city, setCity] = useState("");
  const [restaurantId, setRestaurantId] = useState("");
  const [filter, setFilter] = useState("All plates");
  const [minRating, setMinRating] = useState("0");
  const [openNow, setOpenNow] = useState(true);
  const [cuisineFilter, setCuisineFilter] = useState("");
  const [search, setSearch] = useState("");
  const [vegetarian, setVegetarian] = useState(false);
  const [token, setToken] = useState("");
  const [user, setUser] = useState<User | null>(null);
  const [cart, setCart] = useState<CartLine[]>([]);
  const [cartOpen, setCartOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [loadingMenu, setLoadingMenu] = useState(true);
  const [hasMore, setHasMore] = useState(false);
  const [notice, setNotice] = useState("");
  const [chatOpen, setChatOpen] = useState(false);
  const [chatInput, setChatInput] = useState("");
  const [chatBusy, setChatBusy] = useState(false);
  const chatInputRef = useRef<HTMLInputElement>(null);
  const [messages, setMessages] = useState<Message[]>([
    { role: "assistant", text: "Hey there! Tell me what you’re craving and I’ll find a feel-good favorite." },
  ]);
  const [checkoutOpen, setCheckoutOpen] = useState(false);
  const [address, setAddress] = useState("");
  const [orderDone, setOrderDone] = useState<number | null>(null);
  const [preview, setPreview] = useState<{
    confirmation_id: string;
    expires_at: string;
    subtotal: number;
    requires_reconfirmation: boolean;
    secondary_confirmation_token?: string;
    items: CartLine[];
  } | null>(null);

  const refreshMenu = useCallback(async () => {
    if (!categories.length) return;
    setLoadingMenu(true);
    try {
      const selectedCategories = filter === "All plates" ? categories : [filter];
      const pages = await Promise.all(selectedCategories.map(async (category) => {
        const params = new URLSearchParams({ limit: "100", category, open_only: String(openNow) });
        if (filter === "All plates" && !restaurantId) params.set("dedupe_variants", "true");
        if (search.trim()) params.set("q", search.trim());
        if (city) params.set("city", city);
        if (cuisineFilter) params.set("cuisine", cuisineFilter);
        if (restaurantId) params.set("restaurant_id", restaurantId);
        if (Number(minRating) > 0) params.set("min_restaurant_rating", minRating);
        if (vegetarian) params.set("vegetarian", "true");
        return { category, items: await request<MenuItem[]>(`/api/menu?${params}`) };
      }));
      const results = pages.flatMap((page) => page.items);
      const offsets: Record<string, number> = Object.fromEntries(
        pages.map(({ category, items }) => [category, items.length]),
      );
      const exhausted = new Set(pages.filter(({ items }) => items.length < 100).map(({ category }) => category));
      menuPool.current = results;
      menuCategories.current = selectedCategories;
      menuOffsets.current = offsets;
      exhaustedCategories.current = exhausted;
      const feed = diversifyMenu(results, selectedCategories);
      setMenu(feed.slice(0, 32));
      setHasMore(
        new Set(results.map((item) => baseDishName(item.name))).size > 32
        || exhausted.size < selectedCategories.length,
      );
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Could not load menu.");
      setMenu([]);
      setHasMore(false);
    } finally {
      setLoadingMenu(false);
    }
  }, [categories, city, cuisineFilter, filter, minRating, openNow, restaurantId, search, vegetarian]);

  const loadMore = useCallback(async () => {
    if (loadingMore || !hasMore) return;
    setLoadingMore(true);
    try {
      let feed = diversifyMenu(menuPool.current, menuCategories.current);
      if (menu.length < feed.length) {
        const count = Math.min(menu.length + 32, feed.length);
        setMenu(feed.slice(0, count));
        setHasMore(count < feed.length || exhaustedCategories.current.size < menuCategories.current.length);
        return;
      }

      const categoriesToLoad = menuCategories.current.filter((category) => !exhaustedCategories.current.has(category));
      const pages = await Promise.all(categoriesToLoad.map(async (category) => {
        const params = new URLSearchParams({
          limit: "100",
          offset: String(menuOffsets.current[category] || 0),
          category,
          open_only: String(openNow),
        });
        if (filter === "All plates" && !restaurantId) params.set("dedupe_variants", "true");
        if (search.trim()) params.set("q", search.trim());
        if (city) params.set("city", city);
        if (cuisineFilter) params.set("cuisine", cuisineFilter);
        if (restaurantId) params.set("restaurant_id", restaurantId);
        if (Number(minRating) > 0) params.set("min_restaurant_rating", minRating);
        if (vegetarian) params.set("vegetarian", "true");
        return { category, items: await request<MenuItem[]>(`/api/menu?${params}`) };
      }));
      pages.forEach(({ category, items }) => {
        menuOffsets.current[category] = (menuOffsets.current[category] || 0) + items.length;
        if (items.length < 100) exhaustedCategories.current.add(category);
      });
      menuPool.current = [...menuPool.current, ...pages.flatMap((page) => page.items)];
      feed = diversifyMenu(menuPool.current, menuCategories.current);
      const count = Math.min(menu.length + 32, feed.length);
      setMenu(feed.slice(0, count));
      setHasMore(count < feed.length || exhaustedCategories.current.size < menuCategories.current.length);
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Could not load more dishes.");
    } finally { setLoadingMore(false); }
  }, [city, cuisineFilter, filter, hasMore, loadingMore, menu.length, minRating, openNow, restaurantId, search, vegetarian]);

  const refreshCart = useCallback(async (authToken: string) => {
    const result = await request<{ items: CartLine[]; subtotal: number }>("/api/cart", authToken);
    setCart(result.items);
    setRestaurantId(result.items[0]?.restaurant_id || "");
  }, []);

  useEffect(() => {
    void refreshMenu();
  }, [refreshMenu]);

  useEffect(() => {
    void request<string[]>("/api/menu/categories").then(setCategories).catch(() => undefined);
    void request<Restaurant[]>("/api/restaurants?open_only=false")
      .then((results) => {
        setRestaurants(results);
        setCities([...new Set(results.map((item) => item.city))].sort());
      })
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    if (chatOpen) chatInputRef.current?.focus();
  }, [chatOpen]);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const requestedRestaurant = params.get("restaurant");
    if (requestedRestaurant) setRestaurantId(requestedRestaurant);
    if (params.get("open_now") === "false") setOpenNow(false);
  }, []);

  useEffect(() => {
    const savedToken = localStorage.getItem("twiggy_token");
    const savedUser = localStorage.getItem("twiggy_user");
    if (savedToken && savedUser) {
      setToken(savedToken);
      setUser(JSON.parse(savedUser) as User);
      void refreshCart(savedToken).catch(() => {
        localStorage.removeItem("twiggy_token");
        localStorage.removeItem("twiggy_user");
      });
    }
  }, [refreshCart]);

  const subtotal = useMemo(() => cart.reduce((sum, line) => sum + line.line_total, 0), [cart]);
  const itemCount = useMemo(() => cart.reduce((sum, line) => sum + line.quantity, 0), [cart]);
  const visibleRestaurants = useMemo(
    () => restaurants
      .filter((item) => (!city || item.city === city)
        && (!cuisineFilter || item.cuisine === cuisineFilter)
        && item.rating >= Number(minRating)
        && (!openNow || item.is_open))
      .sort((left, right) => right.rating - left.rating || left.name.localeCompare(right.name)),
    [city, cuisineFilter, minRating, openNow, restaurants],
  );
  const cuisines = useMemo(
    () => [...new Set(restaurants.map((item) => item.cuisine))].sort(),
    [restaurants],
  );

  async function addItem(item: MenuItem) {
    if (!token) { router.push("/auth"); return; }
    setRestaurantId(item.restaurant_id);
    try {
      await request("/api/cart/items", token, { method: "POST", body: JSON.stringify({ menu_item_id: item.id, quantity: 1 }) });
      await refreshCart(token);
      setNotice(`${item.name} added to your bag.`);
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Could not add that item.");
    }
  }

  async function changeQuantity(itemId: string, quantity: number) {
    try {
      const result = await request<{ items: CartLine[]; subtotal: number }>(`/api/cart/items/${itemId}`, token, {
        method: "PUT", body: JSON.stringify({ quantity }),
      });
      setCart(result.items);
      if (result.items.length === 0) setRestaurantId("");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not update your cart."); }
  }

  async function sendMessage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = chatInput.trim();
    if (!text || chatBusy) return;
    setMessages((old) => [...old, { role: "user", text }]);
    setChatInput("");
    setChatBusy(true);
    try {
      if (!token) throw new Error("Sign in to chat with Twiggy Genie.");
      const result = await request<{ reply: string; suggestions: MenuItem[] }>("/api/assistant/chat", token, {
        method: "POST", body: JSON.stringify({
          message: text,
          profile: {
            city: city || restaurants.find((item) => item.id === restaurantId)?.city || null,
            restaurant_id: restaurantId || null,
            diet: vegetarian ? "veg" : null,
          },
        }),
      });
      setMessages((old) => [...old, { role: "assistant", text: result.reply, suggestions: result.suggestions }]);
    } catch (error) {
      setMessages((old) => [...old, { role: "assistant", text: error instanceof Error ? error.message : "I’m having a little trouble right now." }]);
    } finally { setChatBusy(false); }
  }

  async function checkout(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    try {
      if (!preview) {
        const orderPreview = await request<typeof preview>("/api/orders/preview", token, {
          method: "POST", body: JSON.stringify({ delivery_address: address }),
        });
        setPreview(orderPreview);
        return;
      }
      if (preview.requires_reconfirmation && !preview.secondary_confirmation_token) {
        const reconfirmation = await request<{ secondary_confirmation_token: string }>(
          `/api/orders/preview/${preview.confirmation_id}/reconfirm`,
          token,
          { method: "POST" },
        );
        setPreview({ ...preview, secondary_confirmation_token: reconfirmation.secondary_confirmation_token });
        return;
      }
      const order = await request<{ id: number }>("/api/orders", token, {
        method: "POST",
        body: JSON.stringify({
          confirmation_id: preview.confirmation_id,
          secondary_confirmation_token: preview.secondary_confirmation_token,
        }),
      });
      setCart([]);
      setRestaurantId("");
      setOrderDone(order.id);
      setCheckoutOpen(false);
      setPreview(null);
      setCartOpen(false);
      setAddress("");
    } catch (error) {
      setPreview(null);
      setNotice(error instanceof Error ? error.message : "Checkout could not be completed. Review the cart and preview again.");
    }
    finally { setBusy(false); }
  }

  function signOut() {
    localStorage.removeItem("twiggy_token");
    localStorage.removeItem("twiggy_user");
    setToken(""); setUser(null); setCart([]);
    setRestaurantId("");
    setNotice("You’ve signed out.");
  }

  function chooseChatStarter(prompt: string) {
    setChatInput(prompt);
    chatInputRef.current?.focus();
  }

  return (
    <main>
      <div className="announcement"><Sparkles size={14} /> A little joy, delivered to your door <span>·</span> <b>Fresh from the kitchen</b></div>
      <header className="site-header">
        <a href="#" className="brand" aria-label="Twiggy Genie home"><span className="brand-mark">t.</span><span>twiggy<span className="brand-light">genie</span></span></a>
        <nav className="desktop-nav"><a href="#menu">Our menu</a><a href="/restaurants">Restaurants</a><a href="/dashboard">Genie chat</a><a href="#story">Our little story</a></nav>
        <div className="header-actions">
          {user ? <><a className="account-link" href="/profile">{user.name.split(" ")[0]} · Profile</a><button className="account-link" onClick={signOut}>Sign out</button></> : <><a className="account-link" href="/auth?mode=signup">Create account</a><a className="account-link" href="/auth">Sign in</a></>}
          <button className="bag-button" onClick={() => token ? setCartOpen(true) : router.push("/auth")} aria-label={`Open bag, ${itemCount} items`}><ShoppingBag size={18} /><span>Bag</span><b>{itemCount}</b></button>
        </div>
      </header>

      <section className="hero">
        <div className="hero-copy">
          <span className="eyebrow"><span className="eyebrow-dot" /> GOOD FOOD. GOOD MOOD.</span>
          <h1>A little more<br /><em>feel-good</em> in<br />your day.</h1>
          <p className="hero-genie-pitch">Order faster with Genie AI — ask by diet, budget, or craving.</p>
          <div className="hero-actions">
            <button className="button button-dark" onClick={() => setChatOpen(true)} aria-controls="genie-chat-panel">
              Ask Genie AI <ArrowRight size={17} />
            </button>
            <a className="hero-manual-link" href="#menu">Or browse restaurants manually below</a>
          </div>
          <div className="hero-note"><div className="avatar-stack"><span><Leaf size={13} /></span><span><Sparkles size={13} /></span><span><Heart size={13} /></span></div><span>Thoughtful picks, backed by <b>real guardrails</b></span></div>
        </div>
        <div className="hero-art">
          <div className="hero-blob blob-one" /><div className="hero-blob blob-two" />
          <div className="hero-photo-shell"><FoodPhoto name="Garden Glow Bowl" category="Healthy" priority sizes="(max-width: 700px) 80vw, 42vw" /></div>
          <div className="floating-note note-fresh"><Leaf size={17} /><span>Fresh, always</span></div>
          <div className="floating-note note-made"><span className="note-star">✳</span><span>Made with<br />a little magic</span></div>
          <div className="art-sparkle sparkle-a">✳</div><div className="art-sparkle sparkle-b">✳</div>
          <div className="hero-caption">GARDEN GLOW BOWL <ArrowUpRight size={13} /></div>
        </div>
        <a className="scroll-cue" href="#menu"><ArrowDown size={15} /> SCROLL FOR THE GOOD STUFF</a>
      </section>

      <section className="promise-strip" id="goodness">
        <div><span className="promise-icon">✿</span><div><b>Real ingredients</b><small>Nothing weird. All wonderful.</small></div></div>
        <div><span className="promise-icon">☼</span><div><b>Made just for you</b><small>Fresh from our kitchen, always.</small></div></div>
        <div><span className="promise-icon">♡</span><div><b>Feel-good guarantee</b><small>Good food, no guesswork.</small></div></div>
      </section>

      <section className="menu-section" id="menu">
        <div className="section-heading">
          <div><span className="eyebrow">YOUR NEXT LITTLE JOY</span><h2>Find your <em>favorite.</em></h2><p>Thoughtful ingredients. Big happy flavors. Pick what feels good.</p></div>
          <span className="menu-count">{menu.length} lovely things <span>✳</span></span>
        </div>
        <div className="menu-tools">
          <div className="category-tabs">
            {["All plates", ...categories].map((category) => <button key={category} className={filter === category ? "active" : ""} onClick={() => setFilter(category)}>{category}</button>)}
          </div>
          <div className="menu-filters discovery-filter-bar">
            <label className="menu-filter-field">City
              <select className="city-select" value={city} disabled={cart.length > 0} onChange={(event) => { setCity(event.target.value); setRestaurantId(""); }}>
                <option value="">All cities</option>{cities.map((name) => <option key={name}>{name}</option>)}
              </select>
            </label>
            <label className="menu-filter-field">Minimum rating
              <select className="city-select" value={minRating} disabled={cart.length > 0} onChange={(event) => { setMinRating(event.target.value); setRestaurantId(""); }}>
                <option value="0">Any rating</option><option value="4">4.0+</option><option value="4.3">4.3+</option><option value="4.5">4.5+</option>
              </select>
            </label>
            <label className="menu-filter-field">Cuisine
              <select className="city-select" value={cuisineFilter} disabled={cart.length > 0} onChange={(event) => { setCuisineFilter(event.target.value); setRestaurantId(""); }}>
                <option value="">All cuisines</option>{cuisines.map((name) => <option key={name}>{name}</option>)}
              </select>
            </label>
            <label className="menu-filter-field">Restaurant
              <select className="city-select" value={restaurantId} disabled={cart.length > 0} onChange={(event) => setRestaurantId(event.target.value)}>
                <option value="">All restaurants</option>{visibleRestaurants.map((item) => <option value={item.id} key={item.id}>{item.name} · ★ {item.rating.toFixed(1)}</option>)}
              </select>
            </label>
            <label className="filter-toggle"><input type="checkbox" checked={openNow} disabled={cart.length > 0} onChange={(event) => { setOpenNow(event.target.checked); setRestaurantId(""); }} /> Open now</label>
            <label className="search-box"><Search size={16} /><input placeholder="Find a little something..." value={search} onChange={(event) => setSearch(event.target.value)} /><kbd>⌘ K</kbd></label>
          </div>
        </div>
        <label className="veg-filter"><input type="checkbox" checked={vegetarian} onChange={(event) => setVegetarian(event.target.checked)} /><span className="fake-check"><Check size={12} /></span><Leaf size={14} /> Show me vegetarian goodness</label>
        {loadingMenu && !menu.length ? <div className="menu-grid" aria-label="Loading dishes">{Array.from({ length: 8 }, (_, index) => <div className="menu-card skeleton-card" key={index}><div className="card-image"><span className="photo-skeleton" /></div><div className="card-content"><span className="text-skeleton" /><span className="text-skeleton short" /><span className="text-skeleton" /></div></div>)}</div> : menu.length ? <><div className="menu-grid">{menu.map((item) => (
          <article className="menu-card" key={item.id}>
            <div className="card-image"><FoodPhoto name={item.name} category={item.category} cuisine={item.cuisine} restaurantId={item.restaurant_id} /><span className="card-category">{item.category}</span>{!item.available && <span className="card-closed">Kitchen closed</span>}<button aria-label={`Add ${item.name} to bag`} className="quick-add" disabled={!item.available} onClick={() => void addItem(item)}><Plus size={19} /></button></div>
            <div className="card-content"><div className="card-title-row"><h3>{item.name}</h3><span>₹{item.price.toFixed(0)}</span></div><span className="card-restaurant-name">{item.restaurant_name} · {item.city}</span><p>{item.description}</p><div className="dish-meta"><span><Star size={11} /> {item.rating.toFixed(1)}</span><span><Clock3 size={11} /> {item.prep_minutes} min</span><span aria-label={`Spice level ${item.spice_level} of 5`}><Flame size={11} /> {item.spice_level}/5</span></div><div className="diet-tags"><span className={`diet-tag ${item.veg_type === "veg" ? "veg" : item.veg_type === "egg" ? "egg" : "nonveg"}`}>{item.veg_type === "veg" ? "Veg" : item.veg_type === "egg" ? "Egg" : "Non-Veg"}</span>{item.jain_friendly && <span className="diet-tag jain">Jain-Friendly</span>}{item.allergens.length > 0 && <span className="allergen-tag">Allergens: {item.allergens.slice(0, 2).join(", ").replaceAll("_", " ")}</span>}</div></div>
          </article>
        ))}</div>{hasMore && <button className="load-more" onClick={() => void loadMore()} disabled={loadingMore}>{loadingMore ? "Finding more..." : "Load more good stuff"} <ArrowDown size={14} /></button>}</> : !loadingMenu && <div className="empty-menu"><Leaf size={30} /><h3>No plates found just yet</h3><p>Try a different search or clear your filters for more good stuff.</p><button className="text-button" onClick={() => { setSearch(""); setFilter("All plates"); setVegetarian(false); setCity(""); setMinRating("0"); setOpenNow(true); setCuisineFilter(""); setRestaurantId(cart[0]?.restaurant_id || ""); }}>Clear filters <ArrowRight size={15} /></button></div>}
      </section>

      <section className="story-section" id="story">
        <div className="story-art"><div className="story-card"><span>✳</span><b>good food<br />is a little<br />kindness.</b><small>— THE TWIGGY WAY —</small></div><div className="story-doodle">♡</div></div>
        <div className="story-copy"><span className="eyebrow">A NOTE FROM OUR KITCHEN</span><h2>Good food should<br />feel like <em>coming home.</em></h2><p>We started Twiggy with one simple thought: what if the everyday meal felt a little more like a treat? So we found the good stuff, invited a few kitchen magicians, and started making food that leaves you feeling just as lovely as it tastes.</p><a className="text-button" href="#menu">A little more about us <ArrowRight size={16} /></a></div>
      </section>

      <section className="closing-cta"><div className="cta-flower">✳</div><span className="eyebrow">YOUR HAPPY PLACE IS A FEW CLICKS AWAY</span><h2>Ready for a little<br /><em>feel-good?</em></h2><a className="button button-light" href="#menu">Explore the menu <ArrowRight size={17} /></a><span className="cta-heart">♡</span></section>

      <footer><a href="#" className="brand"><span className="brand-mark">t.</span><span>twiggy<span className="brand-light">genie</span></span></a><span>Safe ordering from any AI assistant over MCP. © 2026 Twiggy.</span><div><a href="#menu">Menu</a><a href="/orders">Orders</a><a href="/mcp">MCP guide</a><button onClick={() => setChatOpen(true)}>Say hello</button></div></footer>

      <button className="genie-launch" onClick={() => setChatOpen(!chatOpen)} aria-label="Chat with Twiggy Genie"><MessageCircle size={20} /><span>Ask Twiggy</span><Sparkles size={15} /></button>

      {notice && <div className="toast" role="status">{notice}<button onClick={() => setNotice("")} aria-label="Dismiss"><X size={15} /></button></div>}

      {cartOpen && <div className="drawer-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setCartOpen(false); }}><aside className="cart-drawer"><div className="drawer-head"><div><span className="eyebrow">YOUR LITTLE BAG</span><h2>Good stuff inside.</h2></div><button className="modal-close" onClick={() => setCartOpen(false)} aria-label="Close bag"><X /></button></div>{cart.length ? <><div className="cart-lines">{cart.map((line) => <div className="cart-line" key={line.menu_item_id}><FoodPhoto name={line.name} restaurantId={line.restaurant_id} className="cart-photo" sizes="56px" /><div className="cart-line-info"><b>{line.name}</b><span>₹{line.price.toFixed(0)} each</span><div className="quantity"><button aria-label="Remove one" onClick={() => void changeQuantity(line.menu_item_id, line.quantity - 1)}><Minus size={13} /></button><span>{line.quantity}</span><button aria-label="Add one" onClick={() => void changeQuantity(line.menu_item_id, line.quantity + 1)}><Plus size={13} /></button></div></div><b className="line-price">₹{line.line_total.toFixed(0)}</b></div>)}</div><div className="cart-bottom"><div className="subtotal"><span>Subtotal</span><b>₹{subtotal.toFixed(0)}</b></div><small>Delivery and taxes shown at checkout. No payment is collected in this demo.</small><button className="button button-dark full-button" onClick={() => { setPreview(null); setCheckoutOpen(true); }}>Head to checkout <ArrowRight size={17} /></button></div></> : <div className="cart-empty"><ShoppingBag size={36} /><h3>Your bag&apos;s taking a little nap.</h3><p>Pick something lovely from the menu and come back here.</p><button className="button button-dark" onClick={() => setCartOpen(false)}>Explore the menu <ArrowRight size={16} /></button></div>}</aside></div>}

      {checkoutOpen && <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) { setCheckoutOpen(false); setPreview(null); } }}><section className="modal checkout-modal"><button className="modal-close" onClick={() => { setCheckoutOpen(false); setPreview(null); }} aria-label="Close"><X /></button><div className="modal-symbol"><ShoppingBag size={20} /></div><span className="eyebrow">{preview ? "REVIEW YOUR ORDER" : "ALMOST AT YOUR DOOR"}</span><h2>{preview ? <>Everything look<br/>good to you?</> : <>Where should we<br/>bring the good stuff?</>}</h2><p>{preview ? <>Your confirmed subtotal is <b>₹{preview.subtotal.toFixed(0)}</b>. Confirmation expires {new Date(preview.expires_at).toLocaleTimeString()}.</> : <>Your current subtotal is <b>₹{subtotal.toFixed(0)}</b>. This demo records orders but does not process payments.</>}</p>{preview && <div className="preview-lines">{preview.items.map((line) => <div key={line.menu_item_id}><span>{line.quantity} × {line.name}</span><b>₹{line.line_total.toFixed(0)}</b></div>)}</div>}{preview?.requires_reconfirmation ? <div className="high-value-warning" role="alert"><strong>One more check for this larger order.</strong><span>Your total is over ₹2,000. Review the complete cart and confirm again to place it.</span></div> : null}<form onSubmit={checkout}><label>Delivery address<textarea value={address} onChange={(event) => { setAddress(event.target.value); setPreview(null); }} required minLength={5} maxLength={300} placeholder="Street, city, and any delivery notes" /></label><button className="button button-dark full-button" disabled={busy}>{busy ? <LoaderCircle className="spin" /> : preview ? preview.requires_reconfirmation && !preview.secondary_confirmation_token ? "I reviewed it — confirm again" : "Yes, place my order" : "Preview my order"} <ArrowRight size={16} /></button>{preview && <button type="button" className="switch-mode cancel-order-button" onClick={() => { setCheckoutOpen(false); setPreview(null); }}>No, cancel checkout</button>}</form></section></div>}

      {orderDone && <div className="modal-backdrop"><section className="modal success-modal"><div className="success-check"><Check size={29} /></div><span className="eyebrow">ORDER PLACED</span><h2>Order #{orderDone}<br/><em>is confirmed.</em></h2><p>Your order has been recorded. Thanks for choosing Twiggy!</p><div className="delivery-time"><Clock3 size={16} /> Status: PLACED</div><button className="button button-dark full-button" onClick={() => setOrderDone(null)}>Lovely, thanks! <ArrowRight size={16} /></button></section></div>}

      {chatOpen && <section className="chat-panel" id="genie-chat-panel"><header><div className="genie-avatar"><Sparkles size={18} /></div><div><b>Your Twiggy Genie</b><span>Here for the little things</span></div><button onClick={() => setChatOpen(false)} aria-label="Close chat"><X size={18} /></button></header><div className="chat-messages">{messages.map((message, index) => <div key={`${message.role}-${index}`} className={`chat-bubble ${message.role}`}>{message.text}{message.suggestions?.length ? <div className="chat-suggestions">{message.suggestions.map((item) => <button key={item.id} onClick={() => void addItem(item)}><FoodPhoto name={item.name} category={item.category} cuisine={item.cuisine} restaurantId={item.restaurant_id} className="chat-suggestion-photo" sizes="40px" /><span>{item.name}</span><b>₹{item.price.toFixed(0)}</b><Plus size={13} /></button>)}</div> : null}</div>)}{chatBusy && <div className="chat-bubble assistant typing"><span></span><span></span><span></span></div>}</div><div className="starter-chips" role="group" aria-label="Try a starter prompt">{["Veg dinner under ₹400", "Jain-friendly lunch", "Chicken curry under ₹600"].map((starter) => <button className="starter-chip" type="button" key={starter} onClick={() => chooseChatStarter(starter)}>{starter}</button>)}</div><form className="chat-form" onSubmit={sendMessage}><input ref={chatInputRef} value={chatInput} onChange={(event) => setChatInput(event.target.value)} placeholder="Ask me anything delicious..." maxLength={2000} /><button aria-label="Send message" disabled={chatBusy}><Send size={17} /></button></form><small>Menu suggestions are just suggestions. You’re always in control.</small></section>}
    </main>
  );
}
