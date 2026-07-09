let activeTicker = "";

const $ = (id) => document.getElementById(id);
const numberFormatter = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 });
const compactNumber = (value) => {
  const n = Number(value);
  if (!Number.isFinite(n)) return "-";
  const abs = Math.abs(n);
  if (abs >= 1_000_000_000) return `${numberFormatter.format(n / 1_000_000_000)}B`;
  if (abs >= 1_000_000) return `${numberFormatter.format(n / 1_000_000)}M`;
  return numberFormatter.format(n);
};
const money = (n) => n == null ? "-" : `$${compactNumber(n)}`;
const range = (r) => r ? `${money(r[0])} - ${money(r[1])}` : "-";
const formatValue = (value) => {
  if (Array.isArray(value)) return value.map(formatValue).join(" - ");
  if (typeof value === "number") return compactNumber(value);
  return value ?? "-";
};
const publishedTime = (item) => Date.parse(item?.published_at || "") || 0;
const sortByPublishedAt = (items) => [...(items || [])].sort((a, b) => publishedTime(b) - publishedTime(a));
const escapeHtml = (value) => String(value ?? "")
  .replaceAll("&", "&amp;")
  .replaceAll("<", "&lt;")
  .replaceAll(">", "&gt;")
  .replaceAll('"', "&quot;")
  .replaceAll("'", "&#39;");
const list = (items) => (items || []).map(x => `<li>${escapeHtml(x)}</li>`).join("");
const analysisOf = (report) => report.value_analysis?.analysis || null;
const firstAvailable = (...items) => items.find(x => x != null && x !== "");
const reportVisible = () => !$("reportView").classList.contains("hidden");

function statusClass(value) {
  const key = String(value || "").toLowerCase();
  if (key.includes("bullish") || key.includes("buy_zone") || key.includes("clear_buy") || key.includes("进入买入")) return "status-buy";
  if (key.includes("near_buy") || key.includes("value_watch") || key.includes("重点观察")) return "status-near";
  if (key.includes("neutral") || key.includes("watchlist") || key.includes("near_fair") || key.includes("合理区间")) return "status-watch";
  if (key.includes("bearish") || key.includes("overvalued") || key.includes("偏贵") || key.includes("高估")) return "status-expensive";
  if (key.includes("queued") || key.includes("running") || key.includes("missing") || key.includes("生成")) return "status-pending";
  if (key.includes("insufficient") || key.includes("unknown") || key.includes("数据不足")) return "status-muted";
  return "status-watch";
}

function badge(text, value = text) {
  return `<span class="status-pill ${statusClass(value)}">${escapeHtml(text || "-")}</span>`;
}

function profileStatusText(item) {
  if (item.profile_supported === false || item.profile_status === "unsupported") {
    return item.unsupported_reason || "暂不支持研究";
  }
  if (item.profile_status === "needs_review") {
    return "资料待复核";
  }
  return "资料已确认";
}

async function getJson(url, options) {
  const res = await fetch(url, options);
  if (!res.ok) throw new Error(`${res.status} ${url}`);
  return res.json();
}

async function loadWatchlist() {
  const data = await getJson("/api/watchlist");
  const items = normalizeWatchlistItems(data.items);
  $("watchlist").innerHTML = items.map(item => `
    <div class="stock-row">
      <button class="stock ${item.ticker === activeTicker ? "active" : ""}" data-ticker="${escapeHtml(item.ticker)}">
        <b>${escapeHtml(item.ticker)}</b>
        <span>${escapeHtml(item.company_name || item.industry || "US stock")}</span>
        <small>${escapeHtml(profileStatusText(item))}</small>
      </button>
      <button class="remove-stock" data-ticker="${escapeHtml(item.ticker)}" title="移出观察清单，保留历史数据" aria-label="移出 ${escapeHtml(item.ticker)}">×</button>
    </div>
  `).join("");
  document.querySelectorAll(".stock").forEach(btn => btn.addEventListener("click", () => loadReport(btn.dataset.ticker)));
  document.querySelectorAll(".remove-stock").forEach(btn => btn.addEventListener("click", () => removeFromWatchlist(btn.dataset.ticker)));
  renderWatchlistOverview(items);
}

function normalizeWatchlistItems(items) {
  return (items || []).map(item => {
    if (typeof item === "string") return {ticker: item, company_name: item};
    return {
      ticker: item.ticker,
      company_name: item.company_name || item.ticker,
      sector: item.sector,
      industry: item.industry,
      profile_status: item.profile_status,
      profile_supported: item.profile_supported,
      unsupported_reason: item.unsupported_reason,
    };
  }).filter(item => item.ticker);
}

async function removeFromWatchlist(ticker) {
  const target = String(ticker || "").toUpperCase();
  if (!target) return;
  const ok = window.confirm(`移出 ${target}？历史报告和缓存会保留，但它不会参与生成全部或未来自动更新。`);
  if (!ok) return;
  const data = await getJson(`/api/watchlist/${encodeURIComponent(target)}`, {method: "DELETE"});
  if (activeTicker === target) {
    activeTicker = normalizeWatchlistItems(data.items)[0]?.ticker || "";
    showHome();
    return;
  }
  await loadWatchlist();
}

function showHome() {
  $("homeView").classList.remove("hidden");
  $("reportView").classList.add("hidden");
  $("title").textContent = "观察清单价值概览";
  $("subtitle").textContent = "先看哪些公司进入好价格，再点开个股看完整价值分析。";
  $("valuationStatus").textContent = "Watchlist";
  $("valuationStatus").className = "badge status-watch";
  loadWatchlist();
}

function showReport() {
  $("homeView").classList.add("hidden");
  $("reportView").classList.remove("hidden");
}

async function renderWatchlistOverview(items) {
  const rows = await Promise.all(items.map(async (item) => {
    const ticker = typeof item === "string" ? item : item.ticker;
    try {
      const report = await getJson(`/api/report/${ticker}`);
      const valuation = report.valuation || {};
      const valueStatus = valuation.value_status || valuation.status_code || valuation.status;
      return `
        <tr>
          <td><button class="link-button" data-ticker="${escapeHtml(ticker)}">${escapeHtml(ticker)}</button></td>
          <td>${money(report.quote?.price)}</td>
          <td>${range(valuation.normalized_fair_value_range || valuation.fair_value_range)}</td>
          <td>${badge(valuation.status_label || valuation.status || valuation.value_status || "-", valueStatus)}</td>
          <td>${badge(report.offline_status || "ready", report.offline_status || "ready")}</td>
          <td><button class="action small generate-one" data-ticker="${escapeHtml(ticker)}" type="button">生成</button></td>
        </tr>`;
    } catch {
      return `<tr><td>${escapeHtml(ticker)}</td><td colspan="5" class="muted">尚未生成离线分析。</td></tr>`;
    }
  }));
  $("watchlistOverview").innerHTML = rows.join("") || `<tr><td colspan="6" class="muted">观察清单为空。</td></tr>`;
  document.querySelectorAll(".link-button[data-ticker]").forEach(btn => btn.addEventListener("click", () => loadReport(btn.dataset.ticker)));
  document.querySelectorAll(".generate-one[data-ticker]").forEach(btn => btn.addEventListener("click", () => startGeneration([btn.dataset.ticker])));
}

function renderReport(report) {
  const analysis = analysisOf(report);
  const valuation = report.valuation || {};
  const valueStatus = valuation.value_status || valuation.status_code || valuation.status;
  $("title").textContent = `${report.ticker} / ${report.company_name}`;
  $("subtitle").textContent = `${report.sector} / ${report.industry} · 分析时间 ${new Date(report.generated_at).toLocaleString()}`;
  renderQuote(report.quote, report.valuation);
  $("valuationStatus").textContent = firstAvailable(valuation.status_label, valuation.status, "-");
  $("valuationStatus").className = `badge ${statusClass(valueStatus)}`;
  $("fairValue").textContent = range(valuation.normalized_fair_value_range || valuation.fair_value_range);
  $("valueState").textContent = firstAvailable(valuation.status_label, valuation.status, "-");
  $("pricePosition").textContent = valuation.price_position?.summary || "";
  $("valueDecision").textContent = firstAvailable(analysis?.final_verdict?.decision, valuation.final_judgment?.decision, valuation.status_label, valuation.status, "-");
  $("conclusion").textContent = `一句话结论：${analysis?.final_verdict?.one_sentence || valuation.conclusion}`;
  if (report.offline_status && report.offline_status !== "ready") {
    $("conclusion").textContent = report.offline_message || $("conclusion").textContent;
  }
  $("finalDecision").textContent = firstAvailable(analysis?.final_verdict?.decision, valuation.final_judgment?.decision, valuation.status_label, valuation.status, "-");
  $("finalWhy").innerHTML = list(analysis?.final_verdict?.why || valuation.final_judgment?.why || valuation.why);
  $("longTermValue").textContent = analysis?.long_term_research_value?.summary || "尚未离线生成。";
  $("businessModel").textContent = analysis?.business_model?.summary || "尚未离线生成。";
  $("valuationView").textContent = analysis?.valuation?.summary || valuation.conclusion;
  $("safetyView").textContent = analysis?.margin_of_safety?.summary || valuation.price_position?.summary || "当前安全边际不足。";
  $("evidenceImpact").textContent = analysis?.new_evidence_impact?.summary || "等待离线结构化分析；当前不把新资料影响写成最终判断。";
  $("breaks").innerHTML = list(analysis?.thesis_break_conditions || report.thesis_breaks);
  $("compareSummary").textContent = analysis?.compared_with_previous?.summary || report.history?.summary || "暂无历史分析。";
  $("compareChanges").innerHTML = list(analysis?.compared_with_previous?.changes || report.history?.changes);
  renderValueMap(valuation);
  renderPriceZones(valuation, analysis);
  $("metrics").innerHTML = (report.metrics || []).map(m => `
    <tr>
      <td>${escapeHtml(m.name)}</td>
      <td><b>${escapeHtml(formatValue(m.value))}</b></td>
      <td>${escapeHtml(m.judgment)}</td>
      <td>${escapeHtml(m.formula)}<br><small>${escapeHtml(m.source_tag || "")} ${escapeHtml(m.period_end || "")}</small></td>
      <td><a href="${escapeHtml(m.source_url)}" target="_blank">原始数据</a></td>
    </tr>`).join("") || `<tr><td colspan="5" class="muted">数据不足，暂不计算财务质量。</td></tr>`;
  renderScenarios(valuation);
  renderValuationBasis(valuation);
  renderValuationModels(valuation);
  $("peers").innerHTML = (report.peers || []).map(p => `<tr><td>${escapeHtml(p.ticker)}</td><td>${escapeHtml(p.role)}</td><td>${escapeHtml(p.why_it_matters)}</td></tr>`).join("") || `<tr><td colspan="3" class="muted">同行资料尚未接入。</td></tr>`;
  renderNews(report.news, analysis);
}

function modelResultText(model) {
  if (model?.result_range) return range(model.result_range);
  if (model?.result_value != null) return money(model.result_value);
  return "-";
}

function signalText(signal) {
  return {
    bullish: "偏低/有吸引力",
    neutral: "中性",
    bearish: "偏贵",
    unknown: "数据不足",
  }[signal] || signal || "-";
}

function renderValueMap(valuation) {
  const rows = [
    ["保守底线", valuation.conservative_floor_range, "只回答“极端保守情况下值不值”。低于它通常才有明显安全垫。"],
    ["正常化合理价值", valuation.normalized_fair_value_range || valuation.fair_value_range, "综合五种模型后的主估值区间，本页的核心判断锚。"],
    ["乐观情景", valuation.optimistic_value_range, "需要更高增长、更强利润率或更好市场环境才能兑现。"],
  ];
  $("valueMap").innerHTML = `
    <div class="map-current ${statusClass(valuation.value_status || valuation.status_code || valuation.status)}">
      <label>当前价</label>
      <strong>${money(valuation.current_price)}</strong>
      <span>${escapeHtml(valuation.price_position?.summary || valuation.headline || "")}</span>
    </div>
    ${rows.map(([name, valueRange, note]) => `
      <div class="map-band">
        <label>${escapeHtml(name)}</label>
        <strong>${range(valueRange)}</strong>
        <span>${escapeHtml(note)}</span>
      </div>
    `).join("")}
  `;
}

function renderPriceZones(valuation, analysis) {
  const zones = valuation.price_zones || [];
  const priceAction = analysis?.price_action_for_value_investor || {};
  $("priceZoneDetails").innerHTML = zones.map(zone => `
    <div class="zone-row ${statusClass(zone.id)}">
      <b>${escapeHtml(zone.label || zone.name)}</b>
      <span>${escapeHtml(range(zone.range))}</span>
      <p>${escapeHtml(zone.action || "")}</p>
    </div>
  `).join("") || `
    <p><b>${range(valuation.ideal_buy_range)}</b>：${escapeHtml(priceAction.below_ideal_buy || "理想买入区。")}</p>
    <p><b>${range(valuation.acceptable_buy_range)}</b>：${escapeHtml(priceAction.acceptable_buy || "可接受买入区。")}</p>
    <p><b>${range(valuation.normalized_fair_value_range || valuation.fair_value_range)}</b>：${escapeHtml(priceAction.fair_value || "合理观察区。")}</p>
  `;
}

function renderScenarios(valuation) {
  const scenarioDcf = valuation.scenario_dcf;
  const intro = scenarioDcf?.probability_weighted_value != null
    ? `<p class="muted">概率加权 DCF：${money(scenarioDcf.probability_weighted_value)}。它不是目标价，而是用来检查合理价值区间是否离谱。</p>`
    : "";
  $("scenarios").innerHTML = intro + ((valuation.scenarios || []).map(s => `
    <div class="scenario-row">
      <b>${escapeHtml(s.name)} ${escapeHtml(s.range)}</b>
      <span>${escapeHtml(s.reason)}</span>
    </div>
  `).join("") || `<p class="muted">数据不足，暂不生成估值情景。</p>`);
}

function ratioText(value) {
  if (value == null || value === "") return "-";
  const n = Number(value);
  return Number.isFinite(n) ? `${numberFormatter.format(n)}x` : "-";
}

function renderValuationBasis(valuation) {
  const basis = valuation.valuation_basis || {};
  const rows = [
    ["上一财年 P/E", basis.latest_fy_pe],
    ["当前 TTM P/E", basis.ttm_pe],
    ["Forward P/E", basis.forward_pe],
    ["EV/EBITDA", basis.ev_to_ebitda],
    ["Owner Earnings 倍数", basis.owner_earnings_multiple],
    ["Normalized Cycle P/E", basis.normalized_cycle_pe],
  ];
  const cards = rows.map(([label, item]) => `
    <article class="basis-card">
      <label>${escapeHtml(label)}</label>
      <strong>${ratioText(item?.value)}</strong>
      <small>${escapeHtml(item?.source || "")}</small>
      <p>${escapeHtml(item?.meaning || "")}</p>
    </article>
  `).join("");
  $("valuationBasisDetails").innerHTML = `
    <div class="basis-note">${escapeHtml(valuation.valuation_basis_explanation || "不同估值口径回答不同问题；不能用单一 P/E 直接下结论。")}</div>
    ${cards}
  `;
}

function renderValuationModels(valuation) {
  const models = valuation.valuation_models || [];
  $("valuationModelDetails").innerHTML = models.map(model => `
    <article class="model-card ${statusClass(model.signal)}">
      <div class="model-head">
        <div>
          <h3>${escapeHtml(model.name)}</h3>
          <p>${escapeHtml(model.summary)}</p>
        </div>
        <div class="model-result">
          <label>${escapeHtml(signalText(model.signal))}</label>
          <strong>${modelResultText(model)}</strong>
        </div>
      </div>
      <div class="model-grid">
        <section>
          <label>计算方式</label>
          <p>${escapeHtml(model.calculation?.formula || "未提供公式。")}</p>
          <dl class="input-grid">
            ${Object.entries(model.calculation?.inputs || {}).map(([key, value]) => `
              <dt>${escapeHtml(key)}</dt><dd>${escapeHtml(formatValue(value))}</dd>
            `).join("")}
          </dl>
        </section>
        <section>
          <label>怎么解读</label>
          <ul>${list(model.interpretation)}</ul>
        </section>
        <section>
          <label>局限性</label>
          <ul>${list(model.limitations)}</ul>
        </section>
      </div>
    </article>
  `).join("") || `<p class="muted">估值模型数据不足，暂不展示细节。</p>`;
}

function renderQuote(quote, valuation) {
  $("currentPrice").textContent = money(quote.price);
  $("quoteSource").textContent = `${quote.source} · ${new Date(quote.fetched_at).toLocaleTimeString()}`;
  if (valuation?.current_price != null) {
    $("valuationStatus").title = `距离理想买入区上沿：${valuation.distance_to_ideal_high}%`;
  }
}

function renderNews(news, analysis) {
  const s = news.summary || {};
  $("newsMeta").textContent = `抓取时间 ${new Date(news.fetched_at).toLocaleString()} · 候选 ${s.candidate_count ?? "-"} · 纳入 ${s.included_count ?? "-"} · 未纳入 ${s.excluded_count ?? "-"} · ${news.window}`;
  const summaries = new Map((analysis?.included_evidence_summaries || []).map(x => [x.url || x.title, x]));
  const included = sortByPublishedAt(news.items.filter(x => x.included));
  const excluded = sortByPublishedAt(news.items.filter(x => !x.included));
  $("includedNews").innerHTML = included.map(n => includedNewsCard(n, summaries.get(n.url) || summaries.get(n.title))).join("") || `<p class="muted">没有可用正文的新新闻。</p>`;
  $("excludedNews").innerHTML = excluded.map(excludedNewsCard).join("") || `<p class="muted">没有排除项。</p>`;
}

function includedNewsCard(n, summary) {
  const date = n.published_at || "无发布时间";
  const facts = (n.key_facts || []).map(x => `<li>${escapeHtml(x)}</li>`).join("");
  const tags = (n.impact_tags || []).map(x => `<span class="tag">${escapeHtml(x)}</span>`).join("");
  const reasons = (n.selection_reasons || []).slice(0, 4).map(escapeHtml).join("；");
  return `<article class="news">
    <a href="${escapeHtml(n.url)}" target="_blank">${escapeHtml(date)} | ${escapeHtml(n.title)}</a>
    <small>${escapeHtml(n.source)} · ${escapeHtml(n.reason)}</small>
    <p><b>纳入依据：</b>综合分 ${n.selection_score ?? "-"}${reasons ? `；${reasons}` : ""}</p>
    <p><b>中文总结：</b>${escapeHtml(summary?.chinese_summary || "本次离线分析未返回中文总结。")}</p>
    <p><b>对分析影响：</b>${escapeHtml(summary?.impact_on_analysis || "等待离线结构化分析判断它具体影响增长、现金流、估值或风险中的哪一项。")}</p>
    ${tags ? `<div class="tags">${tags}</div>` : ""}
    ${facts ? `<ul>${facts}</ul>` : ""}
  </article>`;
}

function excludedNewsCard(n) {
  const date = n.published_at || "无发布时间";
  return `<article class="news excluded">
    <a href="${escapeHtml(n.url)}" target="_blank">${escapeHtml(date)} | ${escapeHtml(n.title)}</a>
    <small>${escapeHtml(n.source)}</small>
    <p><b>未纳入理由：</b>${escapeHtml(n.reason || "未读到正文或发布时间不足。")}${n.selection_score != null ? ` 综合分 ${n.selection_score}。` : ""}</p>
  </article>`;
}

function renderJudgmentContext(report, analysis) {
  const evidenceSummary = analysis?.new_evidence_impact?.summary || "等待离线结构化分析；当前不把新资料影响写成最终判断。";
  const evidenceImpacts = (analysis?.new_evidence_impact?.impacts || []).map(x => `${x.source_title || "资料"}：${x.impact}`);
  const compareSummary = analysis?.compared_with_previous?.summary || report.history?.summary || "暂无可比较的上次结构化分析。";
  const changes = analysis?.compared_with_previous?.changes || report.history?.changes || [];
  $("judgmentContext").innerHTML = `
    <div class="judgment-row">
      <label>判断依据与资料变化</label>
      <p>${escapeHtml(evidenceSummary)}</p>
      ${evidenceImpacts.length ? `<ul>${list(evidenceImpacts)}</ul>` : ""}
    </div>
    <div class="judgment-row">
      <label>和上次相比</label>
      <p>${escapeHtml(compareSummary)}</p>
      ${changes.length ? `<ul>${list(changes)}</ul>` : ""}
    </div>
  `;
}

function renderReport(report) {
  const analysis = analysisOf(report);
  const valuation = report.valuation || {};
  const valueStatus = valuation.value_status || valuation.status_code || valuation.status;
  $("title").textContent = `${report.ticker} / ${report.company_name}`;
  $("subtitle").textContent = `${report.sector} / ${report.industry} · 分析时间 ${new Date(report.generated_at).toLocaleString()}`;
  renderQuote(report.quote, report.valuation);
  $("valuationStatus").textContent = firstAvailable(valuation.status_label, valuation.status, "-");
  $("valuationStatus").className = `badge ${statusClass(valueStatus)}`;
  $("fairValue").textContent = range(valuation.normalized_fair_value_range || valuation.fair_value_range);
  $("valueState").textContent = firstAvailable(valuation.status_label, valuation.status, "-");
  $("pricePosition").textContent = valuation.price_position?.summary || "";
  $("valueDecision").textContent = firstAvailable(analysis?.final_verdict?.decision, valuation.final_judgment?.decision, valuation.status_label, valuation.status, "-");
  $("conclusion").textContent = `一句话结论：${analysis?.final_verdict?.one_sentence || valuation.conclusion}`;
  if (report.offline_status && report.offline_status !== "ready") {
    $("conclusion").textContent = report.offline_message || $("conclusion").textContent;
  }
  $("finalDecision").textContent = firstAvailable(analysis?.final_verdict?.decision, valuation.final_judgment?.decision, valuation.status_label, valuation.status, "-");
  $("finalWhy").innerHTML = list(analysis?.final_verdict?.why || valuation.final_judgment?.why || valuation.why);
  $("longTermValue").textContent = analysis?.long_term_research_value?.summary || "等待离线结构化分析；当前只展示可计算的财务和估值数据。";
  $("businessModel").textContent = analysis?.business_model?.summary || "等待离线结构化分析；当前不编造商业模式结论。";
  $("valuationView").textContent = analysis?.valuation?.summary || valuation.conclusion;
  $("safetyView").textContent = analysis?.margin_of_safety?.summary || valuation.price_position?.summary || "等待离线结构化分析；安全边际只按当前估值模型展示。";
  $("breaks").innerHTML = list(analysis?.thesis_break_conditions || report.thesis_breaks);
  renderJudgmentContext(report, analysis);
  renderValueMap(valuation);
  renderPriceZones(valuation, analysis);
  $("metrics").innerHTML = (report.metrics || []).map(m => `
    <tr>
      <td>${escapeHtml(m.name)}</td>
      <td><b>${escapeHtml(formatValue(m.value))}</b></td>
      <td>${escapeHtml(m.judgment)}</td>
      <td>${escapeHtml(m.formula)}<br><small>${escapeHtml(m.source_tag || "")} ${escapeHtml(m.period_end || "")}</small></td>
      <td><a href="${escapeHtml(m.source_url)}" target="_blank">原始数据</a></td>
    </tr>`).join("") || `<tr><td colspan="5" class="muted">数据不足，暂不计算财务质量。</td></tr>`;
  renderScenarios(valuation);
  renderValuationBasis(valuation);
  renderValuationModels(valuation);
  $("peers").innerHTML = (report.peers || []).map(p => `<tr><td>${escapeHtml(p.ticker)}</td><td>${escapeHtml(p.role)}</td><td>${escapeHtml(p.why_it_matters)}</td></tr>`).join("") || `<tr><td colspan="3" class="muted">同行资料尚未接入。</td></tr>`;
  renderNews(report.news, analysis);
}

function renderNews(news, analysis) {
  const s = news.summary || {};
  $("newsMeta").textContent = `抓取时间 ${new Date(news.fetched_at).toLocaleString()} · 候选 ${s.candidate_count ?? "-"} · 纳入 ${s.included_count ?? "-"} · 未纳入 ${s.excluded_count ?? "-"} · ${news.window}`;
  const summaries = new Map((analysis?.included_evidence_summaries || []).map(x => [x.url || x.title, x]));
  const included = sortByPublishedAt(news.items.filter(x => x.included));
  const excluded = sortByPublishedAt(news.items.filter(x => !x.included));
  $("includedNews").innerHTML = included.map(n => includedNewsCard(n, summaries.get(n.url) || summaries.get(n.title))).join("") || `<p class="muted">没有可用正文的新新闻。</p>`;
  $("excludedNews").innerHTML = excluded.map(excludedNewsCard).join("") || `<p class="muted">没有排除项。</p>`;
}

function includedNewsCard(n, summary) {
  const date = n.published_at || "无发布时间";
  const facts = (n.key_facts || []).map(x => `<li>${escapeHtml(x)}</li>`).join("");
  const tags = (n.impact_tags || []).map(x => `<span class="tag">${escapeHtml(x)}</span>`).join("");
  const reasons = (n.selection_reasons || []).slice(0, 4).map(escapeHtml).join("；");
  const summaryText = summary?.chinese_summary || "离线结构化分析未单独总结这条资料；这里只展示原始摘录和纳入依据。";
  const impactText = summary?.impact_on_analysis || "等待离线结构化分析判断它具体影响增长、现金流、估值或风险中的哪一项。";
  return `<article class="news">
    <a href="${escapeHtml(n.url)}" target="_blank">${escapeHtml(date)} | ${escapeHtml(n.title)}</a>
    <small>${escapeHtml(n.source)} · ${escapeHtml(n.reason)}</small>
    <p><b>纳入依据：</b>综合分 ${n.selection_score ?? "-"}${reasons ? `；${reasons}` : ""}</p>
    <p><b>中文总结：</b>${escapeHtml(summaryText)}</p>
    <p><b>对分析影响：</b>${escapeHtml(impactText)}</p>
    ${tags ? `<div class="tags">${tags}</div>` : ""}
    ${facts ? `<ul>${facts}</ul>` : ""}
  </article>`;
}

function excludedNewsCard(n) {
  const date = n.published_at || "无发布时间";
  return `<article class="news excluded">
    <a href="${escapeHtml(n.url)}" target="_blank">${escapeHtml(date)} | ${escapeHtml(n.title)}</a>
    <small>${escapeHtml(n.source)}</small>
    <p><b>未纳入理由：</b>${escapeHtml(n.reason || "未读到正文或发布时间不足。")}${n.selection_score != null ? ` 综合分 ${n.selection_score}。` : ""}</p>
  </article>`;
}

async function loadReport(ticker) {
  activeTicker = ticker;
  await loadWatchlist();
  showReport();
  let report;
  try {
    report = await getJson(`/api/report/${ticker}`);
  } catch (error) {
    $("title").textContent = ticker;
    $("subtitle").textContent = "当前还没有完整离线价值分析；可点击生成当前。";
    return;
  }
  renderReport(report);
}

async function startGeneration(tickers) {
  if (tickers.length === 1 && !tickers[0]) {
    $("jobStatus").innerHTML = `<p class="error-text">没有选中个股。</p>`;
    return;
  }
  const endpoint = tickers.length === 1 ? `/api/jobs/generate/${encodeURIComponent(tickers[0])}` : "/api/jobs/generate-all";
  try {
    const job = await getJson(endpoint, {method: "POST"});
    renderJob(job);
    pollJob(job.id);
  } catch (error) {
    const message = tickers.length === 0 ? "生成全部前请先添加个股。" : `生成任务启动失败：${error.message}`;
    $("jobStatus").innerHTML = `<p class="error-text">${escapeHtml(message)}</p>`;
  }
}

function renderJob(job) {
  const done = job.results?.length || 0;
  const total = job.tickers?.length || 0;
  const current = job.current_ticker ? ` · 当前 ${job.current_ticker}` : "";
  const errors = (job.results || []).filter(x => !x.ok).map(x => `${x.ticker}: ${x.error || "failed"}`).join("；");
  $("jobStatus").innerHTML = `${badge(job.status, job.status)} <span>${done}/${total}${current}</span>${errors ? `<p class="error-text">${escapeHtml(errors)}</p>` : ""}`;
}

async function pollJob(jobId) {
  const job = await getJson(`/api/jobs/${encodeURIComponent(jobId)}`);
  renderJob(job);
  if (job.status === "queued" || job.status === "running") {
    setTimeout(() => pollJob(jobId), 2000);
    return;
  }
  await loadWatchlist();
  if (reportVisible()) {
    await loadReport(activeTicker);
  } else {
    showHome();
  }
}

async function refreshQuote() {
  if (!reportVisible()) {
    loadWatchlist();
    return;
  }
  const quote = await getJson(`/api/quote/${activeTicker}`);
  renderQuote(quote);
}

$("search").addEventListener("keydown", async (event) => {
  if (event.key !== "Enter") return;
  const ticker = event.target.value.trim().toUpperCase();
  if (!ticker) return;
  await fetch(`/api/watchlist/${ticker}`, {method: "POST"});
  await loadWatchlist();
  await loadReport(ticker);
});

$("brandHome").addEventListener("click", showHome);
$("backHome").addEventListener("click", showHome);
$("generateCurrent").addEventListener("click", () => startGeneration([activeTicker]));
$("generateAll").addEventListener("click", () => startGeneration([]));

showHome();
setInterval(refreshQuote, 60_000);
