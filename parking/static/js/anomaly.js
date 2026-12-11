/* 异常台账：标记处理、扫描超时 */
(function () {
  "use strict";

  const modalEl = document.getElementById("handleModal");
  const modal = modalEl ? new bootstrap.Modal(modalEl) : null;
  const summary = document.getElementById("handleSummary");
  const noteInput = document.getElementById("handleNote");
  const submitBtn = document.getElementById("handleSubmit");
  let currentId = null;

  document.addEventListener("click", function (event) {
    const btn = event.target.closest(".js-handle");
    if (!btn) return;
    currentId = btn.dataset.id;
    summary.textContent = "异常 #" + currentId + " · " + (btn.dataset.type || "") +
      (btn.dataset.plate ? " · " + btn.dataset.plate : "");
    noteInput.value = "";
    modal.show();
  });

  if (submitBtn) {
    submitBtn.addEventListener("click", async function () {
      if (!currentId) return;
      submitBtn.disabled = true;
      const res = await SP.post("/anomaly/handle/" + currentId + "/", { note: noteInput.value });
      submitBtn.disabled = false;
      if (res.status) {
        SP.toast(res.message || "已处理");
        modal.hide();
        window.location.reload();
      } else {
        SP.toast(res.error || "操作失败", "error");
      }
    });
  }

  const scanBtn = document.getElementById("btnScan");
  if (scanBtn) {
    scanBtn.addEventListener("click", async function () {
      scanBtn.disabled = true;
      scanBtn.textContent = "扫描中…";
      const res = await SP.post("/anomaly/scan-overdue/", {});
      scanBtn.disabled = false;
      scanBtn.textContent = "扫描超时未出场";
      if (res.status) {
        SP.toast(res.message || "扫描完成");
        setTimeout(function () { window.location.reload(); }, 800);
      } else {
        SP.toast(res.error || "扫描失败", "error");
      }
    });
  }
})();