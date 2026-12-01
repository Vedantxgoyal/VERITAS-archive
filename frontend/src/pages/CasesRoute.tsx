import { useLocation, useNavigate, useParams } from "react-router-dom";
import CasesPage from "@/components/CasesPage";
import PageHeader from "@/components/ui/PageHeader";
import { useAnalysis } from "@/state/analysis";

export default function CasesRoute() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { search } = useLocation(); // keeps the list filter while moving between cases
  const { openCase } = useAnalysis();
  return (
    <>
      <PageHeader eyebrow="Investigations" light="Your saved" strong="investigations." subtitle="Keep a result with a status and notes, close it, and come back to it later. Saved on this computer only." />
      <CasesPage
        // "abc" and the like become NaN, which the page reports as an unknown case
        selectedId={id === undefined ? null : Number(id)}
        onSelect={(next) => navigate({ pathname: next === null ? "/cases" : `/cases/${next}`, search })}
        onOpen={(saved) => {
          navigate("/analyze");
          openCase(saved);
        }}
      />
    </>
  );
}
