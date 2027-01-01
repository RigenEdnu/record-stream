(() => {
      // -----------------------------------------------------------------------
      // DotTiles Vanilla Engine (Black Glass Dot-Matrix Metric Tiles)
      // -----------------------------------------------------------------------
      const TW = 206, PAD = 19.5, TRACK_X0 = 19.5, TRACK_X1 = 187.5, TRACK_W = TRACK_X1 - TRACK_X0;
      const VIS_Y = 164.2, PITCH = 7.35, DOT_R = 3.08, VAL_X = 22.5, VAL_Y = 89.1, VAL_MAX_W = 140;
      const STEP_BASE = 168.2, STEP_MAX = 12;
      const RISE_SHAPE = [[0, 0.108, 1/6], [0.108, 0.385, 2/6], [0.385, 0.752, 3/6], [0.752, 1, 4/6]];
      const u = (n) => 'calc(' + (n / TW).toFixed(5) + ' * 100cqw)';
      const GLYPHS = {
        '0': ['.XXX.', 'X...X', 'X...X', 'X...X', 'X...X', 'X...X', '.XXX.'],
        '1': ['..X..', '.XX..', 'X.X..', '..X..', '..X..', '..X..', 'XXXXX'],
        '2': ['.XXX.', 'X...X', '....X', '..XX.', '.X...', 'X....', 'XXXXX'],
        '3': ['XXXXX', '....X', '...X.', '..XX.', '....X', 'X...X', '.XXX.'],
        '4': ['...X', '..XX', '.X.X', 'X..X', 'XXXX', '...X', '...X'],
        '5': ['XXXXX', 'X....', 'X.XX.', 'XX..X', '....X', 'X...X', '.XXX.'],
        '6': ['..XX.', '.X...', 'X....', 'X.XX.', 'XX..X', 'X...X', '.XXX.'],
        '7': ['XXXXX', '....X', '...X.', '...X.', '..X..', '.X...', '.X...'],
        '8': ['.XXX.', 'X...X', 'X...X', '.XXX.', 'X...X', 'X...X', '.XXX.'],
        '9': ['.XXX.', 'X...X', 'X..XX', '.XX.X', '....X', '...X.', '.XX..'],
        ':': ['.', '.', 'X', '.', 'X', '.', '.'],
        '.': ['.', '.', '.', '.', '.', '.', 'X'],
        '-': ['...', '...', '...', 'XXX', '...', '...', '...'],
        ' ': ['.....', '.....', '.....', '.....', '.....', '.....', '.....']
      };
      const ICON_SVG = {
        pulse: { size: 13.2, dy: -0.4, dx: 0, html: '<svg viewBox="0 0 24 24" width="100%" height="100%" style="display:block;overflow:visible"><path d="M0.8 12.4h4.4l1.7-6.6 2.9 13 2.6-10.4 1.6 5 1.5-2.4h2.6" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linejoin="round" stroke-linecap="round"/><circle cx="20.9" cy="11.6" r="2.3" fill="currentColor"/></svg>' },
        spark: { size: 13, dy: 0, dx: 0, html: '<svg viewBox="0 0 24 24" width="100%" height="100%" style="display:block;overflow:visible"><path fill="currentColor" d="M12 1.2c.9 5.9 4.9 9.9 10.8 10.8-5.9.9-9.9 4.9-10.8 10.8C11.1 16.9 7.1 12.9 1.2 12 7.1 11.1 11.1 7.1 12 1.2Z"/></svg>' },
        battery: { size: 14, dy: 0.6, dx: 0, html: '<svg viewBox="0 0 24 24" width="100%" height="100%" style="display:block;overflow:visible"><path fill="currentColor" fill-rule="evenodd" d="M7.2 5.4h9.6a5.2 5.2 0 0 1 5.2 5.2v2.8a5.2 5.2 0 0 1-5.2 5.2H7.2A5.2 5.2 0 0 1 2 13.4v-2.8a5.2 5.2 0 0 1 5.2-5.2Zm-.6 3.5a1 1 0 0 0-1 1v4.2a1 1 0 0 0 1 1h3.6a1 1 0 0 0 1-1V9.9a1 1 0 0 0-1-1H6.6Z"/></svg>' },
        bolt: { size: 12.6, dy: -0.4, dx: 0, html: '<svg viewBox="0 0 24 24" width="100%" height="100%" style="display:block;overflow:visible"><path fill="currentColor" d="M15.2 1 4.6 13.6h6.2L8.9 23 19.6 10.2h-6.3L15.2 1Z"/></svg>' }
      };
      const SVG_NS = 'http://www.w3.org/2000/svg';
      const clamp01 = (x) => (x < 0 ? 0 : x > 1 ? 1 : x);
      const easeOutCubic = (x) => 1 - Math.pow(1 - x, 3);
      const easeInOutCubic = (x) => (x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2);
      const easeOutBack = (x) => 1 + 2.2 * Math.pow(x - 1, 3) + 1.2 * Math.pow(x - 1, 2);
      const easeInQuad = (x) => x * x;
      function hash(a, b) {
        let h = (a * 374761393 + b * 668265263) | 0;
        h = (h ^ (h >>> 13)) * 1274126177;
        return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
      }
      function layoutText(s) {
        const on = new Set();
        let x = 0, first = true;
        for (const ch of s) {
          const g = GLYPHS[ch] || GLYPHS[' '];
          if (!first) x += 1;
          first = false;
          const w = g[0].length;
          for (let r = 0; r < 7; r++) for (let c = 0; c < w; c++) if (g[r][c] === 'X') on.add(r * 64 + x + c);
          x += w;
        }
        return { cols: Math.max(1, x), on };
      }
      function parseVal(v) {
        const text = String(v).trim();
        if (/^-?\d+(\.\d+)?$/.test(text)) return { kind: 'num', n: +text, dec: (text.split('.')[1] || '').length, text };
        return { kind: 'text', text };
      }
      function fmtVal(p, n) {
        return p.kind === 'num' ? n.toFixed(p.dec) : p.text;
      }
      function slotX(i, slots) {
        return TRACK_X0 + (slots <= 1 ? 0 : (i * TRACK_W) / (slots - 1));
      }
      function stepPath(segs, draw) {
        if (!segs.length) return '';
        const x0 = segs[0][0];
        const span = segs[segs.length - 1][1] - x0 || 1;
        let d = 'M' + x0.toFixed(2) + ' ' + STEP_BASE;
        for (const [a, b, l] of segs) {
          const f = (a + b) / 2 - x0;
          const k = easeOutCubic(clamp01((draw * 1.45 - (f / span) * 0.95) / 0.5));
          const y = (STEP_BASE - l * STEP_MAX * k).toFixed(2);
          d += 'L' + a.toFixed(2) + ' ' + y + 'L' + b.toFixed(2) + ' ' + y;
        }
        return d + 'L' + segs[segs.length - 1][1].toFixed(2) + ' ' + STEP_BASE + 'Z';
      }

      const reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      const COUNT_MS = 750, DRAW_MS = 750, POP_IN_MS = 180, POP_OUT_MS = 130;
      const tileControllers = new WeakMap();

      document.querySelectorAll('[data-dt-tile]').forEach((tile, index) => {
        const face = tile.querySelector('.lsdt-face');
        if (!face) return;
        let parsed = parseVal(tile.getAttribute('data-dt-value') || '0');
        const unit = tile.getAttribute('data-dt-unit') || '';
        const iconName = tile.getAttribute('data-dt-icon');
        let jitter = parseFloat(tile.getAttribute('data-dt-jitter') || '0');
        const delay = parseFloat(tile.getAttribute('data-dt-delay') || '0');
        const visType = tile.getAttribute('data-dt-visual');
        const visMode = tile.getAttribute('data-dt-visual-mode') || 'glow';
        let visVal = parseFloat(tile.getAttribute('data-dt-visual-value') || '0.5');
        const labelsAttr = tile.getAttribute('data-dt-labels');
        let labels = labelsAttr ? labelsAttr.split('|') : null;

        let cols = Math.max(layoutText(parsed.text).cols, parsed.text.length < 2 ? 11 : 0);
        if (parsed.kind === 'num' && jitter > 0) {
          cols = Math.max(cols, layoutText(fmtVal(parsed, parsed.n + jitter)).cols);
        }
        const scale = Math.min(1, VAL_MAX_W / (cols * PITCH));

        const svg = document.createElementNS(SVG_NS, 'svg');
        svg.setAttribute('aria-hidden', 'true');
        svg.setAttribute('viewBox', '0 0 ' + cols + ' 7');
        svg.style.cssText = 'position:absolute;left:' + u(VAL_X - (PITCH * scale) / 2) + ';top:' + u(VAL_Y - (PITCH * scale) / 2) + ';width:' + u(cols * PITCH * scale) + ';height:' + u(7 * PITCH * scale) + ';overflow:visible;display:block;color:var(--dt-ink)';
        const dotEls = [];
        for (let i = 0; i < cols * 7; i++) {
          const c = document.createElementNS(SVG_NS, 'circle');
          c.setAttribute('cx', String((i % cols) + 0.5));
          c.setAttribute('cy', String(Math.floor(i / cols) + 0.5));
          c.setAttribute('r', '0');
          c.setAttribute('fill', 'currentColor');
          svg.appendChild(c);
          dotEls.push(c);
        }
        face.appendChild(svg);

        if (iconName && ICON_SVG[iconName]) {
          const ic = ICON_SVG[iconName];
          const sp = document.createElement('span');
          sp.setAttribute('aria-hidden', 'true');
          sp.style.cssText = 'position:absolute;left:' + u(176.5 + ic.dx - ic.size / 2) + ';top:' + u(96.8 + ic.dy - ic.size / 2) + ';width:' + u(ic.size) + ';height:' + u(ic.size) + ';color:var(--dt-ink);display:block';
          sp.innerHTML = ic.html;
          face.appendChild(sp);
        }

        const hasRightMeta = tile.id === 'tile-worker' || tile.id === 'tile-queue';
        let uEl = null;
        function setUnit(nextUnit) {
          const text = String(nextUnit || '');
          if (!text) {
            if (uEl) uEl.hidden = true;
            return;
          }
          if (!uEl) {
            uEl = document.createElement('span');
            uEl.className = 'lsdt-unit';
            uEl.setAttribute('aria-hidden', 'true');
            face.appendChild(uEl);
          }
          uEl.hidden = false;
          const wide = /^[%°]/.test(text);
          if (wide) uEl.setAttribute('data-wide', '');
          else uEl.removeAttribute('data-wide');
          uEl.style.top = u(hasRightMeta ? 112.5 : (wide ? 115.6 : 118.4));
          uEl.textContent = text;
        }
        setUnit(unit);

        const refs = { ticks: [], marker: null, path: null, dots: [], blocks: [], lines: [] };
        let lab0 = null, lab1 = null;
        const slots = 15;
        let visData = null;
        if (visType) {
          const vSvg = document.createElementNS(SVG_NS, 'svg');
          vSvg.setAttribute('aria-hidden', 'true');
          vSvg.setAttribute('viewBox', '0 140 ' + TW + ' 36');
          vSvg.style.cssText = 'position:absolute;left:0;top:' + u(140) + ';width:100%;height:' + u(36) + ';overflow:visible;display:block;color:var(--dt-ink)';
          const gid = 'dtg-' + index;
          const defs = document.createElementNS(SVG_NS, 'defs');
          defs.innerHTML = '<linearGradient id="' + gid + '" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="currentColor" stop-opacity="0"/><stop offset="0.5" stop-color="currentColor" stop-opacity="1"/><stop offset="1" stop-color="currentColor" stop-opacity="0"/></linearGradient>';
          vSvg.appendChild(defs);

          if (visType === 'slider') {
            const tickCount = 44;
            for (let i = 0; i < tickCount; i++) {
              const r = document.createElementNS(SVG_NS, 'rect');
              r.setAttribute('x', (TRACK_X0 + (i * TRACK_W) / (tickCount - 1) - 0.62).toFixed(2));
              r.setAttribute('y', (VIS_Y - 4.5).toFixed(2));
              r.setAttribute('width', '1.24');
              r.setAttribute('height', '9');
              r.setAttribute('fill', 'currentColor');
              r.setAttribute('opacity', '0');
              vSvg.appendChild(r);
              refs.ticks.push(r);
            }
            const m = document.createElementNS(SVG_NS, 'rect');
            m.setAttribute('x', (TRACK_X0 - 4.5).toFixed(2));
            m.setAttribute('y', (VIS_Y - 6.8).toFixed(2));
            m.setAttribute('width', '9');
            m.setAttribute('height', '13.6');
            m.setAttribute('rx', '0.6');
            m.setAttribute('fill', 'currentColor');
            m.setAttribute('opacity', '0');
            vSvg.appendChild(m);
            refs.marker = m;
          } else {
            const dotValues = visType === 'dots' ? (tile.getAttribute('data-dt-dots') || '').split(',').map((s) => parseFloat(s)) : [];
            for (let i = 0; i < slots; i++) {
              if (visType === 'dots' && dotValues[i] != null && !isNaN(dotValues[i])) continue;
              const l = document.createElementNS(SVG_NS, 'rect');
              l.setAttribute('x', (slotX(i, slots) - 0.55).toFixed(2));
              l.setAttribute('y', (VIS_Y - 9.5).toFixed(2));
              l.setAttribute('width', '1.1');
              l.setAttribute('height', '19');
              l.setAttribute('fill', 'url(#' + gid + ')');
              l.setAttribute('opacity', '0');
              vSvg.appendChild(l);
              refs.lines.push(l);
            }
            if (visType === 'rise') {
              const p = document.createElementNS(SVG_NS, 'path');
              p.setAttribute('fill', 'currentColor');
              vSvg.appendChild(p);
              refs.path = p;
              visData = RISE_SHAPE.map(([a, b, l]) => [TRACK_X0 + a * clamp01(visVal) * TRACK_W, TRACK_X0 + b * clamp01(visVal) * TRACK_W, l]);
            } else if (visType === 'blocks') {
              visData = (tile.getAttribute('data-dt-blocks') || '').split(',').map((pair) => pair.split(':').map(Number));
              visData.forEach((b) => {
                const r = document.createElementNS(SVG_NS, 'rect');
                r.setAttribute('x', (TRACK_X0 + clamp01(b[0]) * TRACK_W).toFixed(2));
                r.setAttribute('y', (VIS_Y - 4.5).toFixed(2));
                r.setAttribute('width', '0');
                r.setAttribute('height', '9');
                r.setAttribute('fill', 'currentColor');
                vSvg.appendChild(r);
                refs.blocks.push(r);
              });
            } else if (visType === 'dots') {
              visData = dotValues;
              dotValues.forEach((d, i) => {
                if (isNaN(d)) return;
                const c = document.createElementNS(SVG_NS, 'circle');
                c.setAttribute('cx', slotX(i, slots).toFixed(2));
                c.setAttribute('cy', String(VIS_Y));
                c.setAttribute('r', '0');
                c.setAttribute('fill', 'currentColor');
                vSvg.appendChild(c);
                refs.dots.push(c);
              });
            }
          }
          face.appendChild(vSvg);

          if (labels && labels.length >= 2) {
            lab0 = document.createElement('span');
            lab0.className = 'lsdt-lab';
            lab0.setAttribute('aria-hidden', 'true');
            lab0.style.left = u(PAD - 1.0);
            lab0.textContent = labels[0];
            face.appendChild(lab0);

            lab1 = document.createElement('span');
            lab1.className = 'lsdt-lab';
            lab1.setAttribute('aria-hidden', 'true');
            lab1.style.right = u(PAD - 1.0);
            lab1.textContent = labels[1];
            face.appendChild(lab1);
          }
        }

        const R = DOT_R / PITCH;
        let N = cols * 7;
        let cur = new Float32Array(N);
        let from = new Float32Array(N);
        let to = new Float32Array(N);
        let t0 = new Float32Array(N);
        let shown = '', markerX = 0, rafId = null;

        function ensureCols(nextText) {
          const needed = Math.max(layoutText(nextText).cols, nextText.length < 2 ? 11 : 0);
          if (needed <= cols) return;
          cols = needed;
          const nextScale = Math.min(1, VAL_MAX_W / (cols * PITCH));
          svg.setAttribute('viewBox', '0 0 ' + cols + ' 7');
          svg.style.cssText = 'position:absolute;left:' + u(VAL_X - (PITCH * nextScale) / 2) + ';top:' + u(VAL_Y - (PITCH * nextScale) / 2) + ';width:' + u(cols * PITCH * nextScale) + ';height:' + u(7 * PITCH * nextScale) + ';overflow:visible;display:block;color:var(--dt-ink)';
          svg.innerHTML = '';
          dotEls.length = 0;
          for (let i = 0; i < cols * 7; i++) {
            const c = document.createElementNS(SVG_NS, 'circle');
            c.setAttribute('cx', String((i % cols) + 0.5));
            c.setAttribute('cy', String(Math.floor(i / cols) + 0.5));
            c.setAttribute('r', '0');
            c.setAttribute('fill', 'currentColor');
            svg.appendChild(c);
            dotEls.push(c);
          }
          N = cols * 7;
          cur = new Float32Array(N);
          from = new Float32Array(N);
          to = new Float32Array(N);
          t0 = new Float32Array(N);
          shown = '';
        }

        function retarget(s, now, instant) {
          shown = s;
          const on = layoutText(s).on;
          const want = new Uint8Array(N);
          on.forEach((key) => {
            const r = Math.floor(key / 64), c = key % 64;
            if (c < cols) want[r * cols + c] = 1;
          });
          for (let i = 0; i < N; i++) {
            const target = want[i] ? 1 : 0;
            if (to[i] === target) continue;
            const r = Math.floor(i / cols), c = i % cols;
            from[i] = cur[i];
            to[i] = target;
            t0[i] = instant ? -1e9 : now + c * 5 + r * 7 + hash(i, index) * 20;
          }
        }

        function drawVis(draw, mxVal) {
          if (!visType) return;
          refs.lines.forEach((el, i) => {
            el.setAttribute('opacity', (0.16 * clamp01(draw * 2.2 - (i / slots) * 1.2)).toFixed(3));
          });
          if (visType === 'slider') {
            const n = refs.ticks.length;
            const mx = TRACK_X0 + mxVal * TRACK_W;
            for (let i = 0; i < n; i++) {
              const x = TRACK_X0 + (i * TRACK_W) / (n - 1);
              const reveal = clamp01((draw * 1.5 - (i / n) * 1.0) / 0.4);
              const d = Math.abs(x - mx) - 4.5;
              let o;
              if (d < 1.4) o = 0;
              else if (visMode === 'fill') o = x < mx ? 0.94 : 0.24;
              else o = Math.max(0.24, 0.84 - 0.021 * d);
              refs.ticks[i].setAttribute('opacity', (o * reveal).toFixed(3));
            }
            if (refs.marker) {
              refs.marker.setAttribute('x', (mx - 4.5).toFixed(2));
              refs.marker.setAttribute('opacity', clamp01(draw * 4).toFixed(3));
            }
          } else if (visType === 'rise' && refs.path && visData) {
            refs.path.setAttribute('d', stepPath(visData, draw));
          } else if (visType === 'blocks' && visData) {
            visData.forEach((b, i) => {
              const el = refs.blocks[i];
              if (!el) return;
              const p = easeOutCubic(clamp01((draw * 1.5 - clamp01(b[0]) * 1.0) / 0.45));
              el.setAttribute('width', Math.max(0, (clamp01(b[1]) - clamp01(b[0])) * TRACK_W * p).toFixed(2));
            });
          } else if (visType === 'dots' && visData) {
            const n = visData.length;
            visData.forEach((d, i) => {
              const el = refs.dots[i];
              if (!el || isNaN(d)) return;
              const p = clamp01((draw * 1.6 - (i / Math.max(1, n)) * 1.0) / 0.45);
              const rad = (1 + 2.75 * clamp01(d)) * (p <= 0 ? 0 : easeOutBack(p));
              el.setAttribute('r', Math.max(0, rad).toFixed(3));
            });
          }
        }

        function runLoop(initialDelay, isUpdate) {
          if (rafId) cancelAnimationFrame(rafId);
          if (reducedMotion) {
            retarget(parsed.text, 0, true);
            for (let i = 0; i < N; i++) {
              cur[i] = to[i];
              dotEls[i].setAttribute('r', (cur[i] * R).toFixed(4));
            }
            drawVis(1, clamp01(visVal));
            return;
          }
          const start = performance.now() + initialDelay;
          let lastNow = performance.now();
          function frame(now) {
            const dt = Math.min(100, Math.max(0, now - lastNow));
            lastNow = now;
            const t = now - start;
            const draw = isUpdate ? 1 : (t < 0 ? 0 : clamp01(t / DRAW_MS));
            let s = parsed.text;
            if (!isUpdate && t < 0) {
              s = ' '.repeat(parsed.text.length);
            } else if (!isUpdate && parsed.kind === 'num' && t < COUNT_MS) {
              const steps = Math.max(6, Math.round(COUNT_MS / 90));
              const q = Math.floor((t / COUNT_MS) * steps) / steps;
              const unitStep = Math.pow(10, -parsed.dec);
              const n = Math.round((parsed.n * easeOutCubic(q)) / unitStep) * unitStep;
              s = fmtVal(parsed, n).padStart(parsed.text.length, ' ');
            } else if (parsed.kind === 'num' && jitter > 0 && parsed.n > 0) {
              const period = 2800 + ((index * 733) % 1500);
              const k = Math.floor((t - COUNT_MS - 900) / period);
              if (k >= 0) {
                const off = Math.floor(hash(index + 17, k) * (jitter * 2 + 1)) - jitter;
                s = fmtVal(parsed, Math.max(0, Math.min(100, parsed.n + off)));
              }
            }
            if (s !== shown) retarget(s, now, false);

            let busy = false;
            for (let i = 0; i < N; i++) {
              if (cur[i] === to[i] && t0[i] < now) continue;
              const dur = to[i] > from[i] ? POP_IN_MS : POP_OUT_MS;
              const p = clamp01((now - t0[i]) / dur);
              const e = to[i] > from[i] ? easeOutBack(p) : easeInQuad(p);
              const v = p >= 1 ? to[i] : from[i] + (to[i] - from[i]) * e;
              if (p < 1) busy = true;
              if (v !== cur[i] || p >= 1) {
                cur[i] = v;
                dotEls[i].setAttribute('r', Math.max(0, v * R).toFixed(4));
              }
            }

            if (visType === 'slider') {
              const target = t < 0 ? 0 : clamp01(visVal) * (isUpdate ? 1 : easeInOutCubic(clamp01((t - 80) / 700)));
              markerX += (target - markerX) * (1 - Math.exp(-dt / 90));
              if (Math.abs(target - markerX) < 0.0005) markerX = target;
            }
            drawVis(draw, markerX);

            const settled = t > (isUpdate ? 400 : COUNT_MS + DRAW_MS) && !busy && !(jitter > 0 && parsed.n > 0) && (visType !== 'slider' || markerX === clamp01(visVal));
            if (!settled) {
              rafId = requestAnimationFrame(frame);
            } else {
              rafId = null;
            }
          }
          rafId = requestAnimationFrame(frame);
        }

        let lastOptsKey = '';
        tileControllers.set(tile, {
          update(opts) {
            const nextKey = JSON.stringify([
              opts.value,
              opts.unit,
              opts.jitter,
              opts.visualValue,
              opts.labels,
            ]);
            if (nextKey === lastOptsKey) return;
            lastOptsKey = nextKey;
            if (opts.value !== undefined) {
              parsed = parseVal(opts.value);
              ensureCols(parsed.text);
            }
            if (opts.unit !== undefined) setUnit(opts.unit);
            if (opts.jitter !== undefined) jitter = opts.jitter;
            if (opts.visualValue !== undefined) {
              visVal = clamp01(opts.visualValue);
              if (visType === 'rise') {
                visData = RISE_SHAPE.map(([a, b, l]) => [TRACK_X0 + a * visVal * TRACK_W, TRACK_X0 + b * visVal * TRACK_W, l]);
              }
            }
            if (opts.labels && opts.labels.length >= 2) {
              if (lab0) lab0.textContent = opts.labels[0];
              if (lab1) lab1.textContent = opts.labels[1];
            }
            runLoop(0, true);
          }
        });

        runLoop(delay, false);
      });

      function updateTile(id, opts) {
        const el = document.getElementById(id);
        const ctrl = el && tileControllers.get(el);
        if (ctrl) ctrl.update(opts);
      }

      // -----------------------------------------------------------------------
      // App State & Sample Data
      // -----------------------------------------------------------------------

// ---------------------------------------------------------------------------
// Live Backend Integration (record_stream REST API)
// ---------------------------------------------------------------------------
const $ = (id) => document.getElementById(id);
const THEME_KEY = 'rs-theme';

const PANEL_META = {
  'panel-monitor': {
    title: 'Dashboard Operasional',
    subtitle: 'Kontrol perekaman Kick live, antrean batch VOD, dan arsip lokal dalam satu tampilan.',
    label: 'Monitor & Rekam',
    icon: 'sensors',
  },
  'panel-vod': {
    title: 'VOD & Antrean Batch',
    subtitle: 'Cari daftar VOD, periksa resolusi aktual, dan kelola antrean unduhan.',
    label: 'VOD & Antrean',
    icon: 'playlist_play',
  },
  'panel-recordings': {
    title: 'Rekaman Lokal',
    subtitle: 'Saring, unduh, atau hapus arsip file rekaman yang sudah selesai.',
    label: 'Rekaman Lokal',
    icon: 'folder_open',
  },
  'panel-logs': {
    title: 'Log Operasional',
    subtitle: 'Tinjau catatan peristiwa terbaru dari server.',
    label: 'Log Operasional',
    icon: 'terminal',
  },
};

const appState = {
  activePanel: 'panel-monitor',
  manualMode: 'live',
  manualFormat: 'mp4',
  monitorEnabled: false,
  pausedForVod: false,
  workerState: 'idle',
  activeJob: null,
  channels: [],
  vodResults: [],
  vodSelected: new Set(),
  vodResolutions: [],
  vodActiveRes: 'best',
  queueItems: [],
  recordings: [],
  recordingsTotalMb: 0,
  recordingsFilter: '',
  pendingDeleteFilename: null,
  pollTimer: null,
  monitorCountdownTimer: null,
  monitorIntervalSec: 0,
  monitorLastScanMs: 0,
  isDraggingChannel: false,
  lastStatus: null,
};

const esc = (str) =>
  String(str ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;');

function fmtDuration(seconds) {
  const s = Math.max(0, Math.floor(Number(seconds) || 0));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  return [h, m, sec].map((n) => String(n).padStart(2, '0')).join(':');
}

function fmtSizeFromMb(mb) {
  const v = Number(mb) || 0;
  if (v >= 1024) return (v / 1024).toFixed(2) + ' GB';
  return v.toFixed(1) + ' MB';
}

function fmtDate(iso) {
  if (!iso) return '-';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? String(iso) : d.toLocaleString('id-ID');
}

function showToast(message, tone = 'dark') {
  if (typeof window.lgToast === 'function') {
    const icon = tone === 'danger' ? 'alert' : tone === 'success' ? 'check' : 'info';
    const isDark = document.documentElement.classList.contains('dark');
    window.lgToast(message, {
      icon,
      duration: 3200,
      tone: isDark ? 'dark' : 'light',
    });
    return;
  }
  const container = $('toast-container');
  if (!container) return;
  const el = document.createElement('div');
  const cls =
    tone === 'danger'
      ? 'bg-cb-danger text-white border border-white/20'
      : tone === 'success'
      ? 'bg-emerald-700 text-white border border-white/20'
      : 'lg-dock text-white';
  el.className = 'toast-enter pointer-events-auto rounded-2xl px-4 py-3 text-xs font-semibold shadow-lg ' + cls;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => el.remove(), 3600);
}

function openModal(id) {
  const el = $(id);
  if (el) el.hidden = false;
}

function closeModal(id) {
  const el = $(id);
  if (el) el.hidden = true;
}

function showLogin(show) {
  const modal = $('pin-modal');
  if (modal) modal.hidden = !show;
  if (show) {
    const logoutBtn = $('btn-logout');
    if (logoutBtn) logoutBtn.hidden = true;
    setTimeout(() => $('pin-input')?.focus(), 30);
  }
}

async function api(url, opts = {}) {
  const res = await fetch(url, {
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', ...(opts.headers || {}) },
    ...opts,
  });
  if (res.status === 401 && !url.includes('/api/auth/')) {
    showLogin(true);
    throw new Error('Sesi berakhir. Silakan masukkan PIN kembali.');
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || 'Permintaan gagal (status ' + res.status + ').');
  }
  return data;
}

// ---------------------------------------------------------------------------
// Theme Switcher
// ---------------------------------------------------------------------------
function syncThemeIcons() {
  const isDark = document.documentElement.classList.contains('dark');
  document.querySelectorAll('.theme-icon').forEach((el) => {
    el.textContent = isDark ? 'light_mode' : 'dark_mode';
  });
}

function toggleTheme() {
  const root = document.documentElement;
  const nextDark = !root.classList.contains('dark');
  root.classList.add('theme-transition');
  document.querySelectorAll('.theme-icon').forEach((i) => i.classList.add('is-switching'));
  root.classList.toggle('dark', nextDark);
  try {
    localStorage.setItem(THEME_KEY, nextDark ? 'dark' : 'light');
  } catch (_) {}
  setTimeout(() => {
    syncThemeIcons();
    document.querySelectorAll('.theme-icon').forEach((i) => i.classList.remove('is-switching'));
  }, 140);
  setTimeout(() => root.classList.remove('theme-transition'), 520);
}

// ---------------------------------------------------------------------------
// Panel Navigation
// ---------------------------------------------------------------------------
function switchPanel(panelId) {
  const target = PANEL_META[panelId] ? panelId : 'panel-monitor';
  appState.activePanel = target;
  Object.keys(PANEL_META).forEach((id) => {
    const el = $(id);
    if (el) el.hidden = id !== target;
  });
  document.querySelectorAll('.dock-btn').forEach((btn) => {
    const active = btn.dataset.dockTab === target;
    btn.classList.toggle('bg-white', active);
    btn.classList.toggle('text-cb-ink', active);
    btn.classList.toggle('text-white/70', !active);
    btn.classList.toggle('hover:text-white', !active);
    btn.classList.toggle('hover:bg-white/10', !active);
    if (active) btn.setAttribute('aria-current', 'page');
    else btn.removeAttribute('aria-current');
  });
  const meta = PANEL_META[target];
  if ($('page-title')) $('page-title').textContent = meta.title;
  if ($('page-subtitle')) $('page-subtitle').textContent = meta.subtitle;
  if ($('active-section-label')) $('active-section-label').textContent = meta.label;
  if ($('active-section-icon')) $('active-section-icon').textContent = meta.icon;
  document.title = 'Record Stream — ' + meta.label;
  if (target === 'panel-logs') refreshLogs();
  if (target === 'panel-recordings') refreshRecordings();
  if (target === 'panel-vod') refreshQueue();
}

// ---------------------------------------------------------------------------
// Status & Dot Tiles Sync
// ---------------------------------------------------------------------------
function syncStatusUI(data) {
  appState.lastStatus = data;
  const ws = data.worker_state || 'idle';
  const mon = data.monitor || {};
  const job = data.active_job || null;
  const upload = data.active_upload || null;
  const disk = data.disk || {};
  const qs = data.queue_summary || {};

  appState.workerState = ws;
  appState.activeJob = job;
  appState.activeUpload = upload;
  appState.monitorEnabled = Boolean(mon.enabled);
  appState.pausedForVod = Boolean(mon.paused_for_vod);

  // Tile 1: Worker
  const workerTile = $('tile-worker');
  const stopBtn = $('btn-stop-active');
  const wDot = $('worker-live-dot');
  const badgeLive = $('worker-badge-live');
  const badgeVod = $('worker-badge-vod');
  const badgeUpload = $('worker-badge-upload');
  const hasUploadPct = upload && typeof upload.progress_pct === 'number' && Number.isFinite(upload.progress_pct);
  const uploadPct = hasUploadPct ? Math.max(0, Math.min(100, Math.round(upload.progress_pct))) : null;

  const isUpload = Boolean(upload);
  const isLive = !isUpload && Boolean(job && job.mode === 'live');
  const isVod = !isUpload && Boolean(job && job.mode === 'vod');
  const splitParts = job && Number(job.split_parts) > 1 ? Number(job.split_parts) : 0;
  const partSuffix = splitParts ? ` · Part ${job.current_part || 1}/${splitParts}` : '';

  if (badgeLive) {
    badgeLive.hidden = !isLive;
    badgeLive.className = isLive ? 'lsdt-worker-pill is-live' : 'lsdt-worker-pill';
  }
  if (badgeVod) {
    badgeVod.hidden = !isVod;
    badgeVod.className = isVod ? 'lsdt-worker-pill is-vod' : 'lsdt-worker-pill';
  }
  if (badgeUpload) {
    badgeUpload.hidden = !isUpload;
    badgeUpload.className = isUpload ? 'lsdt-worker-pill is-upload' : 'lsdt-worker-pill';
    badgeUpload.textContent = 'UPLOAD';
  }

  if (upload) {
    const sentLabel = fmtSizeFromMb(upload.uploaded_mb || 0);
    const totalLabel = fmtSizeFromMb(upload.total_mb || 0);
    $('worker-channel-name').textContent = upload.channel_slug || 'upload';
    $('worker-quality-pill').textContent = 'IA' + partSuffix;
    $('worker-duration-label').textContent = fmtDuration(upload.duration_seconds || 0);
    wDot.className = 'lsdt-live-dot rec-dot';
    stopBtn.hidden = !job;
    workerTile?.classList.toggle('has-stop-btn', Boolean(job));
    updateTile('tile-worker', {
      value: uploadPct !== null ? String(uploadPct) : '--',
      unit: '%',
      visualValue: uploadPct !== null ? uploadPct / 100 : 0,
      labels: [sentLabel, totalLabel],
    });
  } else if (job) {
    const sizeLabel = fmtSizeFromMb(job.file_size_mb);
    const rateLabel = job.bitrate_kbps > 0 ? Math.round(job.bitrate_kbps).toLocaleString('en-US') + ' kbps' : '-';
    $('worker-channel-name').textContent = job.channel_slug || 'stream';
    $('worker-quality-pill').textContent = (job.actual_quality || job.requested_quality || 'best') + partSuffix;
    $('worker-duration-label').textContent = fmtDuration(job.duration_seconds);
    wDot.className = 'lsdt-live-dot rec-dot';
    stopBtn.hidden = false;
    workerTile?.classList.add('has-stop-btn');
    if (job.mode === 'vod') {
      const hasPct = typeof job.progress_pct === 'number' && Number.isFinite(job.progress_pct);
      const pct = hasPct ? Math.max(0, Math.min(100, Math.round(job.progress_pct))) : null;
      updateTile('tile-worker', {
        value: pct !== null ? String(pct) : '--',
        unit: '%',
        visualValue: pct !== null ? pct / 100 : 0,
        labels: [sizeLabel, rateLabel],
      });
    } else {
      const elapsed = fmtDuration(job.duration_seconds).slice(3);
      updateTile('tile-worker', {
        value: elapsed,
        unit: job.output_format || 'mp4',
        visualValue: 0,
        labels: [sizeLabel, rateLabel],
      });
    }
  } else {
    $('worker-channel-name').textContent = 'Idle';
    $('worker-quality-pill').textContent = '-';
    $('worker-duration-label').textContent = '00:00:00';
    wDot.className = 'lsdt-live-dot is-idle';
    stopBtn.hidden = true;
    workerTile?.classList.remove('has-stop-btn');
    updateTile('tile-worker', {
      value: '0',
      unit: '',
      visualValue: 0,
      labels: ['0 MB', '-'],
    });
  }

  // Tile 2: Queue
  const pending = Number(qs.pending || 0);
  const running = Number(qs.running || 0);
  const done = Number(qs.done || 0);
  const totalQ = pending + running + done + Number(qs.failed || 0);
  const qDot = $('queue-live-dot');
  qDot.className = running > 0 ? 'lsdt-live-dot rec-dot' : 'lsdt-live-dot is-idle';
  $('queue-ratio-pill').textContent = running + '/' + (totalQ || 0);
  $('queue-est-label').textContent = totalQ + ' item';
  updateTile('tile-queue', {
    value: pending + running,
    unit: 'antre',
    labels: [running + ' jalan', done + ' selesai'],
  });

  // Tile 3: Storage
  const totalGb = Number(disk.total_gb || 0);
  const freeGb = Number(disk.free_gb || 0);
  const minFreeGb = Number(disk.min_free_disk_gb ?? disk.min_free_gb ?? 0);
  const usedGb = Math.max(0, totalGb - freeGb);
  const usedPct = totalGb > 0 ? Math.min(100, Math.round((usedGb / totalGb) * 100)) : 0;
  const isLow = Boolean(disk.low_disk) || (minFreeGb > 0 && freeGb < minFreeGb);
  const badge = $('storage-badge');
  if (totalGb > 0) {
    const minFreeLabel = minFreeGb < 1 && minFreeGb > 0 ? Math.round(minFreeGb * 1024) + ' MB' : minFreeGb.toFixed(minFreeGb % 1 === 0 ? 0 : 1) + ' GB';
    $('storage-status-sub').textContent = 'sisa ' + freeGb.toFixed(1) + ' GB · batas ' + minFreeLabel;
    badge.textContent = isLow ? 'PENUH' : 'AMAN';
    badge.className = isLow ? 'lsdt-badge is-warn' : 'lsdt-badge';
    updateTile('tile-storage', {
      value: usedPct,
      unit: '%',
      visualValue: Math.max(0.02, usedPct / 100),
      labels: [usedGb.toFixed(1) + ' GB', totalGb.toFixed(0) + ' GB'],
    });
  } else {
    $('storage-status-sub').textContent = 'kapasitas disk tidak tersedia';
    badge.textContent = '-';
  }

  // Tile 4: Monitor
  const interval = Number(mon.check_interval_seconds || 0);
  const monStateText = mon.paused_for_vod ? 'DIJEDA' : mon.enabled ? 'AKTIF' : 'NONAKTIF';
  const prevScanMs = appState.monitorLastScanMs;
  const serverScanMs = mon.last_scan_at ? Date.parse(mon.last_scan_at) || 0 : 0;
  appState.monitorIntervalSec = interval;
  if (serverScanMs > 0) {
    appState.monitorLastScanMs = serverScanMs;
  } else if (mon.enabled && !mon.paused_for_vod && !prevScanMs) {
    // Fallback if backend has not emitted last_scan_at yet.
    appState.monitorLastScanMs = Date.now();
  } else if (!mon.enabled || mon.paused_for_vod) {
    appState.monitorLastScanMs = 0;
  }
  $('monitor-status-sub').innerHTML =
    '<span id="monitor-status-badge" class="font-mono uppercase">' + esc(monStateText) + '</span>';
  $('btn-toggle-monitor-text').textContent = mon.enabled ? 'Hentikan' : 'Mulai';
  if ($('channels-subtitle')) {
    $('channels-subtitle').textContent =
      'Seret ikon garis untuk mengubah urutan prioritas pemantauan (cek tiap ' + interval + ' detik).';
  }
  updateMonitorCountdownUI();
  ensureMonitorCountdownTimer();
}

function updateMonitorCountdownUI() {
  const mon = appState.lastStatus?.monitor || {};
  const interval = appState.monitorIntervalSec || 0;
  const monStateText = mon.paused_for_vod ? 'DIJEDA' : mon.enabled ? 'AKTIF' : 'NONAKTIF';
  let rightLabel = interval > 0 ? interval + ' dtk' : '- dtk';
  if (mon.enabled && !mon.paused_for_vod && interval > 0) {
    const baseMs = appState.monitorLastScanMs > 0 ? appState.monitorLastScanMs : Date.now();
    const elapsed = Math.max(0, Math.floor((Date.now() - baseMs) / 1000));
    const remaining = interval - (elapsed % interval);
    rightLabel = remaining + ' dtk';
  }
  const tile = $('tile-monitor');
  const labs = tile?.querySelectorAll('.lsdt-lab');
  if (labs && labs.length >= 2) {
    labs[0].textContent = monStateText;
    labs[1].textContent = rightLabel;
  }
  if (appState.lastMonitorTileCount !== appState.channels.length) {
    appState.lastMonitorTileCount = appState.channels.length;
    updateTile('tile-monitor', {
      value: appState.channels.length,
      unit: 'ch',
      labels: [monStateText, rightLabel],
    });
  }
}

function ensureMonitorCountdownTimer() {
  const shouldRun = Boolean(appState.monitorEnabled && !appState.pausedForVod && appState.monitorIntervalSec > 0);
  if (shouldRun && !appState.monitorCountdownTimer) {
    appState.monitorCountdownTimer = setInterval(updateMonitorCountdownUI, 1000);
  } else if (!shouldRun && appState.monitorCountdownTimer) {
    clearInterval(appState.monitorCountdownTimer);
    appState.monitorCountdownTimer = null;
  }
}

async function refreshStatus() {
  const data = await api('/api/status');
  syncStatusUI(data);
}

// ---------------------------------------------------------------------------
// Channels CRUD & Drag-Drop Reorder
// ---------------------------------------------------------------------------
function renderChannels() {
  const tbody = $('channels-tbody');
  const mobile = $('channels-mobile-list');
  if (!tbody || !mobile) return;

  const items = appState.channels || [];
  if (!items.length) {
    tbody.innerHTML =
      '<tr><td colspan="7" class="py-8 text-center text-xs text-cb-ink-muted dark:text-slate-400">Belum ada channel pantau. Klik Tambah Channel untuk memulai.</td></tr>';
    mobile.innerHTML =
      '<div class="rounded-cb-inner bg-cb-well dark:bg-cb-well-dark p-4 text-center text-xs text-cb-ink-muted dark:text-slate-400">Belum ada channel pantau.</div>';
    return;
  }

  tbody.innerHTML = items
    .map((ch, idx) => {
      const enabled = Boolean(ch.enabled);
      return `
        <tr class="channel-row group cursor-pointer transition-colors hover:bg-black/[0.025] dark:hover:bg-white/[0.03]" data-slug="${esc(ch.slug)}">
          <td class="py-3 pr-2 w-8">
            <button type="button" class="drag-handle w-7 h-7 rounded-lg inline-flex items-center justify-center text-cb-ink-muted hover:text-cb-ink dark:hover:text-white cursor-grab active:cursor-grabbing" aria-label="Seret untuk urutkan ${esc(ch.slug)}">
              <span class="material-symbols-outlined text-base" aria-hidden="true">drag_indicator</span>
            </button>
          </td>
          <td class="py-3 pr-4 font-mono text-xs font-semibold tabular-nums">${idx + 1}</td>
          <td class="py-3 pr-4">
            <span class="font-mono text-sm font-semibold text-cb-ink dark:text-white">${esc(ch.slug)}</span>
          </td>
          <td class="py-3 pr-4 font-mono text-xs">${esc(ch.quality || 'best')}</td>
          <td class="py-3 pr-4 font-mono text-xs uppercase">${esc(ch.output_format || 'mp4')}</td>
          <td class="py-3 pr-4">
            <lg-switch class="ch-toggle-switch" data-ch-toggle="${esc(ch.slug)}" aria-label="Auto-rekam ${esc(ch.slug)}" ${enabled ? 'checked' : ''}></lg-switch>
          </td>
          <td class="py-3 text-right">
            <button type="button" data-ch-action="record" data-slug="${esc(ch.slug)}" data-quality="${esc(ch.quality || 'best')}" data-format="${esc(ch.output_format || 'mp4')}" class="h-8 px-3 rounded-full lg-btn-primary text-xs font-semibold inline-flex items-center gap-1">
              <span class="material-symbols-outlined text-sm" aria-hidden="true">play_arrow</span>
              <span>Rekam</span>
            </button>
          </td>
        </tr>`;
    })
    .join('');

  mobile.innerHTML = items
    .map((ch, idx) => {
      const enabled = Boolean(ch.enabled);
      return `
        <div class="channel-row cursor-pointer rounded-cb-inner bg-cb-well/70 dark:bg-white/5 border border-black/5 dark:border-white/10 p-3 flex items-center justify-between gap-2" data-slug="${esc(ch.slug)}">
          <div class="flex items-center gap-2 min-w-0">
            <button type="button" class="drag-handle w-8 h-8 rounded-lg inline-flex items-center justify-center text-cb-ink-muted shrink-0 cursor-grab active:cursor-grabbing" aria-label="Seret ${esc(ch.slug)}">
              <span class="material-symbols-outlined text-base" aria-hidden="true">drag_indicator</span>
            </button>
            <div class="min-w-0">
              <div class="flex items-center gap-1.5">
                <span class="font-mono text-xs text-cb-ink-muted">#${idx + 1}</span>
                <span class="font-mono text-sm font-semibold truncate">${esc(ch.slug)}</span>
              </div>
              <div class="font-mono text-[11px] text-cb-ink-muted dark:text-slate-400">${esc(ch.quality || 'best')} · ${esc((ch.output_format || 'mp4').toUpperCase())}</div>
            </div>
          </div>
          <div class="flex items-center gap-2 shrink-0">
            <lg-switch class="ch-toggle-switch" data-ch-toggle="${esc(ch.slug)}" aria-label="Auto-rekam ${esc(ch.slug)}" ${enabled ? 'checked' : ''}></lg-switch>
            <button type="button" data-ch-action="record" data-slug="${esc(ch.slug)}" data-quality="${esc(ch.quality || 'best')}" data-format="${esc(ch.output_format || 'mp4')}" class="h-8 px-2.5 rounded-full lg-btn-primary text-[11px] font-semibold">Rekam</button>
          </div>
        </div>`;
    })
    .join('');

  bindChannelDrag(tbody);
  bindChannelDrag(mobile);
}

function bindChannelDrag(container) {
  let draggedSlug = null;
  let activePointerId = null;
  let draggedRow = null;

  async function reorderToTarget(targetSlug) {
    if (!draggedSlug || !targetSlug || draggedSlug === targetSlug) return;
    const order = appState.channels.map((c) => c.slug);
    const fromIdx = order.indexOf(draggedSlug);
    const toIdx = order.indexOf(targetSlug);
    if (fromIdx < 0 || toIdx < 0) return;
    const [moved] = order.splice(fromIdx, 1);
    order.splice(toIdx, 0, moved);
    try {
      const res = await api('/api/channels/reorder', {
        method: 'PUT',
        body: JSON.stringify({ order }),
      });
      appState.channels = res.items || [];
      renderChannels();
      showToast('Urutan prioritas channel diperbarui.', 'success');
    } catch (err) {
      showToast(err.message, 'danger');
    }
  }

  function clearDragUI() {
    if (draggedRow) {
      draggedRow.draggable = false;
      draggedRow.classList.remove('is-dragging');
    }
    container.querySelectorAll('.is-drop-target').forEach((el) => el.classList.remove('is-drop-target'));
    appState.isDraggingChannel = false;
    draggedSlug = null;
    draggedRow = null;
    activePointerId = null;
  }

  container.querySelectorAll('.channel-row').forEach((row) => {
    const handle = row.querySelector('.drag-handle');
    if (handle) {
      handle.addEventListener('pointerdown', (e) => {
        if (e.pointerType === 'touch' || e.pointerType === 'pen') {
          e.preventDefault();
          draggedSlug = row.dataset.slug;
          draggedRow = row;
          activePointerId = e.pointerId;
          appState.isDraggingChannel = true;
          row.classList.add('is-dragging');
          handle.setPointerCapture?.(e.pointerId);
          return;
        }
        row.draggable = true;
      });
      handle.addEventListener('pointermove', (e) => {
        if (activePointerId !== e.pointerId || !draggedRow) return;
        e.preventDefault();
        container.querySelectorAll('.is-drop-target').forEach((el) => el.classList.remove('is-drop-target'));
        const hit = document.elementFromPoint(e.clientX, e.clientY)?.closest('.channel-row');
        if (hit && container.contains(hit) && hit.dataset.slug !== draggedSlug) {
          hit.classList.add('is-drop-target');
        }
      });
      const finishPointerDrag = async (e) => {
        if (activePointerId !== e.pointerId) {
          row.draggable = false;
          return;
        }
        const hit = document.elementFromPoint(e.clientX, e.clientY)?.closest('.channel-row');
        const targetSlug = hit && container.contains(hit) ? hit.dataset.slug : null;
        handle.releasePointerCapture?.(e.pointerId);
        const fromSlug = draggedSlug;
        clearDragUI();
        if (fromSlug && targetSlug && fromSlug !== targetSlug) {
          draggedSlug = fromSlug;
          await reorderToTarget(targetSlug);
          draggedSlug = null;
        }
      };
      handle.addEventListener('pointerup', finishPointerDrag);
      handle.addEventListener('pointercancel', finishPointerDrag);
    }
    row.addEventListener('dragstart', (e) => {
      if (!row.draggable) {
        e.preventDefault();
        return;
      }
      draggedSlug = row.dataset.slug;
      draggedRow = row;
      appState.isDraggingChannel = true;
      row.classList.add('is-dragging');
    });
    row.addEventListener('dragend', clearDragUI);
    row.addEventListener('dragover', (e) => {
      e.preventDefault();
      if (row.dataset.slug !== draggedSlug) row.classList.add('is-drop-target');
    });
    row.addEventListener('dragleave', () => row.classList.remove('is-drop-target'));
    row.addEventListener('drop', async (e) => {
      e.preventDefault();
      row.classList.remove('is-drop-target');
      const targetSlug = row.dataset.slug;
      await reorderToTarget(targetSlug);
    });
  });
}

async function refreshChannels() {
  if (appState.isDraggingChannel) return;
  const data = await api('/api/channels');
  appState.channels = data.items || [];
  renderChannels();
  updateTile('tile-monitor', { value: appState.channels.length, unit: 'ch' });
}

async function handleChannelAction(e) {
  const btn = e.target.closest('[data-ch-action]');
  if (btn) {
    const slug = btn.dataset.slug;
    const action = btn.dataset.chAction;
    if (action === 'toggle') {
      const currentlyEnabled = btn.dataset.enabled === 'true';
      try {
        await api('/api/channels/' + encodeURIComponent(slug), {
          method: 'PUT',
          body: JSON.stringify({ enabled: !currentlyEnabled }),
        });
        await refreshChannels();
        showToast(slug + ' ' + (!currentlyEnabled ? 'diaktifkan' : 'dinonaktifkan') + '.');
      } catch (err) {
        showToast(err.message, 'danger');
      }
    } else if (action === 'record') {
      try {
        await api('/api/record/start', {
          method: 'POST',
          body: JSON.stringify({
            mode: 'live',
            url: 'https://kick.com/' + slug,
            quality: btn.dataset.quality || 'best',
            output_format: btn.dataset.format || 'mp4',
          }),
        });
        showToast('Perekaman ' + slug + ' dimulai.', 'success');
        await refreshStatus();
      } catch (err) {
        showToast(err.message, 'danger');
      }
    }
    return;
  }

  if (e.target.closest('.drag-handle, lg-switch, [data-ch-toggle]')) return;
  const row = e.target.closest('.channel-row[data-slug]');
  if (!row || appState.isDraggingChannel) return;
  openEditChannelModal(row.dataset.slug);
}

// ---------------------------------------------------------------------------
// Edit Channel Settings Modal
// ---------------------------------------------------------------------------
const EDIT_RES_60FPS = new Set(['1080p', '720p']);
const EDIT_RES_VALID = new Set(['1080p', '720p', '480p', '360p', '160p']);
const editChannelState = {
  slug: '',
  res: '480p',
  fps: '30',
  format: 'mp4',
  enabled: false,
};

function parseChannelQuality(quality) {
  const q = String(quality || '').trim().toLowerCase();
  if (q === '1080p60') return { res: '1080p', fps: '60' };
  if (q === '720p60') return { res: '720p', fps: '60' };
  if (EDIT_RES_VALID.has(q)) return { res: q, fps: '30' };
  return { res: '480p', fps: '30' };
}

function buildEditQuality() {
  if (editChannelState.fps === '60' && EDIT_RES_60FPS.has(editChannelState.res)) {
    return editChannelState.res + '60';
  }
  return editChannelState.res;
}

function setCardClasses(btn, active, disabled = false) {
  if (!btn.dataset.baseClass) {
    btn.dataset.baseClass = btn.className
      .split(/\s+/)
      .filter((c) => c && !/^(?:dark:|hover:)?(?:bg-|border-|opacity-|cursor-|text-(?:white|slate-|cb-|neutral-|black))/.test(c))
      .join(' ');
  }
  const base = btn.dataset.baseClass;
  if (disabled) {
    btn.className = base + ' bg-black/[0.04] dark:bg-white/[0.04] border-black/10 dark:border-white/10 text-cb-ink/40 dark:text-slate-500 opacity-50 cursor-not-allowed';
    btn.style.backgroundColor = '';
    btn.style.color = '';
    btn.style.borderColor = '';
  } else if (active) {
    btn.className = base + ' bg-cb-ink text-white border-cb-ink dark:bg-white dark:text-neutral-950 dark:border-white cursor-pointer';
    btn.style.backgroundColor = document.documentElement.classList.contains('dark') ? '#ffffff' : '#14202a';
    btn.style.color = document.documentElement.classList.contains('dark') ? '#0a0a0a' : '#ffffff';
    btn.style.borderColor = document.documentElement.classList.contains('dark') ? '#ffffff' : '#14202a';
  } else {
    btn.className = base + ' bg-cb-well/80 dark:bg-white/[0.07] border-black/15 dark:border-white/15 text-cb-ink dark:text-slate-100 hover:bg-white dark:hover:bg-white/15 cursor-pointer';
    btn.style.backgroundColor = '';
    btn.style.color = '';
    btn.style.borderColor = '';
  }
}

function renderEditChannelModal() {
  const supports60 = EDIT_RES_60FPS.has(editChannelState.res);
  if (!supports60 && editChannelState.fps === '60') {
    editChannelState.fps = '30';
  }

  document.querySelectorAll('#edit-res-grid [data-edit-res]').forEach((btn) => {
    const active = btn.dataset.editRes === editChannelState.res;
    setCardClasses(btn, active, false);
    btn.setAttribute('aria-pressed', active ? 'true' : 'false');
  });

  document.querySelectorAll('#edit-fps-grid [data-edit-fps]').forEach((btn) => {
    const fps = btn.dataset.editFps;
    const disabled = fps === '60' && !supports60;
    const active = !disabled && fps === editChannelState.fps;
    btn.disabled = disabled;
    setCardClasses(btn, active, disabled);
    btn.setAttribute('aria-pressed', active ? 'true' : 'false');
  });

  document.querySelectorAll('#edit-format-grid [data-edit-format]').forEach((btn) => {
    const active = btn.dataset.editFormat === editChannelState.format;
    setCardClasses(btn, active, false);
    btn.setAttribute('aria-pressed', active ? 'true' : 'false');
  });

  const sw = $('edit-channel-auto');
  if (sw) sw.checked = Boolean(editChannelState.enabled);

  const slugLabel = $('edit-channel-slug-label');
  if (slugLabel) slugLabel.textContent = editChannelState.slug || '-';

  const summary = $('edit-channel-active-summary');
  if (summary) summary.textContent = buildEditQuality() + ' · ' + editChannelState.format.toUpperCase();
}

function openEditChannelModal(slug) {
  const ch = (appState.channels || []).find((c) => c.slug === slug);
  if (!ch) return;
  const parsed = parseChannelQuality(ch.quality);
  editChannelState.slug = ch.slug;
  editChannelState.res = parsed.res;
  editChannelState.fps = parsed.fps;
  editChannelState.format = String(ch.output_format || 'mp4').toLowerCase() === 'ts' ? 'ts' : 'mp4';
  editChannelState.enabled = Boolean(ch.enabled);
  renderEditChannelModal();
  openModal('edit-channel-modal');
}

// ---------------------------------------------------------------------------
// VOD Explorer & Batch Queue
// ---------------------------------------------------------------------------
function renderResolutionCards() {
  const panel = $('vod-res-panel');
  const grid = $('res-cards-grid');
  if (!panel || !grid) return;
  const variants = appState.vodResolutions || [];
  if (!variants.length) {
    panel.hidden = true;
    return;
  }
  panel.hidden = false;
  $('res-count-label').textContent = variants.length + ' RESOLUSI TERSEDIA';
  $('res-active-label').textContent = appState.vodActiveRes;
  $('btn-enqueue-label').textContent = 'Kirim Batch (' + appState.vodActiveRes + ')';
  grid.innerHTML = variants
    .map((v) => {
      const val = typeof v === 'string' ? v : v.name || v.label || v.resolution || String(v);
      const active = val === appState.vodActiveRes;
      return `
        <button type="button" data-res-pick="${esc(val)}" class="rounded-cb-inner p-3 text-left transition-colors border ${active ? 'bg-cb-ink text-white border-cb-ink dark:bg-white dark:text-neutral-950' : 'bg-cb-well/70 dark:bg-white/5 border-black/10 dark:border-white/15 hover:bg-white dark:hover:bg-white/10'}">
          <div class="font-mono text-sm font-semibold">${esc(val)}</div>
          <div class="text-[11px] opacity-70 mt-0.5">${active ? 'Terpilih' : 'Klik pilih'}</div>
        </button>`;
    })
    .join('');
}

function renderVodResults() {
  const tbody = $('vod-results-tbody');
  const mobile = $('vod-mobile-list');
  const selectAll = $('vod-select-all');
  if (!tbody || !mobile) return;
  const items = appState.vodResults || [];
  $('vod-selected-count').textContent = appState.vodSelected.size + ' dipilih';

  if (selectAll) {
    selectAll.disabled = items.length === 0;
    selectAll.checked = items.length > 0 && appState.vodSelected.size === items.length;
    selectAll.indeterminate = appState.vodSelected.size > 0 && appState.vodSelected.size < items.length;
  }

  if (!items.length) {
    tbody.innerHTML =
      '<tr><td colspan="4" class="py-8 text-center text-xs text-cb-ink-muted dark:text-slate-400">Belum ada hasil VOD. Cari slug channel di atas.</td></tr>';
    mobile.innerHTML =
      '<div class="rounded-cb-inner bg-cb-well dark:bg-cb-well-dark p-4 text-center text-xs text-cb-ink-muted dark:text-slate-400">Belum ada hasil VOD.</div>';
    return;
  }

  tbody.innerHTML = items
    .map((v, idx) => {
      const checked = appState.vodSelected.has(idx) ? 'checked' : '';
      return `
        <tr class="hover:bg-cb-well/60 dark:hover:bg-white/5 transition-colors">
          <td class="py-3 pr-3"><input type="checkbox" data-vod-idx="${idx}" ${checked} class="w-4 h-4 rounded border-cb-ink/30 text-cb-ocean focus:ring-cb-ocean" /></td>
          <td class="py-3 pr-3 text-sm font-medium max-w-xs truncate" title="${esc(v.title)}">${esc(v.title)}</td>
          <td class="py-3 pr-3 font-mono text-xs text-cb-ink-muted dark:text-slate-400">${esc(v.created_at ? fmtDate(v.created_at) : '-')}</td>
          <td class="py-3 text-right font-mono text-xs tabular-nums">${esc(v.duration_text || (v.duration_seconds ? fmtDuration(v.duration_seconds) : '-'))}</td>
        </tr>`;
    })
    .join('');

  mobile.innerHTML = items
    .map((v, idx) => {
      const checked = appState.vodSelected.has(idx) ? 'checked' : '';
      return `
        <label class="rounded-cb-inner bg-cb-well/70 dark:bg-white/5 border border-black/5 dark:border-white/10 p-3 flex items-start gap-2.5 cursor-pointer">
          <input type="checkbox" data-vod-idx="${idx}" ${checked} class="mt-0.5 w-4 h-4 rounded border-cb-ink/30 text-cb-ocean focus:ring-cb-ocean" />
          <div class="min-w-0 flex-1">
            <div class="text-xs font-semibold truncate">${esc(v.title)}</div>
            <div class="font-mono text-[11px] text-cb-ink-muted dark:text-slate-400 mt-0.5">${esc(v.duration_text || (v.duration_seconds ? fmtDuration(v.duration_seconds) : '-'))}</div>
          </div>
        </label>`;
    })
    .join('');
}

function renderQueue() {
  const list = $('queue-list');
  if (!list) return;
  const items = appState.queueItems || [];
  if (!items.length) {
    list.innerHTML =
      '<div class="rounded-cb-inner bg-cb-well dark:bg-cb-well-dark p-4 text-center text-xs text-cb-ink-muted dark:text-slate-400">Antrean VOD kosong.</div>';
    return;
  }
  const labelMap = { pending: 'Menunggu', running: 'Mengunduh', done: 'Selesai', failed: 'Gagal' };
  list.innerHTML = items
    .map((item) => {
      const canDelete = item.status === 'pending' || item.status === 'failed' || item.status === 'done';
      const stLabel = labelMap[item.status] || item.status;
      return `
        <div class="rounded-cb-inner bg-cb-well/70 dark:bg-white/5 border border-black/5 dark:border-white/10 p-3 flex items-start justify-between gap-2">
          <div class="min-w-0 flex-1">
            <div class="text-xs font-semibold truncate" title="${esc(item.title)}">${esc(item.title || item.vod_url)}</div>
            <div class="font-mono text-[11px] text-cb-ink-muted dark:text-slate-400 mt-0.5">${esc(stLabel)} · ${esc(item.quality || 'best')} · ${esc((item.output_format || 'mp4').toUpperCase())}</div>
            ${item.error ? `<div class="text-[11px] text-cb-danger mt-1">${esc(item.error)}</div>` : ''}
          </div>
          ${canDelete ? `<button type="button" data-queue-del="${esc(item.queue_id)}" class="h-7 px-2.5 rounded-full bg-cb-well dark:bg-white/10 text-cb-danger text-[11px] font-semibold hover:bg-cb-danger hover:text-white transition-colors shrink-0">Hapus</button>` : ''}
        </div>`;
    })
    .join('');
}

async function refreshQueue() {
  const data = await api('/api/queue');
  appState.queueItems = data.items || [];
  renderQueue();
}

// ---------------------------------------------------------------------------
// Recordings Archive
// ---------------------------------------------------------------------------
function renderRecordings() {
  const tbody = $('recordings-tbody');
  const mobile = $('recordings-mobile-list');
  if (!tbody || !mobile) return;
  const q = appState.recordingsFilter.trim().toLowerCase();
  const filtered = (appState.recordings || []).filter((r) => !q || r.filename.toLowerCase().includes(q));
  if ($('recordings-total-sub')) {
    $('recordings-total-sub').textContent =
      (appState.recordings || []).length +
      ' file · Total ' +
      fmtSizeFromMb(appState.recordingsTotalMb) +
      '. File aktif otomatis dilindungi.';
  }

  if (!filtered.length) {
    const emptyMsg = q ? 'Tidak ada file cocok dengan filter.' : 'Belum ada file rekaman lokal.';
    tbody.innerHTML =
      '<tr><td colspan="4" class="py-8 text-center text-xs text-cb-ink-muted dark:text-slate-400">' +
      esc(emptyMsg) +
      '</td></tr>';
    mobile.innerHTML =
      '<div class="rounded-cb-inner bg-cb-well dark:bg-cb-well-dark p-4 text-center text-xs text-cb-ink-muted dark:text-slate-400">' +
      esc(emptyMsg) +
      '</div>';
    return;
  }

  tbody.innerHTML = filtered
    .map((r) => {
      const locked = Boolean(r.is_active);
      return `
        <tr class="hover:bg-cb-well/60 dark:hover:bg-white/5 transition-colors">
          <td class="py-3 pr-4 font-mono text-xs font-medium max-w-md truncate" title="${esc(r.filename)}">${esc(r.filename)}</td>
          <td class="py-3 pr-4">
            <span class="px-2.5 py-1 rounded-full text-[11px] font-semibold ${locked ? 'bg-amber-500/15 text-amber-700 dark:text-amber-300' : 'bg-emerald-600/15 text-emerald-700 dark:text-emerald-300'}">${locked ? 'Aktif' : 'Selesai'}</span>
          </td>
          <td class="py-3 pr-4 font-mono text-xs tabular-nums">${fmtSizeFromMb(r.size_mb)}</td>
          <td class="py-3 text-right whitespace-nowrap">
            ${locked ? '<span class="text-xs text-cb-ink-muted">Dilindungi</span>' : `
              <button type="button" data-rec-upload="${esc(r.filename)}" class="h-8 px-3 rounded-full bg-amber-500/15 text-amber-700 dark:text-amber-300 text-xs font-semibold inline-flex items-center mr-1.5 hover:bg-amber-500 hover:text-white transition-colors">Upload</button>
              <a href="/api/recordings/${encodeURIComponent(r.filename)}/download" class="h-8 px-3 rounded-full bg-cb-well dark:bg-white/10 text-xs font-semibold inline-flex items-center mr-1.5 hover:bg-cb-ink hover:text-white dark:hover:bg-white dark:hover:text-neutral-950 transition-colors">Unduh</a>
              <button type="button" data-rec-del="${esc(r.filename)}" class="h-8 px-3 rounded-full bg-cb-danger/10 text-cb-danger text-xs font-semibold hover:bg-cb-danger hover:text-white transition-colors">Hapus</button>
            `}
          </td>
        </tr>`;
    })
    .join('');

  mobile.innerHTML = filtered
    .map((r) => {
      const locked = Boolean(r.is_active);
      return `
        <div class="rounded-cb-inner bg-cb-well/70 dark:bg-white/5 border border-black/5 dark:border-white/10 p-3 flex flex-col gap-2">
          <div class="font-mono text-xs font-semibold break-all">${esc(r.filename)}</div>
          <div class="flex items-center justify-between gap-2">
            <span class="font-mono text-[11px] text-cb-ink-muted">${fmtSizeFromMb(r.size_mb)} · ${locked ? 'Aktif' : 'Selesai'}</span>
            ${locked ? '<span class="text-[11px] text-cb-ink-muted">Dilindungi</span>' : `
              <div class="flex items-center gap-1.5">
                <button type="button" data-rec-upload="${esc(r.filename)}" class="h-8 px-3 rounded-full bg-amber-500/15 text-amber-700 dark:text-amber-300 text-[11px] font-semibold inline-flex items-center">Upload</button>
                <a href="/api/recordings/${encodeURIComponent(r.filename)}/download" class="h-8 px-3 rounded-full bg-cb-well dark:bg-white/10 text-[11px] font-semibold inline-flex items-center">Unduh</a>
                <button type="button" data-rec-del="${esc(r.filename)}" class="h-8 px-3 rounded-full bg-cb-danger text-white text-[11px] font-semibold">Hapus</button>
              </div>
            `}
          </div>
        </div>`;
    })
    .join('');
}

async function refreshRecordings() {
  const data = await api('/api/recordings');
  appState.recordings = data.items || [];
  appState.recordingsTotalMb = Number(data.total_mb || 0);
  renderRecordings();
}

// ---------------------------------------------------------------------------
// Logs
// ---------------------------------------------------------------------------
async function refreshLogs() {
  const consoleEl = $('logs-console');
  if (!consoleEl) return;
  try {
    const data = await api('/api/logs?lines=100');
    const lines = data.lines || [];
    if ($('log-count')) $('log-count').textContent = String(lines.length);
    if (!lines.length) {
      consoleEl.innerHTML = '<div class="text-slate-400">Belum ada log tersedia.</div>';
      return;
    }
    consoleEl.innerHTML = lines.map((l) => `<div class="whitespace-pre-wrap break-words">${esc(l)}</div>`).join('');
    requestAnimationFrame(() => {
      consoleEl.scrollTop = consoleEl.scrollHeight;
    });
  } catch (err) {
    consoleEl.innerHTML = `<div class="text-rose-300">${esc(err.message)}</div>`;
  }
}

async function refreshAll() {
  try {
    await Promise.all([refreshStatus(), refreshChannels(), refreshQueue()]);
    if (appState.activePanel === 'panel-recordings') await refreshRecordings();
    if (appState.activePanel === 'panel-logs') await refreshLogs();
  } catch (err) {
    showToast(err.message, 'danger');
  }
}

// ---------------------------------------------------------------------------
// Event Wiring
// ---------------------------------------------------------------------------
document.querySelectorAll('[data-dock-tab]').forEach((btn) => {
  btn.addEventListener('click', () => switchPanel(btn.dataset.dockTab));
});
document.querySelectorAll('[data-action="toggle-theme"]').forEach((btn) => {
  btn.addEventListener('click', toggleTheme);
});
$('btn-jump-queue')?.addEventListener('click', () => switchPanel('panel-vod'));

$('btn-stop-active')?.addEventListener('click', async () => {
  try {
    const res = await api('/api/record/stop', { method: 'POST' });
    showToast(res.message || 'Perintah hentikan dikirim.');
    await refreshStatus();
  } catch (err) {
    showToast(err.message, 'danger');
  }
});

$('btn-toggle-monitor')?.addEventListener('click', async () => {
  try {
    if (appState.monitorEnabled) {
      await api('/api/monitor/stop', { method: 'POST', body: JSON.stringify({ stop_recording: false }) });
      showToast('Monitoring dihentikan.');
    } else {
      await api('/api/monitor/start', { method: 'POST', body: JSON.stringify({}) });
      showToast('Monitoring otomatis dimulai.', 'success');
    }
    await refreshStatus();
  } catch (err) {
    showToast(err.message, 'danger');
  }
});

// Mode & Format <lg-segmented>
function renderVodEstimates() {
  const listEl = $('vod-estimate-list');
  const metaEl = $('vod-estimate-meta');
  if (!listEl || !metaEl) return;
  const info = appState.vodEstimate;
  if (!info || !info.duration_seconds) {
    listEl.hidden = true;
    listEl.innerHTML = '';
    metaEl.textContent = '';
    return;
  }
  const parts = Math.max(1, Number(appState.vodSplitParts || 1));
  const partDur = info.duration_seconds / parts;
  metaEl.textContent =
    'Durasi: ' + fmtDuration(info.duration_seconds) +
    (parts > 1 ? ' · ~' + fmtDuration(partDur) + '/part (' + parts + ' part)' : ' · utuh');
  const estimates = info.estimates || [];
  if (!estimates.length) {
    listEl.hidden = true;
    listEl.innerHTML = '';
    return;
  }
  const selectedQ = ($('manual-res-select')?.value || 'best').toLowerCase();
  listEl.hidden = false;
  listEl.innerHTML = estimates
    .map((e) => {
      const totalStr = e.estimated_mb ? '~' + fmtSizeFromMb(e.estimated_mb) : '-';
      const perPartStr = e.estimated_mb && parts > 1 ? ' · ~' + fmtSizeFromMb(e.estimated_mb / parts) + '/part' : '';
      const active = e.quality.toLowerCase() === selectedQ;
      const bwTag = e.is_average ? 'avg' : 'peak';
      const fallbackTag = e.fallback_quality ? ' · via ' + e.fallback_quality : '';
      return `<div class="rounded-cb-inner px-3 py-2 border text-xs flex items-center justify-between gap-2 ${
        active
          ? 'bg-cb-ocean/10 border-cb-ocean/40 text-cb-ink dark:text-white'
          : 'bg-cb-well/70 dark:bg-white/5 border-black/5 dark:border-white/10 text-cb-ink dark:text-slate-200'
      }">
        <span class="font-mono font-semibold">${esc(e.quality)}</span>
        <span class="font-mono text-[11px] tabular-nums text-right">${esc(totalStr + perPartStr)} <span class="opacity-60">(${esc(bwTag + fallbackTag)})</span></span>
      </div>`;
    })
    .join('');
}

const KICK_VOD_URL_RE = /^https?:\/\/(?:www\.)?kick\.com\/[a-z0-9_-]+\/videos\/[a-z0-9-]+(?:\/)?(?:[?#].*)?$/i;

function applyManualMode(mode) {
  const next = mode === 'vod' ? 'vod' : 'live';
  appState.manualMode = next;
  const seg = $('record-mode-seg');
  if (seg && seg.value !== next) seg.value = next;
  $('manual-submit-label').textContent = next === 'vod' ? 'Unduh VOD' : 'Mulai Rekam';
  $('manual-url-input').placeholder =
    next === 'vod' ? 'URL VOD Kick atau tautan .m3u8' : 'https://kick.com/rezaauditore atau tautan .m3u8';
  const splitEl = $('vod-split-controls');
  if (splitEl) splitEl.hidden = next !== 'vod';
  renderVodEstimates();
}

$('record-mode-seg')?.addEventListener('change', (e) => {
  applyManualMode(e.detail?.value);
});

$('manual-url-input')?.addEventListener('input', (e) => {
  const val = e.target.value.trim();
  if (KICK_VOD_URL_RE.test(val) && appState.manualMode !== 'vod') {
    applyManualMode('vod');
  }
});

$('vod-parts-seg')?.addEventListener('change', (e) => {
  const n = parseInt(e.detail?.value || '1', 10);
  appState.vodSplitParts = Number.isFinite(n) ? Math.min(6, Math.max(1, n)) : 1;
  renderVodEstimates();
});

$('btn-estimate-vod')?.addEventListener('click', async () => {
  const url = $('manual-url-input').value.trim();
  if (!url) {
    showToast('Masukkan URL VOD terlebih dahulu.', 'danger');
    return;
  }
  const btn = $('btn-estimate-vod');
  btn.disabled = true;
  try {
    const q = $('manual-res-select').value || 'best';
    const data = await api('/api/vod/estimate?url=' + encodeURIComponent(url) + '&quality=' + encodeURIComponent(q));
    appState.vodEstimate = data;
    renderVodEstimates();
    if (!data.duration_seconds) {
      showToast('Durasi VOD tidak ditemukan pada playlist.', 'danger');
    } else {
      showToast('Estimasi ukuran VOD diperbarui.', 'success');
    }
  } catch (err) {
    appState.vodEstimate = null;
    renderVodEstimates();
    showToast(err.message, 'danger');
  } finally {
    btn.disabled = false;
  }
});

$('record-format-seg')?.addEventListener('change', (e) => {
  appState.manualFormat = e.detail?.value === 'ts' ? 'ts' : 'mp4';
});

$('manual-record-form')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const url = $('manual-url-input').value.trim();
  if (!url) return;
  try {
    await api('/api/record/start', {
      method: 'POST',
      body: JSON.stringify({
        mode: appState.manualMode,
        url,
        quality: $('manual-res-select').value || 'best',
        output_format: appState.manualFormat,
        split_parts: appState.manualMode === 'vod' ? Number(appState.vodSplitParts || 1) : 1,
      }),
    });
    $('manual-url-input').value = '';
    appState.vodEstimate = null;
    renderVodEstimates();
    showToast(appState.manualMode === 'vod' ? 'Unduhan VOD dimulai.' : 'Perekaman live dimulai.', 'success');
    await refreshStatus();
  } catch (err) {
    showToast(err.message, 'danger');
  }
});

// Channels modal & actions
$('btn-open-add-channel')?.addEventListener('click', () => openModal('add-channel-modal'));
$('btn-close-add-channel')?.addEventListener('click', () => closeModal('add-channel-modal'));
$('add-channel-form')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const slugInput = $('new-channel-slug').value.trim();
  if (!slugInput) return;
  try {
    await api('/api/channels', {
      method: 'POST',
      body: JSON.stringify({
        url_or_slug: slugInput,
        quality: $('new-channel-quality').value || 'best',
        output_format: $('new-channel-format').value || 'mp4',
        enabled: $('new-channel-auto').checked,
      }),
    });
    $('new-channel-slug').value = '';
    closeModal('add-channel-modal');
    showToast('Channel ditambahkan.', 'success');
    await refreshChannels();
  } catch (err) {
    showToast(err.message, 'danger');
  }
});
async function handleChannelSwitchChange(e) {
  const sw = e.target.closest('lg-switch[data-ch-toggle]');
  if (!sw) return;
  const slug = sw.dataset.chToggle;
  const nextEnabled = Boolean(sw.checked);
  try {
    await api('/api/channels/' + encodeURIComponent(slug), {
      method: 'PUT',
      body: JSON.stringify({ enabled: nextEnabled }),
    });
    showToast(slug + ' ' + (nextEnabled ? 'diaktifkan' : 'dinonaktifkan') + '.');
    await refreshChannels();
  } catch (err) {
    sw.checked = !nextEnabled;
    showToast(err.message, 'danger');
  }
}

$('channels-tbody')?.addEventListener('click', handleChannelAction);
$('channels-mobile-list')?.addEventListener('click', handleChannelAction);
$('channels-tbody')?.addEventListener('change', handleChannelSwitchChange);
$('channels-mobile-list')?.addEventListener('change', handleChannelSwitchChange);

// Edit Channel Modal events
$('btn-close-edit-channel')?.addEventListener('click', () => closeModal('edit-channel-modal'));
$('edit-channel-modal')?.addEventListener('click', (e) => {
  if (e.target.id === 'edit-channel-modal') closeModal('edit-channel-modal');
});
$('edit-res-grid')?.addEventListener('click', (e) => {
  const btn = e.target.closest('[data-edit-res]');
  if (!btn) return;
  editChannelState.res = btn.dataset.editRes;
  renderEditChannelModal();
});
$('edit-fps-grid')?.addEventListener('click', (e) => {
  const btn = e.target.closest('[data-edit-fps]');
  if (!btn || btn.disabled) return;
  editChannelState.fps = btn.dataset.editFps;
  renderEditChannelModal();
});
$('edit-format-grid')?.addEventListener('click', (e) => {
  const btn = e.target.closest('[data-edit-format]');
  if (!btn) return;
  editChannelState.format = btn.dataset.editFormat;
  renderEditChannelModal();
});
$('edit-channel-auto')?.addEventListener('change', (e) => {
  editChannelState.enabled = Boolean(e.target.checked);
});
$('edit-channel-form')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  if (!editChannelState.slug) return;
  const saveBtn = $('btn-save-edit-channel');
  if (saveBtn) saveBtn.disabled = true;
  try {
    await api('/api/channels/' + encodeURIComponent(editChannelState.slug), {
      method: 'PUT',
      body: JSON.stringify({
        quality: buildEditQuality(),
        output_format: editChannelState.format,
        enabled: Boolean($('edit-channel-auto')?.checked),
      }),
    });
    closeModal('edit-channel-modal');
    showToast('Pengaturan ' + editChannelState.slug + ' diperbarui.', 'success');
    await refreshChannels();
  } catch (err) {
    showToast(err.message, 'danger');
  } finally {
    if (saveBtn) saveBtn.disabled = false;
  }
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && $('edit-channel-modal') && !$('edit-channel-modal').hidden) {
    closeModal('edit-channel-modal');
  }
});

// VOD events
$('vod-search-form')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const slug = $('vod-search-input').value.trim();
  if (!slug) {
    showToast('Masukkan slug channel Kick terlebih dahulu.', 'danger');
    return;
  }
  try {
    const data = await api('/api/vod/list?channel=' + encodeURIComponent(slug));
    appState.vodResults = data.items || [];
    appState.vodSelected.clear();
    $('vod-result-slug').textContent = data.channel || slug;
    renderVodResults();
    showToast(data.message || appState.vodResults.length + ' VOD ditemukan.');
  } catch (err) {
    appState.vodResults = [];
    renderVodResults();
    showToast(err.message, 'danger');
  }
});

$('btn-check-res')?.addEventListener('click', async () => {
  const firstIdx = [...appState.vodSelected][0];
  const selectedVod = firstIdx !== undefined ? appState.vodResults[firstIdx] : appState.vodResults[0];
  const rawInput = $('vod-search-input').value.trim();
  const targetUrl = (selectedVod && selectedVod.vod_url) || (rawInput.startsWith('http') ? rawInput : '');
  if (!targetUrl) {
    showToast('Cari VOD terlebih dahulu atau masukkan URL VOD/.m3u8.', 'danger');
    return;
  }
  try {
    const data = await api('/api/vod/resolutions?url=' + encodeURIComponent(targetUrl));
    appState.vodResolutions = data.variants || [];
    if (appState.vodResolutions.length) {
      const first = appState.vodResolutions[0];
      appState.vodActiveRes = typeof first === 'string' ? first : first.name || first.label || first.resolution || 'best';
    }
    renderResolutionCards();
    showToast(appState.vodResolutions.length + ' resolusi ditemukan.');
  } catch (err) {
    showToast(err.message, 'danger');
  }
});

$('res-cards-grid')?.addEventListener('click', (e) => {
  const btn = e.target.closest('[data-res-pick]');
  if (!btn) return;
  appState.vodActiveRes = btn.dataset.resPick;
  renderResolutionCards();
});

function handleVodCheck(e) {
  const cb = e.target.closest('[data-vod-idx]');
  if (!cb) return;
  const idx = Number(cb.dataset.vodIdx);
  if (cb.checked) appState.vodSelected.add(idx);
  else appState.vodSelected.delete(idx);
  renderVodResults();
}
$('vod-results-tbody')?.addEventListener('change', handleVodCheck);
$('vod-mobile-list')?.addEventListener('change', handleVodCheck);

$('vod-select-all')?.addEventListener('change', (e) => {
  appState.vodSelected.clear();
  if (e.target.checked) {
    appState.vodResults.forEach((_, idx) => appState.vodSelected.add(idx));
  }
  renderVodResults();
});

$('btn-enqueue-batch')?.addEventListener('click', async () => {
  const picked = [...appState.vodSelected]
    .sort((a, b) => a - b)
    .map((idx) => appState.vodResults[idx])
    .filter(Boolean);
  if (!picked.length) {
    showToast('Pilih minimal satu VOD untuk dikirim ke antrean.', 'danger');
    return;
  }
  try {
    const res = await api('/api/queue/submit', {
      method: 'POST',
      body: JSON.stringify({
        items: picked.map((v) => ({
          vod_url: v.vod_url,
          title: v.title,
          channel_slug: v.channel_slug,
        })),
        quality: appState.vodActiveRes || 'best',
        output_format: appState.manualFormat || 'mp4',
      }),
    });
    appState.vodSelected.clear();
    renderVodResults();
    showToast((res.added || picked.length) + ' VOD dikirim ke antrean.', 'success');
    await refreshQueue();
    await refreshStatus();
  } catch (err) {
    showToast(err.message, 'danger');
  }
});

$('queue-list')?.addEventListener('click', async (e) => {
  const btn = e.target.closest('[data-queue-del]');
  if (!btn) return;
  try {
    await api('/api/queue/' + encodeURIComponent(btn.dataset.queueDel), { method: 'DELETE' });
    showToast('Item antrean dihapus.');
    await refreshQueue();
    await refreshStatus();
  } catch (err) {
    showToast(err.message, 'danger');
  }
});

$('btn-clear-queue')?.addEventListener('click', async () => {
  try {
    const res = await api('/api/queue/clear', { method: 'POST' });
    showToast((res.removed || 0) + ' item selesai dibersihkan.');
    await refreshQueue();
    await refreshStatus();
  } catch (err) {
    showToast(err.message, 'danger');
  }
});

// Recordings events
$('recordings-filter-input')?.addEventListener('input', (e) => {
  appState.recordingsFilter = e.target.value || '';
  renderRecordings();
});

async function handleRecordingActionClick(e) {
  const uploadBtn = e.target.closest('[data-rec-upload]');
  if (uploadBtn) {
    const fn = uploadBtn.dataset.recUpload;
    uploadBtn.disabled = true;
    try {
      const res = await api('/api/recordings/' + encodeURIComponent(fn) + '/upload', { method: 'POST' });
      showToast(res.message || 'Upload IA dimulai.', 'success');
      await refreshStatus();
    } catch (err) {
      showToast(err.message, 'danger');
    } finally {
      uploadBtn.disabled = false;
    }
    return;
  }
  const btn = e.target.closest('[data-rec-del]');
  if (!btn) return;
  appState.pendingDeleteFilename = btn.dataset.recDel;
  $('delete-filename').textContent = appState.pendingDeleteFilename;
  openModal('delete-modal');
}
$('recordings-tbody')?.addEventListener('click', handleRecordingActionClick);
$('recordings-mobile-list')?.addEventListener('click', handleRecordingActionClick);
$('btn-cancel-delete')?.addEventListener('click', () => {
  appState.pendingDeleteFilename = null;
  closeModal('delete-modal');
});
$('btn-confirm-delete')?.addEventListener('click', async () => {
  const fn = appState.pendingDeleteFilename;
  if (!fn) return;
  try {
    const res = await api('/api/recordings/' + encodeURIComponent(fn), { method: 'DELETE' });
    showToast('File dihapus (' + fmtSizeFromMb(res.freed_mb || 0) + ' bebas).', 'success');
    closeModal('delete-modal');
    appState.pendingDeleteFilename = null;
    await refreshRecordings();
    await refreshStatus();
  } catch (err) {
    showToast(err.message, 'danger');
  }
});

// Logs refresh
$('btn-refresh-logs')?.addEventListener('click', refreshLogs);

// Auth events
$('pin-form')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const errEl = $('pin-error');
  errEl.hidden = true;
  try {
    await api('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ pin: $('pin-input').value }),
    });
    $('pin-input').value = '';
    showLogin(false);
    $('btn-logout').hidden = false;
    await refreshAll();
    if (!appState.pollTimer) appState.pollTimer = setInterval(refreshAll, 5000);
  } catch (err) {
    errEl.textContent = err.message;
    errEl.hidden = false;
  }
});

$('btn-logout')?.addEventListener('click', async () => {
  try {
    await api('/api/auth/logout', { method: 'POST' });
    if (appState.pollTimer) {
      clearInterval(appState.pollTimer);
      appState.pollTimer = null;
    }
    if (appState.monitorCountdownTimer) {
      clearInterval(appState.monitorCountdownTimer);
      appState.monitorCountdownTimer = null;
    }
    showLogin(true);
  } catch (err) {
    showToast(err.message, 'danger');
  }
});

// Boot
async function boot() {
  syncThemeIcons();
  switchPanel('panel-monitor');
  renderChannels();
  renderVodResults();
  renderQueue();
  renderRecordings();
  try {
    const me = await api('/api/auth/me');
    const logoutBtn = $('btn-logout');
    if (logoutBtn) logoutBtn.hidden = !me.auth_required;
    if (me.auth_required && !me.authenticated) {
      showLogin(true);
      return;
    }
    showLogin(false);
    await refreshAll();
    if (!appState.pollTimer) appState.pollTimer = setInterval(refreshAll, 5000);
  } catch (err) {
    showToast(err.message, 'danger');
  }
}

boot();

      // Liquid Glass Optical Engine — SVG refraction lens for dock pill only;
      // tiles and panes stay on GPU-composited CSS backdrop blur for smooth high-FPS scrolling.
      // -----------------------------------------------------------------------
      (function initLiquidGlassOptics() {
        const root = document.documentElement;
        root.style.setProperty('--lg-pill-filter', 'blur(16px) saturate(160%)');
        root.style.setProperty('--lg-tile-filter', 'blur(12px) saturate(145%)');
        root.style.setProperty('--lg-pane-filter', 'blur(12px) saturate(145%)');

        const defsEl = document.getElementById('lg-svg-defs');
        if (!defsEl) return;

        // Chromium-only SVG backdrop-filter support; other browsers keep CSS blur fallback
        const ua = navigator.userAgent || '';
        const isChromium = (/Chrome|Chromium|Edg\//.test(ua) && !/OPR\//.test(ua)) || /OPR\//.test(ua);
        if (!isChromium) return;

        function buildDisplacementMap(w, h, radius, bezel, curvature) {
          const canvas = document.createElement('canvas');
          canvas.width = w;
          canvas.height = h;
          const ctx = canvas.getContext('2d');
          const img = ctx.createImageData(w, h);
          const data = img.data;
          const hw = w / 2, hh = h / 2;
          const r = Math.min(radius, hw, hh);
          const bw = Math.max(4, Math.min(hw, hh) * bezel);

          for (let y = 0; y < h; y++) {
            for (let x = 0; x < w; x++) {
              const px = x + 0.5 - hw;
              const py = y + 0.5 - hh;
              const ax = Math.abs(px) - (hw - r);
              const ay = Math.abs(py) - (hh - r);
              const ox = Math.max(ax, 0);
              const oy = Math.max(ay, 0);
              const outsideDist = Math.hypot(ox, oy);
              const insideDist = Math.min(Math.max(ax, ay), 0);
              const sdf = outsideDist + insideDist - r;

              let dx = 0, dy = 0;
              if (sdf <= 0 && sdf > -bw) {
                const t = 1 + sdf / bw;
                const mag = Math.pow(Math.max(0, Math.min(1, t)), Math.max(1, curvature * 0.65));
                let nx = 0, ny = 0;
                if (outsideDist > 0.0001) {
                  nx = (ox / outsideDist) * Math.sign(px);
                  ny = (oy / outsideDist) * Math.sign(py);
                } else if (ax > ay) {
                  nx = Math.sign(px);
                } else {
                  ny = Math.sign(py);
                }
                dx = -nx * mag;
                dy = -ny * mag;
              }
              const idx = (y * w + x) * 4;
              data[idx] = Math.round(128 + dx * 127);
              data[idx + 1] = Math.round(128 + dy * 127);
              data[idx + 2] = 128;
              data[idx + 3] = 255;
            }
          }
          ctx.putImageData(img, 0, 0);
          return canvas.toDataURL('image/png');
        }

        function createLensFilter(id, opts) {
          const mapUrl = buildDisplacementMap(opts.w, opts.h, opts.radius, opts.bezel, opts.curvature);
          const sG = opts.refraction;
          const sR = +(sG * (1 + opts.chroma)).toFixed(2);
          const sB = +(sG * (1 - opts.chroma)).toFixed(2);
          const blurNode = opts.blur > 0
            ? `<feGaussianBlur in="refract" stdDeviation="${opts.blur}" result="final"/>`
            : `<feOffset in="refract" dx="0" dy="0" result="final"/>`;

          return `
            <filter id="${id}" x="-15%" y="-15%" width="130%" height="130%" color-interpolation-filters="sRGB">
              <feImage href="${mapUrl}" x="0" y="0" width="100%" height="100%" preserveAspectRatio="none" result="lgMap"/>
              <feDisplacementMap in="SourceGraphic" in2="lgMap" scale="${sR}" xChannelSelector="R" yChannelSelector="G" result="dispR"/>
              <feColorMatrix in="dispR" type="matrix" values="1 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 1 0" result="chR"/>
              <feDisplacementMap in="SourceGraphic" in2="lgMap" scale="${sG}" xChannelSelector="R" yChannelSelector="G" result="dispG"/>
              <feColorMatrix in="dispG" type="matrix" values="0 0 0 0 0  0 1 0 0 0  0 0 0 0 0  0 0 0 1 0" result="chG"/>
              <feDisplacementMap in="SourceGraphic" in2="lgMap" scale="${sB}" xChannelSelector="R" yChannelSelector="G" result="dispB"/>
              <feColorMatrix in="dispB" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 1 0 0  0 0 0 1 0" result="chB"/>
              <feBlend in="chR" in2="chG" mode="screen" result="chRG"/>
              <feBlend in="chRG" in2="chB" mode="screen" result="refract"/>
              ${blurNode}
            </filter>`;
        }

        try {
          defsEl.innerHTML = createLensFilter('lg-filter-pill', {
            w: 226,
            h: 156,
            radius: 80,
            refraction: 28,
            bezel: 0.6,
            curvature: 4,
            chroma: 0.15,
            blur: 0,
          });
          root.style.setProperty('--lg-pill-filter', 'url(#lg-filter-pill) brightness(1.03) saturate(135%)');
        } catch (err) {
          // Keep CSS blur fallback
        }
      })();

      // Pointer-reactive specular reflection (clears cleanly on pointerleave / blur / touch)
      (function initSpecularTracking() {
        if (window.matchMedia && window.matchMedia('(pointer: coarse)').matches) return;

        const targets = [];
        document.querySelectorAll('.lsdt-glass').forEach((el) => {
          if (!el.querySelector('.lsdt-spot')) {
            const spot = document.createElement('div');
            spot.className = 'lsdt-spot';
            el.appendChild(spot);
          }
          targets.push(el);
        });
        document.querySelectorAll('.cb-glass-pane').forEach((el) => targets.push(el));

        function clearSpot(el) {
          el.style.setProperty('--lg-spot-o', '0');
        }

        targets.forEach((el) => {
          const host = el.classList.contains('lsdt-glass') ? el.parentElement || el : el;
          let moveRaf = null, lastX = 0, lastY = 0;
          host.addEventListener('pointermove', (e) => {
            if (e.pointerType !== 'mouse') return;
            lastX = e.clientX;
            lastY = e.clientY;
            if (moveRaf) return;
            moveRaf = requestAnimationFrame(() => {
              moveRaf = null;
              const rect = el.getBoundingClientRect();
              const x = Math.max(0, Math.min(rect.width, lastX - rect.left));
              const y = Math.max(0, Math.min(rect.height, lastY - rect.top));
              el.style.setProperty('--lg-mx', x.toFixed(1) + 'px');
              el.style.setProperty('--lg-my', y.toFixed(1) + 'px');
              el.style.setProperty('--lg-spot-o', '1');
            });
          }, { passive: true });
          host.addEventListener('pointerleave', () => clearSpot(el));
          host.addEventListener('pointercancel', () => clearSpot(el));
        });

        // Safety reset if user switches tabs/windows or leaves viewport while hovering
        document.addEventListener('mouseleave', () => targets.forEach(clearSpot));
        window.addEventListener('blur', () => targets.forEach(clearSpot));
      })();

      // -----------------------------------------------------------------------
      // Custom Liquid Glass Dropdown Controller
      // -----------------------------------------------------------------------
      (function initLiquidDropdowns() {
        const selects = document.querySelectorAll('.lg-select');
        function closeAll(except) {
          selects.forEach((s) => {
            if (s === except) return;
            s.classList.remove('is-open');
            const tr = s.querySelector('.lg-select-trigger');
            if (tr) tr.setAttribute('aria-expanded', 'false');
          });
        }
        selects.forEach((sel) => {
          const trigger = sel.querySelector('.lg-select-trigger');
          const valueSpan = sel.querySelector('.lg-select-value');
          const hiddenInput = sel.querySelector('input[type="hidden"]');
          const options = sel.querySelectorAll('.lg-select-option');
          if (!trigger || !valueSpan || !hiddenInput) return;

          trigger.addEventListener('click', (e) => {
            e.stopPropagation();
            const willOpen = !sel.classList.contains('is-open');
            closeAll(sel);
            sel.classList.toggle('is-open', willOpen);
            trigger.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
          });

          options.forEach((opt) => {
            opt.addEventListener('click', (e) => {
              e.stopPropagation();
              const val = opt.dataset.value;
              const lbl = opt.dataset.label || val;
              hiddenInput.value = val;
              valueSpan.textContent = lbl;
              options.forEach((o) => {
                const active = o === opt;
                o.classList.toggle('is-selected', active);
                o.setAttribute('aria-selected', active ? 'true' : 'false');
                const chk = o.querySelector('.lg-check');
                if (chk) chk.classList.toggle('opacity-0', !active);
              });
              closeAll();
            });
          });
        });

        document.addEventListener('click', () => closeAll());
        document.addEventListener('keydown', (e) => {
          if (e.key === 'Escape') closeAll();
        });
      })();
})();
