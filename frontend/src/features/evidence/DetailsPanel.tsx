import type { ReactNode } from "react";
import { buttonClass } from "@/components/ui/button";
import { useToast } from "@/components/ui/Toast";
import { citation, extractionMethod } from "@/lib/citation";
import { short, signed, tone } from "@/lib/format";
import type { DetailFactor, IndexedPassage, InvestigateResponse, PassageIndex, PredictRequest } from "@/lib/types";
import AddToCase from "./AddToCase";
import type { Selection } from "./SignalsPanel";

/** Words to look for when a reader wants to find where the text mentions a financial item. */
const SEARCH_WORDS: Record<string, string> = {
  rect_at: "receivable", dch_rec: "receivable", dsri: "receivable", invt_at: "inventor", dch_inv: "inventor", dlc_at: "debt", dltt_at: "debt",
  dltis_at: "debt", che_at: "cash", ch_cs: "cash", ap_at: "payable", sale_at: "sales", sgi: "sales", cogs_at: "cost of", gmi: "gross margin",
  ni_at: "net income", ib_at: "income", dp_at: "depreciation", dpi: "depreciation", ppegt_at: "property", txt_at: "tax", txp_at: "tax",
  xint_at: "interest expense", re_at: "retained earnings", reoa: "retained earnings", sstk_at: "stock", issue: "stock", act_at: "current assets",
  lct_at: "current liabilities", ivst_at: "investment", ivao_at: "investment", lt_at: "liabilities", pstk_at: "preferred stock",
};

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-[11px] uppercase tracking-[0.12em] text-slate-400">{label}</dt>
      <dd className="break-words text-sm text-slate-100">{children}</dd>
    </div>
  );
}

function FactorDetail({ factor: f, peers, onSearch }: { factor: DetailFactor; peers: InvestigateResponse["investigation"]["peers"]; onSearch: (word: string) => void }) {
  const peer = peers.features.find((p) => p.feature === f.feature);
  const word = SEARCH_WORDS[f.feature];
  return (
    <section aria-label="Selected financial contributor" className="space-y-2">
      <h2 className="text-sm font-semibold text-white">{f.label}</h2>
      <p className={`font-mono text-sm ${tone(f.contribution)}`}>
        {signed(f.contribution)} {f.contribution > 0 ? "raises" : "lowers"} the fusion score
      </p>
      <dl className="space-y-2">
        <Fact label="Value">{f.estimated ? "Not available; the training median was used" : short(f.value)}</Fact>
        <Fact label="Training range">{f.training_low === null ? "-" : `${short(f.training_low)} to ${short(f.training_high)}`}</Fact>
        <Fact label="Clipped">{f.clipped ? "Yes, moved to the edge of the training range" : "No"}</Fact>
        <Fact label="Peers">
          {peer && peer.percentile !== null ? `Percentile ${Math.round(peer.percentile)} of ${peer.peers_with_value} peers; median ${short(peer.peer_median)}` : "No peer comparison for this value"}
        </Fact>
      </dl>
      <p className="text-xs leading-relaxed text-slate-400">This number comes from the financial figures. The model did not read the text to produce it, so no passage is its evidence.</p>
      {word && (
        <button type="button" className={buttonClass("quiet", "sm")} onClick={() => onSearch(word)}>
          Search the text for "{word}"
        </button>
      )}
    </section>
  );
}

function PassageDetail({ passage: p, index, request, bookmarked, onBookmark }: { passage: IndexedPassage; index: PassageIndex; request: PredictRequest; bookmarked: boolean; onBookmark: () => void }) {
  const toast = useToast();
  const quote = Array.from(index.text).slice(p.start, p.end).join("");
  const copy = async (withQuote: boolean) => {
    try {
      await navigator.clipboard.writeText(citation(index.source, p.start, p.end, withQuote ? quote : undefined));
      toast(withQuote ? "Quote and citation copied" : "Citation copied");
    } catch {
      toast("The browser did not allow copying. Select the reference below and copy it.");
    }
  };
  return (
    <section aria-label="Selected passage" className="space-y-3">
      <h2 className="text-sm font-semibold text-white">Passage {p.index}</h2>
      <dl className="space-y-2">
        <Fact label="Text location">
          Characters {p.start.toLocaleString("en-US")} to {p.end.toLocaleString("en-US")} of the analysed text
        </Fact>
        <Fact label="Attributed to this passage">
          <span className={`font-mono ${tone(p.contribution)}`}>{signed(p.contribution, 4)}</span>
          <span className="text-slate-400"> (with generic words {signed(p.contribution_with_generic_terms, 4)})</span>
        </Fact>
        <Fact label="Largest terms here">{p.terms.length ? p.terms.map((t) => `${t.term} ${signed(t.contribution, 4)}`).join(", ") : "None of the model's specific terms"}</Fact>
      </dl>
      <p className="select-all break-all rounded-lg bg-black/40 p-2 font-mono text-[11px] leading-relaxed text-slate-300">{citation(index.source, p.start, p.end)}</p>
      <div className="flex flex-wrap gap-2">
        <button type="button" className={buttonClass("primary", "sm")} onClick={() => void copy(false)}>
          Copy citation
        </button>
        <button type="button" className={buttonClass("quiet", "sm")} onClick={() => void copy(true)}>
          Copy quote with citation
        </button>
        <button type="button" className={buttonClass("quiet", "sm")} aria-pressed={bookmarked} onClick={onBookmark}>
          {bookmarked ? "Remove bookmark" : "Bookmark passage"}
        </button>
      </div>
      <AddToCase key={p.index} request={request} textSha={index.source.text_sha256} start={p.start} end={p.end} />
    </section>
  );
}

interface Props {
  data: InvestigateResponse;
  index: PassageIndex;
  request: PredictRequest;
  selection: Selection;
  passage: IndexedPassage | null;
  bookmarked: boolean;
  onBookmark: () => void;
  onSearch: (word: string) => void;
}

export default function DetailsPanel({ data, index, request, selection, passage, bookmarked, onBookmark, onSearch }: Props) {
  const source = index.source;
  const factor = selection?.type === "factor" ? data.investigation.factors.find((f) => f.feature === selection.feature) : undefined;
  const term = selection?.type === "term" ? index.terms.find((t) => t.term === selection.term) : undefined;
  return (
    <div className="space-y-5">
      {factor && <FactorDetail factor={factor} peers={data.investigation.peers} onSearch={onSearch} />}
      {term && (
        <section aria-label="Selected term" className="space-y-1">
          <h2 className="text-sm font-semibold text-white">"{term.term}"</h2>
          <p className={`font-mono text-sm ${tone(term.contribution)}`}>
            {signed(term.contribution, 4)} to the text score
          </p>
          <p className="text-xs leading-relaxed text-slate-400">
            Found {term.spans.length} time{term.spans.length === 1 ? "" : "s"}. The weight is for the whole filing and is shared between those places.
            {term.generic && " This is a generic or size word, so it is left out of passage ranking."}
          </p>
        </section>
      )}
      {passage ? (
        <PassageDetail passage={passage} index={index} request={request} bookmarked={bookmarked} onBookmark={onBookmark} />
      ) : (
        <p className="text-sm text-slate-400">Press Details on a passage to see its location and copy a citation.</p>
      )}

      <section aria-label="Source" className="border-t border-white/10 pt-4">
        <h2 className="label-eyebrow mb-2">Source</h2>
        <dl className="space-y-2">
          <Fact label="Company">{source.company}</Fact>
          <Fact label="Filing type">MD&A (Item 7) text only</Fact>
          <Fact label="Filing date">Not available</Fact>
          <Fact label="Fiscal year">{source.fiscal_year ?? "Unknown"}</Fact>
          <Fact label="Section">{source.filing?.section ?? "Item 7 (as supplied)"}</Fact>
          <Fact label="Source file">{source.filing ? `${source.filing.filename} (CIK ${source.filing.cik})` : "None"}</Fact>
          <Fact label="Extraction method">{extractionMethod(source)}</Fact>
          <Fact label="Text fingerprint (SHA-256)">
            <span className="font-mono text-[11px]">{source.text_sha256}</span>
          </Fact>
        </dl>
        {source.filing && (
          <a href={`https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${source.filing.cik}`} target="_blank" rel="noreferrer" className="mt-3 inline-block py-1 text-xs text-glow underline underline-offset-2">
            Company's filings on sec.gov (not a link to this exact file)
          </a>
        )}
      </section>

      <section aria-label="Limitations" className="border-t border-white/10 pt-4 text-xs leading-relaxed text-slate-400">
        <h2 className="label-eyebrow mb-2">How to read this</h2>
        <p className="text-amber-200">{index.method}</p>
        <p className="mt-2">{index.generic_rule}</p>
      </section>
    </div>
  );
}
