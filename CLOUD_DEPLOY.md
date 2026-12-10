# MG-OptSim Studio 云端 24/7 公网部署指南（Render / Railway）

本指南帮助您在 **3 分钟内** 将 MG-OptSim Studio 发布到公网，**电脑关机后仍可随时通过手机、平板或任意电脑的浏览器打开使用**（无密码公开访问）。

> 项目根目录已内置生产级多阶段 [`Dockerfile`](./Dockerfile)、[`render.yaml`](./render.yaml) 和 [`railway.json`](./railway.json)，已包含 3 套预置基准场景（海外工商业 5MW、海岛构网 30MW、AIDC 智算 50MW）、中文字体及内置图文手册，**无需手工改代码或配环境**。

---

## 第一步：将代码推送至您的 GitHub 仓库

在 `e:\Antigravity\homer` 目录（已自动完成本地 Git 初始化与首次提交）中，打开 PowerShell 执行：

1. 先登录 [GitHub](https://github.com/new) 创建一个新仓库（例如命名为 `mg-optsim-studio`，可选择 Private 私有仓库，Render/Railway 均可拉取私有仓库）。
2. 将下方 `<你的GitHub用户名>` 替换为您的实际用户名并执行：

```powershell
Set-Location e:\Antigravity\homer
git remote add origin https://github.com/<你的GitHub用户名>/mg-optsim-studio.git
git branch -M main
git push -u origin main
```

---

## 第二步：选择 Railway 或 Render 一键上线（二选一）

### 方案 A：Railway（推荐 · 按实际内存/CPU 用量计费，对 MILP 更友好）

1. 访问 [https://railway.app](https://railway.app)，使用 GitHub 账号登录。
2. 点击 **New Project → Deploy from GitHub repo**，选择刚推送的 `mg-optsim-studio` 仓库。
3. Railway 会自动识别 [`railway.json`](./railway.json) 和 [`Dockerfile`](./Dockerfile) 开始构建（首次约 2~4 分钟，自动编译 React 前端 + 安装 Python 3.12 / SciPy HiGHS + 中文字体）。
4. 构建完成后，进入服务的 **Settings → Networking → Generate Domain**，点击生成专属 `https://xxx.up.railway.app` 永久公网域名。
5. 直接用浏览器打开该 HTTPS 地址即可使用（建议订阅 Hobby 档 $5/月含算力额度，支持最高 8 GB 内存，跑 15 分钟高精度 MILP、OST 相图、多年扩容和蒙特卡洛非常流畅）。

### 方案 B：Render（Blueprint 一键识别 `render.yaml`）

1. 访问 [https://dashboard.render.com](https://dashboard.render.com)，使用 GitHub 账号登录。
2. 点击 **New + → Blueprint**，连接 `mg-optsim-studio` 仓库。
3. Render 会自动读取 [`render.yaml`](./render.yaml) 创建 `mg-optsim-studio` Web 服务（Docker 模式，健康检查 `/api/health`）。
   - **算力档位说明**：`render.yaml` 默认配置 `plan: standard`（2 GB 内存，1 CPU，适合稳定运行 15 分钟 MILP 与蒙特卡洛）；若想先低成本试用，可在界面调整为 **Starter (512 MB, $7/月)**（建议在线使用时优先选 1h 步长），注意 Free 免费档 512 MB 且 15 分钟休眠，运行大规模 MILP 易 OOM。
4. 等待构建完成，点击页面顶部生成的 `https://mg-optsim-studio.onrender.com` 即可 24/7 访问。

---

## 第三步：上线后自检清单

打开您获得的公网 HTTPS 网址后，建议按以下顺序验证：
1. 访问 `<您的网址>/api/health` → 返回 `{"status":"ok","version":"0.1.0","solver":"HiGHS (scipy.optimize.milp)"}`。
2. 首页顶部查看 3 套预置基准方案直接可用，点击『仿真与财务』可秒开 Plotter 示波器、DMap、OST、多年扩容与蒙特卡洛。
3. 点击顶部『帮助手册 (Help)』可在线阅读图文手册并点击『下载 Word 图文手册 (.docx)』。
4. 之后若本地迭代新代码，只需执行 `git add . ; git commit -m "update" ; git push`，Render / Railway 会**自动重新构建并热更新线上版本**。
