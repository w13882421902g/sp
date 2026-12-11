/* 车辆档案：弹窗表单 + Ajax 保存 + 局部刷新 */
(function () {
  "use strict";

  const modalEl = document.getElementById("vehicleModal");
  const modal = new bootstrap.Modal(modalEl);
  const form = document.getElementById("vehicleForm");
  const tableWrap = document.getElementById("vehicleTable");
  const pagerWrap = document.getElementById("vehiclePager");
  const plateInput = document.getElementById("plateNo");
  const plateHint = document.getElementById("plateHint");
  const titleEl = document.getElementById("vehicleModalTitle");
  const submitBtn = document.getElementById("vehicleSubmit");
  const photoCurrent = document.getElementById("photoCurrent");

  const PLATE_RE = /^[京津沪渝冀豫云辽黑湘皖鲁新苏浙赣鄂桂甘晋蒙陕吉闽贵粤青藏川宁琼使领][A-HJ-NP-Z][A-HJ-NP-Z0-9]{4,5}[A-HJ-NP-Z0-9挂学警港澳]$/;

  /* ---------------- 前端实时校验（扩展功能） ---------------- */
  function validatePlate(live) {
    const value = (plateInput.value || "").trim().toUpperCase();
    if (!value) {
      plateHint.textContent = "支持普通 7 位与新能源 8 位车牌";
      plateHint.style.color = "";
      plateInput.classList.remove("is-invalid");
      return false;
    }
    if (PLATE_RE.test(value)) {
      plateHint.textContent = "车牌格式正确";
      plateHint.style.color = "#15803d";
      plateInput.classList.remove("is-invalid");
      return true;
    }
    plateHint.textContent = live ? "格式可能不正确，例如：川A12345 / 川AD12345" : "车牌格式不正确";
    plateHint.style.color = "#dc2626";
    if (!live) plateInput.classList.add("is-invalid");
    return false;
  }

  plateInput.addEventListener("input", function () {
    this.value = this.value.toUpperCase().replace(/\s/g, "");
    validatePlate(true);
  });

  /* ---------------- 打开弹窗 ---------------- */
  function resetForm() {
    form.reset();
    document.getElementById("vehicleId").value = "";
    SP.clearErrors(form);
    plateHint.textContent = "支持普通 7 位与新能源 8 位车牌";
    plateHint.style.color = "";
    photoCurrent.textContent = "";
    titleEl.textContent = "新增车辆";
  }

  function fillForm(data) {
    document.getElementById("vehicleId").value = data.id;
    form.elements.namedItem("plate_no").value = data.plate_no;
    form.elements.namedItem("owner_name").value = data.owner_name;
    form.elements.namedItem("phone").value = data.phone || "";
    form.elements.namedItem("vehicle_type").value = data.vehicle_type;
    form.elements.namedItem("color").value = data.color || "";
    form.elements.namedItem("status").value = data.status;
    form.elements.namedItem("remark").value = data.remark || "";
    photoCurrent.textContent = data.photo ? "已上传照片，重新选择可覆盖" : "尚未上传照片";
    titleEl.textContent = "编辑车辆 · " + data.plate_no;
    const card = data.card || {};
    if (card.valid) {
      photoCurrent.textContent += "；月卡有效至 " + card.end_date;
    }
  }

  document.getElementById("btnCreate").addEventListener("click", function () {
    resetForm();
    modal.show();
  });

  document.addEventListener("click", function (event) {
    const editBtn = event.target.closest(".js-edit");
    if (editBtn) {
      const id = editBtn.dataset.id;
      SP.get("/vehicle/" + id + "/").then(function (res) {
        if (!res.status) {
          SP.toast(res.error || "加载失败", "error");
          return;
        }
        resetForm();
        fillForm(res.data);
        modal.show();
      });
      return;
    }

    const delBtn = event.target.closest(".js-del");
    if (delBtn) {
      const id = delBtn.dataset.id;
      const plate = delBtn.dataset.plate || "";
      SP.confirm("确定删除车辆 " + plate + " 吗？删除后该车的历史停车记录仍会保留。", {
        title: "删除确认",
        okText: "删除"
      }).then(function (yes) {
        if (!yes) return;
        SP.post("/vehicle/delete/" + id + "/", {}).then(function (res) {
          if (res.status) {
            SP.toast(res.message || "删除成功");
            refresh();
          } else {
            SP.toast(res.error || "删除失败", "error");
          }
        });
      });
    }
  });

  /* ---------------- 提交 ---------------- */
  form.addEventListener("submit", async function (event) {
    event.preventDefault();
    SP.clearErrors(form);
    if (!validatePlate(false)) {
      SP.showErrors(form, { plate_no: ["请填写正确的车牌号"] });
      return;
    }
    const data = new FormData(form);
    if (!data.get("id")) data.delete("id");
    if (data.get("photo") && !data.get("photo").name) data.delete("photo");

    submitBtn.disabled = true;
    submitBtn.textContent = "保存中…";
    const res = await SP.post("/vehicle/save/", data);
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

  /* ---------------- 局部刷新 ---------------- */
  async function refresh() {
    try {
      const response = await fetch(window.location.href, {
        headers: { "X-Requested-With": "XMLHttpRequest" },
        credentials: "same-origin"
      });
      const html = await response.text();
      const doc = new DOMParser().parseFromString(html, "text/html");
      const newTable = doc.getElementById("vehicleTable");
      const newPager = doc.getElementById("vehiclePager");
      if (newTable) tableWrap.innerHTML = newTable.innerHTML;
      if (newPager) pagerWrap.innerHTML = newPager.innerHTML;
      bindPager();
    } catch (err) {
      window.location.reload();
    }
  }

  /* 分页链接走局部加载，避免整页跳转 */
  function bindPager() {
    SP.qsa("#vehiclePager a.pg").forEach(function (link) {
      link.addEventListener("click", async function (event) {
        event.preventDefault();
        const response = await fetch(this.href, {
          headers: { "X-Requested-With": "XMLHttpRequest" },
          credentials: "same-origin"
        });
        const html = await response.text();
        const doc = new DOMParser().parseFromString(html, "text/html");
        const newTable = doc.getElementById("vehicleTable");
        const newPager = doc.getElementById("vehiclePager");
        if (newTable) tableWrap.innerHTML = newTable.innerHTML;
        if (newPager) pagerWrap.innerHTML = newPager.innerHTML;
        history.replaceState(null, "", this.href);
        bindPager();
      });
    });
  }

  bindPager();
})();