/* Molded Governance — California Governance & Records Job Board Frontend Logic */

const state = {
  region: "all",
  topic: "all",
  source: "all",
  search: "",
  hasCompensation: false,
  boundsMin: 30000,
  boundsMax: 400000,
  minSalary: null,
  maxSalary: null,
  sort: "relevance",
  summary: null,
  jobs: [],
  pollTimer: null,
  jobsRequestSeq: 0,
  jobsAbortCtrl: null,
};

const els = {
  scheduleLabel: document.getElementById("schedule-label"),
  lastRefreshed: document.getElementById("last-refreshed"),
  nextRefresh: document.getElementById("next-refresh"),
  refreshBtn: document.getElementById("refresh-btn"),
  refreshBtnLabel: document.getElementById("refresh-btn-label"),
  exportCsvBtn: document.getElementById("export-csv-btn"),
  crawlBanner: document.getElementById("crawl-banner"),
  crawlBannerText: document.getElementById("crawl-banner-text"),

  statTotal: document.getElementById("stat-total"),
  statGov: document.getElementById("stat-gov"),
  statLi: document.getElementById("stat-li"),
  statGjWrap: document.getElementById("stat-gj-wrap"),
  statGj: document.getElementById("stat-gj"),
  statIndeedWrap: document.getElementById("stat-indeed-wrap"),
  statIndeed: document.getElementById("stat-indeed"),
  statComp: document.getElementById("stat-comp"),

  regionFilters: document.getElementById("region-filters"),
  searchInput: document.getElementById("search-input"),
  topicSelect: document.getElementById("topic-select"),
  sourceSelect: document.getElementById("source-select"),
  sortSelect: document.getElementById("sort-select"),
  compOnlyCheckbox: document.getElementById("comp-only-checkbox"),
  topicChips: document.getElementById("topic-chips"),

  salaryReadout: document.getElementById("salary-readout"),
  dualSliderWrap: document.getElementById("dual-slider-wrap"),
  salaryMinSlider: document.getElementById("salary-min-slider"),
  salaryMaxSlider: document.getElementById("salary-max-slider"),
  salaryMinInput: document.getElementById("salary-min-input"),
  salaryMaxInput: document.getElementById("salary-max-input"),
  sliderTrackFill: document.getElementById("slider-track-fill"),
  presetBtns: Array.from(document.querySelectorAll(".preset-btn")),

  resultsCount: document.getElementById("results-count"),
  clearFiltersBtn: document.getElementById("clear-filters-btn"),
  jobsList: document.getElementById("jobs-list"),
  emptyState: document.getElementById("empty-state"),
  emptyResetBtn: document.getElementById("empty-reset-btn"),

  historyCountLabel: document.getElementById("history-count-label"),
  apiKeyNote: document.getElementById("api-key-note"),
  crawlHistoryBody: document.getElementById("crawl-history-body"),

  drawerBackdrop: document.getElementById("drawer-backdrop"),
  jobDrawer: document.getElementById("job-drawer"),
  drawerCloseBtn: document.getElementById("drawer-close-btn"),
  drawerBadges: document.getElementById("drawer-badges"),
  drawerTitle: document.getElementById("drawer-title"),
  drawerOrg: document.getElementById("drawer-org"),
  drawerLocation: document.getElementById("drawer-location"),
  drawerRegion: document.getElementById("drawer-region"),
  drawerCompensation: document.getElementById("drawer-compensation"),
  drawerType: document.getElementById("drawer-type"),
  drawerDates: document.getElementById("drawer-dates"),
  drawerTopics: document.getElementById("drawer-topics"),
  drawerDescription: document.getElementById("drawer-description"),
  drawerApplyLink: document.getElementById("drawer-apply-link"),
};

function escapeHtml(str) {
  return String(str || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function formatDateTime(isoStr) {
  if (!isoStr) return "—";
  try {
    const dt = new Date(isoStr);
    if (Number.isNaN(dt.getTime())) return isoStr;
    return new Intl.DateTimeFormat("en-US", {
      month: "short",
      day: "numeric",
      hour: "numeric",
      minute: "2-digit",
      timeZoneName: "short",
    }).format(dt);
  } catch {
    return isoStr;
  }
}

function formatNumber(val) {
  return Number(val).toLocaleString("en-US");
}

function formatCurrencyShort(val) {
  return `$${formatNumber(val)}`;
}

function parseSalaryText(raw) {
  const cleaned = String(raw || "").trim().replace(/[$,\s]/g, "").toLowerCase();
  if (!cleaned) return null;
  const kMatch = cleaned.match(/^(\d+(?:\.\d+)?)k$/);
  if (kMatch) {
    const num = Math.round(parseFloat(kMatch[1]) * 1000);
    return num > 0 ? num : null;
  }
  const num = parseInt(cleaned.replace(/[^\d]/g, ""), 10);
  if (!Number.isFinite(num) || num <= 0) return null;
  return num;
}

function getNormalizedSalaryRange() {
  let lo = state.minSalary;
  let hi = state.maxSalary;
  if (lo !== null && hi !== null && lo > hi) {
    [lo, hi] = [hi, lo];
  }
  return { lo, hi };
}

function isSalaryFiltered() {
  return state.minSalary !== null || state.maxSalary !== null;
}

function syncSalaryUI(opts = {}) {
  const { skipMinInput = false, skipMaxInput = false } = opts;
  const { lo, hi } = getNormalizedSalaryRange();

  const sliderLo = lo !== null ? lo : state.boundsMin;
  const sliderHi = hi !== null ? hi : state.boundsMax;

  els.salaryMinSlider.min = state.boundsMin;
  els.salaryMinSlider.max = state.boundsMax;
  els.salaryMaxSlider.min = state.boundsMin;
  els.salaryMaxSlider.max = state.boundsMax;

  const clampedLo = Math.max(state.boundsMin, Math.min(sliderLo, state.boundsMax));
  const clampedHi = Math.max(state.boundsMin, Math.min(sliderHi, state.boundsMax));

  els.salaryMinSlider.value = clampedLo;
  els.salaryMaxSlider.value = clampedHi;

  // Prevent min thumb from getting trapped underneath max thumb when they meet
  const midpoint = (state.boundsMin + state.boundsMax) / 2;
  const minNeedsTop = clampedLo >= clampedHi && clampedLo > midpoint;
  els.salaryMinSlider.classList.toggle("thumb-top", minNeedsTop);
  els.salaryMaxSlider.classList.toggle("thumb-top", !minNeedsTop && clampedLo >= clampedHi);

  if (!skipMinInput && document.activeElement !== els.salaryMinInput) {
    els.salaryMinInput.value = state.minSalary !== null ? formatNumber(state.minSalary) : "";
  }
  if (!skipMaxInput && document.activeElement !== els.salaryMaxInput) {
    els.salaryMaxInput.value = state.maxSalary !== null ? formatNumber(state.maxSalary) : "";
  }
  els.salaryMinInput.placeholder = formatNumber(state.boundsMin);
  els.salaryMaxInput.placeholder = formatNumber(state.boundsMax);

  // Visual track highlight between thumbs
  const span = Math.max(1, state.boundsMax - state.boundsMin);
  const leftPct = ((clampedLo - state.boundsMin) / span) * 100;
  const rightPct = 100 - ((clampedHi - state.boundsMin) / span) * 100;
  els.sliderTrackFill.style.left = `${Math.max(0, Math.min(100, leftPct))}%`;
  els.sliderTrackFill.style.right = `${Math.max(0, Math.min(100, rightPct))}%`;

  // Readout reflects the exact effective filter range
  if (lo === null && hi === null) {
    els.salaryReadout.textContent = "Any salary";
  } else if (lo !== null && hi !== null) {
    els.salaryReadout.textContent = `${formatCurrencyShort(lo)} – ${formatCurrencyShort(hi)} / yr`;
  } else if (lo !== null) {
    els.salaryReadout.textContent = `${formatCurrencyShort(lo)}+ / yr`;
  } else {
    els.salaryReadout.textContent = `Up to ${formatCurrencyShort(hi)} / yr`;
  }

  // Highlight matching preset button
  els.presetBtns.forEach((btn) => {
    const p = btn.dataset.preset;
    let active = false;
    if (p === "any") active = lo === null && hi === null;
    if (p === "75k") active = lo === 75000 && hi === null;
    if (p === "120k") active = lo === 120000 && hi === null;
    if (p === "180k") active = lo === 180000 && hi === null;
    btn.classList.toggle("active", active);
  });
}

function buildFilterParams() {
  const params = new URLSearchParams();
  if (state.region !== "all") params.set("region", state.region);
  if (state.topic !== "all") params.set("topic", state.topic);
  if (state.source !== "all") params.set("source", state.source);
  if (state.search.trim()) params.set("search", state.search.trim());
  if (state.hasCompensation) params.set("has_compensation", "true");
  const { lo, hi } = getNormalizedSalaryRange();
  if (lo !== null) params.set("min_salary", String(lo));
  if (hi !== null) params.set("max_salary", String(hi));
  params.set("sort", state.sort);
  return params;
}

function hasActiveFilters() {
  return (
    state.region !== "all" ||
    state.topic !== "all" ||
    state.source !== "all" ||
    state.search.trim() !== "" ||
    state.hasCompensation ||
    isSalaryFiltered()
  );
}

async function fetchSummary() {
  const resp = await fetch("/api/summary");
  const data = await resp.json();
  state.summary = data;
  if (data.salary_bounds) {
    const newMin = data.salary_bounds.min || 30000;
    const newMax = data.salary_bounds.max || 400000;
    if (newMin !== state.boundsMin || newMax !== state.boundsMax) {
      state.boundsMin = newMin;
      state.boundsMax = newMax;
      syncSalaryUI();
    }
  }
  renderSummary(data);
}

async function fetchJobs() {
  const reqId = ++state.jobsRequestSeq;
  if (state.jobsAbortCtrl) {
    state.jobsAbortCtrl.abort();
  }
  const ctrl = new AbortController();
  state.jobsAbortCtrl = ctrl;

  const params = buildFilterParams();
  try {
    const resp = await fetch(`/api/jobs?${params.toString()}`, { signal: ctrl.signal });
    const data = await resp.json();
    if (reqId !== state.jobsRequestSeq) return;
    state.jobs = data.jobs || [];
    renderJobs(state.jobs);
  } catch (err) {
    if (err && err.name === "AbortError") return;
    console.error("Failed to fetch jobs:", err);
  }
}

function getSourceMeta(source) {
  if (source === "governmentjobs") return { short: "GovernmentJobs", full: "GovernmentJobs.com", cls: "gov" };
  if (source === "linkedin") return { short: "LinkedIn", full: "LinkedIn", cls: "li" };
  if (source === "google_jobs") return { short: "Google Jobs", full: "Google Jobs", cls: "gj" };
  if (source === "indeed") return { short: "Indeed", full: "Indeed", cls: "indeed" };
  return { short: source || "Job Board", full: source || "Job Board", cls: "li" };
}

function renderSummary(data) {
  if (!data) return;

  if (data.schedule) {
    els.scheduleLabel.textContent = data.schedule.label;
    els.nextRefresh.textContent = formatDateTime(data.schedule.next_run_time);
  }
  if (data.last_run) {
    els.lastRefreshed.textContent = formatDateTime(data.last_run.finished_at || data.last_run.started_at);
  } else {
    els.lastRefreshed.textContent = "Not run yet";
  }

  const gjCount = data.source_counts?.google_jobs ?? 0;
  const indeedCount = data.source_counts?.indeed ?? 0;
  const gjConfigured = Boolean(data.source_configured?.google_jobs);
  const indeedConfigured = Boolean(data.source_configured?.indeed);

  els.statTotal.textContent = data.total_jobs ?? 0;
  els.statGov.textContent = data.source_counts?.governmentjobs ?? 0;
  els.statLi.textContent = data.source_counts?.linkedin ?? 0;
  els.statGj.textContent = gjCount;
  els.statIndeed.textContent = indeedCount;
  els.statGjWrap.classList.toggle("hidden", !gjConfigured && gjCount === 0);
  els.statIndeedWrap.classList.toggle("hidden", !indeedConfigured && indeedCount === 0);
  els.statComp.textContent = data.with_compensation ?? 0;

  if (!gjConfigured || !indeedConfigured) {
    els.apiKeyNote.classList.remove("hidden");
    els.apiKeyNote.innerHTML =
      "<strong>Google Jobs &amp; Indeed:</strong> Set <code>SERPAPI_API_KEY</code> (free 100 searches/mo) or <code>JSEARCH_API_KEY</code> in your environment (e.g., Render → Environment) and click <strong>Refresh Now</strong> to pull postings from Google Jobs and Indeed.";
  } else {
    els.apiKeyNote.classList.add("hidden");
  }

  updateCrawlBanner(data.crawl_state);

  const regionButtons = [
    { key: "all", label: "All California", count: data.total_jobs ?? 0 },
    ...(data.regions || []).map((r) => ({
      key: r,
      label: r,
      count: data.region_counts?.[r] ?? 0,
    })),
  ];
  if ((data.statewide_count ?? 0) > 0) {
    regionButtons.push({
      key: data.statewide_region,
      label: "Statewide / Other CA",
      count: data.statewide_count,
    });
  }

  els.regionFilters.innerHTML = regionButtons
    .map(
      (btn) => `
      <button
        type="button"
        role="tab"
        aria-selected="${state.region === btn.key}"
        class="region-pill ${state.region === btn.key ? "active" : ""}"
        data-region="${escapeHtml(btn.key)}"
      >
        <span>${escapeHtml(btn.label)}</span>
        <span class="pill-count">${btn.count}</span>
      </button>`
    )
    .join("");

  els.regionFilters.querySelectorAll(".region-pill").forEach((el) => {
    el.addEventListener("click", () => {
      state.region = el.dataset.region;
      renderSummary(state.summary);
      fetchJobs();
    });
  });

  const topics = data.topics || [];
  const currentTopic = state.topic;
  els.topicSelect.innerHTML =
    `<option value="all">All Governance Topics</option>` +
    topics
      .map(
        (t) =>
          `<option value="${escapeHtml(t)}" ${currentTopic === t ? "selected" : ""}>${escapeHtml(t)} (${data.topic_counts?.[t] ?? 0})</option>`
      )
      .join("");

  const chipItems = [
    { key: "all", label: "All Topics" },
    ...topics.map((t) => ({ key: t, label: t, count: data.topic_counts?.[t] ?? 0 })),
  ];
  els.topicChips.innerHTML = chipItems
    .map(
      (c) => `
      <button
        type="button"
        class="topic-chip ${state.topic === c.key ? "active" : ""}"
        data-topic="${escapeHtml(c.key)}"
      >
        ${escapeHtml(c.label)}${c.count !== undefined ? ` · ${c.count}` : ""}
      </button>`
    )
    .join("");

  els.topicChips.querySelectorAll(".topic-chip").forEach((el) => {
    el.addEventListener("click", () => {
      state.topic = el.dataset.topic;
      els.topicSelect.value = state.topic;
      renderSummary(state.summary);
      fetchJobs();
    });
  });

  const runs = data.recent_runs || [];
  els.historyCountLabel.textContent = `${runs.length} ${runs.length === 1 ? "run" : "runs"} logged`;
  if (runs.length === 0) {
    els.crawlHistoryBody.innerHTML = `<tr><td colspan="8" class="muted">No crawls recorded yet. Click "Refresh Now" to run the initial crawl.</td></tr>`;
  } else {
    els.crawlHistoryBody.innerHTML = runs
      .map(
        (run) => `
        <tr>
          <td class="tabular">${escapeHtml(formatDateTime(run.finished_at || run.started_at))}</td>
          <td>${escapeHtml(run.trigger_type)}</td>
          <td><span class="status-pill ${escapeHtml(run.status)}">${escapeHtml(run.status)}</span></td>
          <td class="tabular">${run.govjobs_count ?? 0}</td>
          <td class="tabular">${run.linkedin_count ?? 0}</td>
          <td class="tabular">${run.google_jobs_count ?? 0}</td>
          <td class="tabular">${run.indeed_count ?? 0}</td>
          <td class="tabular">${run.total_active ?? 0}</td>
        </tr>`
      )
      .join("");
  }
}

function formatAnnualEquivalent(job) {
  if (job.salary_min_annual == null) return "";
  const disp = (job.compensation_display || "").toLowerCase();
  if (disp.includes("/ yr") || disp.includes("annual")) return "";
  const lo = job.salary_min_annual;
  const hi = job.salary_max_annual ?? lo;
  if (hi !== lo) {
    return `≈ ${formatCurrencyShort(lo)} – ${formatCurrencyShort(hi)} / yr`;
  }
  return `≈ ${formatCurrencyShort(lo)} / yr`;
}

function renderJobs(jobs) {
  const count = jobs.length;
  const regionText = state.region === "all" ? "California" : state.region;
  els.resultsCount.textContent = `${count} ${count === 1 ? "posting" : "postings"} in ${regionText}`;
  els.clearFiltersBtn.classList.toggle("hidden", !hasActiveFilters());

  if (count === 0) {
    els.jobsList.innerHTML = "";
    els.emptyState.classList.remove("hidden");
    return;
  }

  els.emptyState.classList.add("hidden");
  els.jobsList.innerHTML = jobs
    .map((job, idx) => {
      const src = getSourceMeta(job.source);
      const hasComp = job.salary_min_annual !== null && job.salary_min_annual !== undefined;
      const annualEq = formatAnnualEquivalent(job);
      const dateNote = job.closing_date
        ? job.closing_date
        : job.posted_date
        ? `Posted ${job.posted_date}`
        : "";

      const topicBadges = (job.topics || [])
        .slice(0, 3)
        .map((t) => `<span class="topic-tag">${escapeHtml(t)}</span>`)
        .join("");

      return `
        <button type="button" class="job-row" role="listitem" data-index="${idx}">
          <div class="job-main">
            <div class="job-title-line">
              <span class="job-title">${escapeHtml(job.title)}</span>
            </div>
            <div class="job-org">${escapeHtml(job.organization)}</div>
            <div class="job-tags">
              <span class="source-badge ${src.cls}">${escapeHtml(src.short)}</span>
              ${topicBadges}
            </div>
          </div>

          <div class="job-location-cell">
            <span class="location-city">${escapeHtml(job.location_raw)}</span>
            <span class="location-region">${escapeHtml(job.region)}</span>
          </div>

          <div class="job-comp-cell">
            <span class="comp-value ${hasComp ? "" : "undisclosed"}">${escapeHtml(job.compensation_display)}</span>
            ${annualEq ? `<span class="comp-annual-eq">${escapeHtml(annualEq)}</span>` : ""}
            ${dateNote ? `<span class="job-meta-sub">${escapeHtml(dateNote)}</span>` : ""}
          </div>
        </button>
      `;
    })
    .join("");

  els.jobsList.querySelectorAll(".job-row").forEach((row) => {
    row.addEventListener("click", () => {
      const idx = Number(row.dataset.index);
      const job = state.jobs[idx];
      if (job) openDrawer(job);
    });
  });
}

function openDrawer(job) {
  const src = getSourceMeta(job.source);
  els.drawerBadges.innerHTML = `
    <span class="source-badge ${src.cls}">${escapeHtml(src.full)}</span>
  `;
  els.drawerTitle.textContent = job.title;
  els.drawerOrg.textContent = job.organization;
  els.drawerLocation.textContent = job.location_raw;
  els.drawerRegion.textContent = job.region;

  const annualEq = formatAnnualEquivalent(job);
  els.drawerCompensation.textContent = annualEq
    ? `${job.compensation_display} (${annualEq})`
    : job.compensation_display;

  els.drawerType.textContent = job.job_type || "Not specified";

  const dateParts = [];
  if (job.posted_date) dateParts.push(`Posted ${job.posted_date}`);
  if (job.closing_date) dateParts.push(job.closing_date);
  els.drawerDates.textContent = dateParts.length ? dateParts.join(" · ") : `Seen ${formatDateTime(job.last_seen_at)}`;

  els.drawerTopics.innerHTML = (job.topics || [])
    .map((t) => `<span class="topic-tag">${escapeHtml(t)}</span>`)
    .join("");

  els.drawerDescription.textContent =
    job.description_snippet ||
    "Open the original job listing on the source site to view full qualifications, duties, and application instructions.";

  els.drawerApplyLink.href = job.url;

  els.drawerBackdrop.classList.remove("hidden");
  els.jobDrawer.classList.remove("hidden");
  els.drawerCloseBtn.focus();
}

function closeDrawer() {
  els.drawerBackdrop.classList.add("hidden");
  els.jobDrawer.classList.add("hidden");
}

function updateCrawlBanner(crawlState) {
  if (!crawlState) return;
  const running = Boolean(crawlState.is_running);
  els.crawlBanner.classList.toggle("hidden", !running);
  els.refreshBtn.disabled = running;
  els.refreshBtnLabel.textContent = running ? "Crawling…" : "Refresh Now";
  if (running) {
    els.crawlBannerText.textContent = crawlState.message || "Crawling California postings...";
    startPollingCrawlStatus();
  }
}

function startPollingCrawlStatus() {
  if (state.pollTimer) return;
  state.pollTimer = setInterval(async () => {
    try {
      const resp = await fetch("/api/crawl/status");
      const data = await resp.json();
      updateCrawlBanner(data.crawl_state);
      if (!data.crawl_state?.is_running) {
        clearInterval(state.pollTimer);
        state.pollTimer = null;
        await Promise.all([fetchSummary(), fetchJobs()]);
      }
    } catch {
      // keep polling quietly
    }
  }, 2200);
}

async function triggerManualCrawl() {
  els.refreshBtn.disabled = true;
  els.refreshBtnLabel.textContent = "Starting…";
  try {
    const resp = await fetch("/api/crawl", { method: "POST" });
    const data = await resp.json();
    updateCrawlBanner({ is_running: true, message: data.message });
    startPollingCrawlStatus();
  } catch (err) {
    els.refreshBtn.disabled = false;
    els.refreshBtnLabel.textContent = "Refresh Now";
    console.error("Failed to trigger crawl:", err);
  }
}

function resetFilters() {
  state.region = "all";
  state.topic = "all";
  state.source = "all";
  state.search = "";
  state.hasCompensation = false;
  state.minSalary = null;
  state.maxSalary = null;
  els.searchInput.value = "";
  els.topicSelect.value = "all";
  els.sourceSelect.value = "all";
  els.compOnlyCheckbox.checked = false;
  els.salaryMinInput.value = "";
  els.salaryMaxInput.value = "";
  syncSalaryUI();
  renderSummary(state.summary);
  fetchJobs();
}

// Salary range slider, track click, and numeric input wiring
let salaryDebounce = null;
function scheduleSalaryFetch(delay = 140) {
  clearTimeout(salaryDebounce);
  salaryDebounce = setTimeout(fetchJobs, delay);
}

els.salaryMinSlider.addEventListener("pointerdown", () => {
  els.salaryMinSlider.classList.add("thumb-top");
  els.salaryMaxSlider.classList.remove("thumb-top");
});

els.salaryMaxSlider.addEventListener("pointerdown", () => {
  els.salaryMaxSlider.classList.add("thumb-top");
  els.salaryMinSlider.classList.remove("thumb-top");
});

els.salaryMinSlider.addEventListener("input", () => {
  let v = Number(els.salaryMinSlider.value);
  const currentMax = state.maxSalary !== null ? state.maxSalary : state.boundsMax;
  if (v > currentMax) {
    v = currentMax;
    els.salaryMinSlider.value = v;
  }
  state.minSalary = v <= state.boundsMin ? null : v;
  syncSalaryUI();
  scheduleSalaryFetch(100);
});

els.salaryMaxSlider.addEventListener("input", () => {
  let v = Number(els.salaryMaxSlider.value);
  const currentMin = state.minSalary !== null ? state.minSalary : state.boundsMin;
  if (v < currentMin) {
    v = currentMin;
    els.salaryMaxSlider.value = v;
  }
  state.maxSalary = v >= state.boundsMax ? null : v;
  syncSalaryUI();
  scheduleSalaryFetch(100);
});

// Clicking anywhere on the track snaps the nearest thumb to that dollar amount
els.dualSliderWrap.addEventListener("pointerdown", (e) => {
  if (e.target === els.salaryMinSlider || e.target === els.salaryMaxSlider) return;
  const rect = els.dualSliderWrap.getBoundingClientRect();
  const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / Math.max(1, rect.width)));
  const step = 5000;
  const rawVal = state.boundsMin + ratio * (state.boundsMax - state.boundsMin);
  const snapped = Math.round(rawVal / step) * step;
  const curMin = state.minSalary !== null ? state.minSalary : state.boundsMin;
  const curMax = state.maxSalary !== null ? state.maxSalary : state.boundsMax;

  const distMin = Math.abs(snapped - curMin);
  const distMax = Math.abs(snapped - curMax);
  if (distMin < distMax || (distMin === distMax && snapped < curMin)) {
    const nextMin = Math.min(snapped, curMax);
    state.minSalary = nextMin <= state.boundsMin ? null : nextMin;
    els.salaryMinSlider.classList.add("thumb-top");
    els.salaryMaxSlider.classList.remove("thumb-top");
  } else {
    const nextMax = Math.max(snapped, curMin);
    state.maxSalary = nextMax >= state.boundsMax ? null : nextMax;
    els.salaryMaxSlider.classList.add("thumb-top");
    els.salaryMinSlider.classList.remove("thumb-top");
  }
  syncSalaryUI();
  fetchJobs();
});

function commitSalaryInputs() {
  const parsedMin = parseSalaryText(els.salaryMinInput.value);
  const parsedMax = parseSalaryText(els.salaryMaxInput.value);
  let lo = parsedMin;
  let hi = parsedMax;
  if (lo !== null && hi !== null && lo > hi) {
    [lo, hi] = [hi, lo];
  }
  state.minSalary = lo;
  state.maxSalary = hi;
  els.salaryMinInput.value = lo !== null ? formatNumber(lo) : "";
  els.salaryMaxInput.value = hi !== null ? formatNumber(hi) : "";
  syncSalaryUI();
  fetchJobs();
}

els.salaryMinInput.addEventListener("input", () => {
  const raw = els.salaryMinInput.value.trim();
  if (raw === "") {
    state.minSalary = null;
    syncSalaryUI({ skipMinInput: true });
    scheduleSalaryFetch(200);
    return;
  }
  const parsed = parseSalaryText(raw);
  // Wait for realistic annual amount (>= $10,000) while typing unless user uses 'k' suffix
  if (parsed !== null && parsed >= 10000) {
    state.minSalary = parsed;
    syncSalaryUI({ skipMinInput: true });
    scheduleSalaryFetch(280);
  }
});

els.salaryMaxInput.addEventListener("input", () => {
  const raw = els.salaryMaxInput.value.trim();
  if (raw === "") {
    state.maxSalary = null;
    syncSalaryUI({ skipMaxInput: true });
    scheduleSalaryFetch(200);
    return;
  }
  const parsed = parseSalaryText(raw);
  if (parsed !== null && parsed >= 10000) {
    state.maxSalary = parsed;
    syncSalaryUI({ skipMaxInput: true });
    scheduleSalaryFetch(280);
  }
});

[els.salaryMinInput, els.salaryMaxInput].forEach((inp) => {
  inp.addEventListener("blur", commitSalaryInputs);
  inp.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      commitSalaryInputs();
      inp.blur();
    }
  });
});

els.presetBtns.forEach((btn) => {
  btn.addEventListener("click", () => {
    const p = btn.dataset.preset;
    if (p === "any") {
      state.minSalary = null;
      state.maxSalary = null;
    } else if (p === "75k") {
      state.minSalary = 75000;
      state.maxSalary = null;
    } else if (p === "120k") {
      state.minSalary = 120000;
      state.maxSalary = null;
    } else if (p === "180k") {
      state.minSalary = 180000;
      state.maxSalary = null;
    }
    syncSalaryUI();
    fetchJobs();
  });
});

// Wire remaining controls
let searchDebounce = null;
els.searchInput.addEventListener("input", () => {
  clearTimeout(searchDebounce);
  searchDebounce = setTimeout(() => {
    state.search = els.searchInput.value;
    fetchJobs();
  }, 180);
});

els.topicSelect.addEventListener("change", () => {
  state.topic = els.topicSelect.value;
  renderSummary(state.summary);
  fetchJobs();
});

els.sourceSelect.addEventListener("change", () => {
  state.source = els.sourceSelect.value;
  fetchJobs();
});

els.sortSelect.addEventListener("change", () => {
  state.sort = els.sortSelect.value;
  fetchJobs();
});

els.compOnlyCheckbox.addEventListener("change", () => {
  state.hasCompensation = els.compOnlyCheckbox.checked;
  fetchJobs();
});

els.clearFiltersBtn.addEventListener("click", resetFilters);
els.emptyResetBtn.addEventListener("click", resetFilters);
els.refreshBtn.addEventListener("click", triggerManualCrawl);

els.exportCsvBtn.addEventListener("click", () => {
  const params = buildFilterParams();
  window.location.href = `/api/jobs/export.csv?${params.toString()}`;
});

els.drawerCloseBtn.addEventListener("click", closeDrawer);
els.drawerBackdrop.addEventListener("click", closeDrawer);
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !els.jobDrawer.classList.contains("hidden")) {
    closeDrawer();
  }
});

// Initial load
(async function init() {
  syncSalaryUI();
  await Promise.all([fetchSummary(), fetchJobs()]);
})();
