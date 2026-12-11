/* 收费岗：摄像头抓拍 + 车牌识别 + 入场/出场业务 */
(function () {
  "use strict";

  const MODE = window.GATE_MODE || "in";
  const THRESHOLD = window.GATE_THRESHOLD || 0.8;

  const video = document.getElementById("video");
  const overlay = document.getElementById("overlay");
  const snapshot = document.getElementById("snapshot");
  const placeholder = document.getElementById("cameraPlaceholder");
  const scanFrame = document.getElementById("scanFrame");
  const btnCamera = document.getElementById("btnCamera");
  const btnCapture = document.getElementById("btnCapture");
  const btnReset = document.getElementById("btnReset");
  const fileInput = document.getElementById("fileInput");
  const plateInput = document.getElementById("plateInput");
  const plateDisplay = document.getElementById("plateDisplay");
  const confText = document.getElementById("confText");
  const boxText = document.getElementById("boxText");
  const confBar = document.getElementById("confBar");
  const elapsedText = document.getElementById("elapsedText");
  const manualCheck = document.getElementById("manualCheck");
  const entryTimeWrap = document.getElementById("entryTimeWrap");
  const entryTimeInput = document.getElementById("entryTimeInput");
  const form = document.getElementById("gateForm");
  const submitBtn = document.getElementById("submitBtn");
  const receiptBox = document.getElementById("receiptBox");
  const recentList = document.getElementById("recentList");

  let stream = null;
  let currentImagePath = "";
  let currentConfidence = null;
  let needManual = false;
  let busy = false;

  /* ---------------- 摄像头 ---------------- */
  async function startCamera() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      SP.toast("当前环境不支持摄像头（请使用 127.0.0.1 或 https 访问）", "error");
      return;
    }
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: "environment" }, width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: false
      });
      video.srcObject = stream;
      video.style.display = "block";
      overlay.style.display = "none";
      snapshot.style.display = "none";
      placeholder.style.display = "none";
      scanFrame.style.display = "block";
      btnCapture.disabled = false;
      btnCamera.textContent = "关闭摄像头";
      btnCamera.dataset.on = "1";
    } catch (err) {
      SP.toast("无法访问摄像头：" + (err.message || err.name) + "，可改用“选择图片识别”", "error");
    }
  }

  function stopCamera() {
    if (stream) {
      stream.getTracks().forEach(function (track) { track.stop(); });
      stream = null;
    }
    video.srcObject = null;
    video.style.display = "none";
    btnCapture.disabled = true;
    btnCamera.textContent = "开启摄像头";
    btnCamera.dataset.on = "";
    if (!snapshot.src || snapshot.style.display === "none") {
      placeholder.style.display = "block";
      scanFrame.style.display = "none";
    }
  }

  btnCamera.addEventListener("click", function () {
    if (this.dataset.on === "1") stopCamera();
    else startCamera();
  });

  /* ---------------- 抓拍 ---------------- */
  btnCapture.addEventListener("click", function () {
    if (!stream || !video.videoWidth) {
      SP.toast("摄像头尚未就绪", "warn");
      return;
    }
    const canvas = document.createElement("canvas");
    const width = Math.min(video.videoWidth, 1280);
    const ratio = width / video.videoWidth;
    canvas.width = width;
    canvas.height = Math.round(video.videoHeight * ratio);
    canvas.getContext("2d").drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(function (blob) {
      if (blob) recognize(blob, URL.createObjectURL(blob));
    }, "image/jpeg", 0.92);
  });

  fileInput.addEventListener("change", function () {
    const file = this.files && this.files[0];
    if (!file) return;
    recognize(file, URL.createObjectURL(file));
    this.value = "";
  });

  /* ---------------- 拖拽 / 粘贴图片 ---------------- */
  const cameraStage = document.getElementById("cameraStage");

  function useLocalImage(file) {
    if (!file) return;
    if (file.type && file.type.indexOf("image") !== 0) {
      SP.toast("请使用 jpg / png 格式的车头照片", "warn");
      return;
    }
    if (file.size > 8 * 1024 * 1024) {
      SP.toast("图片超过 8MB，请压缩后重试", "warn");
      return;
    }
    recognize(file, URL.createObjectURL(file));
  }

  if (cameraStage) {
    ["dragenter", "dragover"].forEach(function (name) {
      cameraStage.addEventListener(name, function (event) {
        event.preventDefault();
        cameraStage.classList.add("dragging");
      });
    });
    cameraStage.addEventListener("dragleave", function (event) {
      if (event.target === cameraStage) cameraStage.classList.remove("dragging");
    });
    cameraStage.addEventListener("drop", function (event) {
      event.preventDefault();
      cameraStage.classList.remove("dragging");
      const files = event.dataTransfer && event.dataTransfer.files;
      if (files && files.length) useLocalImage(files[0]);
    });
    cameraStage.addEventListener("click", function (event) {
      if (stream || event.target.closest("button")) return;
      fileInput.click();
    });
  }

  document.addEventListener("paste", function (event) {
    const items = event.clipboardData && event.clipboardData.items;
    if (!items) return;
    for (let i = 0; i < items.length; i += 1) {
      if (items[i].type && items[i].type.indexOf("image") === 0) {
        event.preventDefault();
        useLocalImage(items[i].getAsFile());
        return;
      }
    }
  });

  /* ---------------- 识别 ---------------- */
  async function recognize(blob, previewUrl) {
    if (busy) return;
    busy = true;
    btnCapture.disabled = true;
    btnCapture.textContent = "识别中…";
    receiptBox.innerHTML = "";
    if (entryTimeWrap) entryTimeWrap.classList.add("d-none");

    const payload = new FormData();
    payload.append("image", blob, "capture.jpg");
    payload.append("direction", MODE);

    const res = await SP.post("/api/recognize/", payload);
    btnCapture.disabled = false;
    btnCapture.textContent = "抓拍并识别";
    busy = false;

    const data = res.data || {};
    if (data.image_path) {
      currentImagePath = data.image_path;
      showSnapshot(previewUrl || data.image_url, data.box);
    }
    if (data.elapsed_ms !== undefined) elapsedText.textContent = "识别耗时 " + data.elapsed_ms + " ms";
    if (data.box && data.box.length === 4) {
      boxText.textContent = data.box.join(",");
    } else {
      boxText.textContent = "—";
    }
    if (typeof data.confidence === "number" && data.plate) {
      currentConfidence = data.confidence;
      const percent = Math.round(data.confidence * 1000) / 10;
      confText.textContent = percent + "%";
      confBar.style.width = Math.min(100, percent) + "%";
      confBar.style.background = data.confidence >= THRESHOLD
        ? "linear-gradient(90deg,#14b8a6,#0ea5e9)" : "linear-gradient(90deg,#f59e0b,#f97316)";
      plateDisplay.textContent = data.plate;
      plateInput.value = data.plate;
      needManual = false;
    } else {
      currentConfidence = null;
      confText.textContent = "—";
      confBar.style.width = "0%";
      plateDisplay.textContent = "未识别";
      needManual = true;
    }

    if (res.status) {
      if (data.low_confidence) {
        manualCheck.checked = true;
        SP.toast("置信度低于阈值，请人工确认车牌", "warn");
      }
      if (data.message) SP.toast(data.message);
    } else {
      manualCheck.checked = true;
      SP.toast(res.error || "识别失败，请人工录入车牌", "error");
      plateInput.focus();
    }
  }

  function showSnapshot(url, box) {
    if (!url) return;
    placeholder.style.display = "none";
    scanFrame.style.display = "none";
    overlay.style.display = "none";
    snapshot.style.display = "block";
    if (!box || box.length !== 4) {
      snapshot.src = url;
      return;
    }
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = function () {
      const canvas = document.createElement("canvas");
      canvas.width = img.naturalWidth;
      canvas.height = img.naturalHeight;
      const ctx = canvas.getContext("2d");
      ctx.drawImage(img, 0, 0);
      const [x1, y1, x2, y2] = box;
      ctx.lineWidth = Math.max(3, Math.round(img.naturalWidth / 260));
      ctx.strokeStyle = "#22d3ee";
      ctx.strokeRect(x1, y1, x2 - x1, y2 - y1);
      snapshot.src = canvas.toDataURL("image/jpeg", 0.9);
    };
    img.onerror = function () { snapshot.src = url; };
    img.src = url;
  }

  /* ---------------- 提交 ---------------- */
  form.addEventListener("submit", async function (event) {
    event.preventDefault();
    SP.clearErrors(form);
    const plate = (plateInput.value || "").trim().toUpperCase();
    if (!plate) {
      SP.showErrors(form, { plate_no: ["请输入车牌号"] });
      SP.toast("请输入车牌号", "warn");
      return;
    }
    if (busy) return;
    busy = true;
    submitBtn.disabled = true;
    submitBtn.textContent = MODE === "in" ? "提交中…" : "结算中…";

    const payload = new FormData();
    payload.append("plate", plate);
    payload.append("manual", manualCheck.checked || needManual || plate !== (plateDisplay.textContent || "") ? "1" : "0");
    if (currentConfidence !== null && !manualCheck.checked) {
      payload.append("confidence", currentConfidence);
    }
    if (currentImagePath) payload.append("image_path", currentImagePath);
    if (MODE === "out" && entryTimeInput && entryTimeInput.value) {
      payload.append("entry_time", entryTimeInput.value.replace("T", " "));
    }

    const res = await SP.post(MODE === "in" ? "/api/entry/" : "/api/exit/", payload);
    busy = false;
    submitBtn.disabled = false;
    submitBtn.textContent = MODE === "in" ? "确认入场" : "确认出场并结算";

    if (res.status) {
      SP.toast(res.message || "操作成功");
      if (MODE === "out" && res.billing) {
        showReceipt(res.billing, res.data);
      } else if (res.data) {
        appendRecent(res.data);
      }
      resetCaptureOnly();
      return;
    }

    if (res.need_entry_time && entryTimeWrap) {
      entryTimeWrap.classList.remove("d-none");
      const now = new Date();
      const iso = new Date(now.getTime() - 60 * 60 * 1000);
      iso.setMinutes(iso.getMinutes() - iso.getTimezoneOffset());
      entryTimeInput.value = iso.toISOString().slice(0, 16);
      SP.toast(res.error || "请补录入场时间", "warn");
      entryTimeInput.focus();
      return;
    }

    if (res.data) appendRecent(res.data);
    SP.toast(res.error || "操作失败", "error");
    if (res.anomaly) {
      receiptBox.innerHTML = '<div class="sp-hint-bar warn"><span>!</span><div>已记录异常类型：<b>' +
        SP.escapeHtml(res.anomaly) + "</b>，请到“异常台账”跟进处理。</div></div>";
    }
  });

  function showReceipt(billing, record) {
    const row = record || {};
    receiptBox.innerHTML =
      '<div class="receipt">' +
        '<div class="row"><span>车牌号</span><b>' + SP.escapeHtml(row.plate_no || "") + "</b></div>" +
        '<div class="row"><span>入场时间</span><span>' + SP.escapeHtml(row.entry_time || "") + "</span></div>" +
        '<div class="row"><span>出场时间</span><span>' + SP.escapeHtml(row.exit_time || "") + "</span></div>" +
        '<div class="row"><span>停车时长</span><span>' + SP.escapeHtml(billing.duration_text || row.duration_text || "") + "</span></div>" +
        '<div class="row"><span>记录状态</span><span>' + SP.statusTag(row.status_label || "") + "</span></div>" +
        '<div class="row align-items-center"><span>应收金额</span><span class="total">￥' + SP.money(billing.amount) + "</span></div>" +
        '<div class="detail">' + SP.escapeHtml(billing.detail || "") + "</div>" +
      "</div>";
  }

  function appendRecent(record) {
    if (!recentList) return;
    const empty = recentList.querySelector(".text-muted");
    if (empty) empty.remove();
    const item = document.createElement("div");
    item.className = "timeline-item";
    let extra = "";
    if (MODE === "out") {
      extra = '<span class="text-muted">应收 ￥' + SP.money(record.amount) + "</span>";
    } else {
      extra = '<span class="text-muted">' + SP.escapeHtml(record.status_label || "") + "</span>";
    }
    item.innerHTML = '<span class="plate">' + SP.escapeHtml(record.plate_no) + "</span>" +
      '<span class="mx-2">' + SP.escapeHtml((record.entry_time || "").slice(5, 16)) + "</span>" + extra;
    recentList.prepend(item);
    while (recentList.children.length > 6) recentList.lastElementChild.remove();
  }

  function resetCaptureOnly() {
    currentImagePath = "";
    currentConfidence = null;
    needManual = false;
    manualCheck.checked = false;
    plateInput.value = "";
    plateDisplay.textContent = "— — —";
    confText.textContent = "—";
    boxText.textContent = "—";
    confBar.style.width = "0%";
    elapsedText.textContent = "等待抓拍";
    snapshot.style.display = "none";
    snapshot.removeAttribute("src");
    if (entryTimeWrap) entryTimeWrap.classList.add("d-none");
    if (entryTimeInput) entryTimeInput.value = "";
    if (stream) {
      video.style.display = "block";
      scanFrame.style.display = "block";
    } else {
      placeholder.style.display = "block";
    }
  }

  btnReset.addEventListener("click", function () {
    resetCaptureOnly();
    receiptBox.innerHTML = "";
  });

  /* 车牌输入实时提示 */
  plateInput.addEventListener("input", function () {
    this.value = this.value.toUpperCase().replace(/\s/g, "");
  });

  window.addEventListener("beforeunload", stopCamera);
})();