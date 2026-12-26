"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

export default function AppShell({
  eyebrow,
  title,
  description,
  children,
}: {
  eyebrow: string;
  title: string;
  description: string;
  children: React.ReactNode;
}) {
  const [name, setName] = useState("");

  useEffect(() => {
    const raw = localStorage.getItem("twiggy_user");
    if (raw) {
      try {
        setName((JSON.parse(raw) as { name?: string }).name || "");
      } catch {
        localStorage.removeItem("twiggy_user");
      }
    }
  }, []);

  function signOut() {
    localStorage.removeItem("twiggy_token");
    localStorage.removeItem("twiggy_user");
    window.location.assign("/");
  }

  return (
    <div className="app-shell">
      <header className="app-header">
        <Link href="/" className="brand" aria-label="Twiggy Genie home">
          <span className="brand-mark">t.</span>
          <span>twiggy<span className="brand-light">genie</span></span>
        </Link>
        <nav aria-label="Main navigation">
          <Link href="/restaurants">Restaurants</Link>
          <Link href="/dashboard">Genie chat</Link>
          <Link href="/orders">Orders</Link>
          <Link href="/profile">Profile</Link>
          <Link href="/mcp">MCP guide</Link>
        </nav>
        <div className="app-account">
          {name ? <span>Hi, {name.split(" ")[0]}</span> : null}
          <Link className="app-auth-link" href="/auth">{name ? "Account" : "Sign in"}</Link>
          {name ? <button onClick={signOut}>Sign out</button> : null}
        </div>
      </header>
      <main className="app-main">
        <section className="page-heading">
          <p className="eyebrow">{eyebrow}</p>
          <h1>{title}</h1>
          <p>{description}</p>
        </section>
        {children}
      </main>
      <footer className="app-footer">
        <Link href="/">Twiggy Genie</Link>
        <span>Safe ordering over MCP · © 2026 Twiggy</span>
      </footer>
    </div>
  );
}
