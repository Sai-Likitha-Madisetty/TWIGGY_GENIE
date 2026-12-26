"use client";

import { FormEvent, useEffect, useState } from "react";
import AppShell from "../components/AppShell";
import { api, Profile } from "../lib/api";

export default function ProfilePage() {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    void api<Profile>("/api/profile").then(setProfile).catch((reason: Error) => setError(reason.message));
  }, []);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setError("");
    setMessage("");
    try {
      const saved = await api<Profile>("/api/profile", {
        method: "PATCH",
        body: JSON.stringify({
          name: form.get("name"),
          delivery_address: form.get("delivery_address") || null,
          city: form.get("city") || null,
          diet: form.get("diet") || null,
          budget: form.get("budget") ? Number(form.get("budget")) : null,
          allergens: String(form.get("allergens") || "").split(",").map((item) => item.trim()).filter(Boolean),
        }),
      });
      setProfile(saved);
      localStorage.setItem("twiggy_user", JSON.stringify({ id: saved.id, name: saved.name, email: saved.email }));
      setMessage("Your preferences are saved.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not save your profile.");
    }
  }

  return (
    <AppShell eyebrow="A LITTLE MORE YOU" title="Your profile." description="Save your address, diet, allergens and budget to personalize safe Genie recommendations.">
      {!profile && !error ? <div className="app-panel">Loading your profile…</div> : null}
      {profile && <section className="app-panel narrow-panel">
        <form className="app-form" onSubmit={save}>
          <label>Name<input name="name" defaultValue={profile.name} required maxLength={100} /></label>
          <label>Email<input value={profile.email} readOnly /></label>
          <label>Delivery address<input name="delivery_address" defaultValue={profile.delivery_address || ""} maxLength={300} placeholder="Street and area" /></label>
          <label>City<input name="city" defaultValue={profile.city || ""} maxLength={80} placeholder="Bengaluru" /></label>
          <label>Diet preference<select name="diet" defaultValue={profile.diet || ""}><option value="">No preference</option><option value="veg">Vegetarian</option><option value="jain">Jain</option><option value="eggetarian">Eggetarian</option><option value="nonveg">Non-vegetarian</option></select></label>
          <label>Allergens, comma separated<input name="allergens" defaultValue={profile.allergens.join(", ")} maxLength={300} placeholder="peanuts, gluten" /></label>
          <label>Default budget (₹)<input name="budget" type="number" min="1" max="100000" step="1" defaultValue={profile.budget || ""} placeholder="500" /></label>
          {error && <p className="app-error" role="alert">{error}</p>}
          {message && <p className="app-success" role="status">{message}</p>}
          <button className="button button-dark">Save preferences</button>
        </form>
      </section>}
    </AppShell>
  );
}
