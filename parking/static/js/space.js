/* 车位图：编辑车位、删除、批量生成、车场设置 */
(function () {
  "use strict";

  const spaceModal = document.getElementById("spaceModal") ? new bootstrap.Modal(document.getElementById("spaceModal")) : null;
  const generateModal = document.getElementById("generateModal") ? new bootstrap.Modal(document.getElementById("generateModal")) : null;
  const lotModal = document.getElementById("lotModal") ? new bootstrap.Modal(document.getElementById("lotModal")) : null;
  const spaceForm = document.getElementById("spaceForm");
  const generateForm = document.getElementById("generateForm");
  const lotForm = document.getElementById("lotForm");

  let currentSpaceId = null;

  document.addEventListener("click", function (event) {
    const cell = event.target.closest(".space-cell[data-id]");
    if (!cell || !spaceModal) return;
    currentSpaceId = cell.dataset.id;
    spaceForm.elements.namedItem("id").value = cell.dataset.id;
    spaceForm.elements.namedItem("zone").value = cell.dataset.zone;
    spaceForm.elements.namedItem("code").value = cell.dataset.code;
    spaceForm.elements.namedItem("status").value = cell.dataset.status;
    SP.clearErrors(spaceForm);
    document.getElementById("spaceModalTitle").textContent = "编辑车位 " + cell.dataset.zone + cell.dataset.code;
    spaceModal.show();
  });

  if (spaceForm) {
    spaceForm.addEventListener("submit", async function (event) {
      event.preventDefault();
      SP.clearErrors(spaceForm);
      const res = await SP.post("/space/save/", new FormData(spaceForm));
      if (res.status) {
        SP.toast(res.message || "保存成功");
        spaceModal.hide();
        setTimeout(function () { window.location.reload(); }, 500);
      } else {
        SP.showErrors(spaceForm, res.errors);
        SP.toast(res.error || "保存失败", "error");
      }
    });
  }

  const delBtn = document.getElementById("spaceDelete");
  if (delBtn) {
    delBtn.addEventListener("click", function () {
      if (!currentSpaceId) return;
      SP.confirm("确定删除该车位吗？", { title: "删除车位", okText: "删除" }).then(function (yes) {
        if (!yes) return;
        SP.post("/space/delete/" + currentSpaceId + "/", {}).then(function (res) {
          if (res.status) {
            SP.toast(res.message || "删除成功");
            spaceModal.hide();
            setTimeout(function () { window.location.reload(); }, 500);
          } else {
            SP.toast(res.error || "删除失败", "error");
          }
        });
      });
    });
  }

  if (generateForm) {
    generateForm.addEventListener("submit", async function (event) {
      event.preventDefault();
      const res = await SP.post("/space/generate/", new FormData(generateForm));
      if (res.status) {
        SP.toast(res.message || "生成成功");
        generateModal.hide();
        setTimeout(function () { window.location.reload(); }, 500);
      } else {
        SP.toast(res.error || "生成失败", "error");
      }
    });
  }

  if (lotForm) {
    lotForm.addEventListener("submit", async function (event) {
      event.preventDefault();
      const res = await SP.post("/lot/save/", new FormData(lotForm));
      if (res.status) {
        SP.toast(res.message || "保存成功");
        lotModal.hide();
        setTimeout(function () { window.location.reload(); }, 500);
      } else {
        SP.showErrors(lotForm, res.errors);
        SP.toast(res.error || "保存失败", "error");
      }
    });
  }
})();