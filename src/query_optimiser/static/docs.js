(() => {
  const main = document.querySelector(".docs-main");
  const navigation = document.querySelector("#docs-navigation");
  if (!main || !navigation) return;

  const slug = (value) => value
    .toLowerCase()
    .replace(/[`]/g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");
  const titleOf = (heading) => heading.textContent.trim();
  const sectionNames = new Set(["Getting Started", "Demo Database", "Tools", "Resources", "Prompts", "Safety Guardrails"]);
  const sectionLabels = {
    "Getting Started": "Getting Started",
    "Demo Database": "Demo Database",
    "Tools": "Tools",
    "Resources": "Resources",
    "Prompts": "Prompts",
    "Safety Guardrails": "Safety Guardrails",
  };
  const componentSections = new Map([
    ["Tools", ["tool", "Tools"]],
    ["Resources", ["resource", "Resources"]],
    ["Prompts", ["prompt", "Prompts"]],
  ]);
  const sectionHeadings = [...main.querySelectorAll("h2")];

  const heroHeading = main.querySelector("h1");
  if (heroHeading) {
    heroHeading.id = "overview";
    const hero = document.createElement("header");
    hero.className = "hero";
    let node = heroHeading;
    while (node && node.tagName !== "H2") {
      const next = node.nextElementSibling;
      hero.append(node);
      node = next;
    }
    main.prepend(hero);
    const badges = document.createElement("div");
    badges.className = "hero-badges";
    badges.innerHTML = [
      '<span class="hero-badge protocol">MCP Streamable HTTP</span>',
      '<span class="hero-badge">Read-Only Guarded</span>',
      '<span class="hero-badge count">7 Tools · 5 Resources · 2 Prompts</span>',
      '<span class="hero-badge live" data-server-status>Checking server…</span>',
    ].join("");
    hero.append(badges);
    fetch("/health", { cache: "no-store" })
      .then((response) => {
        if (!response.ok) throw new Error("Health endpoint returned an error.");
        const status = hero.querySelector("[data-server-status]");
        status.textContent = "Server online";
        status.classList.add("online");
      })
      .catch(() => {
        const status = hero.querySelector("[data-server-status]");
        status.textContent = "Server status unavailable";
        status.classList.add("offline");
      });
  }

  for (const heading of main.querySelectorAll("h2, h3")) {
    heading.id = slug(titleOf(heading));
  }

  const navGroups = [];
  for (const section of sectionHeadings) {
    const group = document.createElement("div");
    group.className = "nav-group";
    group.dataset.group = titleOf(section);
    const groupTitle = document.createElement("div");
    groupTitle.className = "nav-group-title";
    groupTitle.textContent = sectionLabels[titleOf(section)] || titleOf(section);
    group.append(groupTitle);
    navGroups.push(group);

    const addLink = (heading, nested) => {
      const link = document.createElement("a");
      link.className = nested ? "nav-link nested" : "nav-link";
      link.href = `#${heading.id}`;
      link.dataset.target = heading.id;
      link.dataset.search = titleOf(heading).toLowerCase();
      link.textContent = titleOf(heading);
      group.append(link);
    };
    addLink(section, false);

    let sibling = section.nextElementSibling;
    while (sibling && sibling.tagName !== "H2") {
      if (sibling.tagName === "H3") addLink(sibling, true);
      sibling = sibling.nextElementSibling;
    }
    navigation.append(group);
  }

  const createPortalControls = (section, componentType) => {
    const controls = document.createElement("div");
    controls.className = "portal-controls";
    controls.innerHTML = `
      <button class="portal-button" type="button" data-expand-all>Expand all</button>
      <button class="portal-button" type="button" data-collapse-all>Collapse all</button>`;
    section.after(controls);
    controls.addEventListener("click", (event) => {
      const button = event.target.closest("button");
      if (!button) return;
      const open = button.hasAttribute("data-expand-all");
      for (const card of main.querySelectorAll(`details.doc-card[data-component="${componentType}"]`)) {
        card.open = open;
      }
    });
  };

  for (const section of sectionHeadings) {
    const sectionTitle = titleOf(section);
    if (!componentSections.has(sectionTitle)) continue;
    const [componentType] = componentSections.get(sectionTitle);
    createPortalControls(section, componentType);

    let heading = section.nextElementSibling;
    while (heading && heading.tagName !== "H2") {
      if (heading.tagName !== "H3") {
        heading = heading.nextElementSibling;
        continue;
      }

      const detail = document.createElement("details");
      detail.className = "doc-card";
      detail.dataset.component = componentType;
      detail.id = heading.id;

      const summary = document.createElement("summary");
      const title = document.createElement("span");
      title.className = "card-title";
      title.innerHTML = heading.innerHTML;
      const pill = document.createElement("span");
      pill.className = `summary-pill ${componentType}`;
      pill.textContent = componentType;
      const chevron = document.createElement("span");
      chevron.className = "card-chevron";
      chevron.setAttribute("aria-hidden", "true");
      chevron.textContent = "›";
      summary.append(title, pill, chevron);

      const body = document.createElement("div");
      body.className = "accordion-body";
      const inner = document.createElement("div");
      inner.className = "accordion-inner";
      body.append(inner);
      detail.append(summary, body);

      let next = heading.nextElementSibling;
      heading.replaceWith(detail);
      while (next && next.tagName !== "H2" && next.tagName !== "H3") {
        const following = next.nextElementSibling;
        inner.append(next);
        next = following;
      }
      heading = next;
    }
  }

  const gettingStarted = sectionHeadings.find((heading) => titleOf(heading) === "Getting Started");
  if (gettingStarted) {
    const tabHeadings = [];
    let sibling = gettingStarted.nextElementSibling;
    while (sibling && sibling.tagName !== "H2") {
      if (sibling.tagName === "H3") tabHeadings.push(sibling);
      sibling = sibling.nextElementSibling;
    }
    if (tabHeadings.length) {
      const tabs = document.createElement("section");
      tabs.className = "connection-tabs";
      const tabList = document.createElement("div");
      tabList.className = "tab-list";
      tabList.setAttribute("role", "tablist");
      tabs.append(tabList);
      tabHeadings[0].before(tabs);

      tabHeadings.forEach((heading, index) => {
        const button = document.createElement("button");
        button.className = "tab-button";
        button.type = "button";
        button.role = "tab";
        button.id = `${heading.id}-tab`;
        button.dataset.tab = heading.id;
        button.setAttribute("aria-controls", `${heading.id}-panel`);
        button.setAttribute("aria-selected", String(index === 0));
        button.tabIndex = index === 0 ? 0 : -1;
        button.textContent = titleOf(heading);
        tabList.append(button);

        const panel = document.createElement("div");
        panel.className = "tab-panel";
        panel.id = `${heading.id}-panel`;
        panel.setAttribute("role", "tabpanel");
        panel.setAttribute("aria-labelledby", button.id);
        panel.hidden = index !== 0;
        let next = heading.nextElementSibling;
        const content = [];
        while (next && next.tagName !== "H2" && next.tagName !== "H3") {
          const following = next.nextElementSibling;
          content.push(next);
          next = following;
        }
        panel.append(heading, ...content);
        tabs.append(panel);
      });

      const activateTab = (button) => {
        for (const candidate of tabList.querySelectorAll(".tab-button")) {
          const active = candidate === button;
          candidate.setAttribute("aria-selected", String(active));
          candidate.tabIndex = active ? 0 : -1;
          document.getElementById(candidate.getAttribute("aria-controls")).hidden = !active;
        }
      };
      tabList.addEventListener("click", (event) => {
        const button = event.target.closest(".tab-button");
        if (button) activateTab(button);
      });
      tabList.addEventListener("keydown", (event) => {
        if (!["ArrowLeft", "ArrowRight"].includes(event.key)) return;
        const buttons = [...tabList.querySelectorAll(".tab-button")];
        const current = buttons.indexOf(document.activeElement);
        const shift = event.key === "ArrowRight" ? 1 : -1;
        const next = buttons[(current + shift + buttons.length) % buttons.length];
        next.focus();
        activateTab(next);
      });
    }
  }

  const replaceMarker = (marker, replacement) => {
    const paragraph = [...main.querySelectorAll("p")].find((item) => item.textContent.trim() === marker);
    if (paragraph) paragraph.replaceWith(replacement);
  };

  const benchmark = document.createElement("div");
  benchmark.className = "benchmark-card";
  benchmark.innerHTML = `
    <h3>Benchmark stage</h3>
    <p>Slide through the measured query progression from an unindexed scan to a verified index. The HypoPG step shows planner cost only; the final step is the measured indexed execution.</p>
    <div class="range-row">
      <input type="range" min="0" max="2" step="1" value="0" aria-label="Select benchmark stage" data-benchmark-range>
      <output class="range-value" data-benchmark-index>1 / 3</output>
    </div>
    <div class="compare-track"><span class="compare-marker" data-benchmark-marker></span></div>
    <strong data-benchmark-label></strong>
    <div class="metric-grid">
      <div class="metric"><span class="metric-label">Execution time</span><span class="metric-value" data-benchmark-time></span></div>
      <div class="metric"><span class="metric-label">Planner cost</span><span class="metric-value" data-benchmark-cost></span></div>
      <div class="metric"><span class="metric-label">Buffer activity</span><span class="metric-value" data-benchmark-buffers></span></div>
    </div>
    <p class="metric-note" data-benchmark-note></p>
    <h3>Foreign-key index comparison</h3>
    <label for="probe-range">Move between the non-leading and leading-column index cases.</label>
    <div class="range-row">
      <input id="probe-range" type="range" min="0" max="1" step="1" value="0" aria-label="Compare foreign-key index cases" data-probe-range>
      <output class="range-value" data-probe-index>Before</output>
    </div>
    <div class="metric-grid">
      <div class="metric"><span class="metric-label">Query time</span><span class="metric-value" data-probe-time></span></div>
      <div class="metric"><span class="metric-label">B-tree probes</span><span class="metric-value" data-probe-count></span></div>
      <div class="metric"><span class="metric-label">Index shape</span><span class="metric-value" data-probe-shape></span></div>
    </div>`;
  replaceMarker("[benchmark-comparison]", benchmark);

  const simulator = document.createElement("div");
  simulator.className = "simulator";
  simulator.innerHTML = `
    <h3>Try a sample statement</h3>
    <p>Choose an example or edit the SQL. This browser-only preview is intentionally simple; the server uses SQLGlot's PostgreSQL AST parser and does not rely on this JavaScript check.</p>
    <div class="sample-row">
      <button class="sample-button" type="button" data-sample="safe">Read-only SELECT</button>
      <button class="sample-button" type="button" data-sample="write">Write statement</button>
      <button class="sample-button" type="button" data-sample="multi">Multiple statements</button>
    </div>
    <textarea aria-label="SQL to simulate" data-simulator-input>SELECT user_id, status FROM orders WHERE user_id = 42 AND status = 'pending';</textarea>
    <div class="sample-row"><button class="portal-button" type="button" data-simulate>Check guardrails</button></div>
    <div class="sim-result" role="status" aria-live="polite" data-simulator-result></div>
    <p class="sim-warning">This is an explanatory UI, not a SQL security boundary. A real request still goes through the server-side AST checks, read-only transaction, and timeout.</p>
    <h3>Guardrail stages</h3>
    <div class="range-row">
      <input type="range" min="0" max="3" step="1" value="0" aria-label="Select guardrail stage" data-guardrail-range>
      <output class="range-value" data-guardrail-index>Stage 1 / 4</output>
    </div>
    <strong data-guardrail-title></strong>
    <p class="metric-note" data-guardrail-copy></p>`;
  replaceMarker("[guardrail-simulator]", simulator);

  const benchmarkStages = [
    {
      label: "Unindexed sequential scan",
      time: "44.65 ms",
      cost: "Not same run",
      buffers: "2,610 shared hits",
      note: "Measured on the documented orders filter/join benchmark (300K-row scenario).",
    },
    {
      label: "HypoPG virtual index",
      time: "Planner only",
      cost: "2,137 → 1,176.87",
      buffers: "No disk index written",
      note: "Separate 100K-row HypoPG scenario: planner cost fell 44.93%. This is not an execution-time measurement.",
    },
    {
      label: "Indexed index scan",
      time: "0.234 ms",
      cost: "Not same run",
      buffers: "6 shared hits",
      note: "Measured indexed result in the 300K-row scenario; about 191× faster than its 44.65 ms baseline.",
    },
  ];
  const benchmarkRange = benchmark.querySelector("[data-benchmark-range]");
  const updateBenchmark = () => {
    const index = Number(benchmarkRange.value);
    const stage = benchmarkStages[index];
    benchmark.querySelector("[data-benchmark-index]").textContent = `${index + 1} / 3`;
    benchmark.querySelector("[data-benchmark-marker]").style.left = `${index * 50}%`;
    benchmark.querySelector("[data-benchmark-label]").textContent = stage.label;
    benchmark.querySelector("[data-benchmark-time]").textContent = stage.time;
    benchmark.querySelector("[data-benchmark-cost]").textContent = stage.cost;
    benchmark.querySelector("[data-benchmark-buffers]").textContent = stage.buffers;
    benchmark.querySelector("[data-benchmark-note]").textContent = stage.note;
  };
  benchmarkRange.addEventListener("input", updateBenchmark);
  updateBenchmark();

  const probeRange = benchmark.querySelector("[data-probe-range]");
  const updateProbe = () => {
    const after = probeRange.value === "1";
    benchmark.querySelector("[data-probe-index]").textContent = after ? "After" : "Before";
    benchmark.querySelector("[data-probe-time]").textContent = after ? "2.914 ms" : "11.299 ms";
    benchmark.querySelector("[data-probe-count]").textContent = after ? "1" : "11";
    benchmark.querySelector("[data-probe-shape]").textContent = after ? "(order_id)" : "(quantity, order_id)";
  };
  probeRange.addEventListener("input", updateProbe);
  updateProbe();

  const sqlInput = simulator.querySelector("[data-simulator-input]");
  const result = simulator.querySelector("[data-simulator-result]");
  const stageRange = simulator.querySelector("[data-guardrail-range]");
  const guardrailStages = [
    ["Input received", "The server receives the SQL text as a tool argument."],
    ["SQLGlot parse and AST check", "The query tools require exactly one SELECT and reject write or schema-changing AST nodes."],
    ["Read-only transaction", "Database connections set session transaction characteristics to READ ONLY; explain_query_plan also sets it locally."],
    ["5,000 ms statement timeout", "PostgreSQL cancels an individual statement that runs beyond statement_timeout = 5000."],
  ];
  let allowedPreview = false;
  const classifySql = () => {
    const text = sqlInput.value.trim();
    const statements = text.split(";").map((item) => item.trim()).filter(Boolean);
    const beginsSelect = /^(select|with)\b/i.test(text);
    const containsWrite = /\b(insert|update|delete|drop|alter|create|truncate|command)\b/i.test(text);
    allowedPreview = statements.length === 1 && beginsSelect && !containsWrite;
    result.className = `sim-result ${allowedPreview ? "allowed" : "blocked"}`;
    result.textContent = allowedPreview
      ? "Preview: this resembles one SELECT. Server-side parsing and database safeguards still apply."
      : "Preview: this would not pass the single-SELECT guardrail. No SQL was sent to a database.";
    updateGuardrailStage();
  };
  const updateGuardrailStage = () => {
    const index = Number(stageRange.value);
    const [title, description] = guardrailStages[index];
    simulator.querySelector("[data-guardrail-index]").textContent = `Stage ${index + 1} / 4`;
    const blockedAtAst = !allowedPreview && index >= 1;
    simulator.querySelector("[data-guardrail-title]").textContent = blockedAtAst && index === 1
      ? "Rejected by SQLGlot AST check"
      : blockedAtAst
        ? `Not reached: ${title}`
        : title;
    simulator.querySelector("[data-guardrail-copy]").textContent = blockedAtAst
      ? "The statement is rejected during SQL validation before a database connection is opened."
      : description;
  };
  simulator.querySelector("[data-simulate]").addEventListener("click", classifySql);
  simulator.querySelectorAll("[data-sample]").forEach((button) => {
    button.addEventListener("click", () => {
      const examples = {
        safe: "SELECT user_id, status FROM orders WHERE user_id = 42 AND status = 'pending';",
        write: "DELETE FROM orders WHERE status = 'pending';",
        multi: "SELECT 1; DROP TABLE orders;",
      };
      sqlInput.value = examples[button.dataset.sample];
      classifySql();
    });
  });
  stageRange.addEventListener("input", updateGuardrailStage);
  classifySql();

  const connectionTabs = main.querySelector(".connection-tabs");
  const activateConnectionForAnchor = (id) => {
    const panel = document.getElementById(`${id}-panel`);
    if (!panel) return;
    const button = connectionTabs?.querySelector(`[data-tab="${id}"]`);
    if (button) button.click();
  };

  navigation.addEventListener("click", (event) => {
    const link = event.target.closest(".nav-link");
    if (!link) return;
    const id = link.dataset.target;
    activateConnectionForAnchor(id);
    const target = document.getElementById(id);
    const card = target?.closest("details.doc-card");
    if (card) card.open = true;
    document.body.classList.remove("nav-open");
    document.querySelector(".mobile-menu-toggle")?.setAttribute("aria-expanded", "false");
    document.querySelector(".mobile-menu-toggle")?.setAttribute("aria-label", "Open documentation menu");
  });

  const filter = document.querySelector("#docs-filter");
  filter?.addEventListener("input", () => {
    const query = filter.value.trim().toLowerCase();
    for (const group of navigation.querySelectorAll(".nav-group")) {
      let visible = false;
      for (const link of group.querySelectorAll(".nav-link")) {
        link.hidden = Boolean(query) && !link.dataset.search.includes(query);
        visible ||= !link.hidden;
      }
      group.hidden = !visible;
    }
  });

  for (const table of main.querySelectorAll("table")) {
    const wrapper = document.createElement("div");
    wrapper.className = "table-scroll";
    table.before(wrapper);
    wrapper.append(table);
  }

  for (const row of main.querySelectorAll("table tbody tr")) {
    const cell = row.cells[0];
    if (!cell) continue;
    const label = cell.textContent.trim();
    const required = label.startsWith("REQUIRED");
    const optional = label.startsWith("OPTIONAL");
    const parameter = cell.querySelector("code");
    if ((!required && !optional) || !parameter) continue;
    const badge = document.createElement("span");
    badge.className = `param-badge ${required ? "required" : "optional"}`;
    badge.textContent = required ? "Required" : "Optional";
    cell.replaceChildren(badge, document.createTextNode(" "), parameter);
  }

  for (const pre of main.querySelectorAll("pre")) {
    const wrapper = document.createElement("div");
    wrapper.className = "code-wrap";
    pre.before(wrapper);
    wrapper.append(pre);
    const button = document.createElement("button");
    button.className = "copy-button";
    button.type = "button";
    button.textContent = "Copy";
    button.setAttribute("aria-label", "Copy code block");
    wrapper.append(button);
    button.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(pre.innerText);
        button.textContent = "Copied";
        button.classList.add("copied");
      } catch {
        button.textContent = "Copy unavailable";
      }
      window.setTimeout(() => {
        button.textContent = "Copy";
        button.classList.remove("copied");
      }, 1600);
    });
  }

  const menuToggle = document.querySelector(".mobile-menu-toggle");
  const backdrop = document.querySelector(".sidebar-backdrop");
  const toggleMenu = () => {
    const open = document.body.classList.toggle("nav-open");
    menuToggle?.setAttribute("aria-expanded", String(open));
    menuToggle?.setAttribute("aria-label", open ? "Close documentation menu" : "Open documentation menu");
    if (backdrop) backdrop.hidden = !open;
  };
  menuToggle?.addEventListener("click", toggleMenu);
  backdrop?.addEventListener("click", toggleMenu);

  if ("IntersectionObserver" in window) {
    const scrollTargets = [...main.querySelectorAll("h2, details.doc-card")];
    const observer = new IntersectionObserver((entries) => {
      const visible = entries
        .filter((entry) => entry.isIntersecting)
        .sort((left, right) => left.boundingClientRect.top - right.boundingClientRect.top);
      if (!visible.length) return;
      const activeId = visible[0].target.id;
      navigation.querySelectorAll(".nav-link").forEach((link) => {
        const active = link.dataset.target === activeId;
        link.classList.toggle("active", active);
        if (active) link.setAttribute("aria-current", "location");
        else link.removeAttribute("aria-current");
      });
    }, { rootMargin: "-12% 0px -72% 0px", threshold: 0 });
    scrollTargets.forEach((target) => observer.observe(target));
  }
})();
