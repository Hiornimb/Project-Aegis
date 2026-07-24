// Copyright (c) 2026 Project Aegis.
// SPDX-License-Identifier: Apache-2.0

import "@testing-library/jest-dom";

// jsdom does not implement WebSocket; provide a no-op stub so the
// usePolicySync hook can mount without throwing during component tests.
class MockWebSocket {
  static instances: MockWebSocket[] = [];
  url: string;
  onopen: ((ev: Event) => void) | null = null;
  onmessage: ((ev: MessageEvent) => void) | null = null;
  onerror: ((ev: Event) => void) | null = null;
  onclose: ((ev: CloseEvent) => void) | null = null;
  readyState = 0;
  constructor(url: string) {
    this.url = url;
    MockWebSocket.instances.push(this);
  }
  close() {
    this.readyState = 3;
  }
  send() {}
}

globalThis.WebSocket = MockWebSocket as unknown as typeof WebSocket;

// jsdom lacks matchMedia; guard components that may read it.
if (!window.matchMedia) {
  window.matchMedia = (query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: () => {},
    removeListener: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => false,
  });
}
