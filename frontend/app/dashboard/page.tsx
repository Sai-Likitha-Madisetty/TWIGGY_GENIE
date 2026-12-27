"use client";

import { ArrowRight, Check, Clock3, LoaderCircle, Plus, Send, ShoppingBag, Sparkles, X } from "lucide-react";
import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import AppShell from "../components/AppShell";
import FoodPhoto from "../components/FoodPhoto";
import { api, ConversationTurn, MenuItem, Profile, streamAssistant } from "../lib/api";
import { callTwiggyTool, TwiggyTool } from "../lib/mcp";

type CartLine = { menu_item_id: string; restaurant_id: string; name: string; price: number; quantity: number; line_total: number };
type Cart = { items: CartLine[]; subtotal: number };
type Preview = {
  confirmation_id: string;
  expires_at: string;
  delivery_address: string;
  subtotal: number;
  requires_reconfirmation: boolean;
  secondary_confirmation_token?: string;
  items: CartLine[];
};
type Trace = { id: number; tool: TwiggyTool; status: "running" | "done" | "error"; detail: string };

export default function DashboardPage() {
  const [prompt, setPrompt] = useState("");
  const [reply, setReply] = useState("");
  const [suggestions, setSuggestions] = useState<MenuItem[]>([]);
  const [suggestedQuantity, setSuggestedQuantity] = useState(1);
  const [replaceSuggestionId, setReplaceSuggestionId] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [cart, setCart] = useState<Cart>({ items: [], subtotal: 0 });
  const [trace, setTrace] = useState<Trace[]>([]);
  const [conversation, setConversation] = useState<ConversationTurn[]>([]);
  const [address, setAddress] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [orderNotice, setOrderNotice] = useState("");
  const [checkoutBusy, setCheckoutBusy] = useState(false);
  const traceId = useRef(0);

  const runTool = useCallback(async <T,>(tool: TwiggyTool, args: Record<string, unknown> = {}) => {
    const id = ++traceId.current;
    setTrace((items) => [...items, { id, tool, status: "running", detail: "Waiting for the authenticated MCP server…" }]);
    try {
      const result = await callTwiggyTool<T>(tool, args);
      setTrace((items) => items.map((item) => item.id === id
        ? { ...item, status: "done", detail: "Completed successfully." }
        : item));
      return result;
    } catch (reason) {
      const message = reason instanceof Error ? reason.message : "MCP request failed.";
      setTrace((items) => items.map((item) => item.id === id
        ? { ...item, status: "error", detail: message }
        : item));
      throw reason;
    }
  }, []);

  const refreshCart = useCallback(async () => {
    const result = await runTool<Cart>("view_cart");
    setCart(result);
  }, [runTool]);

  useEffect(() => {
    if (!localStorage.getItem("twiggy_token")) {
      setError("Sign in to use your saved profile and authenticated MCP tools.");
      return;
    }
    void refreshCart().catch((reason: Error) => setError(reason.message));
  }, [refreshCart]);

  async function ask(event: FormEvent) {
    event.preventDefault();
    if (!prompt.trim() || busy) return;
    setBusy(true);
    setError("");
    setOrderNotice("");
    setReply("");
    setSuggestions([]);
    try {
      const profile = await api<Profile>("/api/profile");
      const result = await streamAssistant(
        prompt,
        { city: profile.city, diet: profile.diet, allergens: profile.allergens, budget: profile.budget },
        (token) => setReply((current) => current + token),
        conversation,
      );
      setReply(result.reply);
      setSuggestions(result.suggestions);
      setSuggestedQuantity(result.suggested_quantity || 1);
      setReplaceSuggestionId(result.replace_menu_item_id);
      setConversation((current) => [
        ...current,
        { role: "user" as const, content: prompt },
        {
          role: "assistant" as const,
          content: result.reply,
          suggested_item_ids: result.suggested_item_ids,
        },
      ].slice(-12));
      if (result.suggestions.length > 0) {
        let restaurants = await runTool<{ id: string }[]>("search_restaurants", {
          city: profile.city || "",
          open_only: true,
        });
        if (!restaurants.length && profile.city) {
          restaurants = await runTool<{ id: string }[]>("search_restaurants", {
            city: "",
            open_only: true,
          });
          if (restaurants.length && !result.reply.toLocaleLowerCase().includes("searched all supported cities")) {
            setReply((current) => `${current}\n\nNo open restaurants were returned for ${profile.city}; I searched all supported cities instead. Your saved dietary, allergen, and budget filters remain active.`);
          }
        }
        const restaurantIds = [...new Set(result.suggestions.slice(0, 3).map((item) => item.restaurant_id))];
        for (const restaurantId of restaurantIds) {
          const menu = await runTool<MenuItem[]>("get_menu", { restaurant_id: restaurantId });
          const suggestionIds = result.suggestions.filter((item) => item.restaurant_id === restaurantId).map((item) => item.id);
          const available = new Set(menu.map((item) => item.id));
          if (suggestionIds.some((id) => !available.has(id))) {
            setError("A suggested dish was no longer on its restaurant menu. Please search again.");
          }
        }
        if (!restaurants.length) {
          setError("The MCP search returned no open restaurants in the supported dataset cities.");
        }
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not reach Genie.");
    } finally {
      setBusy(false);
    }
  }

  async function addItem(item: MenuItem, quantity = 1, replaceMenuItemId?: string | null) {
    setError("");
    setPreview(null);
    try {
      const replaceInCart = replaceMenuItemId
        && cart.items.some((line) => line.menu_item_id === replaceMenuItemId);
      await runTool("add_to_cart", {
        menu_item_id: item.id,
        quantity,
        ...(replaceInCart ? { replace_menu_item_id: replaceMenuItemId } : {}),
      });
      await refreshCart();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not add that dish.");
    }
  }

  async function previewOrder(event: FormEvent) {
    event.preventDefault();
    setCheckoutBusy(true);
    setError("");
    try {
      const result = await runTool<Preview>("preview_order", { delivery_address: address });
      setPreview(result);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not preview this order.");
    } finally {
      setCheckoutBusy(false);
    }
  }

  async function confirmOrder() {
    if (!preview || checkoutBusy) return;
    setCheckoutBusy(true);
    setError("");
    try {
      if (preview.requires_reconfirmation && !preview.secondary_confirmation_token) {
        const result = await runTool<{ secondary_confirmation_token: string }>("preview_order", {
          confirmation_id: preview.confirmation_id,
          reconfirm: true,
        });
        setPreview({ ...preview, secondary_confirmation_token: result.secondary_confirmation_token });
        return;
      }
      const result = await runTool<{ id: number; status: string }>("place_order", {
        confirmation_id: preview.confirmation_id,
        secondary_confirmation_token: preview.secondary_confirmation_token,
      });
      setOrderNotice(`Order #${result.id} is ${result.status}. Your confirmation was accepted.`);
      setPreview(null);
      setAddress("");
      await refreshCart();
    } catch (reason) {
      setPreview(null);
      setError(reason instanceof Error ? reason.message : "Could not place the confirmed order.");
    } finally {
      setCheckoutBusy(false);
    }
  }

  return (
    <AppShell eyebrow="YOUR PERSONAL FOOD HELPER" title="Ask your Genie." description="Talk naturally. Your saved diet, allergens and city shape recommendations, and actual MCP calls stay visible as Genie works.">
      <div className="genie-workspace">
        <section className="app-panel genie-panel">
          <div className="genie-welcome"><span className="genie-avatar"><Sparkles size={18} /></span><div><b>Your Twiggy Genie</b><span>Tell me what would feel good today.</span></div></div>
          <form className="genie-prompt" onSubmit={ask}>
            <label htmlFor="genie-prompt">What are you craving?</label>
            <div className="starter-chips" role="group" aria-label="Try a starter prompt">
              {["Veg dinner under ₹400", "Jain-friendly lunch", "Chicken curry under ₹600"].map((starter) => (
                <button className="starter-chip" type="button" key={starter} onClick={() => setPrompt(starter)}>
                  {starter}
                </button>
              ))}
            </div>
            <textarea id="genie-prompt" value={prompt} onChange={(event) => setPrompt(event.target.value)} maxLength={2000} placeholder="Something vegetarian, spicy, and under ₹400…" />
            <button className="button button-dark" disabled={busy}>{busy ? <><LoaderCircle className="spin" size={15} /> Checking real menus…</> : <>Ask Genie <Send size={15} /></>}</button>
          </form>
          {error && <p className="app-error" role="alert">{error}</p>}
          {orderNotice && <p className="app-success" role="status">{orderNotice}</p>}
          {busy && !reply && <div className="genie-reply genie-loading" role="status"><span className="eyebrow">GENIE IS CHECKING YOUR REQUEST</span><span className="typing"><i /><i /><i /></span></div>}
          {conversation.slice(0, -2).map((turn, index) => (
            <div className="genie-reply" key={`${turn.role}-${index}`}>
              <p className="eyebrow">{turn.role === "user" ? "YOU ASKED" : "GENIE REPLIED"}</p>
              <p>{turn.content}</p>
            </div>
          ))}
          {reply && <div className="genie-reply" aria-live="polite"><p className="eyebrow">A NOTE FROM YOUR GENIE</p><p>{reply}</p></div>}
          {suggestions.length > 0 && <div className="suggestion-grid">{suggestions.map((item) => (
            <article key={item.id}><FoodPhoto name={item.name} category={item.category || ""} cuisine={item.cuisine || ""} restaurantId={item.restaurant_id} className="suggestion-photo" /><span>{item.restaurant_name}</span><h3>{item.name}</h3><p>{item.description}</p><div className="suggestion-action"><b>₹{item.price.toFixed(0)}</b><button className="app-secondary-button" onClick={() => void addItem(item, suggestedQuantity, replaceSuggestionId)}><Plus size={13} /> {replaceSuggestionId && cart.items.some((line) => line.menu_item_id === replaceSuggestionId) ? "Swap in" : suggestedQuantity > 1 ? `Add ${suggestedQuantity} to bag` : "Add to bag"}</button></div></article>
          ))}</div>}
          <details className="tool-trace">
            <summary><Sparkles size={14} /> Real MCP activity <span>{trace.filter((item) => item.status === "done").length} completed</span></summary>
            {trace.length ? <ol>{trace.map((item) => <li key={item.id} className={`trace-${item.status}`}><span className="trace-state">{item.status === "done" ? <Check size={13} /> : item.status === "error" ? <X size={13} /> : <LoaderCircle size={13} className="spin" />}</span><code>{item.tool}</code><small>{item.detail}</small></li>)}</ol> : <p>Tool calls will appear here as they actually complete.</p>}
          </details>
          <p className="fine-print">Genie never places an order on a recommendation. Review a fresh preview and explicitly confirm checkout.</p>
        </section>

        <aside className="app-panel genie-cart">
          <div className="genie-cart-heading"><span className="cart-heading-icon"><ShoppingBag size={17} /></span><div><p className="eyebrow">YOUR LIVE BAG</p><h2>Good stuff inside.</h2></div><b>{cart.items.reduce((total, item) => total + item.quantity, 0)}</b></div>
          {cart.items.length ? <>
            <div className="genie-cart-lines">{cart.items.map((item) => <div className="genie-cart-line" key={item.menu_item_id}><FoodPhoto name={item.name} restaurantId={item.restaurant_id} className="cart-photo" sizes="52px" /><div><b>{item.name}</b><span>{item.quantity} × ₹{item.price.toFixed(0)}</span></div><strong>₹{item.line_total.toFixed(0)}</strong></div>)}</div>
            <div className="genie-cart-total"><span>Subtotal</span><b>₹{cart.subtotal.toFixed(0)}</b></div>
            {!preview ? <form className="genie-checkout-form" onSubmit={previewOrder}><label htmlFor="delivery-address">Delivery address</label><textarea id="delivery-address" value={address} onChange={(event) => setAddress(event.target.value)} required minLength={5} maxLength={300} placeholder="Street, city, and delivery notes" /><button className="button button-dark full-button" disabled={checkoutBusy}>{checkoutBusy ? "Preparing preview…" : "Preview this order"} <ArrowRight size={15} /></button></form> : <div className="genie-confirmation" role="group" aria-label="Order confirmation">
              <span className="eyebrow">REVIEW BEFORE PLACING</span><p>{preview.delivery_address}</p>
              <div className="preview-lines">{preview.items.map((item) => <div key={item.menu_item_id}><span>{item.quantity} × {item.name} · ₹{item.price.toFixed(0)} each</span><b>₹{item.line_total.toFixed(0)}</b></div>)}</div>
              <b>Confirmed subtotal ₹{preview.subtotal.toFixed(0)}</b>
              {preview.requires_reconfirmation && <div className="high-value-warning"><strong>Extra confirmation required</strong><span>This is over ₹2,000. Review the amount and confirm a second time.</span></div>}
              <div className="confirmation-actions"><button className="button button-dark" disabled={checkoutBusy} onClick={() => void confirmOrder()}>{preview.requires_reconfirmation && !preview.secondary_confirmation_token ? "Yes, reconfirm total" : "Yes, place order"} <Check size={14} /></button><button className="app-secondary-button" onClick={() => setPreview(null)}>Cancel <X size={13} /></button></div>
              <small>Preview expires {new Date(preview.expires_at).toLocaleTimeString()}.</small>
            </div>}
            <small className="cart-disclaimer"><Clock3 size={12} /> Totals are checked again by the server before order placement.</small>
          </> : <div className="genie-cart-empty"><ShoppingBag size={28} /><p>Your bag is waiting for its first feel-good find.</p></div>}
        </aside>
      </div>
    </AppShell>
  );
}
