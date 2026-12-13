import "@testing-library/jest-dom/vitest";

import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

// jsdom kennt diese Teile des Browsers nicht, die Bausteine des ui-kit fragen danach
class Beobachter {
  observe() {}
  unobserve() {}
  disconnect() {}
}
vi.stubGlobal("ResizeObserver", Beobachter);
vi.stubGlobal("IntersectionObserver", Beobachter);
if (!window.matchMedia) {
  window.matchMedia = (abfrage: string) =>
    ({
      matches: false,
      media: abfrage,
      onchange: null,
      addEventListener() {},
      removeEventListener() {},
      addListener() {},
      removeListener() {},
      dispatchEvent: () => false,
    }) as MediaQueryList;
}

afterEach(() => {
  cleanup();
  sessionStorage.clear();
  vi.unstubAllGlobals();
  vi.stubGlobal("ResizeObserver", Beobachter);
  vi.stubGlobal("IntersectionObserver", Beobachter);
});
