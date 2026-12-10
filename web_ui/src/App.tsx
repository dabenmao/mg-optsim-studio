import React, { useEffect, useRef, useState } from "react";
import {
  Activity,
  BarChart3,
  BookOpen,
  Calculator,
  CalendarClock,
  Download,
  FileDown,
  FileUp,
  Globe,
  Layers,
  MapPin,
  Zap,
} from "lucide-react";
import { api } from "./api/client";
import { AnalyticsDashboard } from "./pages/AnalyticsDashboard";
import { ExportCenter } from "./pages/ExportCenter";
import { HelpManual } from "./pages/HelpManual";
import { OptimizerCompare } from "./pages/OptimizerCompare";
import { SiteResourceStudio } from "./pages/SiteResourceStudio";
import { TariffOutageBuilder } from "./pages/TariffOutageBuilder";
import { TopologyStudio } from "./pages/TopologyStudio";
import type { InstalledCapacities, JobDetail, JobListItem, ProjectConfig, ScenarioTemplate } from "./types/mg";

type NavModule = "site" | "topology" | "tariff" | "optimizer" | "analytics" | "export" | "help";

export const App: React.FC = () => {
  const [nav, setNav] = useState<NavModule>("topology");
  const [templates, setTemplates] = useState<ScenarioTemplate[]>([]);
  const [config, setConfig] = useState<ProjectConfig | null>(null);
  const [jobs, setJobs] = useState<JobListItem[]>([]);
  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const [activeJobDetail, setActiveJobDetail] = useState<JobDetail | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const importRef = useRef<HTMLInputElement | null>(null);

  const notify = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(null), 3500);
  };

  const refreshJobs = async (selectLatestIfNeeded = false) => {
    const list = await api.listJobs();
    setJobs(list);
    if (selectLatestIfNeeded && !activeJobId && list.length > 0) {
      const firstDone = list.find((j) => j.status === "completed");
      if (firstDone) setActiveJobId(firstDone.job_id);
    }
    return list;
  };

  useEffect(() => {
    Promise.all([api.templates(), api.listJobs()])
      .then(([tmpls, jobList]) => {
        setTemplates(tmpls);
        if (tmpls.length > 0) setConfig(tmpls[0].config);
        setJobs(jobList);
        const firstDone = jobList.find((j) => j.status === "completed");
        if (firstDone) setActiveJobId(firstDone.job_id);
      })
      .catch((e) => notify(`初始化失败: ${e.message}`));
  }, []);

  useEffect(() => {
    if (!activeJobId) return;
    api
      .getJob(activeJobId)
      .then((d) => setActiveJobDetail(d))
      .catch(() => {});
  }, [activeJobId]);

  useEffect(() => {
    const hasRunning = jobs.some((j) => j.status === "queued" || j.status === "running");
    if (!hasRunning) return;
    const timer = setInterval(async () => {
      const list = await api.listJobs();
      setJobs(list);
      if (activeJobId) {
        const cur = list.find((j) => j.job_id === activeJobId);
        if (cur && cur.status === "completed") {
          const detail = await api.getJob(activeJobId);
          setActiveJobDetail(detail);
        }
      }
    }, 800);
    return () => clearInterval(timer);
  }, [jobs, activeJobId]);

  const handleSelectTemplate = (tmplId: string) => {
    const t = templates.find((x) => x.id === tmplId);
    if (!t) return;
    setConfig(JSON.parse(JSON.stringify(t.config)));
    const matchingJob = jobs.find((j) => j.scenario_template === tmplId && j.status === "completed");
    if (matchingJob) setActiveJobId(matchingJob.job_id);
    notify(`已载入工程模板: ${t.name}`);
  };

  const handleRunJob = async (payload: {
    scheme_label: string;
    run_mode: "optimize_milp" | "fixed_backtest";
    fixed_capacities?: InstalledCapacities;
    milp_mode: "aggregated_fast" | "full_year_exact";
    run_sensitivity: boolean;
    export_excel: boolean;
  }) => {
    if (!config) return;
    const res = await api.runJob({ config, ...payload });
    setActiveJobId(res.job_id);
    await refreshJobs(false);
    notify(`任务已提交: ${res.scheme_label}`);
  };

  const handleExportJson = () => {
    if (!config) return;
    const blob = new Blob([JSON.stringify(config, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${config.project_meta.project_name}_config.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleImportJson = async (file?: File) => {
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text());
      const res = await api.validateConfig(parsed);
      setConfig(res.config);
      notify(`已导入并校验: ${res.config.project_meta.project_name}`);
    } catch (e: any) {
      notify(`JSON 校验失败: ${e.message}`);
    }
  };

  const navItems: { id: NavModule; label: string; eng: string; icon: any }[] = [
    { id: "site", label: "选址与资源", eng: "Site", icon: Globe },
    { id: "topology", label: "系统设计", eng: "Design", icon: Layers },
    { id: "tariff", label: "电价与停电", eng: "Tariff", icon: CalendarClock },
    { id: "optimizer", label: "优化方案", eng: "Results", icon: BarChart3 },
    { id: "analytics", label: "仿真与财务", eng: "Analytics", icon: Activity },
    { id: "export", label: "报告导出", eng: "Export", icon: Download },
    { id: "help", label: "帮助手册", eng: "Help", icon: BookOpen },
  ];

  const runningCount = jobs.filter((j) => j.status === "queued" || j.status === "running").length;

  return (
    <div className="min-h-screen flex flex-col bg-[#F3F6FA] text-slate-900">
      {/* Row 1: HOMER Deep Engineering Navy Title Bar */}
      <div className="bg-[#0F2E4D] text-white px-4 py-1.5 flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex items-center gap-2.5">
          <div className="w-6 h-6 rounded bg-[#0D9468] flex items-center justify-center text-white shadow-sm">
            <Zap className="w-3.5 h-3.5 fill-current" />
          </div>
          <span className="font-bold tracking-wide text-[13px]">MG-OptSim Studio</span>
          <span className="text-sky-200/70 hidden sm:inline">|</span>
          <span className="text-sky-100/85 hidden sm:inline">
            {config ? `${config.project_meta.project_name} (${config.project_meta.currency})` : "正在连接后端..."}
          </span>
          {config && (
            <button
              type="button"
              onClick={() => setNav("site")}
              className="hidden md:inline-flex items-center gap-1 px-2 py-0.5 rounded bg-white/10 hover:bg-white/20 text-sky-100 text-[11px] font-mono transition"
              title="点击进入选址与卫星气象资源设置"
            >
              <MapPin className="w-3 h-3 text-emerald-300" />
              {config.project_meta.location.lat.toFixed(2)}°, {config.project_meta.location.lon.toFixed(2)}°
            </button>
          )}
        </div>

        {config && (
          <div className="flex flex-wrap items-center gap-2">
            {/* Scenario Template Switcher */}
            <div className="flex items-center bg-[#091E34] rounded p-0.5 border border-white/10">
              {templates.map((t) => {
                const active = config.project_meta.scenario_template === t.id;
                return (
                  <button
                    key={t.id}
                    onClick={() => handleSelectTemplate(t.id)}
                    className={`px-2.5 py-1 rounded text-[11px] font-medium transition ${
                      active ? "bg-[#1565A8] text-white shadow-sm" : "text-slate-300 hover:text-white"
                    }`}
                  >
                    {t.id === "overseas_ci" ? "海外工商业 (5MW)" : t.id === "island_gfm" ? "海岛构网 (30MW)" : "AIDC 智算 (50MW)"}
                  </button>
                );
              })}
            </div>

            {/* Timestep Toggle */}
            <div className="flex items-center bg-[#091E34] rounded p-0.5 border border-white/10">
              {[0.25, 1.0].map((dt) => (
                <button
                  key={dt}
                  onClick={() =>
                    setConfig((prev) =>
                      prev ? { ...prev, project_meta: { ...prev.project_meta, timestep_h: dt } } : prev
                    )
                  }
                  className={`px-2 py-0.5 rounded font-mono text-[11px] ${
                    config.project_meta.timestep_h === dt ? "bg-[#0D9468] text-white" : "text-slate-300 hover:text-white"
                  }`}
                >
                  {dt === 0.25 ? "15min" : "1h"}
                </button>
              ))}
            </div>

            <button
              onClick={() => importRef.current?.click()}
              className="flex items-center gap-1 px-2.5 py-1 rounded bg-white/10 hover:bg-white/20 text-slate-100 text-[11px] transition"
            >
              <FileUp className="w-3 h-3" /> 打开JSON
            </button>
            <input
              ref={importRef}
              type="file"
              accept=".json"
              className="hidden"
              onChange={(e) => handleImportJson(e.target.files?.[0])}
            />
            <button
              onClick={handleExportJson}
              className="flex items-center gap-1 px-2.5 py-1 rounded bg-white/10 hover:bg-white/20 text-slate-100 text-[11px] transition"
            >
              <FileDown className="w-3 h-3" /> 保存JSON
            </button>
          </div>
        )}
      </div>

      {/* Row 2: Pure White HOMER Ribbon Toolbar */}
      <header className="sticky top-0 z-30 bg-white border-b border-[#DCE4EE] px-4 flex flex-wrap items-center justify-between gap-3 shadow-sm">
        <nav className="flex items-center gap-1 overflow-x-auto">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = nav === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setNav(item.id)}
                className={`relative flex items-center gap-2 px-4 py-2.5 text-xs font-semibold whitespace-nowrap border-b-2 transition ${
                  active
                    ? "border-[#1565A8] text-[#1565A8] bg-[#F0F7FF]/60"
                    : "border-transparent text-slate-600 hover:text-slate-900 hover:bg-slate-50"
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span>{item.label}</span>
                <span className="text-[10px] font-normal text-slate-400 hidden sm:inline">({item.eng})</span>
              </button>
            );
          })}
        </nav>

        <div className="flex items-center gap-3 py-1.5">
          {activeJobDetail && (
            <button
              onClick={() => setNav("analytics")}
              className="hidden lg:flex items-center gap-2 px-3 py-1 rounded-md border border-[#DCE4EE] bg-[#F8FAFC] hover:bg-slate-100 text-[11px] transition"
            >
              <span className="text-slate-500">当前方案:</span>
              <span className="font-semibold text-slate-800 max-w-[160px] truncate">{activeJobDetail.scheme_label}</span>
              <span className="font-mono font-bold text-[#0D9468]">
                IRR {activeJobDetail.summary?.financial_report?.project_irr_posttax_pct?.toFixed(2) ?? "-"}%
              </span>
            </button>
          )}

          <button
            onClick={() => setNav("optimizer")}
            className="flex items-center gap-1.5 rounded-lg bg-[#0D9468] hover:bg-[#0B7D58] px-4 py-1.5 text-xs font-semibold text-white shadow-sm transition"
          >
            <Calculator className="w-3.5 h-3.5" />
            <span>{runningCount > 0 ? `求解中 (${runningCount})` : "Calculate · 计算寻优"}</span>
          </button>
        </div>
      </header>

      {toast && (
        <div className="fixed bottom-4 right-4 z-50 rounded-lg border border-sky-200 bg-white px-4 py-2.5 text-xs font-medium text-[#0F2E4D] shadow-lg">
          {toast}
        </div>
      )}

      {/* Main Content Workspace */}
      <main className="flex-1 p-4 max-w-[1600px] w-full mx-auto">
        {!config ? (
          <div className="rounded-xl border border-[#DCE4EE] bg-white p-12 text-center text-slate-500 text-sm shadow-sm">
            正在连接 MG-OptSim 引擎服务...
          </div>
        ) : (
          <>
            {nav === "site" && (
              <SiteResourceStudio config={config} onChange={setConfig} onNotify={notify} />
            )}
            {nav === "topology" && (
              <TopologyStudio
                config={config}
                onChange={setConfig}
                onOpenSite={() => setNav("site")}
              />
            )}
            {nav === "tariff" && <TariffOutageBuilder config={config} onChange={setConfig} />}
            {nav === "optimizer" && (
              <OptimizerCompare
                config={config}
                jobs={jobs}
                activeJobId={activeJobId}
                onSelectJob={(jid) => {
                  setActiveJobId(jid);
                  setNav("analytics");
                }}
                onDeleteJob={async (jid) => {
                  await api.deleteJob(jid);
                  await refreshJobs(true);
                }}
                onRunJob={handleRunJob}
              />
            )}
            {nav === "analytics" && <AnalyticsDashboard job={activeJobDetail} />}
            {nav === "export" && <ExportCenter job={activeJobDetail} />}
            {nav === "help" && <HelpManual />}
          </>
        )}
      </main>
    </div>
  );
};

export default App;
