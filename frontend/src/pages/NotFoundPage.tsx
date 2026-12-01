import { Link } from "react-router-dom";
import { buttonClass } from "@/components/ui/button";
import PageHeader from "@/components/ui/PageHeader";

export default function NotFoundPage() {
  return (
    <>
      <PageHeader eyebrow="Not found" light="There is no page" strong="here." subtitle="The address may be mistyped, or the page may not be built yet." />
      <Link to="/" className={buttonClass()}>
        Go to the overview
      </Link>
    </>
  );
}
