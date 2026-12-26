"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import AppShell from "../components/AppShell";
import FoodPhoto from "../components/FoodPhoto";
import { api } from "../lib/api";

type Restaurant = {
  id: string; name: string; city: string; cuisine: string; description: string;
  rating: number; open_hours: string; is_open: boolean; price_band: number;
};

export default function RestaurantsPage() {
  const router = useRouter();
  const [items, setItems] = useState<Restaurant[]>([]);
  const [city, setCity] = useState("");
  const [cuisine, setCuisine] = useState("");
  const [minRating, setMinRating] = useState("0");
  const [openNow, setOpenNow] = useState(true);
  const [selectedRestaurantId, setSelectedRestaurantId] = useState("");
  const [error, setError] = useState("");

  const loadRestaurants = useCallback(async () => {
    try {
      setError("");
      setItems(await api<Restaurant[]>("/api/restaurants?open_only=false"));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load restaurants.");
    }
  }, []);

  useEffect(() => { void loadRestaurants(); }, [loadRestaurants]);

  const cities = useMemo(() => [...new Set(items.map((item) => item.city))].sort(), [items]);
  const cuisines = useMemo(() => [...new Set(items.map((item) => item.cuisine))].sort(), [items]);
  const visibleRestaurants = useMemo(
    () => items
      .filter((item) => (!city || item.city === city)
        && (!cuisine || item.cuisine === cuisine)
        && item.rating >= Number(minRating)
        && (!openNow || item.is_open))
      .sort((left, right) => right.rating - left.rating || left.name.localeCompare(right.name)),
    [city, cuisine, items, minRating, openNow],
  );
  const selectedRestaurant = visibleRestaurants.find((item) => item.id === selectedRestaurantId);
  const menuPath = (restaurant: Restaurant) =>
    `/?restaurant=${encodeURIComponent(restaurant.id)}${restaurant.is_open ? "" : "&open_now=false"}#menu`;

  return (
    <AppShell eyebrow="MEET THE KITCHENS" title="Good things, nearby." description="Compare kitchen ratings first, then explore the menu that feels right.">
      <div className="app-toolbar restaurant-filter-bar">
        <label>City
          <select value={city} onChange={(event) => { setCity(event.target.value); setSelectedRestaurantId(""); }}>
            <option value="">All cities</option>{cities.map((name) => <option key={name}>{name}</option>)}
          </select>
        </label>
        <label>Minimum rating
          <select value={minRating} onChange={(event) => { setMinRating(event.target.value); setSelectedRestaurantId(""); }}>
            <option value="0">Any rating</option><option value="4">4.0+</option><option value="4.3">4.3+</option><option value="4.5">4.5+</option>
          </select>
        </label>
        <label>Cuisine
          <select value={cuisine} onChange={(event) => { setCuisine(event.target.value); setSelectedRestaurantId(""); }}>
            <option value="">All cuisines</option>{cuisines.map((name) => <option key={name}>{name}</option>)}
          </select>
        </label>
        <label>Restaurant
          <select value={selectedRestaurantId} onChange={(event) => setSelectedRestaurantId(event.target.value)}>
            <option value="">Choose a kitchen</option>
            {visibleRestaurants.map((item) => <option value={item.id} key={item.id}>{item.name} · ★ {item.rating.toFixed(1)}</option>)}
          </select>
        </label>
        <label className="restaurant-open-toggle"><input type="checkbox" checked={openNow} onChange={(event) => { setOpenNow(event.target.checked); setSelectedRestaurantId(""); }} /> Open now</label>
        <button className="button button-dark" type="button" disabled={!selectedRestaurant} onClick={() => selectedRestaurant && router.push(menuPath(selectedRestaurant))}>
          Browse selected menu
        </button>
      </div>
      {error && <p className="app-error" role="alert">{error}</p>}
      <div className="restaurant-grid">
        {visibleRestaurants.map((restaurant) => (
          <article className="app-panel restaurant-card" key={restaurant.id}>
            <FoodPhoto
              name="Kitchen selection"
              category={restaurant.cuisine}
              cuisine={restaurant.cuisine}
              restaurantId={restaurant.id}
              className="restaurant-photo"
              sizes="(max-width: 560px) 90vw, (max-width: 850px) 44vw, 30vw"
            />
            <p className="eyebrow">{restaurant.city} · {restaurant.cuisine}</p>
            <h2>{restaurant.name}</h2>
            <p>{restaurant.description}</p>
            <div className="restaurant-meta">
              <span>★ {restaurant.rating.toFixed(1)}</span>
              <span>{restaurant.is_open ? "Open now" : "Closed now"} · {restaurant.open_hours}</span>
              <span>₹{"₹".repeat(Math.max(0, restaurant.price_band - 1))}</span>
            </div>
            <button className="button button-dark" type="button" onClick={() => router.push(menuPath(restaurant))}>
              Explore this menu
            </button>
          </article>
        ))}
      </div>
      {!visibleRestaurants.length && !error ? <div className="app-panel">No restaurants match those filters yet.</div> : null}
    </AppShell>
  );
}
