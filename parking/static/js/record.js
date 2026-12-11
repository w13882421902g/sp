/* 停车记录：详情弹窗、批量作废 */
(function () {
  "use strict";

  const modalEl = document.getElementById("recordModal");
  const modal = modalEl ? new bootstrap.Modal(modalEl) : null;
  const detailBody = document.getElementById("recordDetailBody");

  document.addEventListener("click", function (event) {
    const btn = event.target.closest(".js-record-detail");
    if (!btn) return;
    detailBody.innerHTML = '<div class="sp-empty">加载中…</div>';
    modal.show();
    SP.get("/record/" + btn.dataset.id + "/").then(function (res) {
      if (!res.status) {
        detailBody.innerHTML = '<div class="sp-empty">' + SP.escapeHtml(res.error || "加载失败") + "</div>";
        return;
      }
      detailBody.innerHTML = renderDetail(res.data);
    });
  });

  function renderDetail(data) {
    const conf = function (value) {
      return value === null || value === undefined ? "—" : (value * 100).toFixed(1) + "%";
    };
    let anomalies = "";
    if (data.anomalies && data.anomalies.length) {
      anomalies = '<div class="mt-3"><div class="text-muted small mb-2">关联异常</div>' +
        data.anomalies.map(function (item) {
          return '<div class="d-flex align-items-center gap-2 mb-1" style="font-size:12.5px;">' +
            '<span class="sp-tag tag-anomaly">' + SP.escapeHtml(item.type) + "</span>" +
            '<span class="text-muted">' + SP.escapeHtml(item.message) + "</span>" +
            '<span class="ms-auto text-muted">' + SP.escapeHtml(item.status) + "</span></div>";
        }).join("") + "</div>";
    }

    return '<div class="detail-grid">' +
      '<div><div class="k">记录编号</div><div class="v">#' + data.id + "</div></div>" +
      '<div><div class="k">车牌号</div><div class="v"><span class="plate">' + SP.escapeHtml(data.plate_no) + "</span></div></div>" +
      '<div><div class="k">车主 / 车型</div><div class="v">' + SP.escapeHtml(data.owner_name || "—") + " · " + SP.escapeHtml(data.vehicle_type || "—") + "</div></div>" +
      '<div><div class="k">记录状态</div><div class="v">' + SP.statusTag(data.status_label) + "</div></div>" +
      '<div><div class="k">入场时间</div><div class="v">' + SP.escapeHtml(data.entry_time || "—") + "</div></div>" +
      '<div><div class="k">出场时间</div><div class="v">' + SP.escapeHtml(data.exit_time || "—") + "</div></div>" +
      '<div><div class="k">停车时长</div><div class="v">' + SP.escapeHtml(data.duration_text || "—") + "</div></div>" +
      '<div><div class="k">应收金额</div><div class="v">' + (data.amount_text ? "￥" + data.amount_text : "—") + "</div></div>" +
      '<div><div class="k">识别置信度（入 / 出）</div><div class="v">' + conf(data.entry_confidence) + " / " + conf(data.exit_confidence) + "</div></div>" +
      '<div><div class="k">来源 / 操作员</div><div class="v">' + SP.escapeHtml(data.source_label) + " · " + SP.escapeHtml(data.entry_operator || "—") + " / " + SP.escapeHtml(data.exit_operator || "—") + "</div></div>" +
      '<div><div class="k">车位</div><div class="v">' + SP.escapeHtml(data.space || "未分配") + "</div></div>" +
      '<div><div class="k">备注</div><div class="v">' + SP.escapeHtml(data.remark || "—") + "</div></div>" +
      "</div>" +
      (data.billing_detail ? '<div class="mt-3"><div class="text-muted small mb-2">计费明细</div><pre class="billing-text">' + SP.escapeHtml(data.billing_detail) + "</pre></div>" : "") +
      anomalies +
      '<div class="detail-imgs">' +
        "<figure>" + (data.entry_image ? '<img src="' + data.entry_image + '" alt="入场抓拍">' : '<div class="none">无入场抓拍图</div>') + "<figcaption>入场抓拍</figcaption></figure>" +
        "<figure>" + (data.exit_image ? '<img src="' + data.exit_image + '" alt="出场抓拍">' : '<div class="none">无出场抓拍图</div>') + "<figcaption>出场抓拍</figcaption></figure>" +
      "</div>";
  }

  /* ---------------- 批量作废 ---------------- */
  const batchBtn = document.getElementById("batchVoidBtn");
  if (batchBtn) {
    batchBtn.addEventListener("click", function () {
      const ids = SP.qsa(".js-record-check:checked").map(function (box) { return box.value; });
      if (!ids.length) { SP.toast("请先勾选需要作废的记录", "warn"); return; }
      SP.confirm("确定作废选中的 " + ids.length + " 条记录吗？作废后记录保留但不计入统计。", {
        title: "批量作废", okText: "确认作废"
      }).then(function (yes) {
        if (!yes) return;
        const payload = new FormData();
        ids.forEach(function (id) { payload.append("ids", id); });
        SP.post("/record/void/", payload).then(function (res) {
          if (res.status) {
            SP.toast(res.message || "操作成功");
            window.location.reload();
          } else {
            SP.toast(res.error || "操作失败", "error");
          }
        });
      });
    });
  }

  document.addEventListener("change", function (event) {
    if (event.target.id === "recordCheckAll") {
      SP.qsa(".js-record-check:not(:disabled)").forEach(function (box) {
        box.checked = event.target.checked;
      });
    }
  });
})();