/* 模型线路切换 - 页面脚本 */
(function () {
  "use strict";

  // 通过 AstrBot 页面桥接 SDK 调用后端（它会自动带上鉴权与插件名前缀）。
  const bridge = window.AstrBotPluginPage;

  const $ = (id) => document.getElementById(id);

  let state = { current: null, profiles: [] };
  let busy = false;

  function toast(msg, kind) {
    const el = $("toast");
    el.textContent = msg;
    el.className = "toast show" + (kind ? " " + kind : "");
    clearTimeout(toast._t);
    toast._t = setTimeout(() => {
      el.className = "toast";
    }, 2600);
  }

  async function apiGet(endpoint, params) {
    if (!bridge) throw new Error("页面桥接未加载，请刷新重试");
    return await bridge.apiGet(endpoint, params || {});
  }

  async function apiPost(endpoint, body) {
    if (!bridge) throw new Error("页面桥接未加载，请刷新重试");
    return await bridge.apiPost(endpoint, body || {});
  }

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[c]));
  }

  function renderCurrent() {
    const c = state.current;
    const grid = $("currentGrid");
    if (!c) {
      grid.innerHTML = '<div class="empty">暂无数据</div>';
      return;
    }
    const alias = c.alias
      ? `<span class="badge ok">${esc(c.alias)}</span>`
      : '<span class="badge warn">自定义</span>';

    const rows = [
      ["聊天主模型", c.chat || "（未设置）"],
      ["匹配线路", alias],
      ["备用模型", (c.fallback || []).join(", ") || "（无）"],
    ];
    if (c.meme && (c.meme.emotion || c.meme.vision)) {
      rows.push(["表情包·情绪", c.meme.emotion || "—"]);
      rows.push(["表情包·视觉", c.meme.vision || "—"]);
    }

    grid.innerHTML = rows
      .map(
        ([k, v]) =>
          `<div class="row"><span class="k">${esc(k)}</span><span class="v">${
            k === "匹配线路" ? v : esc(v)
          }</span></div>`
      )
      .join("");
  }

  function renderProfiles() {
    const box = $("profiles");
    const list = state.profiles || [];
    if (!list.length) {
      box.innerHTML = '<div class="empty">没有可用线路</div>';
      return;
    }
    box.innerHTML = list
      .map((p) => {
        const isActive = state.current && state.current.alias === p.alias;
        const models = [
          p.chat,
          p.fallback && p.fallback.length ? "备用 " + p.fallback.join(", ") : "",
        ]
          .filter(Boolean)
          .join("  ·  ");
        return `
          <div class="profile${isActive ? " active" : ""}">
            <div class="profile-main">
              <div class="profile-name">
                ${esc(p.name || p.alias)}
                <span class="profile-alias">${esc(p.alias)}</span>
                ${isActive ? '<span class="badge ok">当前</span>' : ""}
              </div>
              <div class="profile-models" title="${esc(models)}">${esc(models)}</div>
            </div>
            <button class="btn${isActive ? "" : " primary"}" data-alias="${esc(p.alias)}"
              ${isActive || busy ? "disabled" : ""}>
              ${isActive ? "使用中" : "切换"}
            </button>
          </div>`;
      })
      .join("");

    box.querySelectorAll("button[data-alias]").forEach((btn) => {
      btn.addEventListener("click", () => doSwitch(btn.dataset.alias));
    });
  }

  async function load() {
    try {
      const data = await apiGet("status");
      state.current = data.current;
      state.profiles = data.profiles || [];
      const name =
        (state.current && state.current.alias) || "自定义线路";
      $("subtitle").textContent = "当前：" + name;
      renderCurrent();
      renderProfiles();
    } catch (e) {
      $("subtitle").textContent = "加载失败";
      $("currentGrid").innerHTML =
        '<div class="empty">' + esc(e.message) + "</div>";
      $("profiles").innerHTML = "";
      toast(e.message, "err");
    }
  }

  async function doSwitch(alias) {
    if (busy) return;
    busy = true;
    renderProfiles();
    try {
      const data = await apiPost("switch", { alias });
      toast("已切换到 " + alias, "ok");
      state.current = (data && data.current) || state.current;
      await load();
    } catch (e) {
      toast(e.message, "err");
    } finally {
      busy = false;
      renderProfiles();
    }
  }

  $("refresh").addEventListener("click", () => {
    $("subtitle").textContent = "刷新中…";
    load();
  });

  // 等桥接就绪再拉数据
  if (bridge && typeof bridge.ready === "function") {
    bridge.ready().then(load, (e) => {
      $("subtitle").textContent = "桥接初始化失败";
      toast(String(e && e.message ? e.message : e), "err");
    });
  } else {
    load();
  }
})();
