/* 月卡管理：弹窗增改、删除、Excel 导入、批量延期 */
(function () {
  "use strict";

  const modalEl = document.getElementById("cardModal");
  const modal = modalEl ? new bootstrap.Modal(modalEl) : null;
  const form = document.getElementById("cardForm");
  const tableWrap = document.getElementById("cardTable");
  const pagerWrap = document.getElementById("cardPager");
  const vehicleSelect = document.getElementById("cardVehicle");
  const titleEl = document.getElementById("cardModalTitle");
  const submitBtn = document.getElementById("cardSubmit");
  const importModalEl = document.getElementById("importModal");
  const importModal = importModalEl ? new bootstrap.Modal(importModalEl) : null;

  let optionsLoaded = false;

  function loadVehicles(selectedId) {
    if (!vehicleSelect) return Promise.resolve();
    const url = "/vehicle/options/";
    return SP.get(url).then(function (res) {
      const list = (res.status && res.data) || [];
      vehicleSelect.innerHTML = '<option value="">请选择车辆</option>' +
        list.map(function (item) {
          return '<option value="' + item.id + '">' + SP.escapeHtml(item.plate_no) +
            " · " + SP.escapeHtml(item.owner_name) + "</option>";
        }).join("");
      optionsLoaded = true;
      if (selectedId) vehicleSelect.value = String(selectedId);
    });
  }

  function resetForm() {
    form.reset();
    document.getElementById("cardId").value = "";
    SP.clearErrors(form);
    titleEl.textContent = "新增月卡";
    const today = new Date();
    const iso = today.toISOString().slice(0, 10);
    form.elements.namedItem("start_date").value = iso;
    const end = new Date(today.getTime());
    end.setFullYear(end.getFullYear() + 1);
    form.elements.namedItem("end_date").value = end.toISOString().slice(0, 10);
    form.elements.namedItem("amount").value = "0";
  }

  const createBtn = document.getElementById("btnCreateCard");
  if (createBtn) {
    createBtn.addEventListener("click", function () {
      resetForm();
      loadVehicles();
      modal.show();
    });
  }

  document.addEventListener("click", function (event) {
    const editBtn = event.target.closest(".js-card-edit");
    if (editBtn) {
      SP.get("/card/" + editBtn.dataset.id + "/").then(function (res) {
        if (!res.status) { SP.toast(res.error || "加载失败", "error"); return; }
        resetForm();
        const data = res.data;
        document.getElementById("cardId").value = data.id;
        form.elements.namedItem("start_date").value = data.start_date;
        form.elements.namedItem("end_date").value = data.end_date;
        form.elements.namedItem("amount").value = data.amount;
        form.elements.namedItem("status").value = data.status;
        form.elements.namedItem("remark").value = data.remark || "";
        titleEl.textContent = "编辑月卡 · " + data.plate_no;
        loadVehicles(data.vehicle);
        modal.show();
      });
    }

    const delBtn = event.target.closest(".js-card-del");
    if (delBtn) {
      SP.confirm("确定删除 " + (delBtn.dataset.plate || "") + " 的这张月卡吗？", {
        title: "删除确认", okText: "删除"
      }).then(function (yes) {
        if (!yes) return;
        SP.post("/card/delete/" + delBtn.dataset.id + "/", {}).then(function (res) {
          if (res.status) { SP.toast(res.message || "删除成功"); refresh(); }
          else SP.toast(res.error || "删除失败", "error");
        });
      });
    }
  });

  if (form) {
    form.addEventListener("submit", async function (event) {
      event.preventDefault();
      SP.clearErrors(form);
      const start = form.elements.namedItem("start_date").value;
      const end = form.elements.namedItem("end_date").value;
      if (start && end && end < start) {
        SP.showErrors(form, { end_date: ["到期日期不能早于生效日期"] });
        SP.toast("到期日期不能早于生效日期", "error");
        return;
      }
      const data = new FormData(form);
      if (!data.get("id")) data.delete("id");
      submitBtn.disabled = true;
      submitBtn.textContent = "保存中…";
      const res = await SP.post("/card/save/", data);
      submitBtn.disabled = false;
      submitBtn.textContent = "保存";
      if (res.status) {
        modal.hide();
        SP.toast(res.message || "保存成功");
        refresh();
      } else {
        SP.showErrors(form, res.errors);
        SP.toast(res.error || "保存失败", "error");
      }
    });
  }

  /* ---------------- 勾选与批量延期 ---------------- */
  function updateSelected() {
    const checked = SP.qsa(".js-card-check:checked");
    const counter = document.getElementById("cardSelected");
    if (counter) counter.textContent = "已选 " + checked.length + " 张";
  }

  document.addEventListener("change", function (event) {
    if (event.target.id === "cardCheckAll") {
      SP.qsa(".js-card-check").forEach(function (box) { box.checked = event.target.checked; });
      updateSelected();
    }
    if (event.target.classList.contains("js-card-check")) updateSelected();
  });

  const extendBtn = document.getElementById("btnExtend");
  if (extendBtn) {
    extendBtn.addEventListener("click", function () {
      const ids = SP.qsa(".js-card-check:checked").map(function (box) { return box.value; });
      const days = document.getElementById("extendDays").value;
      if (!ids.length) { SP.toast("请先勾选需要延期的月卡", "warn"); return; }
      SP.confirm("将为选中的 " + ids.length + " 张有效月卡延长 " + days + " 天，确定继续？", {
        title: "批量延期", okText: "确定延期", danger: false
      }).then(function (yes) {
        if (!yes) return;
        const payload = new FormData();
        ids.forEach(function (id) { payload.append("ids", id); });
        payload.append("days", days);
        SP.post("/card/extend/", payload).then(function (res) {
          if (res.status) { SP.toast(res.message || "延期成功"); refresh(); }
          else SP.toast(res.error || "延期失败", "error");
        });
      });
    });
  }

  /* ---------------- 导入 ---------------- */
  const importBtn = document.getElementById("btnImport");
  if (importBtn) {
    importBtn.addEventListener("click", function () {
      document.getElementById("importResult").innerHTML = "";
      document.getElementById("importForm").reset();
      importModal.show();
    });
  }

  const importSubmit = document.getElementById("importSubmit");
  if (importSubmit) {
    importSubmit.addEventListener("click", async function () {
      const input = document.querySelector('#importForm input[type="file"]');
      if (!input.files.length) { SP.toast("请先选择 Excel 文件", "warn"); return; }
      const payload = new FormData();
      payload.append("file", input.files[0]);
      importSubmit.disabled = true;
      importSubmit.textContent = "导入中…";
      const res = await SP.post("/card/import/", payload);
      importSubmit.disabled = false;
      importSubmit.textContent = "开始导入";
      const box = document.getElementById("importResult");
      if (!res.status) {
        box.innerHTML = '<div class="sp-hint-bar warn"><span>!</span><div>' + SP.escapeHtml(res.error || "导入失败") + "</div></div>";
        return;
      }
      const data = res.data;
      let html = '<div class="sp-hint-bar"><span>✓</span><div>' + SP.escapeHtml(res.message || "") + "</div></div>";
      if (data.failed && data.failed.length) {
        html += '<div class="table-responsive mt-3"><table class="sp-table"><thead><tr><th>行号</th><th>车牌</th><th>失败原因</th></tr></thead><tbody>' +
          data.failed.map(function (item) {
            return "<tr><td>" + item.row + "</td><td>" + SP.escapeHtml(item.plate) +
              "</td><td>" + SP.escapeHtml(item.reason) + "</td></tr>";
          }).join("") + "</tbody></table></div>";
      }
      box.innerHTML = html;
      SP.toast(res.message || "导入完成");
      refresh();
    });
  }

  /* ---------------- 局部刷新 ---------------- */
  async function refresh() {
    try {
      const response = await fetch(window.location.href, {
        headers: { "X-Requested-With": "XMLHttpRequest" },
        credentials: "same-origin"
      });
      const html = await response.text();
      const doc = new DOMParser().parseFromString(html, "text/html");
      const newTable = doc.getElementById("cardTable");
      const newPager = doc.getElementById("cardPager");
      if (newTable) tableWrap.innerHTML = newTable.innerHTML;
      if (newPager) pagerWrap.innerHTML = newPager.innerHTML;
      bindPager();
      updateSelected();
    } catch (err) {
      window.location.reload();
    }
  }

  function bindPager() {
    SP.qsa("#cardPager a.pg").forEach(function (link) {
      link.addEventListener("click", async function (event) {
        event.preventDefault();
        const response = await fetch(this.href, {
          headers: { "X-Requested-With": "XMLHttpRequest" },
          credentials: "same-origin"
        });
        const html = await response.text();
        const doc = new DOMParser().parseFromString(html, "text/html");
        const newTable = doc.getElementById("cardTable");
        const newPager = doc.getElementById("cardPager");
        if (newTable) tableWrap.innerHTML = newTable.innerHTML;
        if (newPager) pagerWrap.innerHTML = newPager.innerHTML;
        history.replaceState(null, "", this.href);
        bindPager();
      });
    });
  }

  bindPager();
  updateSelected();
})();