import React, { useState } from "react";
import { BookCheck, ChevronDown, ChevronUp, Download, FileJson, FileSpreadsheet, FileText } from "lucide-react";
import { api } from "../api/client";
import type { JobDetail } from "../types/mg";

interface ExportCenterProps {
  job: JobDetail | null;
}

export const ExportCenter: React.FC<ExportCenterProps> = ({ job }) => {
  const [showJson, setShowJson] = useState(false);
  const [proposalLang, setProposalLang] = useState<"zh" | "en">("zh");

  if (!job) {
    return (
      <div className="rounded-xl border border-[#DCE4EE] bg-white p-12 text-center text-slate-500 shadow-sm">
        请先选择一个已完成的仿真方案。
      </div>
    );
  }

  const cards = [
    {
      key: "excel",
      title: "投行三区全公式可研模型 (.xlsx)",
      desc: "含 Assumptions / Monthly_Bill_Compare / Cash_Flow_20Y / Summary_Dashboard / Sensitivity_Stress 共 5 页联动公式",
      icon: FileSpreadsheet,
      color: "text-[#0D9468]",
      bgIcon: "bg-emerald-50 border-emerald-200",
    },
    {
      key: "dispatch_csv",
      title: "全年全步长逐时调度明细 (.csv)",
      desc: "覆盖 35,040 (15min) 或 8,760 (1h) 全部时间步的负荷、光伏、四层SOC、柴发、无功及切负荷轨迹",
      icon: FileText,
      color: "text-[#1565A8]",
      bgIcon: "bg-sky-50 border-sky-200",
    },
    {
      key: "outage_csv",
      title: "最严峻停电/台风孤岛切片 (.csv)",
      desc: "自动定位全年最长停电窗口（含前后 12h 预警及恢复缓冲区）的精细切片表",
      icon: FileText,
      color: "text-amber-600",
      bgIcon: "bg-amber-50 border-amber-200",
    },
    {
      key: "summary_json",
      title: "全量结构化仿真汇总报告 (.json)",
      desc: "包含定容配置、Foresight Gap、切换审计、20年老化、财务KPI与物理守恒残差",
      icon: FileJson,
      color: "text-purple-600",
      bgIcon: "bg-purple-50 border-purple-200",
    },
    {
      key: "config_json",
      title: "工程输入参数配置档案 (.json)",
      desc: "可随时重新导入 MG-OptSim Studio 或交由命令行批处理复现结果",
      icon: FileJson,
      color: "text-cyan-600",
      bgIcon: "bg-cyan-50 border-cyan-200",
    },
  ];

  return (
    <div className="space-y-4">
      {/* Featured Bilingual Commercial Proposal Generator (Word & PDF) */}
      <div className="rounded-xl border border-[#BFDBFE] bg-gradient-to-r from-[#F0F7FF] via-white to-[#ECFDF5] p-5 shadow-sm flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div className="space-y-1.5">
          <div className="inline-flex items-center gap-1.5 text-xs font-bold text-[#0F2E4D]">
            <BookCheck className="w-4 h-4 text-[#0D9468]" />
            <span>一键商业可研报告生成器 (Bilingual Feasibility Proposal · Word & PDF)</span>
          </div>
          <p className="text-xs text-slate-600 max-w-3xl">
            自动将当前方案的最优装机配置、月度发电配比图、六维电费账单对比图、20年现金流与电池雨流 SOH 曲线、瞬态切换及物理守恒审计嵌入排版成可交付 Word (.docx) 与投行演示 PDF (.pdf)。
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 shrink-0">
          <div className="flex bg-white rounded-lg p-0.5 border border-[#DCE4EE] text-xs">
            <button
              type="button"
              data-testid="proposal-lang-zh"
              onClick={() => setProposalLang("zh")}
              className={`px-3 py-1.5 rounded-md font-semibold transition ${
                proposalLang === "zh" ? "bg-[#0F2E4D] text-white" : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              中文报告 (ZH)
            </button>
            <button
              type="button"
              data-testid="proposal-lang-en"
              onClick={() => setProposalLang("en")}
              className={`px-3 py-1.5 rounded-md font-semibold transition ${
                proposalLang === "en" ? "bg-[#0F2E4D] text-white" : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              English (EN)
            </button>
          </div>

          <a
            data-testid="download-proposal-docx"
            href={api.proposalUrl(job.job_id, "docx", proposalLang)}
            download={`${job.job_id}_feasibility_proposal_${proposalLang}.docx`}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#1565A8] hover:bg-[#10528A] px-3.5 py-2 text-xs font-semibold text-white shadow-sm transition"
          >
            <FileText className="w-3.5 h-3.5" />
            生成并下载 Word (.docx)
          </a>

          <a
            data-testid="download-proposal-pdf"
            href={api.proposalUrl(job.job_id, "pdf", proposalLang)}
            download={`${job.job_id}_feasibility_proposal_${proposalLang}.pdf`}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#0D9468] hover:bg-[#0B7D58] px-3.5 py-2 text-xs font-semibold text-white shadow-sm transition"
          >
            <Download className="w-3.5 h-3.5" />
            生成并下载 PDF (.pdf)
          </a>
        </div>
      </div>

      <div className="rounded-xl border border-[#DCE4EE] bg-white p-5 shadow-sm">
        <h2 className="text-base font-bold text-[#0F2E4D] mb-1">一键导出中心 — {job.scheme_label}</h2>
        <p className="text-xs text-slate-500 mb-4 font-mono">Job ID: {job.job_id} · 创建时间: {job.created_at}</p>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {cards.map((c) => {
            const Icon = c.icon;
            const info = job.artifacts?.[c.key];
            const available = Boolean(info?.exists);
            return (
              <div key={c.key} className="rounded-xl border border-[#DCE4EE] bg-[#FAFBFD] p-4 flex flex-col justify-between">
                <div>
                  <div className="flex items-center justify-between mb-3">
                    <div className={`w-9 h-9 rounded-lg border flex items-center justify-center ${c.bgIcon}`}>
                      <Icon className={`w-5 h-5 ${c.color}`} />
                    </div>
                    <span className="text-[11px] font-mono text-slate-500 font-medium">
                      {available ? `${((info.size_bytes || 0) / 1024).toFixed(1)} KB` : "未生成"}
                    </span>
                  </div>
                  <h3 className="text-sm font-bold text-slate-900">{c.title}</h3>
                  <p className="text-xs text-slate-600 mt-1 leading-relaxed">{c.desc}</p>
                </div>
                <a
                  href={available ? api.exportUrl(job.job_id, c.key) : undefined}
                  download={info?.filename}
                  className={`mt-4 inline-flex items-center justify-center gap-2 rounded-lg px-3 py-2 text-xs font-semibold transition ${
                    available
                      ? "bg-[#1565A8] text-white hover:bg-[#10528A] shadow-sm"
                      : "bg-slate-200 text-slate-400 pointer-events-none"
                  }`}
                >
                  <Download className="w-3.5 h-3.5" />
                  {available ? "立即下载" : "不可用"}
                </a>
              </div>
            );
          })}
        </div>
      </div>

      <div className="rounded-xl border border-[#DCE4EE] bg-white p-4 shadow-sm">
        <button
          onClick={() => setShowJson((v) => !v)}
          className="w-full flex items-center justify-between text-xs font-bold text-[#0F2E4D]"
        >
          <span>实时查看 simulation_summary.json 结构化明细</span>
          {showJson ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
        </button>
        {showJson && (
          <pre className="mt-3 max-h-96 overflow-auto rounded-lg bg-[#F8FAFC] p-3 text-[11px] font-mono text-slate-800 border border-slate-200">
            {JSON.stringify(job.summary, null, 2)}
          </pre>
        )}
      </div>
    </div>
  );
};
