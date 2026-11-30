/* ==========================================================================
   AgeRT Project Landing Page — Native Interactive Controller
   Zero external dependencies. Handles theme sync, hero Web UI rail sandbox,
   plugin JSON assembler, front-end tabs, model backend preview, and copy.
   ========================================================================== */

(() => {
  'use strict';

  const isZh = (document.documentElement.lang || '').toLowerCase().startsWith('zh');
  const root = document.documentElement;
  const darkQuery = window.matchMedia('(prefers-color-scheme: dark)');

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
    return esc(raw).replace(
      /(&quot;(?:\\.|[^&])*?&quot;)(?=\s*:)|(&quot;(?:\\.|[^&])*?&quot;)|\b(true|false|null)\b|(-?\d+(?:\.\d+)?)/g,
      (match, key, str, bool, num) => {
        if (key) {
          if (key === '&quot;type&quot;') return `<span class="tok-f">${key}</span>`;
          return `<span class="tok-k">${key}</span>`;
        }
        if (str) return `<span class="tok-s">${str}</span>`;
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
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.select();
        document.execCommand('copy');
        ta.remove();
      }
      const prev = btn.dataset.label || btn.textContent;
      btn.dataset.label = prev;
      btn.textContent = isZh ? '已复制' : 'Copied';
      btn.classList.add('copied');
      clearTimeout(btn._timer);
      btn._timer = setTimeout(() => {
        btn.textContent = prev;
        btn.classList.remove('copied');
      }, 1600);
    } catch (_) {
      /* Ignore clipboard errors in restricted frames */
    }
  }

  /* ---------- Theme & Architecture SVG Sync ---------- */

  function currentTheme() {
    if (root.dataset.theme === 'dark' || root.dataset.theme === 'light') {
      return root.dataset.theme;
    }
    return darkQuery.matches ? 'dark' : 'light';
  }

  function syncThemeAssets() {
    const theme = currentTheme();
    const src = theme === 'dark'
      ? './srcs/agert-architecture-dark.svg'
      : './srcs/agert-architecture-light.svg';
    document.querySelectorAll('.arch-img').forEach((img) => {
      if (img.getAttribute('src') !== src) img.setAttribute('src', src);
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

  function initTheme() {
    syncThemeAssets();
    const toggle = document.getElementById('theme-toggle');
    if (toggle) {
      toggle.addEventListener('click', () => {
        const next = currentTheme() === 'dark' ? 'light' : 'dark';
        root.dataset.theme = next;
        try { localStorage.setItem('agert-theme', next); } catch (_) {}
        syncThemeAssets();
      });
    }
    if (darkQuery.addEventListener) {
      darkQuery.addEventListener('change', syncThemeAssets);
    }
  }

  /* ---------- Smart Language Link Resolution ---------- */

  function initLangLinks() {
    const inHtmls = /\/htmls\/[^/]*$/i.test(window.location.pathname);
    if (!inHtmls) return;
    document.querySelectorAll('[data-lang-link]').forEach((a) => {
      const target = a.dataset.langLink === 'zh' ? './agert_zh.html' : './agert.html';
      a.setAttribute('href', target);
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
        let activeId = sections[0].id;
        for (const sec of sections) {
          if (sec.getBoundingClientRect().top <= 130) activeId = sec.id;
        }
        links.forEach((a) => {
          a.classList.toggle('active', a.getAttribute('href') === `#${activeId}`);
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
      lastFocus = document.activeElement;
      box.hidden = false;
      document.body.style.overflow = 'hidden';
      if (closeBtn) closeBtn.focus();
    }
    function close() {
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
      if (e.key === 'Escape' && !box.hidden) close();
    });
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
        });
      });
    }

    function renderScenario(name, animate) {
      clearTimers();
      currentScenario = name;
      tabs.forEach((tab) => {
        tab.setAttribute('aria-selected', String(tab.dataset.scenario === name));
      });
      if (name === 'shell') {
        setMode('shell');
      } else if (currentMode === 'shell') {
        setMode('ask');
      }

      const blocks = getScenarioBlocks(name);
      if (!animate) {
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

    tabs.forEach((tab) => {
      tab.addEventListener('click', () => {
        if (tab.dataset.scenario === 'diff') diffDecision = null;
        renderScenario(tab.dataset.scenario, false);
      });
    });

    function triggerReplay() {
      if (currentScenario === 'diff') diffDecision = null;
      renderScenario(currentScenario, true);
    }

    if (replayBtn) replayBtn.addEventListener('click', triggerReplay);
    if (sendBtn) sendBtn.addEventListener('click', triggerReplay);

    modeBtns.forEach((btn) => {
      btn.addEventListener('click', () => {
        setMode(btn.dataset.mode);
        if (btn.dataset.mode === 'auto' && currentScenario === 'diff' && !diffDecision) {
          diffDecision = 'allow';
          renderScenario('diff', false);
        }
      });
    });

    setMode('ask');
    renderScenario('diff', false);
  }

  /* ---------- Interactive Module #2: Plugin Assembler ---------- */

  function initPluginAssembler() {
    const tiles = Array.from(document.querySelectorAll('.plugin-tile'));
    const presets = Array.from(document.querySelectorAll('.preset-btn'));
    const jsonEl = document.getElementById('assembler-json');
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
        hooks: ['ApprovalHook', 'EnvPrompt', 'Slash /commands'],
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
        hooks: ['SkillIndexPrompt'],
        regs: ['SKILLS']
      },
      memory: {
        cfg: { type: 'memory', store: { type: 'dict' }, k: 5 },
        tools: ['remember', 'recall'],
        hooks: ['MemoryRecallPrompt'],
        regs: ['MEMORIES']
      },
      search: {
        cfg: { type: 'search', search: { type: 'local', paths: ['docs/'] }, k: 5 },
        tools: ['search'],
        hooks: [],
        regs: ['SEARCHES']
      },
      media: {
        cfg: { type: 'media', root: 'wkdrs/media' },
        tools: [],
        hooks: ['MediaHook (media://)', 'resources["media"]'],
        regs: ['MEDIAS']
      },
      parser: {
        cfg: { type: 'parser', parser: { type: 'qwen' } },
        tools: [],
        hooks: ['TextToolCallParser'],
        regs: ['PARSERS']
      },
      replay: {
        cfg: { type: 'replay', path: 'wkdrs/trace.jsonl', turn: 2 },
        tools: [],
        hooks: ['TraceHistoryRestore'],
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
        spec.tools.forEach((x) => { if (!tools.includes(x)) tools.push(x); });
        spec.hooks.forEach((x) => { if (!hooks.includes(x)) hooks.push(x); });
        spec.regs.forEach((x) => { if (!regs.includes(x)) regs.push(x); });
        return spec.cfg;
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

      lastRawJson = JSON.stringify(fullConfig, null, 2);
      jsonEl.innerHTML = highlightJson(fullConfig);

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
    const tabs = Array.from(document.querySelectorAll('.fe-tab'));
    const panels = Array.from(document.querySelectorAll('.fe-panel'));
    if (!tabs.length || !panels.length) return;

    function activate(id, focusTab) {
      tabs.forEach((tab) => {
        const on = tab.dataset.fe === id;
        tab.setAttribute('aria-selected', String(on));
        tab.setAttribute('tabindex', on ? '0' : '-1');
        if (on && focusTab) tab.focus();
      });
      panels.forEach((panel) => {
        panel.hidden = panel.dataset.fePanel !== id;
      });
    }

    tabs.forEach((tab, idx) => {
      tab.addEventListener('click', () => activate(tab.dataset.fe, false));
      tab.addEventListener('keydown', (e) => {
        if (e.key === 'ArrowRight') {
          e.preventDefault();
          activate(tabs[(idx + 1) % tabs.length].dataset.fe, true);
        } else if (e.key === 'ArrowLeft') {
          e.preventDefault();
          activate(tabs[(idx - 1 + tabs.length) % tabs.length].dataset.fe, true);
        }
      });
    });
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
        en: 'Reads reasoning_content · env: MINIMAX_API_KEY · base_url: https://api.minimax.io/v1',
        zh: '读取 reasoning_content · 密钥：MINIMAX_API_KEY · 默认端点：https://api.minimax.io/v1'
      },
      mistral: {
        cfg: { type: 'mistral', model: 'mistral-large-4' },
        en: 'Mistral API · env: MISTRAL_API_KEY · base_url: https://api.mistral.ai/v1',
        zh: 'Mistral API · 密钥：MISTRAL_API_KEY · 默认端点：https://api.mistral.ai/v1'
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
    initTheme();
    initLangLinks();
    initChrome();
    initLightbox();
    initSandbox();
    initPluginAssembler();
    initFrontEnds();
    initModelProviders();
    initCopyButtons();
  });
})();
