import AppShell from "../components/AppShell";

const tools = [
  ["search_restaurants", "Find open restaurants by city or cuisine."],
  ["get_menu", "Read available dishes and dietary details for a restaurant."],
  ["add_to_cart", "Add a dish to the authenticated user’s cart."],
  ["view_cart", "Review cart lines and server-calculated subtotal."],
  ["preview_order", "Review a cart or explicitly re-confirm an order above ₹2,000."],
  ["place_order", "Place an unchanged cart; high-value orders also need the secondary token."],
  ["track_order", "Read an owned order and its status history."],
  ["cancel_order", "Cancel an owned order before kitchen preparation begins."],
];

export default function McpDocsPage() {
  return (
    <AppShell eyebrow="FOR MCP CLIENTS" title="Twiggy Genie MCP." description="A protected Streamable HTTP endpoint for restaurant discovery and customer-owned commerce.">
      <section className="app-panel docs-panel">
        <div className="docs-callout"><b>Endpoint</b><code>http://localhost:8000/mcp</code><span>Transport: MCP Streamable HTTP · JSON responses · Bearer token authentication</span></div>
        <h2>Authentication</h2>
        <p>Register or sign in through the REST API, then send its signed access token as <code>Authorization: Bearer &lt;token&gt;</code>. The endpoint verifies the token and resolves its user before allowing cart or order access. Never share a customer token with an untrusted MCP client.</p>
        <h2>Available tools</h2>
        <ul className="tool-list">{tools.map(([name, summary]) => <li key={name}><code>{name}</code><span>{summary}</span></li>)}</ul>
        <h2>Explicit order confirmation</h2>
        <p>Call <code>preview_order</code> to create a 10-minute confirmation bound to that customer, exact cart contents, item prices and delivery address. For totals above ₹2,000, show the total to the customer and make a second <code>preview_order</code> call with the returned <code>confirmation_id</code> and <code>reconfirm: true</code>. Pass its one-use <code>secondary_confirmation_token</code> to <code>place_order</code>. Changing the cart, expiry, reuse or using another customer’s confirmation is rejected by the server.</p>
        <h2>Evaluation profiles</h2>
        <p><code>POST /api/eval/token</code> creates a fresh isolated user from diet, allergens, city and budget fields. Its returned bearer token works for both REST and MCP.</p>
        <h2>Local setup</h2>
        <pre><code>{`cd backend\npython -m alembic upgrade head\npython -m app.seed\nuvicorn app.main:app --reload`}</code></pre>
        <p>Only the eight listed tools are registered. No payment processing or card data is handled by this demo.</p>
      </section>
    </AppShell>
  );
}
