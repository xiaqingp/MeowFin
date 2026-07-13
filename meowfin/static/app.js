const $ = (id) => document.getElementById(id);
const number = new Intl.NumberFormat("en-US", {maximumFractionDigits: 2});
let activeTicker = "";
let activeView = "overview";
let activeReport = null;
let activeFundamental = null;
let activeResearch = null;

const escapeHtml = (value) => String(value ?? "").replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
const money = (value) => value == null ? "-" : `$${number.format(Number(value) / (Math.abs(Number(value)) >= 1e6 ? 1e9 : 1))}${Math.abs(Number(value)) >= 1e6 ? "B" : ""}`;
const price = (value) => value == null ? "-" : `$${number.format(value)}`;
const range = (values) => {
  if (!Array.isArray(values) || values.length < 2) return "-";
  const [low, high] = values;
  if (low == null && high != null) return `≤ ${price(high)}`;
  if (low != null && high == null) return `≥ ${price(low)}`;
  return low == null || high == null ? "-" : `${price(low)} - ${price(high)}`;
};
const list = (values) => `<ul>${(values || []).map(value => `<li>${escapeHtml(value)}</li>`).join("")}</ul>`;
const getJson = async (url, options) => { const res = await fetch(url, options); if (!res.ok) throw new Error(`${res.status}: ${url}`); return res.json(); };
const statusClass = (status) => String(status || "").includes("偏贵") || String(status || "").includes("overvalued") ? "is-expensive" : String(status || "").includes("买入") ? "is-buy" : "is-neutral";
const pill = (text) => `<span class="research-pill ${statusClass(text)}">${escapeHtml(text || "数据不足")}</span>`;
function authoritativeValuation(report = {}, fundamental = {}, research = {}) {
  return research.valuations?.["2a"]?.valuation
    || research.valuations?.["1a"]?.valuation
    || fundamental?.valuation
    || report?.valuation
    || {};
}
function eventStatePill(state, direction) {
  const value = String(direction || "").toLowerCase();
  const positive = (value.startsWith("positive") || value.includes("上行")) && !value.includes("offset") && !value.includes("抵消");
  const negative = (value.startsWith("negative") || value.includes("下行")) && !value.includes("offset") && !value.includes("抵消");
  const impact = positive ? ["is-positive", "利好路径：当前证据指向收入、利润率或长期价值的正向变化。"] : negative ? ["is-negative", "利空路径：当前证据指向现金流、利润率、风险或长期价值的负向变化。"] : ["is-mixed", "待验证或双向：存在抵消因素、影响尚未量化，不能简单归为利好或利空。"];
  return `<span class="research-pill evidence-state ${impact[0]}" data-tooltip="${escapeHtml(impact[1])}" title="${escapeHtml(impact[1])}">${escapeHtml(state || "数据不足")}</span>`;
}
function evidenceAccessPill(state) {
  return state === "full_text_verified"
    ? '<span class="evidence-access verified">正文已验证</span>'
    : '<span class="evidence-access synthesized">Codex 综合</span>';
}
function eventPublishedAt(event) {
  return Math.max(0, ...(event.sources || []).map(source => Date.parse(source.published_at || "") || 0));
}
function profileStatusText(item) {
  if (item.profile_supported === false || item.profile_status === "unsupported") return item.unsupported_reason || "暂不支持研究";
  return item.profile_status === "needs_review" ? "资料待复核" : "资料已确认";
}

function showHome() {
  activeTicker = "";
  $("homeView").classList.remove("hidden");
  $("companyView").classList.add("hidden");
  loadWatchlist();
}

function showCompany() {
  $("homeView").classList.add("hidden");
  $("companyView").classList.remove("hidden");
}

async function loadWatchlist() {
  const data = await getJson("/api/watchlist");
  const items = data.items || [];
  $("watchlist").innerHTML = items.map(item => `<div class="watch-row"><button class="watch-select ${item.ticker === activeTicker ? "active" : ""}" data-ticker="${escapeHtml(item.ticker)}"><b>${escapeHtml(item.ticker)}</b><span>${escapeHtml(item.company_name || item.ticker)}</span><small>${escapeHtml(profileStatusText(item))}</small></button><button class="watch-remove" title="移出观察清单" data-remove="${escapeHtml(item.ticker)}">×</button></div>`).join("") || `<p class="muted">观察清单为空。</p>`;
  document.querySelectorAll("[data-ticker]").forEach(button => button.addEventListener("click", () => loadCompany(button.dataset.ticker)));
  document.querySelectorAll("[data-remove]").forEach(button => button.addEventListener("click", () => removeTicker(button.dataset.remove)));
  const rows = await Promise.all(items.map(async item => {
    try {
      const [report, fundamental, research, quote] = await Promise.all([getJson(`/api/report/${item.ticker}`), getJson(`/api/fundamentals/${item.ticker}`).catch(() => null), getJson(`/api/research/${item.ticker}`).catch(() => null), getJson(`/api/quote/${item.ticker}`).catch(() => null)]);
      if (quote) report.quote = quote;
      const valuation = authoritativeValuation(report, fundamental, research);
      return `<tr data-ticker="${escapeHtml(item.ticker)}"><td><b>${escapeHtml(item.ticker)}</b><small>${escapeHtml(item.company_name || "")}</small></td><td>${price(report.quote?.price)}</td><td>${range(valuation.fair_value_range || valuation.normalized_fair_value_range)}</td><td>${pill(valuation.status_label || valuation.status || "未生成")}</td><td>${fundamental?.fiscal_period || "未生成"}</td></tr>`;
    } catch { return `<tr><td>${escapeHtml(item.ticker)}</td><td colspan="4">数据不可用</td></tr>`; }
  }));
  $("watchlistOverview").innerHTML = rows.join("");
  document.querySelectorAll("#watchlistOverview tr[data-ticker]").forEach(row => row.addEventListener("click", () => loadCompany(row.dataset.ticker)));
  const ready = rows.filter(row => !row.includes("未生成")).length;
  $("homeSummary").innerHTML = `<div><strong>${items.length}</strong><span>观察公司</span></div><div><strong>${ready}</strong><span>已有财报基线</span></div><div><strong>季度</strong><span>完整解读；日常仅刷新报价</span></div>`;
}

async function removeTicker(ticker) {
  if (!window.confirm(`移出 ${ticker}？历史财报解读会保留，但未来生成全部不会包含它。`)) return;
  await getJson(`/api/watchlist/${ticker}`, {method: "DELETE"});
  showHome();
}

async function loadCompany(ticker) {
  activeTicker = ticker;
  showCompany();
  $("companyTitle").textContent = ticker;
  $("companySubtitle").textContent = "正在读取已持久化的季度研究…";
  try {
    const [report, fundamental, research, runtime, quote] = await Promise.all([getJson(`/api/report/${ticker}`), getJson(`/api/fundamentals/${ticker}`), getJson(`/api/research/${ticker}`), getJson("/api/runtime").catch(() => ({})), getJson(`/api/quote/${ticker}`).catch(() => null)]);
    if (quote) report.quote = quote;
    activeReport = report;
    activeFundamental = fundamental;
    activeResearch = research;
    renderCompany(report, fundamental, research);
    renderRuntimeMetadata(runtime);
    switchView(new URLSearchParams(window.location.search).get("view") || "overview");
  } catch (error) {
    $("companySubtitle").textContent = `读取失败：${error.message}`;
  }
}

function renderCompany(report, fundamental, research = {valuations: {}, events: {}}) {
  const valuation = authoritativeValuation(report, fundamental, research);
  const conclusion = fundamental.fundamental_conclusion || {};
  $("companyTitle").textContent = `${report.company_name || "Alphabet"} · ${fundamental.ticker}`;
  $("companyMeta").textContent = `${fundamental.form || "Filing"} · ${fundamental.fiscal_period || "未生成"}`;
  $("companySubtitle").innerHTML = `${escapeHtml(fundamental.period_end || "")} 截止期 · 当前价 <span data-live-price>${price(report.quote?.price)}</span> · ${escapeHtml(valuation.status_label || valuation.status || "估值待生成")}`;
  $("overviewHero").innerHTML = `<div><p class="eyebrow">当前判断</p><h2>${escapeHtml(conclusion.conclusion || "尚未生成季度财报解读")}</h2></div><div class="hero-decision">${pill(valuation.status_label || valuation.status)}<strong>${range(valuation.fair_value_range)}</strong><small>当前价 <span data-live-price>${price(report.quote?.price)}</span></small></div>`;
  const eco = fundamental.economic_understanding || {};
  $("overviewCards").innerHTML = [
    ["商业模式变化", eco.business_model_transition?.what_is_changing || "-"],
    ["核心数据洞察", eco.data_insight?.insight || eco.data_insight?.content || "-"],
    ["资本回报问题", eco.capital_allocation?.roic_question || eco.capital_allocation?.assessment || "-"],
  ].map(([title, body]) => `<article class="research-card"><h3>${title}</h3><p>${escapeHtml(body)}</p></article>`).join("");
  $("overviewThesis").innerHTML = `<article class="research-card"><h3>可证伪投资命题</h3><p>${escapeHtml(eco.investment_thesis?.thesis || "-")}</p></article><article class="research-card"><h3>下一季必须回答</h3>${list(eco.next_filing_questions?.questions)}</article>`;
  renderResearch(research);
  renderFiling(fundamental);
  renderValuationWorkbench(research);
  renderEvidence(fundamental, research);
}

function renderResearch(research) {
  const labels = {"1a": "1a 财报基准", "1b": "1b 财报预测", "2a": "2a 当前研究", "2b": "2b 预测研究"};
  $("researchValues").innerHTML = Object.entries(labels).map(([kind, label]) => {
    const snapshot = research.valuations?.[kind];
    const valuation = snapshot?.valuation || {};
    const valueRange = valuation.fair_value_range || valuation.normalized_fair_value_range;
    return `<article class="research-card research-value ${snapshot ? "" : "is-empty"}"><p class="eyebrow">${label}</p><strong>${range(valueRange)}</strong><span>${valuation.forecast_weighted_value != null ? `概率加权 $${number.format(valuation.forecast_weighted_value)}` : snapshot ? (valuation.status_label || valuation.status || "已生成") : "尚未离线生成"}</span><small>${snapshot?.information_cutoff ? `信息截止 ${escapeHtml(snapshot.information_cutoff)}` : ""}</small></article>`;
  }).join("");
  const fresh = research.freshness || {};
  $("researchFreshness").textContent = fresh["2a"] || fresh["2b"] ? "新闻研究已经离线固化；页面读取不会调用 Codex CLI。" : "当前仅有财报解读；生成季度研究后将显示 1a/1b，再运行周度研究生成 2a/2b。";
}

function renderValuationWorkbench(research) {
  const labels = {"1a": "1a 财报基准", "1b": "1b 财报预测", "2a": "2a 当前研究", "2b": "2b 预测研究"};
  $("valuationWorkbench").innerHTML = Object.entries(labels).map(([kind, label]) => `<button class="workbench-choice ${kind === "1a" ? "active" : ""}" data-snapshot-kind="${kind}" type="button">${label}</button>`).join("");
  document.querySelectorAll("[data-snapshot-kind]").forEach(button => button.addEventListener("click", () => { document.querySelectorAll("[data-snapshot-kind]").forEach(item => item.classList.toggle("active", item === button)); renderSnapshotDetail(research.valuations?.[button.dataset.snapshotKind], button.dataset.snapshotKind); }));
  renderSnapshotDetail(research.valuations?.["1a"], "1a");
}

function renderSnapshotDetail(snapshot, kind) {
  if (!snapshot) { $("valuationDetail").innerHTML = `<p class="muted">${kind} 尚未离线生成。</p>`; return; }
  const value = snapshot.valuation || {};
  const overlays = value.overlays || {};
  const models = value.valuation_models || [];
  const forecast = snapshot.forecast || value;
  const scenarios = forecast.forecast_scenarios || {};
  const mixture = value.mixture || forecast.mixture || {};
  const modelHtml = models.map(model => `<article class="model-card"><h3>${escapeHtml(model.name)}</h3><strong>${range(model.result_range)}</strong><p>${escapeHtml(model.summary || "")}</p><small>${escapeHtml(model.calculation?.formula || "")}</small></article>`).join("") || `<p class="muted">此层采用前瞻情景汇总，模型明细在各情景中保存。</p>`;
  const scenarioHtml = Object.entries(scenarios).map(([name, scenario]) => `<article class="research-card"><h3>${escapeHtml(name)}</h3><strong>${scenario.probability != null ? `${number.format(scenario.probability * 100)}%` : "-"}</strong><p>${escapeHtml(scenario.probability_derivation || "")}</p><small>FCF ${money(scenario.financial_input_overrides?.free_cash_flow)}</small></article>`).join("");
  const overlayHtml = (overlays.applied || []).map(item => `<li>${evidenceAccessPill(item.evidence_access_state)} ${escapeHtml(item.assumption_path)}: ${number.format(item.before)} ${item.delta >= 0 ? "+" : ""}${number.format(item.delta)} → ${number.format(item.after)}；${escapeHtml(item.rationale || item.event_key || "")}</li>`).join("") || `<li>没有可信新闻覆盖改变此层输入。</li>`;
  const mixtureHtml = mixture.p10 != null ? `<section><h3>情景混合估值</h3><div class="research-grid three"><article class="research-card"><h3>P10-P90</h3><strong>${range([mixture.p10, mixture.p90])}</strong><p>每个情景区间内部按均匀分布，再按情景概率混合。</p></article><article class="research-card"><h3>P50</h3><strong>${price(mixture.p50)}</strong><p>混合分布中位数。</p></article><article class="research-card"><h3>期望值</h3><strong>${price(mixture.mean)}</strong><p>情景中点按概率加权。</p></article></div></section>` : "";
  $("valuationDetail").innerHTML = `<div class="snapshot-head"><div><p class="eyebrow">${kind}</p><h3>${range(value.fair_value_range || value.normalized_fair_value_range)}</h3><p>${escapeHtml(value.headline || value.status_label || "预测价值")}</p></div><div><small>信息截止 ${escapeHtml(snapshot.information_cutoff || "-")}</small><small>父快照 ${escapeHtml((snapshot.parent_snapshot_ids || []).join(", ") || "无")}</small><small>模型 ${escapeHtml(snapshot.model_version || "-")}</small></div></div>${mixtureHtml}<section><h3>估值模型</h3><div class="model-grid">${modelHtml}</div></section>${scenarioHtml ? `<section><h3>前瞻情景与概率</h3><div class="research-grid three">${scenarioHtml}</div></section>` : ""}<section><h3>新闻覆盖与输入变化</h3><ul class="overlay-list">${overlayHtml}</ul></section>`;
}

function renderFiling(fundamental) {
  const report = fundamental.business_model_report || {};
  const conclusion = fundamental.fundamental_conclusion || {};
  $("filingPeriod").innerHTML = `<span>${escapeHtml(fundamental.form || "")}</span><strong>${escapeHtml(fundamental.fiscal_period || "")}</strong><span>截至 ${escapeHtml(fundamental.period_end || "")}</span>`;
  const warning = $("largeFilingWarning");
  const isLarge = fundamental.status === "content_too_large";
  warning.classList.toggle("hidden", !isLarge);
  if (isLarge) {
    const actual = Number(fundamental.filing_text_chars);
    const limit = Number(fundamental.max_filing_text_chars);
    const actualText = Number.isFinite(actual) ? number.format(actual) : "未知";
    const limitText = Number.isFinite(limit) ? number.format(limit) : "未知";
    $("largeFilingDetails").textContent = `规范化原文 ${actualText} 字符，默认上限 ${limitText} 字符。不会截断或选取部分章节。`;
    const source = $("largeFilingSource");
    source.classList.toggle("hidden", !fundamental.source_url);
    if (fundamental.source_url) source.href = fundamental.source_url;
    const forceButton = $("generateLargeFiling");
    forceButton.disabled = fundamental.force_allowed !== true;
    forceButton.textContent = fundamental.force_allowed === true ? "强制以完整原文生成" : "原文超过强制生成上限";
  }
  $("filingConclusion").textContent = conclusion.conclusion || "尚未生成。";
  const compiled = fundamental.schema_version === "fundamental-ui-v2";
  const revenue = report.revenue_segments;
  const gross = report.gross_margin_and_moat;
  const opex = report.operating_expenses;
  const cash = report.cash_flow_and_balance_sheet;
  const flowData = fundamental.revenue_flow?.data || {};
  const metricData = fundamental.financial_metrics?.data || {};
  const cashData = fundamental.cash_conversion?.data || {};
  const modules = [
    ["钱从哪里来", compiled ? (flowData.sources || []).map(item => `${item.name} ${money(item.value)} (${number.format(item.percentage)}%)`).join(" · ") || "数据不足" : revenue?.streams?.map(item => `${item.name} ${money(item.value)} (${item.percentage_of_total_revenue}%)`).join(" · ") || "-"],
    ["毛利率与护城河", compiled ? (metricData.gross_margin_percent == null ? "数据不足" : `毛利率 ${number.format(metricData.gross_margin_percent)}% · ${gross?.explanation || "由已验证财务事实计算"}`) : gross ? `毛利率 ${gross.gross_margin_percent}% · ${gross.explanation}` : "-"],
    ["运营费用与增长驱动", compiled ? [["研发", metricData.research_and_development_percent], ["销售与营销", metricData.sales_and_marketing_percent], ["管理费用", metricData.general_and_administrative_percent]].filter(([, value]) => value != null).map(([name, value]) => `${name} / 收入 ${number.format(value)}%`).join(" · ") || "数据不足" : opex?.items?.map(item => `${item.name} ${money(item.value)} / ${item.percentage_of_revenue}%`).join(" · ") || "-"],
    ["现金流与资本开支", compiled ? `OCF ${money(cashData.operating_cash_flow)} · CapEx ${money(cashData.capex)} · FCF ${money(cashData.free_cash_flow)} · CapEx/OCF ${cashData.capex_to_ocf_percent == null ? "-" : `${number.format(cashData.capex_to_ocf_percent)}%`}` : cash ? `OCF ${money(cash.operating_cash_flow)} · CapEx ${money(cash.capex)} · FCF proxy ${money(cash.free_cash_flow_proxy)} · CapEx/OCF ${cash.capex_to_ocf_percent}%` : "-"],
  ];
  $("filingModules").innerHTML = modules.map(([title, body]) => `<article class="research-card"><h3>${title}</h3><p>${escapeHtml(body)}</p></article>`).join("");
  const compiler = fundamental.compiler || {};
  $("financialArtifactMeta").innerHTML = compiled ? `<span>${escapeHtml(compiler.template_id || "unknown template")}</span><span>${escapeHtml(compiler.compiler_version || "unknown compiler")}</span><span>${compiler.repair_attempted ? "已尝试一次修复" : "未触发修复"}</span>` : `<span>历史报告格式</span>`;
  const revenueIssues = (fundamental.revenue_flow && fundamental.revenue_flow.issues) || [];
  renderSankey(compiled ? fundamental.revenue_flow : fundamental.sankey);
  const cashArtifact = compiled ? fundamental.cash_conversion : null;
  const c = compiled ? cashData : fundamental.cash_conversion || {};
  const cashItems = compiled
    ? [["经营现金流", c.operating_cash_flow], ["资本开支", c.capex], ["自由现金流", c.free_cash_flow]]
    : [c.operating_cash_flow, c.capex, c.free_cash_flow_proxy].filter(Boolean).map(item => [item.name, item.value]);
  $("cashConversion").innerHTML = `${cashArtifact ? renderArtifactStatus(cashArtifact, "现金转换") : ""}${cashItems.filter(([, value]) => value != null).map(([name, value], index) => `<div>${escapeHtml(name)} <strong>${money(value)}</strong></div>${index < cashItems.length - 1 ? "<span>→</span>" : ""}`).join("")}${revenueIssues.length && !flowData.sources?.length ? `<small>${escapeHtml(revenueIssues.map(issue => issue.field || issue.code).join("、"))}</small>` : ""}`;
  const eco = fundamental.economic_understanding || {};
  const sections = [["利润与资本引擎", eco.profit_and_capital_engines], ["增量经济性", eco.incremental_economics], ["资本配置", eco.capital_allocation], ["投资命题", eco.investment_thesis]];
  $("economicUnderstanding").innerHTML = sections.map(([title, data]) => `<article class="understanding-card"><h3>${title}</h3><p>${escapeHtml(data?.thesis || data?.funding_segment || data?.rd_requirement || data?.assessment || "-")}</p>${data?.thesis_break_conditions ? list(data.thesis_break_conditions) : ""}</article>`).join("");
}

function renderRuntimeMetadata(runtime = {}) {
  $("runtimeMetadata").textContent = `生成模型：${runtime.model || "未提供"} · 推理强度：${runtime.model_reasoning_effort || runtime.reasoning_effort || "未提供"}`;
}

function renderArtifactStatus(artifact, label) {
  const status = artifact?.status || "missing";
  const labels = {ready: "完整", partial: "部分可用", missing: "缺失", invalid: "校验失败", conflicted: "来源冲突", not_applicable: "不适用", unsupported_financial_template: "模板待分类"};
  const issues = (artifact?.issues || []).map(issue => issue.field || issue.code).filter(Boolean);
  return `<div class="artifact-status ${escapeHtml(status)}"><strong>${escapeHtml(label)} · ${escapeHtml(labels[status] || status)}</strong>${issues.length ? `<small>缺口：${escapeHtml(issues.join("、"))}</small>` : ""}</div>`;
}

function artifactSourceLink(row) {
  const url = row?.provenance?.source_url;
  return url ? `<a class="artifact-source" href="${escapeHtml(url)}" target="_blank" rel="noreferrer">原始来源</a>` : "";
}

function renderSankey(sankey) {
  if (!sankey) { $("sankey").innerHTML = renderArtifactStatus(null, "收入流"); return; }
  if (sankey.data) {
    const data = sankey.data || {};
    const sources = data.sources || [];
    const uses = data.uses || [];
    const node = (row, kind) => `<div class="sankey-node ${kind}" title="${escapeHtml(row.name)} ${money(row.value)}"><span>${escapeHtml(row.name)}${artifactSourceLink(row)}</span><b>${money(row.value)}</b></div>`;
    const usable = sources.length || uses.length || data.total_revenue != null;
    $("sankey").innerHTML = `${renderArtifactStatus(sankey, "收入流")}${usable ? `<div class="sankey-column">${sources.map(row => node(row, row.value < 0 ? "adjustment" : "income")).join("") || '<p class="muted">收入拆分缺失</p>'}</div><div class="sankey-total"><span>总收入</span><b>${money(data.total_revenue)}</b>${data.total_provenance?.source_url ? `<a class="artifact-source" href="${escapeHtml(data.total_provenance.source_url)}" target="_blank" rel="noreferrer">SEC 原文</a>` : ""}</div><div class="sankey-column">${uses.map(row => node(row, row.concept === "operating_income" ? "profit" : "cost")).join("") || '<p class="muted">成本与利润拆分缺失</p>'}</div>` : '<p class="artifact-explanation">当前模板没有足够的已验证财务事实来绘制资金流。请查看缺口与来源，而不是用推测值补图。</p>'}`;
    return;
  }
  if (sankey.status !== "ready") { $("sankey").textContent = sankey?.limitations?.join(" ") || "资金流数据不足。"; return; }
  const flows = sankey.flows || [];
  const inbound = flows.filter(flow => flow.target === "Total revenue");
  const outbound = flows.filter(flow => flow.source === "Total revenue");
  const node = (name, value, kind) => `<div class="sankey-node ${kind}" title="${escapeHtml(name)} ${money(value)}"><span>${escapeHtml(name)}</span><b>${money(value)}</b></div>`;
  $("sankey").innerHTML = `<div class="sankey-column">${inbound.map(flow => node(flow.source, flow.value, flow.value < 0 ? "adjustment" : "income")).join("")}</div><div class="sankey-total"><span>总收入</span><b>${money(inbound.reduce((sum, item) => sum + item.value, 0))}</b></div><div class="sankey-column">${outbound.map(flow => node(flow.target, flow.value, flow.target.includes("利润") ? "profit" : "cost")).join("")}</div>`;
}

async function refreshActiveQuote() {
  if (!activeTicker || !activeReport) return;
  try {
    const quote = await getJson(`/api/quote/${activeTicker}`);
    activeReport.quote = quote;
    document.querySelectorAll("[data-live-price]").forEach(node => { node.textContent = price(quote.price); });
  } catch {}
}

function renderEvidence(fundamental, research = {events: {}}) {
  $("evidenceList").innerHTML = (fundamental.source_claims || []).map(claim => `<article class="evidence-item"><a href="${escapeHtml(claim.source_url)}" target="_blank" rel="noreferrer">${escapeHtml(claim.id)}</a><p>${escapeHtml(claim.claim)}</p><small>${escapeHtml(claim.fact_type || "")}</small></article>`).join("") || `<p class="muted">尚无来源。</p>`;
  $("filingHistory").innerHTML = (fundamental.history || []).map(item => `<button class="history-item" data-accession="${escapeHtml(item.accession_number)}">${escapeHtml(item.form)} · ${escapeHtml(item.fiscal_period)} · ${escapeHtml(item.filed_at)}</button>`).join("") || `<p class="muted">首份 baseline。</p>`;
  document.querySelectorAll("[data-accession]").forEach(button => button.addEventListener("click", async () => {
    const version = await getJson(`/api/fundamentals/${activeTicker}/${button.dataset.accession}`); activeFundamental = version; renderCompany(activeReport || {ticker: activeTicker, company_name: activeTicker, quote: {}}, version, activeResearch || {valuations: {}, events: {}}); switchView("filing");
  }));
  const events = [...(research.events?.credible || []), ...(research.events?.observations || [])].sort((a, b) => eventPublishedAt(b) - eventPublishedAt(a));
  const news = research.news_intelligence || {};
  const emptyNewsMessage = research.news_intelligence?.status === "ready"
    ? `新闻研究已完成：发现 ${news.source_count || 0} 个候选来源，但没有可验证的完整正文，因此没有新闻被纳入估值。`
    : "尚未离线生成 News Intelligence。";
  $("researchEvents").innerHTML = events.map(event => {
    const sources = (event.sources || []).map(source => `<li><time>${escapeHtml(source.published_at || "发布时间未知")}</time> · <a href="${escapeHtml(source.url)}" target="_blank" rel="noreferrer">${escapeHtml(source.publisher || source.url)}</a></li>`).join("");
    return `<article class="research-card"><div>${eventStatePill(event.state, event.impact_path?.direction)}${evidenceAccessPill(event.evidence_access_state)}<h3>${escapeHtml(event.title || event.event_key)}</h3></div><p>${escapeHtml(event.chinese_summary || event.relevance || "")}</p><small>${escapeHtml(event.impact_path?.mechanism || "")}</small><ul class="event-sources">${sources || "<li>没有持久化来源链接。</li>"}</ul></article>`;
  }).join("") || `<p class="muted">${escapeHtml(emptyNewsMessage)}</p>`;
}

function switchView(view) {
  activeView = view;
  document.querySelectorAll(".company-view").forEach(section => section.classList.toggle("hidden", section.id !== `${view}View`));
  document.querySelectorAll(".company-tabs button").forEach(button => button.classList.toggle("active", button.dataset.view === view));
}

async function startGeneration(tickers) {
  const target = tickers?.length === 1 ? `/api/jobs/generate/${tickers[0]}` : "/api/jobs/generate-all";
  const job = await getJson(target, {method: "POST"});
  $("jobStatus").textContent = `正在后台更新 ${job.tickers.join(", ")} 的财报与本周研究…`;
  const poll = async () => { const current = await getJson(`/api/jobs/${job.id}`); if (["queued", "running"].includes(current.status)) { setTimeout(poll, 1500); return; } $("jobStatus").textContent = current.status === "complete" ? "财报与本周研究已更新。" : `生成失败：${current.results?.map(item => item.error).filter(Boolean).join("；") || "未知错误"}`; await loadWatchlist(); if (activeTicker) await loadCompany(activeTicker); };
  poll();
}

async function startLargeFilingGeneration() {
  if (!activeTicker) return;
  const job = await getJson(`/api/jobs/generate-large-filing/${encodeURIComponent(activeTicker)}`, {method: "POST"});
  $("jobStatus").textContent = `正在后台以完整财报原文更新 ${activeTicker}…`;
  const poll = async () => { const current = await getJson(`/api/jobs/${job.id}`); if (["queued", "running"].includes(current.status)) { setTimeout(poll, 1500); return; } $("jobStatus").textContent = current.status === "complete" ? "完整财报解读已更新。" : `生成失败：${current.results?.map(item => item.error).filter(Boolean).join("；") || "未知错误"}`; if (activeTicker) await loadCompany(activeTicker); };
  poll();
}

$("brandHome").addEventListener("click", showHome);
$("backHome").addEventListener("click", showHome);
$("generateAll").addEventListener("click", () => startGeneration());
$("generateCurrent").addEventListener("click", () => activeTicker && startGeneration([activeTicker]));
$("generateLargeFiling").addEventListener("click", startLargeFilingGeneration);
$("search").addEventListener("keydown", async event => { if (event.key !== "Enter") return; const ticker = event.target.value.trim().toUpperCase(); if (!ticker) return; await getJson(`/api/watchlist/${ticker}`, {method: "POST"}); event.target.value = ""; await loadWatchlist(); await loadCompany(ticker); });
document.querySelectorAll(".company-tabs button").forEach(button => button.addEventListener("click", () => switchView(button.dataset.view)));
const initialTicker = new URLSearchParams(window.location.search).get("ticker");
if (initialTicker) { loadWatchlist(); loadCompany(initialTicker.toUpperCase()); } else showHome();
setInterval(refreshActiveQuote, 60_000);
