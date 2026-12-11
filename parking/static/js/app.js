/* 智慧停车管理系统 公共前端工具 */
(function (window) {
  "use strict";

  const CSRF_COOKIE = "csrftoken";

  function getCookie(name) {
    const match = document.cookie.match(new RegExp("(^|;\\s*)" + name + "=([^;]*)"));
    return match ? decodeURIComponent(match[2]) : "";
  }

  function csrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return (meta && meta.content) || getCookie(CSRF_COOKIE);
  }

  function toast(message, type) {
    let wrap = document.querySelector(".sp-toast-wrap");
    if (!wrap) {
      wrap = document.createElement("div");
      wrap.className = "sp-toast-wrap";
      document.body.appendChild(wrap);
    }
    const el = document.createElement("div");
    el.className = "sp-toast" + (type ? " " + type : "");
    el.textContent = message;
    wrap.appendChild(el);
    setTimeout(function () {
      el.style.transition = "opacity .3s";
      el.style.opacity = "0";
      setTimeout(function () { el.remove(); }, 320);
    }, 3200);
  }

  /**
   * 统一的 Ajax 提交：始终携带 CSRF，返回 {status,data,error}。
   */
  async function post(url, payload, options) {
    options = options || {};
    const isForm = payload instanceof FormData;
    const headers = {
      "X-Requested-With": "XMLHttpRequest",
      "X-CSRFToken": csrfToken()
    };
    let body = payload;
    if (!isForm && payload && !(payload instanceof Blob)) {
      body = new FormData();
      Object.keys(payload).forEach(function (key) {
        const value = payload[key];
        if (value === null || value === undefined) return;
        if (Array.isArray(value)) {
          value.forEach(function (v) { body.append(key, v); });
        } else {
          body.append(key, value);
        }
      });
    }
    let response;
    try {
      response = await fetch(url, {
        method: "POST",
        headers: headers,
        body: body,
        credentials: "same-origin"
      });
    } catch (err) {
      return { status: false, error: "网络异常，请检查服务是否正常", networkError: true };
    }
    if (!response.ok) {
      return { status: false, error: "请求失败（HTTP " + response.status + "）" };
    }
    try {
      return await response.json();
    } catch (err) {
      return { status: false, error: "返回数据解析失败" };
    }
  }

  async function get(url) {
    try {
      const response = await fetch(url, {
        headers: { "X-Requested-With": "XMLHttpRequest", "Accept": "application/json" },
        credentials: "same-origin"
      });
      if (!response.ok) return { status: false, error: "请求失败（HTTP " + response.status + "）" };
      return await response.json();
    } catch (err) {
      return { status: false, error: "网络异常" };
    }
  }

  function showErrors(form, errors) {
    form.querySelectorAll(".error-text").forEach(function (node) { node.textContent = ""; });
    form.querySelectorAll(".is-invalid").forEach(function (node) { node.classList.remove("is-invalid"); });
    if (!errors) return;
    Object.keys(errors).forEach(function (field) {
      const holder = form.querySelector('[data-error-for="' + field + '"]');
      const input = form.querySelector('[name="' + field + '"]');
      if (holder) holder.textContent = errors[field].join("；");
      if (input) input.classList.add("is-invalid");
    });
    const first = form.querySelector(".is-invalid");
    if (first) first.focus();
  }

  function clearErrors(form) {
    showErrors(form, null);
  }

  function escapeHtml(text) {
    return String(text === null || text === undefined ? "" : text)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function money(value) {
    const num = Number(value || 0);
    return num.toFixed(2);
  }

  function statusTag(status) {
    const map = {
      "在场": "tag-in", "已收费": "tag-paid", "免费": "tag-free",
      "月卡": "tag-monthly", "异常": "tag-anomaly", "已作废": "tag-void"
    };
    return '<span class="sp-tag ' + (map[status] || "tag-free") + '">' + escapeHtml(status) + "</span>";
  }

  /**
   * 二次确认弹窗，返回 Promise<boolean>。
   */
  function confirmDialog(message, options) {
    options = options || {};
    return new Promise(function (resolve) {
      const wrap = document.createElement("div");
      wrap.className = "modal fade sp-modal";
      wrap.innerHTML =
        '<div class="modal-dialog modal-dialog-centered" style="max-width:420px;">' +
          '<div class="modal-content">' +
            '<div class="modal-header"><h5 class="modal-title">' + escapeHtml(options.title || "操作确认") + "</h5>" +
              '<button type="button" class="btn-close" data-bs-dismiss="modal"></button></div>' +
            '<div class="modal-body" style="font-size:13.5px;line-height:1.8;">' + escapeHtml(message) + "</div>" +
            '<div class="modal-footer">' +
              '<button type="button" class="sp-btn sp-btn-ghost" data-bs-dismiss="modal">取消</button>' +
              '<button type="button" class="sp-btn ' + (options.danger === false ? "sp-btn-primary" : "sp-btn-danger") + '" data-act="ok">' +
                escapeHtml(options.okText || "确认") + "</button>" +
            "</div>" +
          "</div>" +
        "</div>";
      document.body.appendChild(wrap);
      const modal = new window.bootstrap.Modal(wrap);
      let decided = false;
      wrap.querySelector('[data-act="ok"]').addEventListener("click", function () {
        decided = true;
        modal.hide();
        resolve(true);
      });
      wrap.addEventListener("hidden.bs.modal", function () {
        wrap.remove();
        if (!decided) resolve(false);
      });
      modal.show();
    });
  }

  function debounce(fn, delay) {
    let timer = null;
    return function () {
      const args = arguments;
      const self = this;
      clearTimeout(timer);
      timer = setTimeout(function () { fn.apply(self, args); }, delay || 250);
    };
  }

  function qs(selector, root) {
    return (root || document).querySelector(selector);
  }

  function qsa(selector, root) {
    return Array.prototype.slice.call((root || document).querySelectorAll(selector));
  }

  window.SP = {
    getCookie: getCookie,
    csrfToken: csrfToken,
    toast: toast,
    post: post,
    get: get,
    confirm: confirmDialog,
    showErrors: showErrors,
    clearErrors: clearErrors,
    escapeHtml: escapeHtml,
    money: money,
    statusTag: statusTag,
    debounce: debounce,
    qs: qs,
    qsa: qsa
  };
})(window);