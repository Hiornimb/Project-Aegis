// Copyright (c) 2026 Project Aegis.
// SPDX-License-Identifier: Apache-2.0

import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, within } from "@testing-library/react";

// Mock axios so the dashboard never hits the network in tests. The fake
// client routes by URL and returns properly-shaped empty payloads so every
// component mounts cleanly (e.g. PolicyEditor's policies.map()).
vi.mock("axios", () => {
  const get = vi.fn(async (url: string) => {
    let data: unknown = null;
    if (url.startsWith("/api/dashboard/workloads")) {
      data = { workloads: [], total: 0, limit: 100, offset: 0 };
    } else if (url.startsWith("/api/dashboard")) {
      data = {
        total_workloads: 0,
        governed_workloads: 0,
        compliance_score: 0,
        policy_violations: 0,
        recent_scans: [],
        top_issues: [],
        recent_violations: [],
        score_trend: [],
        top_issue_types: [],
      };
    } else if (url.startsWith("/api/policies/opa-status")) {
      data = {
        enabled: false, backend: "python", policy_path: "",
        policy_version: "", last_sync: null, last_error: null, rules_loaded: 0,
      };
    } else if (url.startsWith("/api/policies")) {
      data = [];
    } else if (url.startsWith("/api/audit/logs")) {
      data = { logs: [], chain: null };
    } else if (url.startsWith("/api/approvals")) {
      data = [];
    }
    return { data };
  });
  const fakeClient = {
    defaults: { baseURL: "", timeout: 30_000 },
    interceptors: { request: { use: () => 0 } },
    get,
    post: vi.fn(async () => ({ data: null })),
    put: vi.fn(async () => ({ data: null })),
    delete: vi.fn(async () => ({ data: null })),
  };
  return { default: { create: () => fakeClient } };
});

import App from "../App";

describe("Dashboard smoke tests", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders the Project Aegis header", async () => {
    render(<App />);
    expect(
      await screen.findByRole("heading", { name: /project aegis/i }),
    ).toBeInTheDocument();
  });

  it("renders the four primary tabs", async () => {
    render(<App />);
    const tabs = ["Overview", "Approvals", "Reports", "Settings"];
    for (const label of tabs) {
      expect(await screen.findByRole("button", { name: label })).toBeInTheDocument();
    }
  });

  it("renders the API docs + metrics footer links", async () => {
    render(<App />);
    const footer = await screen.findByText(/project aegis · week 4 dashboard/i);
    const links = within(footer.closest("footer")!).getAllByRole("link");
    const hrefs = links.map((a) => a.getAttribute("href"));
    expect(hrefs).toContain("/docs");
    expect(hrefs).toContain("/metrics");
  });
});
