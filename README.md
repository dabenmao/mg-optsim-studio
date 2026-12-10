# MG-OptSim — 多场景微电网规划与时序仿真引擎

面向 **海外工商业（Overseas C&I）**、**海岛构网型（Island GFM）** 与 **AIDC 智算中心（AI Data Center）** 三大微电网场景的开源双层规划与仿真原型引擎。

详见架构与数学模型设计白皮书：[微电网规划与仿真引擎_系统架构与数学模型设计白皮书.md](file:///e:/Antigravity/homer/微电网规划与仿真引擎_系统架构与数学模型设计白皮书.md)

## 快速运行

```powershell
Set-Location e:\Antigravity\homer

# 运行全部单元测试与物理/财务不变性校验
py -3.12 -m unittest discover -s tests -v

# 一键运行三大标杆场景并导出 CSV + JSON + 投行三区 Excel 模型
py -3.12 -m mg_optsim.cli run-all --output e:\Antigravity\homer\outputs --excel

# 运行单个 JSON 配置文件
py -3.12 -m mg_optsim.cli run --config configs\overseas_ci_south_africa.json --output outputs\custom --excel
```
