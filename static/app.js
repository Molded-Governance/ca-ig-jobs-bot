/* California Records & Information Governance Job Tracker — Frontend Logic */

const state = {
  region: "all",
  topic: "all",
  source: "all",
  search: "",
  hasCompensation: false,
  sort: "relevance",
  summary: null,
  jobs: [],
  pollTimer: null,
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
  statComp: document.getElementById("stat-comp"),

  regionFilters: document.getElementById("region-filters"),
  searchInput: document.getElementById("search-input"),
  topicSelect: document.getElementById("topic-select"),
  sourceSelect: document.getElementById("source-select"),
  sortSelect: document.getElementById("sort-select"),
  compOnlyCheckbox: document.getElementById("comp-only-checkbox"),
  topicChips: document.getElementById("topic-chips"),

  resultsCount: document.getElementById("results-count"),
  clearFiltersBtn: document.getElementById("clear-filters-btn"),
  jobsList: document.getElementById("jobs-list"),
  emptyState: document.getElementById("empty-state"),
  emptyResetBtn: document.getElementById("empty-reset-btn"),

  historyCountLabel: document.getElementById("history-count-label"),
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

function buildFilterParams() {
  const params = new URLSearchParams();
  if (state.region !== "all") params.set("region", state.region);
  if (state.topic !== "all") params.set("topic", state.topic);
  if (state.source !== "all") params.set("source", state.source);
  if (state.search.trim()) params.set("search", state.search.trim());
  if (state.hasCompensation) params.set("has_compensation", "true");
  params.set("sort", state.sort);
  return params;
}

function hasActiveFilters() {
  return (
    state.region !== "all" ||
    state.topic !== "all" ||
    state.source !== "all" ||
    state.search.trim() !== "" ||
    state.hasCompensation
  );
}

async function fetchSummary() {
  const resp = await fetch("/api/summary");
  const data = await resp.json();
  state.summary = data;
  renderSummary(data);
}

async function fetchJobs() {
  const params = buildFilterParams();
  const resp = await fetch(`/api/jobs?${params.toString()}`);
  const data = await resp.json();
  state.jobs = data.jobs || [];
  renderJobs(state.jobs);
}

function renderSummary(data) {
  if (!data) return;

  // Schedule & refresh metadata
  if (data.schedule) {
    els.scheduleLabel.textContent = data.schedule.label;
    els.nextRefresh.textContent = formatDateTime(data.schedule.next_run_time);
  }
  if (data.last_run) {
    els.lastRefreshed.textContent = formatDateTime(data.last_run.finished_at || data.last_run.started_at);
  } else {
    els.lastRefreshed.textContent = "Not run yet";
  }

  // Stats
  els.statTotal.textContent = data.total_jobs ?? 0;
  els.statGov.textContent = data.source_counts?.governmentjobs ?? 0;
  els.statLi.textContent = data.source_counts?.linkedin ?? 0;
  els.statComp.textContent = data.with_compensation ?? 0;

  // Live crawl state banner
  updateCrawlBanner(data.crawl_state);

  // Region filter pills (All California + the 6 target California regions)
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
      label: "Statewide / Remote CA",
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

  // Topic dropdown & chips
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

  const chipItems = [{ key: "all", label: "All Topics" }, ...topics.map((t) => ({ key: t, label: t, count: data.topic_counts?.[t] ?? 0 }))];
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

  // Crawl run history
  const runs = data.recent_runs || [];
  els.historyCountLabel.textContent = `${runs.length} ${runs.length === 1 ? "run" : "runs"} logged`;
  if (runs.length === 0) {
    els.crawlHistoryBody.innerHTML = `<tr><td colspan="6" class="muted">No crawls recorded yet. Click "Refresh Now" to run the initial crawl.</td></tr>`;
  } else {
    els.crawlHistoryBody.innerHTML = runs
      .map(
        (run) => `
        <tr>
          <td class="mono">${escapeHtml(formatDateTime(run.finished_at || run.started_at))}</td>
          <td>${escapeHtml(run.trigger_type)}</td>
          <td><span class="status-pill ${escapeHtml(run.status)}">${escapeHtml(run.status)}</span></td>
          <td class="mono">${run.govjobs_count}</td>
          <td class="mono">${run.linkedin_count}</td>
          <td class="mono">${run.total_active}</td>
        </tr>`
      )
      .join("");
  }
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
      const isGov = job.source === "governmentjobs";
      const sourceLabel = isGov ? "GovernmentJobs" : "LinkedIn";
      const sourceClass = isGov ? "gov" : "li";
      const hasComp = job.salary_min_annual !== null && job.salary_min_annual !== undefined;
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
              <span class="source-badge ${sourceClass}">${sourceLabel}</span>
              ${topicBadges}
            </div>
          </div>

          <div class="job-location-cell">
            <span class="location-city">${escapeHtml(job.location_raw)}</span>
            <span class="location-region">${escapeHtml(job.region)}</span>
          </div>

          <div class="job-comp-cell">
            <span class="comp-value ${hasComp ? "" : "undisclosed"}">${escapeHtml(job.compensation_display)}</span>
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
  const isGov = job.source === "governmentjobs";
  els.drawerBadges.innerHTML = `
    <span class="source-badge ${isGov ? "gov" : "li"}">${isGov ? "GovernmentJobs.com" : "LinkedIn"}</span>
  `;
  els.drawerTitle.textContent = job.title;
  els.drawerOrg.textContent = job.organization;
  els.drawerLocation.textContent = job.location_raw;
  els.drawerRegion.textContent = job.region;
  els.drawerCompensation.textContent = job.compensation_display;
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
  els.searchInput.value = "";
  els.topicSelect.value = "all";
  els.sourceSelect.value = "all";
  els.compOnlyCheckbox.checked = false;
  renderSummary(state.summary);
  fetchJobs();
}

// Wire event listeners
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
  await Promise.all([fetchSummary(), fetchJobs()]);
})();
