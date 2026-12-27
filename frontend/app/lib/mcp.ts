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
  if (result?.isError) {
    const text = result.content?.find((part: { type: string }) => part.type === "text")?.text;
    throw new Error(text || `${name} returned an error.`);
  }
  let value = result?.structuredContent;
  const text = result?.content?.find((part: { type: string }) => part.type === "text")?.text;
  if (value === undefined && text) {
    try {
      value = JSON.parse(text);
    } catch (error) {
      throw new Error(`${name} returned an invalid response: ${error instanceof Error ? error.message : "unknown error"}`);
    }
  }
  if (value === undefined) throw new Error(`${name} did not return a result.`);
  if (value && typeof value === "object" && !Array.isArray(value) && "result" in value) {
    value = value.result;
  }
  try {
    return value as T;
  } catch (error) {
    throw new Error(`${name} returned an invalid response: ${error instanceof Error ? error.message : "unknown error"}`);
  }
}
