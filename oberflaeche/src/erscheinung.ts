// Hell und dunkel, Farben der Diagramme, Schriftgrösse und Kontrast: die Speicher des ui-kit
// mit eigenen Schlüsseln, damit sich zwei Anwendungen im selben Browser nicht stören.
import {
  createContrastStore,
  createFixedPalette,
  createTextSizeStore,
  createThemeStore,
} from "@eifi1/ui-kit";

export const THEMA = "pruefdaten-thema";
export const SCHRIFT = "pruefdaten-schrift";
export const KONTRAST = "pruefdaten-kontrast";

export const { useTheme, useApplyTheme } = createThemeStore(THEMA);
export const { applyPalette, useApplyPalette, useChartHex, useHeatStops } = createFixedPalette(useTheme);
export const { useApplyTextSize } = createTextSizeStore(SCHRIFT);
export const { useApplyContrast } = createContrastStore(KONTRAST);
