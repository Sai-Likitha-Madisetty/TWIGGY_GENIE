"use client";

import Image from "next/image";
import { useState } from "react";

const dishPhotos: Array<[RegExp, string]> = [
  [/chettinad chicken/, "/images/dishes/chettinad-chicken.jpg"],
  [/lemon rice/, "/images/dishes/lemon-rice.jpg"],
  [/gulab jamun/, "/images/dishes/gulab-jamun.jpg"],
  [/chocolate brownie|brownie/, "/images/dishes/desserts.jpg"],
  [/idli/, "/images/dishes/idli-sambar.jpg"],
  [/fish fry/, "/images/dishes/fish-fry.jpg"],
  [/crab masala/, "/images/dishes/crab-masala.jpg"],
  [/bhel puri|bhelpuri/, "/images/dishes/bhel-puri.jpg"],
  [/samosa/, "/images/dishes/samosa.jpg"],
  [/kathi roll|kati roll/, "/images/dishes/kathi-roll.jpg"],
  [/biryani/, "/images/dishes/biryani.jpg"],
  [/fried rice/, "/images/dishes/fried-rice.jpg"],
  [/chilli paneer|paneer chilli/, "/images/dishes/chilli-paneer.jpg"],
  [/fruit custard/, "/images/dishes/fruit-custard.jpg"],
  [/salad|bowl/, "/images/dishes/healthy.jpg"],
  [/khichdi/, "/images/dishes/khichdi.jpg"],
  [/butter chicken|chicken makhani/, "/images/dishes/butter-chicken.jpg"],
  [/chole bhature/, "/images/dishes/chole-bhature.jpg"],
  [/aloo paratha/, "/images/dishes/aloo-paratha.jpg"],
  [/dosa/, "/images/dishes/south-indian.jpg"],
];

const restaurantPhotoPools: Record<string, string[]> = {
  biryani: ["/images/dishes/biryani.jpg"],
  chinese: ["/images/dishes/fried-rice.jpg", "/images/dishes/chilli-paneer.jpg"],
  desserts: ["/images/dishes/desserts.jpg", "/images/dishes/fruit-custard.jpg"],
  healthy: ["/images/dishes/healthy.jpg", "/images/dishes/khichdi.jpg"],
  "north indian": [
    "/images/dishes/butter-chicken.jpg",
    "/images/dishes/chole-bhature.jpg",
    "/images/dishes/aloo-paratha.jpg",
  ],
  seafood: ["/images/dishes/fish-fry.jpg", "/images/dishes/crab-masala.jpg"],
  "south indian": ["/images/dishes/south-indian.jpg", "/images/dishes/idli-sambar.jpg"],
  "street food": [
    "/images/dishes/kathi-roll.jpg",
    "/images/dishes/samosa.jpg",
    "/images/dishes/bhel-puri.jpg",
  ],
};

const cropPositions = ["46% 50%", "53% 46%", "50% 56%", "58% 52%", "43% 55%", "55% 60%"];

function stableHash(value: string) {
  let hash = 0;
  for (let index = 0; index < value.length; index += 1) {
    hash = (hash * 31 + value.charCodeAt(index)) | 0;
  }
  return Math.abs(hash);
}

export function getDishImage(dishName: string, dishCuisine: string, restaurantId: string) {
  const dish = dishName
    .trim()
    .replace(/\s*\((Combo|Large|Regular|Special)\)\s*$/i, "")
    .trim()
    .toLowerCase();
  const specific = dishPhotos.find(([pattern]) => pattern.test(dish));
  if (specific) return specific[1];

  const cuisineKey = dishCuisine.trim().toLowerCase();
  const cuisine = Object.keys(restaurantPhotoPools).find((key) => cuisineKey.includes(key));
  const pool = cuisine ? restaurantPhotoPools[cuisine] : null;
  return pool?.[stableHash(`${dishName}:${restaurantId}`) % pool.length] ?? "/images/dishes/generic.jpg";
}

export default function FoodPhoto({
  name,
  category = "",
  cuisine = "",
  restaurantId = "",
  className = "",
  priority = false,
  sizes = "(max-width: 700px) 50vw, (max-width: 1100px) 33vw, 25vw",
}: {
  name: string;
  category?: string;
  cuisine?: string;
  restaurantId?: string;
  className?: string;
  priority?: boolean;
  sizes?: string;
}) {
  const [failed, setFailed] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [fallbackUnavailable, setFallbackUnavailable] = useState(false);
  const primary = getDishImage(name, cuisine || category, restaurantId);
  const fallback = "/images/dishes/generic.jpg";
  const src = failed ? fallback : primary;
  const objectPosition = cropPositions[stableHash(restaurantId || name) % cropPositions.length];

  return (
    <div className={`food-photo ${className}${fallbackUnavailable ? " photo-unavailable" : ""}`}>
      {!loaded && !fallbackUnavailable ? <span className="photo-skeleton" aria-hidden="true" /> : null}
      {!fallbackUnavailable ? (
        <Image
          src={src}
          alt={name}
          fill
          priority={priority}
          sizes={sizes}
          style={{ objectPosition }}
          className={`food-photo-image${loaded ? " is-loaded" : ""}`}
          onLoad={() => setLoaded(true)}
          onError={() => {
            if (src !== fallback) setFailed(true);
            else setFallbackUnavailable(true);
          }}
        />
      ) : null}
    </div>
  );
}
