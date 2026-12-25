import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { ladeNeuNachNeuemBau } from "./neuerBau";

function fehlendesTeil() {
  const ereignis = new Event("vite:preloadError", { cancelable: true });
  window.dispatchEvent(ereignis);
  return ereignis;
}

let neuLaden: ReturnType<typeof vi.fn<() => void>>;
let abmelden: () => void;

beforeEach(() => {
  sessionStorage.clear();
  vi.useFakeTimers({ toFake: ["Date"] });
  neuLaden = vi.fn<() => void>();
  abmelden = ladeNeuNachNeuemBau(neuLaden);
});

afterEach(() => {
  abmelden();
  vi.useRealTimers();
});

it("lädt neu, wenn ein Teil des alten Baus fehlt, statt den Fehler zu werfen", () => {
  const ereignis = fehlendesTeil();

  expect(neuLaden).toHaveBeenCalledOnce();
  expect(ereignis.defaultPrevented).toBe(true);
});

it("lädt nicht im Kreis, wenn das Teil auch nach dem Neuladen fehlt", () => {
  fehlendesTeil();
  vi.advanceTimersByTime(5_000);
  const zweites = fehlendesTeil();

  expect(neuLaden).toHaveBeenCalledOnce();
  expect(zweites.defaultPrevented).toBe(false);

  vi.advanceTimersByTime(10_000);
  fehlendesTeil();
  expect(neuLaden).toHaveBeenCalledTimes(2);
});
