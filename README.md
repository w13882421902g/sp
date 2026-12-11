# 智慧停车管理系统（Django + MySQL）

校园 / 园区停车场管理系统，覆盖「车牌识别 → 进出场 → 计费结算 → 台账 → 异常 → 统计」的完整闭环。
前端为服务端模板 + Bootstrap 5 + 原生 JS（Ajax）+ 本地 ECharts，全部静态资源本地化，**可完全离线运行**。

---

## 1. 功能一览

| 模块 | 说明 |
| --- | --- |
| 登录与权限 | 图形验证码登录；管理员（admin）/ 收费员（operator）两种角色；未登录拦截中间件，Ajax 请求返回 `login_required` 而非 302 |
| 车辆入场 | 摄像头抓拍 / 拖入图片 / 选择图片 → 车牌识别 → 自动建档进场；识别失败可人工录入并标记来源 |
| 车辆出场 | 识别车牌 → 自动配对在场记录 → 按规则结算 → 生成小票明细；无入场记录时可补录入场时间 |
| 车辆档案 | 增删改查、车牌号格式校验（普通 7 位 / 新能源 8 位）、分页与关键字检索 |
| 月卡管理 | 月卡办理、到期提醒（可配置天数）、批量延期、Excel 批量导入（模板下载 / 逐行校验） |
| 停车记录 | 多条件筛选、详情弹窗（含抓拍图）、导出 Excel、作废（权限控制 + 操作日志） |
| 异常台账 | 无入场记录、重复入场、超时未出场、识别低置信、车位已满等异常统一入口；手动处理与定时扫描 |
| 数据看板 | 今日进出场、在场车辆、车位占用率、今日收入、待处理异常；近 7 日收入趋势（点击下钻当日流水）、车型分布、24 小时进场分布 |
| 车位图 | 分区车位可视化（空闲 / 占用 / 维修）、点击改状态、批量生成车位、车场信息设置 |
| 计费规则 | 免费时长、计费单位、首小时单价、后续单价、单日封顶全部落库配置，另带计费试算器 |
| 操作日志 | 关键写操作留痕（谁、何时、对什么对象、做了什么） |

## 2. 技术栈

- Python 3.10+（本机实测 3.13.5）
- Django 4.2 LTS + PyMySQL（通过 `pymysql.install_as_MySQLdb()` 接管 MySQL 驱动）
- MySQL 8.0+（本机实测 9.4，兼容）
- Bootstrap 5.3.3 / ECharts 5.4（均为项目内本地文件，不依赖 CDN）
- HyperLPR3 0.1.3 + onnxruntime（CPU 推理，离线权重）
- openpyxl（Excel 导入 / 导出）、Pillow（图片处理与验证码）

## 3. 目录结构

```
E:\sp
├── manage.py
├── requirements.txt
├── README.md
├── smartpark/               # 项目配置
│   ├── settings.py          # 数据库、PARKING 业务阈值配置
│   ├── urls.py
│   └── wsgi.py
├── parking/                 # 唯一业务应用
│   ├── models.py            # 9 张业务表
│   ├── forms.py             # 表单校验（含车牌正则）
│   ├── services.py          # 业务编排（进场/出场/结算/异常）
│   ├── views/               # 按模块拆分的视图
│   ├── utils/
│   │   ├── billing.py       # 计费纯函数（不依赖 Django）
│   │   ├── plate.py         # 车牌识别封装（权重缺失自动降级）
│   │   ├── response.py      # 统一 Ajax 返回
│   │   ├── captcha.py       # 图形验证码
│   │   ├── excel.py         # Excel 导入导出
│   │   └── pagination.py
│   ├── management/commands/
│   │   ├── seed_demo.py     # 演示数据
│   │   ├── download_weights.py  # 离线权重准备
│   │   └── check_overdue.py # 超时未出场扫描（可挂定时任务）
│   ├── templates/parking/   # 页面模板
│   ├── static/              # css / js / vendor（Bootstrap、ECharts）
│   └── tests.py             # 38 个单元与接口测试
├── weights/20230229/onnx/   # HyperLPR3 权重（需自行放入，见第 7 节）
├── tools/smoke_check.py     # 页面与接口冒烟自检（事务内回滚，不污染数据）
├── docs/screenshots/        # 界面截图
└── logs/                    # 运行日志（server.out.log / server.err.log）
```

## 4. 快速开始（Windows / PowerShell）

```powershell
# 1) 安装依赖
E:\python\python.exe -m pip install -r E:\sp\requirements.txt

# 2) 建库（MySQL 8.0+，字符集必须是 utf8mb4）
mysql -uroot -p123qwe -e "CREATE DATABASE IF NOT EXISTS smart_parking DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"

# 3) 迁移
cd E:\sp
E:\python\python.exe manage.py migrate

# 4) 演示数据（账号 / 车场 / 80 个车位 / 12 台车 / 4 张月卡 / 历史记录 / 异常样例）
E:\python\python.exe manage.py seed_demo

# 5) 启动
E:\python\python.exe manage.py runserver 127.0.0.1:8000
```

打开 <http://127.0.0.1:8000/login/>：

| 账号 | 密码 | 角色 |
| --- | --- | --- |
| `admin` | `admin123` | 管理员（全部功能） |
| `cashier` | `cashier123` | 收费员（进出场、记录、月卡、异常） |

> 数据库连接默认 `root / 123qwe @ 127.0.0.1:3306 / smart_parking`，可用环境变量覆盖：
> `SP_DB_NAME`、`SP_DB_USER`、`SP_DB_PASSWORD`、`SP_DB_HOST`、`SP_DB_PORT`。

## 5. 计费口径

规则来自数据库 `sp_billing_rule`（页面「计费规则」可改），视图层不写死金额。当前默认规则：

1. 免费时长 **15 分钟**，总时长未超过免费时长不收费；
2. 首小时（含免费时长之后的 60 分钟）**5.00 元**；
3. 超出首小时后 **2.00 元/小时**，按 **15 分钟** 为单位向上取整（每单位 0.50 元）；
4. 单日封顶 **30.00 元**；
5. 跨自然日：先按 `00:00` 切分，**免费时长只在第一段扣除**，各段分别计费后累加；
6. 出场时刻处于有效月卡期内的车辆免收停车费。

示例（默认规则）：

| 停车时长 | 计费时长 | 金额 | 说明 |
| --- | --- | --- | --- |
| 10 分钟 | 0 | 0.00 | 未超免费时长 |
| 20 分钟 | 5 | 5.00 | 进入首小时 |
| 61 分钟 | 46 | 5.00 | 仍在首小时内 |
| 90 分钟 | 75 | 5.50 | 超出 15 分钟 = 1 段 × 0.50 |
| 3 小时 58 分 | 223 | 10.50 | 5.00 + 11 段 × 0.50 |
| 月卡车辆 | — | 0.00 | 状态记为「月卡」 |

计费逻辑集中在 `parking/utils/billing.py` 的 `calculate(entry_time, exit_time, rule, monthly_card_valid)`，
是纯函数、不依赖 Django，可直接单元测试；返回 `amount / duration_minutes / detail / daily / is_free / monthly`，
其中 `detail` 是给收费员看的逐段说明，`daily` 是逐日明细（页面「计费试算」和出场小票都用它）。

## 6. 接口约定

所有 Ajax 接口统一返回 HTTP 200 + JSON：

```json
{ "status": true,  "data": { }, "message": "保存成功" }
{ "status": false, "error": "表单校验未通过", "errors": { "plate_no": ["车牌号格式不正确"] } }
```

- 业务错误（校验失败、重复入场、车位已满、无入场记录…）一律 HTTP 200 + `status=false`，`errors` 供前端定位字段；
- 未登录的 Ajax 请求返回 `{"status": false, "login_required": true}`，前端跳转登录页；
- 入口/出口接口带 **幂等窗口**（默认 60 秒）：同车牌同方向在窗口内的重复提交直接返回上次结果，避免收费员手抖重复记账。

## 7. 车牌识别（HyperLPR3 离线权重）

识别逻辑在 `parking/utils/plate.py`：优先使用项目内 `weights/20230229/onnx/` 的 4 个 ONNX 文件，
首次加载时复制到 `用户目录/.hyperlpr3/20230229/onnx`（避免 HyperLPR3 导入时联网下载），
**权重齐全才会 import hyperlpr3**；权重缺失时直接返回识别失败，前端降级为「人工录入车牌」，业务不受影响。

准备权重（任选一种）：

```powershell
# A. 联网机器直接下载
E:\python\python.exe manage.py download_weights

# B. 离线机器：从任意成功跑过 hyperlpr3 的机器复制（权重默认缓存在 ~/.hyperlpr3/20230229）
E:\python\python.exe manage.py download_weights --dir "D:\hyperlpr3\20230229"

# C. 只看当前状态
E:\python\python.exe manage.py download_weights --check
```

需要 4 个文件：`y5fu_320x_sim.onnx`、`y5fu_640x_sim.onnx`、`rpv3_mdict_160_r3.onnx`、`litemodel_cls_96x_r1.onnx`。

> 识别置信度低于 `SP_CONFIDENCE_THRESHOLD`（默认 0.80）时，前端会勾选「人工确认车牌」，
> 记录来源标记为「人工录入」，并写入异常台账（识别低置信）。

## 8. 关键配置（`smartpark/settings.py` → `PARKING`）

| 配置项 | 默认值 | 环境变量 | 作用 |
| --- | --- | --- | --- |
| `CONFIDENCE_THRESHOLD` | 0.80 | `SP_CONFIDENCE_THRESHOLD` | 低于该置信度要求人工确认车牌 |
| `IDEMPOTENT_SECONDS` | 60 | `SP_IDEMPOTENT_SECONDS` | 进出场重复提交幂等窗口 |
| `OVERDUE_HOURS` | 24 | `SP_OVERDUE_HOURS` | 在场超过该小时数判定「超时未出场」 |
| `WEIGHTS_DIR` | `weights/` | `SP_WEIGHTS_DIR` | HyperLPR3 权重目录 |
| `RECOGNIZER` | `auto` | `SP_RECOGNIZER` | `auto` 自动启用；`off` 强制人工录入 |
| `MAX_UPLOAD_SIZE` | 8MB | `SP_MAX_UPLOAD_SIZE` | 抓拍图大小上限 |
| `DEFAULT_RULE` | 见第 5 节 | — | 数据库无启用规则时的兜底计费参数 |

## 9. 自检与测试

```powershell
# 单元 + 接口测试（38 个用例：计费边界、幂等、权限、车牌校验、Excel 导入导出等）
E:\python\python.exe manage.py test parking

# 冒烟自检：未登录拦截、验证码、登录、9 个页面、4 个接口、入场/出场/幂等/导出（写入在事务内回滚）
E:\python\python.exe tools\smoke_check.py

# 超时未出场扫描（可挂 Windows 计划任务，建议每 15 分钟一次）
E:\python\python.exe manage.py check_overdue
```

> PowerShell 下 `manage.py test` 的 stderr 会让 `$LASTEXITCODE` 显示 1，看到 `OK` 即通过。

## 10. 常见问题

- **摄像头打不开**：浏览器只允许 `https` 或 `http://127.0.0.1` / `localhost` 使用 `getUserMedia`，
  用 `127.0.0.1:8000` 访问即可；也可改用「选择图片识别」或直接把车头照片拖进画面区域。
- **识别一直失败**：先 `manage.py download_weights --check` 确认权重；缺失时按第 7 节补齐，或直接人工录入。
- **导出 Excel 中文乱码**：已用 `openpyxl` 生成 `.xlsx`（非 CSV），Excel / WPS 直接打开正常。
- **页面样式错乱**：确认 `parking/static/vendor/` 下的 Bootstrap、ECharts 文件存在（离线资源，勿走 CDN）。
- **重复记了一笔账**：60 秒幂等窗口内的重复提交不会再生成记录；窗口外的重复由「异常台账 → 重复入场」识别。

## 11. 界面预览

见 `docs/screenshots/`：登录页、数据看板、车辆入场、车辆档案、月卡管理、停车记录、异常台账、车位图、计费规则。