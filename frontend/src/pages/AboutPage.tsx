import About from "@/components/About";
import Limitations from "@/components/Limitations";
import PageHeader from "@/components/ui/PageHeader";

export default function AboutPage() {
  return (
    <>
      <PageHeader eyebrow="About" light="How to read" strong="VERITAS." subtitle="What the scores mean, what they do not mean, and how the models were built." />
      <About />
      <Limitations />
    </>
  );
}
