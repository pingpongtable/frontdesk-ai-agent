import { Button } from "@workspace/ui";

export function ListEditor({ label, items, onChange, placeholder, ordered = false, addLabel = "Add" }: { label: string; items: string[]; onChange: (items: string[]) => void; placeholder?: string; ordered?: boolean; addLabel?: string }) {
  const move = (i: number, by: number) => {
    const next = [...items];
    [next[i], next[i + by]] = [next[i + by], next[i]];
    onChange(next);
  };
  return (
    <fieldset className="flex flex-col gap-2">
      <legend className="mb-1.5 text-sm font-medium text-ink">{label}</legend>
      {items.map((item, i) => (
        <div key={i} className="flex items-center gap-2">
          {ordered && <span className="w-5 text-right text-sm text-muted">{i + 1}</span>}
          <input
            aria-label={`${label} ${i + 1}`}
            value={item}
            placeholder={placeholder}
            onChange={(e) => onChange(items.map((x, j) => (j === i ? e.target.value : x)))}
            className="min-h-11 flex-1 rounded-xl border-[1.5px] border-line bg-surface px-3 text-sm focus:border-burgundy-500 focus:outline-none"
          />
          {ordered && (
            <>
              <button type="button" aria-label={`Move ${item || "item"} up`} disabled={i === 0} onClick={() => move(i, -1)} className="size-9 rounded-lg border border-line disabled:opacity-40">
                ↑
              </button>
              <button type="button" aria-label={`Move ${item || "item"} down`} disabled={i === items.length - 1} onClick={() => move(i, 1)} className="size-9 rounded-lg border border-line disabled:opacity-40">
                ↓
              </button>
            </>
          )}
          <button type="button" aria-label={`Remove ${item || "item"}`} onClick={() => onChange(items.filter((_, j) => j !== i))} className="min-h-9 px-2 text-sm text-danger underline">
            Remove
          </button>
        </div>
      ))}
      <div>
        <Button variant="secondary" onClick={() => onChange([...items, ""])}>
          {addLabel}
        </Button>
      </div>
    </fieldset>
  );
}
