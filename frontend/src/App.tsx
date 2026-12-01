import { BrowserRouter, Route, Routes } from "react-router-dom";
import AppShell from "./components/shell/AppShell";
import { ToastProvider } from "./components/ui/Toast";
import AboutPage from "./pages/AboutPage";
import AnalyzePage from "./pages/AnalyzePage";
import CasesRoute from "./pages/CasesRoute";
import CompaniesPage from "./pages/CompaniesPage";
import CompanyPage from "./pages/CompanyPage";
import ComparePage from "./pages/ComparePage";
import DatasetPage from "./pages/DatasetPage";
import { CompanyAskPage, CurrentAskPage } from "./pages/AskPage";
import { CompanyEvidencePage, CurrentEvidencePage } from "./pages/EvidencePage";
import ModelsPage from "./pages/ModelsPage";
import NotFoundPage from "./pages/NotFoundPage";
import OverviewPage from "./pages/OverviewPage";
import SystemPage from "./pages/SystemPage";
import ToolIndexPage from "./pages/ToolIndexPage";
import { AnalysisProvider, useAnalysis } from "./state/analysis";
import { CaseDraftsProvider } from "./state/caseDrafts";

function Pages() {
  const { health } = useAnalysis();
  return (
    <AppShell health={health}>
      <Routes>
        <Route path="/" element={<OverviewPage />} />
        <Route path="/analyze" element={<AnalyzePage />} />
        <Route path="/companies" element={<CompaniesPage />} />
        <Route path="/companies/:id" element={<CompanyPage />} />
        <Route path="/companies/:id/evidence" element={<CompanyEvidencePage />} />
        <Route path="/evidence" element={<ToolIndexPage tool="evidence" />} />
        <Route path="/evidence/current" element={<CurrentEvidencePage />} />
        <Route path="/companies/:id/ask" element={<CompanyAskPage />} />
        <Route path="/ask" element={<ToolIndexPage tool="ask" />} />
        <Route path="/ask/current" element={<CurrentAskPage />} />
        <Route path="/cases/:id?" element={<CasesRoute />} />
        <Route path="/compare" element={<ComparePage />} />
        <Route path="/models" element={<ModelsPage />} />
        <Route path="/models/data" element={<DatasetPage />} />
        <Route path="/system" element={<SystemPage />} />
        <Route path="/about" element={<AboutPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </AppShell>
  );
}

export default function App() {
  return (
    <BrowserRouter future={{ v7_startTransition: false, v7_relativeSplatPath: true }}>
      <ToastProvider>
        <AnalysisProvider>
          <CaseDraftsProvider>
            <Pages />
          </CaseDraftsProvider>
        </AnalysisProvider>
      </ToastProvider>
    </BrowserRouter>
  );
}
