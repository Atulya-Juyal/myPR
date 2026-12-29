"use client";

import { useEffect, useRef } from "react";
import { useTheme } from "@/components/ThemeProvider";

type LineKind = "ctx" | "del" | "add" | "gap";

interface DiffToken {
  col: number;
  len: number;
  density: number; // 0..1 brightness/glyph weight
}

interface DiffRow {
  lineNo: number;
  kind: LineKind;
  tokens: DiffToken[];
  hasHotspot: boolean;
}

interface Spark {
  x: number;
  y: number;
  vx: number;
  vy: number;
  life: number;
  maxLife: number;
  ch: string;
}

interface ScannerPalette {
  bg: string;
  vignetteInner: string;
  vignetteOuter: string;
  chromeBg: string;
  barBg: string;
  borderOuter: string;
  borderDivider: string;
  borderSide: string;
  corner: string;
  title: string;
  dotRed: string;
  dotAmber: string;
  dotGreen: string;
  bracket: string;
  progEmpty: string;
  progFill: string;
  gutterNormal: string;
  gutterDel: string;
  gutterAdd: string;
  gutterScan: string;
  markerDel: string;
  markerDelScan: string;
  markerAdd: string;
  markerAddScan: string;
  markerScan: string;
  pipeNormal: string;
  pipeScan: string;
  dotFieldRgb: string;
  delRowRgb: string;
  addRowRgb: string;
  scanTrailRgb: string;
  scanCoreBg: string;
  ctxTokenRgb: [number, number, number];
  delTokenRgb: [number, number, number];
  delHotRgb: [number, number, number];
  addTokenRgb: [number, number, number];
  tagDel: string;
  tagAdd: string;
  hotspotIdle: string;
  sparkAddRgb: string;
  sparkDelRgb: string;
  isLight: boolean;
}

const DARK_PALETTE: ScannerPalette = {
  bg: "#0b1016",
  vignetteInner: "rgba(29, 52, 78, 0.20)",
  vignetteOuter: "rgba(7, 10, 14, 0.0)",
  chromeBg: "#0e151d",
  barBg: "#0b1016",
  borderOuter: "#4c6175",
  borderDivider: "#324252",
  borderSide: "#3b4e61",
  corner: "#7d97b0",
  title: "#9cb4cc",
  dotRed: "#ea666b",
  dotAmber: "#e2a54b",
  dotGreen: "#4fc494",
  bracket: "#60778f",
  progEmpty: "#344454",
  progFill: "#4fc494",
  gutterNormal: "#475869",
  gutterDel: "#ea666b",
  gutterAdd: "#4fc494",
  gutterScan: "#a8c9eb",
  markerDel: "#ea666b",
  markerDelScan: "#ffb0b3",
  markerAdd: "#4fc494",
  markerAddScan: "#a8f5d3",
  markerScan: "#99c4f0",
  pipeNormal: "#283542",
  pipeScan: "#7ca7d4",
  dotFieldRgb: "110, 138, 166",
  delRowRgb: "220, 56, 64",
  addRowRgb: "47, 198, 138",
  scanTrailRgb: "115, 168, 224",
  scanCoreBg: "rgba(182, 218, 255, 0.11)",
  ctxTokenRgb: [86, 112, 138],
  delTokenRgb: [232, 94, 100],
  delHotRgb: [248, 152, 156],
  addTokenRgb: [74, 204, 150],
  tagDel: "#ff969b",
  tagAdd: "#7af0be",
  hotspotIdle: "rgba(234, 102, 107, 0.75)",
  sparkAddRgb: "79, 212, 148",
  sparkDelRgb: "238, 92, 98",
  isLight: false,
};

const LIGHT_PALETTE: ScannerPalette = {
  bg: "#f2f4f2",
  vignetteInner: "rgba(255, 255, 255, 0.65)",
  vignetteOuter: "rgba(238, 240, 238, 0.0)",
  chromeBg: "#e6e9e7",
  barBg: "#eef0ee",
  borderOuter: "#737e86",
  borderDivider: "#aeb6bc",
  borderSide: "#9aa3aa",
  corner: "#232a2f",
  title: "#30383e",
  dotRed: "#b91c22",
  dotAmber: "#945208",
  dotGreen: "#0f6e4b",
  bracket: "#525d66",
  progEmpty: "#bfc5c9",
  progFill: "#0f6e4b",
  gutterNormal: "#6a757f",
  gutterDel: "#b91c22",
  gutterAdd: "#0f6e4b",
  gutterScan: "#1d4e82",
  markerDel: "#b91c22",
  markerDelScan: "#7a0e12",
  markerAdd: "#0f6e4b",
  markerAddScan: "#084730",
  markerScan: "#1d4e82",
  pipeNormal: "#c4cacf",
  pipeScan: "#1d4e82",
  dotFieldRgb: "82, 93, 102",
  delRowRgb: "185, 28, 34",
  addRowRgb: "15, 110, 75",
  scanTrailRgb: "29, 78, 130",
  scanCoreBg: "rgba(29, 78, 130, 0.12)",
  ctxTokenRgb: [82, 93, 102],
  delTokenRgb: [185, 28, 34],
  delHotRgb: [130, 14, 19],
  addTokenRgb: [15, 110, 75],
  tagDel: "#8c161b",
  tagAdd: "#0b4f36",
  hotspotIdle: "rgba(185, 28, 34, 0.80)",
  sparkAddRgb: "15, 110, 75",
  sparkDelRgb: "185, 28, 34",
  isLight: true,
};

function mulberry32(seed: number) {
  let a = seed >>> 0;
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const COLS = 92;
const ROWS = 30;
const INNER_TOP = 3;
const INNER_BOTTOM = ROWS - 1;
const GUTTER_END = 8;
const CODE_START = 10;
const CODE_END = COLS - 2;

const RAMP_SOFT = " .,:;-=+*#";
const RAMP_BOLD = " .:-=+*#%@";

function buildDiffStream(totalRows: number): DiffRow[] {
  const rand = mulberry32(42184);
  const rows: DiffRow[] = [];
  let indent = 0;
  let remainingBlock = 0;
  let blockKind: LineKind = "ctx";

  for (let i = 0; i < totalRows; i++) {
    if (remainingBlock <= 0) {
      const roll = rand();
      if (roll < 0.1) {
        blockKind = "gap";
        remainingBlock = 1;
      } else if (roll < 0.34) {
        blockKind = "del";
        remainingBlock = 2 + Math.floor(rand() * 3);
      } else if (blockKind === "del") {
        blockKind = "add";
        remainingBlock = 2 + Math.floor(rand() * 3);
      } else if (roll < 0.48) {
        blockKind = "add";
        remainingBlock = 1 + Math.floor(rand() * 3);
      } else {
        blockKind = "ctx";
        remainingBlock = 3 + Math.floor(rand() * 5);
      }
    }
    remainingBlock -= 1;

    if (blockKind === "gap") {
      rows.push({ lineNo: i + 1, kind: "gap", tokens: [], hasHotspot: false });
      indent = Math.max(0, Math.min(2, Math.floor(rand() * 2)));
      continue;
    }

    if (rand() < 0.25) indent = Math.min(5, indent + 1);
    else if (rand() < 0.3) indent = Math.max(0, indent - 1);

    const tokens: DiffToken[] = [];
    let col = CODE_START + indent * 3;
    const maxCol = CODE_END - Math.floor(rand() * 22);
    const tokCount = 2 + Math.floor(rand() * 5);

    for (let t = 0; t < tokCount && col < maxCol - 3; t++) {
      const len = 3 + Math.floor(rand() * 11);
      const clampedLen = Math.min(len, maxCol - col);
      const density =
        blockKind === "ctx" ? 0.35 + rand() * 0.42 : 0.62 + rand() * 0.36;
      tokens.push({ col, len: clampedLen, density });
      col += clampedLen + 1 + Math.floor(rand() * 2);
    }

    rows.push({
      lineNo: i + 1,
      kind: blockKind,
      tokens,
      hasHotspot: blockKind === "del" && rand() < 0.68,
    });
  }
  return rows;
}

const STREAM = buildDiffStream(96);

function spawnSpark(): Spark {
  const isEmerald = Math.random() > 0.45;
  return {
    x: 0.14 + Math.random() * 0.8,
    y: 0.15 + Math.random() * 0.72,
    vx: (Math.random() - 0.5) * 0.015,
    vy: isEmerald ? -0.018 - Math.random() * 0.02 : 0.012 + Math.random() * 0.014,
    life: Math.random() * 1.4,
    maxLife: 1.2 + Math.random() * 1.4,
    ch: isEmerald ? "+" : "·",
  };
}

export function AsciiDiffSheets() {
  const { theme } = useTheme();
  const isDark = theme === "dark";
  const paletteRef = useRef<ScannerPalette>(isDark ? DARK_PALETTE : LIGHT_PALETTE);
  const redrawRef = useRef<(() => void) | null>(null);
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  // Swap palette ref in place without tearing down the running rAF loop
  useEffect(() => {
    paletteRef.current = isDark ? DARK_PALETTE : LIGHT_PALETTE;
    redrawRef.current?.();
  }, [isDark]);

  useEffect(() => {
    const wrap = wrapRef.current;
    const canvas = canvasRef.current;
    if (!wrap || !canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let disposed = false;
    let width = 0;
    let height = 0;
    let dpr = 1;
    let cellW = 7;
    let cellH = 11;
    let fontSize = 10;
    let fontFamily = '"JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace';

    let inView = true;
    let rafId: number | null = null;
    let lastDraw = 0;
    let startTime = performance.now();
    let pointerX = -1;
    let pointerY = -1;

    const sparks: Spark[] = Array.from({ length: 18 }, () => spawnSpark());

    const resolveFont = () => {
      const computed = getComputedStyle(document.documentElement)
        .getPropertyValue("--font-jetbrains-mono")
        .trim();
      if (computed) {
        fontFamily = `${computed}, ui-monospace, SFMono-Regular, Menlo, Consolas, monospace`;
      }
    };

    const resize = () => {
      const rect = wrap.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return;
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = rect.width;
      height = rect.height;
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;

      cellW = width / COLS;
      cellH = height / ROWS;
      fontSize = Math.max(4.8, Math.min(cellH * 0.92, cellW * 1.56));
    };

    const drawCellBg = (col: number, row: number, spanCols: number, color: string) => {
      ctx.fillStyle = color;
      ctx.fillRect(col * cellW, row * cellH, spanCols * cellW + 0.5, cellH + 0.5);
    };

    const drawGlyph = (col: number, row: number, ch: string, color: string) => {
      ctx.fillStyle = color;
      ctx.fillText(ch, (col + 0.5) * cellW, (row + 0.5) * cellH);
    };

    const drawTextRun = (startCol: number, row: number, text: string, color: string) => {
      for (let i = 0; i < text.length; i++) {
        const ch = text[i]!;
        if (ch !== " ") drawGlyph(startCol + i, row, ch, color);
      }
    };

    const drawFrame = (elapsedSec: number) => {
      if (disposed || width <= 0 || height <= 0) return;
      const pal = paletteRef.current;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      ctx.fillStyle = pal.bg;
      ctx.fillRect(0, 0, width, height);

      const bgGlow = ctx.createRadialGradient(
        width * 0.52,
        height * 0.48,
        width * 0.08,
        width * 0.52,
        height * 0.48,
        width * 0.68,
      );
      bgGlow.addColorStop(0, pal.vignetteInner);
      bgGlow.addColorStop(1, pal.vignetteOuter);
      ctx.fillStyle = bgGlow;
      ctx.fillRect(0, 0, width, height);

      ctx.font = `600 ${fontSize.toFixed(2)}px ${fontFamily}`;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";

      const innerRows = INNER_BOTTOM - INNER_TOP;
      const safeElapsed = Math.max(0, elapsedSec);
      const scrollOffset = safeElapsed * 1.15;
      const baseRowIdx = Math.floor(scrollOffset);
      const scanPos = INNER_TOP + ((safeElapsed * 6.8) % (innerRows + 4)) - 1.5;

      const hasPointer = pointerX >= 0 && pointerY >= 0;
      const pointerRow = hasPointer ? pointerY / cellH : -99;
      const pointerCol = hasPointer ? pointerX / cellW : -99;

      for (let r = INNER_TOP; r < INNER_BOTTOM; r++) {
        const streamIdx =
          (((baseRowIdx + (r - INNER_TOP)) % STREAM.length) + STREAM.length) % STREAM.length;
        const rowData = STREAM[streamIdx]!;
        const distToScan = r - scanPos;
        const inScanCore = Math.abs(distToScan) < 0.7;
        const scanTrail = distToScan < 0 && distToScan > -5.5 ? 1 + distToScan / 5.5 : 0;
        const scanGlow = inScanCore ? 1 : scanTrail * 0.62;

        const ptrRowDist = Math.abs(r - pointerRow);
        const ptrBoost = hasPointer && ptrRowDist < 3 ? (1 - ptrRowDist / 3) * 0.42 : 0;

        if (rowData.kind === "del") {
          const base = pal.isLight ? 0.1 : 0.16;
          const alpha = base + scanGlow * (pal.isLight ? 0.12 : 0.22) + ptrBoost * 0.1;
          drawCellBg(1, r, COLS - 2, `rgba(${pal.delRowRgb}, ${alpha.toFixed(3)})`);
        } else if (rowData.kind === "add") {
          const base = pal.isLight ? 0.1 : 0.14;
          const alpha = base + scanGlow * (pal.isLight ? 0.12 : 0.2) + ptrBoost * 0.1;
          drawCellBg(1, r, COLS - 2, `rgba(${pal.addRowRgb}, ${alpha.toFixed(3)})`);
        } else if (scanGlow > 0.08) {
          drawCellBg(
            1,
            r,
            COLS - 2,
            `rgba(${pal.scanTrailRgb}, ${(scanGlow * (pal.isLight ? 0.08 : 0.12)).toFixed(3)})`,
          );
        }

        if (inScanCore) {
          drawCellBg(1, r, COLS - 2, pal.scanCoreBg);
        }

        const numStr = String((rowData.lineNo % 99) + 1).padStart(2, "0");
        const gutterColor =
          rowData.kind === "del"
            ? pal.gutterDel
            : rowData.kind === "add"
              ? pal.gutterAdd
              : inScanCore
                ? pal.gutterScan
                : pal.gutterNormal;
        drawTextRun(2, r, numStr, gutterColor);

        if (rowData.kind === "del") {
          drawGlyph(6, r, "-", inScanCore ? pal.markerDelScan : pal.markerDel);
        } else if (rowData.kind === "add") {
          drawGlyph(6, r, "+", inScanCore ? pal.markerAddScan : pal.markerAdd);
        } else if (inScanCore) {
          drawGlyph(6, r, ">", pal.markerScan);
        }

        drawGlyph(GUTTER_END, r, "|", inScanCore ? pal.pipeScan : pal.pipeNormal);

        for (let c = CODE_START; c < CODE_END; c += 2) {
          if ((c * 7 + r * 11 + baseRowIdx) % 13 === 0) {
            const bgAlpha = (pal.isLight ? 0.22 : 0.14) + scanGlow * 0.22;
            drawGlyph(c, r, "·", `rgba(${pal.dotFieldRgb}, ${bgAlpha.toFixed(2)})`);
          }
        }

        for (const tok of rowData.tokens) {
          for (let j = 0; j < tok.len; j++) {
            const col = tok.col + j;
            if (col >= CODE_END) break;

            const ptrColDist = hasPointer
              ? Math.hypot(col - pointerCol, (r - pointerRow) * 1.6)
              : 99;
            const localPtr = ptrColDist < 12 ? (1 - ptrColDist / 12) * 0.48 : 0;

            const edgeShade = j === 0 || j === tok.len - 1 ? 0.72 : 1.0;
            const energy = Math.min(1, tok.density * edgeShade + scanGlow * 0.42 + localPtr);
            const ramp = rowData.kind === "ctx" ? RAMP_SOFT : RAMP_BOLD;
            const glyphIdx = Math.min(
              ramp.length - 1,
              Math.max(1, Math.floor(energy * (ramp.length - 1))),
            );
            let ch = ramp[glyphIdx]!;

            const isHot = rowData.hasHotspot && j < 3 && tok === rowData.tokens[0];
            if (isHot && scanGlow > 0.35) {
              ch = j === 1 ? "#" : "=";
            }

            let [cr, cg, cb] = pal.ctxTokenRgb;
            if (rowData.kind === "del") {
              [cr, cg, cb] = isHot ? pal.delHotRgb : pal.delTokenRgb;
            } else if (rowData.kind === "add") {
              [cr, cg, cb] = pal.addTokenRgb;
            }

            if (pal.isLight) {
              const alpha = Math.min(1, 0.55 + energy * 0.45);
              if (rowData.kind === "del" || rowData.kind === "add") {
                drawCellBg(
                  col,
                  r,
                  1,
                  `rgba(${cr},${cg},${cb},${(0.08 + scanGlow * 0.1).toFixed(2)})`,
                );
              }
              drawGlyph(col, r, ch, `rgba(${cr},${cg},${cb},${alpha.toFixed(2)})`);
            } else {
              const boost = 0.78 + energy * 0.56;
              const rr = Math.min(255, Math.round(cr * boost));
              const gg = Math.min(255, Math.round(cg * boost));
              const bb = Math.min(255, Math.round(cb * boost));
              if (rowData.kind === "del" || rowData.kind === "add") {
                drawCellBg(
                  col,
                  r,
                  1,
                  `rgba(${rr},${gg},${bb},${(0.18 + scanGlow * 0.16).toFixed(2)})`,
                );
              }
              drawGlyph(col, r, ch, `rgb(${rr},${gg},${bb})`);
            }
          }
        }

        if (inScanCore && rowData.kind === "del") {
          drawTextRun(COLS - 8, r, "[!]", pal.tagDel);
        } else if (inScanCore && rowData.kind === "add") {
          drawTextRun(COLS - 8, r, "[+]", pal.tagAdd);
        } else if (rowData.hasHotspot && r % 2 === 0) {
          drawGlyph(COLS - 4, r, "!", pal.hotspotIdle);
        }
      }

      for (const s of sparks) {
        const t = s.life / s.maxLife;
        const alpha = Math.sin(t * Math.PI) * (pal.isLight ? 0.55 : 0.72);
        if (alpha <= 0.04) continue;
        const sparkColor = s.ch === "+" ? pal.sparkAddRgb : pal.sparkDelRgb;
        ctx.fillStyle = `rgba(${sparkColor},${alpha.toFixed(2)})`;
        ctx.fillText(s.ch, s.x * width, s.y * height);
      }

      // Flush ASCII Window Chrome (spans full cell edges 0..COLS-1, 0..ROWS-1)
      drawCellBg(0, 0, COLS, pal.chromeBg);
      drawCellBg(0, 1, COLS, pal.chromeBg);
      drawCellBg(0, 2, COLS, pal.barBg);
      drawCellBg(0, INNER_BOTTOM, COLS, pal.chromeBg);

      for (let c = 1; c < COLS - 1; c++) {
        drawGlyph(c, 0, "-", pal.borderOuter);
        drawGlyph(c, 2, "=", pal.borderDivider);
        drawGlyph(c, INNER_BOTTOM, "-", pal.borderOuter);
      }
      for (let r = 1; r < INNER_BOTTOM; r++) {
        drawGlyph(0, r, "|", pal.borderSide);
        drawGlyph(COLS - 1, r, "|", pal.borderSide);
      }
      drawGlyph(0, 0, "+", pal.corner);
      drawGlyph(COLS - 1, 0, "+", pal.corner);
      drawGlyph(0, 2, "+", pal.corner);
      drawGlyph(COLS - 1, 2, "+", pal.corner);
      drawGlyph(0, INNER_BOTTOM, "+", pal.corner);
      drawGlyph(COLS - 1, INNER_BOTTOM, "+", pal.corner);

      drawGlyph(3, 1, "●", pal.dotRed);
      drawGlyph(5, 1, "●", pal.dotAmber);
      drawGlyph(7, 1, "●", pal.dotGreen);

      drawTextRun(11, 1, "PR-DIFF // SCAN", pal.title);
      const progressBars = Math.round(((scanPos - INNER_TOP + 1.5) / (innerRows + 4)) * 12);
      const clampedProg = Math.max(1, Math.min(12, progressBars));
      for (let p = 0; p < 12; p++) {
        drawGlyph(
          COLS - 15 + p,
          1,
          p < clampedProg ? "#" : "-",
          p < clampedProg ? pal.progFill : pal.progEmpty,
        );
      }
      drawGlyph(COLS - 17, 1, "[", pal.bracket);
      drawGlyph(COLS - 2, 1, "]", pal.bracket);
    };

    const stopLoop = () => {
      if (rafId !== null) {
        window.cancelAnimationFrame(rafId);
        rafId = null;
      }
    };

    const tick = (now: number) => {
      if (disposed || document.hidden || !inView) {
        rafId = null;
        return;
      }
      if (now - lastDraw >= 44) {
        const dt = lastDraw === 0 ? 0.044 : Math.min(0.1, (now - lastDraw) / 1000);
        lastDraw = now;
        for (let i = 0; i < sparks.length; i++) {
          const s = sparks[i]!;
          s.life += dt;
          s.x += s.vx * dt;
          s.y += s.vy * dt;
          if (s.life >= s.maxLife || s.x < 0.05 || s.x > 0.95 || s.y < 0.1 || s.y > 0.92) {
            sparks[i] = spawnSpark();
          }
        }
        drawFrame(Math.max(0, (now - startTime) / 1000));
      }
      rafId = window.requestAnimationFrame(tick);
    };

    const startLoop = () => {
      if (disposed || rafId !== null || document.hidden || !inView) return;
      startTime = performance.now();
      lastDraw = 0;
      rafId = window.requestAnimationFrame(tick);
    };

    redrawRef.current = () => {
      if (!disposed) drawFrame(Math.max(0, (performance.now() - startTime) / 1000));
    };

    const init = () => {
      if (disposed) return;
      resolveFont();
      resize();
      drawFrame(0);
      startLoop();
    };

    if (document.fonts && typeof document.fonts.ready !== "undefined") {
      void document.fonts.ready.then(() => {
        if (!disposed) init();
      });
    } else {
      init();
    }

    const resizeObserver =
      typeof ResizeObserver !== "undefined"
        ? new ResizeObserver(() => {
            if (disposed) return;
            resize();
            drawFrame(Math.max(0, (performance.now() - startTime) / 1000));
          })
        : null;
    resizeObserver?.observe(wrap);

    const viewObserver =
      typeof IntersectionObserver !== "undefined"
        ? new IntersectionObserver(([entry]) => {
            if (disposed) return;
            inView = Boolean(entry?.isIntersecting);
            if (!inView) stopLoop();
            else startLoop();
          })
        : null;
    viewObserver?.observe(wrap);

    const onVisibility = () => {
      if (disposed) return;
      if (document.hidden) stopLoop();
      else startLoop();
    };

    const onPointerMove = (e: PointerEvent) => {
      if (disposed) return;
      const rect = wrap.getBoundingClientRect();
      pointerX = e.clientX - rect.left;
      pointerY = e.clientY - rect.top;
    };

    const onPointerLeave = () => {
      if (disposed) return;
      pointerX = -1;
      pointerY = -1;
    };

    wrap.addEventListener("pointermove", onPointerMove);
    wrap.addEventListener("pointerleave", onPointerLeave);
    document.addEventListener("visibilitychange", onVisibility);

    return () => {
      disposed = true;
      redrawRef.current = null;
      stopLoop();
      resizeObserver?.disconnect();
      viewObserver?.disconnect();
      wrap.removeEventListener("pointermove", onPointerMove);
      wrap.removeEventListener("pointerleave", onPointerLeave);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, []);

  return (
    <div
      ref={wrapRef}
      role="img"
      aria-label="Animated colored ASCII diff scanner window streaming stylized redline deletions, emerald suggested patches, and a sweeping horizontal optical scan beam."
      className="relative aspect-[16/9] h-full w-full overflow-hidden bg-canvas lg:aspect-auto lg:min-h-[340px]"
    >
      <canvas ref={canvasRef} className="block h-full w-full" aria-hidden="true" />
    </div>
  );
}
