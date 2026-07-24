// Copyright (c) 2026 Project Aegis.
// SPDX-License-Identifier: Apache-2.0

/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        aegis: {
          bg: "#0b1020",
          panel: "#121a33",
          border: "#243049",
          accent: "#3b82f6",
          ok: "#22c55e",
          warn: "#f59e0b",
          bad: "#ef4444",
        },
      },
    },
  },
  plugins: [],
};
