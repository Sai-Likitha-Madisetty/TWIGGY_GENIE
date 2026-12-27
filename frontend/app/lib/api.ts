export const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = typeof window === "undefined" ? "" : localStorage.getItem("twiggy_token") || "";
  const response = await fetch(`${API}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...init.headers,
    },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed (${response.status})`);
  }
  return response.json();
}

export type ConversationTurn = {
  role: "user" | "assistant";
  content: string;
  suggested_item_ids?: string[];
};

export type AssistantReply = {
  reply: string;
  suggestions: MenuItem[];
  suggested_item_ids: string[];
  suggested_quantity: number;
  replace_menu_item_id: string | null;
};

export async function streamAssistant(
  message: string,
  profile: Pick<Profile, "city" | "diet" | "allergens" | "budget">,
  onToken: (token: string) => void,
  conversation: ConversationTurn[] = [],
): Promise<AssistantReply> {
  const token = typeof window === "undefined" ? "" : localStorage.getItem("twiggy_token") || "";
  const response = await fetch(`${API}/api/assistant/chat/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ message, profile, conversation }),
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed (${response.status})`);
  }
  if (!response.body) throw new Error("The assistant stream is unavailable.");

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let result: AssistantReply | null = null;
  while (true) {
    const { done, value } = await reader.read();
    buffer += decoder.decode(value, { stream: !done });
    let boundary = buffer.indexOf("\n\n");
    while (boundary >= 0) {
      const block = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      const event = block.match(/^event:\s*(.+)$/m)?.[1];
      const data = block.match(/^data:\s*(.+)$/m)?.[1];
      if (event && data) {
        const payload = JSON.parse(data);
        if (event === "token" && typeof payload.token === "string") onToken(payload.token);
        if (event === "done") result = payload as AssistantReply;
        if (event === "error") throw new Error(payload.detail || "Assistant response failed.");
      }
      boundary = buffer.indexOf("\n\n");
    }
    if (done) break;
  }
  if (!result) throw new Error("The assistant stream ended before a response was complete.");
  return result;
}

export type Profile = {
  id: number;
  name: string;
  email: string;
  delivery_address?: string | null;
  city: string | null;
  diet: string | null;
  budget?: number | null;
  allergens: string[];
};

export type MenuItem = {
  id: string;
  restaurant_id: string;
  restaurant_name: string;
  restaurant_rating?: number;
  city?: string;
  category?: string;
  cuisine?: string;
  name: string;
  price: number;
  description: string;
  veg_type: string;
  image_url?: string;
};

export type Order = {
  id: number;
  status: string;
  total: number;
  delivery_address: string;
  created_at: string;
  items: { item_name: string; unit_price: number; quantity: number }[];
  status_history: { status: string; note: string; actor: string; created_at: string }[];
};
