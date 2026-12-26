import { API } from "./api";

export type TwiggyTool =
  | "search_restaurants"
  | "get_menu"
  | "add_to_cart"
  | "view_cart"
  | "preview_order"
  | "place_order"
  | "track_order"
  | "cancel_order";

let requestId = 0;

export async function callTwiggyTool<T>(name: TwiggyTool, args: Record<string, unknown> = {}) {
  const token = typeof window === "undefined" ? "" : localStorage.getItem("twiggy_token") || "";
  if (!token) throw new Error("Sign in before using Twiggy MCP tools.");
  const response = await fetch(`${API}/mcp`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: "application/json, text/event-stream",
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      jsonrpc: "2.0",
      id: ++requestId,
      method: "tools/call",
      params: { name, arguments: args },
    }),
  });
  const body = await response.json();
  if (!response.ok) throw new Error(body.detail || `MCP request failed (${response.status})`);
  if (body.error) throw new Error(body.error.message || "MCP returned an error.");
  const result = body.result;
  const text = result?.content?.find((part: { type: string }) => part.type === "text")?.text;
  if (result?.isError || !text) throw new Error(text || `${name} did not return a result.`);
  try {
    return JSON.parse(text) as T;
  } catch (error) {
    throw new Error(`${name} returned an invalid response: ${error instanceof Error ? error.message : "unknown error"}`);
  }
}
