// Copyright (c) 2026 Project Aegis.
// SPDX-License-Identifier: Apache-2.0

import { describe, it, expect } from "vitest";
import { Api, http } from "../utils/api";

describe("API client", () => {
  it("uses a same-origin (empty) base URL by default", () => {
    expect(http.defaults.baseURL).toBeFalsy();
  });

  it("uses a 30s timeout for slow report generation", () => {
    expect(http.defaults.timeout).toBe(30_000);
  });

  it("builds the compliance report URLs correctly", () => {
    expect(Api.reports.url("pdf")).toBe("/api/reports/compliance?format=pdf");
    expect(Api.reports.url("html")).toBe("/api/reports/compliance?format=html");
  });
});
