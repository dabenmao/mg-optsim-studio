---
title: MG-OptSim Studio
emoji: ⚡
colorFrom: blue
colorTo: green
sdk: docker
app_port: 7860
pinned: false
short_description: 多能微电网规划与实盘仿真工作台 (HiGHS MILP + EMS + 多年扩容 + 蒙特卡洛)
---

# MG-OptSim Studio — 全能多能微电网规划与仿真平台 (v2.0)

面向 **海外工商业（Overseas C&I）**、**海岛构网型（Island GFM）** 与 **AIDC 智算中心（AI Data Center）** 三大微电网场景的双层混合规划与实盘仿真工作台：

- **Layer 1 · HiGHS MILP 全局容量寻优**：风光储柴、离散储能集装箱、热电联产 CHP + 储热 TES、绿氢制储发 H2 Hub。
- **Layer 2 · 五态因果 EMS 实盘回测**：15min / 1h 可调步长、四层动态 SOC、≤20ms 无缝切换审计、Foresight Gap 先验偏差分析。
- **Layer 3 · 投行级财务与风险清算**：6 维复杂电价（TOU/kVA 需量/棘轮/NEM 净计量/阶梯累进）、业主自投/PPA 目标 IRR 反算/EMC/ITC/碳汇/REC、HOMER OST 相图、多年滚动分期扩容规划与蒙特卡洛 VaR/CVaR 风险分析。
- **一键交付**：中英双语 Word/PDF 商业建议书、投行三区公式 Excel、自由多变量示波器 Plotter、以及内置图文使用手册（含 Word 版下载）。

## 本地运行

```powershell
Set-Location e:\Antigravity\homer

# 启动 Web 工作台（默认 http://127.0.0.1:8000）
py -3.12 -m mg_optsim.web.server

# 运行全部 23 项单元测试
py -3.12 -m unittest discover -s tests -v
```
