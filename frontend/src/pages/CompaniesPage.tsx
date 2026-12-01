import PageHeader from "@/components/ui/PageHeader";
import CompanySearch from "@/features/companies/CompanySearch";

export default function CompaniesPage() {
  return (
    <>
      <PageHeader eyebrow="Company search" light="Find a" strong="company." subtitle="The real and fictional examples, with where each filing ranks. Open one to see what moved its score, its history and its peers." />
      <CompanySearch />
    </>
  );
}
