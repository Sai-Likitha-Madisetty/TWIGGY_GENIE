"use client";

import Link from "next/link";
import { ArrowRight, Check, Eye, EyeOff } from "lucide-react";
import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { API } from "../lib/api";

const allergens = ["peanuts", "tree nuts", "dairy", "gluten", "shellfish", "soy"];

type AuthResponse = {
  access_token: string;
  user: { id: number; name: string; email: string };
};

function responseError(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const firstMessage = detail.find((item) => item && typeof item.msg === "string")?.msg;
    if (firstMessage) return firstMessage;
  }
  return "We couldn’t complete that request. Please try again.";
}

export default function AuthPage() {
  const router = useRouter();
  const [login, setLogin] = useState(true);
  const [showPassword, setShowPassword] = useState(false);
  const [selectedAllergens, setSelectedAllergens] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (new URLSearchParams(window.location.search).get("mode") === "signup") {
      setLogin(false);
    }
  }, []);

  function changeMode(nextLogin: boolean) {
    setLogin(nextLogin);
    setError("");
    setNotice("");
  }

  function toggleAllergen(allergen: string) {
    setSelectedAllergens((current) => current.includes(allergen)
      ? current.filter((item) => item !== allergen)
      : [...current, allergen]);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    setNotice("");
    const values = new FormData(event.currentTarget);
    const signup = !login;
    const payload = {
      ...(signup ? {
        name: String(values.get("name") || "").trim(),
        delivery_address: String(values.get("delivery_address") || "").trim(),
        city: String(values.get("city") || "").trim(),
        diet: values.get("diet"),
        allergens: selectedAllergens,
        budget: Number(values.get("budget")),
      } : {}),
      email: String(values.get("email") || "").trim(),
      password: values.get("password"),
    };

    try {
      const response = await fetch(`${API}/api/auth/${signup ? "register" : "login"}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const body = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(responseError(body.detail));
      const authenticated = body as AuthResponse;
      localStorage.setItem("twiggy_token", authenticated.access_token);
      localStorage.setItem("twiggy_user", JSON.stringify(authenticated.user));
      router.push("/dashboard");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "We couldn’t complete that request. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-page">
      <header className="auth-page-header">
        <Link href="/" className="auth-centered-brand" aria-label="Twiggy Genie home">
          <span className="auth-center-mark">t.</span>
          <span>twiggy<span>genie</span></span>
        </Link>
      </header>

      <section className="auth-card" aria-label={login ? "Log in" : "Sign up"}>
        <p className="auth-eyebrow">GOOD TO HAVE YOU HERE</p>
        <h1 className="auth-card-title">{login ? "Let’s get dining." : <>Your feel-good<br />starts here.</>}</h1>
        <p className="auth-intro">
          {login
            ? "Your saved preferences and good things are right where you left them."
            : "A few details help your Genie find food that feels right for you."}
        </p>

        <div className="auth-tabs" role="tablist" aria-label="Account access">
          <button type="button" role="tab" aria-selected={login} onClick={() => changeMode(true)}>
            Log in
          </button>
          <button type="button" role="tab" aria-selected={!login} onClick={() => changeMode(false)}>
            Sign up
          </button>
        </div>

        <form className={`auth-form${login ? " is-login" : " is-signup"}`} onSubmit={submit}>
            {!login && (
              <div className="auth-field-row">
                <label className="auth-field">
                  <span>Full name</span>
                  <input name="name" required maxLength={100} autoComplete="name" placeholder="Your name" />
                </label>
                <label className="auth-field">
                  <span>Email address</span>
                  <input name="email" type="email" required autoComplete="email" placeholder="you@example.com" />
                </label>
              </div>
            )}
            {login && (
              <label className="auth-field">
                <span>Email address</span>
                <input name="email" type="email" required autoComplete="email" placeholder="you@example.com" />
              </label>
            )}

            <label className="auth-field">
              <span>Password</span>
              <span className="auth-password-wrap">
                <input
                  name="password"
                  type={showPassword ? "text" : "password"}
                  required
                  minLength={8}
                  autoComplete={login ? "current-password" : "new-password"}
                  placeholder={login ? "Enter your password" : "At least 8 characters"}
                />
                <button
                  className="auth-password-toggle"
                  type="button"
                  onClick={() => setShowPassword((visible) => !visible)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  aria-pressed={showPassword}
                >
                  {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </span>
            </label>

            {login ? (
              <div className="auth-login-options">
                {notice ? <p role="status">{notice}</p> : <span />}
                <button
                  type="button"
                  onClick={() => setNotice("Password resets aren’t enabled in this demo. Please contact Twiggy Genie support.")}
                >
                  Forgot password?
                </button>
              </div>
            ) : (
              <>
                <div className="auth-field-row">
                  <label className="auth-field">
                    <span>Delivery address</span>
                    <input name="delivery_address" required minLength={5} maxLength={300} autoComplete="street-address" placeholder="Street and area" />
                  </label>
                  <label className="auth-field">
                    <span>City</span>
                    <input name="city" required maxLength={80} autoComplete="address-level2" placeholder="Bengaluru" />
                  </label>
                </div>

                <div className="auth-field-row">
                  <label className="auth-field">
                    <span>Diet preference</span>
                    <select name="diet" required defaultValue="">
                      <option value="" disabled>Choose your preference</option>
                      <option value="veg">Vegetarian</option>
                      <option value="jain">Jain</option>
                      <option value="eggetarian">Eggetarian</option>
                      <option value="nonveg">Non-vegetarian</option>
                    </select>
                  </label>
                  <label className="auth-field">
                    <span>Default budget</span>
                    <span className="auth-budget-wrap">
                      <span aria-hidden="true">₹</span>
                      <input name="budget" type="number" min="1" max="100000" step="1" defaultValue="500" required />
                    </span>
                  </label>
                </div>

                <fieldset className="auth-allergen-field">
                  <legend>Allergens to avoid <span>· Select all that apply</span></legend>
                  <div className="auth-allergen-list">
                    {allergens.map((allergen) => {
                      const selected = selectedAllergens.includes(allergen);
                      return (
                        <button
                          key={allergen}
                          type="button"
                          className={selected ? "is-selected" : ""}
                          aria-pressed={selected}
                          onClick={() => toggleAllergen(allergen)}
                        >
                          {selected && <Check size={12} aria-hidden="true" />}
                          {allergen}
                        </button>
                      );
                    })}
                  </div>
                </fieldset>
              </>
            )}

            {error && <p className="auth-error" role="alert">{error}</p>}
            <button className="auth-submit" type="submit" disabled={busy}>
              <span>{busy ? "One moment…" : login ? "Log in to Twiggy Genie" : "Create my Genie profile"}</span>
              {!busy && <ArrowRight size={17} aria-hidden="true" />}
            </button>
        </form>

        <div className="auth-legal">
          <span>By continuing, you agree to Twiggy Genie terms.</span>
          <span>TWIGGY GENIE · 2026</span>
        </div>
      </section>
    </main>
  );
}
