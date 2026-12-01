import SystemPanel from "@/components/SystemPanel";
import PageHeader from "@/components/ui/PageHeader";

export default function SystemPage() {
  return (
    <>
      <PageHeader eyebrow="System status" light="What is running," strong="live." subtitle="The loaded models, the pipeline behind each click, and the saved research results. Refreshes every few seconds." />
      <SystemPanel />
    </>
  );
}
