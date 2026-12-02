/* ==========================================================================
   AgeRT Project Landing Page — Native Interactive Controller
   Zero external dependencies. Handles default-dark theme sync, language-link
   resolution, Hero Canvas 2D network, spotlight & 3D tilt, architecture SVG
   lightbox, Web UI rail sandbox, HookPoint & Registry source probes, plugin
   JSON assembler, sliding front-end tabs, model provider preview, and copy.
   ========================================================================== */

(() => {
  'use strict';

  const isZh = (document.documentElement.lang || '').toLowerCase().startsWith('zh');
  const root = document.documentElement;
  const reducedQuery = window.matchMedia('(prefers-reduced-motion: reduce)');
  const finePointerQuery = window.matchMedia('(pointer: fine)');

  function prefersReducedMotion() {
    return reducedQuery.matches;
  }

  /* ---------- Utilities ---------- */

  function esc(str) {
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function highlightJson(obj) {
    const raw = JSON.stringify(obj, null, 2);
    return raw.replace(
      /("(?:\\.|[^"\\])*")(?=\s*:)|("(?:\\.|[^"\\])*")|\b(true|false|null)\b|(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)/g,
      (match, key, str, bool, num) => {
        if (key) {
          const escaped = esc(key);
          if (key === '"type"') return `<span class="tok-f">${escaped}</span>`;
          return `<span class="tok-k">${escaped}</span>`;
        }
        if (str) return `<span class="tok-s">${esc(str)}</span>`;
        if (bool || num) return `<span class="tok-n">${bool || num}</span>`;
        return match;
      }
    );
  }

  async function copyText(text, btn) {
    try {
      let copied = false;
      if (navigator.clipboard && navigator.clipboard.writeText) {
        try {
          await navigator.clipboard.writeText(text);
          copied = true;
        } catch (_) {
          copied = false;
        }
      }
      if (!copied) {
        const ta = document.createElement('textarea');
        ta.value = text;
        ta.setAttribute('readonly', '');
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        ta.style.pointerEvents = 'none';
        document.body.appendChild(ta);
        try {
          ta.select();
          copied = Boolean(document.execCommand('copy'));
        } finally {
          ta.remove();
        }
      }
      if (!copied) return;
      const labelEl = btn.querySelector('.copy-label') || btn;
      const prev = btn.dataset.label || labelEl.textContent;
      btn.dataset.label = prev;
      labelEl.textContent = isZh ? '已复制' : 'Copied';
      btn.classList.add('copied');
      clearTimeout(btn._timer);
      btn._timer = setTimeout(() => {
        labelEl.textContent = prev;
        btn.classList.remove('copied');
      }, 1600);
    } catch (_) {
      /* Ignore clipboard errors in restricted frames */
    }
  }

  /* ---------- Theme & Architecture SVG Sync ---------- */

  const inHtmls = /\/htmls\/[^/]*$/i.test(window.location.pathname);
  const srcsBase = inHtmls ? '../srcs' : './srcs';

  function currentTheme() {
    return root.dataset.theme === 'light' ? 'light' : 'dark';
  }

  function syncThemeAssets() {
    const theme = currentTheme();
    const src = theme === 'dark'
      ? `${srcsBase}/agert-architecture-dark.svg`
      : `${srcsBase}/agert-architecture-light.svg`;
    document.querySelectorAll('.arch-img').forEach((img) => {
      if (img.getAttribute('src') !== src) img.setAttribute('src', src);
    });
    document.querySelectorAll('img[data-theme-src]').forEach((img) => {
      const themed = `${srcsBase}/${img.dataset.themeSrc}-${theme}.svg`;
      if (img.getAttribute('src') !== themed) img.setAttribute('src', themed);
    });
    const toggle = document.getElementById('theme-toggle');
    if (toggle) {
      const nextLabel = theme === 'dark'
        ? (isZh ? '切换到浅色主题' : 'Switch to light theme')
        : (isZh ? '切换到深色主题' : 'Switch to dark theme');
      toggle.setAttribute('title', nextLabel);
      toggle.setAttribute('aria-label', nextLabel);
    }
  }

  function initTheme(onThemeChange) {
    if (root.dataset.theme !== 'light' && root.dataset.theme !== 'dark') {
      root.dataset.theme = 'dark';
    }
    syncThemeAssets();
    const toggle = document.getElementById('theme-toggle');
    if (toggle) {
      toggle.addEventListener('click', () => {
        const next = currentTheme() === 'dark' ? 'light' : 'dark';
        root.dataset.theme = next;
        try { localStorage.setItem('agert-theme', next); } catch (_) {}
        syncThemeAssets();
        if (typeof onThemeChange === 'function') onThemeChange();
      });
    }
  }

  /* ---------- Smart Language Link Resolution ---------- */

  function initLangLinks() {
    document.querySelectorAll('[data-lang-link]').forEach((a) => {
      const baseHref = inHtmls
        ? (a.dataset.langLink === 'zh' ? './agert_zh.html' : './agert.html')
        : (a.dataset.langLink === 'zh' ? './index_zh.html' : './index.html');
      a.setAttribute('href', baseHref);
      a.addEventListener('click', () => {
        if (baseHref) {
          a.setAttribute('href', window.location.hash ? `${baseHref}${window.location.hash}` : baseHref);
        }
      });
    });
  }

  /* ---------- Nav Scroll Progress, Scroll Spy & Reveal ---------- */

  function initChrome() {
    const nav = document.querySelector('header.nav');
    const bar = document.querySelector('.nav-progress');
    const links = Array.from(document.querySelectorAll('.nav-links a[href^="#"]'));
    const sections = links
      .map((a) => document.querySelector(a.getAttribute('href')))
      .filter(Boolean);

    function onScroll() {
      const y = window.scrollY || 0;
      if (nav) nav.classList.toggle('scrolled', y > 10);
      if (bar) {
        const max = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
        bar.style.transform = `scaleX(${Math.min(1, Math.max(0, y / max))})`;
      }
      if (sections.length) {
        let activeId = '';
        for (const sec of sections) {
          if (sec.getBoundingClientRect().top <= 140) activeId = sec.id;
        }
        if (y > 0 && window.innerHeight + y >= document.documentElement.scrollHeight - 8) {
          activeId = sections[sections.length - 1].id;
        }
        links.forEach((a) => {
          a.classList.toggle('active', Boolean(activeId) && a.getAttribute('href') === `#${activeId}`);
        });
      }
    }

    window.addEventListener('scroll', onScroll, { passive: true });
    onScroll();

    const reveals = document.querySelectorAll('.reveal');
    if ('IntersectionObserver' in window) {
      const io = new IntersectionObserver(
        (entries) => {
          entries.forEach((entry) => {
            if (entry.isIntersecting) {
              entry.target.classList.add('visible');
              io.unobserve(entry.target);
            }
          });
        },
        { threshold: 0.08, rootMargin: '0px 0px -30px 0px' }
      );
      reveals.forEach((el) => io.observe(el));
    } else {
      reveals.forEach((el) => el.classList.add('visible'));
    }
  }

  /* ---------- Architecture Lightbox ---------- */

  function initLightbox() {
    const box = document.getElementById('arch-lightbox');
    const stage = document.getElementById('arch-stage');
    const openBtn = document.getElementById('arch-expand');
    const closeBtn = document.getElementById('arch-close');
    if (!box) return;

    let lastFocus = null;
    function open() {
      if (!box.hidden) return;
      lastFocus = document.activeElement;
      box.hidden = false;
      document.body.style.overflow = 'hidden';
      if (closeBtn) closeBtn.focus();
    }
    function close() {
      if (box.hidden) return;
      box.hidden = true;
      document.body.style.overflow = '';
      if (lastFocus && lastFocus.focus) lastFocus.focus();
    }

    if (stage) {
      stage.addEventListener('click', open);
      stage.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          open();
        }
      });
    }
    if (openBtn) openBtn.addEventListener('click', open);
    if (closeBtn) closeBtn.addEventListener('click', close);
    box.addEventListener('click', (e) => {
      if (e.target === box) close();
    });
    document.addEventListener('keydown', (e) => {
      if (box.hidden) return;
      if (e.key === 'Escape') {
        close();
      } else if (e.key === 'Tab' && closeBtn) {
        e.preventDefault();
        closeBtn.focus();
      }
    });
  }

  /* ---------- Hero Ambient Canvas Network ---------- */

  function initHeroCanvas() {
    const hero = document.getElementById('hero');
    const canvas = document.getElementById('hero-canvas');
    if (!hero || !canvas || !canvas.getContext) return () => {};
    const ctx = canvas.getContext('2d');
    if (!ctx) return () => {};

    let width = 0;
    let height = 0;
    let dpr = 1;
    let nodes = [];
    let pulses = [];
    let rafId = 0;
    let inView = true;
    let pointer = { x: -9999, y: -9999, active: false };
    let palette = { accent: '#35c2b1', iris: '#9d96f5', isLight: false };

    function readPalette() {
      const styles = getComputedStyle(root);
      palette = {
        accent: styles.getPropertyValue('--accent').trim() || '#35c2b1',
        iris: styles.getPropertyValue('--iris').trim() || '#9d96f5',
        isLight: currentTheme() === 'light'
      };
    }

    function seedNodes() {
      const count = width < 680 ? 22 : (width < 1040 ? 32 : 42);
      nodes = Array.from({ length: count }, (_, idx) => ({
        x: Math.random() * width,
        y: Math.random() * height,
        vx: (Math.random() - 0.5) * 0.34,
        vy: (Math.random() - 0.5) * 0.34,
        r: idx % 5 === 0 ? 2.3 : 1.5,
        iris: idx % 3 === 0
      }));
      pulses = [];
    }

    function resize() {
      const rect = hero.getBoundingClientRect();
      width = Math.max(1, Math.floor(rect.width));
      height = Math.max(1, Math.floor(rect.height));
      dpr = Math.min(2, window.devicePixelRatio || 1);
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      if (!nodes.length) {
        seedNodes();
      } else {
        nodes.forEach((n) => {
          if (n.x > width) n.x = Math.random() * width;
          if (n.y > height) n.y = Math.random() * height;
        });
      }
      drawFrame(false);
    }

    function drawFrame(stepPhysics) {
      ctx.clearRect(0, 0, width, height);
      const maxDist = width < 680 ? 120 : 155;
      const lineAlphaBase = palette.isLight ? 0.14 : 0.2;
      const nodeAlpha = palette.isLight ? 0.52 : 0.72;

      if (stepPhysics) {
        for (let i = 0; i < nodes.length; i += 1) {
          const n = nodes[i];
          if (pointer.active) {
            const dx = pointer.x - n.x;
            const dy = pointer.y - n.y;
            const distSq = dx * dx + dy * dy;
            if (distSq > 25 && distSq < 28000) {
              const force = 0.00055 * (1 - distSq / 28000);
              n.vx += dx * force;
              n.vy += dy * force;
            }
          }
          n.vx *= 0.992;
          n.vy *= 0.992;
          const speed = Math.hypot(n.vx, n.vy);
          if (speed > 0.72) {
            n.vx = (n.vx / speed) * 0.72;
            n.vy = (n.vy / speed) * 0.72;
          } else if (speed < 0.12) {
            n.vx += (Math.random() - 0.5) * 0.04;
            n.vy += (Math.random() - 0.5) * 0.04;
          }
          n.x += n.vx;
          n.y += n.vy;
          if (n.x < 12 || n.x > width - 12) n.vx *= -1;
          if (n.y < 12 || n.y > height - 12) n.vy *= -1;
          n.x = Math.max(8, Math.min(width - 8, n.x));
          n.y = Math.max(8, Math.min(height - 8, n.y));
        }
      }

      const activeEdges = [];
      for (let i = 0; i < nodes.length; i += 1) {
        const a = nodes[i];
        for (let j = i + 1; j < nodes.length; j += 1) {
          const b = nodes[j];
          const dx = b.x - a.x;
          const dy = b.y - a.y;
          const dist = Math.hypot(dx, dy);
          if (dist < maxDist) {
            const alpha = (1 - dist / maxDist) * lineAlphaBase;
            ctx.save();
            ctx.globalAlpha = alpha;
            ctx.strokeStyle = (a.iris || b.iris) ? palette.iris : palette.accent;
            ctx.lineWidth = 1;
            ctx.beginPath();
            ctx.moveTo(a.x, a.y);
            ctx.lineTo(b.x, b.y);
            ctx.stroke();
            ctx.restore();
            if (stepPhysics && pulses.length < 10 && Math.random() < 0.0025) {
              activeEdges.push([a, b]);
            }
          }
        }
      }

      if (stepPhysics && activeEdges.length) {
        const pair = activeEdges[Math.floor(Math.random() * activeEdges.length)];
        pulses.push({ a: pair[0], b: pair[1], t: 0, iris: pair[0].iris || pair[1].iris });
      }

      if (stepPhysics && pulses.length) {
        for (let i = pulses.length - 1; i >= 0; i -= 1) {
          const p = pulses[i];
          p.t += 0.024;
          if (p.t >= 1) {
            pulses.splice(i, 1);
            continue;
          }
          const px = p.a.x + (p.b.x - p.a.x) * p.t;
          const py = p.a.y + (p.b.y - p.a.y) * p.t;
          ctx.save();
          ctx.globalAlpha = Math.sin(p.t * Math.PI) * 0.9;
          ctx.fillStyle = p.iris ? palette.iris : palette.accent;
          ctx.beginPath();
          ctx.arc(px, py, 2.2, 0, Math.PI * 2);
          ctx.fill();
          ctx.restore();
        }
      }

      for (let i = 0; i < nodes.length; i += 1) {
        const n = nodes[i];
        ctx.save();
        ctx.globalAlpha = nodeAlpha;
        ctx.fillStyle = n.iris ? palette.iris : palette.accent;
        ctx.beginPath();
        ctx.arc(n.x, n.y, n.r, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      }
    }

    function stopLoop() {
      if (rafId) {
        cancelAnimationFrame(rafId);
        rafId = 0;
      }
    }

    function tick() {
      if (!inView || document.hidden || prefersReducedMotion()) {
        rafId = 0;
        return;
      }
      drawFrame(true);
      rafId = requestAnimationFrame(tick);
    }

    function startLoop() {
      if (prefersReducedMotion()) {
        stopLoop();
        drawFrame(false);
        return;
      }
      if (!rafId && inView && !document.hidden) {
        rafId = requestAnimationFrame(tick);
      }
    }

    hero.addEventListener('pointermove', (e) => {
      if (prefersReducedMotion()) return;
      const rect = hero.getBoundingClientRect();
      pointer.x = e.clientX - rect.left;
      pointer.y = e.clientY - rect.top;
      pointer.active = true;
    }, { passive: true });

    hero.addEventListener('pointerleave', () => {
      pointer.active = false;
    });

    if ('IntersectionObserver' in window) {
      const io = new IntersectionObserver((entries) => {
        entries.forEach((entry) => {
          inView = entry.isIntersecting;
          if (inView) startLoop();
          else stopLoop();
        });
      }, { threshold: 0.02 });
      io.observe(hero);
    }

    document.addEventListener('visibilitychange', () => {
      if (document.hidden) stopLoop();
      else startLoop();
    });

    if ('ResizeObserver' in window) {
      const ro = new ResizeObserver(resize);
      ro.observe(hero);
    } else {
      window.addEventListener('resize', resize, { passive: true });
    }

    if (reducedQuery.addEventListener) {
      reducedQuery.addEventListener('change', () => {
        if (prefersReducedMotion()) {
          stopLoop();
          drawFrame(false);
        } else {
          startLoop();
        }
      });
    }

    readPalette();
    resize();
    startLoop();

    return () => {
      readPalette();
      drawFrame(false);
    };
  }

  /* ---------- Pointer Spotlight & 3D Perspective Tilt ---------- */

  function initSpotlightAndTilt() {
    if (!finePointerQuery.matches) return;

    const spotTargets = Array.from(document.querySelectorAll(
      '.card, .plugin-tile, .fe-tab, .fe-stage, .doc-card, .flow-step, .hooks-ribbon, .registry-strip'
    ));
    const tiltTargets = new Set(document.querySelectorAll('.sandbox-window, .diagram-frame, .doc-card'));

    spotTargets.forEach((el) => {
      let frameId = 0;
      let lastX = 0;
      let lastY = 0;
      el.addEventListener('pointermove', (e) => {
        if (prefersReducedMotion()) return;
        lastX = e.clientX;
        lastY = e.clientY;
        if (frameId) return;
        frameId = requestAnimationFrame(() => {
          frameId = 0;
          const rect = el.getBoundingClientRect();
          if (!rect.width || !rect.height) return;
          const x = lastX - rect.left;
          const y = lastY - rect.top;
          el.style.setProperty('--mx', `${x.toFixed(1)}px`);
          el.style.setProperty('--my', `${y.toFixed(1)}px`);
          el.style.setProperty('--spot-on', '1');
        });
      }, { passive: true });
      el.addEventListener('pointerleave', () => {
        el.style.setProperty('--spot-on', '0');
      });
    });

    tiltTargets.forEach((el) => {
      const maxDeg = el.classList.contains('doc-card') ? 1.8 : 1.1;
      let frameId = 0;
      let lastX = 0;
      let lastY = 0;
      el.addEventListener('pointermove', (e) => {
        if (prefersReducedMotion()) return;
        lastX = e.clientX;
        lastY = e.clientY;
        if (frameId) return;
        frameId = requestAnimationFrame(() => {
          frameId = 0;
          const rect = el.getBoundingClientRect();
          if (!rect.width || !rect.height) return;
          const nx = ((lastX - rect.left) / rect.width - 0.5) * 2;
          const ny = ((lastY - rect.top) / rect.height - 0.5) * 2;
          el.style.setProperty('--rx', `${(-ny * maxDeg).toFixed(2)}deg`);
          el.style.setProperty('--ry', `${(nx * maxDeg).toFixed(2)}deg`);
        });
      }, { passive: true });
      el.addEventListener('pointerleave', () => {
        el.style.setProperty('--rx', '0deg');
        el.style.setProperty('--ry', '0deg');
      });
    });

    if (reducedQuery.addEventListener) {
      reducedQuery.addEventListener('change', () => {
        if (prefersReducedMotion()) {
          spotTargets.forEach((el) => el.style.setProperty('--spot-on', '0'));
          tiltTargets.forEach((el) => {
            el.style.setProperty('--rx', '0deg');
            el.style.setProperty('--ry', '0deg');
          });
        }
      });
    }
  }

  /* ---------- Interactive Module #1: Hero Web UI Rail Sandbox ---------- */

  function initSandbox() {
    const body = document.getElementById('sandbox-body');
    const tabs = Array.from(document.querySelectorAll('.sandbox-tab'));
    const replayBtn = document.getElementById('sandbox-replay');
    const sendBtn = document.getElementById('sandbox-send');
    const frame = document.getElementById('sandbox-composer');
    const mark = document.getElementById('sandbox-mark');
    const hint = document.getElementById('sandbox-hint');
    const modeBtns = Array.from(document.querySelectorAll('.mode-btn'));
    const meterBox = document.getElementById('sandbox-meter');
    const meterArc = document.getElementById('sandbox-arc');
    const meterVal = document.getElementById('sandbox-ctx-val');
    if (!body || !tabs.length) return;

    const MODE_TEXT = isZh ? {
      ask: '输入提示词，或输入 / 查看斜杠命令（高风险工具将先弹窗审批）',
      edits: '» 自动放行文件读写与编辑，其余命令仍会询问审批',
      auto: '» 自动放行所有工具调用，不再弹窗确认',
      shell: '输入本地 Shell 命令，输出结果将直接注入当前会话'
    } : {
      ask: 'Ask anything, or / for commands (unlisted tools ask first)',
      edits: '» Accept file edits automatically; ask before running shell tools',
      auto: '» Approve every tool call without asking',
      shell: 'Run a local shell command and attach its output to the session'
    };

    let currentScenario = 'diff';
    let currentMode = 'ask';
    let diffDecision = null; // null | 'allow' | 'always' | 'decline'
    let replayTimer = [];
    let autoPlayed = false;
    let userInteracted = false;

    function clearTimers() {
      replayTimer.forEach((id) => clearTimeout(id));
      replayTimer = [];
    }

    function setMode(mode) {
      currentMode = mode;
      if (frame) {
        frame.classList.remove('edits', 'auto', 'shell');
        if (mode !== 'ask') frame.classList.add(mode);
      }
      if (mark) mark.textContent = mode === 'shell' ? '!' : '❯';
      if (hint) hint.textContent = MODE_TEXT[mode] || MODE_TEXT.ask;
      modeBtns.forEach((b) => {
        b.setAttribute('aria-pressed', String(b.dataset.mode === mode));
      });
    }

    function setMeter(pct) {
      if (meterArc) meterArc.setAttribute('stroke-dasharray', `${pct} 100`);
      if (meterVal) meterVal.textContent = `${pct}%`;
      if (meterBox) meterBox.classList.toggle('high', pct >= 70);
    }

    function renderDiffScenario() {
      const t = isZh ? {
        prompt: '在 ToolPlugin 执行前检查空参数，并返回明确错误信息',
        thoughtSummary: '推理过程 · 0.6s',
        thoughtBody: '先读 code/agert/plugins/tool/func.py 确认参数校验入口，仅做最小改动，保持错误通过 ToolResultBlock 返回给模型。',
        readOut: '已读取 68 行 (UTF-8)',
        askTitle: '需要审批 · edit_file',
        askDesc: '模式为 ask，edit_file 未在 allow 白名单中。确认应用以下改动？',
        optOnce: '1. 本次允许',
        optAlways: '2. 本会话始终允许 edit_file',
        optDeny: '3. 拒绝调用',
        doneReply: '已在 <code class="inline-code">func.py</code> 中补齐空参数校验。异常会按内核约束封装为 <code class="inline-code">ToolResultBlock(is_error=True)</code> 交回模型，不会中断会话。',
        deniedReply: '已跳过 <code class="inline-code">edit_file</code> 调用，未修改任何文件。请告知希望调整的方向或改用只读检查。',
        endApproved: '1.8s · 1,420 tokens · 2 次工具调用',
        endDenied: '0.9s · 860 tokens · 调用已由用户拒绝'
      } : {
        prompt: 'Guard empty tool arguments in ToolPlugin with a clear error message',
        thoughtSummary: 'Thinking · 0.6s',
        thoughtBody: 'Read code/agert/plugins/tool/func.py first to inspect validation. Keep the patch minimal so tool errors stay inside ToolResultBlock.',
        readOut: 'Read 68 lines (UTF-8)',
        askTitle: 'Approval required · edit_file',
        askDesc: 'Permission mode is ask and edit_file is outside allow. Apply this patch?',
        optOnce: '1. Allow once',
        optAlways: '2. Always allow edit_file',
        optDeny: '3. Decline',
        doneReply: 'Added empty-argument validation in <code class="inline-code">func.py</code>. Uncaught errors return to the model as <code class="inline-code">ToolResultBlock(is_error=True)</code> without aborting the session.',
        deniedReply: 'Skipped <code class="inline-code">edit_file</code>; no files were modified. Let me know how you would like to proceed.',
        endApproved: '1.8s · 1,420 tokens · 2 tool calls',
        endDenied: '0.9s · 860 tokens · declined by user'
      };

      const callClass = diffDecision === 'decline'
        ? 'bad'
        : (diffDecision ? 'good' : 'warn');

      const diffHtml = `
        <div class="diff-box">
          <span class="diff-row same"><i>41</i><u> </u><s>def execute(self, args: dict[str, Any]) -&gt; str:</s></span>
          <span class="diff-row del"><i>42</i><u>−</u><s>    return self.fn(**args)</s></span>
          <span class="diff-row add"><i>42</i><u>+</u><s>    if self.required and not args:</s></span>
          <span class="diff-row add"><i>43</i><u>+</u><s>        raise ValueError(f"{self.name}: missing required arguments")</s></span>
          <span class="diff-row add"><i>44</i><u>+</u><s>    return self.fn(**args)</s></span>
        </div>`;

      const blocks = [
        `<article class="rail-entry user">${esc(t.prompt)}</article>`,
        `<article class="rail-entry thought"><details><summary>${esc(t.thoughtSummary)}</summary><p class="thought-body">${esc(t.thoughtBody)}</p></details></article>`,
        `<article class="rail-entry call good"><div class="call-head"><b>read_file</b><span class="detail">code/agert/plugins/tool/func.py</span></div><div class="rail-branch"><div class="rail-output">${esc(t.readOut)}</div></div></article>`,
        `<article class="rail-entry call ${callClass}"><div class="call-head"><b>edit_file</b><span class="detail">code/agert/plugins/tool/func.py</span></div><div class="rail-branch">${diffHtml}</div></article>`
      ];

      if (!diffDecision) {
        blocks.push(`
          <section class="ask-card" aria-label="Approval">
            <h4>${esc(t.askTitle)}</h4>
            <p>${esc(t.askDesc)}</p>
            <div class="ask-opts">
              <button type="button" class="ask-opt primary" data-decide="allow">${esc(t.optOnce)}</button>
              <button type="button" class="ask-opt" data-decide="always">${esc(t.optAlways)}</button>
              <button type="button" class="ask-opt" data-decide="decline">${esc(t.optDeny)}</button>
            </div>
          </section>`);
      } else if (diffDecision === 'decline') {
        blocks.push(`<article class="rail-entry assistant">${t.deniedReply}</article>`);
        blocks.push(`<div class="rail-end">${esc(t.endDenied)}</div>`);
      } else {
        blocks.push(`<article class="rail-entry assistant">${t.doneReply}</article>`);
        blocks.push(`<div class="rail-end">${esc(t.endApproved)}</div>`);
      }

      setMeter(diffDecision ? 24 : 19);
      return blocks;
    }

    function renderPlanScenario() {
      const t = isZh ? {
        prompt: '/plan 核查延迟注册表在未装可选依赖时的报错信息',
        thoughtSummary: 'PlanLoop · 第一轮禁用工具拟定计划',
        thoughtBody: 'PlanLoop 首轮先关闭工具调用生成结构化计划，随后切回 ReactLoop 派发子智能体只读核查。',
        taskDetail: 'subagent (max_depth=1) · 只读扫描 agert/core/registry.py',
        taskOut: '已验证延迟注册表：anthropic / mcp / aiohttp 仅在首次查找时导入，缺失时一并报告失败模块与已注册键列表。',
        reply: '<strong>核查结论：</strong>所有延迟注册表均遵循惰性导入；<code class="inline-code">MODELS</code> 与 <code class="inline-code">PLUGINS</code> 使用 <code class="inline-code">build_flat</code> 保留嵌套配置字典。',
        end: '2.4s · 2,180 tokens · PlanLoop + 1 次子智能体调用'
      } : {
        prompt: '/plan Audit lazy registries when optional extras are absent',
        thoughtSummary: 'PlanLoop · tool-free planning turn',
        thoughtBody: 'PlanLoop disables tools for turn 1 to draft a checklist, then hands off to ReactLoop and spawns a scoped subagent.',
        taskDetail: 'subagent (max_depth=1) · read-only scan of agert/core/registry.py',
        taskOut: 'Verified lazy registries: anthropic, mcp, and aiohttp stay unloaded until lookup; import errors report both failures and available keys.',
        reply: '<strong>Audit summary:</strong> All registries import lazily. <code class="inline-code">MODELS</code> and <code class="inline-code">PLUGINS</code> use <code class="inline-code">build_flat</code> so nested plugin configs pass through untouched.',
        end: '2.4s · 2,180 tokens · PlanLoop + 1 subagent task'
      };
      setMeter(32);
      return [
        `<article class="rail-entry user">${esc(t.prompt)}</article>`,
        `<article class="rail-entry thought"><details open><summary>${esc(t.thoughtSummary)}</summary><p class="thought-body">${esc(t.thoughtBody)}</p></details></article>`,
        `<article class="rail-entry call good"><div class="call-head"><b>task</b><span class="detail">${esc(t.taskDetail)}</span></div><div class="rail-branch"><div class="rail-output">${esc(t.taskOut)}</div></div></article>`,
        `<article class="rail-entry assistant">${t.reply}</article>`,
        `<div class="rail-end">${esc(t.end)}</div>`
      ];
    }

    function renderContextScenario() {
      const rows = isZh ? [
        ['s0', '系统提示词 + 插件贡献', '2,480', '2.5%'],
        ['s1', '已注册工具 Schema (6)', '3,920', '3.9%'],
        ['s2', '技能索引与记忆召回', '1,840', '1.8%'],
        ['s3', '用户消息历史', '4,120', '4.1%'],
        ['s4', '助手回复与推理块', '14,600', '14.6%'],
        ['s5', '工具执行输出', '12,840', '12.8%'],
        ['s6', '媒体引用 (media://)', '4,200', '4.2%'],
        ['sfree', 'CompactContext 剩余预算', '56,000', '56.0%']
      ] : [
        ['s0', 'System + plugin contributors', '2,480', '2.5%'],
        ['s1', 'Registered tool schemas (6)', '3,920', '3.9%'],
        ['s2', 'Skill index & memory recall', '1,840', '1.8%'],
        ['s3', 'User messages', '4,120', '4.1%'],
        ['s4', 'Assistant & ThinkBlock', '14,600', '14.6%'],
        ['s5', 'ToolResultBlock outputs', '12,840', '12.8%'],
        ['s6', 'Media references (media://)', '4,200', '4.2%'],
        ['sfree', 'CompactContext headroom', '56,000', '56.0%']
      ];
      const widths = [3, 4, 2, 4, 15, 13, 4, 55];
      const barHtml = `<div class="ctx-bar">${rows.map((r, i) => `<span class="${r[0]}" style="flex:${widths[i]}"></span>`).join('')}</div>`;
      const tableHtml = `<table class="ctx-table">${rows.map((r) => {
        const bg = r[0] === 'sfree' ? 'var(--band)' : `var(--series${r[0].slice(1)})`;
        return `<tr><td><i class="ctx-swatch" style="background:${bg}"></i>${esc(r[1])}</td><td>${r[2]} tok</td><td>${r[3]}</td></tr>`;
      }).join('')}</table>`;

      const foot = isZh
        ? 'CompactContext (max_tokens=100,000 · keep=20) · 达到阈值自动触发 BEFORE_SUMMARY 摘要压缩'
        : 'CompactContext (max_tokens=100,000 · keep=20) · emits BEFORE_SUMMARY before summarizing older turns';

      setMeter(44);
      return [
        `<article class="rail-entry user">/context</article>`,
        `<article class="rail-entry assistant">${barHtml}${tableHtml}</article>`,
        `<div class="rail-end">${esc(foot)}</div>`
      ];
    }

    function renderShellScenario() {
      const t = isZh ? {
        title: 'shell',
        detail: 'LocalSandbox (workdir=".")',
        out: `<span class="good">..................</span>                                         <span class="good">[100%]</span>\n<span class="good">18 passed</span> in 0.42s  ·  exit 0`,
        note: '输出已作为用户消息注入当前会话历史，下一轮提问可直接引用以上测试结果，无需让模型重新跑 <code class="inline-code">pytest</code>。',
        end: '0.42s · exit 0 · 未消耗模型 token'
      } : {
        title: 'shell',
        detail: 'LocalSandbox (workdir=".")',
        out: `<span class="good">..................</span>                                         <span class="good">[100%]</span>\n<span class="good">18 passed</span> in 0.42s  ·  exit 0`,
        note: 'Command stdout is attached directly to the session transcript so your next prompt can reference it without asking the model to re-run <code class="inline-code">pytest</code>.',
        end: '0.42s · exit 0 · 0 model tokens used'
      };
      setMeter(16);
      return [
        `<article class="rail-entry user shell-cmd">pytest code/tests -q</article>`,
        `<article class="rail-entry call good"><div class="call-head"><b>${t.title}</b><span class="detail">${esc(t.detail)}</span></div><div class="rail-branch"><div class="rail-output">${t.out}</div></div></article>`,
        `<article class="rail-entry assistant">${t.note}</article>`,
        `<div class="rail-end">${esc(t.end)}</div>`
      ];
    }

    function getScenarioBlocks(name) {
      if (name === 'plan') return renderPlanScenario();
      if (name === 'context') return renderContextScenario();
      if (name === 'shell') return renderShellScenario();
      return renderDiffScenario();
    }

    function bindDecisionButtons() {
      body.querySelectorAll('[data-decide]').forEach((btn) => {
        btn.addEventListener('click', () => {
          diffDecision = btn.dataset.decide;
          if (diffDecision === 'always') setMode('edits');
          renderScenario(currentScenario, false);
          body.scrollTop = body.scrollHeight;
        });
      });
    }

    function renderScenario(name, animate) {
      clearTimers();
      currentScenario = name;
      tabs.forEach((tab) => {
        const active = tab.dataset.scenario === name;
        tab.setAttribute('aria-selected', String(active));
        tab.setAttribute('tabindex', active ? '0' : '-1');
      });
      if (name === 'shell') {
        setMode('shell');
      } else if (currentMode === 'shell') {
        setMode('ask');
      }

      const blocks = getScenarioBlocks(name);
      if (!animate || prefersReducedMotion()) {
        body.innerHTML = blocks.join('');
        bindDecisionButtons();
        return;
      }

      const phases = isZh
        ? ['正在编译上下文…', '模型思考中…', '正在执行工具调用…']
        : ['Compiling context…', 'Reasoning…', 'Running tool call…'];
      body.innerHTML = '';
      blocks.forEach((html, idx) => {
        const id = setTimeout(() => {
          const oldSpin = body.querySelector('.rail-spinner');
          if (oldSpin) oldSpin.remove();
          body.insertAdjacentHTML('beforeend', html);
          if (idx < blocks.length - 1) {
            const phaseText = phases[Math.min(idx, phases.length - 1)];
            body.insertAdjacentHTML(
              'beforeend',
              `<div class="rail-spinner"><i aria-hidden="true"></i><b class="rail-phase">${esc(phaseText)}</b></div>`
            );
          } else {
            bindDecisionButtons();
          }
          body.scrollTop = body.scrollHeight;
        }, idx * 340);
        replayTimer.push(id);
      });
    }

    function selectScenarioTab(tab, focusTab) {
      userInteracted = true;
      if (tab.dataset.scenario === 'diff') diffDecision = null;
      renderScenario(tab.dataset.scenario, false);
      body.scrollTop = 0;
      if (focusTab) tab.focus();
    }

    tabs.forEach((tab, idx) => {
      tab.addEventListener('click', () => selectScenarioTab(tab, false));
      tab.addEventListener('keydown', (e) => {
        let nextIdx = -1;
        if (e.key === 'ArrowRight') nextIdx = (idx + 1) % tabs.length;
        else if (e.key === 'ArrowLeft') nextIdx = (idx - 1 + tabs.length) % tabs.length;
        else if (e.key === 'Home') nextIdx = 0;
        else if (e.key === 'End') nextIdx = tabs.length - 1;
        if (nextIdx >= 0) {
          e.preventDefault();
          selectScenarioTab(tabs[nextIdx], true);
        }
      });
    });

    function triggerReplay() {
      userInteracted = true;
      if (currentScenario === 'diff') diffDecision = null;
      renderScenario(currentScenario, true);
    }

    if (replayBtn) replayBtn.addEventListener('click', triggerReplay);
    if (sendBtn) sendBtn.addEventListener('click', triggerReplay);

    modeBtns.forEach((btn) => {
      btn.addEventListener('click', () => {
        userInteracted = true;
        setMode(btn.dataset.mode);
        if (btn.dataset.mode === 'auto' && currentScenario === 'diff' && !diffDecision) {
          diffDecision = 'allow';
          renderScenario('diff', false);
        }
      });
    });

    setMode('ask');
    renderScenario('diff', false);

    const sandboxWindow = body.closest('.sandbox-window');
    if (sandboxWindow && 'IntersectionObserver' in window && !prefersReducedMotion()) {
      const io = new IntersectionObserver((entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting && !autoPlayed && !userInteracted && !prefersReducedMotion()) {
            autoPlayed = true;
            io.disconnect();
            renderScenario('diff', true);
          }
        });
      }, { threshold: 0.25 });
      io.observe(sandboxWindow);
    }
  }

  /* ---------- Interactive Source Probe #1: 9 HookPoints ---------- */

  function initHookProbes() {
    const pills = Array.from(document.querySelectorAll('.hook-pill[data-hook]'));
    const panel = document.getElementById('hook-probe');
    if (!pills.length || !panel) return;

    const HOOK_PROBES = {
      START: {
        value: 'start',
        replaceable: false,
        payload: 'None',
        callsite: 'Session.__aenter__ (agert/core/session/base.py)',
        en: 'Fires once on session entry after agent.hooks are added and all plugin.setup(session) calls finish. Return value is ignored, though hooks may mutate session (e.g., TerminalHook wraps session.tools with GuardedTool).',
        zh: '在 Session.__aenter__ 中添加内置钩子并完成全部 plugin.setup(session) 后触发一次。载荷为 None（不可替换，返回值忽略），但钩子可直接修改 session（如 TerminalHook 在此为工具包裹审批守卫）。'
      },
      BEFORE_SUMMARY: {
        value: 'before_summary',
        replaceable: true,
        payload: 'ModelRequest',
        callsite: 'CompactContext._summarise (agert/core/context/compact.py)',
        en: 'Fires when CompactContext triggers compaction before calling model.generate(request) to summarize older turns. Non-None return replaces the ModelRequest; used by BudgetHook and MediaHook.',
        zh: '当 CompactContext 触发摘要压缩时，在调用 model.generate(request) 总结旧轮次前触发。返回非 None 即替换摘要请求 ModelRequest；内置 BudgetHook 与 MediaHook 均在此介入。'
      },
      BEFORE_MODEL: {
        value: 'before_model',
        replaceable: true,
        payload: 'ModelRequest',
        callsite: 'Session.step (agert/core/session/base.py)',
        en: 'Fires before every model.generate(request) call after Context.compile(session). Non-None return replaces the ModelRequest (system, messages, tools, or stream callbacks on_delta/on_think_delta). Used by BudgetHook, MediaHook, Parser, and TerminalHook.',
        zh: '在每轮 Context.compile(session) 之后、调用 model.generate(request) 前触发。返回非 None 可替换 ModelRequest（system、messages、tools 或流式回调）。BudgetHook、MediaHook、Parser 与 TerminalHook 均订阅此点。'
      },
      AFTER_MODEL: {
        value: 'after_model',
        replaceable: true,
        payload: 'ModelResponse',
        callsite: 'Session.step (agert/core/session/base.py)',
        en: 'Fires immediately after model.generate(request) returns, inside try...finally before session.usage accumulation and tool extraction. Non-None return replaces ModelResponse (e.g., Parser extracts <tool_call> text into ToolCallBlock).',
        zh: '在 model.generate(request) 返回后、累计 session.usage 与提取工具调用前触发。返回非 None 可替换 ModelResponse（例如 Parser 在此将纯文本 <tool_call> 解析为 ToolCallBlock）。'
      },
      BEFORE_TOOL: {
        value: 'before_tool',
        replaceable: true,
        payload: 'ToolCallBlock',
        callsite: 'Session._call (agert/core/session/base.py)',
        en: 'Fires prior to dispatching tool.execute(call.args, session) for each ToolCallBlock. Non-None return replaces the ToolCallBlock (rewriting name/args before execution). Used by BudgetHook and TerminalHook.',
        zh: '在 Session._call 分发 tool.execute(call.args, session) 前对每个工具调用块触发。返回非 None 可改写待执行的工具名或参数；BudgetHook 与 TerminalHook 均订阅此点。'
      },
      AFTER_TOOL: {
        value: 'after_tool',
        replaceable: true,
        payload: 'ToolResultBlock',
        callsite: 'Session._call (agert/core/session/base.py)',
        en: 'Fires after tool execution completes or after an uncaught tool exception is wrapped into ToolResultBlock(is_error=True). Non-None return replaces result blocks/is_error (anchored to original block.id and block.name).',
        zh: '在工具执行完成或未捕获异常封装为 ToolResultBlock(is_error=True) 后触发。返回非 None 可替换结果块与 is_error 标记（仍绑定原 block.id 与 block.name 写入工具消息）。'
      },
      TURN_END: {
        value: 'turn_end',
        replaceable: false,
        payload: 'Message',
        callsite: 'Session.step (agert/core/session/base.py)',
        en: 'Fires at the end of each Session.step() after all tool calls finish and session.turn increments. Payload is the final assistant Message (non-replaceable). TraceHook writes full session checkpoints here for ReplayPlugin.',
        zh: '在每轮 Session.step() 所有工具调用完成且 session.turn 递增后触发。载荷为本轮助手 Message（不可替换）。TraceHook 在此写入完整会话快照供 ReplayPlugin 恢复。'
      },
      ERROR: {
        value: 'error',
        replaceable: false,
        payload: 'Exception',
        callsite: 'Session.__aexit__ (agert/core/session/base.py)',
        en: 'Fires in Session.__aexit__ when a non-Stop Exception escapes the session context. Payload is the escaping Exception instance (non-replaceable). Normal Stop(reason) signals never emit ERROR.',
        zh: '当非 Stop 的 Exception 逃逸出 Session 上下文时在 __aexit__ 触发。载荷为异常实例 Exception（不可替换）；正常的 Stop(reason) 信号不会触发此点。'
      },
      END: {
        value: 'end',
        replaceable: false,
        payload: 'None',
        callsite: 'Session.__aexit__ (agert/core/session/base.py)',
        en: 'Fires unconditionally in finally on every session exit (even after Stop, ERROR, or partial setup failure), always running before AsyncExitStack.aclose() tears down plugins in LIFO order. Payload: None (non-replaceable).',
        zh: '在 Session.__aexit__ 的 finally 块中无条件触发，即使发生 Stop、ERROR 或部分插件初始化失败也必执行，且早于 AsyncExitStack 逆序关闭插件。载荷：None（不可替换）。'
      }
    };

    const ribbon = panel.closest('.hooks-ribbon');
    let pinnedKey = 'BEFORE_MODEL';

    function render(key) {
      const item = HOOK_PROBES[key] || HOOK_PROBES.BEFORE_MODEL;
      pills.forEach((pill) => {
        pill.setAttribute('aria-pressed', String(pill.dataset.hook === key));
      });
      const badgeCls = item.replaceable ? 'iris' : 'teal';
      const badgeText = item.replaceable
        ? (isZh ? 'REPLACEABLE · 可替换载荷' : 'REPLACEABLE · payload mutable')
        : (isZh ? 'OBSERVE ONLY · 不可替换' : 'OBSERVE ONLY · non-replaceable');
      const payloadLbl = isZh ? '载荷' : 'Payload';
      const callsiteLbl = isZh ? '触发点' : 'Callsite';
      const valueLbl = isZh ? '枚举值' : 'Value';

      panel.innerHTML = `
        <div class="probe-head">
          <span class="probe-title">HookPoint.${esc(key)}</span>
          <span class="badge ${badgeCls}">${esc(badgeText)}</span>
        </div>
        <div class="probe-meta">
          <span>${esc(valueLbl)}: <code class="inline-code">"${esc(item.value)}"</code></span>
          <span>${esc(payloadLbl)}: <code class="inline-code">${esc(item.payload)}</code></span>
          <span>${esc(callsiteLbl)}: <code class="inline-code">${esc(item.callsite)}</code></span>
        </div>
        <p class="probe-desc">${esc(isZh ? item.zh : item.en)}</p>`;
    }

    pills.forEach((pill) => {
      const key = pill.dataset.hook;
      pill.addEventListener('click', () => {
        pinnedKey = key;
        render(pinnedKey);
      });
      pill.addEventListener('mouseenter', () => render(key));
      pill.addEventListener('focus', () => render(key));
    });

    if (ribbon) {
      ribbon.addEventListener('mouseleave', () => render(pinnedKey));
    }

    render(pinnedKey);
  }

  /* ---------- Interactive Module #2: Plugin Assembler ---------- */

  function initPluginAssembler() {
    const tiles = Array.from(document.querySelectorAll('.plugin-tile'));
    const presets = Array.from(document.querySelectorAll('.preset-btn'));
    const jsonEl = document.getElementById('assembler-json');
    const countEl = document.getElementById('assembler-count');
    const copyBtn = document.getElementById('assembler-copy');
    const toolsEl = document.getElementById('attach-tools');
    const hooksEl = document.getElementById('attach-hooks');
    const regsEl = document.getElementById('attach-regs');
    if (!tiles.length || !jsonEl) return;

    const ORDER = [
      'sandbox', 'tool', 'cli', 'subagent', 'mcp',
      'skill', 'memory', 'search', 'media', 'parser', 'replay'
    ];

    const PLUGIN_SPEC = {
      sandbox: {
        cfg: { type: 'sandbox', sandbox: { type: 'local', workdir: '.' } },
        tools: [],
        hooks: ['resources["sandbox"]'],
        regs: ['SANDBOXES']
      },
      tool: {
        cfg: {
          type: 'tool',
          tools: [
            { type: 'bash', timeout: 120 },
            { type: 'read_file' },
            { type: 'edit_file' }
          ]
        },
        tools: ['bash', 'read_file', 'edit_file'],
        hooks: [],
        regs: ['TOOLS']
      },
      cli: {
        cfg: { type: 'cli', mode: 'ask', allow: ['read_file'] },
        tools: [],
        hooks: ['TerminalHook', 'environment()', 'Slash /commands'],
        regs: ['COMMANDS']
      },
      subagent: {
        cfg: { type: 'subagent', max_depth: 1 },
        tools: ['task'],
        hooks: [],
        regs: []
      },
      mcp: {
        cfg: {
          type: 'mcp',
          servers: [{ name: 'docs', command: 'npx', args: ['-y', '@modelcontextprotocol/server-filesystem', '.'] }]
        },
        tools: ['docs__*'],
        hooks: ['MCPClient'],
        regs: ['MCPS', 'code[mcp]']
      },
      skill: {
        cfg: { type: 'skill', paths: ['.agents/skills'] },
        tools: ['skill'],
        hooks: ['DirectoryLoader'],
        regs: ['SKILLS']
      },
      memory: {
        cfg: { type: 'memory', store: { type: 'dict' }, k: 5 },
        tools: ['remember', 'recall'],
        hooks: ['resources["memory"]'],
        regs: ['MEMORIES']
      },
      search: {
        cfg: { type: 'search', search: { type: 'local', paths: ['docs/'] }, k: 5 },
        tools: ['search'],
        hooks: [],
        regs: ['SEARCHES']
      },
      media: {
        cfg: { type: 'media', root: null, max_image_edge: 2048, video_frames: 8 },
        tools: [],
        hooks: ['MediaHook (media://)', 'resources["media"]'],
        regs: ['MEDIAS']
      },
      parser: {
        cfg: { type: 'parser', parser: { type: 'qwen' } },
        tools: [],
        hooks: ['Parser (<tool_call>)'],
        regs: ['PARSERS']
      },
      replay: {
        cfg: { type: 'replay', path: 'wkdrs/trace.jsonl', turn: 2 },
        tools: [],
        hooks: ['Tape.load() -> restore()'],
        regs: []
      }
    };

    const PRESETS = {
      minimal: ['sandbox', 'tool', 'cli'],
      interactive: ['sandbox', 'tool', 'cli', 'subagent', 'skill', 'memory'],
      multimodal: ['sandbox', 'tool', 'cli', 'media', 'parser'],
      audit: ['sandbox', 'tool', 'search', 'mcp', 'replay']
    };

    let selected = new Set(PRESETS.minimal);
    let lastRawJson = '';
    let hasRendered = false;
    const codeFrame = jsonEl.closest('.code-frame');

    function pulseJson() {
      if (!codeFrame || prefersReducedMotion()) return;
      codeFrame.classList.remove('pulse-shimmer');
      void codeFrame.offsetWidth;
      codeFrame.classList.add('pulse-shimmer');
    }

    function renderChips(el, items, cls, emptyText) {
      if (!el) return;
      if (!items.length) {
        el.innerHTML = `<span class="chip empty">${esc(emptyText)}</span>`;
        return;
      }
      el.innerHTML = items.map((item) => {
        const extraCls = item.startsWith('code[') ? 'warn' : cls;
        return `<span class="chip ${extraCls}">${esc(item)}</span>`;
      }).join('');
    }

    function render() {
      const ordered = ORDER.filter((k) => selected.has(k));
      tiles.forEach((tile) => {
        tile.setAttribute('aria-pressed', String(selected.has(tile.dataset.plugin)));
      });

      const activePreset = Object.keys(PRESETS).find((p) => {
        const list = PRESETS[p];
        return list.length === ordered.length && list.every((k) => selected.has(k));
      });
      presets.forEach((btn) => {
        btn.classList.toggle('active', btn.dataset.preset === activePreset);
      });

      const tools = [];
      const hooks = [];
      const regs = ['MODELS', 'LOOPS', 'CONTEXTS'];
      if (ordered.length) regs.push('PLUGINS');

      const pluginConfigs = ordered.map((k) => {
        const spec = PLUGIN_SPEC[k];
        let specTools = spec.tools;
        let cfg = spec.cfg;
        if (k === 'tool' && selected.has('media')) {
          specTools = [
            'bash', 'read_file', 'read_document', 'read_image', 'read_video', 'edit_file'
          ];
          cfg = {
            type: 'tool',
            tools: [
              { type: 'bash', timeout: 120 },
              { type: 'read_file' },
              { type: 'read_document', max_chars: 24000, max_render_pages: 5 },
              { type: 'read_image' },
              { type: 'read_video', max_frames: 24 },
              { type: 'edit_file' }
            ]
          };
        } else if (k === 'cli') {
          const allow = [];
          if (selected.has('tool')) {
            allow.push('read_file');
            if (selected.has('media')) {
              allow.push('read_document', 'read_image', 'read_video');
            }
          }
          if (selected.has('subagent')) allow.push('task');
          cfg = { type: 'cli', mode: 'ask', allow: allow.length ? allow : ['read_file'] };
        }
        specTools.forEach((x) => { if (!tools.includes(x)) tools.push(x); });
        spec.hooks.forEach((x) => { if (!hooks.includes(x)) hooks.push(x); });
        spec.regs.forEach((x) => { if (!regs.includes(x)) regs.push(x); });
        return cfg;
      });

      const hooksCfg = selected.has('replay')
        ? [{ type: 'budget', max_turns: 20 }, { type: 'trace', path: 'wkdrs/trace.jsonl' }]
        : [{ type: 'budget', max_turns: 20 }];

      const modelCfg = selected.has('media') || selected.has('parser')
        ? { type: 'vllm/qwen', model: 'Qwen/Qwen3-VL-8B-Thinking', thinking: true }
        : { type: 'deepseek', model: 'deepseek-v4.1-flash', thinking: true, effort: 'high' };

      const fullConfig = {
        model: modelCfg,
        loop: { type: 'react' },
        context: { type: 'compact', max_tokens: 100000, keep: 20 },
        hooks: hooksCfg,
        plugins: pluginConfigs
      };

      const nextRaw = JSON.stringify(fullConfig, null, 2);
      const changed = hasRendered && nextRaw !== lastRawJson;
      lastRawJson = nextRaw;
      hasRendered = true;
      jsonEl.innerHTML = highlightJson(fullConfig);

      if (countEl) {
        countEl.textContent = isZh
          ? `已选 ${ordered.length} / ${ORDER.length}`
          : `${ordered.length} / ${ORDER.length} active`;
      }
      if (changed) pulseJson();

      const noneLabel = isZh ? '无（仅核心循环）' : 'None (core loop only)';
      renderChips(toolsEl, tools, 'teal', noneLabel);
      renderChips(hooksEl, hooks, 'iris', noneLabel);
      renderChips(regsEl, regs, '', noneLabel);
    }

    tiles.forEach((tile) => {
      tile.addEventListener('click', () => {
        const key = tile.dataset.plugin;
        if (selected.has(key)) selected.delete(key);
        else selected.add(key);
        render();
      });
    });

    presets.forEach((btn) => {
      btn.addEventListener('click', () => {
        selected = new Set(PRESETS[btn.dataset.preset] || PRESETS.minimal);
        render();
      });
    });

    if (copyBtn) {
      copyBtn.addEventListener('click', () => copyText(lastRawJson, copyBtn));
    }

    render();
  }

  /* ---------- Interactive Module #3: Front Ends Tabs ---------- */

  function initFrontEnds() {
    const tablist = document.querySelector('.fe-tabs');
    const indicator = tablist ? tablist.querySelector('.fe-tab-indicator') : null;
    const tabs = Array.from(document.querySelectorAll('.fe-tab'));
    const panels = Array.from(document.querySelectorAll('.fe-panel'));
    if (!tabs.length || !panels.length) return;

    function positionIndicator() {
      if (!indicator) return;
      const active = tabs.find((t) => t.getAttribute('aria-selected') === 'true') || tabs[0];
      if (!active) return;
      indicator.style.width = `${active.offsetWidth}px`;
      indicator.style.height = `${active.offsetHeight}px`;
      indicator.style.transform = `translate3d(${active.offsetLeft}px, ${active.offsetTop}px, 0)`;
      indicator.classList.add('ready');
    }

    function activate(id, focusTab) {
      tabs.forEach((tab) => {
        const on = tab.dataset.fe === id;
        tab.setAttribute('aria-selected', String(on));
        tab.setAttribute('tabindex', on ? '0' : '-1');
        if (on && focusTab) tab.focus();
      });
      panels.forEach((panel) => {
        const on = panel.dataset.fePanel === id;
        panel.hidden = !on;
        if (on) panel.classList.add('visible');
      });
      positionIndicator();
    }

    tabs.forEach((tab, idx) => {
      tab.addEventListener('click', () => activate(tab.dataset.fe, false));
      tab.addEventListener('keydown', (e) => {
        let nextIdx = -1;
        if (e.key === 'ArrowRight') nextIdx = (idx + 1) % tabs.length;
        else if (e.key === 'ArrowLeft') nextIdx = (idx - 1 + tabs.length) % tabs.length;
        else if (e.key === 'Home') nextIdx = 0;
        else if (e.key === 'End') nextIdx = tabs.length - 1;
        if (nextIdx >= 0) {
          e.preventDefault();
          activate(tabs[nextIdx].dataset.fe, true);
        }
      });
    });

    if (tablist && 'ResizeObserver' in window) {
      const ro = new ResizeObserver(positionIndicator);
      ro.observe(tablist);
    } else {
      window.addEventListener('resize', positionIndicator, { passive: true });
    }
    requestAnimationFrame(positionIndicator);
  }

  /* ---------- Interactive Model Provider Preview ---------- */

  function initModelProviders() {
    const pills = Array.from(document.querySelectorAll('.provider-pill'));
    const codeEl = document.getElementById('provider-snippet');
    const noteEl = document.getElementById('provider-note');
    const copyBtn = document.getElementById('provider-copy');
    if (!pills.length || !codeEl) return;

    const PROVIDERS = {
      deepseek: {
        cfg: { type: 'deepseek', model: 'deepseek-v4.1-flash', thinking: true, effort: 'high' },
        en: 'Reads reasoning_content into ThinkBlock · env: DEEPSEEK_API_KEY · base_url: https://api.deepseek.com',
        zh: '读取 reasoning_content 为 ThinkBlock · 密钥：DEEPSEEK_API_KEY · 默认端点：https://api.deepseek.com'
      },
      openai: {
        cfg: { type: 'openai', model: 'gpt-4o' },
        en: 'Chat Completions API · env: OPENAI_API_KEY · base_url: https://api.openai.com/v1',
        zh: 'Chat Completions API · 密钥：OPENAI_API_KEY · 默认端点：https://api.openai.com/v1'
      },
      responses: {
        cfg: { type: 'responses', model: 'gpt-6.2-sol', effort: 'medium' },
        en: 'OpenAI Responses API · env: OPENAI_API_KEY · base_url: https://api.openai.com/v1',
        zh: 'OpenAI Responses API · 密钥：OPENAI_API_KEY · 默认端点：https://api.openai.com/v1'
      },
      claude: {
        cfg: { type: 'claude', model: 'claude-opus-5-5', thinking: true, effort: 'high' },
        en: 'Anthropic SDK (install code[claude]) · preserves thinking signatures · env: ANTHROPIC_API_KEY',
        zh: 'Anthropic SDK（需装 code[claude]）· 多轮保留思考签名 · 密钥：ANTHROPIC_API_KEY'
      },
      gemini: {
        cfg: { type: 'gemini', model: 'gemini-3.5-flash', effort: 'medium' },
        en: 'OpenAI-compatible Gemini endpoint · env: GEMINI_API_KEY',
        zh: 'Gemini OpenAI 兼容端点 · 密钥：GEMINI_API_KEY'
      },
      qwen: {
        cfg: { type: 'qwen', model: 'qwen4-max', thinking: true },
        en: 'Reads reasoning_content · env: DASHSCOPE_API_KEY · DashScope compatible mode',
        zh: '读取 reasoning_content · 密钥：DASHSCOPE_API_KEY · 灵积 DashScope 兼容端点'
      },
      glm: {
        cfg: { type: 'glm', model: 'glm-5.3', effort: 'high', tool_stream: true },
        en: 'Reads reasoning_content · env: ZAI_API_KEY · override base_url for CN endpoint',
        zh: '读取 reasoning_content · 密钥：ZAI_API_KEY · 国内端点可通过 base_url 覆盖'
      },
      kimi: {
        cfg: { type: 'kimi', model: 'kimi-k3.1-pro', effort: 'high' },
        en: 'Reads reasoning_content · env: MOONSHOT_API_KEY · base_url: https://api.moonshot.ai/v1',
        zh: '读取 reasoning_content · 密钥：MOONSHOT_API_KEY · 默认端点：https://api.moonshot.ai/v1'
      },
      doubao: {
        cfg: { type: 'doubao', model: 'doubao-seed-2-1-pro-260915', thinking: true, effort: 'medium' },
        en: 'Reads reasoning_content · env: ARK_API_KEY · Volcengine Ark v3',
        zh: '读取 reasoning_content · 密钥：ARK_API_KEY · 火山方舟 Ark v3'
      },
      grok: {
        cfg: { type: 'grok', model: 'grok-4.7', effort: 'medium' },
        en: 'xAI Responses API · env: XAI_API_KEY · base_url: https://api.x.ai/v1',
        zh: 'xAI Responses API · 密钥：XAI_API_KEY · 默认端点：https://api.x.ai/v1'
      },
      minimax: {
        cfg: { type: 'minimax', model: 'MiniMax-M3.1-Flash', effort: 'high' },
        en: 'Reads reasoning_content · image + native video · env: MINIMAX_API_KEY · base_url: https://api.minimax.io/v1',
        zh: '读取 reasoning_content · 支持 image 与原生 video · 密钥：MINIMAX_API_KEY · 默认端点：https://api.minimax.io/v1'
      },
      mistral: {
        cfg: { type: 'mistral', model: 'mistral-large-4', effort: 'high' },
        en: 'Parses structured "thinking" content chunks + mistral_signature · env: MISTRAL_API_KEY · base_url: https://api.mistral.ai/v1',
        zh: '解析 content 中的结构化 "thinking" 块并保留签名 · 密钥：MISTRAL_API_KEY · 默认端点：https://api.mistral.ai/v1'
      },
      hunyuan: {
        cfg: { type: 'hunyuan', model: 'hunyuan-turbos-latest' },
        en: 'Tencent Hunyuan OpenAI-compatible API · env: HUNYUAN_API_KEY',
        zh: '腾讯混元 OpenAI 兼容 API · 密钥：HUNYUAN_API_KEY'
      },
      mock: {
        cfg: { type: 'mock', replies: ['Hello from offline mock.'] },
        en: 'Zero-network offline test backend · cycles replies then echoes latest prompt',
        zh: '零网络离线测试后端 · 依次返回预设回复，耗尽后回显最新用户消息'
      }
    };

    let raw = '';
    function select(key) {
      const item = PROVIDERS[key] || PROVIDERS.deepseek;
      pills.forEach((p) => {
        p.setAttribute('aria-pressed', String(p.dataset.provider === key));
      });
      const wrapped = { model: item.cfg };
      raw = JSON.stringify(wrapped, null, 2);
      codeEl.innerHTML = highlightJson(wrapped);
      if (noteEl) noteEl.textContent = isZh ? item.zh : item.en;
    }

    pills.forEach((p) => {
      p.addEventListener('click', () => select(p.dataset.provider));
    });
    if (copyBtn) {
      copyBtn.addEventListener('click', () => copyText(raw, copyBtn));
    }
    select('deepseek');
  }

  /* ---------- Interactive Source Probe #2: 16 Lazy Registries ---------- */

  function initRegistryProbes() {
    const pills = Array.from(document.querySelectorAll('.reg-pill[data-registry]'));
    const panel = document.getElementById('registry-probe');
    if (!pills.length || !panel) return;

    const REGISTRY_PROBES = {
      MODELS: {
        build: 'build_flat',
        locations: 'agert.core.model',
        keys: '14 cloud/mock + sglang/* (10) + vllm/* (10) = 34 keys',
        en: 'Model backends (Model subclasses). Uses build_flat (shallow copy + pop("type") + new()) so nested model dicts such as response_format pass through untouched instead of recursive build.',
        zh: '模型后端（Model 子类）。采用 build_flat（浅拷贝后弹出 "type" 直接调用 new()），确保 response_format 等普通嵌套字典原样透传而不被递归构建。'
      },
      PLUGINS: {
        build: 'build_flat',
        locations: '11 agert.plugins.* packages',
        keys: 'cli, mcp, media, memory, parser, replay, sandbox, search, skill, subagent, tool (11)',
        en: 'Top-level session plugins. Uses build_flat because nested sub-configs (sandbox, tools, store, search, parser) belong to child registries (SANDBOXES, TOOLS, MEMORIES, SEARCHES, PARSERS), not PLUGINS.',
        zh: '顶层会话插件。采用 build_flat，因为插件内嵌的 sandbox、tools、store、search、parser 等子配置归属于其他注册表而非 PLUGINS 自身。'
      },
      LOOPS: {
        build: 'build_from_cfg',
        locations: 'agert.core.loop',
        keys: 'react, plan (2)',
        en: 'Execution loop drivers (Loop subclasses) orchestrating Session.step() turns. Built recursively via build_from_cfg (supporting nested {"type": ...} dicts, dataclasses, and dotted paths).',
        zh: '轮次执行循环驱动（Loop 子类），负责编排 Session.step() 流转。采用默认递归 build_from_cfg（支持嵌套 {"type": ...} 字典、dataclass 与点分路径）。'
      },
      CONTEXTS: {
        build: 'build_from_cfg',
        locations: 'agert.core.context',
        keys: 'full, window, compact (3)',
        en: 'Context compilation and compaction policies (Context subclasses) that keep tool-call/result pairs intact and estimate media tokens by modality. Built via build_from_cfg.',
        zh: '上下文视图编译与压缩策略（Context 子类），裁剪或摘要时不拆开成对工具调用，并按模态估算媒体 token。采用默认 build_from_cfg。'
      },
      HOOKS: {
        build: 'build_from_cfg',
        locations: 'agert.core.hook, agert.plugins.media',
        keys: 'budget, trace, media (3)',
        en: 'Lifecycle hook implementations (Hook subclasses) instantiated into Agent.hooks via build_from_cfg.',
        zh: '生命周期钩子实现（Hook 子类），在 Agent.build 时通过 build_from_cfg 递归构建并挂载到 Agent.hooks。'
      },
      TOOLS: {
        build: 'build_from_cfg',
        locations: 'agert.plugins.tool',
        keys: 'bash, python, read_file, write_file, edit_file, read_document, read_image, read_video (8)',
        en: 'Built-in and custom Tool implementations resolved by ToolPlugin.setup() via build_from_cfg.',
        zh: '内置与自定义 Tool 实现，由 ToolPlugin.setup() 通过 build_from_cfg 实例化注册。'
      },
      SANDBOXES: {
        build: 'build_from_cfg',
        locations: 'agert.plugins.sandbox',
        keys: 'local, docker (2)',
        en: 'Execution isolation backends (LocalSandbox, DockerSandbox) resolved by SandboxPlugin into session.resources["sandbox"] via build_from_cfg.',
        zh: '执行隔离后端（宿主机 local / 容器 docker），由 SandboxPlugin 通过 build_from_cfg 构建并挂载到 session.resources["sandbox"]。'
      },
      PARSERS: {
        build: 'build_from_cfg',
        locations: 'agert.plugins.parser',
        keys: 'hermes, qwen (2)',
        en: 'Plain-text <tool_call> parsers resolved by ParserPlugin via build_from_cfg to render schemas and extract tool calls from text.',
        zh: '纯文本 <tool_call> 解析器，由 ParserPlugin 通过 build_from_cfg 构建，用于注入工具提示词与解析文本调用块。'
      },
      SEARCHES: {
        build: 'build_from_cfg',
        locations: 'agert.plugins.search',
        keys: 'local (1)',
        en: 'Full-text chunked index backends resolved by SearchPlugin via build_from_cfg to power the search tool.',
        zh: '本地全文分块检索后端，由 SearchPlugin 通过 build_from_cfg 构建以驱动 search 工具。'
      },
      MEMORIES: {
        build: 'build_from_cfg',
        locations: 'agert.plugins.memory',
        keys: 'dict, vector (2)',
        en: 'Session memory store backends resolved by MemoryPlugin via build_from_cfg into session.resources["memory"] for remember/recall.',
        zh: '长期记忆存储后端（字典 / 向量），由 MemoryPlugin 通过 build_from_cfg 构建并支持 remember / recall 与自动召回。'
      },
      COMMANDS: {
        build: 'build_from_cfg',
        locations: 'agert.plugins.cli',
        keys: '19 slash commands (help, clear, status, config, export, exit, context, compact, rewind, model, effort, think, plan, tools, permissions, skills, mcp, memory, diff)',
        en: 'Shared CLI & Web UI slash commands. Uses default build_from_cfg; CLIPlugin.attach() instantiates commands via COMMANDS.new(name).',
        zh: 'CLI 与 Web UI 共用的斜杠命令注册表。采用默认 build_from_cfg；CLIPlugin.attach() 中通过 COMMANDS.new(name) 按需实例化。'
      },
      SKILLS: {
        build: 'build_from_cfg',
        locations: 'agert.plugins.skill',
        keys: 'extension slot (0 built-in keys)',
        en: 'Reserved extension registry under agert.plugins.skill (build_from_cfg). Built-in SkillPlugin uses DirectoryLoader directly.',
        zh: '预留扩展注册表（无内置键，locations 指向 agert.plugins.skill，规则为 build_from_cfg）。内置 SkillPlugin 直接使用 DirectoryLoader。'
      },
      MEDIAS: {
        build: 'build_from_cfg',
        locations: 'agert.plugins.media',
        keys: 'extension slot (0 built-in keys)',
        en: 'Reserved extension registry under agert.plugins.media (build_from_cfg). Built-in MediaPlugin instantiates MediaStore directly.',
        zh: '预留扩展注册表（无内置键，locations 指向 agert.plugins.media，规则为 build_from_cfg）。内置 MediaPlugin 直接创建 MediaStore。'
      },
      MCPS: {
        build: 'build_from_cfg',
        locations: 'agert.plugins.mcp',
        keys: 'extension slot (0 built-in keys)',
        en: 'Reserved extension registry under agert.plugins.mcp (build_from_cfg). Built-in MCPPlugin manages MCPClient connections directly.',
        zh: '预留扩展注册表（无内置键，locations 指向 agert.plugins.mcp，规则为 build_from_cfg）。内置 MCPPlugin 直接管理 MCPClient。'
      },
      AGENTS: {
        build: 'build_from_cfg',
        locations: '[] (none)',
        keys: 'extension slot (0 built-in keys)',
        en: 'Core extension slot with no lazy locations (build_from_cfg). Register custom Agent builders or resolve dotted paths ("pkg.mod.Cls").',
        zh: '内核空扩展槽（无延迟导入路径，规则为 build_from_cfg），用于注册自定义 Agent 构建器或解析点分路径。'
      },
      MESSAGES: {
        build: 'build_from_cfg',
        locations: '[] (none)',
        keys: 'extension slot (0 built-in keys)',
        en: 'Core extension slot with no lazy locations (build_from_cfg). Reserved for custom Message / block factories.',
        zh: '内核空扩展槽（无延迟导入路径，规则为 build_from_cfg），预留用于自定义 Message 或消息块工厂。'
      }
    };

    const strip = panel.closest('.registry-strip');
    let pinnedKey = 'MODELS';

    function render(key) {
      const item = REGISTRY_PROBES[key] || REGISTRY_PROBES.MODELS;
      pills.forEach((pill) => {
        pill.setAttribute('aria-pressed', String(pill.dataset.registry === key));
      });
      const isFlat = item.build === 'build_flat';
      const buildLabel = isFlat
        ? (isZh ? 'build_flat · 非递归（保留嵌套字典）' : 'build_flat · non-recursive (preserves nested dicts)')
        : (isZh ? 'build_from_cfg · 递归构建嵌套 {"type"}' : 'build_from_cfg · recursive nested {"type"}');
      const locLbl = isZh ? '延迟导入路径' : 'Lazy locations';
      const keysLbl = isZh ? '内置键' : 'Built-in keys';

      panel.innerHTML = `
        <div class="probe-head">
          <span class="probe-title">${esc(key)}</span>
          <span class="badge ${isFlat ? 'teal' : 'iris'}">${esc(buildLabel)}</span>
        </div>
        <div class="probe-meta">
          <span>${esc(locLbl)}: <code class="inline-code">${esc(item.locations)}</code></span>
          <span>${esc(keysLbl)}: <code class="inline-code">${esc(item.keys)}</code></span>
        </div>
        <p class="probe-desc">${esc(isZh ? item.zh : item.en)}</p>`;
    }

    pills.forEach((pill) => {
      const key = pill.dataset.registry;
      pill.addEventListener('click', () => {
        pinnedKey = key;
        render(pinnedKey);
      });
      pill.addEventListener('mouseenter', () => render(key));
      pill.addEventListener('focus', () => render(key));
    });

    if (strip) {
      strip.addEventListener('mouseleave', () => render(pinnedKey));
    }

    render(pinnedKey);
  }

  /* ---------- Generic Code Copy Buttons ---------- */

  function initCopyButtons() {
    document.querySelectorAll('.copy-btn[data-copy-target]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const target = document.getElementById(btn.dataset.copyTarget);
        if (target) {
          const clean = target.textContent.replace(/^\$\s+/gm, '').trim();
          copyText(clean, btn);
        }
      });
    });
  }

  /* ---------- Boot ---------- */

  document.addEventListener('DOMContentLoaded', () => {
    const refreshCanvasTheme = initHeroCanvas();
    initTheme(refreshCanvasTheme);
    initLangLinks();
    initChrome();
    initSpotlightAndTilt();
    initLightbox();
    initSandbox();
    initHookProbes();
    initPluginAssembler();
    initFrontEnds();
    initModelProviders();
    initRegistryProbes();
    initCopyButtons();
  });
})();
