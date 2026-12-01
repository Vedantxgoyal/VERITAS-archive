import { useNavigate, useParams } from "react-router-dom";
import CompanyProfiles from "@/components/CompanyProfiles";
import PageHeader from "@/components/ui/PageHeader";

export default function CompaniesPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  return (
    <>
      <PageHeader eyebrow="Company search" light="A company over" strong="the years." subtitle="Reported figures for the real example companies, with a score only for years where showing one is honest." />
      <CompanyProfiles selected={id ?? null} onSelect={(next) => navigate(`/companies/${next}`)} />
    </>
  );
}
