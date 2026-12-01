import EvidencePanel from "@/components/EvidencePanel";
import PageHeader from "@/components/ui/PageHeader";

export default function ModelsPage() {
  return (
    <>
      <PageHeader eyebrow="Model intelligence" light="How well does it" strong="really work?" subtitle="Calibration and error analysis of the three models on years they were never trained on. Every number is from saved results, with the limits spelled out." />
      <EvidencePanel />
    </>
  );
}
