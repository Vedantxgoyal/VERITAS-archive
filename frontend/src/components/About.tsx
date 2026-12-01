import Card from "./ui/Card";

const Item = ({ title, children }: { title: string; children: React.ReactNode }) => (
  <li className="glass-tile p-4">
    <p className="font-semibold text-white">{title}</p>
    <p className="mt-1 text-sm leading-relaxed text-slate-400">{children}</p>
  </li>
);

export default function About() {
  return (
    <div className="space-y-6">
      <Card eyebrow="About" title="What is VERITAS?" subtitle="A research prototype that ranks company filings so an analyst can decide which to review first.">
        <p className="text-sm leading-relaxed text-slate-300">
          It reads two things from an annual report: the financial numbers and the written Management Discussion &amp; Analysis (MD&amp;A). Three models score them: one
          for the numbers, one for the words, and one that combines both. The models learned from past reports of companies that the SEC later took action against.
        </p>
      </Card>

      <Card eyebrow="Guide" title="How to read a result" delay={60}>
        <ul className="grid gap-3 md:grid-cols-2">
          <Item title="Risk score (0-100)">Where this filing ranks against reports from the training years. 90 means it scores higher than 90% of them.</Item>
          <Item title="Risk level">High is the top 5%, Medium the next 15%, Low the rest. It is a rank, not the chance of fraud.</Item>
          <Item title="Model score">The raw number the model produced. It is not a probability, so don't read it as a percentage.</Item>
          <Item title="Factors and words">Exactly which numbers and phrases pushed the score up or down. They are patterns in history, not proof of anything.</Item>
        </ul>
      </Card>

      <Card eyebrow="Honesty" title="What it cannot do" delay={120}>
        <ul className="grid gap-3 md:grid-cols-2">
          <Item title="It is only a little better than guessing">On held-out years the models beat random guessing, but not by much. Fraud is rare (under 1%), so most high scores are false alarms.</Item>
          <Item title="Company size drives a lot">Big companies rank higher mostly because they are big. This is why almost every large real company scores high.</Item>
          <Item title="Combining adds little">Using numbers and text together helped by a tiny, unreliable amount. We had too few cases to be sure either way.</Item>
          <Item title="It is not an accusation">A high rank never means a company did something wrong. Use it as a pointer to look closer, nothing more.</Item>
        </ul>
      </Card>

      <Card eyebrow="Method" title="How it was built, in short" delay={180}>
        <ul className="list-disc space-y-1.5 pl-5 text-sm leading-relaxed text-slate-300">
          <li>Data: 64,749 company-year reports from 1994 to 2014, with 599 SEC-flagged cases.</li>
          <li>Time-ordered split: train on 1994-2001, tune on 2002-2003, test on 2004-2008, re-check on 2009-2011.</li>
          <li>Leakage controls: nothing is learned from test rows, the same fraud case never sits on both sides of a split, and each model may use the test set once.</li>
          <li>Models: logistic regression for numbers, logistic regression on word counts (TF-IDF) for text, and a logistic regression that fuses both.</li>
          <li>Main metric: PR-AUC, which suits very rare events. Confidence intervals come from resampling whole firms.</li>
        </ul>
      </Card>
    </div>
  );
}
