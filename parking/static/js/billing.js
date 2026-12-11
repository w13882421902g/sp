/* 计费规则：保存与试算 */
(function () {
  "use strict";

  const form = document.getElementById("billingForm");
  const previewForm = document.getElementById("previewForm");
  const previewResult = document.getElementById("previewResult");

  if (form) {
    form.addEventListener("submit", async function (event) {
      event.preventDefault();
      SP.clearErrors(form);
      const res = await SP.post("/billing/save/", new FormData(form));
      if (res.status) {
        SP.toast(res.message || "保存成功");
        setTimeout(function () { window.location.reload(); }, 600);
      } else {
        SP.showErrors(form, res.errors);
        SP.toast(res.error || "保存失败", "error");
      }
    });
  }

  function toLocal(value) {
    return (value || "").replace("T", " ");
  }

  if (previewForm) {
    const now = new Date();
    const entry = new Date(now.getTime() - 3 * 3600 * 1000);
    const fmt = function (date) {
      const pad = function (n) { return String(n).padStart(2, "0"); };
      return date.getFullYear() + "-" + pad(date.getMonth() + 1) + "-" + pad(date.getDate()) +
        "T" + pad(date.getHours()) + ":" + pad(date.getMinutes());
    };
    previewForm.elements.namedItem("entry_time").value = fmt(entry);
    previewForm.elements.namedItem("exit_time").value = fmt(now);

    previewForm.addEventListener("submit", async function (event) {
      event.preventDefault();
      const payload = new FormData();
      payload.append("entry_time", toLocal(previewForm.elements.namedItem("entry_time").value));
      payload.append("exit_time", toLocal(previewForm.elements.namedItem("exit_time").value));
      if (document.getElementById("previewMonthly").checked) payload.append("monthly", "1");
      const res = await SP.post("/billing/preview/", payload);
      if (!res.status) {
        previewResult.innerHTML = '<div class="sp-hint-bar warn"><span>!</span><div>' +
          SP.escapeHtml(res.error || "试算失败") + "</div></div>";
        return;
      }
      previewResult.innerHTML =
        '<div class="receipt">' +
          '<div class="row align-items-center"><span>应收金额</span><span class="total">￥' +
            SP.money(res.data.amount) + "</span></div>" +
          '<div class="row"><span>停车时长</span><span>' + res.data.duration_minutes + " 分钟</span></div>" +
          '<div class="detail">' + SP.escapeHtml(res.data.detail) + "</div>" +
        "</div>";
    });
  }
})();