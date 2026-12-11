/* 数据看板：ECharts 本地渲染 + 图表联动 */
(function () {
  "use strict";

  const PALETTE = ["#0f766e", "#0ea5e9", "#f59e0b", "#ef4444", "#8b5cf6", "#14b8a6"];
  const axisStyle = {
    axisLine: { lineStyle: { color: "#dbe4ee" } },
    axisTick: { show: false },
    axisLabel: { color: "#6b7c8f", fontSize: 11 },
    splitLine: { lineStyle: { color: "#eef2f7" } }
  };

  const trendChart = echarts.init(document.getElementById("trendChart"));
  const typeChart = echarts.init(document.getElementById("typeChart"));
  const hourChart = echarts.init(document.getElementById("hourChart"));

  let trendDates = [];

  function renderTrend(trend) {
    trendDates = trend.full_dates || [];
    trendChart.setOption({
      grid: { left: 44, right: 18, top: 28, bottom: 34 },
      tooltip: {
        trigger: "axis",
        backgroundColor: "rgba(11,59,58,.92)",
        borderWidth: 0,
        textStyle: { color: "#eafaf7", fontSize: 12 },
        formatter: function (params) {
          const item = params[0];
          const count = (trend.counts && trend.counts[item.dataIndex]) || 0;
          return item.axisValue + "<br/>收入：￥" + Number(item.value).toFixed(2) +
            "<br/>结算笔数：" + count;
        }
      },
      xAxis: Object.assign({ type: "category", data: trend.dates, boundaryGap: false }, axisStyle),
      yAxis: Object.assign({ type: "value", name: "元", nameTextStyle: { color: "#94a3b8", fontSize: 11 } }, axisStyle),
      series: [{
        type: "line",
        data: trend.amounts,
        smooth: true,
        symbol: "circle",
        symbolSize: 7,
        lineStyle: { width: 3, color: "#0f766e" },
        itemStyle: { color: "#0f766e", borderColor: "#fff", borderWidth: 2 },
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: "rgba(15,118,110,.32)" },
            { offset: 1, color: "rgba(15,118,110,.02)" }
          ])
        }
      }]
    });
    trendChart.off("click");
    trendChart.on("click", function (params) {
      if (params.componentType !== "series") return;
      const day = trendDates[params.dataIndex];
      loadDayDetail(day);
    });
  }

  function renderTypes(types) {
    if (!types.length) {
      types = [{ name: "暂无数据", value: 1 }];
    }
    typeChart.setOption({
      color: PALETTE,
      tooltip: { trigger: "item", formatter: "{b}：{c} 辆（{d}%）" },
      legend: { bottom: 0, icon: "circle", textStyle: { fontSize: 11, color: "#6b7c8f" } },
      series: [{
        type: "pie",
        radius: ["42%", "68%"],
        center: ["50%", "44%"],
        avoidLabelOverlap: true,
        itemStyle: { borderColor: "#fff", borderWidth: 2 },
        label: { formatter: "{b}\n{c} 辆", fontSize: 11, color: "#4b5a6a" },
        labelLine: { length: 8, length2: 8 },
        data: types
      }]
    });
  }

  function renderHours(hours) {
    hourChart.setOption({
      grid: { left: 42, right: 18, top: 26, bottom: 30 },
      tooltip: {
        trigger: "axis",
        formatter: function (params) {
          return params[0].axisValue + " 时进场：" + params[0].value + " 辆";
        }
      },
      xAxis: Object.assign({
        type: "category",
        data: hours.map(function (h) { return h.hour; })
      }, axisStyle),
      yAxis: Object.assign({ type: "value", minInterval: 1 }, axisStyle),
      series: [{
        type: "bar",
        data: hours.map(function (h) { return h.count; }),
        barMaxWidth: 16,
        itemStyle: {
          borderRadius: [4, 4, 0, 0],
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: "#2dd4bf" },
            { offset: 1, color: "#0f766e" }
          ])
        }
      }]
    });
  }

  async function loadOverview() {
    const res = await SP.get("/stats/api/overview/");
    if (!res.status) {
      SP.toast(res.error || "看板数据加载失败", "error");
      return;
    }
    const data = res.data;
    const m = data.metrics;
    document.getElementById("mEntry").textContent = m.today_entry;
    document.getElementById("mExit").textContent = m.today_exit;
    document.getElementById("mInPark").textContent = m.in_park + " / " + m.total_spaces;
    document.getElementById("mFree").textContent = "空余 " + m.free_spaces + " 个车位";
    document.getElementById("mOccupancy").textContent = m.occupancy + "%";
    document.getElementById("mRevenue").textContent = "￥" + m.today_revenue_text;
    document.getElementById("mAnomaly").textContent = m.pending_anomaly;

    renderTrend(data.trend);
    renderTypes(data.types);
    renderHours(data.hours);
  }

  async function loadDayDetail(day) {
    const body = document.getElementById("dayDetailBody");
    const summary = document.getElementById("dayDetailSummary");
    body.innerHTML = '<div class="sp-empty">加载中…</div>';
    const res = await SP.get("/stats/api/day/?date=" + encodeURIComponent(day));
    if (!res.status) {
      body.innerHTML = '<div class="sp-empty">加载失败</div>';
      return;
    }
    const data = res.data;
    summary.textContent = data.date + " 共 " + data.count + " 笔，合计 ￥" + data.total.toFixed(2);
    if (!data.records.length) {
      body.innerHTML = '<div class="sp-empty"><span class="icon">◷</span>该日没有结算记录</div>';
      return;
    }
    body.innerHTML =
      '<div class="table-responsive"><table class="sp-table"><thead><tr>' +
        "<th>记录号</th><th>车牌号</th><th>出场时间</th><th>时长</th><th>金额(元)</th><th>状态</th>" +
      "</tr></thead><tbody>" +
      data.records.map(function (r) {
        return "<tr><td class='text-muted'>#" + r.id + "</td><td><span class='plate'>" +
          SP.escapeHtml(r.plate_no) + "</span></td><td>" + SP.escapeHtml(r.exit_time) +
          "</td><td>" + SP.escapeHtml(r.duration_text) + "</td><td><b>" +
          SP.money(r.amount) + "</b></td><td>" + SP.statusTag(r.status) + "</td></tr>";
      }).join("") +
      "</tbody></table></div>";
    body.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  window.addEventListener("resize", function () {
    trendChart.resize();
    typeChart.resize();
    hourChart.resize();
  });

  loadOverview();
  setInterval(loadOverview, 60000);
})();