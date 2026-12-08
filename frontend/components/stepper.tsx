const STEPS = [
  {
    title: "Upload one recording",
    body: "The format is identified from the bytes, not the file name. A wrong extension is reported, not silently accepted.",
  },
  {
    title: "Read the probe",
    body: "Format, signal type, channels, rate, duration and a capability checklist appear before analysis starts.",
  },
  {
    title: "Analyse under stated assumptions",
    body: "Every parameter carries its evidence class, unit and — when justified — an interval and its provenance.",
  },
  {
    title: "Study what is unknown",
    body: "Unknown is a result. Each one states the reason and the conditions that would make it knowable.",
  },
];

export function Stepper() {
  return (
    <ol className="grid gap-px overflow-hidden rounded-lg border border-line bg-line sm:grid-cols-2 lg:grid-cols-4">
      {STEPS.map((s, i) => (
        <li key={s.title} className="relative bg-card p-5">
          <span className="mono text-2xs tracking-widest text-faint">0{i + 1}</span>
          <h3 className="mt-3 text-md font-semibold">{s.title}</h3>
          <p className="mt-2 text-sm leading-relaxed text-muted">{s.body}</p>
        </li>
      ))}
    </ol>
  );
}
