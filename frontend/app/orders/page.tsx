"use client";

import { useCallback, useEffect, useState } from "react";
import AppShell from "../components/AppShell";
import { api, Order } from "../lib/api";

export default function OrdersPage() {
  const [orders, setOrders] = useState<Order[]>([]);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    try {
      setError("");
      setOrders(await api<Order[]>("/api/orders"));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load orders.");
    }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  async function orderAction(id: number, action: "cancel" | "simulate") {
    try {
      await api<Order>(`/api/orders/${id}/${action}`, { method: "POST" });
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not update order.");
    }
  }

  return (
    <AppShell eyebrow="FROM KITCHEN TO DOOR" title="Your order trail." description="See order details and every saved status update. The local simulator can advance a demo order through its lifecycle.">
      {error && <p className="app-error" role="alert">{error}</p>}
      <div className="order-list">
        {orders.map((order) => (
          <article className="app-panel order-card" key={order.id}>
            <div className="order-top"><div><p className="eyebrow">ORDER #{order.id}</p><h2>{order.status.replaceAll("_", " ")}</h2></div><b>₹{order.total.toFixed(0)}</b></div>
            <p className="order-address">{order.delivery_address} · {new Date(order.created_at).toLocaleString()}</p>
            <ul>{order.items.map((item, index) => <li key={`${item.item_name}-${index}`}>{item.quantity} × {item.item_name}<span>₹{(item.unit_price * item.quantity).toFixed(0)}</span></li>)}</ul>
            <ol className="status-history">{order.status_history.map((event, index) => <li key={`${event.status}-${index}`}><b>{event.status.replaceAll("_", " ")}</b><span>{event.note || event.actor} · {new Date(event.created_at).toLocaleString()}</span></li>)}</ol>
            <div className="order-actions">
              {["received", "confirmed"].includes(order.status) && <button className="app-secondary-button" onClick={() => void orderAction(order.id, "cancel")}>Cancel order</button>}
              {["received", "confirmed", "preparing", "out_for_delivery"].includes(order.status) && <button className="app-secondary-button" onClick={() => void orderAction(order.id, "simulate")}>Advance demo status</button>}
            </div>
          </article>
        ))}
      </div>
      {!orders.length && !error ? <div className="app-panel">Your next little joy will show up here.</div> : null}
    </AppShell>
  );
}
