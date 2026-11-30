"use strict";

window.PixelStudy = (() => {
  const copy = {
    en: {
      title: "Sprite study", lead: "Paired reviews of sprites drawn from the same brief, with the model and drawing route hidden during review.",
      loading: "Loading study results…", error: "Study results are unavailable.", empty: "No reviewed runs have been published yet.",
      noMatches: "No pairs match these filters.", all: "All", size: "Canvas", kind: "Subject", model: "Model", route: "Route",
      run: "Run", zoom: "Scale", background: "Background", light: "Light", dark: "Dark", reviews: "Blind reviews",
      outcomes: "A wins / ties / B wins", pair: "Pairs", brief: "Briefs", pending: "Pending", failed: "Failed",
      cost: "Cost", time: "Time", failures: "Failures / attempts", median: "Medians for the selected pairs",
      interval: "A win share, 90% interval", unjudged: "Awaiting review", tie: "Tie", object: "Object", character: "Character",
      code: "Code", grid: "Grid", construct: "Construct", screening: "Screening", holdout: "Holdout",
    },
    zh: {
      title: "精灵图对比", lead: "同一描述下绘制的精灵图进行配对盲评，评审时隐藏模型及绘制路线。",
      loading: "正在加载对比结果…", error: "无法加载对比结果。", empty: "尚未发布已评审的结果。",
      noMatches: "没有符合筛选条件的对比。", all: "全部", size: "画布", kind: "主题", model: "模型", route: "路线",
      run: "评测批次", zoom: "倍率", background: "背景", light: "浅色", dark: "深色", reviews: "盲评",
      outcomes: "A 胜 / 平 / B 胜", pair: "对比组", brief: "描述", pending: "待完成", failed: "失败",
      cost: "成本", time: "耗时", failures: "失败数 / 尝试数", median: "当前对比的中位数",
      interval: "A 胜率的 90% 区间", unjudged: "待评审", tie: "平", object: "物件", character: "角色",
      code: "代码", grid: "字符矩阵", construct: "构建", screening: "筛选", holdout: "保留",
    },
  };
  const esc = (value) => String(value).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[c]);
  const slug = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
  const imageName = /^images\/[a-z0-9-]+\.png$/;
  let dataRequest;
  const filters = { run: "", size: "", kind: "", model: "", route: "", zoom: "1", background: "dark" };

  async function json(url) {
    const response = await fetch(url);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
  }

  async function load() {
    const index = await json("study/index.json");
    if (index.schema !== 1 || !Array.isArray(index.runs) || !index.runs.every((id) => typeof id === "string" && slug.test(id))) {
      throw new Error("Invalid study index");
    }
    return Promise.all(index.runs.map(async (id) => {
      const run = await json(`study/${id}/results.json`);
      if (run.schema !== 1 || run.run !== id || !Array.isArray(run.pairs)) throw new Error("Invalid study export");
      return run;
    }));
  }

  const size = (row) => row.brief.size.join("×");
  const unique = (values) => [...new Set(values)].sort();
  const median = (values) => {
    const ordered = values.filter(Number.isFinite).sort((a, b) => a - b);
    const i = Math.floor(ordered.length / 2);
    return !ordered.length ? null : ordered.length % 2 ? ordered[i] : (ordered[i - 1] + ordered[i]) / 2;
  };
  const money = (v) => v == null ? "—" : `$${v.toFixed(3)}`;
  const seconds = (v) => v == null ? "—" : `${v.toFixed(1)} s`;

  function select(key, values, label, names) {
    return `<label>${esc(label)} <select data-study-filter="${key}">${values.map((value) =>
      `<option value="${esc(value)}"${filters[key] === value ? " selected" : ""}>${esc(names[value] ?? value)}</option>`).join("")}</select></label>`;
  }

  function show(root, runs, text, lang) {
    const list = root.querySelector("[data-study-list]");
    if (!runs.length) {
      list.textContent = text.empty;
      return;
    }
    const rows = runs.flatMap((run) => run.pairs.map((row) => ({ ...row, run: run.run, split: run.split })));
    const controls = {
      run: unique(rows.map((row) => row.run)),
      size: unique(rows.map(size)),
      kind: unique(rows.map((row) => row.brief.kind)),
      model: unique(rows.flatMap(({ a, b }) => [a.model, b.model])),
      route: unique(rows.flatMap(({ a, b }) => [a.route, b.route])),
    };
    root.querySelector("[data-study-controls]").innerHTML = [
      ...Object.entries(controls).map(([key, values]) => select(key, ["", ...values], text[key], { ...text, "": text.all })),
      select("zoom", ["1", "2", "4"], text.zoom, { 1: "1×", 2: "2×", 4: "4×" }),
      select("background", ["dark", "light"], text.background, text),
    ].join("");

    function refresh() {
      const selected = rows.filter((row) =>
        (!filters.run || row.run === filters.run) &&
        (!filters.size || size(row) === filters.size) &&
        (!filters.kind || row.brief.kind === filters.kind) &&
        (!filters.model || [row.a.model, row.b.model].includes(filters.model)) &&
        (!filters.route || [row.a.route, row.b.route].includes(filters.route)));
      const comparable = new Set(selected.map((row) => row.run)).size === 1;
      const votes = selected.flatMap((row) => row.reviews.map((review) => review.winner));
      const counts = ["a", "tie", "b"].map((winner) => votes.filter((vote) => vote === winner).length).join(" / ");
      if (!selected.length) {
        list.textContent = text.noMatches;
        return;
      }
      const metrics = ["a", "b"].map((side) => {
        const attempts = selected.map((row) => row[side]).filter((trial) => trial.status !== "pending");
        const failures = attempts.filter((trial) => trial.status === "failed").length;
        return `<li><b>${side.toUpperCase()}</b> · ${esc(text.cost)} ${money(median(attempts.map((trial) => trial.costUsd)))} ·
          ${esc(text.time)} ${seconds(median(attempts.map((trial) => trial.seconds)))} · ${esc(text.failures)} ${failures}/${attempts.length}</li>`;
      }).join("");
      const interval = !(filters.size || filters.kind || filters.model || filters.route) &&
        (filters.run ? runs.find((run) => run.run === filters.run) : runs.length === 1 ? runs[0] : null)?.summary?.aWinShare90;
      const percent = new Intl.NumberFormat(lang, { style: "percent", maximumFractionDigits: 1 });
      list.innerHTML = `<div class="frame study-summary"><p>${selected.length} ${esc(text.pair)} ·
        ${new Set(selected.map((row) => `${row.run}/${row.brief.id}`)).size} ${esc(text.brief)} ·
        ${comparable ? `${esc(text.outcomes)} ${counts}` : `${votes.length} ${esc(text.reviews)}`}${interval ? ` · ${esc(text.interval)} ${interval.map((v) => percent.format(v)).join("–")}` : ""}</p>
        ${comparable ? `<p class="muted">${esc(text.median)}</p><ul>${metrics}</ul>` : ""}</div>
        ${selected.map((row) => card(row, text)).join("")}`;
    }

    root.querySelector("[data-study-controls]").addEventListener("change", (event) => {
      const key = event.target.dataset.studyFilter;
      if (!(key in filters)) return;
      filters[key] = event.target.value;
      refresh();
    });
    refresh();
  }

  function card(row, text) {
    const contestants = ["a", "b"].map((side) => {
      const trial = row[side];
      const zoom = Number(filters.zoom);
      const [width, height] = row.brief.size.map((n) => n * zoom);
      const image = trial.image && imageName.test(trial.image)
        ? `<img src="study/${row.run}/${trial.image}" alt="${esc(row.brief.title)} (${side.toUpperCase()})"
            width="${width}" height="${height}" loading="lazy">`
        : `<p>${esc(text[trial.status] ?? trial.status)}${trial.reason ? ` · ${esc(trial.reason)}` : ""}</p>`;
      return `<figure><div class="study-image ${filters.background === "light" ? "light" : "dark"}">${image}</div>
        <figcaption><b>${side.toUpperCase()}</b> · ${esc(text[trial.route] ?? trial.route)} · ${esc(trial.model)}
        · ${esc(trial.revision)} · ${money(trial.costUsd)} · ${seconds(trial.seconds)}</figcaption></figure>`;
    }).join("");
    const review = row.reviews.length
      ? `<details><summary>${esc(text.reviews)} (${row.reviews.length})</summary><ul>${row.reviews.map((vote) =>
          `<li><b>${vote.winner === "tie" ? esc(text.tie) : esc(vote.winner.toUpperCase())}</b> · ${esc(vote.reason)}</li>`).join("")}</ul></details>`
      : `<p class="muted">${esc(text.unjudged)}</p>`;
    return `<article class="frame study-card"><h2>${esc(row.brief.title)}</h2>
      <p class="muted">${esc(size(row))} · ${esc(text[row.brief.kind])} · ${esc(text[row.split])} · ${esc(row.run)}</p>
      <p>${esc(row.brief.prompt)}</p><div class="study-pair">${contestants}</div>${review}</article>`;
  }

  function mount(root, lang) {
    const text = copy[lang] ?? copy.en;
    root.innerHTML = `<h1>${esc(text.title)}</h1><p class="lead">${esc(text.lead)}</p>
      <div class="study-filters" data-study-controls></div><div data-study-list>${esc(text.loading)}</div>`;
    dataRequest ??= load().catch((error) => { dataRequest = null; throw error; });
    dataRequest.then((runs) => {
      if (root.isConnected) show(root, runs, text, lang);
    }).catch(() => {
      if (root.isConnected) root.querySelector("[data-study-list]").textContent = text.error;
    });
  }

  return { mount };
})();
